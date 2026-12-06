CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE SCHEMA catalog;

CREATE TABLE catalog.category (
    category_code text        PRIMARY KEY,
    category_name text        NOT NULL,
    deleted_at    timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    created_by    text        NOT NULL DEFAULT current_user,
    CONSTRAINT ck_category_code CHECK (category_code IN ('rx', 'otc', 'supplement', 'device', 'cosmetics'))
);

INSERT INTO catalog.category (category_code, category_name) VALUES
    ('rx',         'Рецептурные препараты'),
    ('otc',        'Безрецептурные препараты'),
    ('supplement', 'БАД'),
    ('device',     'Медицинские изделия'),
    ('cosmetics',  'Косметика');

CALL util.add_std_triggers('catalog.category', 'category_code');

CREATE TABLE catalog.drug_form (
    form_code  text        PRIMARY KEY,
    form_name  text        NOT NULL UNIQUE,
    deleted_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    created_by text        NOT NULL DEFAULT current_user,
    CONSTRAINT ck_drug_form_code CHECK (form_code ~ '^[a-z_]+$')
);

INSERT INTO catalog.drug_form (form_code, form_name) VALUES
    ('tablet',      'таблетки'),
    ('capsule',     'капсулы'),
    ('solution',    'раствор'),
    ('injection',   'раствор для инъекций'),
    ('syrup',       'сироп'),
    ('drops',       'капли'),
    ('spray',       'спрей'),
    ('ointment',    'мазь'),
    ('cream',       'крем'),
    ('gel',         'гель'),
    ('powder',      'порошок'),
    ('suppository', 'суппозитории');

CALL util.add_std_triggers('catalog.drug_form', 'form_code');

CREATE TABLE catalog.manufacturer (
    manufacturer_id   bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    manufacturer_bk   text        NOT NULL,
    manufacturer_name text        NOT NULL,
    country           char(2)     NOT NULL,
    deleted_at        timestamptz,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    created_by        text        NOT NULL DEFAULT current_user,
    CONSTRAINT uq_manufacturer_bk        UNIQUE (manufacturer_bk),
    CONSTRAINT ck_manufacturer_bk_format CHECK (manufacturer_bk ~ '^MFR-[0-9]{4}$'),
    CONSTRAINT ck_manufacturer_country   CHECK (country ~ '^[A-Z]{2}$')
);

CALL util.add_std_triggers('catalog.manufacturer', 'manufacturer_bk');

CREATE TABLE catalog.inn (
    inn_id     bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    inn_bk     text        NOT NULL,
    inn_name   text        NOT NULL,
    deleted_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    created_by text        NOT NULL DEFAULT current_user,
    CONSTRAINT uq_inn_bk        UNIQUE (inn_bk),
    CONSTRAINT uq_inn_name      UNIQUE (inn_name),
    CONSTRAINT ck_inn_bk_format CHECK (inn_bk ~ '^INN-[0-9]{5}$')
);

CALL util.add_std_triggers('catalog.inn', 'inn_bk');

CREATE TABLE catalog.sku (
    sku_id          bigint        GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sku             text          NOT NULL,
    manufacturer_id bigint        NOT NULL REFERENCES catalog.manufacturer (manufacturer_id),
    form_code       text          REFERENCES catalog.drug_form (form_code),
    pack_qty        numeric(10,2) NOT NULL,
    is_vital        boolean       NOT NULL DEFAULT false,
    vital_price_cap numeric(12,2),
    deleted_at      timestamptz,
    created_at      timestamptz   NOT NULL DEFAULT now(),
    updated_at      timestamptz   NOT NULL DEFAULT now(),
    created_by      text          NOT NULL DEFAULT current_user,
    CONSTRAINT uq_sku_bk         UNIQUE (sku),
    CONSTRAINT ck_sku_bk_format  CHECK (sku ~ '^SKU-[0-9]{6}$'),
    CONSTRAINT ck_sku_pack_qty   CHECK (pack_qty > 0),
    CONSTRAINT ck_sku_vital_cap  CHECK (vital_price_cap IS NULL OR (is_vital AND vital_price_cap > 0))
);

CREATE INDEX ix_sku_manufacturer ON catalog.sku (manufacturer_id);

CALL util.add_std_triggers('catalog.sku', 'sku');

CREATE TABLE catalog.sku_inn (
    sku_id       bigint      NOT NULL REFERENCES catalog.sku (sku_id),
    inn_id       bigint      NOT NULL REFERENCES catalog.inn (inn_id),
    inn_position smallint    NOT NULL,
    dosage       text,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    created_by   text        NOT NULL DEFAULT current_user,
    PRIMARY KEY (sku_id, inn_id),
    CONSTRAINT uq_sku_inn_position UNIQUE (sku_id, inn_position),
    CONSTRAINT ck_sku_inn_position CHECK (inn_position > 0)
);

CREATE INDEX ix_sku_inn_inn ON catalog.sku_inn (inn_id);

CALL util.add_std_triggers('catalog.sku_inn');

CREATE TABLE catalog.sku_version (
    sku_version_id bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sku_id         bigint      NOT NULL REFERENCES catalog.sku (sku_id),
    sku_name       text        NOT NULL,
    category_code  text        NOT NULL REFERENCES catalog.category (category_code),
    is_rx          boolean     NOT NULL,
    valid_from     timestamptz NOT NULL,
    valid_to       timestamptz,
    is_current     boolean     GENERATED ALWAYS AS (valid_to IS NULL) STORED,
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now(),
    created_by     text        NOT NULL DEFAULT current_user,
    CONSTRAINT uq_sku_version_nk        UNIQUE (sku_id, valid_from),
    CONSTRAINT ck_sku_version_interval  CHECK (valid_to IS NULL OR valid_to > valid_from),
    CONSTRAINT ck_sku_version_rx_matches_category CHECK (is_rx = (category_code = 'rx'))
);

CREATE UNIQUE INDEX uq_sku_version_current ON catalog.sku_version (sku_id) WHERE is_current;

ALTER TABLE catalog.sku_version
    ADD CONSTRAINT ex_sku_version_overlap
    EXCLUDE USING gist (sku_id WITH =, tstzrange(valid_from, valid_to, '[)') WITH &&);

CALL util.add_std_triggers('catalog.sku_version');
CREATE TRIGGER trg_restrict_update
    BEFORE UPDATE ON catalog.sku_version
    FOR EACH ROW EXECUTE FUNCTION util.tg_restrict_update('valid_to', 'is_current');

CREATE TABLE catalog.price (
    price_id    bigint        GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sku_id      bigint        NOT NULL REFERENCES catalog.sku (sku_id),
    price_scope text          NOT NULL,
    scope_bk    text          NOT NULL,
    price       numeric(12,2) NOT NULL,
    currency    char(3)       NOT NULL DEFAULT 'RUB',
    valid_from  timestamptz   NOT NULL,
    valid_to    timestamptz,
    is_current  boolean       GENERATED ALWAYS AS (valid_to IS NULL) STORED,
    created_at  timestamptz   NOT NULL DEFAULT now(),
    updated_at  timestamptz   NOT NULL DEFAULT now(),
    created_by  text          NOT NULL DEFAULT current_user,
    CONSTRAINT uq_price_nk         UNIQUE (sku_id, price_scope, scope_bk, valid_from),
    CONSTRAINT ck_price_scope      CHECK (
        (price_scope = 'chain'    AND scope_bk = 'ALL')
     OR (price_scope = 'region'   AND scope_bk ~ '^RU-[A-Z]{2,3}$')
     OR (price_scope = 'pharmacy' AND scope_bk ~ '^PH-[0-9]{4}$')
    ),
    CONSTRAINT ck_price_positive   CHECK (price > 0),
    CONSTRAINT ck_price_currency   CHECK (currency ~ '^[A-Z]{3}$'),
    CONSTRAINT ck_price_interval   CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE UNIQUE INDEX uq_price_i6_single_current
    ON catalog.price (sku_id, price_scope, scope_bk) WHERE is_current;

ALTER TABLE catalog.price
    ADD CONSTRAINT ex_price_i5_no_overlap
    EXCLUDE USING gist (
        sku_id      WITH =,
        price_scope WITH =,
        scope_bk    WITH =,
        tstzrange(valid_from, valid_to, '[)') WITH &&
    );

CREATE FUNCTION catalog.tg_price_vital_cap() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_cap numeric;
BEGIN
    SELECT s.vital_price_cap INTO v_cap
      FROM catalog.sku s
     WHERE s.sku_id = NEW.sku_id AND s.is_vital;
    IF v_cap IS NOT NULL AND NEW.price > v_cap THEN
        RAISE EXCEPTION 'price % exceeds the state cap % for vital sku_id %', NEW.price, v_cap, NEW.sku_id
            USING ERRCODE = 'DWX02';
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER trg_price_vital_cap
    BEFORE INSERT OR UPDATE OF price, sku_id ON catalog.price
    FOR EACH ROW EXECUTE FUNCTION catalog.tg_price_vital_cap();

CALL util.add_std_triggers('catalog.price');
CREATE TRIGGER trg_restrict_update
    BEFORE UPDATE ON catalog.price
    FOR EACH ROW EXECUTE FUNCTION util.tg_restrict_update('valid_to', 'is_current');
