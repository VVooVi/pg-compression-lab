SET LOCAL search_path = pg_temp, pg_catalog;

CREATE TEMP TABLE sample (
    kind text NOT NULL,
    id integer NOT NULL,
    payload_hex text NOT NULL,
    PRIMARY KEY (kind, id)
);
