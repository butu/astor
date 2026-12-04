"""Access to the SQLite database: open, migrate, back up, restore.

One connection per thread (SQLite connections are not thread-safe); WAL mode so that the user interface
can read while a background job writes. Foreign keys are always enabled.
"""
from __future__ import annotations

import contextlib
import datetime as _dt
import os
import re
import sqlite3
import threading
from typing import Any, Iterator

from .schema import MIGRATIONS, SCHEMA_VERSION
from ..i18n import tr

DB_NAME = "b2stacker.db"
BACKUP_KEEP = 10
_BACKUP_RE = re.compile(r"^b2stacker-(\d{8}-\d{6}(?:-\d+)?)(?:-[a-z0-9-]+)?\.db$")


class DatabaseTooNew(RuntimeError):
    """The database comes from a newer b2stacker version; this version must not touch it."""


def now() -> str:
    """Current time as ISO 8601 in UTC, to the second (format of all timestamps in the database)."""
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _connect(path: str) -> sqlite3.Connection:
    con = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA busy_timeout = 30000")
    return con


class Database:
    """An open, migrated b2stacker database."""

    def __init__(self, path: str):
        self.path = path
        self._local = threading.local()
        self._all: list[sqlite3.Connection] = []
        self._lock = threading.Lock()

    # ------------------------------------------------------------ connections
    @property
    def con(self) -> sqlite3.Connection:
        c = getattr(self._local, "con", None)
        if c is None:
            c = _connect(self.path)
            self._local.con = c
            with self._lock:
                self._all.append(c)
        return c

    def close(self) -> None:
        with self._lock:
            for c in self._all:
                try:
                    c.close()
                except sqlite3.Error:
                    pass
            self._all.clear()
        self._local = threading.local()

    def release(self) -> None:
        """Close the current thread's connection. For short-lived threads (one HTTP request per thread),
        so that open connections do not pile up; the next query opens a new one if needed."""
        c = getattr(self._local, "con", None)
        if c is None:
            return
        self._local.con = None
        with self._lock:
            if c in self._all:
                self._all.remove(c)
        try:
            c.close()
        except sqlite3.Error:
            pass

    # ------------------------------------------------------------ queries
    def execute(self, sql: str, params: Any = ()) -> sqlite3.Cursor:
        return self.con.execute(sql, params)

    def executemany(self, sql: str, rows) -> sqlite3.Cursor:
        return self.con.executemany(sql, rows)

    def query(self, sql: str, params: Any = ()) -> list[sqlite3.Row]:
        return self.con.execute(sql, params).fetchall()

    def one(self, sql: str, params: Any = ()) -> sqlite3.Row | None:
        return self.con.execute(sql, params).fetchone()

    def value(self, sql: str, params: Any = (), default: Any = None) -> Any:
        row = self.con.execute(sql, params).fetchone()
        return default if row is None else row[0]

    @contextlib.contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Write transaction; nested calls run inside the outer one."""
        c = self.con
        if c.in_transaction:
            yield c
            return
        c.execute("BEGIN IMMEDIATE")
        try:
            yield c
        except BaseException:
            c.execute("ROLLBACK")
            raise
        c.execute("COMMIT")

    @property
    def schema_version(self) -> int:
        return int(self.value("PRAGMA user_version", default=0))

    def event(self, kind: str, project_id: int | None = None, data_json: str = "{}") -> int:
        """Record an event for the history."""
        cur = self.execute("INSERT INTO events (at, project_id, kind, data_json) VALUES (?, ?, ?, ?)",
                           (now(), project_id, kind, data_json))
        return int(cur.lastrowid)


# ---------------------------------------------------------------- opening and migrating

def _migrate(con: sqlite3.Connection) -> list[int]:
    """Apply missing migrations, each in its own transaction. → applied versions"""
    current = int(con.execute("PRAGMA user_version").fetchone()[0])
    if current > SCHEMA_VERSION:
        raise DatabaseTooNew(
            tr("The database has schema version %d, this b2stacker version only knows up to %d. Please update b2stacker.") % (current, SCHEMA_VERSION))
    done = []
    for version in range(current + 1, SCHEMA_VERSION + 1):
        script = MIGRATIONS[version - 1]
        # executescript issues a COMMIT first; BEGIN … COMMIT makes the migration atomic.
        try:
            con.executescript("BEGIN IMMEDIATE;\n%s\nPRAGMA user_version = %d;\nCOMMIT;" % (script, version))
        except BaseException:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        done.append(version)
    return done


def open_database(path: str, backup_dir: str | None = None, keep: int = BACKUP_KEEP) -> Database:
    """Open the database (create it if needed) and migrate it to the current version.

    With ``backup_dir`` an existing database is backed up first: always before a migration,
    otherwise only if it has changed since the last backup.
    """
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    existed = os.path.exists(path) and os.path.getsize(path) > 0
    con = _connect(path)
    try:
        mode = con.execute("PRAGMA journal_mode = WAL").fetchone()[0]
        if str(mode).lower() != "wal":          # z. B. Netzlaufwerk ohne Shared Memory
            con.execute("PRAGMA journal_mode = DELETE")
        version = int(con.execute("PRAGMA user_version").fetchone()[0])
        if version > SCHEMA_VERSION:
            raise DatabaseTooNew(
                tr("The database has schema version %d, this b2stacker version only knows up to %d. Please update b2stacker.") % (version, SCHEMA_VERSION))
        if existed and backup_dir:
            if version < SCHEMA_VERSION:
                _backup_con(con, backup_dir, keep, label="vor-update-v%d" % SCHEMA_VERSION)
            else:
                _backup_con(con, backup_dir, keep, skip_if_unchanged=True)
        _migrate(con)
    finally:
        con.close()
    return Database(path)


# ---------------------------------------------------------------- backup

def _stamp() -> str:
    return _dt.datetime.now().strftime("%Y%m%d-%H%M%S")


def list_backups(backup_dir: str) -> list[str]:
    """Existing backups, newest first (full paths)."""
    try:
        names = [n for n in os.listdir(backup_dir) if _BACKUP_RE.match(n)]
    except OSError:
        return []
    names.sort(key=lambda n: (_BACKUP_RE.match(n).group(1), n), reverse=True)
    return [os.path.join(backup_dir, n) for n in names]


def _same_content(a: str, b: str) -> bool:
    if os.path.getsize(a) != os.path.getsize(b):
        return False
    with open(a, "rb") as fa, open(b, "rb") as fb:
        while True:
            ca, cb = fa.read(1 << 20), fb.read(1 << 20)
            if ca != cb:
                return False
            if not ca:
                return True


def _backup_con(con: sqlite3.Connection, backup_dir: str, keep: int, label: str = "",
                skip_if_unchanged: bool = False) -> str | None:
    os.makedirs(backup_dir, exist_ok=True)
    previous = list_backups(backup_dir)
    base = "b2stacker-" + _stamp()
    name = base + ("-" + label if label else "") + ".db"
    n = 1
    while os.path.exists(os.path.join(backup_dir, name)):     # two backups in the same second
        n += 1
        name = "%s-%d%s.db" % (base, n, "-" + label if label else "")
    dest = os.path.join(backup_dir, name)
    tmp = dest + ".tmp"
    out = sqlite3.connect(tmp)
    try:
        con.backup(out)
    finally:
        out.close()
    if skip_if_unchanged and previous and _same_content(tmp, previous[0]):
        os.remove(tmp)                      # nothing changed since the last backup
        return None
    os.replace(tmp, dest)
    for old in list_backups(backup_dir)[max(1, keep):]:
        try:
            os.remove(old)
        except OSError:
            pass
    return dest


def backup(db: Database, backup_dir: str, keep: int = BACKUP_KEEP, label: str = "") -> str:
    """Create a consistent copy of the running database; delete older ones beyond ``keep``. → path"""
    if label and not re.fullmatch(r"[a-z0-9-]+", label):
        raise ValueError(tr("Invalid name for a backup: %r") % label)
    return _backup_con(db.con, backup_dir, keep, label)


def restore_backup(backup_path: str, db_path: str) -> None:
    """Restore a backup. The database must not be open anywhere."""
    src = sqlite3.connect("file:%s?mode=ro" % backup_path.replace("?", "%3f").replace("#", "%23"), uri=True)
    try:
        ok = src.execute("PRAGMA integrity_check").fetchone()[0]
        if ok != "ok":
            raise sqlite3.DatabaseError(tr("Backup is damaged: %s") % ok)
        version = int(src.execute("PRAGMA user_version").fetchone()[0])
        if version > SCHEMA_VERSION:
            raise DatabaseTooNew(tr("The backup comes from a newer b2stacker version (schema %d).") % version)
        dst = _connect(db_path)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
