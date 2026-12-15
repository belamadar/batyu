"""SQLite storage with schema migrations and a JSON backup format."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path

from core.models import (
    CustomItem,
    NewItem,
    State,
    Trip,
    TripChoices,
    TripItem,
    TripSummary,
)

DB_NAME = "batyu.sqlite3"
BACKUP_FORMAT = "batyu-backup"

# Each entry migrates the schema from version i to i + 1. Never edit a released
# migration; append a new one instead.
MIGRATIONS: list[str] = [
    """
    CREATE TABLE trip (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        start_date TEXT NOT NULL,
        end_date TEXT NOT NULL,
        laundry_days INTEGER CHECK (laundry_days IS NULL OR laundry_days >= 1),
        created_at TEXT NOT NULL
    );
    CREATE TABLE trip_choice (
        trip_id INTEGER NOT NULL REFERENCES trip(id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        value TEXT NOT NULL,
        UNIQUE (trip_id, kind, value)
    );
    CREATE TABLE trip_item (
        id INTEGER PRIMARY KEY,
        trip_id INTEGER NOT NULL REFERENCES trip(id) ON DELETE CASCADE,
        catalogue_id TEXT,
        name TEXT,
        tab TEXT NOT NULL,
        source TEXT NOT NULL,
        quantity INTEGER CHECK (quantity IS NULL OR quantity >= 1),
        state TEXT NOT NULL CHECK (state IN ('suggested', 'to_pack', 'packed')),
        position INTEGER NOT NULL,
        luggage TEXT NOT NULL DEFAULT 'main',
        emoji TEXT,
        notes TEXT NOT NULL DEFAULT '',
        shopping INTEGER NOT NULL DEFAULT 0,
        bought INTEGER NOT NULL DEFAULT 0,
        CHECK (catalogue_id IS NOT NULL OR name IS NOT NULL)
    );
    CREATE INDEX trip_item_by_trip ON trip_item (trip_id);
    CREATE INDEX trip_item_by_catalogue ON trip_item (catalogue_id);
    CREATE TABLE custom_item (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        tab TEXT NOT NULL,
        source TEXT NOT NULL,
        luggage TEXT NOT NULL DEFAULT 'main',
        quantity INTEGER CHECK (quantity IS NULL OR quantity >= 1),
        emoji TEXT
    );
    CREATE TABLE setting (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    """,
]
SCHEMA_VERSION = len(MIGRATIONS)

# Columns per table, in insert order; used by export and import.
TABLES: dict[str, tuple[str, ...]] = {
    "trip": ("id", "name", "start_date", "end_date", "laundry_days", "created_at"),
    "trip_choice": ("trip_id", "kind", "value"),
    "trip_item": (
        "id", "trip_id", "catalogue_id", "name", "tab", "source", "quantity", "state",
        "position", "luggage", "emoji", "notes", "shopping", "bought",
    ),
    "custom_item": ("id", "name", "tab", "source", "luggage", "quantity", "emoji"),
    "setting": ("key", "value"),
}

# Fields of a trip item the UI may change with update_item().
EDITABLE_ITEM_FIELDS = frozenset(
    {"name", "tab", "source", "quantity", "state", "luggage", "emoji", "notes", "shopping", "bought"}
)
EDITABLE_CUSTOM_FIELDS = frozenset({"name", "tab", "source", "luggage", "quantity", "emoji"})


class StorageError(Exception):
    pass


def default_db_path() -> Path:
    """The database file in Flet's app data directory (FLET_APP_STORAGE_DATA)."""
    base = os.environ.get("FLET_APP_STORAGE_DATA")
    directory = Path(base) if base else Path.home() / ".local" / "share" / "batyu"
    directory.mkdir(parents=True, exist_ok=True)
    return directory / DB_NAME


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _trip(row: sqlite3.Row) -> Trip:
    return Trip(
        id=row["id"],
        name=row["name"],
        start_date=date.fromisoformat(row["start_date"]),
        end_date=date.fromisoformat(row["end_date"]),
        laundry_days=row["laundry_days"],
        created_at=row["created_at"],
    )


def _item(row: sqlite3.Row) -> TripItem:
    return TripItem(
        id=row["id"],
        trip_id=row["trip_id"],
        catalogue_id=row["catalogue_id"],
        name=row["name"],
        tab=row["tab"],
        source=row["source"],
        quantity=row["quantity"],
        state=State(row["state"]),
        position=row["position"],
        luggage=row["luggage"],
        emoji=row["emoji"],
        notes=row["notes"],
        shopping=bool(row["shopping"]),
        bought=bool(row["bought"]),
    )


def _item_columns(fields: dict) -> dict:
    """Trip item fields as column values, after checking they may be changed."""
    unknown = set(fields) - EDITABLE_ITEM_FIELDS
    if unknown:
        raise ValueError(f"cannot update {sorted(unknown)}")
    fields = dict(fields)
    if "state" in fields:
        fields["state"] = str(State(fields["state"]))
    for flag in ("shopping", "bought"):
        if flag in fields:
            fields[flag] = int(bool(fields[flag]))
    return fields


def _custom(row: sqlite3.Row) -> CustomItem:
    return CustomItem(**{k: row[k] for k in TABLES["custom_item"]})


class Storage:
    def __init__(self, path: Path | str = ":memory:"):
        self.path = str(path)
        # isolation_level=None: we manage transactions ourselves with _tx().
        # One connection, used by one caller at a time; Flet may call from more
        # than one thread, so allow that.
        self._db = sqlite3.connect(self.path, isolation_level=None, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self.migrate()

    # -- plumbing ---------------------------------------------------------

    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> Storage:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield self._db
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        else:
            self._db.execute("COMMIT")

    @property
    def schema_version(self) -> int:
        return self._db.execute("PRAGMA user_version").fetchone()[0]

    def migrate(self) -> None:
        current = self.schema_version
        if current > SCHEMA_VERSION:
            raise StorageError(
                f"database schema {current} is newer than this app supports ({SCHEMA_VERSION})"
            )
        for version in range(current, SCHEMA_VERSION):
            with self._tx() as db:
                for statement in _statements(MIGRATIONS[version]):
                    db.execute(statement)
                db.execute(f"PRAGMA user_version = {version + 1}")

    # -- trips ------------------------------------------------------------

    def create_trip(
        self,
        name: str,
        start_date: date,
        end_date: date,
        laundry_days: int | None,
        choices: TripChoices,
        items: Iterable[NewItem] = (),
    ) -> Trip:
        if end_date < start_date:
            raise ValueError("end date is before start date")
        with self._tx() as db:
            trip_id = db.execute(
                "INSERT INTO trip (name, start_date, end_date, laundry_days, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (name, start_date.isoformat(), end_date.isoformat(), laundry_days or None, _now()),
            ).lastrowid
            db.executemany(
                "INSERT INTO trip_choice (trip_id, kind, value) VALUES (?, ?, ?)",
                [(trip_id, str(kind), value) for kind, value in choices.rows()],
            )
            for item in items:
                self._insert_item(db, trip_id, item)
        return self.get_trip(trip_id)

    def get_trip(self, trip_id: int) -> Trip:
        row = self._db.execute("SELECT * FROM trip WHERE id = ?", (trip_id,)).fetchone()
        if row is None:
            raise KeyError(trip_id)
        return _trip(row)

    def trip_choices(self, trip_id: int) -> TripChoices:
        rows = self._db.execute(
            "SELECT kind, value FROM trip_choice WHERE trip_id = ? ORDER BY rowid", (trip_id,)
        ).fetchall()
        return TripChoices.from_rows((r["kind"], r["value"]) for r in rows)

    def update_trip(
        self,
        trip_id: int,
        *,
        name: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        laundry_days: int | None | type[...] = ...,
    ) -> Trip:
        trip = self.get_trip(trip_id)
        start = start_date or trip.start_date
        end = end_date or trip.end_date
        if end < start:
            raise ValueError("end date is before start date")
        laundry = trip.laundry_days if laundry_days is ... else (laundry_days or None)
        with self._tx() as db:
            db.execute(
                "UPDATE trip SET name = ?, start_date = ?, end_date = ?, laundry_days = ?"
                " WHERE id = ?",
                (name if name is not None else trip.name, start.isoformat(), end.isoformat(),
                 laundry, trip_id),
            )
        return self.get_trip(trip_id)

    def update_trip_plan(
        self,
        trip_id: int,
        *,
        name: str,
        start_date: date,
        end_date: date,
        laundry_days: int | None,
        choices: TripChoices,
        new_items: Iterable[NewItem] = (),
        deleted_ids: Iterable[int] = (),
        item_updates: dict[int, dict] | None = None,
    ) -> Trip:
        """Change a trip's details and choices, and apply the matching item
        changes, in one transaction."""
        if end_date < start_date:
            raise ValueError("end date is before start date")
        updates = {i: _item_columns(f) for i, f in (item_updates or {}).items()}
        with self._tx() as db:
            db.execute(
                "UPDATE trip SET name = ?, start_date = ?, end_date = ?, laundry_days = ?"
                " WHERE id = ?",
                (name, start_date.isoformat(), end_date.isoformat(), laundry_days or None,
                 trip_id),
            )
            db.execute("DELETE FROM trip_choice WHERE trip_id = ?", (trip_id,))
            db.executemany(
                "INSERT INTO trip_choice (trip_id, kind, value) VALUES (?, ?, ?)",
                [(trip_id, str(kind), value) for kind, value in choices.rows()],
            )
            db.executemany(
                "DELETE FROM trip_item WHERE id = ? AND trip_id = ?",
                [(i, trip_id) for i in deleted_ids],
            )
            for item_id, fields in updates.items():
                if fields:
                    assignments = ", ".join(f"{k} = ?" for k in fields)
                    db.execute(
                        f"UPDATE trip_item SET {assignments} WHERE id = ? AND trip_id = ?",
                        (*fields.values(), item_id, trip_id),
                    )
            for item in new_items:
                self._insert_item(db, trip_id, item)
        return self.get_trip(trip_id)

    def list_trips(self) -> list[TripSummary]:
        rows = self._db.execute(
            """
            SELECT t.*,
                   COALESCE(SUM(i.state = 'packed'), 0) AS packed,
                   COALESCE(SUM(i.state IN ('to_pack', 'packed')), 0) AS added
            FROM trip t LEFT JOIN trip_item i ON i.trip_id = t.id
            GROUP BY t.id
            ORDER BY t.start_date DESC, t.id DESC
            """
        ).fetchall()
        return [TripSummary(_trip(r), r["packed"], r["added"]) for r in rows]

    def duplicate_trip(self, trip_id: int, name: str) -> Trip:
        """Copy a trip with its choices and items. Packed items go back to
        `to_pack` and shopping ticks are cleared."""
        trip = self.get_trip(trip_id)
        with self._tx() as db:
            new_id = db.execute(
                "INSERT INTO trip (name, start_date, end_date, laundry_days, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (name, trip.start_date.isoformat(), trip.end_date.isoformat(),
                 trip.laundry_days, _now()),
            ).lastrowid
            db.execute(
                "INSERT INTO trip_choice (trip_id, kind, value)"
                " SELECT ?, kind, value FROM trip_choice WHERE trip_id = ? ORDER BY rowid",
                (new_id, trip_id),
            )
            db.execute(
                """
                INSERT INTO trip_item (trip_id, catalogue_id, name, tab, source, quantity,
                    state, position, luggage, emoji, notes, shopping, bought)
                SELECT ?, catalogue_id, name, tab, source, quantity,
                    CASE state WHEN 'packed' THEN 'to_pack' ELSE state END,
                    position, luggage, emoji, notes, shopping, 0
                FROM trip_item WHERE trip_id = ? ORDER BY id
                """,
                (new_id, trip_id),
            )
        return self.get_trip(new_id)

    def delete_trip(self, trip_id: int) -> None:
        with self._tx() as db:
            db.execute("DELETE FROM trip WHERE id = ?", (trip_id,))

    # -- trip items -------------------------------------------------------

    @staticmethod
    def _insert_item(db: sqlite3.Connection, trip_id: int, item: NewItem) -> int:
        return db.execute(
            "INSERT INTO trip_item (trip_id, catalogue_id, name, tab, source, quantity, state,"
            " position, luggage, emoji, notes) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (trip_id, item.catalogue_id, item.name, item.tab, item.source, item.quantity,
             str(item.state), item.position, item.luggage, item.emoji, item.notes),
        ).lastrowid

    def items(self, trip_id: int) -> list[TripItem]:
        rows = self._db.execute(
            "SELECT * FROM trip_item WHERE trip_id = ? ORDER BY position, id", (trip_id,)
        ).fetchall()
        return [_item(r) for r in rows]

    def get_item(self, item_id: int) -> TripItem:
        row = self._db.execute("SELECT * FROM trip_item WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            raise KeyError(item_id)
        return _item(row)

    def add_item(self, trip_id: int, item: NewItem) -> TripItem:
        with self._tx() as db:
            item_id = self._insert_item(db, trip_id, item)
        return self.get_item(item_id)

    def next_custom_position(self, trip_id: int) -> int:
        """A position after every existing item of the trip."""
        row = self._db.execute(
            "SELECT MAX(position) FROM trip_item WHERE trip_id = ?", (trip_id,)
        ).fetchone()
        return (row[0] if row[0] is not None else -1) + 1

    def set_state(self, item_id: int, state: State) -> TripItem:
        return self.update_item(item_id, state=state)

    def set_states(self, item_ids: list[int], state: State) -> None:
        """Change the state of several items in one transaction."""
        with self._tx() as db:
            db.executemany(
                "UPDATE trip_item SET state = ? WHERE id = ?",
                [(str(State(state)), i) for i in item_ids],
            )

    def update_item(self, item_id: int, **fields) -> TripItem:
        fields = _item_columns(fields)
        if fields:
            assignments = ", ".join(f"{k} = ?" for k in fields)
            with self._tx() as db:
                db.execute(
                    f"UPDATE trip_item SET {assignments} WHERE id = ?",
                    (*fields.values(), item_id),
                )
        return self.get_item(item_id)

    def delete_item(self, item_id: int) -> None:
        with self._tx() as db:
            db.execute("DELETE FROM trip_item WHERE id = ?", (item_id,))

    def shopping_list(self, trip_id: int) -> list[TripItem]:
        rows = self._db.execute(
            "SELECT * FROM trip_item WHERE trip_id = ? AND shopping = 1 ORDER BY position, id",
            (trip_id,),
        ).fetchall()
        return [_item(r) for r in rows]

    # -- custom items -----------------------------------------------------

    def add_custom_item(
        self,
        name: str,
        tab: str,
        source: str,
        luggage: str = "main",
        quantity: int | None = None,
        emoji: str | None = None,
    ) -> CustomItem:
        with self._tx() as db:
            item_id = db.execute(
                "INSERT INTO custom_item (name, tab, source, luggage, quantity, emoji)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (name, tab, source, luggage, quantity, emoji),
            ).lastrowid
        return self.get_custom_item(item_id)

    def get_custom_item(self, item_id: int) -> CustomItem:
        row = self._db.execute("SELECT * FROM custom_item WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            raise KeyError(item_id)
        return _custom(row)

    def custom_items(self) -> list[CustomItem]:
        return [_custom(r) for r in self._db.execute("SELECT * FROM custom_item ORDER BY id")]

    def update_custom_item(self, item_id: int, **fields) -> CustomItem:
        unknown = set(fields) - EDITABLE_CUSTOM_FIELDS
        if unknown:
            raise ValueError(f"cannot update {sorted(unknown)}")
        if fields:
            assignments = ", ".join(f"{k} = ?" for k in fields)
            with self._tx() as db:
                db.execute(
                    f"UPDATE custom_item SET {assignments} WHERE id = ?",
                    (*fields.values(), item_id),
                )
        return self.get_custom_item(item_id)

    def delete_custom_item(self, item_id: int) -> None:
        with self._tx() as db:
            db.execute("DELETE FROM custom_item WHERE id = ?", (item_id,))

    # -- settings ---------------------------------------------------------

    def get_setting(self, key: str, default: str | None = None) -> str | None:
        row = self._db.execute("SELECT value FROM setting WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self._tx() as db:
            db.execute(
                "INSERT INTO setting (key, value) VALUES (?, ?)"
                " ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    # -- backup -----------------------------------------------------------

    def export_data(self) -> dict:
        """Everything in the database as one JSON-serialisable dict."""
        data: dict = {
            "format": BACKUP_FORMAT,
            "schema_version": self.schema_version,
            "exported_at": _now(),
        }
        for table, columns in TABLES.items():
            rows = self._db.execute(
                f"SELECT {', '.join(columns)} FROM {table} ORDER BY rowid"
            ).fetchall()
            data[table] = [dict(r) for r in rows]
        return data

    def import_data(self, data: dict) -> None:
        """Replace everything with a backup made by export_data(). All or nothing."""
        if not isinstance(data, dict) or data.get("format") != BACKUP_FORMAT:
            raise StorageError("not a Batyu backup")
        if data.get("schema_version") != self.schema_version:
            raise StorageError(
                f"backup schema {data.get('schema_version')} does not match {self.schema_version}"
            )
        try:
            with self._tx() as db:
                for table in reversed(TABLES):
                    db.execute(f"DELETE FROM {table}")
                for table, columns in TABLES.items():
                    rows = data.get(table, [])
                    if not isinstance(rows, list):
                        raise StorageError(f"'{table}' must be a list")
                    placeholders = ", ".join("?" for _ in columns)
                    for row in rows:
                        if not isinstance(row, dict):
                            raise StorageError(f"bad row in '{table}'")
                        db.execute(
                            f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})",
                            tuple(row.get(c) for c in columns),
                        )
                problems = db.execute("PRAGMA foreign_key_check").fetchall()
                if problems:
                    raise StorageError("backup has items or choices without a trip")
        except sqlite3.Error as e:
            raise StorageError(f"backup could not be imported: {e}") from e


def _statements(script: str) -> list[str]:
    """Split a migration script into statements (no semicolons inside literals)."""
    return [s.strip() for s in script.split(";") if s.strip()]
