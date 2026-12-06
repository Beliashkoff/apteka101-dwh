CREATE SCHEMA contract;

CREATE VIEW contract.v_customer AS
SELECT
    c.customer_bk,
    extract(year FROM c.birth_date)::int                    AS birth_year,
    c.sex::text                                             AS sex,
    c.city,
    c.region,
    lvl.level_code                                          AS loyalty_level,
    coalesce(mkt.is_active, false)                          AS marketing_opt_in,
    c.registered_at,
    greatest(c.updated_at, lvl.updated_at, mkt.updated_at)  AS updated_at
FROM crm.customer c
LEFT JOIN crm.customer_level_history lvl
       ON lvl.customer_id = c.customer_id
      AND lvl.is_current
LEFT JOIN LATERAL (
    SELECT bool_or(cs.revoked_at IS NULL) AS is_active,
           max(cs.updated_at)             AS updated_at
      FROM crm.consent cs
     WHERE cs.customer_id = c.customer_id
       AND cs.consent_type = 'marketing'
) mkt ON true
WHERE c.deleted_at IS NULL;

CREATE VIEW contract.v_loyalty_card AS
SELECT
    k.card_bk,
    c.customer_bk,
    k.issued_at,
    k.closed_at,
    k.status,
    k.bonus_balance,
    k.updated_at
FROM crm.loyalty_card k
JOIN crm.customer c ON c.customer_id = k.customer_id
WHERE c.deleted_at IS NULL;
