"""Postgres connection that behaves like the sqlite3 one the app was written for.

Used only when DATABASE_URL is set; otherwise the app keeps using SQLite.
"""
import re
import sqlite3

import psycopg
from psycopg.types.numeric import FloatLoader


class Row:
    """Like sqlite3.Row: access by column name or position."""

    def __init__(self, names, values):
        self._names, self._values = names, values

    def __getitem__(self, key):
        if isinstance(key, str):
            try:
                return self._values[self._names.index(key)]
            except ValueError:
                raise KeyError(key) from None
        return self._values[key]

    def keys(self):
        return list(self._names)

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)


def _row_factory(cursor):
    names = [c.name for c in cursor.description or []]
    return lambda values: Row(names, tuple(values))


def translate(sql, has_params):
    """Rewrite the SQLite-only syntax used in this project."""
    sql = sql.replace("INTEGER PRIMARY KEY", "SERIAL PRIMARY KEY")
    sql = re.sub(r"\bREAL\b", "DOUBLE PRECISION", sql)
    sql = sql.replace("MAX(0, ", "GREATEST(0, ")
    sql = sql.replace(" LIKE ", " ILIKE ")
    sql = re.sub(r"ROUND\((SUM\([^()]*\)), 2\)", r"ROUND((\1)::numeric, 2)", sql)
    if "INSERT OR IGNORE INTO" in sql:
        sql = sql.replace("INSERT OR IGNORE INTO", "INSERT INTO") + " ON CONFLICT DO NOTHING"
    if "INSERT OR REPLACE INTO coupons" in sql:
        sql = sql.replace("INSERT OR REPLACE INTO", "INSERT INTO") + (
            " ON CONFLICT (code) DO UPDATE SET"
            " discount_percent=excluded.discount_percent, active=excluded.active"
        )
    if has_params:
        sql = sql.replace("%", "%%").replace("?", "%s")
    return sql


class Result:
    def __init__(self, cursor, lastrowid=None, rows=None):
        self._cursor, self._rows = cursor, rows
        self.lastrowid = lastrowid
        self.rowcount = cursor.rowcount if cursor is not None else -1

    def fetchone(self):
        return self._cursor.fetchone() if self._cursor else None

    def fetchall(self):
        return self._cursor.fetchall() if self._cursor else []

    def __iter__(self):
        return iter(self.fetchall())


class PostgresConnection:
    def __init__(self, url):
        self._conn = psycopg.connect(url, row_factory=_row_factory, connect_timeout=15,
                                     prepare_threshold=None)  # safe with connection poolers
        self._conn.adapters.register_loader("numeric", FloatLoader)

    def _run(self, action):
        try:
            return action()
        except psycopg.IntegrityError as e:
            self._conn.rollback()
            raise sqlite3.IntegrityError(str(e)) from e
        except psycopg.Error as e:
            self._conn.rollback()
            raise sqlite3.OperationalError(str(e)) from e

    def execute(self, sql, params=()):
        if sql.lstrip().upper().startswith("BEGIN"):
            return Result(None)  # psycopg opens transactions itself
        query = translate(sql, bool(params))
        # sqlite3 offers cursor.lastrowid; Postgres needs RETURNING id.
        insert = re.match(r"\s*INSERT INTO (\w+)", query)
        wants_id = bool(insert) and insert.group(1) != "coupons" and "ON CONFLICT" not in query
        if wants_id:
            query += " RETURNING id"
        cur = self._run(lambda: self._conn.execute(query, tuple(params) or None))
        return Result(cur, lastrowid=cur.fetchone()[0] if wants_id else None)

    def executemany(self, sql, seq):
        cur = self._conn.cursor()
        self._run(lambda: cur.executemany(translate(sql, True), [tuple(p) for p in seq]))
        return Result(cur)

    def executescript(self, script):
        self._run(lambda: self._conn.execute(translate(script, False)))
        self._conn.commit()

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()
