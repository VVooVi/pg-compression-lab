CREATE TEMP TABLE baseline (
    kind text,
    id integer,
    payload bytea STORAGE EXTERNAL NOT NULL,
    PRIMARY KEY (kind, id)
);
CREATE TEMP TABLE with_pglz (LIKE baseline INCLUDING INDEXES);
CREATE TEMP TABLE with_lz4 (LIKE baseline INCLUDING INDEXES);
ALTER TABLE with_pglz ALTER COLUMN payload SET STORAGE EXTENDED;
ALTER TABLE with_pglz ALTER COLUMN payload SET COMPRESSION pglz;
ALTER TABLE with_lz4 ALTER COLUMN payload SET STORAGE EXTENDED;
ALTER TABLE with_lz4 ALTER COLUMN payload SET COMPRESSION lz4;

-- Для каждого режима заново получаем исходные байты.
INSERT INTO baseline SELECT kind, id, decode(payload_hex, 'hex') FROM sample;
INSERT INTO with_pglz SELECT kind, id, decode(payload_hex, 'hex') FROM sample;
INSERT INTO with_lz4 SELECT kind, id, decode(payload_hex, 'hex') FROM sample;

CREATE TEMP VIEW stored AS
    SELECT 'external' AS mode, * FROM baseline
    UNION ALL SELECT 'pglz', * FROM with_pglz
    UNION ALL SELECT 'lz4', * FROM with_lz4;

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM sample) THEN
        RAISE EXCEPTION 'Empty sample';
    END IF;
    IF (SELECT count(*) FROM stored) <> 3 * (SELECT count(*) FROM sample)
       OR EXISTS (
           SELECT FROM stored t LEFT JOIN sample s USING (kind, id)
           WHERE t.payload IS DISTINCT FROM decode(s.payload_hex, 'hex')
       ) THEN
        RAISE EXCEPTION 'Payload mismatch';
    END IF;
    IF EXISTS (
        SELECT FROM stored
        WHERE pg_column_compression(payload) <> mode
    ) THEN
        RAISE EXCEPTION 'Unexpected compression method';
    END IF;
END $$;

SELECT kind, mode,
       count(*) AS rows,
       count(pg_column_compression(payload)) AS compressed,
       count(pg_column_toast_chunk_id(payload)) AS out_of_line,
       sum(octet_length(payload)) AS original_bytes,
       sum(pg_column_size(payload)) AS stored_bytes
FROM stored
GROUP BY kind, mode
ORDER BY kind, mode;
