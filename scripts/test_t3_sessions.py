"""在临时数据库验证本机 T3 会话跟踪。跳转只使用模拟 Windows 调用。"""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import t3_sessions as t3
import 负载监控 as app


def stamp(second):
    return f"2026-01-01T12:00:{second:02}.000Z"


class SessionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)
        self.path = self.data / "statev2.sqlite"
        self.environment = self.data / "environment-id"
        self.environment.write_text("local-test", encoding="utf-8")
        self.tracker = t3.Tracker(self.data)
        self.tracker.since = stamp(10)
        self.api = app.DesktopPanel(self.tracker)
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript(f"""
                CREATE TABLE projection_projects(project_id, title);
                INSERT INTO projection_projects VALUES(1,'项目');
                CREATE TABLE {t3.PREFIX}threads(thread_id PRIMARY KEY, title, project_id,
                    payload_json, deleted_at, archived_at);
                CREATE TABLE {t3.PREFIX}runs(run_id, thread_id, status, requested_at, completed_at, payload_json);
                CREATE TABLE {t3.PREFIX}runtime_requests(thread_id, kind, created_at, resolved_at, status);
                CREATE TABLE {t3.PREFIX}turn_items(run_id, ordinal, type, status, payload_json);
            """)

    def write(self, statement, args):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("INSERT OR IGNORE INTO " + t3.PREFIX + statement, args)
            db.commit()

    def task(self, name, status="running", end=None, *, tid=None, meta=None, archived=None, deleted=None):
        tid = tid or name
        self.write("threads VALUES(?,?,1,?,?,?)", (tid, "<标题>", json.dumps(meta or {}), deleted, archived))
        self.write("runs VALUES(?,?,?,?,?,?)", (name, tid, status, stamp(1), end, "{}"))

    def test_isolated_module_and_api(self):
        self.assertFalse(app.session_tracker().snapshot()["ready"])
        public = {name for name in dir(self.api) if not name.startswith("_")}
        self.assertEqual(public, {"read_status", "save_schedule", "read_sessions", "open_session",
                                  "dismiss_session", "session_sound", "window_action"})
        self.assertFalse(self.api.window_action("pin"))

    def test_exclusions_and_duplicate_queued(self):
        self.task("earlier", "completed", stamp(9))
        self.task("archived", archived=stamp(1))
        self.task("deleted", deleted=stamp(1))
        for i, lineage in enumerate([{"relationshipToParent": "subagent"}, {"sideChat": {}}, {"workflowStep": {}}]):
            self.task(str(i), meta={"lineage": lineage})
        self.task("moved", meta={"handoff": {"state": "moved"}})
        for status in ("failed", "interrupted", "cancelled"):
            self.task(status, status, stamp(12))
        self.task("q", "queued", tid="active")
        self.task("r", tid="active")
        original = self.path.read_bytes()
        self.assertFalse(self.tracker.poll())
        self.assertEqual([r["run"] for r in self.tracker.active], ["r"])
        self.assertEqual(self.path.read_bytes(), original)
        self.assertTrue(self.tracker.ready)
        self.assertFalse(self.tracker.recent)

    def test_activity_plan_and_pending_request(self):
        for name in ("a", "b", "c", "d"):
            self.task(name)
        steps = [{"status": "completed"}, {"status": "in_progress", "text": "第二步"}]
        self.write("turn_items VALUES(?,1,'todo_list','completed',?)", ("a", json.dumps({"steps": steps})))
        self.write("turn_items VALUES(?,1,'command_execution','running','{}')", ("b",))
        self.write("runtime_requests VALUES(?,?,1,NULL,'pending')", ("c", "user_input"))
        self.write("runtime_requests VALUES(?,?,1,NULL,'pending')", ("d", "approval"))
        self.tracker.poll()
        rows = {r["run"]: r for r in self.tracker.active}
        self.assertEqual((rows["a"]["done"], rows["a"]["total"], rows["a"]["step"]), (1, 2, "第二步"))
        self.assertEqual([rows[x]["activity"] for x in "bcd"], ["执行命令", "等你答复", "等你确认"])
        self.assertEqual(rows["a"]["project"], "项目")
        self.assertNotIn("total", rows["b"])

    def test_short_tasks_limit_and_clear(self):
        self.tracker.poll()
        for i in range(7):
            self.task(str(i), "completed", stamp(10 + i))
        self.task("last", "completed", stamp(17), tid="6")
        self.assertTrue(self.tracker.poll())
        self.assertEqual([r["run"] for r in self.tracker.recent], ["last", "5", "4", "3", "2"])
        self.assertEqual(len(self.api.dismiss_session("last")["recent"]), 4)
        revision = self.tracker.revision
        self.assertFalse(self.tracker.poll())
        self.assertEqual(self.tracker.revision, revision)
        self.assertEqual(len(self.tracker.recent), 4)
        self.task("next", "completed", stamp(18), tid="6")
        self.assertTrue(self.tracker.poll())
        self.assertEqual(self.tracker.recent[0]["run"], "next")

    def test_late_and_simultaneous_completions_without_replaying_dismissed_runs(self):
        self.task("first", "completed", stamp(20))
        self.assertTrue(self.tracker.poll())
        self.tracker.dismiss("first")
        self.task("late", "completed", stamp(12))
        self.task("same", "completed", stamp(20))
        self.task("active")
        rows = t3.read_runs(self.data, stamp(10), self.tracker._seen)
        self.assertEqual({r["run"] for r in rows}, {"late", "same", "active"})
        self.assertTrue(self.tracker.poll())
        self.assertEqual([r["run"] for r in self.tracker.recent], ["same", "late"])
        self.assertFalse(self.tracker.poll())

    def test_thread_plan_uses_latest_valid_step_of_current_run(self):
        self.task("live", tid="thread")
        with closing(sqlite3.connect(self.path)) as db:
            table = t3.PREFIX + "turn_items"
            db.execute(f"ALTER TABLE {table} ADD COLUMN thread_id")
            db.execute(f"CREATE INDEX plans ON {table}(thread_id,type,status)")
            for i, run in enumerate(("live", "live", "older")):
                payload = json.dumps({"steps": [{"status": "running", "text": str(i)}]})
                db.execute(f"INSERT INTO {table} VALUES(?,?,'todo_list','completed',?,'thread')", (run, i, payload))
            db.execute(f"INSERT INTO {table} VALUES('live',5,'todo_list','completed','broken','thread')")
            db.commit()
        self.assertFalse(self.tracker.poll())
        self.assertEqual(self.tracker.active[0]["step"], "1")

    def test_reopen_discards_old_alerts_and_resets_sound(self):
        self.task("old", "completed", stamp(11))
        self.assertTrue(self.api.session_sound(True)["sound"])
        self.assertTrue(self.tracker.poll())
        self.tracker.stop()
        reopened = t3.Tracker(self.data)
        reopened.since = stamp(12)
        self.assertFalse(reopened.poll())
        self.assertFalse(reopened.snapshot()["sound"])
        self.assertFalse(reopened.snapshot()["recent"])

    def test_open_only_known_and_dismiss_after_success(self):
        self.task("done", "completed", stamp(10), tid="会话 1")
        self.task("live")
        self.tracker.poll()
        with patch.object(t3.os, "startfile") as launch:
            self.assertFalse(self.api.open_session("file:///test"))
            self.environment.write_text("../bad", encoding="utf-8")
            self.assertFalse(self.api.open_session("done"))
            launch.assert_not_called()
            self.environment.write_text("local-test", encoding="utf-8")
            launch.side_effect = OSError
            self.assertFalse(self.api.open_session("done"))
            self.assertEqual(len(self.tracker.recent), 1)
            launch.side_effect = None
            self.assertTrue(self.api.open_session("live"))
            self.assertEqual(len(self.tracker.recent), 1)
            self.assertTrue(self.api.open_session("done"))
            launch.assert_called_with("t3code://threads/local-test/%E4%BC%9A%E8%AF%9D%201")
            self.assertFalse(self.tracker.recent)
            self.assertFalse(self.api.open_session("done"))

    def test_missing_and_incompatible_database_recovers(self):
        self.task("done", "completed", stamp(11))
        backup = self.path.with_suffix(".test")
        self.path.rename(backup)
        self.assertFalse(self.tracker.poll())
        self.assertTrue(self.tracker.error)
        self.assertFalse(self.path.exists())
        self.path.write_bytes(b"broken")
        self.assertFalse(self.tracker.poll())
        self.assertTrue(self.tracker.error)
        backup.replace(self.path)
        self.assertTrue(self.tracker.poll())
        self.assertFalse(self.tracker.error)

    def test_worker_stops_after_notification(self):
        self.task("done", "completed", stamp(11))
        self.api.session_sound(True)
        calls = []

        def notify(fresh, sound):
            calls.append((fresh, sound))
            self.tracker.stop()

        self.tracker.watch(notify)
        self.assertEqual(calls, [(True, True)])


if __name__ == "__main__":
    unittest.main()
