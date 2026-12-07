"""Rollback compatibility: snapshots written by this release must stay readable and writable by the deployed
Phase 6 release (5f86028), and Phase 6 writes must not lose recovery progress or instructions."""
from contextlib import closing
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4
import zipfile
from cyberbridge.core.access import BusinessScope
from cyberbridge.core.models import Action, ActionStatus, BusinessProfile
from cyberbridge.platform.http import dispatch
from cyberbridge.platform.service import Platform
from cyberbridge.platform.sqlite_store import SQLiteStore
from cyberbridge.platform.storage import (
    ACTION_FIELDS, INSTRUCTIONS_KEY, StoreUnavailable, Workspace, read_workspace, workspace_json,
)
from test_phase4_workflows import case
from test_platform import business
ROOT = Path(__file__).resolve().parent.parent
DEPLOYED = "5f86028"
ACTOR = "dev-demo-one"
PHASE6_DRIVER = r'''
import json, sys
from pathlib import Path
from cyberbridge.platform.http import dispatch
from cyberbridge.platform.service import Platform
from cyberbridge.platform.sqlite_store import SQLiteStore
path, actor, mode = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
platform = Platform(SQLiteStore(path))
def call(method, url, data=None):
    result = dispatch(platform, actor, method, url, data)
    if result.status != 200:
        raise SystemExit(f"{method} {url} -> {result.status} {result.data}")
    return result.data
out = {}
view = call("GET", "/api/recover")["response"]["incidents"]
out["before"] = [{"id": c["id"], "status": c["status"], "tasks": c["tasks"]} for c in view]
if mode == "write":
    first = view[0]
    call("PATCH", f"/api/actions/{first['tasks'][1]['id']}", {"status": "done"})
    call("PATCH", f"/api/recover/incidents/{first['id']}", {"status": "contained"})
    created = call("POST", "/api/recover/incidents", json.loads(sys.argv[4]))
    out["created"] = created["response"]["incidents"][-1]["id"]
    out["workspace_assets"] = len(call("GET", "/api/workspace")["workspace"]["assets"])
print(json.dumps(out))
'''
def git_available() -> bool:
    if not shutil.which("git"):
        return False
    probe = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{DEPLOYED}^{{commit}}"], capture_output=True)
    return probe.returncode == 0
class SnapshotShapeTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = SQLiteStore(Path(folder.name) / "shape.sqlite3")
        self.platform = Platform(self.store)
        self.platform.onboard(ACTOR, business("Fictional Melati"))
    def call(self, method, path, data=None):
        result = dispatch(self.platform, ACTOR, method, path, data)
        self.assertEqual(200, result.status, result.data)
        return result.data
    def raw(self):
        scope = self.platform.scope(ACTOR)
        with closing(sqlite3.connect(self.store.path)) as connection:
            return json.loads(connection.execute("SELECT data FROM workspaces WHERE business_id = ?", (scope.business_id,)).fetchone()[0])
    def test_persisted_actions_keep_only_phase6_fields_and_instructions_move_to_the_case(self):
        incident = self.call("POST", "/api/recover/incidents", case())["response"]["incidents"][-1]
        self.call("PATCH", f"/api/actions/{incident['tasks'][0]['id']}", {"status": "done"})
        stored = self.raw()
        for action in stored["actions"]:
            self.assertLessEqual(set(action), set(ACTION_FIELDS))
            self.assertLessEqual(len(action["title"]), 120, "Phase 6 limits titles to 120 characters")
        sidecar = stored["recoveries"][incident["id"]][INSTRUCTIONS_KEY]
        self.assertEqual({task["id"] for task in incident["tasks"]}, set(sidecar))
        view = self.call("GET", "/api/recover")["response"]["incidents"][0]
        self.assertEqual(sidecar[view["tasks"][0]["id"]], view["tasks"][0]["instructions"])
        self.assertNotIn(INSTRUCTIONS_KEY, view, "the sidecar is internal storage")
        self.assertNotIn(INSTRUCTIONS_KEY, json.dumps(self.call("GET", "/api/workspace")))
    def test_interim_inline_format_is_read_and_rewritten_rollback_safe(self):
        incident = self.call("POST", "/api/recover/incidents", case())["response"]["incidents"][-1]
        stored = self.raw()
        for action in stored["actions"]:
            if action["incident_id"] == incident["id"]:
                action["instructions"] = stored["recoveries"][incident["id"]][INSTRUCTIONS_KEY][action["record_id"]]
        for value in stored["recoveries"].values():
            value.pop(INSTRUCTIONS_KEY, None)
        scope = self.platform.scope(ACTOR)
        legacy = read_workspace(json.dumps(stored), scope.business_id)
        self.assertTrue(all(item.instructions for item in legacy.actions if item.incident_id == incident["id"]))
        rewritten = json.loads(workspace_json(legacy))
        self.assertTrue(all("instructions" not in item for item in rewritten["actions"]))
        self.assertEqual(3, len(rewritten["recoveries"][incident["id"]][INSTRUCTIONS_KEY]))
    def test_malformed_or_orphaned_instructions_fail_closed(self):
        incident = self.call("POST", "/api/recover/incidents", case())["response"]["incidents"][-1]
        scope = self.platform.scope(ACTOR)
        for bad in ([], {"x": 5}, "text"):
            stored = self.raw()
            stored["recoveries"][incident["id"]][INSTRUCTIONS_KEY] = bad
            with self.assertRaises(StoreUnavailable):
                read_workspace(json.dumps(stored), scope.business_id)
        stored = self.raw()
        stored["actions"][0]["unexpected"] = True
        with self.assertRaises(StoreUnavailable):
            read_workspace(json.dumps(stored), scope.business_id)
        orphan = Workspace(BusinessProfile(scope.business_id, "Fictional", "Retail"),
                           actions=(Action(scope.business_id, "loose", "Step", instructions="Text"),))
        with self.assertRaises(ValueError):
            workspace_json(orphan)
    def test_phase6_shaped_snapshot_without_sidecar_still_loads(self):
        incident = self.call("POST", "/api/recover/incidents", case())["response"]["incidents"][-1]
        stored = self.raw()
        for value in stored["recoveries"].values():
            value.pop(INSTRUCTIONS_KEY, None)
        scope = self.platform.scope(ACTOR)
        workspace = read_workspace(json.dumps(stored), scope.business_id)
        self.assertTrue(all(item.instructions is None for item in workspace.actions if item.incident_id == incident["id"]))
@unittest.skipUnless(git_available(), f"Needs git history containing the deployed release {DEPLOYED}")
class DeployedReleaseRoundTripTests(unittest.TestCase):
    """Run the real Phase 6 backend in a separate interpreter against the same database."""
    @classmethod
    def setUpClass(cls):
        cls.folder = TemporaryDirectory()
        archive = subprocess.run(["git", "-C", str(ROOT), "archive", "--format=zip", DEPLOYED, "backend"],
                                 capture_output=True, check=True).stdout
        zipfile.ZipFile(io.BytesIO(archive)).extractall(cls.folder.name)
        cls.phase6 = Path(cls.folder.name) / "backend"
        (cls.phase6 / "driver.py").write_text(PHASE6_DRIVER, encoding="utf-8")
    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()
    def phase6_run(self, database, mode, payload=None):
        command = [sys.executable, "-B", str(self.phase6 / "driver.py"), str(database), ACTOR, mode]
        if payload is not None:
            command.append(json.dumps(payload))
        result = subprocess.run(command, capture_output=True, text=True, timeout=60,
                                env={"PYTHONPATH": str(self.phase6), "CB_LIVE_AI": "false", "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")})
        self.assertEqual(0, result.returncode, result.stderr[-2000:] + result.stdout[-500:])
        return json.loads(result.stdout)
    def test_forward_rollback_and_roll_forward_preserve_identities_instructions_and_progress(self):
        with TemporaryDirectory() as folder:
            database = Path(folder) / "roundtrip.sqlite3"
            platform = Platform(SQLiteStore(database))
            platform.onboard(ACTOR, business("Fictional Melati"))
            def call(method, path, data=None):
                result = dispatch(platform, ACTOR, method, path, data)
                self.assertEqual(200, result.status, result.data)
                return result.data
            # 1. Current release creates a case and completes the first step.
            created = call("POST", "/api/recover/incidents", case())["response"]["incidents"][-1]
            first_task = created["tasks"][0]["id"]
            call("PATCH", f"/api/actions/{first_task}", {"status": "done"})
            before = call("GET", "/api/recover")["response"]["incidents"][0]
            completed_text = before["tasks"][0]["instructions"]
            task_ids = [task["id"] for task in before["tasks"]]
            # 2. Roll back: Phase 6 reads, completes step 2, changes case status and creates its own case.
            phase6 = self.phase6_run(database, "write", case("b", category="files", exposures=["files"], symptoms=["files_missing"], resources=["admin", "backup"]))
            seen = phase6["before"][0]
            self.assertEqual(task_ids, [task["id"] for task in seen["tasks"]])
            self.assertEqual(["done", "open", "open"], [task["status"] for task in seen["tasks"]])
            # 3. Roll forward: the current release sees every change, with no record lost.
            after = {item["id"]: item for item in call("GET", "/api/recover")["response"]["incidents"]}
            first = after[created["id"]]
            self.assertEqual(task_ids, [task["id"] for task in first["tasks"]])
            self.assertEqual(["done", "done", "open"], [task["status"] for task in first["tasks"]])
            self.assertEqual("contained", first["status"])
            self.assertEqual(completed_text, first["tasks"][0]["instructions"], "completed guidance survives a Phase 6 write")
            self.assertTrue(all(task["instructions"] and task["title"] for task in first["tasks"]))
            legacy = after[phase6["created"]]
            self.assertEqual(3, len(legacy["tasks"]))
            self.assertTrue(all(task["instructions"] for task in legacy["tasks"]))
            # 4. Current release writes again; Phase 6 can still read everything (repeatable rollback).
            call("PATCH", f"/api/actions/{first['tasks'][2]['id']}", {"status": "done"})
            again = self.phase6_run(database, "read")
            statuses = {item["id"]: [task["status"] for task in item["tasks"]] for item in again["before"]}
            self.assertEqual(["done", "done", "done"], statuses[created["id"]])
            self.assertIn(phase6["created"], statuses)
            self.assertEqual(phase6["workspace_assets"], len(call("GET", "/api/workspace")["workspace"]["assets"]))
    def test_unfixed_inline_format_is_what_breaks_phase6(self):
        """Documents the blocker: the interim Phase 8 inline key makes Phase 6 unable to load the workspace."""
        with TemporaryDirectory() as folder:
            database = Path(folder) / "inline.sqlite3"
            store = SQLiteStore(database)
            platform = Platform(store)
            platform.onboard(ACTOR, business("Fictional Melati"))
            dispatch(platform, ACTOR, "POST", "/api/recover/incidents", case())
            scope = platform.scope(ACTOR)
            with closing(sqlite3.connect(database)) as connection:
                data = json.loads(connection.execute("SELECT data FROM workspaces").fetchone()[0])
                for action in data["actions"]:
                    action["instructions"] = "Inline text"
                connection.execute("UPDATE workspaces SET data = ? WHERE business_id = ?", (json.dumps(data), scope.business_id))
                connection.commit()
            command = [sys.executable, "-B", str(self.phase6 / "driver.py"), str(database), ACTOR, "read"]
            result = subprocess.run(command, capture_output=True, text=True, timeout=60,
                                    env={"PYTHONPATH": str(self.phase6), "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")})
            self.assertNotEqual(0, result.returncode)
if __name__ == "__main__":
    unittest.main()
