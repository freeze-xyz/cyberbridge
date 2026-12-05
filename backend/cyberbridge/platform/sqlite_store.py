"""Offline transaction store for loopback development."""

from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3

from ..core.access import AccessDenied, BusinessScope
from .storage import Conflict, Membership, Snapshot, StoreUnavailable, Workspace, encode_for_scope, read_workspace


class SQLiteStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS workspaces (
                    business_id TEXT PRIMARY KEY, revision INTEGER NOT NULL, data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS memberships (
                    actor_id TEXT PRIMARY KEY, business_id TEXT NOT NULL,
                    active INTEGER NOT NULL CHECK (active IN (0, 1)),
                    FOREIGN KEY (business_id) REFERENCES workspaces(business_id)
                );
            """)

    @contextmanager
    def _connection(self):
        try:
            with closing(sqlite3.connect(self.path, timeout=5)) as connection, connection:
                connection.execute("PRAGMA foreign_keys = ON")
                yield connection
        except sqlite3.Error:
            raise StoreUnavailable("Local storage is unavailable") from None

    def membership(self, actor_id: str) -> Membership | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT business_id, active FROM memberships WHERE actor_id = ?", (actor_id,),
            ).fetchone()
        return Membership(row[0], row[1] == 1) if row else None

    def load(self, scope: BusinessScope) -> Snapshot:
        with self._connection() as connection:
            row = connection.execute("""
                SELECT w.data, w.revision FROM workspaces w JOIN memberships m ON m.business_id = w.business_id
                WHERE w.business_id = ? AND m.actor_id = ? AND m.active = 1
            """, (scope.business_id, scope.actor_id)).fetchone()
        if row is None:
            raise AccessDenied("Business access denied")
        return Snapshot(read_workspace(row[0], scope.business_id), row[1])

    def create(self, scope: BusinessScope, workspace: Workspace) -> None:
        data = encode_for_scope(scope, workspace)
        with self._connection() as connection:
            try:
                connection.execute("INSERT INTO workspaces VALUES (?, 1, ?)", (scope.business_id, data))
                connection.execute("INSERT INTO memberships VALUES (?, ?, 1)", (scope.actor_id, scope.business_id))
            except sqlite3.IntegrityError:
                raise Conflict("A workspace already exists") from None

    def save(self, scope: BusinessScope, before: Snapshot, workspace: Workspace) -> None:
        data = encode_for_scope(scope, workspace)
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            member = connection.execute(
                "SELECT 1 FROM memberships WHERE actor_id = ? AND business_id = ? AND active = 1",
                (scope.actor_id, scope.business_id),
            ).fetchone()
            if member is None:
                raise AccessDenied("Business access denied")
            saved = connection.execute("""
                UPDATE workspaces SET data = ?, revision = revision + 1 WHERE business_id = ? AND revision = ?
            """, (data, scope.business_id, before.revision))
            if saved.rowcount != 1:
                raise Conflict("The workspace was updated concurrently")

    def revoke(self, actor_id: str) -> None:
        """Local administrative operation, without an HTTP route."""
        with self._connection() as connection:
            connection.execute("UPDATE memberships SET active = 0 WHERE actor_id = ?", (actor_id,))
