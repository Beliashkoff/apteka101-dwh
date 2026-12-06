CREATE SCHEMA contract;

CREATE VIEW contract.v_sku AS
SELECT
    s.sku,
    v.sku_name,
    inn.inn_name,
    m.manufacturer_name,
    f.form_name                                               AS drug_form,
    v.category_code                                           AS category,
    v.is_rx,
    s.is_vital,
    s.pack_qty,
    (s.deleted_at IS NULL)                                    AS is_active,
    greatest(s.updated_at, v.updated_at, m.updated_at, inn.updated_at) AS updated_at
FROM catalog.sku s
JOIN catalog.sku_version v
  ON v.sku_id = s.sku_id
 AND v.is_current
JOIN catalog.manufacturer m ON m.manufacturer_id = s.manufacturer_id
LEFT JOIN catalog.drug_form f ON f.form_code = s.form_code
LEFT JOIN LATERAL (
    SELECT string_agg(i.inn_name, ' + ' ORDER BY si.inn_position) AS inn_name,
           max(greatest(si.updated_at, i.updated_at))            AS updated_at
      FROM catalog.sku_inn si
      JOIN catalog.inn i ON i.inn_id = si.inn_id
     WHERE si.sku_id = s.sku_id
) inn ON true;

CREATE VIEW contract.v_price AS
SELECT
    s.sku,
    p.price_scope,
    p.scope_bk,
    p.price,
    p.currency::text AS currency,
    p.valid_from,
    p.valid_to,
    p.is_current,
    p.updated_at
FROM catalog.price p
JOIN catalog.sku s ON s.sku_id = p.sku_id;
