-- Запуск через psql из корня проекта.
\set ON_ERROR_STOP on
BEGIN;
\ir sample.sql
\copy sample FROM 'data/sample.csv' WITH (FORMAT csv, HEADER MATCH)
\ir storage_check.sql
ROLLBACK;
