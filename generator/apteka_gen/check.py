from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

UTC = timezone.utc

FORMATS = {
    "manufacturer": (0, r"^MFR-[0-9]{4}$"),
    "inn": (0, r"^INN-[0-9]{5}$"),
    "sku": (0, r"^SKU-[0-9]{6}$"),
    "customer": (0, r"^CUST-[0-9]{7}$"),
    "consent": (0, r"^CONS-[0-9]{8}$"),
    "loyalty_card": (0, r"^CARD-[0-9]{8}$"),
    "pharmacy": (0, r"^PH-[0-9]{4}$"),
    "cash_register": (0, r"^KKT-[0-9]{4}-[0-9]{2}$"),
    "cashier": (0, r"^EMP-[0-9]{5}$"),
    "shift": (0, r"^SHF-[0-9]{8}-[0-9]{4}-[0-9]{2}$"),
    "prescription": (0, r"^RX-[0-9]{8}$"),
    "receipt_sale": (1, r"^RCPT-[0-9]{8}-[0-9]{6}$"),
    "receipt_refund": (1, r"^RCPT-[0-9]{8}-[0-9]{6}$"),
    "supplier": (0, r"^SUP-[0-9]{3}$"),
    "batch": (0, r"^BATCH-[0-9]{4}-[0-9]{5}$"),
    "purchase_order": (0, r"^PO-[0-9]{4}-[0-9]{5}$"),
    "transfer_order": (0, r"^TO-[0-9]{8}-[0-9]{4}$"),
    "movement": (1, r"^MOV-[0-9]{8}-[0-9]{6}$"),
}

TEST_FIXTURE_KEYS = {
    "BATCH-2026-99001", "CUST-9900001", "DC-99", "EMP-99000", "KKT-9900-01", "MFR-9900",
    "MOV-20260201-990001", "MOV-20260210-990002", "PH-9900", "RCPT-20260301-990001",
    "RCPT-20260301-990002", "SHF-20260301-9900-01", "SKU-990001", "SKU-990002", "SUP-990",
}
TEST_FIXTURE_PHONES = {"+79990000001"}

MIN_ROWS = {
    "v_customer": 2000, "v_loyalty_card": 1500, "v_sku": 500, "v_price": 1500,
    "v_pharmacy": 30, "v_receipt": 20000, "v_receipt_line": 60000, "v_payment": 20000,
    "v_supplier": 10, "v_distribution_center": 3, "v_batch": 3000, "v_purchase_line": 5000,
    "v_movement": 20000, "v_stock": 5000,
}


def merge(results):
    rows = defaultdict(list)
    for r in results:
        for table, lst in r.rows.items():
            rows[table].extend(lst)
    received = {(po, n): (b, t) for po, n, b, t in rows.get("purchase_line_receive", [])}
    status = dict(rows.get("purchase_order_status", []))
    rows["purchase_line"] = [
        (po, n, sku, q, c, lc) + received.get((po, n), (b, t))
        for po, n, sku, q, c, lc, b, t in rows["purchase_line"]
    ]
    rows["purchase_order"] = [
        (bk, s, dc, o, e, status.get(bk, st), cur) for bk, s, dc, o, e, st, cur in rows["purchase_order"]
    ]
    return rows


def overlaps(intervals):
    bad = 0
    ivs = sorted(intervals, key=lambda x: x[0])
    for (a0, a1), (b0, b1) in zip(ivs, ivs[1:]):
        if a1 is None or a1 > b0:
            bad += 1
    return bad


def validate(rows):
    res = {}

    def add(name, n):
        res[name] = res.get(name, 0) + n

    for table, (col, rx) in FORMATS.items():
        pat = re.compile(rx)
        add(f"format:{table}", sum(1 for r in rows.get(table, []) if not pat.match(r[col])))
    for table, (col, _) in FORMATS.items():
        keys = [r[col] for r in rows.get(table, [])]
        if table.startswith("receipt_"):
            continue
        add(f"unique:{table}", len(keys) - len(set(keys)))
        add("fixture_collision", len(set(keys) & TEST_FIXTURE_KEYS))
    receipts = rows["receipt_sale"] + rows["receipt_refund"]
    rk = [r[1] for r in receipts]
    add("unique:receipt", len(rk) - len(set(rk)))
    add("fixture_collision", len(set(rk) & TEST_FIXTURE_KEYS))

    customers = {r[0]: r for r in rows["customer"]}
    erased = {bk for bk, r in customers.items() if r[11] is not None}
    active_phones = [r[6] for r in rows["customer"] if r[11] is None]
    add("crm:phone_unique_active", len(active_phones) - len(set(active_phones)))
    add("crm:fixture_phone", len(set(active_phones) & TEST_FIXTURE_PHONES))
    add("crm:registered_before_erased", sum(1 for r in rows["customer"] if r[11] and r[11] <= r[10]))
    cards = rows["loyalty_card"]
    add("C21", sum(1 for c in cards if c[1] not in customers))
    act = Counter(c[1] for c in cards if c[4] == "active")
    add("C22", sum(1 for v in act.values() if v > 1))
    add("C23", sum(1 for c in cards if c[5] < 0 or (c[3] is not None and c[4] == "active")))
    add("crm:card_closed_status", sum(1 for c in cards if (c[4] == "closed") != (c[3] is not None)))
    add("crm:card_interval", sum(1 for c in cards if c[3] is not None and c[3] < c[2]))
    add("crm:erased_active_card", sum(1 for c in cards if c[1] in erased and c[4] == "active"))
    lv = defaultdict(list)
    for cbk, _, vf, vt in rows["customer_level"]:
        lv[cbk].append((vf, vt))
    add("crm:level_overlap", sum(overlaps(v) for v in lv.values()))
    add("crm:level_one_current", sum(1 for v in lv.values() if sum(1 for _, vt in v if vt is None) != 1))
    cons = defaultdict(list)
    for _, cbk, ctype, _, g, rv in rows["consent"]:
        cons[(cbk, ctype)].append((g, rv))
        if rv is not None and rv <= g:
            add("crm:consent_interval", 1)
    add("crm:consent_overlap", sum(overlaps(v) for v in cons.values()))

    versions = defaultdict(list)
    for sku, _, cat, is_rx, vf, vt in rows["sku_version"]:
        versions[sku].append((vf, vt, cat, is_rx))
        if is_rx != (cat == "rx"):
            add("catalog:rx_category", 1)
    add("catalog:version_overlap", sum(overlaps([(a, b) for a, b, _, _ in v]) for v in versions.values()))
    add("catalog:version_one_current", sum(1 for v in versions.values() if sum(1 for x in v if x[1] is None) != 1))
    skus = {r[0]: r for r in rows["sku"]}
    pr = defaultdict(list)
    for sku, scope, sbk, price, cur, vf, vt in rows["price"]:
        pr[(sku, scope, sbk)].append((vf, vt))
        cap = skus[sku][5]
        if cap is not None and price > cap:
            add("catalog:vital_cap", 1)
        if price <= 0 or len(cur) != 3 or cur != cur.upper():
            add("C12", 1)
        if vt is not None and vt <= vf:
            add("catalog:price_interval", 1)
    add("C09", sum(overlaps(v) for v in pr.values()))
    add("C10", sum(1 for v in pr.values() if sum(1 for _, vt in v if vt is None) > 1))

    pharm = {r[0]: r for r in rows["pharmacy"]}
    reg_ph = {r[0]: r[1] for r in rows["cash_register"]}
    shifts = {r[0]: r for r in rows["shift"]}
    by_reg = defaultdict(list)
    for bk, reg, cash, o, c in rows["shift"]:
        by_reg[reg].append((o, c))
        if c is not None and c <= o:
            add("pos:shift_interval", 1)
    add("pos:shift_overlap", sum(overlaps(v) for v in by_reg.values()))
    rx_rows = {r[0]: r for r in rows["prescription"]}
    rec = {r[1]: r for r in receipts}
    lines = defaultdict(list)
    for ln in rows["receipt_line"]:
        lines[ln[0]].append(ln)
    pays = defaultdict(list)
    for p in rows["payment"]:
        pays[p[0]].append(p)
        if p[3] <= 0:
            add("pos:payment_positive", 1)
    for r in receipts:
        _, bk, shift_bk, parent, dt, cust, card, rxb, total, disc, cur = r
        o, c = shifts[shift_bk][3], shifts[shift_bk][4]
        if not (o <= dt and (c is None or dt < c)):
            add("DWX04:receipt_in_shift", 1)
        ls = lines[bk]
        if not ls:
            add("I3:no_lines", 1)
        if sum(x[7] for x in ls) != total:
            add("C01", 1)
        if sum(x[6] for x in ls) != disc:
            add("I3:discount", 1)
        if sum(p[3] for p in pays[bk]) != total:
            add("C02", 1)
        if card is not None and cust is None:
            add("pos:card_needs_customer", 1)
        if rxb is not None:
            issued, until = rx_rows[rxb][1], rx_rows[rxb][2]
            if until < issued:
                add("pos:rx_interval", 1)
        for x in ls:
            if x[4] <= 0:
                add("I4:quantity", 1)
            if x[7] != x[4] * x[5] - x[6] or x[6] > x[4] * x[5] or x[6] < 0 or x[5] < 0:
                add("C03", 1)
            if x[8] and rxb is None:
                add("C04", 1)
        doc_type = "refund" if parent else "sale"
        if doc_type == "sale":
            for x in ls:
                if dt.astimezone(UTC).date() > x[10]:
                    add("I8", 1)
        else:
            pr_ = rec.get(parent)
            if pr_ is None or pr_[3] is not None or pr_[4] > dt or pr_[10] != cur:
                add("DWX05:refund_parent", 1)
    returned = defaultdict(lambda: 0)
    for r in rows["receipt_refund"]:
        for x in lines[r[1]]:
            returned[(r[3], x[2])] += x[4]
    for (parent, sku), q in returned.items():
        sold = sum(x[4] for x in lines[parent] if x[2] == sku)
        if sold == 0 or q > sold:
            add("C06", 1)
    add("C07", sum(1 for ln in rows["receipt_line"] if ln[0] not in rec))
    add("C08", sum(1 for r in receipts if reg_ph[shifts[r[2]][1]] not in pharm))

    batches = {b[0]: b for b in rows["batch"]}
    for bk, sku, series, mfg, exp, recv in rows["batch"]:
        if exp <= mfg:
            add("C13", 1)
        if mfg > recv.astimezone(UTC).date():
            add("wms:mfg_before_receipt", 1)
        if exp < recv.astimezone(UTC).date():
            add("I9", 1)
    pairs = Counter((b[1], b[2]) for b in rows["batch"])
    add("C14", sum(1 for v in pairs.values() if v > 1))
    for po, n, sku, q, cost, lc, b, t in rows["purchase_line"]:
        if lc != q * cost or q <= 0 or cost < 0:
            add("C18", 1)
        if (b is None) != (t is None):
            add("C19", 1)
        if b is not None and batches[b][1] != sku:
            add("DWX06", 1)
    po_status = Counter(r[5] for r in rows["purchase_order"])
    locs = {r[1]: r for r in rows["location"]}
    stock = defaultdict(lambda: 0)
    neg = 0
    touched = set()
    for m in sorted(rows["movement"], key=lambda x: x[0]):
        _, bk, mtype, batch, qty, st, sbk, sup, dt_, dbk, to, doc, reason, disp, moved = m
        if batch not in batches:
            add("C20", 1)
            continue
        if qty <= 0 or (st == dt_ and sbk is not None and sbk == dbk) or (st is None and dt_ is None):
            add("C16", 1)
        if disp is not None and disp > moved:
            add("C17", 1)
        shape = (
            (mtype == "receipt" and st == "supplier" and sup is not None and dt_ == "dc")
            or (mtype == "transfer" and st in ("dc", "pharmacy") and dt_ in ("dc", "pharmacy"))
            or (mtype == "sale_writeoff" and st == "pharmacy" and dt_ == "customer")
            or (mtype == "return" and ((st == "pharmacy" and dt_ == "dc") or (st == "dc" and dt_ is None and sup is not None)))
            or (mtype == "writeoff" and st in ("dc", "pharmacy") and dt_ is None and reason is not None)
        )
        if not shape:
            add("wms:movement_shape", 1)
        if mtype in ("receipt", "transfer", "sale_writeoff") and moved.astimezone(UTC).date() > batches[batch][4]:
            add("DWX07", 1)
        for loc in (sbk if st in ("dc", "pharmacy") else None, dbk if dt_ in ("dc", "pharmacy") else None):
            if loc is not None and loc not in locs:
                add("wms:location_ref", 1)
        if st in ("dc", "pharmacy"):
            stock[(sbk, batch)] -= qty
            touched.add((sbk, batch))
            if stock[(sbk, batch)] < 0:
                neg += 1
        if dt_ in ("dc", "pharmacy"):
            stock[(dbk, batch)] += qty
            touched.add((dbk, batch))
    add("I7:stock_negative_during_load", neg)
    add("C15", sum(1 for v in stock.values() if v < 0))

    sku_set = set(skus)
    add("X01", len({x[2] for x in rows["receipt_line"]} - sku_set))
    add("X02", len({x[2] for x in rows["purchase_line"]} - sku_set))
    add("X03", len({b[1] for b in rows["batch"]} - sku_set))
    live_customers = set(customers) - erased
    add("X04", len({r[5] for r in receipts if r[5]} - live_customers))
    add("X05", len({x[3] for x in rows["receipt_line"]} - set(batches)))
    add("X06", len({m[9] for m in rows["movement"] if m[8] == "pharmacy"} - set(pharm)))
    last_sale = {}
    for r in rows["receipt_sale"]:
        for x in lines[r[1]]:
            d = r[4].astimezone(UTC).date()
            if x[3] not in last_sale or d > last_sale[x[3]]:
                last_sale[x[3]] = d
    add("X07", sum(1 for b, d in last_sale.items() if d > batches[b][4]))
    region = {bk: r[2] for bk, r in pharm.items()}
    price_iv = defaultdict(list)
    for sku, scope, sbk, price, cur, vf, vt in rows["price"]:
        price_iv[sku].append((scope, sbk, vf, vt))
    x08 = 0
    for r in rows["receipt_sale"]:
        ph = reg_ph[shifts[r[2]][1]]
        scopes = {"chain": "ALL", "region": region[ph], "pharmacy": ph}
        for x in lines[r[1]]:
            if not any(scopes.get(s) == b and vf <= r[4] and (vt is None or r[4] < vt) for s, b, vf, vt in price_iv[x[2]]):
                x08 += 1
    add("X08", x08)
    add("X09", sum(1 for x in rows["receipt_line"] if batches[x[3]][1] != x[2]))
    current_rx = {sku: is_rx for sku, v in versions.items() for vf, vt, cat, is_rx in v if vt is None}
    mismatch = sum(1 for x in rows["receipt_line"] if current_rx[x[2]] != x[8])
    x10_pct = 100.0 * mismatch / max(1, len(rows["receipt_line"]))

    volumes = {
        "v_customer": len(live_customers),
        "v_loyalty_card": sum(1 for c in cards if c[1] in live_customers),
        "v_sku": len(skus), "v_price": len(rows["price"]), "v_pharmacy": len(pharm),
        "v_receipt": len(receipts), "v_receipt_line": len(rows["receipt_line"]), "v_payment": len(rows["payment"]),
        "v_supplier": len(rows["supplier"]), "v_distribution_center": sum(1 for r in rows["location"] if r[0] == "dc"),
        "v_batch": len(batches), "v_purchase_line": len(rows["purchase_line"]),
        "v_movement": len(rows["movement"]), "v_stock": len(touched),
    }
    for view, need in MIN_ROWS.items():
        if volumes[view] < need:
            add(f"volume:{view}", 1)

    dow = Counter(r[4].astimezone(UTC).isoweekday() for r in rows["receipt_sale"])
    rev = Counter()
    for x in rows["receipt_line"]:
        rev[x[2]] += x[7]
    ranked = sorted(rev.values(), reverse=True)
    top = max(1, int(round(len(ranked) * 0.1)))
    per_ph = Counter(reg_ph[shifts[r[2]][1]] for r in receipts)
    vals = list(per_ph.values())
    realism = {
        "weekday_ratio": max(dow.values()) / min(dow.values()),
        "top10_revenue_share": float(sum(ranked[:top]) / sum(ranked)),
        "pharmacy_cv": statistics.pstdev(vals) / statistics.fmean(vals),
        "no_customer_share": sum(1 for r in receipts if r[5] is None) / len(receipts),
        "refund_share": len(rows["receipt_refund"]) / len(receipts),
        "x10_mismatch_pct": x10_pct,
    }
    realism_ok = {
        "weekday_ratio": realism["weekday_ratio"] >= 1.25,
        "top10_revenue_share": realism["top10_revenue_share"] >= 0.5,
        "pharmacy_cv": realism["pharmacy_cv"] >= 0.15,
        "no_customer_share": 0.30 <= realism["no_customer_share"] <= 0.60,
        "refund_share": 0.01 <= realism["refund_share"] <= 0.05,
        "x10_mismatch_pct": x10_pct <= 5.0,
    }
    return res, volumes, realism, realism_ok, po_status
