from __future__ import annotations

import math
import random
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from . import config as C
from . import names as N

UTC = timezone.utc
CENT = Decimal("0.01")
DAY = timedelta(days=1)


def money(x) -> Decimal:
    return Decimal(str(x)).quantize(CENT, rounding=ROUND_HALF_UP)


def at(d: date, h: int = 0, m: int = 0, s: int = 0) -> datetime:
    return datetime(d.year, d.month, d.day, h, m, s, tzinfo=UTC)


def days_between(a: date, b: date):
    d = a
    while d <= b:
        yield d
        d += DAY


def rand_date(rng: random.Random, a: date, b: date) -> date:
    return a + timedelta(days=rng.randint(0, (b - a).days))


def weighted(rng: random.Random, pairs):
    values = [v for v, _ in pairs]
    weights = [w for _, w in pairs]
    return rng.choices(values, weights)[0]


def season_growth(d: date) -> float:
    doy = d.timetuple().tm_yday
    season = 1.0 + C.SEASON_AMPLITUDE * math.cos(2 * math.pi * (doy - C.SEASON_PEAK_DOY) / 365.25)
    growth = 1.0 + C.YEARLY_GROWTH * (d - C.HISTORY_START).days / 365.0
    return season * growth


def lookup(intervals, dt):
    for vf, vt, value in intervals:
        if vf <= dt and (vt is None or dt < vt):
            return value
    return None


def qty_distribution(price: Decimal):
    if price < 150:
        return (1, 2, 3), (70, 20, 10)
    if price < 600:
        return (1, 2), (85, 15)
    return (1, 2), (95, 5)


def expected_qty(price: Decimal) -> float:
    values, weights = qty_distribution(price)
    return sum(v * w for v, w in zip(values, weights)) / sum(weights)


def expected_lines() -> float:
    lam = C.LINES_EXTRA_POISSON
    cap = C.MAX_LINES - 1
    p = math.exp(-lam)
    acc = 0.0
    total = 0.0
    for k in range(cap):
        acc += p
        total += k * p
        p *= lam / (k + 1)
    total += cap * (1.0 - acc)
    return 1.0 + total


class Supplier:
    def __init__(self, num, bk, name, country, tax_id, lead_days):
        self.num = num
        self.bk = bk
        self.name = name
        self.country = country
        self.tax_id = tax_id
        self.lead_days = lead_days


class Sku:
    def __init__(self, idx, bk):
        self.idx = idx
        self.bk = bk
        self.manufacturer_bk = None
        self.supplier_bk = None
        self.form_code = None
        self.pack_qty = 1
        self.is_vital = False
        self.cap = None
        self.created = None
        self.deleted = None
        self.category = None
        self.versions = []
        self.inns = []
        self.base_price = None
        self.shelf_days = 730
        self.popularity = 0.0
        self.cost_ratio = 0.65
        self.series_prefix = "AA"
        self.chain_prices = []
        self.region_prices = {}
        self.pharmacy_prices = {}

    def version_at(self, dt):
        for version in self.versions:
            if version[0] <= dt and (version[1] is None or dt < version[1]):
                return version
        return None

    def price_at(self, pharmacy, dt):
        p = self.pharmacy_prices.get(pharmacy.bk)
        if p:
            v = lookup(p, dt)
            if v is not None:
                return v
        p = self.region_prices.get(pharmacy.region)
        if p:
            v = lookup(p, dt)
            if v is not None:
                return v
        return lookup(self.chain_prices, dt)


class Register:
    def __init__(self, bk, serial, installed):
        self.bk = bk
        self.serial = serial
        self.installed = installed


class Cashier:
    def __init__(self, bk, full_name, hired, fired):
        self.bk = bk
        self.full_name = full_name
        self.hired = hired
        self.fired = fired


class Pharmacy:
    def __init__(self, num, region, city, address, opened, weight, dc_bk):
        self.num = num
        self.bk = f"PH-{num:04d}"
        self.name = f"{N.PHARMACY_BRAND} №{num}"
        self.region = region
        self.city = city
        self.address = address
        self.opened = opened
        self.weight = weight
        self.dc_bk = dc_bk
        self.registers = []
        self.register_weights = []
        self.cashiers = []
        self.carried = []
        self.pool_times = []
        self.pool_cum = []
        self.pool_customers = []


class Customer:
    def __init__(self, num):
        self.num = num
        self.bk = f"CUST-{num:07d}"
        self.registered = None
        self.erased = None
        self.home = None
        self.buyer = True
        self.weight = 1.0
        self.levels = []
        self.cards = []

    def card_at(self, dt):
        for bk, issued, usable_until in self.cards:
            if issued <= dt and (usable_until is None or dt < usable_until):
                return bk
        return None

    def level_at(self, dt):
        return lookup(self.levels, dt) or "basic"


class World:
    def __init__(self, seed: int):
        self.seed = seed
        self.rng = random.Random(seed * 7919 + 17)
        self.rows = {}
        self._suppliers()
        self._manufacturers()
        self._inns()
        self._skus()
        self._pharmacies()
        self._dcs()
        self._prices()
        self._customers()
        self._demand()

    def _emit(self, table, row):
        self.rows.setdefault(table, []).append(row)

    def _suppliers(self):
        rng = self.rng
        self.suppliers = []
        for i in range(1, C.N_SUPPLIERS + 1):
            name = N.SUPPLIER_NAMES[(i - 1) % len(N.SUPPLIER_NAMES)]
            country = "RU" if i <= C.N_SUPPLIERS - 2 else "BY"
            tax_id = f"77{rng.randint(10_000_000, 99_999_999)}"
            s = Supplier(i, f"SUP-{i:03d}", f"ООО «{name}»", country, tax_id, rng.randint(2, 7))
            self.suppliers.append(s)
            self._emit("supplier", (s.bk, s.name, s.country, s.tax_id))
        self.supplier_by_bk = {s.bk: s for s in self.suppliers}

    def _manufacturers(self):
        rng = self.rng
        self.manufacturers = []
        used = set()
        for i in range(1, C.N_MANUFACTURERS + 1):
            while True:
                name = rng.choice(N.MANUFACTURER_STEMS) + rng.choice(N.MANUFACTURER_SUFFIXES).lower()
                if name not in used:
                    used.add(name)
                    break
            country = weighted(rng, N.MANUFACTURER_COUNTRIES)
            supplier = rng.choice(self.suppliers)
            m = {"bk": f"MFR-{i:04d}", "name": name, "short": name, "country": country,
                 "supplier_bk": supplier.bk, "prefix": name[:2].upper()}
            self.manufacturers.append(m)
            self._emit("manufacturer", (m["bk"], m["name"], m["country"]))

    def _inns(self):
        self.inn_bk = {}
        n = 0
        for name in N.INN_RX + N.INN_OTC + N.INN_SUPPLEMENT:
            n += 1
            bk = f"INN-{n:05d}"
            self.inn_bk[name] = bk
            self._emit("inn", (bk, name))

    def _drug_name(self, inn_names, manufacturer, form, dose, pack, branded):
        base = " + ".join(x.capitalize() if i == 0 else x for i, x in enumerate(inn_names))
        trade = f"{base}-{manufacturer['short']}" if branded else base
        form_name = FORM_NAMES[form]
        return f"{trade} {dose}, {form_name} №{pack}"

    def _skus(self):
        rng = self.rng
        cats = []
        for code, share in C.CATEGORY_SHARES:
            cats += [code] * int(round(share * C.N_SKUS))
        while len(cats) < C.N_SKUS:
            cats.append("otc")
        cats = cats[:C.N_SKUS]
        rng.shuffle(cats)
        self.skus = []
        for idx, cat in enumerate(cats):
            sku = Sku(idx, f"SKU-{idx + 1:06d}")
            m = rng.choice(self.manufacturers)
            sku.manufacturer_bk = m["bk"]
            sku.supplier_bk = m["supplier_bk"]
            sku.series_prefix = m["prefix"]
            sku.category = cat
            sku.created = rand_date(rng, C.SKU_CREATED_FROM, C.SKU_CREATED_TO)
            if cat in ("rx", "otc", "supplement"):
                pool = {"rx": N.INN_RX, "otc": N.INN_OTC, "supplement": N.INN_SUPPLEMENT}[cat]
                forms = {"rx": N.RX_FORMS, "otc": N.OTC_FORMS, "supplement": N.SUPPLEMENT_FORMS}[cat]
                k = 2 if rng.random() < (0.10 if cat == "rx" else 0.15) else 1
                inns = rng.sample(pool, k)
                form = rng.choice(forms)
                dose = rng.choice(N.DOSES[form])
                pack = rng.choice(N.FORM_PACK[form])
                name = self._drug_name(inns, m, form, dose, pack, rng.random() < 0.6)
                sku.form_code = form
                sku.pack_qty = pack
                sku.inns = [(self.inn_bk[x], i + 1, dose if i == 0 else None) for i, x in enumerate(inns)]
                sku.shelf_days = rng.choice(N.FORM_SHELF_DAYS[form])
            elif cat == "device":
                item, pack, shelf = rng.choice(N.DEVICE_ITEMS)
                name = f"{item} «{m['short']}»"
                sku.pack_qty = pack
                sku.shelf_days = shelf
            else:
                item, pack, shelf = rng.choice(N.COSMETIC_ITEMS)
                name = f"{item} «{m['short']}»"
                sku.form_code = rng.choice(N.COSMETIC_FORMS)
                sku.pack_qty = pack
                sku.shelf_days = shelf
            median = C.CATEGORY_MEDIAN_PRICE[cat]
            sku.base_price = money(max(25.0, median * math.exp(rng.gauss(0, 0.7))))
            sku.cost_ratio = rng.uniform(0.55, 0.75)
            if cat in C.VITAL_SHARE and rng.random() < C.VITAL_SHARE[cat]:
                sku.is_vital = True
                sku.cap = money(float(sku.base_price) * rng.uniform(1.15, 1.35))
            sku.versions = [(at(sku.created), None, name, cat, cat == "rx")]
            sku.popularity_key = rng.random() * C.CATEGORY_POPULARITY[cat]
            self.skus.append(sku)

        ranked = sorted(self.skus, key=lambda s: (-s.popularity_key, s.idx))
        for rank, sku in enumerate(ranked, 1):
            sku.rank = rank
            sku.popularity = 1.0 / rank ** C.ZIPF_EXPONENT
        self.skus_by_rank = ranked

        for sku in ranked[-C.N_DISCONTINUED_SKUS:]:
            sku.deleted = rand_date(rng, date(2026, 9, 1), date(2026, 11, 15))

        for sku in self.skus:
            if rng.random() < C.N_RENAMED_SKU_SHARE:
                d = rand_date(rng, date(2025, 12, 1), date(2026, 10, 31))
                vf, _, name, cat, is_rx = sku.versions[0]
                sku.versions = [(vf, at(d), name, cat, is_rx),
                                (at(d), None, f"{name} (новый дизайн упаковки)", cat, is_rx)]
        candidates = [s for s in self.skus_by_rank[100:]
                      if s.category == "otc" and len(s.versions) == 1 and len(s.inns) == 1]
        for sku in candidates[:C.N_RX_SWITCH_SKUS]:
            d = rand_date(rng, date(2026, 3, 1), date(2026, 9, 30))
            vf, _, name, _, _ = sku.versions[0]
            sku.category = "rx"
            sku.versions = [(vf, at(d), name, "otc", False), (at(d), None, name, "rx", True)]

        self.sku_by_bk = {s.bk: s for s in self.skus}
        cum = 0.0
        self.pop_cum = []
        for sku in self.skus:
            cum += sku.popularity
            self.pop_cum.append(cum)

        for sku in self.skus:
            self._emit("sku", (sku.bk, sku.manufacturer_bk, sku.form_code, sku.pack_qty, sku.is_vital,
                               sku.cap, at(sku.deleted, 10) if sku.deleted else None))
            for inn_bk, pos, dose in sku.inns:
                self._emit("sku_inn", (sku.bk, inn_bk, pos, dose))
            for vf, vt, name, cat, is_rx in sku.versions:
                self._emit("sku_version", (sku.bk, name, cat, is_rx, vf, vt))

    def _pharmacies(self):
        rng = self.rng
        self.pharmacies = []
        dc_by_region = {}
        for dc_bk, _, _, _, regions in N.DCS:
            for r in regions:
                dc_by_region[r] = dc_bk
        regions = []
        for r, n in C.PHARMACIES_PER_REGION.items():
            regions += [r] * n
        n_new = len(C.NEW_PHARMACY_OPENINGS)
        old_regions = regions[:len(regions) - n_new]
        rng.shuffle(old_regions)
        new_regions = regions[len(regions) - n_new:]
        num = 0
        emp = 0
        for i, region in enumerate(old_regions + new_regions):
            num += 1
            city = rng.choice(N.REGION_CITIES[region])
            address = f"{rng.choice(N.STREETS)}, д. {rng.randint(1, 120)}"
            if i < len(old_regions):
                opened = rand_date(rng, date(2015, 3, 1), date(2023, 6, 30))
                weight = math.exp(rng.gauss(0, 0.45))
            else:
                opened = C.NEW_PHARMACY_OPENINGS[i - len(old_regions)]
                weight = 0.6 * math.exp(rng.gauss(0, 0.2))
            ph = Pharmacy(num, region, city, address, opened, weight, dc_by_region[region])
            n_reg = 1 if weight < 0.8 else (2 if weight < 1.5 else 3)
            for r in range(1, n_reg + 1):
                ph.registers.append(Register(f"KKT-{num:04d}-{r:02d}", f"0001{num:04d}{r:02d}{rng.randint(1000, 9999)}", opened))
                ph.register_weights.append(1.0 / r)
            n_cash = 2 + n_reg + rng.randint(0, 2)
            staff = []
            for _ in range(n_cash):
                hired = opened - timedelta(days=rng.randint(0, 30))
                if i < len(old_regions):
                    hired = max(hired, rand_date(rng, opened - timedelta(days=30), date(2025, 6, 30)))
                staff.append([hired, None])
            for slot in staff:
                lo = max(C.HISTORY_START, slot[0] + timedelta(days=60))
                hi = C.HISTORY_END - timedelta(days=20)
                if lo < hi and rng.random() < 0.25:
                    fired = rand_date(rng, lo, hi)
                    slot[1] = fired
                    staff.append([fired, None])
            for hired, fired in staff:
                emp += 1
                sex_male = rng.random() < 0.3
                full_name = person_name(rng, sex_male)
                ph.cashiers.append(Cashier(f"EMP-{emp:05d}", full_name, hired, fired))
            self.pharmacies.append(ph)
            self._emit("pharmacy", (ph.bk, ph.name, ph.region, ph.city, ph.address, ph.opened, None))
            for reg in ph.registers:
                self._emit("cash_register", (reg.bk, ph.bk, reg.serial, reg.installed))
            for c in ph.cashiers:
                self._emit("cashier", (c.bk, ph.bk, c.full_name, c.hired, c.fired))
        self.pharmacy_by_bk = {p.bk: p for p in self.pharmacies}

    def _dcs(self):
        self.dcs = []
        for dc_bk, name, region, city, regions in N.DCS:
            self.dcs.append(dc_bk)
            self._emit("location", ("dc", dc_bk, name, region, city, f"промзона, стр. {len(self.dcs)}", date(2014, 1, 15)))
        for ph in self.pharmacies:
            self._emit("location", ("pharmacy", ph.bk, ph.name, ph.region, ph.city, ph.address, ph.opened))

    def _prices(self):
        rng = self.rng
        end = C.HISTORY_END - timedelta(days=7)
        for sku in self.skus:
            start = sku.created
            price = sku.base_price
            points = [(start, price)]
            n = poisson(rng, 2.2)
            lo = start + timedelta(days=90)
            if lo < end:
                change_days = sorted({rand_date(rng, lo, end) for _ in range(n)})
                for d in change_days:
                    factor = rng.uniform(1.02, 1.09) if rng.random() < 0.85 else rng.uniform(0.92, 0.98)
                    new = money(float(price) * factor)
                    if sku.cap is not None:
                        new = min(new, sku.cap)
                    if new != price:
                        price = new
                        points.append((d, price))
            sku.chain_prices = to_intervals(points)
            for vf, vt, p in sku.chain_prices:
                self._emit("price", (sku.bk, "chain", "ALL", p, C.CURRENCY, vf, vt))

            if rng.random() < 0.30:
                for region in rng.sample(["RU-MOW", "RU-SPE", "RU-TA", "RU-NIZ"], rng.randint(1, 2)):
                    d0 = rand_date(rng, max(date(2025, 6, 1), sku.created + timedelta(days=30)), date(2026, 6, 1))
                    base = lookup(sku.chain_prices, at(d0))
                    p0 = money(float(base) * rng.uniform(0.94, 1.08))
                    if sku.cap is not None:
                        p0 = min(p0, sku.cap)
                    pts = [(d0, p0)]
                    if rng.random() < 0.5:
                        d1 = rand_date(rng, d0 + timedelta(days=30), max(d0 + timedelta(days=30), end))
                        p1 = money(float(p0) * rng.uniform(1.02, 1.07))
                        if sku.cap is not None:
                            p1 = min(p1, sku.cap)
                        if d1 <= end and p1 != p0:
                            pts.append((d1, p1))
                    iv = to_intervals(pts)
                    sku.region_prices[region] = iv
                    for vf, vt, p in iv:
                        self._emit("price", (sku.bk, "region", region, p, C.CURRENCY, vf, vt))

        top = self.skus_by_rank[:200]
        promos = {}
        for _ in range(C.N_PHARMACY_PROMOS):
            sku = rng.choice(top)
            ph = rng.choice(self.pharmacies)
            first = max(date(2025, 10, 1), ph.opened)
            if first > date(2026, 11, 20):
                continue
            d0 = rand_date(rng, first, date(2026, 11, 20))
            d1 = d0 + timedelta(days=rng.randint(7, 21))
            key = (sku.bk, ph.bk)
            if any(not (d1 <= a or b <= d0) for a, b in promos.get(key, [])):
                continue
            promos.setdefault(key, []).append((d0, d1))
            base = lookup(sku.region_prices.get(ph.region, []), at(d0)) or lookup(sku.chain_prices, at(d0))
            p = money(float(base) * rng.uniform(0.80, 0.92))
            sku.pharmacy_prices.setdefault(ph.bk, []).append((at(d0), at(d1), p))
            self._emit("price", (sku.bk, "pharmacy", ph.bk, p, C.CURRENCY, at(d0), at(d1)))

    def _customers(self):
        rng = self.rng
        self.customers = []
        weights = [p.weight for p in self.pharmacies]
        phones = set()
        last_day = C.HISTORY_END - timedelta(days=5)
        span = (last_day - C.CUSTOMER_REGISTERED_FROM).days
        consent_no = 0
        card_no = 0
        erased_left = C.N_ERASED_CUSTOMERS
        for num in range(1, C.N_CUSTOMERS + 1):
            c = Customer(num)
            home = rng.choices(self.pharmacies, weights)[0]
            c.home = home
            first = max(C.CUSTOMER_REGISTERED_FROM, home.opened)
            u = rng.random() ** 0.8
            reg_day = first + timedelta(days=int(u * max(0, (last_day - first).days)))
            c.registered = at(reg_day, 6) + timedelta(minutes=rng.randint(0, 780))
            male = rng.random() < 0.42
            last, first_name, middle = person_parts(rng, male)
            birth = rand_date(rng, date(1948, 1, 1), date(2006, 12, 31)) if rng.random() < 0.9 else None
            while True:
                phone = f"+79{rng.randint(10, 89):02d}{rng.randint(0, 9_999_999):07d}"
                if phone not in phones:
                    phones.add(phone)
                    break
            email = f"client{num:07d}@{rng.choice(N.EMAIL_DOMAINS)}" if rng.random() < 0.55 else None
            city, region = home.city, home.region
            c.weight = math.exp(rng.gauss(0, 1.0))

            if erased_left > 0 and num % 97 == 0 and reg_day < date(2025, 6, 1):
                erased_left -= 1
                c.buyer = False
                c.erased = at(rand_date(rng, date(2026, 1, 10), date(2026, 11, 10)), 11) + timedelta(minutes=rng.randint(0, 300))

            if rng.random() < C.CUSTOMER_MOVED_SHARE and c.buyer:
                other = rng.choice([r for r, _, _ in N.REGIONS if r != region])
                old_city = rng.choice(N.REGION_CITIES[other])
                moved = c.registered + timedelta(days=rng.randint(30, 400))
                if moved.date() < C.HISTORY_END:
                    self._emit("customer_change_log", (c.bk, "city", old_city, city, moved))
                    self._emit("customer_change_log", (c.bk, "region", other, region, moved))

            levels = []
            cur_from = c.registered
            cur_level = "basic"
            horizon = at(C.HISTORY_END, 20)
            for nxt, prob in (("silver", 0.35), ("gold", 0.35), ("platinum", 0.30)):
                if rng.random() >= prob:
                    break
                up = cur_from + timedelta(days=rng.randint(60, 420))
                if up >= horizon or (c.erased and up >= c.erased):
                    break
                levels.append((cur_from, up, cur_level))
                cur_from, cur_level = up, nxt
            levels.append((cur_from, None, cur_level))
            c.levels = levels

            end_all = c.erased
            consent_no += 1
            channel = weighted(rng, [("pharmacy", 60), ("app", 25), ("web", 15)])
            self._emit("consent", (f"CONS-{consent_no:08d}", c.bk, "personal_data", channel, c.registered, end_all))
            if rng.random() < C.MARKETING_OPT_IN_SHARE:
                g = c.registered + timedelta(days=rng.randint(0, 30), minutes=1)
                revoked = None
                if rng.random() < C.MARKETING_REVOKE_SHARE:
                    revoked = g + timedelta(days=rng.randint(20, 500))
                    if revoked >= horizon:
                        revoked = None
                if end_all and (revoked is None or revoked > end_all):
                    if g >= end_all:
                        g = None
                    else:
                        revoked = end_all
                if g is not None:
                    consent_no += 1
                    self._emit("consent", (f"CONS-{consent_no:08d}", c.bk, "marketing", channel, g, revoked))
                    if revoked and not end_all and rng.random() < C.MARKETING_REGRANT_SHARE:
                        g2 = revoked + timedelta(days=rng.randint(10, 200))
                        if g2 < horizon:
                            consent_no += 1
                            self._emit("consent", (f"CONS-{consent_no:08d}", c.bk, "marketing", "app", g2, None))

            if rng.random() < C.CARD_HOLDER_SHARE or not c.buyer:
                card_no += 1
                issued = c.registered + timedelta(minutes=rng.randint(1, 10))
                bk1 = f"CARD-{card_no:08d}"
                if c.erased:
                    self._emit("loyalty_card", (bk1, c.bk, issued, c.erased, "closed", Decimal("0.00")))
                    c.cards.append((bk1, issued, c.erased))
                elif rng.random() < C.CARD_REISSUE_SHARE and issued + timedelta(days=90) < horizon:
                    closed = issued + timedelta(days=rng.randint(90, max(90, (horizon - issued).days - 1)))
                    if closed >= horizon:
                        closed = horizon - timedelta(hours=1)
                    self._emit("loyalty_card", (bk1, c.bk, issued, closed, "closed", Decimal("0.00")))
                    c.cards.append((bk1, issued, closed))
                    card_no += 1
                    bk2 = f"CARD-{card_no:08d}"
                    issued2 = closed + timedelta(minutes=1)
                    self._emit("loyalty_card", (bk2, c.bk, issued2, None, "active", bonus_balance(rng)))
                    c.cards.append((bk2, issued2, None))
                elif rng.random() < C.CARD_BLOCKED_SHARE:
                    blocked = issued + timedelta(days=rng.randint(30, 400))
                    self._emit("loyalty_card", (bk1, c.bk, issued, None, "blocked", bonus_balance(rng)))
                    c.cards.append((bk1, issued, blocked))
                else:
                    self._emit("loyalty_card", (bk1, c.bk, issued, None, "active", bonus_balance(rng)))
                    c.cards.append((bk1, issued, None))

            for vf, vt, level in levels:
                self._emit("customer_level", (c.bk, level, vf, vt))
            self._emit("customer", (c.bk, last, first_name, middle, birth, "M" if male else "F", phone, email,
                                    city, region, c.registered, c.erased))
            self.customers.append(c)

        for ph in self.pharmacies:
            mine = sorted((c for c in self.customers if c.buyer and c.home is ph), key=lambda c: (c.registered, c.num))
            cum = 0.0
            for c in mine:
                cum += c.weight
                ph.pool_times.append(c.registered)
                ph.pool_cum.append(cum)
                ph.pool_customers.append(c)

    def _demand(self):
        rng = self.rng
        total = 0.0
        for d in days_between(C.HISTORY_START, C.HISTORY_END):
            f = C.WEEKDAY_FACTOR[d.isoweekday()] * season_growth(d)
            for ph in self.pharmacies:
                if d >= ph.opened:
                    total += ph.weight * f
        self.base_rate = C.TARGET_SALES / total
        mean_weekday = sum(C.WEEKDAY_FACTOR.values()) / 7.0
        e_lines = expected_lines()
        pop_total = sum(s.popularity for s in self.skus)
        self.dc_contrib = {dc: {} for dc in self.dcs}
        for ph in self.pharmacies:
            receipts_per_day = self.base_rate * ph.weight * mean_weekday
            naive = {}
            for sku in self.skus:
                naive[sku.bk] = receipts_per_day * e_lines * sku.popularity / pop_total * expected_qty(sku.base_price)
            carried = [s for s in self.skus
                       if naive[s.bk] * 30 >= C.PHARMACY_ASSORTMENT_MIN_30D_DEMAND
                       or rng.random() < C.PHARMACY_TAIL_ASSORTMENT_SHARE]
            pop_carried = sum(s.popularity for s in carried)
            ph.carried = []
            for s in carried:
                lam = receipts_per_day * e_lines * s.popularity / pop_carried * expected_qty(s.base_price)
                ph.carried.append((s, lam))
                contrib = max(lam, C.DC_MIN_LAMBDA_PER_PHARMACY)
                self.dc_contrib[ph.dc_bk].setdefault(s.bk, []).append((ph.opened, contrib))
            ph.carried_bks = {s.bk for s in carried}


FORM_NAMES = {
    "tablet": "таблетки", "capsule": "капсулы", "solution": "раствор", "injection": "раствор для инъекций",
    "syrup": "сироп", "drops": "капли", "spray": "спрей", "ointment": "мазь", "cream": "крем",
    "gel": "гель", "powder": "порошок", "suppository": "суппозитории",
}


def poisson(rng: random.Random, lam: float) -> int:
    if lam <= 0:
        return 0
    if lam > 30:
        return max(0, int(round(rng.gauss(lam, math.sqrt(lam)))))
    limit = math.exp(-lam)
    k = 0
    p = rng.random()
    while p > limit:
        k += 1
        p *= rng.random()
    return k


def to_intervals(points):
    out = []
    for i, (d, p) in enumerate(points):
        vt = at(points[i + 1][0]) if i + 1 < len(points) else None
        out.append((at(d), vt, p))
    return out


def bonus_balance(rng: random.Random) -> Decimal:
    if rng.random() < 0.2:
        return Decimal("0.00")
    return money(rng.uniform(10, 2500))


def person_parts(rng: random.Random, male: bool):
    last = rng.choice(N.LAST_NAMES)
    stem = rng.choice(N.PATRONYMIC_STEMS)
    if male:
        return last, rng.choice(N.MALE_FIRST), stem + "ич"
    return last + "а", rng.choice(N.FEMALE_FIRST), stem + "на"


def person_name(rng: random.Random, male: bool) -> str:
    last, first, middle = person_parts(rng, male)
    return f"{last} {first} {middle}"
