CREATE SCHEMA wms;

CREATE TABLE wms.supplier (
    supplier_id   bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    supplier_bk   text        NOT NULL,
    supplier_name text        NOT NULL,
    country       char(2)     NOT NULL,
    tax_id        text,
    deleted_at    timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    created_by    text        NOT NULL DEFAULT current_user,
    CONSTRAINT uq_supplier_bk        UNIQUE (supplier_bk),
    CONSTRAINT ck_supplier_bk_format CHECK (supplier_bk ~ '^SUP-[0-9]{3}$'),
    CONSTRAINT ck_supplier_country   CHECK (country ~ '^[A-Z]{2}$')
);

CALL util.add_std_triggers('wms.supplier', 'supplier_bk');

CREATE TABLE wms.location (
    location_id   bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    location_type text        NOT NULL,
    location_bk   text        NOT NULL,
    location_name text        NOT NULL,
    region        text        NOT NULL,
    city          text        NOT NULL,
    address       text,
    opened_at     date        NOT NULL,
    closed_at     date,
    deleted_at    timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    created_by    text        NOT NULL DEFAULT current_user,
    CONSTRAINT uq_location_bk        UNIQUE (location_bk),
    CONSTRAINT uq_location_id_type   UNIQUE (location_id, location_type),
    CONSTRAINT ck_location_type      CHECK (location_type IN ('dc', 'pharmacy')),
    CONSTRAINT ck_location_bk_format CHECK (
        (location_type = 'dc'       AND location_bk ~ '^DC-[0-9]{2}$')
     OR (location_type = 'pharmacy' AND location_bk ~ '^PH-[0-9]{4}$')
    ),
    CONSTRAINT ck_location_region    CHECK (region ~ '^RU-[A-Z]{2,3}$'),
    CONSTRAINT ck_location_interval  CHECK (closed_at IS NULL OR closed_at >= opened_at)
);

CALL util.add_std_triggers('wms.location', 'location_bk');

CREATE TABLE wms.batch (
    batch_id          bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    batch_bk          text        NOT NULL,
    sku               text        NOT NULL,
    series_no         text        NOT NULL,
    manufactured_date date        NOT NULL,
    expiry_date       date        NOT NULL,
    received_at       timestamptz NOT NULL,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    created_by        text        NOT NULL DEFAULT current_user,
    CONSTRAINT uq_batch_bk                UNIQUE (batch_bk),
    CONSTRAINT uq_batch_sku_series        UNIQUE (sku, series_no),
    CONSTRAINT ck_batch_bk_format         CHECK (batch_bk ~ '^BATCH-[0-9]{4}-[0-9]{5}$'),
    CONSTRAINT ck_batch_sku_format        CHECK (sku ~ '^SKU-[0-9]{6}$'),
    CONSTRAINT ck_batch_shelf_life        CHECK (expiry_date > manufactured_date),
    CONSTRAINT ck_batch_manufactured_before_receipt CHECK (manufactured_date <= (received_at AT TIME ZONE 'UTC')::date),
    CONSTRAINT ck_batch_i9_not_expired_on_receipt   CHECK (expiry_date >= (received_at AT TIME ZONE 'UTC')::date)
);

CALL util.add_std_triggers('wms.batch', 'batch_bk');

CREATE TABLE wms.purchase_order (
    purchase_id      bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    purchase_bk      text        NOT NULL,
    supplier_id      bigint      NOT NULL REFERENCES wms.supplier (supplier_id),
    dc_location_id   bigint      NOT NULL,
    dc_location_type text        NOT NULL DEFAULT 'dc',
    ordered_at       timestamptz NOT NULL,
    expected_at      timestamptz,
    status           text        NOT NULL,
    currency         char(3)     NOT NULL DEFAULT 'RUB',
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now(),
    created_by       text        NOT NULL DEFAULT current_user,
    CONSTRAINT uq_purchase_order_bk        UNIQUE (purchase_bk),
    CONSTRAINT ck_purchase_order_bk_format CHECK (purchase_bk ~ '^PO-[0-9]{4}-[0-9]{5}$'),
    CONSTRAINT ck_purchase_order_dc_type   CHECK (dc_location_type = 'dc'),
    CONSTRAINT fk_purchase_order_dc        FOREIGN KEY (dc_location_id, dc_location_type)
                                           REFERENCES wms.location (location_id, location_type),
    CONSTRAINT ck_purchase_order_status    CHECK (status IN ('ordered', 'partially_received', 'received', 'cancelled')),
    CONSTRAINT ck_purchase_order_expected  CHECK (expected_at IS NULL OR expected_at >= ordered_at),
    CONSTRAINT ck_purchase_order_currency  CHECK (currency ~ '^[A-Z]{3}$')
);

CREATE INDEX ix_purchase_order_supplier ON wms.purchase_order (supplier_id);

CALL util.add_std_triggers('wms.purchase_order', 'purchase_bk');

CREATE TABLE wms.purchase_line (
    purchase_id bigint        NOT NULL REFERENCES wms.purchase_order (purchase_id),
    line_no     smallint      NOT NULL,
    sku         text          NOT NULL,
    quantity    numeric(12,3) NOT NULL,
    unit_cost   numeric(12,2) NOT NULL,
    line_cost   numeric(14,2) NOT NULL,
    batch_id    bigint        REFERENCES wms.batch (batch_id),
    received_at timestamptz,
    created_at  timestamptz   NOT NULL DEFAULT now(),
    updated_at  timestamptz   NOT NULL DEFAULT now(),
    created_by  text          NOT NULL DEFAULT current_user,
    PRIMARY KEY (purchase_id, line_no),
    CONSTRAINT ck_purchase_line_no         CHECK (line_no > 0),
    CONSTRAINT ck_purchase_line_sku_format CHECK (sku ~ '^SKU-[0-9]{6}$'),
    CONSTRAINT ck_purchase_line_quantity   CHECK (quantity > 0),
    CONSTRAINT ck_purchase_line_unit_cost  CHECK (unit_cost >= 0),
    CONSTRAINT ck_purchase_line_cost       CHECK (line_cost = quantity * unit_cost),
    CONSTRAINT ck_purchase_line_received   CHECK ((batch_id IS NULL) = (received_at IS NULL))
);

CREATE INDEX ix_purchase_line_batch ON wms.purchase_line (batch_id) WHERE batch_id IS NOT NULL;
CREATE INDEX ix_purchase_line_sku   ON wms.purchase_line (sku);

CREATE FUNCTION wms.tg_purchase_line_validate() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_batch_sku text;
BEGIN
    IF NEW.batch_id IS NOT NULL THEN
        SELECT b.sku INTO v_batch_sku FROM wms.batch b WHERE b.batch_id = NEW.batch_id;
        IF v_batch_sku IS DISTINCT FROM NEW.sku THEN
            RAISE EXCEPTION 'purchase line sku % does not match batch sku %', NEW.sku, v_batch_sku
                USING ERRCODE = 'DWX06';
        END IF;
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER trg_purchase_line_validate
    BEFORE INSERT OR UPDATE OF sku, batch_id ON wms.purchase_line
    FOR EACH ROW EXECUTE FUNCTION wms.tg_purchase_line_validate();

CALL util.add_std_triggers('wms.purchase_line');
CREATE TRIGGER trg_restrict_update
    BEFORE UPDATE ON wms.purchase_line
    FOR EACH ROW EXECUTE FUNCTION util.tg_restrict_update('batch_id', 'received_at');

CREATE TABLE wms.transfer_order (
    transfer_order_id  bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    transfer_order_bk  text        NOT NULL,
    src_location_id    bigint      NOT NULL,
    src_location_type  text        NOT NULL DEFAULT 'dc',
    dst_location_id    bigint      NOT NULL,
    dst_location_type  text        NOT NULL DEFAULT 'pharmacy',
    ordered_at         timestamptz NOT NULL,
    planned_arrival_at timestamptz NOT NULL,
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now(),
    created_by         text        NOT NULL DEFAULT current_user,
    CONSTRAINT uq_transfer_order_bk        UNIQUE (transfer_order_bk),
    CONSTRAINT ck_transfer_order_bk_format CHECK (transfer_order_bk ~ '^TO-[0-9]{8}-[0-9]{4}$'),
    CONSTRAINT ck_transfer_order_src_type  CHECK (src_location_type = 'dc'),
    CONSTRAINT ck_transfer_order_dst_type  CHECK (dst_location_type = 'pharmacy'),
    CONSTRAINT fk_transfer_order_src       FOREIGN KEY (src_location_id, src_location_type)
                                           REFERENCES wms.location (location_id, location_type),
    CONSTRAINT fk_transfer_order_dst       FOREIGN KEY (dst_location_id, dst_location_type)
                                           REFERENCES wms.location (location_id, location_type),
    CONSTRAINT ck_transfer_order_planned   CHECK (planned_arrival_at >= ordered_at)
);

CREATE INDEX ix_transfer_order_dst ON wms.transfer_order (dst_location_id);

CALL util.add_std_triggers('wms.transfer_order', 'transfer_order_bk');

CREATE TABLE wms.movement (
    movement_id       bigint        GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    movement_bk       text          NOT NULL,
    movement_type     text          NOT NULL,
    batch_id          bigint        NOT NULL REFERENCES wms.batch (batch_id),
    qty               numeric(12,3) NOT NULL,
    src_type          text,
    src_location_id   bigint,
    supplier_id       bigint        REFERENCES wms.supplier (supplier_id),
    dst_type          text,
    dst_location_id   bigint,
    transfer_order_id bigint        REFERENCES wms.transfer_order (transfer_order_id),
    source_doc_bk     text,
    writeoff_reason   text,
    dispatched_at     timestamptz,
    moved_at          timestamptz   NOT NULL,
    created_at        timestamptz   NOT NULL DEFAULT now(),
    updated_at        timestamptz   NOT NULL DEFAULT now(),
    created_by        text          NOT NULL DEFAULT current_user,
    CONSTRAINT uq_movement_bk        UNIQUE (movement_bk),
    CONSTRAINT ck_movement_bk_format CHECK (movement_bk ~ '^MOV-[0-9]{8}-[0-9]{6}$'),
    CONSTRAINT ck_movement_type      CHECK (movement_type IN ('receipt', 'transfer', 'sale_writeoff', 'return', 'writeoff')),
    CONSTRAINT ck_movement_qty       CHECK (qty > 0),
    CONSTRAINT ck_movement_src_type  CHECK (src_type IN ('dc', 'pharmacy', 'supplier')),
    CONSTRAINT ck_movement_dst_type  CHECK (dst_type IN ('dc', 'pharmacy', 'customer')),
    CONSTRAINT ck_movement_src_ref   CHECK (coalesce(src_type IN ('dc', 'pharmacy'), false) = (src_location_id IS NOT NULL)),
    CONSTRAINT ck_movement_dst_ref   CHECK (coalesce(dst_type IN ('dc', 'pharmacy'), false) = (dst_location_id IS NOT NULL)),
    CONSTRAINT ck_movement_src_ne_dst CHECK (src_location_id <> dst_location_id),
    CONSTRAINT fk_movement_src_location FOREIGN KEY (src_location_id, src_type)
                                        REFERENCES wms.location (location_id, location_type),
    CONSTRAINT fk_movement_dst_location FOREIGN KEY (dst_location_id, dst_type)
                                        REFERENCES wms.location (location_id, location_type),
    CONSTRAINT ck_movement_writeoff_reason CHECK (writeoff_reason IN ('expired', 'damaged', 'recall')),
    CONSTRAINT ck_movement_supplier  CHECK (supplier_id IS NULL OR movement_type IN ('receipt', 'return')),
    CONSTRAINT ck_movement_shape     CHECK (coalesce(
        (movement_type = 'receipt'
            AND src_type = 'supplier' AND supplier_id IS NOT NULL AND dst_type = 'dc')
     OR (movement_type = 'transfer'
            AND src_type IN ('dc', 'pharmacy') AND dst_type IN ('dc', 'pharmacy'))
     OR (movement_type = 'sale_writeoff'
            AND src_type = 'pharmacy' AND dst_type = 'customer')
     OR (movement_type = 'return'
            AND ((src_type = 'pharmacy' AND dst_type = 'dc')
              OR (src_type = 'dc' AND dst_type IS NULL AND supplier_id IS NOT NULL)))
     OR (movement_type = 'writeoff'
            AND src_type IN ('dc', 'pharmacy') AND dst_type IS NULL AND writeoff_reason IS NOT NULL),
        false)),
    CONSTRAINT ck_movement_dispatch  CHECK (dispatched_at IS NULL OR dispatched_at <= moved_at)
);

CREATE INDEX ix_movement_batch          ON wms.movement (batch_id);
CREATE INDEX ix_movement_moved_at       ON wms.movement (moved_at);
CREATE INDEX ix_movement_src_location   ON wms.movement (src_location_id) WHERE src_location_id IS NOT NULL;
CREATE INDEX ix_movement_dst_location   ON wms.movement (dst_location_id) WHERE dst_location_id IS NOT NULL;
CREATE INDEX ix_movement_transfer_order ON wms.movement (transfer_order_id) WHERE transfer_order_id IS NOT NULL;

CREATE TABLE wms.stock (
    location_id      bigint        NOT NULL REFERENCES wms.location (location_id),
    batch_id         bigint        NOT NULL REFERENCES wms.batch (batch_id),
    qty_on_hand      numeric(12,3) NOT NULL,
    last_movement_id bigint        REFERENCES wms.movement (movement_id),
    created_at       timestamptz   NOT NULL DEFAULT now(),
    updated_at       timestamptz   NOT NULL DEFAULT now(),
    created_by       text          NOT NULL DEFAULT current_user,
    PRIMARY KEY (location_id, batch_id),
    CONSTRAINT ck_stock_i7_non_negative CHECK (qty_on_hand >= 0)
);

CREATE INDEX ix_stock_batch ON wms.stock (batch_id);

CREATE FUNCTION wms.tg_movement_validate() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_expiry date;
BEGIN
    SELECT b.expiry_date INTO v_expiry FROM wms.batch b WHERE b.batch_id = NEW.batch_id;
    IF NEW.movement_type IN ('receipt', 'transfer', 'sale_writeoff')
       AND (NEW.moved_at AT TIME ZONE 'UTC')::date > v_expiry THEN
        RAISE EXCEPTION 'batch_id % expired on %, % at % is not allowed',
            NEW.batch_id, v_expiry, NEW.movement_type, NEW.moved_at
            USING ERRCODE = 'DWX07';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER trg_movement_validate
    BEFORE INSERT ON wms.movement
    FOR EACH ROW EXECUTE FUNCTION wms.tg_movement_validate();

CREATE FUNCTION wms.tg_movement_apply_stock() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.src_location_id IS NOT NULL THEN
        UPDATE wms.stock
           SET qty_on_hand = qty_on_hand - NEW.qty,
               last_movement_id = NEW.movement_id
         WHERE location_id = NEW.src_location_id
           AND batch_id = NEW.batch_id;
        IF NOT FOUND THEN
            INSERT INTO wms.stock (location_id, batch_id, qty_on_hand, last_movement_id)
            VALUES (NEW.src_location_id, NEW.batch_id, -NEW.qty, NEW.movement_id);
        END IF;
    END IF;

    IF NEW.dst_location_id IS NOT NULL THEN
        INSERT INTO wms.stock AS s (location_id, batch_id, qty_on_hand, last_movement_id)
        VALUES (NEW.dst_location_id, NEW.batch_id, NEW.qty, NEW.movement_id)
        ON CONFLICT (location_id, batch_id) DO UPDATE
           SET qty_on_hand = s.qty_on_hand + EXCLUDED.qty_on_hand,
               last_movement_id = EXCLUDED.last_movement_id;
    END IF;
    RETURN NULL;
END
$$;

CREATE TRIGGER trg_movement_apply_stock
    AFTER INSERT ON wms.movement
    FOR EACH ROW EXECUTE FUNCTION wms.tg_movement_apply_stock();

CALL util.add_std_triggers('wms.movement', 'movement_bk');
CREATE TRIGGER trg_restrict_update
    BEFORE UPDATE ON wms.movement
    FOR EACH ROW EXECUTE FUNCTION util.tg_restrict_update();

CALL util.add_std_triggers('wms.stock');
