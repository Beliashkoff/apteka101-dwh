CREATE SCHEMA contract;

CREATE VIEW contract.v_supplier AS
SELECT
    s.supplier_bk,
    s.supplier_name,
    s.country::text         AS country,
    (s.deleted_at IS NULL)  AS is_active,
    s.updated_at
FROM wms.supplier s;

CREATE VIEW contract.v_distribution_center AS
SELECT
    l.location_bk                                   AS dc_bk,
    l.location_name                                 AS dc_name,
    l.region,
    l.city,
    (l.deleted_at IS NULL AND l.closed_at IS NULL)  AS is_active,
    l.updated_at
FROM wms.location l
WHERE l.location_type = 'dc';

CREATE VIEW contract.v_batch AS
SELECT
    b.batch_bk,
    b.sku,
    b.series_no,
    b.manufactured_date,
    b.expiry_date,
    b.received_at,
    b.updated_at
FROM wms.batch b;

CREATE VIEW contract.v_purchase_line AS
SELECT
    po.purchase_bk,
    pl.line_no::int     AS line_no,
    s.supplier_bk,
    dc.location_bk      AS dc_bk,
    pl.sku,
    b.batch_bk,
    po.ordered_at,
    pl.received_at,
    pl.quantity,
    pl.unit_cost,
    pl.line_cost,
    po.currency::text   AS currency,
    greatest(pl.updated_at, po.updated_at) AS updated_at,
    po.expected_at,
    po.status           AS purchase_status
FROM wms.purchase_line pl
JOIN wms.purchase_order po ON po.purchase_id = pl.purchase_id
JOIN wms.supplier s        ON s.supplier_id = po.supplier_id
JOIN wms.location dc       ON dc.location_id = po.dc_location_id
LEFT JOIN wms.batch b      ON b.batch_id = pl.batch_id;

CREATE VIEW contract.v_movement AS
SELECT
    m.movement_bk,
    b.batch_bk,
    b.sku,
    m.movement_type,
    m.src_type,
    CASE WHEN m.src_type = 'supplier' THEN sup.supplier_bk ELSE src.location_bk END AS src_bk,
    m.dst_type,
    dst.location_bk                                                             AS dst_bk,
    m.qty,
    m.dispatched_at,
    m.moved_at,
    m.updated_at,
    tor.transfer_order_bk,
    tor.planned_arrival_at,
    m.source_doc_bk,
    m.writeoff_reason,
    CASE WHEN m.movement_type = 'return' AND m.dst_type IS NULL THEN sup.supplier_bk END AS return_supplier_bk
FROM wms.movement m
JOIN wms.batch b                ON b.batch_id = m.batch_id
LEFT JOIN wms.location src      ON src.location_id = m.src_location_id
LEFT JOIN wms.location dst      ON dst.location_id = m.dst_location_id
LEFT JOIN wms.supplier sup      ON sup.supplier_id = m.supplier_id
LEFT JOIN wms.transfer_order tor ON tor.transfer_order_id = m.transfer_order_id;

CREATE VIEW contract.v_stock AS
SELECT
    l.location_type,
    l.location_bk,
    b.sku,
    b.batch_bk,
    s.qty_on_hand,
    s.updated_at
FROM wms.stock s
JOIN wms.location l ON l.location_id = s.location_id
JOIN wms.batch b    ON b.batch_id = s.batch_id;
