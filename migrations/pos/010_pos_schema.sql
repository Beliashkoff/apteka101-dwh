CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE SCHEMA pos;

CREATE TABLE pos.pharmacy (
    pharmacy_id   bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pharmacy_bk   text        NOT NULL,
    pharmacy_name text        NOT NULL,
    region        text        NOT NULL,
    city          text        NOT NULL,
    address       text        NOT NULL,
    opened_at     date        NOT NULL,
    closed_at     date,
    deleted_at    timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    created_by    text        NOT NULL DEFAULT current_user,
    CONSTRAINT uq_pharmacy_bk        UNIQUE (pharmacy_bk),
    CONSTRAINT ck_pharmacy_bk_format CHECK (pharmacy_bk ~ '^PH-[0-9]{4}$'),
    CONSTRAINT ck_pharmacy_region    CHECK (region ~ '^RU-[A-Z]{2,3}$'),
    CONSTRAINT ck_pharmacy_interval  CHECK (closed_at IS NULL OR closed_at >= opened_at)
);

CALL util.add_std_triggers('pos.pharmacy', 'pharmacy_bk');

CREATE TABLE pos.cash_register (
    register_id  bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    register_bk  text        NOT NULL,
    pharmacy_id  bigint      NOT NULL REFERENCES pos.pharmacy (pharmacy_id),
    serial_no    text        NOT NULL,
    installed_at date        NOT NULL,
    deleted_at   timestamptz,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    created_by   text        NOT NULL DEFAULT current_user,
    CONSTRAINT uq_cash_register_bk        UNIQUE (register_bk),
    CONSTRAINT uq_cash_register_serial    UNIQUE (serial_no),
    CONSTRAINT ck_cash_register_bk_format CHECK (register_bk ~ '^KKT-[0-9]{4}-[0-9]{2}$')
);

CREATE INDEX ix_cash_register_pharmacy ON pos.cash_register (pharmacy_id);

CALL util.add_std_triggers('pos.cash_register', 'register_bk');

CREATE TABLE pos.cashier (
    cashier_id  bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cashier_bk  text        NOT NULL,
    pharmacy_id bigint      NOT NULL REFERENCES pos.pharmacy (pharmacy_id),
    full_name   text        NOT NULL,
    hired_at    date        NOT NULL,
    fired_at    date,
    deleted_at  timestamptz,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    created_by  text        NOT NULL DEFAULT current_user,
    CONSTRAINT uq_cashier_bk        UNIQUE (cashier_bk),
    CONSTRAINT ck_cashier_bk_format CHECK (cashier_bk ~ '^EMP-[0-9]{5}$'),
    CONSTRAINT ck_cashier_interval  CHECK (fired_at IS NULL OR fired_at >= hired_at)
);

CREATE INDEX ix_cashier_pharmacy ON pos.cashier (pharmacy_id);

CALL util.add_std_triggers('pos.cashier', 'cashier_bk');

CREATE TABLE pos.shift (
    shift_id    bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    shift_bk    text        NOT NULL,
    register_id bigint      NOT NULL REFERENCES pos.cash_register (register_id),
    cashier_id  bigint      NOT NULL REFERENCES pos.cashier (cashier_id),
    opened_at   timestamptz NOT NULL,
    closed_at   timestamptz,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    created_by  text        NOT NULL DEFAULT current_user,
    CONSTRAINT uq_shift_bk        UNIQUE (shift_bk),
    CONSTRAINT ck_shift_bk_format CHECK (shift_bk ~ '^SHF-[0-9]{8}-[0-9]{4}-[0-9]{2}$'),
    CONSTRAINT ck_shift_interval  CHECK (closed_at IS NULL OR closed_at > opened_at)
);

CREATE UNIQUE INDEX uq_shift_one_open_per_register ON pos.shift (register_id) WHERE closed_at IS NULL;

ALTER TABLE pos.shift
    ADD CONSTRAINT ex_shift_overlap
    EXCLUDE USING gist (register_id WITH =, tstzrange(opened_at, closed_at, '[)') WITH &&);

CREATE INDEX ix_shift_cashier ON pos.shift (cashier_id);

CALL util.add_std_triggers('pos.shift', 'shift_bk');

CREATE TABLE pos.prescription (
    prescription_id bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    prescription_bk text        NOT NULL,
    issued_date     date        NOT NULL,
    valid_until     date        NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    created_by      text        NOT NULL DEFAULT current_user,
    CONSTRAINT uq_prescription_bk        UNIQUE (prescription_bk),
    CONSTRAINT ck_prescription_bk_format CHECK (prescription_bk ~ '^RX-[0-9]{8}$'),
    CONSTRAINT ck_prescription_interval  CHECK (valid_until >= issued_date)
);

CALL util.add_std_triggers('pos.prescription', 'prescription_bk');

CREATE TABLE pos.receipt (
    receipt_id        bigint        GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    receipt_bk        text          NOT NULL,
    shift_id          bigint        NOT NULL REFERENCES pos.shift (shift_id),
    doc_type          text          NOT NULL,
    parent_receipt_id bigint        REFERENCES pos.receipt (receipt_id),
    receipt_dt        timestamptz   NOT NULL,
    customer_bk       text,
    loyalty_card_bk   text,
    prescription_id   bigint        REFERENCES pos.prescription (prescription_id),
    total_amount      numeric(14,2) NOT NULL,
    discount_amount   numeric(14,2) NOT NULL DEFAULT 0,
    currency          char(3)       NOT NULL DEFAULT 'RUB',
    created_at        timestamptz   NOT NULL DEFAULT now(),
    updated_at        timestamptz   NOT NULL DEFAULT now(),
    created_by        text          NOT NULL DEFAULT current_user,
    CONSTRAINT uq_receipt_bk          UNIQUE (receipt_bk),
    CONSTRAINT ck_receipt_bk_format   CHECK (receipt_bk ~ '^RCPT-[0-9]{8}-[0-9]{6}$'),
    CONSTRAINT ck_receipt_doc_type    CHECK (doc_type IN ('sale', 'refund')),
    CONSTRAINT ck_receipt_parent      CHECK ((doc_type = 'refund') = (parent_receipt_id IS NOT NULL)),
    CONSTRAINT ck_receipt_customer_bk CHECK (customer_bk ~ '^CUST-[0-9]{7}$'),
    CONSTRAINT ck_receipt_card_bk     CHECK (loyalty_card_bk ~ '^CARD-[0-9]{8}$'),
    CONSTRAINT ck_receipt_card_needs_customer CHECK (loyalty_card_bk IS NULL OR customer_bk IS NOT NULL),
    CONSTRAINT ck_receipt_total       CHECK (total_amount >= 0),
    CONSTRAINT ck_receipt_discount    CHECK (discount_amount >= 0),
    CONSTRAINT ck_receipt_currency    CHECK (currency ~ '^[A-Z]{3}$')
);

CREATE INDEX ix_receipt_shift      ON pos.receipt (shift_id);
CREATE INDEX ix_receipt_parent     ON pos.receipt (parent_receipt_id) WHERE parent_receipt_id IS NOT NULL;
CREATE INDEX ix_receipt_dt         ON pos.receipt (receipt_dt);
CREATE INDEX ix_receipt_customer   ON pos.receipt (customer_bk) WHERE customer_bk IS NOT NULL;

CREATE FUNCTION pos.tg_receipt_validate() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_parent_type     text;
    v_parent_dt       timestamptz;
    v_parent_currency char(3);
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM pos.shift s
         WHERE s.shift_id = NEW.shift_id
           AND s.opened_at <= NEW.receipt_dt
           AND (s.closed_at IS NULL OR NEW.receipt_dt < s.closed_at)
    ) THEN
        RAISE EXCEPTION 'receipt % at % is outside of its shift', NEW.receipt_bk, NEW.receipt_dt
            USING ERRCODE = 'DWX04';
    END IF;

    IF NEW.parent_receipt_id IS NOT NULL THEN
        SELECT r.doc_type, r.receipt_dt, r.currency
          INTO v_parent_type, v_parent_dt, v_parent_currency
          FROM pos.receipt r
         WHERE r.receipt_id = NEW.parent_receipt_id;
        IF v_parent_type IS DISTINCT FROM 'sale'
           OR v_parent_dt > NEW.receipt_dt
           OR v_parent_currency IS DISTINCT FROM NEW.currency THEN
            RAISE EXCEPTION 'refund % must reference an earlier sale in the same currency', NEW.receipt_bk
                USING ERRCODE = 'DWX05';
        END IF;
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER trg_receipt_validate
    BEFORE INSERT ON pos.receipt
    FOR EACH ROW EXECUTE FUNCTION pos.tg_receipt_validate();

CALL util.add_std_triggers('pos.receipt', 'receipt_bk');
CREATE TRIGGER trg_restrict_update
    BEFORE UPDATE ON pos.receipt
    FOR EACH ROW EXECUTE FUNCTION util.tg_restrict_update();

CREATE TABLE pos.receipt_line (
    receipt_id        bigint        NOT NULL REFERENCES pos.receipt (receipt_id),
    line_no           smallint      NOT NULL,
    sku               text          NOT NULL,
    batch_bk          text          NOT NULL,
    quantity          numeric(10,3) NOT NULL,
    unit_price        numeric(12,2) NOT NULL,
    line_discount     numeric(12,2) NOT NULL DEFAULT 0,
    line_amount       numeric(14,2) NOT NULL,
    is_rx_snapshot    boolean       NOT NULL,
    sku_name_snapshot text          NOT NULL,
    batch_expiry_date date          NOT NULL,
    created_at        timestamptz   NOT NULL DEFAULT now(),
    updated_at        timestamptz   NOT NULL DEFAULT now(),
    created_by        text          NOT NULL DEFAULT current_user,
    PRIMARY KEY (receipt_id, line_no),
    CONSTRAINT ck_receipt_line_no                 CHECK (line_no > 0),
    CONSTRAINT ck_receipt_line_sku_format         CHECK (sku ~ '^SKU-[0-9]{6}$'),
    CONSTRAINT ck_receipt_line_batch_format       CHECK (batch_bk ~ '^BATCH-[0-9]{4}-[0-9]{5}$'),
    CONSTRAINT ck_receipt_line_i4_quantity        CHECK (quantity > 0),
    CONSTRAINT ck_receipt_line_i4_unit_price      CHECK (unit_price >= 0),
    CONSTRAINT ck_receipt_line_i4_discount        CHECK (line_discount >= 0),
    CONSTRAINT ck_receipt_line_i4_discount_le_sum CHECK (line_discount <= quantity * unit_price),
    CONSTRAINT ck_receipt_line_i4_amount          CHECK (line_amount = quantity * unit_price - line_discount)
);

CREATE INDEX ix_receipt_line_sku   ON pos.receipt_line (sku);
CREATE INDEX ix_receipt_line_batch ON pos.receipt_line (batch_bk);

CREATE FUNCTION pos.tg_i8_no_expired_sale() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_doc_type   text;
    v_receipt_dt timestamptz;
BEGIN
    SELECT r.doc_type, r.receipt_dt
      INTO v_doc_type, v_receipt_dt
      FROM pos.receipt r
     WHERE r.receipt_id = NEW.receipt_id;
    IF v_doc_type = 'sale' AND (v_receipt_dt AT TIME ZONE 'UTC')::date > NEW.batch_expiry_date THEN
        RAISE EXCEPTION 'I8: batch % expired on %, cannot be sold at %',
            NEW.batch_bk, NEW.batch_expiry_date, v_receipt_dt
            USING ERRCODE = 'DWI08';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER trg_i8_no_expired_sale
    BEFORE INSERT OR UPDATE OF receipt_id, batch_bk, batch_expiry_date ON pos.receipt_line
    FOR EACH ROW EXECUTE FUNCTION pos.tg_i8_no_expired_sale();

CREATE FUNCTION pos.tg_i10_rx_requires_prescription() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.is_rx_snapshot AND EXISTS (
        SELECT 1 FROM pos.receipt r
         WHERE r.receipt_id = NEW.receipt_id
           AND r.prescription_id IS NULL
    ) THEN
        RAISE EXCEPTION 'I10: prescription-only sku % in receipt_id % without a prescription',
            NEW.sku, NEW.receipt_id
            USING ERRCODE = 'DWI10';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER trg_i10_rx_requires_prescription
    BEFORE INSERT OR UPDATE OF receipt_id, is_rx_snapshot ON pos.receipt_line
    FOR EACH ROW EXECUTE FUNCTION pos.tg_i10_rx_requires_prescription();

CALL util.add_std_triggers('pos.receipt_line');
CREATE TRIGGER trg_restrict_update
    BEFORE UPDATE ON pos.receipt_line
    FOR EACH ROW EXECUTE FUNCTION util.tg_restrict_update();

CREATE TABLE pos.payment (
    receipt_id     bigint        NOT NULL REFERENCES pos.receipt (receipt_id),
    payment_no     smallint      NOT NULL,
    payment_method text          NOT NULL,
    amount         numeric(14,2) NOT NULL,
    currency       char(3)       NOT NULL DEFAULT 'RUB',
    created_at     timestamptz   NOT NULL DEFAULT now(),
    updated_at     timestamptz   NOT NULL DEFAULT now(),
    created_by     text          NOT NULL DEFAULT current_user,
    PRIMARY KEY (receipt_id, payment_no),
    CONSTRAINT ck_payment_no       CHECK (payment_no > 0),
    CONSTRAINT ck_payment_method   CHECK (payment_method IN ('cash', 'card', 'bonus', 'certificate')),
    CONSTRAINT ck_payment_amount   CHECK (amount > 0),
    CONSTRAINT ck_payment_currency CHECK (currency ~ '^[A-Z]{3}$')
);

CALL util.add_std_triggers('pos.payment');
CREATE TRIGGER trg_restrict_update
    BEFORE UPDATE ON pos.payment
    FOR EACH ROW EXECUTE FUNCTION util.tg_restrict_update();

CREATE FUNCTION pos.tg_i3_receipt_total() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_total         numeric;
    v_discount      numeric;
    v_lines         bigint;
    v_line_amount   numeric;
    v_line_discount numeric;
BEGIN
    SELECT r.total_amount, r.discount_amount
      INTO v_total, v_discount
      FROM pos.receipt r
     WHERE r.receipt_id = NEW.receipt_id;

    SELECT count(*), coalesce(sum(l.line_amount), 0), coalesce(sum(l.line_discount), 0)
      INTO v_lines, v_line_amount, v_line_discount
      FROM pos.receipt_line l
     WHERE l.receipt_id = NEW.receipt_id;

    IF v_lines = 0 OR v_line_amount <> v_total OR v_line_discount <> v_discount THEN
        RAISE EXCEPTION 'I3: receipt_id % has total=% discount=%, but % lines sum to amount=% discount=%',
            NEW.receipt_id, v_total, v_discount, v_lines, v_line_amount, v_line_discount
            USING ERRCODE = 'DWI03';
    END IF;
    RETURN NULL;
END
$$;

CREATE CONSTRAINT TRIGGER trg_i3_receipt_total
    AFTER INSERT OR UPDATE ON pos.receipt
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION pos.tg_i3_receipt_total();

CREATE CONSTRAINT TRIGGER trg_i3_receipt_total
    AFTER INSERT OR UPDATE ON pos.receipt_line
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION pos.tg_i3_receipt_total();

CREATE FUNCTION pos.tg_i12_payment_total() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_total    numeric;
    v_currency char(3);
    v_paid     numeric;
    v_foreign  bigint;
BEGIN
    SELECT r.total_amount, r.currency
      INTO v_total, v_currency
      FROM pos.receipt r
     WHERE r.receipt_id = NEW.receipt_id;

    SELECT coalesce(sum(p.amount), 0), count(*) FILTER (WHERE p.currency <> v_currency)
      INTO v_paid, v_foreign
      FROM pos.payment p
     WHERE p.receipt_id = NEW.receipt_id;

    IF v_paid <> v_total OR v_foreign > 0 THEN
        RAISE EXCEPTION 'I12: receipt_id % total=% %, payments sum=% (foreign currency rows: %)',
            NEW.receipt_id, v_total, v_currency, v_paid, v_foreign
            USING ERRCODE = 'DWI12';
    END IF;
    RETURN NULL;
END
$$;

CREATE CONSTRAINT TRIGGER trg_i12_payment_total
    AFTER INSERT OR UPDATE ON pos.receipt
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION pos.tg_i12_payment_total();

CREATE CONSTRAINT TRIGGER trg_i12_payment_total
    AFTER INSERT OR UPDATE ON pos.payment
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION pos.tg_i12_payment_total();

CREATE FUNCTION pos.tg_i11_refund_limit() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_parent   bigint;
    v_sku      text;
    v_returned numeric;
    v_sold     numeric;
BEGIN
    SELECT r.parent_receipt_id INTO v_parent
      FROM pos.receipt r
     WHERE r.receipt_id = NEW.receipt_id
       AND r.doc_type = 'refund';
    IF v_parent IS NULL THEN
        RETURN NULL;
    END IF;

    PERFORM 1 FROM pos.receipt WHERE receipt_id = v_parent FOR UPDATE;

    SELECT rf.sku, rf.qty, sold.qty
      INTO v_sku, v_returned, v_sold
      FROM (
            SELECT l.sku, sum(l.quantity) AS qty
              FROM pos.receipt r
              JOIN pos.receipt_line l ON l.receipt_id = r.receipt_id
             WHERE r.parent_receipt_id = v_parent
               AND r.doc_type = 'refund'
             GROUP BY l.sku
           ) rf
      LEFT JOIN (
            SELECT l.sku, sum(l.quantity) AS qty
              FROM pos.receipt_line l
             WHERE l.receipt_id = v_parent
             GROUP BY l.sku
           ) sold ON sold.sku = rf.sku
     WHERE sold.qty IS NULL OR rf.qty > sold.qty
     LIMIT 1;

    IF FOUND THEN
        RAISE EXCEPTION 'I11: refunds of sale receipt_id % return % of %, but only % sold',
            v_parent, v_returned, v_sku, coalesce(v_sold, 0)
            USING ERRCODE = 'DWI11';
    END IF;
    RETURN NULL;
END
$$;

CREATE CONSTRAINT TRIGGER trg_i11_refund_limit
    AFTER INSERT OR UPDATE ON pos.receipt_line
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION pos.tg_i11_refund_limit();
