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

    def agent_table(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript(f"""
                CREATE TABLE {t3.PREFIX}subagents(subagent_id PRIMARY KEY, thread_id, run_id,
                    child_thread_id, origin, status, started_at, completed_at, payload_json);
                CREATE INDEX by_parent ON {t3.PREFIX}subagents(thread_id,status,run_id);
            """)

    def agent(self, name, run="parent", *, thread="parent", child=None, origin="provider_native",
              status="running", at=2, ended=None, **fields):
        payload = dict(prompt="私密指令", result="私密输出", title="内部标题", **fields)
        self.write("subagents VALUES(?,?,?,?,?,?,?,?,?)",
                   (name, thread, run, child, origin, status, stamp(at), ended, json.dumps(payload)))

    def test_agent_models_and_old_database(self):
        self.task("parent", meta={"modelSelection": {"model": "unrelated-default"}})
        self.task("missing")
        with closing(sqlite3.connect(self.path)) as db:
            db.execute(f"UPDATE {t3.PREFIX}runs SET payload_json=? WHERE run_id='parent'",
                       (json.dumps({"modelSelection": {"model": "gpt-test"}}),))
            db.commit()
        self.tracker.poll()
        rows = {row["run"]: row for row in self.tracker.active}
        self.assertEqual(rows["parent"]["agents"], [
            dict(id="parent", model="gpt-test", origin="main", status="running")])
        self.assertIsNone(rows["missing"]["agents"][0]["model"])
        with closing(sqlite3.connect(self.path)) as db:
            db.execute(f"CREATE TABLE {t3.PREFIX}subagents(subagent_id,thread_id)")
        self.assertFalse(self.tracker.poll())
        self.assertFalse(self.tracker.error)
        self.assertEqual(len(self.tracker.active), 2)

    def test_active_agents_are_attached_to_exact_parent_run_only(self):
        self.agent_table()
        self.task("parent")
        self.task("queued", "queued", tid="parent")
        self.task("other")
        self.task("child-run", tid="child",
                  meta={"lineage": {"relationshipToParent": "subagent", "parentThreadId": "parent"}})
        self.agent("b", child="child", origin="app_owned", status="waiting", at=4,
                   model="default", modelSelection={"model": "selected"}, executedModel="gemini-test")
        self.agent("a", status="pending", modelSelection={"model": "gpt-mini"})
        self.agent("duplicate", child="child", at=5)
        self.agent("c", model="legacy", at=6)
        self.agent("other-agent", run="other", thread="other", model={"not": "text"})
        self.agent("mismatch", run="parent", thread="other")
        self.agent("old", run="previous")
        self.agent("later", run="queued")
        self.agent("orphan", run=None)
        original = self.path.read_bytes()
        self.assertFalse(self.tracker.poll())
        self.assertEqual(original, self.path.read_bytes())
        rows = {row["run"]: row["agents"] for row in self.api.read_sessions()["active"]}
        self.assertEqual(set(rows), {"parent", "other"})
        self.assertEqual(rows["parent"][1:], [
            dict(id="a", model="gpt-mini", origin="provider_native", status="pending"),
            dict(id="b", model="gemini-test", origin="app_owned", status="waiting"),
            dict(id="c", model="legacy", origin="provider_native", status="running")])
        self.assertEqual(rows["other"][1]["id"], "other-agent")
        self.assertIsNone(rows["other"][1]["model"])
        self.assertFalse(self.api.open_session("a"))
        self.assertFalse(self.tracker.recent)

    def test_unavailable_or_inactive_agents_are_not_counted(self):
        self.agent_table()
        self.task("parent")
        for status in ("idle", "completed", "interrupted", "cancelled", "failed", "unknown"):
            self.agent(status, status=status)
        self.agent("ended", ended=stamp(9))
        self.agent("parked", parked=True)
        self.agent("workflow", workflow={"step": 1})
        self.write("subagents VALUES(?,?,?,?,?,?,?,?,?)",
                   ("broken", "parent", "parent", None, "app_owned", "running", stamp(2), None, "{"))
        for name in ("archived", "deleted", "moved", "unrelated", "sideChat", "workflowStep"):
            parent = "other" if name == "unrelated" else "parent"
            lineage = {"relationshipToParent": "subagent", "parentThreadId": parent}
            if name in ("sideChat", "workflowStep"):
                lineage[name] = {}
            meta = {"lineage": lineage}
            if name == "moved":
                meta["handoff"] = {"state": "moved"}
            self.task(name, meta=meta, archived=stamp(2) if name == "archived" else None,
                      deleted=stamp(2) if name == "deleted" else None)
            self.agent(name, child=name)
        self.assertFalse(self.tracker.poll())
        self.assertFalse(self.tracker.error)
        self.assertEqual([len(row["agents"]) for row in self.tracker.active], [1])

    def test_agent_lifecycle_changes_revision_without_new_session_or_alert(self):
        self.agent_table()
        self.task("parent")
        self.tracker.poll()
        before = self.tracker.revision
        for i in range(6):
            self.agent(str(i), at=9-i)
        self.assertFalse(self.tracker.poll())
        self.assertEqual(self.tracker.revision, before+1)
        self.assertEqual([a["id"] for a in self.tracker.active[0]["agents"][1:]], list("543210"))
        self.tracker.poll()
        self.assertEqual(self.tracker.revision, before+1)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute(f"UPDATE {t3.PREFIX}subagents SET status='completed'")
            db.commit()
        self.assertFalse(self.tracker.poll())
        self.assertEqual(self.tracker.revision, before+2)
        self.assertEqual(len(self.tracker.active[0]["agents"]), 1)
        self.assertFalse(self.tracker.recent)

    def test_studio_wait_replacement_and_cancel_are_not_completion(self):
        self.agent_table()
        self.task("parent")
        self.agent("first", status="pending")
        self.assertFalse(self.tracker.poll())
        before = self.tracker.revision
        for status in ("running", "waiting", "running", "interrupted"):
            with closing(sqlite3.connect(self.path)) as db:
                db.execute(f"UPDATE {t3.PREFIX}subagents SET status=?", (status,))
                db.commit()
            self.assertFalse(self.tracker.poll())
            team = self.tracker.active[0]["agents"]
            if status == "interrupted":
                self.assertEqual(len(team), 1)
            else:
                self.assertEqual(team[1]["status"], status)
            self.assertFalse(self.tracker.recent)
        self.assertEqual(self.tracker.revision, before + 4)
        self.agent("replacement", origin="app_owned", executedModel="gemini-test")
        self.assertFalse(self.tracker.poll())
        self.assertEqual(self.tracker.active[0]["agents"][1]["id"], "replacement")
        with closing(sqlite3.connect(self.path)) as db:
            db.execute(f"UPDATE {t3.PREFIX}runs SET status='cancelled',completed_at=?", (stamp(12),))
            db.commit()
        self.assertFalse(self.tracker.poll())
        self.assertEqual(self.tracker.active, [])
        self.assertEqual(self.tracker.recent, [])

    def test_isolated_module_and_api(self):
        self.assertFalse(app.session_tracker().snapshot()["ready"])
        public = {name for name in dir(self.api) if not name.startswith("_")}
        self.assertEqual(public, {"read_status", "save_schedule", "read_sessions", "open_session",
                                  "dismiss_session", "session_sound", "window_action", "save_studio_layout",
                                  "save_studio_motion"})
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
        self.assertEqual((rows["a"]["project_id"], rows["a"]["project"]), (1, "项目"))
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

    def test_clear_visible_reminders_preserves_active_and_new_completions(self):
        self.task("active")
        self.task("first", "completed", stamp(11))
        self.task("second", "completed", stamp(12))
        self.tracker.poll()
        visible = [r["run"] for r in self.api.read_sessions()["recent"]]
        self.task("new", "completed", stamp(13))
        self.tracker.poll()
        revision = self.tracker.revision
        result = self.api.dismiss_session(visible)
        self.assertEqual(result["revision"], revision + 1)
        self.assertEqual([r["run"] for r in result["recent"]], ["new"])
        self.assertEqual([r["run"] for r in result["active"]], ["active"])
        self.assertEqual(self.api.dismiss_session(visible), result)
        self.assertFalse(self.api.dismiss_session(["new"])["recent"])
        self.assertFalse(self.tracker.poll())
        self.assertFalse(self.tracker.recent)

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
