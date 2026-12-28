"""LoadGuard 面板内的本机会话跟踪。只读 T3 状态，提醒仅保存在面板进程内。"""
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import threading
from urllib.parse import quote

DATA = Path(os.environ.get("T3CODE_HOME") or Path.home() / ".t3").expanduser().absolute() / "userdata"
PREFIX = "orchestration_v2_projection_"
QUERY = f"""
SELECT t.thread_id AS id, t.title, p.title AS project, r.run_id AS run, r.status,
       coalesce(json_extract(r.payload_json,'$.startedAt'),r.requested_at) AS started,
       r.completed_at AS ended
FROM {PREFIX}runs r
JOIN {PREFIX}threads t ON t.thread_id=r.thread_id
LEFT JOIN projection_projects p ON p.project_id=t.project_id
WHERE (r.status IN ('queued','preparing','starting','running','waiting')
       OR (r.status='completed' AND r.completed_at>=?))
  AND t.deleted_at IS NULL AND t.archived_at IS NULL
  AND json_extract(t.payload_json,'$.lineage.relationshipToParent') IS NOT 'subagent'
  AND json_extract(t.payload_json,'$.lineage.sideChat') IS NULL
  AND json_extract(t.payload_json,'$.lineage.workflowStep') IS NULL
  AND coalesce(json_extract(t.payload_json,'$.handoff.state'),'') <> 'moved'
ORDER BY r.completed_at DESC, r.requested_at ASC
"""
REQUEST = f"""
SELECT kind FROM {PREFIX}runtime_requests WHERE thread_id=? AND resolved_at IS NULL
  AND status NOT IN ('resolved','cancelled','failed') ORDER BY created_at DESC LIMIT 1
"""
PLAN = f"""
SELECT json_extract(payload_json,'$.steps') FROM {PREFIX}turn_items
WHERE run_id=? AND type='todo_list' AND json_valid(payload_json) ORDER BY ordinal DESC LIMIT 1
"""
ACTIVITY = f"""
SELECT type,status FROM {PREFIX}turn_items WHERE run_id=? ORDER BY ordinal DESC LIMIT 1
"""
ACTIVITIES = {
    "command_execution": "执行命令", "file_change": "修改文件", "dynamic_tool": "调用工具",
    "assistant_message": "生成回复", "file_search": "查找文件", "web_search": "搜索资料",
    "compaction": "整理上下文", "subagent": "等待子任务",
}


def progress(db, row):
    request = db.execute(REQUEST, (row["id"],)).fetchone()
    if request:
        row["activity"] = "等你答复" if request[0] == "user_input" else "等你确认"
        return
    row["activity"] = {"preparing": "准备中", "starting": "启动中", "queued": "排队中",
                       "waiting": "等待中"}.get(row["status"], "执行中")
    if row["status"] != "running":
        return
    plan = db.execute(PLAN, (row["run"],)).fetchone()
    if plan and isinstance(plan[0], str) and plan[0].startswith("["):
        steps = json.loads(plan[0])
        if steps and all(isinstance(s, dict) for s in steps):
            row["done"] = sum(s.get("status") == "completed" for s in steps)
            row["total"] = len(steps)
            row["step"] = next((s.get("text") for s in steps if s.get("status") in ("running", "in_progress")), "")
            row["activity"] = "计划"
            return
    latest = db.execute(ACTIVITY, (row["run"],)).fetchone()
    if latest and latest["status"] in ("running", "in_progress", "streaming"):
        row["activity"] = ACTIVITIES.get(latest["type"], "执行中")


def read_runs(data, since):
    path = data / "statev2.sqlite"
    if not path.is_file():
        raise FileNotFoundError
    # 每次只持有一个短只读事务，不阻碍 T3 切换或重建数据库。
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=.6)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        rows = [dict(r) for r in db.execute(QUERY, (since,))]
        for row in rows:
            if row["status"] != "completed":
                progress(db, row)
        return rows


def thread_url(data, tid):
    environment = (data / "environment-id").read_text(encoding="utf-8").strip()
    if any(not part or part in (".", "..") or any(c in part for c in "/\\\r\n\0")
           for part in (environment, tid)):
        raise ValueError("无效的会话地址")
    return "t3code://threads/" + quote(environment, safe="") + "/" + quote(tid, safe="")


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Tracker:
    def __init__(self, data=DATA):
        self.data = data
        self.since = utc_now()
        self.active = []
        self.recent = []
        self.sound = False
        self.error = ""
        self.ready = False
        self.revision = 0
        self._seen = set()
        self._lock = threading.Lock()
        self._stop = threading.Event()

    def snapshot(self):
        with self._lock:
            return dict(active=self.active, recent=self.recent, sound=self.sound,
                        ready=self.ready, error=self.error, revision=self.revision)

    def set_sound(self, enabled):
        with self._lock:
            self.sound = enabled is True
            self.revision += 1

    def dismiss(self, run):
        with self._lock:
            self.recent = [r for r in self.recent if r["run"] != run]
            self.revision += 1

    def open_run(self, run):
        with self._lock:
            item = next((r for r in self.active + self.recent if r["run"] == run), None)
        if not item:
            return False
        try:
            os.environ.pop("ELECTRON_RUN_AS_NODE", None)
            os.startfile(thread_url(self.data, item["id"]))
        except (OSError, ValueError):
            return False
        if item["status"] == "completed":
            self.dismiss(run)
        return True

    def poll(self):
        try:
            rows = read_runs(self.data, self.since)
        except FileNotFoundError:
            error = "未找到本机 T3 数据，启动 T3 后会自动重试。"
        except (sqlite3.Error, OSError, ValueError):
            error = "暂时无法读取 T3，正在重试。"
        else:
            error = ""
        with self._lock:
            if error:
                if self.error != error:
                    self.error = error
                    self.revision += 1
                return False
            active, fresh = {}, []
            for row in rows:
                if row["status"] == "completed":
                    if row["run"] not in self._seen:
                        self._seen.add(row["run"])
                        fresh.append(row)
                else:
                    old = active.get(row["id"])
                    if not old or (old["status"] == "queued" and row["status"] != "queued"):
                        active[row["id"]] = row
            if fresh:
                recent = {}
                for row in sorted(fresh + self.recent, key=lambda r: r["ended"], reverse=True):
                    recent.setdefault(row["id"], row)
                self.recent = list(recent.values())[:5]
            current = list(active.values())
            if fresh or not self.ready or self.error or self.active != current:
                self.revision += 1
            self.active, self.ready, self.error = current, True, ""
            return bool(fresh)

    def watch(self, notify, wait=None):
        wait = wait or self._stop.wait
        last = -1
        while not self._stop.is_set():
            fresh = self.poll()
            state = self.snapshot()
            if state["revision"] != last and not self._stop.is_set():
                last = state["revision"]
                notify(fresh, state["sound"])
            if self._stop.is_set() or wait(3 if not state["error"] else 12):
                break

    def stop(self):
        self._stop.set()
