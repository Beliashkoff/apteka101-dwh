CREATE SCHEMA util;

CREATE FUNCTION util.tg_touch_updated_at() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := clock_timestamp();
    RETURN NEW;
END
$$;

CREATE FUNCTION util.tg_bk_immutable() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_old text := to_jsonb(OLD) ->> TG_ARGV[0];
    v_new text := to_jsonb(NEW) ->> TG_ARGV[0];
BEGIN
    IF v_new IS DISTINCT FROM v_old THEN
        RAISE EXCEPTION 'I2: business key %.%.% is immutable (% -> %)',
            TG_TABLE_SCHEMA, TG_TABLE_NAME, TG_ARGV[0], v_old, v_new
            USING ERRCODE = 'DWI02';
    END IF;
    RETURN NEW;
END
$$;

CREATE FUNCTION util.tg_forbid_delete() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'physical DELETE from %.% is forbidden, use soft delete (deleted_at) or a correcting document',
        TG_TABLE_SCHEMA, TG_TABLE_NAME
        USING ERRCODE = 'DWX01';
END
$$;

CREATE FUNCTION util.tg_restrict_update() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    v_mutable text[] := TG_ARGV || ARRAY['updated_at'];
BEGIN
    IF (to_jsonb(NEW) - v_mutable) IS DISTINCT FROM (to_jsonb(OLD) - v_mutable) THEN
        RAISE EXCEPTION '%.%: only [%] may be updated, the row is a historical fact',
            TG_TABLE_SCHEMA, TG_TABLE_NAME, array_to_string(v_mutable, ', ')
            USING ERRCODE = 'DWX03';
    END IF;
    RETURN NEW;
END
$$;

CREATE PROCEDURE util.add_std_triggers(
    p_table         regclass,
    p_bk            text    DEFAULT NULL,
    p_forbid_delete boolean DEFAULT true
)
LANGUAGE plpgsql AS $$
BEGIN
    EXECUTE format(
        'CREATE TRIGGER trg_touch_updated_at BEFORE UPDATE ON %s '
        'FOR EACH ROW EXECUTE FUNCTION util.tg_touch_updated_at()', p_table);
    IF p_bk IS NOT NULL THEN
        EXECUTE format(
            'CREATE TRIGGER trg_bk_immutable BEFORE UPDATE OF %I ON %s '
            'FOR EACH ROW EXECUTE FUNCTION util.tg_bk_immutable(%L)', p_bk, p_table, p_bk);
    END IF;
    IF p_forbid_delete THEN
        EXECUTE format(
            'CREATE TRIGGER trg_no_delete BEFORE DELETE ON %s '
            'FOR EACH ROW EXECUTE FUNCTION util.tg_forbid_delete()', p_table);
    END IF;
END
$$;

CREATE TABLE util.schema_migration (
    version    text        PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now(),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    created_by text        NOT NULL DEFAULT current_user
);

CREATE TABLE util.seed_run (
    run_no     integer     PRIMARY KEY,
    mode       text        NOT NULL,
    seed       bigint      NOT NULL,
    receipts   integer,
    first_day  date        NOT NULL,
    last_day   date        NOT NULL,
    applied_at timestamptz NOT NULL DEFAULT now(),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    created_by text        NOT NULL DEFAULT current_user,
    CONSTRAINT ck_seed_run_mode CHECK (
        (mode = 'base' AND run_no = 0 AND receipts IS NULL)
     OR (mode = 'delta' AND run_no > 0 AND receipts IS NOT NULL AND receipts > 0)
    ),
    CONSTRAINT ck_seed_run_days CHECK (last_day >= first_day)
);

CALL util.add_std_triggers('util.schema_migration', NULL, false);
CALL util.add_std_triggers('util.seed_run', NULL, false);
