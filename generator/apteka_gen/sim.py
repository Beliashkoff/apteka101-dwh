from __future__ import annotations

import bisect
import heapq
import math
import random
from datetime import date, timedelta
from decimal import Decimal

from . import config as C
from .world import DAY, World, at, money, poisson, qty_distribution, season_growth

ZERO = Decimal("0.00")
HOURS = list(C.HOUR_WEIGHTS)
HOUR_W = [C.HOUR_WEIGHTS[h] for h in HOURS]


class PoLine:
    def __init__(self, line_no, sku, qty, unit_cost):
        self.line_no = line_no
        self.sku = sku
        self.qty = qty
        self.unit_cost = unit_cost
        self.line_cost = unit_cost * qty
        self.batch_bk = None
        self.received_at = None


class Po:
    def __init__(self, bk, supplier_bk, dc_bk, ordered_at, expected_at, run_no, cancelled):
        self.bk = bk
        self.supplier_bk = supplier_bk
        self.dc_bk = dc_bk
        self.ordered_at = ordered_at
        self.expected_at = expected_at
        self.status = "cancelled" if cancelled else "ordered"
        self.run_no = run_no
        self.received_run = None
        self.lines = []


class Transfer:
    def __init__(self, bk, dispatched_at, moved_at, available):
        self.bk = bk
        self.dispatched_at = dispatched_at
        self.moved_at = moved_at
        self.available = available


def add_lot(lots: dict, sku_bk: str, batch_bk: str, qty: int, expiry: date) -> None:
    lst = lots.setdefault(sku_bk, [])
    for lot in lst:
        if lot[0] == batch_bk:
            lot[1] += qty
            return
    lst.append([batch_bk, qty, expiry])
    lst.sort(key=lambda x: (x[2], x[0]))


def take_fefo(lst, need: int, min_expiry: date):
    taken = []
    for lot in lst:
        if need <= 0:
            break
        if lot[2] < min_expiry or lot[1] <= 0:
            continue
        q = min(need, lot[1])
        lot[1] -= q
        need -= q
        taken.append((lot[0], q, lot[2]))
    lst[:] = [lot for lot in lst if lot[1] > 0]
    return taken


def pop_lot(lots: dict, sku_bk: str, batch_bk: str):
    lst = lots.get(sku_bk)
    if not lst:
        return None
    for i, lot in enumerate(lst):
        if lot[0] == batch_bk:
            del lst[i]
            return lot
    return None


class RunResult:
    def __init__(self, run_no, mode, seed, receipts, first_day, last_day, rows, n_receipts):
        self.run_no = run_no
        self.mode = mode
        self.seed = seed
        self.receipts = receipts
        self.first_day = first_day
        self.last_day = last_day
        self.rows = rows
        self.n_receipts = n_receipts


class Sim:
    def __init__(self, world: World):
        self.w = world
        self.ph_lots = {p.bk: {} for p in world.pharmacies}
        self.dc_lots = {dc: {} for dc in world.dcs}
        self.ph_transit = {p.bk: {} for p in world.pharmacies}
        self.dc_on_order = {dc: {} for dc in world.dcs}
        self.arrivals = {}
        self.dc_arrivals = {}
        self.po_due = {}
        self.jobs = {}
        self.job_keys = set()
        self.refund_plans = {}
        self.all_pos = []
        self.batch_supplier = {}
        self.recalled = set()
        self.seq = {}
        self.series_seq = {}
        self.last_day = None
        self.run_no = None
        self.rng = None
        self.rows = {}
        self.ord = 0

    def _next(self, key) -> int:
        n = self.seq.get(key, 0) + 1
        self.seq[key] = n
        return n

    def _emit(self, table, row):
        self.rows.setdefault(table, []).append(row)

    def run_base(self, seed: int) -> RunResult:
        if self.last_day is not None:
            raise RuntimeError("base run must be the first one")
        self.run_no = 0
        self.rng = random.Random(seed * 1_000_003 + 101)
        self.rows = {k: list(v) for k, v in self.w.rows.items()}
        n = 0
        d = C.WARMUP_START
        while d <= C.HISTORY_END:
            n += self._day(d, None)
            d += DAY
        self.last_day = C.HISTORY_END
        self._finish_pos()
        return RunResult(0, "base", seed, None, C.WARMUP_START, C.HISTORY_END, self.rows, n)

    def run_delta(self, run_no: int, seed: int, receipts: int) -> RunResult:
        if self.last_day is None or run_no <= self.run_no:
            raise RuntimeError("delta run requires the previous runs to be replayed first")
        self.run_no = run_no
        self.rng = random.Random(seed * 1_000_003 + 7919 * run_no + 1)
        self.rows = {}
        first = self.last_day + DAY
        d = first
        n = 0
        while n < receipts:
            n += self._day(d, receipts - n)
            d += DAY
        self.last_day = d - DAY
        self._finish_pos()
        return RunResult(run_no, "delta", seed, receipts, first, self.last_day, self.rows, n)

    def _day(self, d: date, limit):
        self._arrivals(d)
        self._jobs(d)
        n = 0
        if d >= C.HISTORY_START:
            self._open_shifts(d)
            n = self._sales(d, limit)
            self._damage(d)
            if d == C.RECALL_DAY:
                self._recall(d)
        self._replenish(d)
        self._receive_pos(d)
        self._dc_review(d)
        return n

    def _movement(self, mtype, batch_bk, qty, moved_at, src_type=None, src_bk=None, supplier_bk=None,
                  dst_type=None, dst_bk=None, to_bk=None, doc_bk=None, reason=None, dispatched_at=None):
        day = moved_at.date()
        bk = f"MOV-{day:%Y%m%d}-{self._next(('mov', day)):06d}"
        self.ord += 1
        self._emit("movement", (self.ord, bk, mtype, batch_bk, qty, src_type, src_bk, supplier_bk,
                                dst_type, dst_bk, to_bk, doc_bk, reason, dispatched_at, moved_at))

    def _schedule(self, day: date, kind: str, loc_bk: str, sku_bk: str, batch_bk: str):
        key = (day, kind, loc_bk, batch_bk)
        if key in self.job_keys:
            return
        self.job_keys.add(key)
        self.jobs.setdefault(day, []).append((kind, loc_bk, sku_bk, batch_bk))

    def _credit_pharmacy(self, d, ph_bk, sku_bk, batch_bk, qty, expiry):
        add_lot(self.ph_lots[ph_bk], sku_bk, batch_bk, qty, expiry)
        self._schedule(expiry + DAY, "ph_expire", ph_bk, sku_bk, batch_bk)
        ret = expiry - timedelta(days=C.PHARMACY_RETURN_DAYS_BEFORE_EXPIRY)
        if ret > d:
            self._schedule(ret, "ph_return", ph_bk, sku_bk, batch_bk)

    def _credit_dc(self, d, dc_bk, sku_bk, batch_bk, qty, expiry):
        add_lot(self.dc_lots[dc_bk], sku_bk, batch_bk, qty, expiry)
        self._schedule(max(d + DAY, expiry - timedelta(days=C.MIN_SHELF_DAYS_TO_TRANSFER - 1)),
                       "dc_return", dc_bk, sku_bk, batch_bk)

    def _arrivals(self, d):
        for ph_bk, sku_bk, batch_bk, qty, expiry in self.arrivals.pop(d, []):
            transit = self.ph_transit[ph_bk]
            transit[sku_bk] -= qty
            self._credit_pharmacy(d, ph_bk, sku_bk, batch_bk, qty, expiry)
            if batch_bk in self.recalled:
                lot = pop_lot(self.ph_lots[ph_bk], sku_bk, batch_bk)
                if lot:
                    self._movement("writeoff", batch_bk, lot[1], at(d, 4, 45), "pharmacy", ph_bk, reason="recall")
        for dc_bk, sku_bk, batch_bk, qty, expiry in self.dc_arrivals.pop(d, []):
            self._credit_dc(d, dc_bk, sku_bk, batch_bk, qty, expiry)

    def _jobs(self, d):
        rng = self.rng
        for kind, loc_bk, sku_bk, batch_bk in self.jobs.pop(d, []):
            if kind == "ph_expire":
                lot = pop_lot(self.ph_lots[loc_bk], sku_bk, batch_bk)
                if lot:
                    moved = at(d, 3, 30) + timedelta(minutes=rng.randint(0, 70))
                    self._movement("writeoff", batch_bk, lot[1], moved, "pharmacy", loc_bk, reason="expired")
            elif kind == "ph_return":
                lst = self.ph_lots[loc_bk].get(sku_bk) or []
                lot = next((x for x in lst if x[0] == batch_bk), None)
                if lot and lot[1] >= 2 and rng.random() < C.PHARMACY_RETURN_SHARE:
                    pop_lot(self.ph_lots[loc_bk], sku_bk, batch_bk)
                    dc_bk = self.w.pharmacy_by_bk[loc_bk].dc_bk
                    dispatched = at(d, 13) + timedelta(minutes=rng.randint(0, 120))
                    moved = at(d + DAY, 2) + timedelta(minutes=rng.randint(0, 120))
                    self._movement("return", batch_bk, lot[1], moved, "pharmacy", loc_bk, None, "dc", dc_bk,
                                   dispatched_at=dispatched)
                    self.dc_arrivals.setdefault(d + DAY, []).append((dc_bk, sku_bk, batch_bk, lot[1], lot[2]))
            elif kind == "dc_return":
                lot = pop_lot(self.dc_lots[loc_bk], sku_bk, batch_bk)
                if lot:
                    moved = at(d, 9) + timedelta(minutes=rng.randint(0, 180))
                    self._movement("return", batch_bk, lot[1], moved, "dc", loc_bk, self.batch_supplier[batch_bk],
                                   dispatched_at=moved)

    def _open_shifts(self, d):
        rng = self.rng
        self.day_shift = {}
        for ph in self.w.pharmacies:
            if d < ph.opened:
                continue
            active = [c for c in ph.cashiers if c.hired <= d and (c.fired is None or d < c.fired)]
            for i, reg in enumerate(ph.registers):
                cashier = active[(d.toordinal() + i) % len(active)]
                opened = at(d, 4, 50) + timedelta(minutes=rng.randint(0, 8))
                closed = at(d, 19, 5) + timedelta(minutes=rng.randint(0, 15))
                bk = f"SHF-{d:%Y%m%d}-{ph.num:04d}-{i + 1:02d}"
                self._emit("shift", (bk, reg.bk, cashier.bk, opened, closed))
                self.day_shift[(ph.bk, i)] = bk

    def _random_time(self, d):
        rng = self.rng
        hour = rng.choices(HOURS, HOUR_W)[0] - C.UTC_OFFSET_HOURS
        return at(d, hour, rng.randint(0, 59), rng.randint(0, 59))

    def _sales(self, d, limit):
        rng = self.rng
        heap = []
        k = 0
        f = C.WEEKDAY_FACTOR[d.isoweekday()] * season_growth(d)
        for ph in self.w.pharmacies:
            if d < ph.opened:
                continue
            for _ in range(poisson(rng, self.w.base_rate * ph.weight * f)):
                k += 1
                heapq.heappush(heap, (self._random_time(d), k, "sale", ph))
        for rdt, plan in self.refund_plans.pop(d, []):
            k += 1
            heapq.heappush(heap, (rdt, k, "refund", plan))
        self._heap_k = k
        n = 0
        while heap and (limit is None or n < limit):
            dt, _, kind, payload = heapq.heappop(heap)
            if kind == "sale":
                if self._sale(payload, dt, heap):
                    n += 1
            else:
                self._refund(payload, dt)
                n += 1
        return n

    def _receipt_bk(self, dt):
        day = dt.date()
        return f"RCPT-{day:%Y%m%d}-{self._next(('rcpt', day)):06d}"

    def _pick_customer(self, ph, dt):
        k = bisect.bisect_left(ph.pool_times, dt)
        if k == 0:
            return None
        r = self.rng.random() * ph.pool_cum[k - 1]
        i = bisect.bisect_right(ph.pool_cum, r, 0, k)
        return ph.pool_customers[min(i, k - 1)]

    def _draw_sku(self):
        w = self.w
        r = self.rng.random() * w.pop_cum[-1]
        return w.skus[min(bisect.bisect_right(w.pop_cum, r), len(w.skus) - 1)]

    def _sale(self, ph, dt, heap) -> bool:
        rng = self.rng
        d = dt.date()
        lots = self.ph_lots[ph.bk]
        n_planned = 1 + min(poisson(rng, C.LINES_EXTRA_POISSON), C.MAX_LINES - 1)
        chosen = []
        seen = set()
        for _ in range(n_planned):
            for _try in range(10):
                s = self._draw_sku()
                if s.bk not in seen and lots.get(s.bk):
                    seen.add(s.bk)
                    chosen.append(s)
                    break
        if not chosen:
            for s in self.w.skus_by_rank:
                if lots.get(s.bk):
                    chosen.append(s)
                    break
        if not chosen:
            return False

        customer = None
        card_bk = None
        pct = 0
        if rng.random() < C.IDENTIFIED_SHARE:
            customer = self._pick_customer(ph, dt)
        if customer is not None:
            card_bk = customer.card_at(dt)
            if card_bk:
                pct = C.LEVEL_DISCOUNT_PCT[customer.level_at(dt)]

        lines = []
        for sku in chosen:
            price = sku.price_at(ph, dt)
            if price is None:
                raise RuntimeError(f"no price for {sku.bk} at {ph.bk} {dt}")
            _, _, name, _, is_rx = sku.version_at(dt)
            values, weights = qty_distribution(price)
            qty = rng.choices(values, weights)[0]
            line_pct = pct + (C.PROMO_LINE_DISCOUNT_PCT if rng.random() < C.PROMO_LINE_SHARE else 0)
            for batch_bk, q, expiry in take_fefo(lots[sku.bk], qty, d):
                gross = price * q
                disc = money(gross * line_pct / 100)
                lines.append([sku.bk, batch_bk, q, price, disc, gross - disc, is_rx, name, expiry])
        if not lines:
            return False

        bk = self._receipt_bk(dt)
        reg_idx = rng.choices(range(len(ph.registers)), ph.register_weights)[0]
        shift_bk = self.day_shift[(ph.bk, reg_idx)]
        rx_bk = None
        if any(line[6] for line in lines):
            rx_bk = f"RX-{self._next('rx'):08d}"
            issued = d - timedelta(days=rng.randint(0, 25))
            self._emit("prescription", (rx_bk, issued, issued + timedelta(days=60)))
        total = sum((line[5] for line in lines), ZERO)
        discount = sum((line[4] for line in lines), ZERO)
        cust_bk = customer.bk if customer else None
        self.ord += 1
        self._emit("receipt_sale", (self.ord, bk, shift_bk, None, dt, cust_bk, card_bk, rx_bk, total, discount, C.CURRENCY))
        for i, (sku_bk, batch_bk, q, price, disc, amount, is_rx, name, expiry) in enumerate(lines, 1):
            self._emit("receipt_line", (bk, i, sku_bk, batch_bk, q, price, disc, amount, is_rx, name, expiry))
            self._movement("sale_writeoff", batch_bk, q, dt, "pharmacy", ph.bk, None, "customer", None, doc_bk=bk)
        pays = self._payments(total, card_bk)
        for i, (method, amount) in enumerate(pays, 1):
            self._emit("payment", (bk, i, method, amount, C.CURRENCY))

        if rng.random() < C.REFUND_SHARE:
            method = next((m for m, _ in pays if m in ("card", "cash")), "card")
            self._plan_refund(ph, bk, dt, cust_bk, card_bk, rx_bk, lines, method, heap)
        return True

    def _payments(self, total, card_bk):
        rng = self.rng
        pays = []
        rest = total
        if card_bk and total > 50 and rng.random() < C.BONUS_PAYMENT_SHARE:
            bonus = min(money(float(total) * rng.uniform(0.05, 0.30)), Decimal("700.00"))
            if ZERO < bonus < total:
                pays.append(("bonus", bonus))
                rest -= bonus
        if rest >= 300 and rng.random() < C.CERTIFICATE_SHARE:
            cert = min(rest, Decimal(rng.choice((500, 1000))))
            pays.append(("certificate", cert))
            rest -= cert
        if rest > 0:
            pays.append(("card" if rng.random() < C.CARD_PAYMENT_SHARE else "cash", rest))
        return pays

    def _plan_refund(self, ph, parent_bk, dt, cust_bk, card_bk, rx_bk, lines, method, heap):
        rng = self.rng
        d = dt.date()
        rdt = None
        if rng.random() < C.REFUND_SAME_DAY_SHARE:
            close = at(d, 18, 59, 59)
            cand = dt + timedelta(minutes=rng.randint(3, 120), seconds=rng.randint(0, 59))
            if dt < at(d, 18, 58):
                rdt = min(cand, close)
        if rdt is None:
            rdt = self._random_time(d + timedelta(days=rng.randint(1, 14)))
        if rng.random() < 0.7:
            picked = [rng.choice(lines)]
        else:
            picked = lines
        ref_lines = []
        for sku_bk, batch_bk, q, price, disc, amount, is_rx, name, expiry in picked:
            q_ref = q
            if q > 1 and len(picked) == 1 and rng.random() < 0.5:
                q_ref = rng.randint(1, q - 1)
            disc_ref = disc if q_ref == q else money(disc * q_ref / q)
            ref_lines.append((sku_bk, batch_bk, q_ref, price, disc_ref, price * q_ref - disc_ref, is_rx, name, expiry))
        plan = (ph, parent_bk, cust_bk, card_bk, rx_bk, ref_lines, method)
        if rdt.date() == d:
            self._heap_k += 1
            heapq.heappush(heap, (rdt, self._heap_k, "refund", plan))
        else:
            self.refund_plans.setdefault(rdt.date(), []).append((rdt, plan))

    def _refund(self, plan, rdt):
        ph, parent_bk, cust_bk, card_bk, rx_bk, ref_lines, method = plan
        bk = self._receipt_bk(rdt)
        reg_idx = self.rng.randrange(len(ph.registers))
        shift_bk = self.day_shift[(ph.bk, reg_idx)]
        total = sum((x[5] for x in ref_lines), ZERO)
        discount = sum((x[4] for x in ref_lines), ZERO)
        self.ord += 1
        self._emit("receipt_refund", (self.ord, bk, shift_bk, parent_bk, rdt, cust_bk, card_bk, rx_bk, total, discount, C.CURRENCY))
        for i, line in enumerate(ref_lines, 1):
            self._emit("receipt_line", (bk, i) + tuple(line))
        self._emit("payment", (bk, 1, method, total, C.CURRENCY))

    def _damage(self, d):
        rng = self.rng
        if rng.random() >= C.DAMAGED_WRITEOFF_DAILY_PROB:
            return
        open_ph = [p for p in self.w.pharmacies if d >= p.opened]
        ph = rng.choice(open_ph)
        lots = self.ph_lots[ph.bk]
        skus = [k for k, v in lots.items() if v]
        if not skus:
            return
        sku_bk = rng.choice(skus)
        for batch_bk, q, _ in take_fefo(lots[sku_bk], 1, d):
            self._movement("writeoff", batch_bk, q, at(d, 19, 40), "pharmacy", ph.bk, reason="damaged")

    def _recall(self, d):
        rng = self.rng
        candidates = []
        for dc in self.w.dcs:
            for sku in self.w.skus_by_rank[:50]:
                for lot in self.dc_lots[dc].get(sku.bk, ()):
                    candidates.append((sku.bk, lot[0]))
        if not candidates:
            return
        sku_bk, batch_bk = rng.choice(candidates)
        self.recalled.add(batch_bk)
        for dc in self.w.dcs:
            lot = pop_lot(self.dc_lots[dc], sku_bk, batch_bk)
            if lot:
                self._movement("writeoff", batch_bk, lot[1], at(d, 19, 50), "dc", dc, reason="recall")
        for ph in self.w.pharmacies:
            lot = pop_lot(self.ph_lots[ph.bk], sku_bk, batch_bk)
            if lot:
                self._movement("writeoff", batch_bk, lot[1], at(d, 19, 50), "pharmacy", ph.bk, reason="recall")

    def _policy(self, lam):
        m_rop = lam * C.PHARMACY_ROP_DAYS
        rop = int(m_rop + math.sqrt(m_rop))
        m_tgt = lam * C.PHARMACY_TARGET_DAYS
        target = max(rop + 1, int(math.ceil(m_tgt + math.sqrt(m_tgt))))
        return rop, target

    def _new_transfer(self, dc_bk, ph, d):
        rng = self.rng
        bk = f"TO-{d:%Y%m%d}-{self._next(('to', d)):04d}"
        ordered = at(d, 10) + timedelta(minutes=rng.randint(0, 59))
        dispatched = at(d, 12) + timedelta(minutes=rng.randint(0, 240))
        if rng.random() >= C.TRANSFER_LATE_SHARE:
            moved = at(d + DAY, 1) + timedelta(minutes=rng.randint(0, 220))
            available = d + DAY
        else:
            moved = at(d + DAY, 5, 30) + timedelta(minutes=rng.randint(0, 360))
            available = d + 2 * DAY
        self._emit("transfer_order", (bk, dc_bk, ph.bk, ordered, at(d + DAY, 4)))
        return Transfer(bk, dispatched, moved, available)

    def _replenish(self, d):
        if d.isoweekday() not in C.PHARMACY_REVIEW_WEEKDAYS:
            return
        sg = season_growth(d)
        min_expiry = d + timedelta(days=C.MIN_SHELF_DAYS_TO_TRANSFER)
        for ph in self.w.pharmacies:
            if d < ph.opened - timedelta(days=C.PHARMACY_PRESTOCK_DAYS):
                continue
            dc_bk = ph.dc_bk
            dc_lots = self.dc_lots[dc_bk]
            lots = self.ph_lots[ph.bk]
            transit = self.ph_transit[ph.bk]
            transfer = None
            for sku, lam in ph.carried:
                if sku.deleted and d >= sku.deleted:
                    continue
                rop, target = self._policy(lam * sg)
                pos = transit.get(sku.bk, 0)
                for lot in lots.get(sku.bk, ()):
                    pos += lot[1]
                if pos > rop:
                    continue
                src = dc_lots.get(sku.bk)
                if not src:
                    continue
                taken = take_fefo(src, target - pos, min_expiry)
                if not taken:
                    continue
                if transfer is None:
                    transfer = self._new_transfer(dc_bk, ph, d)
                for batch_bk, q, expiry in taken:
                    self._movement("transfer", batch_bk, q, transfer.moved_at, "dc", dc_bk, None, "pharmacy", ph.bk,
                                   transfer.bk, dispatched_at=transfer.dispatched_at)
                    self.arrivals.setdefault(transfer.available, []).append((ph.bk, sku.bk, batch_bk, q, expiry))
                    transit[sku.bk] = transit.get(sku.bk, 0) + q

    def _dc_lambda(self, dc_bk, sku_bk, d):
        lam = 0.0
        n = 0
        horizon = d + timedelta(days=14)
        for opened, contrib in self.w.dc_contrib[dc_bk].get(sku_bk, ()):
            if opened <= horizon:
                lam += contrib
                n += 1
        return lam, n

    def _dc_review(self, d):
        if d.isoweekday() != C.DC_REVIEW_WEEKDAY:
            return
        for dc_bk in self.w.dcs:
            orders = {}
            on_order = self.dc_on_order[dc_bk]
            dc_lots = self.dc_lots[dc_bk]
            for sku in self.w.skus:
                if sku.deleted and d >= sku.deleted:
                    continue
                lam, n_carry = self._dc_lambda(dc_bk, sku.bk, d)
                if lam <= 0:
                    continue
                lead = self.w.supplier_by_bk[sku.supplier_bk].lead_days
                usable_from = d + timedelta(days=C.MIN_SHELF_DAYS_TO_TRANSFER + lead)
                pos = on_order.get(sku.bk, 0)
                for lot in dc_lots.get(sku.bk, ()):
                    if lot[2] >= usable_from:
                        pos += lot[1]
                lam_t = lam * season_growth(d + timedelta(days=lead))
                m = lam_t * (lead + C.DC_SAFETY_DAYS)
                rop = max(m + 1.3 * math.sqrt(m), float(n_carry))
                if pos > rop:
                    continue
                qty = max(int(math.ceil(lam_t * C.DC_COVER_DAYS + rop - pos)), max(3, n_carry))
                case = 10 if qty >= 60 else (5 if qty >= 20 else 1)
                qty = int(math.ceil(qty / case)) * case
                orders.setdefault(sku.supplier_bk, []).append((sku, qty))
            for supplier_bk, lines in orders.items():
                self._new_po(dc_bk, supplier_bk, d, lines)

    def _new_po(self, dc_bk, supplier_bk, d, lines):
        rng = self.rng
        supplier = self.w.supplier_by_bk[supplier_bk]
        bk = f"PO-{d.year}-{self._next(('po', d.year)):05d}"
        ordered = at(d, 9) + timedelta(minutes=rng.randint(0, 150))
        expected = at(d + timedelta(days=supplier.lead_days), 10)
        cancelled = rng.random() < C.PO_CANCEL_SHARE
        po = Po(bk, supplier_bk, dc_bk, ordered, expected, self.run_no, cancelled)
        for i, (sku, qty) in enumerate(lines, 1):
            price = sku.chain_prices[0][2]
            for vf, vt, p in sku.chain_prices:
                if vf <= ordered:
                    price = p
            po.lines.append(PoLine(i, sku, qty, money(float(price) * sku.cost_ratio)))
        if not cancelled:
            delays = [x for x, _ in C.PO_DELAY_DAYS]
            weights = [w for _, w in C.PO_DELAY_DAYS]
            delay = rng.choices(delays, weights)[0]
            arrival = d + timedelta(days=max(1, supplier.lead_days + delay))
            self.po_due.setdefault(arrival, []).append(po)
            on_order = self.dc_on_order[dc_bk]
            for line in po.lines:
                on_order[line.sku.bk] = on_order.get(line.sku.bk, 0) + line.qty
        self.all_pos.append(po)

    def _new_batch(self, sku, d, received_at, supplier_bk):
        rng = self.rng
        bk = f"BATCH-{d.year}-{self._next(('batch', d.year)):05d}"
        n = self.series_seq.get(sku.bk, 0) + 1
        self.series_seq[sku.bk] = n
        series = f"{sku.series_prefix}{d:%y}{n:04d}"
        manufactured = d - timedelta(days=rng.randint(20, 150))
        expiry = manufactured + timedelta(days=sku.shelf_days + rng.randint(-20, 20))
        min_expiry = d + timedelta(days=C.DC_MIN_SHELF_DAYS_AT_RECEIPT)
        if expiry < min_expiry:
            expiry = min_expiry
        self.batch_supplier[bk] = supplier_bk
        self._emit("batch", (bk, sku.bk, series, manufactured, expiry, received_at))
        return bk, expiry

    def _receive_pos(self, d):
        rng = self.rng
        for po in self.po_due.pop(d, []):
            received = at(d, 8) + timedelta(minutes=rng.randint(0, 420))
            dispatched = max(po.ordered_at + timedelta(hours=2), received - timedelta(minutes=rng.randint(360, 3600)))
            on_order = self.dc_on_order[po.dc_bk]
            for line in po.lines:
                batch_bk, expiry = self._new_batch(line.sku, d, received, po.supplier_bk)
                line.batch_bk = batch_bk
                line.received_at = received
                on_order[line.sku.bk] -= line.qty
                self._movement("receipt", batch_bk, line.qty, received, "supplier", None, po.supplier_bk, "dc", po.dc_bk,
                               doc_bk=po.bk, dispatched_at=dispatched)
                qty = line.qty
                if qty >= 5 and rng.random() < C.DC_RECEIPT_DAMAGE_SHARE:
                    self._movement("writeoff", batch_bk, 1, received + timedelta(minutes=90), "dc", po.dc_bk, reason="damaged")
                    qty -= 1
                self._credit_dc(d, po.dc_bk, line.sku.bk, batch_bk, qty, expiry)
            po.status = "received"
            po.received_run = self.run_no

    def _finish_pos(self):
        for po in self.all_pos:
            if po.run_no == self.run_no:
                self._emit("purchase_order", (po.bk, po.supplier_bk, po.dc_bk, po.ordered_at, po.expected_at, po.status, C.CURRENCY))
                for line in po.lines:
                    self._emit("purchase_line", (po.bk, line.line_no, line.sku.bk, line.qty, line.unit_cost, line.line_cost,
                                                 line.batch_bk, line.received_at))
            elif po.received_run == self.run_no:
                self._emit("purchase_order_status", (po.bk, po.status))
                for line in po.lines:
                    self._emit("purchase_line_receive", (po.bk, line.line_no, line.batch_bk, line.received_at))
