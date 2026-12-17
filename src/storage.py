"""Хранение одинаковых наборов в семи временных таблицах PostgreSQL."""

import csv
from collections import defaultdict
from dataclasses import dataclass
from typing import Callable

from psycopg import sql

from .benchmark import codecs


def identity(value):
    return value


@dataclass(frozen=True)
class Mode:
    name: str
    server: str | None = None
    encode: Callable = identity
    decode: Callable = identity

    @property
    def table(self):
        return sql.Identifier("data_" + self.name)


def modes():
    yield Mode("external")
    yield Mode("pglz", "pglz")
    yield Mode("lz4", "lz4")
    for name, encode, decode in codecs():
        yield Mode("client_lz4" if name == "lz4" else name, None, encode, decode)


def read_groups(sample):
    csv.field_size_limit(2**31 - 1)
    groups = defaultdict(dict)
    with sample.open(encoding="utf8", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ["kind", "id", "payload_hex"]:
            raise ValueError("Неверный заголовок CSV")
        for record in reader:
            kind, key = record["kind"], int(record["id"])
            if key in groups[kind]:
                raise ValueError(f"Повтор ключа {kind}/{key}")
            groups[kind][key] = bytes.fromhex(record["payload_hex"])
    if not groups:
        raise ValueError("Пустая выборка")
    return groups


def create_table(cur, mode):
    storage = sql.SQL("STORAGE EXTERNAL")
    if mode.server:
        storage = sql.SQL("STORAGE EXTENDED COMPRESSION {}").format(
            sql.Identifier(mode.server))
    cur.execute(sql.SQL("""
        CREATE TEMP TABLE {} (
            id integer PRIMARY KEY,
            payload bytea {} NOT NULL
        ) ON COMMIT DROP
    """).format(mode.table, storage))


def load(cur, mode, values):
    create_table(cur, mode)
    with cur.copy(sql.SQL("COPY {} (id, payload) FROM STDIN (FORMAT BINARY)")
                  .format(mode.table)) as copy:
        copy.set_types(["int4", "bytea"])
        for key, value in values.items():
            copy.write_row((key, mode.encode(value)))


def verify(cur, mode, values):
    cur.execute(sql.SQL("SELECT id, payload FROM {}").format(mode.table), binary=True)
    if cur.rowcount != len(values):
        raise ValueError(f"{mode.name}: неверное число записей")
    for key, payload in cur:
        if mode.decode(payload) != values[key]:
            raise ValueError(f"{mode.name}: ошибка восстановления id={key}")


def measure_storage(cur, mode):
    cur.execute(sql.SQL("""
        SELECT count(pg_column_compression(payload)),
               count(pg_column_toast_chunk_id(payload)),
               sum(pg_column_size(payload))
        FROM {}
    """).format(mode.table))
    compressed, external, stored = cur.fetchone()
    if not mode.server and compressed:
        raise ValueError(f"{mode.name}: неожиданное сжатие PostgreSQL")
    cur.execute("""
        SELECT pg_total_relation_size(oid), pg_indexes_size(oid),
               pg_total_relation_size(reltoastrelid)
        FROM pg_class WHERE relnamespace = pg_my_temp_schema() AND relname = %s
    """, ("data_" + mode.name,))
    total, indexes, toast = cur.fetchone()
    return compressed, external, stored, total, indexes, toast


def check_storage(conn, sample):
    rows = []
    for kind, values in read_groups(sample).items():
        original = sum(map(len, values.values()))
        # Отдельная транзакция на группу исключает смешение физических размеров.
        with conn.transaction(force_rollback=True), conn.cursor() as cur:
            for mode in modes():
                load(cur, mode, values)
                verify(cur, mode, values)
                rows.append((kind, mode.name, len(values), original,
                             *measure_storage(cur, mode)))
    return rows
