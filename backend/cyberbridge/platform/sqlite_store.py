"""Offline transaction store for loopback development."""

from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
import sqlite3

from ..core.access import AccessDenied, BusinessScope
from .storage import Conflict, Membership, Snapshot, StoreUnavailable, Workspace, encode_for_scope, read_workspace


@dataclass(frozen=True, slots=True)
class ImageWrite:
    capture_id: str
    content: bytes
    expires: int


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
                CREATE TABLE IF NOT EXISTS evidence_images (
                    business_id TEXT NOT NULL, capture_id TEXT NOT NULL, content BLOB NOT NULL, expires INTEGER NOT NULL,
                    PRIMARY KEY (business_id, capture_id), FOREIGN KEY (business_id) REFERENCES workspaces(business_id)
                );
                CREATE INDEX IF NOT EXISTS evidence_expiration ON evidence_images(expires);
            """)

    @contextmanager
    def _connection(self):
        try:
            with closing(sqlite3.connect(self.path, timeout=5)) as connection, connection:
                connection.execute("PRAGMA foreign_keys = ON")
                connection.execute("PRAGMA secure_delete = ON")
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
        self.save_evidence(scope, before, workspace)

    def save_evidence(self, scope: BusinessScope, before: Snapshot, workspace: Workspace,
                      *, image: ImageWrite | None = None, delete: str | None = None) -> None:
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
            if image:
                connection.execute("INSERT INTO evidence_images VALUES (?, ?, ?, ?)",
                                   (scope.business_id, image.capture_id, image.content, image.expires))
            if delete:
                connection.execute("DELETE FROM evidence_images WHERE business_id = ? AND capture_id = ?",
                                   (scope.business_id, delete))

    def evidence_image(self, scope: BusinessScope, capture_id: str, now: int) -> bytes | None:
        with self._connection() as connection:
            row = connection.execute("""
                SELECT e.content FROM evidence_images e JOIN memberships m ON m.business_id = e.business_id
                WHERE e.business_id = ? AND m.actor_id = ? AND m.active = 1 AND e.capture_id = ? AND e.expires > ?
            """, (scope.business_id, scope.actor_id, capture_id, now)).fetchone()
        return row[0] if row else None

    def purge_evidence(self, now: int) -> None:
        with self._connection() as connection:
            connection.execute("DELETE FROM evidence_images WHERE expires <= ?", (now,))

    def revoke(self, actor_id: str) -> None:
        """Local administrative operation, without an HTTP route."""
        with self._connection() as connection:
            connection.execute("UPDATE memberships SET active = 0 WHERE actor_id = ?", (actor_id,))
