from __future__ import annotations

from datetime import date, datetime

DATABASES = {
    "catalog": "catalog_service_db",
    "crm": "crm_service_db",
    "wms": "wms_service_db",
    "pos": "pos_service_db",
}
LOAD_ORDER = ["catalog", "crm", "wms", "pos"]

T, N, TS, D, B, I = "text", "numeric", "timestamptz", "date", "boolean", "integer"

TABLES = [
    ("catalog", "manufacturer", [("bk", T), ("name", T), ("country", T)], """
INSERT INTO catalog.manufacturer (manufacturer_bk, manufacturer_name, country)
SELECT s.bk, s.name, s.country FROM s_manufacturer s"""),
    ("catalog", "inn", [("bk", T), ("name", T)], """
INSERT INTO catalog.inn (inn_bk, inn_name)
SELECT s.bk, s.name FROM s_inn s"""),
    ("catalog", "sku", [("bk", T), ("manufacturer_bk", T), ("form_code", T), ("pack_qty", N), ("is_vital", B),
                        ("cap", N), ("deleted_at", TS)], """
INSERT INTO catalog.sku (sku, manufacturer_id, form_code, pack_qty, is_vital, vital_price_cap, deleted_at)
SELECT s.bk, m.manufacturer_id, s.form_code, s.pack_qty, s.is_vital, s.cap, s.deleted_at
  FROM s_sku s
  JOIN catalog.manufacturer m ON m.manufacturer_bk = s.manufacturer_bk"""),
    ("catalog", "sku_inn", [("sku_bk", T), ("inn_bk", T), ("pos", I), ("dosage", T)], """
INSERT INTO catalog.sku_inn (sku_id, inn_id, inn_position, dosage)
SELECT k.sku_id, i.inn_id, s.pos, s.dosage
  FROM s_sku_inn s
  JOIN catalog.sku k ON k.sku = s.sku_bk
  JOIN catalog.inn i ON i.inn_bk = s.inn_bk"""),
    ("catalog", "sku_version", [("sku_bk", T), ("name", T), ("category", T), ("is_rx", B), ("valid_from", TS),
                                ("valid_to", TS)], """
INSERT INTO catalog.sku_version (sku_id, sku_name, category_code, is_rx, valid_from, valid_to)
SELECT k.sku_id, s.name, s.category, s.is_rx, s.valid_from, s.valid_to
  FROM s_sku_version s
  JOIN catalog.sku k ON k.sku = s.sku_bk"""),
    ("catalog", "price", [("sku_bk", T), ("scope", T), ("scope_bk", T), ("price", N), ("currency", T),
                          ("valid_from", TS), ("valid_to", TS)], """
INSERT INTO catalog.price (sku_id, price_scope, scope_bk, price, currency, valid_from, valid_to)
SELECT k.sku_id, s.scope, s.scope_bk, s.price, s.currency, s.valid_from, s.valid_to
  FROM s_price s
  JOIN catalog.sku k ON k.sku = s.sku_bk"""),

    ("crm", "customer", [("bk", T), ("last_name", T), ("first_name", T), ("middle_name", T), ("birth_date", D),
                         ("sex", T), ("phone", T), ("email", T), ("city", T), ("region", T),
                         ("registered_at", TS), ("deleted_at", TS)], """
INSERT INTO crm.customer (customer_bk, last_name, first_name, middle_name, birth_date, sex, phone, email,
                          city, region, registered_at, deleted_at)
SELECT s.bk, s.last_name, s.first_name, s.middle_name, s.birth_date, s.sex, s.phone, s.email,
       s.city, s.region, s.registered_at, s.deleted_at
  FROM s_customer s"""),
    ("crm", "customer_change_log", [("customer_bk", T), ("attr", T), ("old_value", T), ("new_value", T),
                                    ("changed_at", TS)], """
INSERT INTO crm.customer_change_log (customer_id, attr_name, old_value, new_value, changed_at)
SELECT c.customer_id, s.attr, s.old_value, s.new_value, s.changed_at
  FROM s_customer_change_log s
  JOIN crm.customer c ON c.customer_bk = s.customer_bk"""),
    ("crm", "customer_level", [("customer_bk", T), ("level", T), ("valid_from", TS), ("valid_to", TS)], """
INSERT INTO crm.customer_level_history (customer_id, level_code, valid_from, valid_to)
SELECT c.customer_id, s.level, s.valid_from, s.valid_to
  FROM s_customer_level s
  JOIN crm.customer c ON c.customer_bk = s.customer_bk"""),
    ("crm", "consent", [("bk", T), ("customer_bk", T), ("consent_type", T), ("channel", T), ("granted_at", TS),
                        ("revoked_at", TS)], """
INSERT INTO crm.consent (consent_bk, customer_id, consent_type, channel, granted_at, revoked_at)
SELECT s.bk, c.customer_id, s.consent_type, s.channel, s.granted_at, s.revoked_at
  FROM s_consent s
  JOIN crm.customer c ON c.customer_bk = s.customer_bk"""),
    ("crm", "loyalty_card", [("bk", T), ("customer_bk", T), ("issued_at", TS), ("closed_at", TS), ("status", T),
                             ("bonus_balance", N)], """
INSERT INTO crm.loyalty_card (card_bk, customer_id, issued_at, closed_at, status, bonus_balance)
SELECT s.bk, c.customer_id, s.issued_at, s.closed_at, s.status, s.bonus_balance
  FROM s_loyalty_card s
  JOIN crm.customer c ON c.customer_bk = s.customer_bk"""),

    ("pos", "pharmacy", [("bk", T), ("name", T), ("region", T), ("city", T), ("address", T), ("opened_at", D),
                         ("closed_at", D)], """
INSERT INTO pos.pharmacy (pharmacy_bk, pharmacy_name, region, city, address, opened_at, closed_at)
SELECT s.bk, s.name, s.region, s.city, s.address, s.opened_at, s.closed_at FROM s_pharmacy s"""),
    ("pos", "cash_register", [("bk", T), ("pharmacy_bk", T), ("serial_no", T), ("installed_at", D)], """
INSERT INTO pos.cash_register (register_bk, pharmacy_id, serial_no, installed_at)
SELECT s.bk, p.pharmacy_id, s.serial_no, s.installed_at
  FROM s_cash_register s
  JOIN pos.pharmacy p ON p.pharmacy_bk = s.pharmacy_bk"""),
    ("pos", "cashier", [("bk", T), ("pharmacy_bk", T), ("full_name", T), ("hired_at", D), ("fired_at", D)], """
INSERT INTO pos.cashier (cashier_bk, pharmacy_id, full_name, hired_at, fired_at)
SELECT s.bk, p.pharmacy_id, s.full_name, s.hired_at, s.fired_at
  FROM s_cashier s
  JOIN pos.pharmacy p ON p.pharmacy_bk = s.pharmacy_bk"""),
    ("pos", "shift", [("bk", T), ("register_bk", T), ("cashier_bk", T), ("opened_at", TS), ("closed_at", TS)], """
INSERT INTO pos.shift (shift_bk, register_id, cashier_id, opened_at, closed_at)
SELECT s.bk, r.register_id, c.cashier_id, s.opened_at, s.closed_at
  FROM s_shift s
  JOIN pos.cash_register r ON r.register_bk = s.register_bk
  JOIN pos.cashier c ON c.cashier_bk = s.cashier_bk"""),
    ("pos", "prescription", [("bk", T), ("issued_date", D), ("valid_until", D)], """
INSERT INTO pos.prescription (prescription_bk, issued_date, valid_until)
SELECT s.bk, s.issued_date, s.valid_until FROM s_prescription s"""),
    ("pos", "receipt_sale", [("ord", "bigint"), ("bk", T), ("shift_bk", T), ("parent_bk", T), ("receipt_dt", TS),
                             ("customer_bk", T), ("card_bk", T), ("prescription_bk", T), ("total", N),
                             ("discount", N), ("currency", T)], """
INSERT INTO pos.receipt (receipt_bk, shift_id, doc_type, parent_receipt_id, receipt_dt, customer_bk,
                         loyalty_card_bk, prescription_id, total_amount, discount_amount, currency)
SELECT s.bk, sh.shift_id, 'sale', NULL, s.receipt_dt, s.customer_bk, s.card_bk, rx.prescription_id,
       s.total, s.discount, s.currency
  FROM s_receipt_sale s
  JOIN pos.shift sh ON sh.shift_bk = s.shift_bk
  LEFT JOIN pos.prescription rx ON rx.prescription_bk = s.prescription_bk
 WHERE s.parent_bk IS NULL
   AND (s.prescription_bk IS NULL) = (rx.prescription_id IS NULL)
 ORDER BY s.ord"""),
    ("pos", "receipt_refund", [("ord", "bigint"), ("bk", T), ("shift_bk", T), ("parent_bk", T), ("receipt_dt", TS),
                               ("customer_bk", T), ("card_bk", T), ("prescription_bk", T), ("total", N),
                               ("discount", N), ("currency", T)], """
INSERT INTO pos.receipt (receipt_bk, shift_id, doc_type, parent_receipt_id, receipt_dt, customer_bk,
                         loyalty_card_bk, prescription_id, total_amount, discount_amount, currency)
SELECT s.bk, sh.shift_id, 'refund', pr.receipt_id, s.receipt_dt, s.customer_bk, s.card_bk, rx.prescription_id,
       s.total, s.discount, s.currency
  FROM s_receipt_refund s
  JOIN pos.shift sh ON sh.shift_bk = s.shift_bk
  JOIN pos.receipt pr ON pr.receipt_bk = s.parent_bk
  LEFT JOIN pos.prescription rx ON rx.prescription_bk = s.prescription_bk
 WHERE (s.prescription_bk IS NULL) = (rx.prescription_id IS NULL)
 ORDER BY s.ord"""),
    ("pos", "receipt_line", [("receipt_bk", T), ("line_no", I), ("sku", T), ("batch_bk", T), ("quantity", N),
                             ("unit_price", N), ("line_discount", N), ("line_amount", N), ("is_rx", B),
                             ("sku_name", T), ("batch_expiry_date", D)], """
INSERT INTO pos.receipt_line (receipt_id, line_no, sku, batch_bk, quantity, unit_price, line_discount,
                              line_amount, is_rx_snapshot, sku_name_snapshot, batch_expiry_date)
SELECT r.receipt_id, s.line_no, s.sku, s.batch_bk, s.quantity, s.unit_price, s.line_discount,
       s.line_amount, s.is_rx, s.sku_name, s.batch_expiry_date
  FROM s_receipt_line s
  JOIN pos.receipt r ON r.receipt_bk = s.receipt_bk"""),
    ("pos", "payment", [("receipt_bk", T), ("payment_no", I), ("method", T), ("amount", N), ("currency", T)], """
INSERT INTO pos.payment (receipt_id, payment_no, payment_method, amount, currency)
SELECT r.receipt_id, s.payment_no, s.method, s.amount, s.currency
  FROM s_payment s
  JOIN pos.receipt r ON r.receipt_bk = s.receipt_bk"""),

    ("wms", "supplier", [("bk", T), ("name", T), ("country", T), ("tax_id", T)], """
INSERT INTO wms.supplier (supplier_bk, supplier_name, country, tax_id)
SELECT s.bk, s.name, s.country, s.tax_id FROM s_supplier s"""),
    ("wms", "location", [("location_type", T), ("bk", T), ("name", T), ("region", T), ("city", T),
                         ("address", T), ("opened_at", D)], """
INSERT INTO wms.location (location_type, location_bk, location_name, region, city, address, opened_at)
SELECT s.location_type, s.bk, s.name, s.region, s.city, s.address, s.opened_at FROM s_location s"""),
    ("wms", "batch", [("bk", T), ("sku", T), ("series_no", T), ("manufactured_date", D), ("expiry_date", D),
                      ("received_at", TS)], """
INSERT INTO wms.batch (batch_bk, sku, series_no, manufactured_date, expiry_date, received_at)
SELECT s.bk, s.sku, s.series_no, s.manufactured_date, s.expiry_date, s.received_at FROM s_batch s"""),
    ("wms", "purchase_order", [("bk", T), ("supplier_bk", T), ("dc_bk", T), ("ordered_at", TS),
                               ("expected_at", TS), ("status", T), ("currency", T)], """
INSERT INTO wms.purchase_order (purchase_bk, supplier_id, dc_location_id, dc_location_type, ordered_at,
                                expected_at, status, currency)
SELECT s.bk, sup.supplier_id, l.location_id, 'dc', s.ordered_at, s.expected_at, s.status, s.currency
  FROM s_purchase_order s
  JOIN wms.supplier sup ON sup.supplier_bk = s.supplier_bk
  JOIN wms.location l ON l.location_bk = s.dc_bk AND l.location_type = 'dc'"""),
    ("wms", "purchase_line", [("po_bk", T), ("line_no", I), ("sku", T), ("quantity", N), ("unit_cost", N),
                              ("line_cost", N), ("batch_bk", T), ("received_at", TS)], """
INSERT INTO wms.purchase_line (purchase_id, line_no, sku, quantity, unit_cost, line_cost, batch_id, received_at)
SELECT po.purchase_id, s.line_no, s.sku, s.quantity, s.unit_cost, s.line_cost, b.batch_id, s.received_at
  FROM s_purchase_line s
  JOIN wms.purchase_order po ON po.purchase_bk = s.po_bk
  LEFT JOIN wms.batch b ON b.batch_bk = s.batch_bk
 WHERE (s.batch_bk IS NULL) = (b.batch_id IS NULL)"""),
    ("wms", "purchase_line_receive", [("po_bk", T), ("line_no", I), ("batch_bk", T), ("received_at", TS)], """
UPDATE wms.purchase_line pl
   SET batch_id = b.batch_id,
       received_at = s.received_at
  FROM s_purchase_line_receive s
  JOIN wms.purchase_order po ON po.purchase_bk = s.po_bk
  JOIN wms.batch b ON b.batch_bk = s.batch_bk
 WHERE pl.purchase_id = po.purchase_id
   AND pl.line_no = s.line_no
   AND pl.batch_id IS NULL"""),
    ("wms", "purchase_order_status", [("po_bk", T), ("status", T)], """
UPDATE wms.purchase_order po
   SET status = s.status
  FROM s_purchase_order_status s
 WHERE po.purchase_bk = s.po_bk
   AND po.status = 'ordered'"""),
    ("wms", "transfer_order", [("bk", T), ("src_bk", T), ("dst_bk", T), ("ordered_at", TS),
                               ("planned_arrival_at", TS)], """
INSERT INTO wms.transfer_order (transfer_order_bk, src_location_id, src_location_type, dst_location_id,
                                dst_location_type, ordered_at, planned_arrival_at)
SELECT s.bk, src.location_id, 'dc', dst.location_id, 'pharmacy', s.ordered_at, s.planned_arrival_at
  FROM s_transfer_order s
  JOIN wms.location src ON src.location_bk = s.src_bk AND src.location_type = 'dc'
  JOIN wms.location dst ON dst.location_bk = s.dst_bk AND dst.location_type = 'pharmacy'"""),
    ("wms", "movement", [("ord", "bigint"), ("bk", T), ("movement_type", T), ("batch_bk", T), ("qty", N),
                         ("src_type", T), ("src_bk", T), ("supplier_bk", T), ("dst_type", T), ("dst_bk", T),
                         ("transfer_order_bk", T), ("source_doc_bk", T), ("writeoff_reason", T),
                         ("dispatched_at", TS), ("moved_at", TS)], """
INSERT INTO wms.movement (movement_bk, movement_type, batch_id, qty, src_type, src_location_id, supplier_id,
                          dst_type, dst_location_id, transfer_order_id, source_doc_bk, writeoff_reason,
                          dispatched_at, moved_at)
SELECT s.bk, s.movement_type, b.batch_id, s.qty, s.src_type, src.location_id, sup.supplier_id,
       s.dst_type, dst.location_id, t.transfer_order_id, s.source_doc_bk, s.writeoff_reason,
       s.dispatched_at, s.moved_at
  FROM s_movement s
  JOIN wms.batch b ON b.batch_bk = s.batch_bk
  LEFT JOIN wms.location src ON src.location_bk = s.src_bk
  LEFT JOIN wms.location dst ON dst.location_bk = s.dst_bk
  LEFT JOIN wms.supplier sup ON sup.supplier_bk = s.supplier_bk
  LEFT JOIN wms.transfer_order t ON t.transfer_order_bk = s.transfer_order_bk
 WHERE (s.src_bk IS NULL) = (src.location_id IS NULL)
   AND (s.dst_bk IS NULL) = (dst.location_id IS NULL)
   AND (s.supplier_bk IS NULL) = (sup.supplier_id IS NULL)
   AND (s.transfer_order_bk IS NULL) = (t.transfer_order_id IS NULL)
 ORDER BY s.ord"""),
]


def copy_value(v) -> str:
    if v is None:
        return "\\N"
    if v is True:
        return "t"
    if v is False:
        return "f"
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    s = str(v)
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


def build_script(service: str, rows: dict, run) -> str:
    out = [
        "BEGIN;",
        "SET client_encoding = 'UTF8';",
        "SET TimeZone = 'UTC';",
        "SET client_min_messages = warning;",
        "LOCK TABLE util.seed_run IN EXCLUSIVE MODE;",
        f"DO $$ BEGIN IF EXISTS (SELECT 1 FROM util.seed_run WHERE run_no = {int(run.run_no)}) THEN "
        f"RAISE EXCEPTION 'seed run {int(run.run_no)} is already loaded'; END IF; END $$;",
    ]
    for svc, name, cols, sql in TABLES:
        if svc != service or not rows.get(name):
            continue
        data = rows[name]
        col_defs = ", ".join(f"{c} {t}" for c, t in cols)
        col_names = ", ".join(c for c, _ in cols)
        out.append(f"CREATE TEMP TABLE s_{name} ({col_defs}) ON COMMIT DROP;")
        out.append(f"COPY s_{name} ({col_names}) FROM STDIN;")
        for r in data:
            if len(r) != len(cols):
                raise ValueError(f"{name}: row has {len(r)} values, expected {len(cols)}")
            out.append("\t".join(copy_value(v) for v in r))
        out.append("\\.")
        out.append(f"ANALYZE s_{name};")
        out.append(
            "DO $$\nDECLARE\n    n bigint;\n    expected bigint;\nBEGIN\n"
            f"    SELECT count(*) INTO expected FROM s_{name};\n"
            f"{sql.strip()};\n"
            "    GET DIAGNOSTICS n = ROW_COUNT;\n"
            "    IF n <> expected THEN\n"
            f"        RAISE EXCEPTION 'seed: {name} loaded % of % rows', n, expected;\n"
            "    END IF;\nEND\n$$;"
        )
    receipts = "NULL" if run.receipts is None else str(int(run.receipts))
    out.append(
        "INSERT INTO util.seed_run (run_no, mode, seed, receipts, first_day, last_day) VALUES "
        f"({int(run.run_no)}, '{run.mode}', {int(run.seed)}, {receipts}, "
        f"DATE '{run.first_day.isoformat()}', DATE '{run.last_day.isoformat()}');"
    )
    out.append("ANALYZE;")
    out.append("COMMIT;")
    return "\n".join(out) + "\n"
