CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE SCHEMA crm;

CREATE TABLE crm.loyalty_level (
    level_code       text          PRIMARY KEY,
    level_name       text          NOT NULL,
    rank_no          smallint      NOT NULL UNIQUE,
    discount_pct     numeric(5,2)  NOT NULL,
    min_annual_spend numeric(14,2) NOT NULL,
    currency         char(3)       NOT NULL DEFAULT 'RUB',
    deleted_at       timestamptz,
    created_at       timestamptz   NOT NULL DEFAULT now(),
    updated_at       timestamptz   NOT NULL DEFAULT now(),
    created_by       text          NOT NULL DEFAULT current_user,
    CONSTRAINT ck_loyalty_level_code     CHECK (level_code ~ '^[a-z]+$'),
    CONSTRAINT ck_loyalty_level_discount CHECK (discount_pct BETWEEN 0 AND 100),
    CONSTRAINT ck_loyalty_level_spend    CHECK (min_annual_spend >= 0),
    CONSTRAINT ck_loyalty_level_currency CHECK (currency ~ '^[A-Z]{3}$')
);

INSERT INTO crm.loyalty_level (level_code, level_name, rank_no, discount_pct, min_annual_spend) VALUES
    ('basic',    'Базовый', 1, 0,  0),
    ('silver',   'Серебро', 2, 3, 10000),
    ('gold',     'Золото',  3, 5, 30000),
    ('platinum', 'Платина', 4, 7, 70000);

CREATE TABLE crm.customer (
    customer_id   bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_bk   text        NOT NULL,
    last_name     text,
    first_name    text,
    middle_name   text,
    birth_date    date,
    sex           char(1),
    phone         text,
    email         text,
    city          text,
    region        text,
    registered_at timestamptz NOT NULL,
    deleted_at    timestamptz,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    created_by    text        NOT NULL DEFAULT current_user,
    CONSTRAINT uq_customer_bk              UNIQUE (customer_bk),
    CONSTRAINT ck_customer_bk_format       CHECK (customer_bk ~ '^CUST-[0-9]{7}$'),
    CONSTRAINT ck_customer_sex             CHECK (sex IN ('M', 'F')),
    CONSTRAINT ck_customer_birth_date      CHECK (birth_date > DATE '1900-01-01'),
    CONSTRAINT ck_customer_phone_format    CHECK (phone ~ '^\+7[0-9]{10}$'),
    CONSTRAINT ck_customer_email_format    CHECK (email ~ '^[^@[:space:]]+@[^@[:space:]]+\.[a-z]{2,}$'),
    CONSTRAINT ck_customer_region_format   CHECK (region ~ '^RU-[A-Z]{2,3}$'),
    CONSTRAINT ck_customer_erased_contacts CHECK (
        deleted_at IS NULL
        OR (last_name IS NULL AND first_name IS NULL AND middle_name IS NULL
            AND birth_date IS NULL AND phone IS NULL AND email IS NULL)
    )
);

CREATE UNIQUE INDEX uq_customer_phone_active ON crm.customer (phone) WHERE deleted_at IS NULL;

CREATE FUNCTION crm.tg_customer_erase() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF OLD.deleted_at IS NOT NULL AND NEW.deleted_at IS NULL THEN
            RAISE EXCEPTION 'customer % was erased on request, restore is not allowed', OLD.customer_bk
                USING ERRCODE = 'DWX08';
        END IF;
    END IF;
    IF NEW.deleted_at IS NOT NULL THEN
        NEW.last_name   := NULL;
        NEW.first_name  := NULL;
        NEW.middle_name := NULL;
        NEW.birth_date  := NULL;
        NEW.phone       := NULL;
        NEW.email       := NULL;
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER trg_customer_erase
    BEFORE INSERT OR UPDATE ON crm.customer
    FOR EACH ROW EXECUTE FUNCTION crm.tg_customer_erase();

CALL util.add_std_triggers('crm.customer', 'customer_bk');

CREATE TABLE crm.customer_change_log (
    change_id   bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id bigint      NOT NULL REFERENCES crm.customer (customer_id),
    attr_name   text        NOT NULL,
    old_value   text,
    new_value   text,
    changed_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    created_by  text        NOT NULL DEFAULT current_user,
    CONSTRAINT ck_customer_change_log_attr CHECK (attr_name IN ('city', 'region'))
);

CREATE INDEX ix_customer_change_log_customer ON crm.customer_change_log (customer_id, changed_at);

CREATE FUNCTION crm.tg_customer_log_changes() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.city IS DISTINCT FROM OLD.city THEN
        INSERT INTO crm.customer_change_log (customer_id, attr_name, old_value, new_value)
        VALUES (NEW.customer_id, 'city', OLD.city, NEW.city);
    END IF;
    IF NEW.region IS DISTINCT FROM OLD.region THEN
        INSERT INTO crm.customer_change_log (customer_id, attr_name, old_value, new_value)
        VALUES (NEW.customer_id, 'region', OLD.region, NEW.region);
    END IF;
    RETURN NULL;
END
$$;

CREATE TRIGGER trg_customer_log_changes
    AFTER UPDATE OF city, region ON crm.customer
    FOR EACH ROW EXECUTE FUNCTION crm.tg_customer_log_changes();

CALL util.add_std_triggers('crm.customer_change_log');
CREATE TRIGGER trg_restrict_update
    BEFORE UPDATE ON crm.customer_change_log
    FOR EACH ROW EXECUTE FUNCTION util.tg_restrict_update();

CREATE TABLE crm.customer_level_history (
    level_hist_id bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id   bigint      NOT NULL REFERENCES crm.customer (customer_id),
    level_code    text        NOT NULL REFERENCES crm.loyalty_level (level_code),
    valid_from    timestamptz NOT NULL,
    valid_to      timestamptz,
    is_current    boolean     GENERATED ALWAYS AS (valid_to IS NULL) STORED,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    created_by    text        NOT NULL DEFAULT current_user,
    CONSTRAINT uq_customer_level_history_nk       UNIQUE (customer_id, valid_from),
    CONSTRAINT ck_customer_level_history_interval CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE UNIQUE INDEX uq_customer_level_history_current
    ON crm.customer_level_history (customer_id) WHERE is_current;

ALTER TABLE crm.customer_level_history
    ADD CONSTRAINT ex_customer_level_history_overlap
    EXCLUDE USING gist (customer_id WITH =, tstzrange(valid_from, valid_to, '[)') WITH &&);

CALL util.add_std_triggers('crm.customer_level_history');
CREATE TRIGGER trg_restrict_update
    BEFORE UPDATE ON crm.customer_level_history
    FOR EACH ROW EXECUTE FUNCTION util.tg_restrict_update('valid_to', 'is_current');

CREATE TABLE crm.consent (
    consent_id   bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    consent_bk   text        NOT NULL,
    customer_id  bigint      NOT NULL REFERENCES crm.customer (customer_id),
    consent_type text        NOT NULL,
    channel      text        NOT NULL,
    granted_at   timestamptz NOT NULL,
    revoked_at   timestamptz,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    created_by   text        NOT NULL DEFAULT current_user,
    CONSTRAINT uq_consent_bk        UNIQUE (consent_bk),
    CONSTRAINT ck_consent_bk_format CHECK (consent_bk ~ '^CONS-[0-9]{8}$'),
    CONSTRAINT ck_consent_type      CHECK (consent_type IN ('personal_data', 'marketing')),
    CONSTRAINT ck_consent_channel   CHECK (channel IN ('pharmacy', 'web', 'app')),
    CONSTRAINT ck_consent_interval  CHECK (revoked_at IS NULL OR revoked_at > granted_at)
);

CREATE UNIQUE INDEX uq_consent_one_active
    ON crm.consent (customer_id, consent_type) WHERE revoked_at IS NULL;

ALTER TABLE crm.consent
    ADD CONSTRAINT ex_consent_overlap
    EXCLUDE USING gist (customer_id WITH =, consent_type WITH =, tstzrange(granted_at, revoked_at, '[)') WITH &&);

CALL util.add_std_triggers('crm.consent', 'consent_bk');
CREATE TRIGGER trg_restrict_update
    BEFORE UPDATE ON crm.consent
    FOR EACH ROW EXECUTE FUNCTION util.tg_restrict_update('revoked_at');

CREATE TABLE crm.loyalty_card (
    card_id       bigint        GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    card_bk       text          NOT NULL,
    customer_id   bigint        NOT NULL REFERENCES crm.customer (customer_id),
    issued_at     timestamptz   NOT NULL,
    closed_at     timestamptz,
    status        text          NOT NULL,
    bonus_balance numeric(12,2) NOT NULL DEFAULT 0,
    created_at    timestamptz   NOT NULL DEFAULT now(),
    updated_at    timestamptz   NOT NULL DEFAULT now(),
    created_by    text          NOT NULL DEFAULT current_user,
    CONSTRAINT uq_loyalty_card_bk          UNIQUE (card_bk),
    CONSTRAINT ck_loyalty_card_bk_format   CHECK (card_bk ~ '^CARD-[0-9]{8}$'),
    CONSTRAINT ck_loyalty_card_status      CHECK (status IN ('active', 'blocked', 'closed')),
    CONSTRAINT ck_loyalty_card_closed      CHECK ((status = 'closed') = (closed_at IS NOT NULL)),
    CONSTRAINT ck_loyalty_card_interval    CHECK (closed_at IS NULL OR closed_at >= issued_at),
    CONSTRAINT ck_loyalty_card_balance     CHECK (bonus_balance >= 0)
);

CREATE UNIQUE INDEX uq_loyalty_card_one_active ON crm.loyalty_card (customer_id) WHERE status = 'active';
CREATE INDEX ix_loyalty_card_customer ON crm.loyalty_card (customer_id);

CALL util.add_std_triggers('crm.loyalty_card', 'card_bk');
CALL util.add_std_triggers('crm.loyalty_level', 'level_code');
