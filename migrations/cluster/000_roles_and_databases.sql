SELECT 'CREATE ROLE app LOGIN PASSWORD ''app'''
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app')
\gexec

SELECT 'CREATE ROLE checker LOGIN PASSWORD ''checker'''
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'checker')
\gexec

GRANT pg_read_all_stats TO checker;

SELECT format('CREATE DATABASE %I', db)
FROM unnest(ARRAY['crm_service_db', 'catalog_service_db', 'pos_service_db', 'wms_service_db']) AS db
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = db)
\gexec
