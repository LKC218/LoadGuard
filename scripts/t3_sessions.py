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


def model_sql(source):
    """只投影模型名。优先使用执行模型，其次为本轮所选模型和旧版模型字段。"""
    fields = ("executedModel", "modelSelection.model", "model")
    return "coalesce(" + ", ".join(
        f"CASE WHEN json_type({source}.payload_json,'$.{field}')='text' "
        f"THEN nullif(trim(json_extract({source}.payload_json,'$.{field}')),'') END"
        for field in fields) + ")"


# 分开查询活动与完成记录。完成分支从可见会话按时间查找，保留与 T3
# 最近执行记录索引一致的条件。没有该索引的旧库也能按相同语义查询。
QUERY = f"""
WITH matching AS (
    SELECT thread_id, run_id, status, requested_at, completed_at, payload_json
    FROM {PREFIX}runs WHERE status IN ('queued','preparing','starting','running','waiting')
    UNION ALL
    SELECT r.thread_id, r.run_id, r.status, r.requested_at, r.completed_at, r.payload_json
    FROM {PREFIX}threads t CROSS JOIN {PREFIX}runs r ON r.thread_id=t.thread_id
    WHERE t.deleted_at IS NULL AND t.archived_at IS NULL
      AND r.status='completed' AND r.completed_at>=?
      AND (r.completed_at IS NULL)=0 AND r.status<>'queued'
      AND NOT (r.status='cancelled' AND json_extract(r.payload_json,'$.startedAt') IS NULL)
      AND r.run_id NOT IN (SELECT value FROM json_each(?))
)
SELECT t.thread_id AS id, t.title, t.project_id, p.title AS project, r.run_id AS run, r.status,
       coalesce(json_extract(r.payload_json,'$.startedAt'),r.requested_at) AS started,
       r.completed_at AS ended,
       CASE WHEN r.status<>'completed' THEN {model_sql('r')} END AS model
FROM matching r
CROSS JOIN {PREFIX}threads t ON t.thread_id=r.thread_id
LEFT JOIN projection_projects p ON p.project_id=t.project_id
WHERE t.deleted_at IS NULL AND t.archived_at IS NULL
  AND json_extract(t.payload_json,'$.lineage.relationshipToParent') IS NOT 'subagent'
  AND json_extract(t.payload_json,'$.lineage.sideChat') IS NULL
  AND json_extract(t.payload_json,'$.lineage.workflowStep') IS NULL
  AND coalesce(json_extract(t.payload_json,'$.handoff.state'),'') <> 'moved'
ORDER BY r.completed_at DESC, r.requested_at ASC
"""
# 原生助手可以没有独立的 run。按父会话和父 run 查询 T3 的助手投影，
# 不从同一会话下其他轮次、助手标题或对话内容推断当前的协作关系。
AGENT_COLUMNS = {"thread_id", "run_id", "subagent_id", "child_thread_id", "origin",
                 "status", "started_at", "completed_at", "payload_json"}
AGENTS = f"""
SELECT s.run_id, s.subagent_id, s.child_thread_id, s.origin, s.status,
       {model_sql('s')} AS model
FROM json_each(?) AS parent
CROSS JOIN {PREFIX}subagents s ON s.thread_id=json_extract(parent.value,'$[0]')
                             AND s.run_id=json_extract(parent.value,'$[1]')
LEFT JOIN {PREFIX}threads c ON c.thread_id=s.child_thread_id
WHERE s.status IN ('pending','running','waiting') AND s.completed_at IS NULL
  AND s.origin IN ('provider_native','app_owned')
  AND json_valid(s.payload_json) AND json_extract(s.payload_json,'$.workflow') IS NULL
  AND coalesce(json_extract(s.payload_json,'$.parked'),0)=0
  AND c.archived_at IS NULL AND c.deleted_at IS NULL
  AND (c.thread_id IS NULL OR CASE WHEN json_valid(c.payload_json) THEN
       json_extract(c.payload_json,'$.lineage.relationshipToParent')='subagent'
       AND json_extract(c.payload_json,'$.lineage.parentThreadId')=s.thread_id
       AND json_extract(c.payload_json,'$.lineage.workflowStep') IS NULL
       AND json_extract(c.payload_json,'$.lineage.sideChat') IS NULL
       AND json_extract(c.payload_json,'$.handoff.state') IS NOT 'moved' END)
ORDER BY s.started_at, s.subagent_id
"""
REQUEST = f"""
SELECT kind FROM {PREFIX}runtime_requests WHERE thread_id=? AND resolved_at IS NULL
  AND status NOT IN ('resolved','cancelled','failed') ORDER BY created_at DESC LIMIT 1
"""
PLAN = f"""
SELECT json_extract(payload_json,'$.steps') FROM {PREFIX}turn_items
WHERE run_id=? AND type='todo_list' AND json_valid(payload_json) ORDER BY ordinal DESC LIMIT 1
"""
# 一元 + 仅阻止按 ordinal 索引倒扫整个长任务，先按会话、类型筛选少量计划再排序。
THREAD_PLAN = f"""
SELECT json_extract(payload_json,'$.steps') FROM {PREFIX}turn_items
WHERE thread_id=? AND run_id=? AND type='todo_list' AND json_valid(payload_json)
ORDER BY +ordinal DESC LIMIT 1
"""
ACTIVITY = f"""
SELECT type,status FROM {PREFIX}turn_items WHERE run_id=? ORDER BY ordinal DESC LIMIT 1
"""
ACTIVITIES = {
    "command_execution": "执行命令", "file_change": "修改文件", "dynamic_tool": "调用工具",
    "assistant_message": "生成回复", "file_search": "查找文件", "web_search": "搜索资料",
    "compaction": "整理上下文", "subagent": "等待子任务",
}


def progress(db, row, by_thread):
    request = db.execute(REQUEST, (row["id"],)).fetchone()
    if request:
        row["activity"] = "等你答复" if request[0] == "user_input" else "等你确认"
        return
    row["activity"] = {"preparing": "准备中", "starting": "启动中", "queued": "排队中",
                       "waiting": "等待中"}.get(row["status"], "执行中")
    if row["status"] != "running":
        return
    if by_thread:
        plan = db.execute(THREAD_PLAN, (row["id"], row["run"])).fetchone()
    else:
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


def attach_agents(db, active):
    """一次批量读取当前轮次的直属助手。旧库缺少投影时保留主角色。"""
    if not active:
        return
    columns = {col[1] for col in db.execute(f"PRAGMA table_info({PREFIX}subagents)")}
    if not AGENT_COLUMNS.issubset(columns):
        return
    parents = [(row["id"], run) for run, row in active.items()]
    seen = set()
    for item in db.execute(AGENTS, (json.dumps(parents),)):
        run = item["run_id"]
        # 同一子会话只占一个座位，没有子会话的原生助手用助手标识区分。
        key = (run, item["child_thread_id"] or item["subagent_id"])
        if key in seen:
            continue
        seen.add(key)
        active[run]["agents"].append(dict(id=item["subagent_id"], model=item["model"],
                                         origin=item["origin"], status=item["status"]))


def read_runs(data, since, seen=()):
    path = data / "statev2.sqlite"
    if not path.is_file():
        raise FileNotFoundError
    # 每次只持有一个短只读事务，不阻碍 T3 切换或重建数据库。
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=.6)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        # 只排除已经处理的完成记录，不移动时间下界，以免漏掉延迟入库的短任务。
        rows = [dict(r) for r in db.execute(QUERY, (since, json.dumps(list(seen))))]
        by_thread = any(col[1] == "thread_id" for col in db.execute(f"PRAGMA table_info({PREFIX}turn_items)"))
        active = {}
        for row in rows:
            model = row.pop("model")
            if row["status"] != "completed":
                progress(db, row, by_thread)
                row["agents"] = [dict(id=row["run"], model=model, origin="main", status=row["status"])]
                active[row["run"]] = row
        attach_agents(db, active)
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
        # 批量移除只匹配点击时显示的轮次，保留同时到达的新提醒。
        runs = run if isinstance(run, list) else [run]
        with self._lock:
            remaining = [r for r in self.recent if r["run"] not in runs]
            if len(remaining) != len(self.recent):
                self.recent = remaining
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
            rows = read_runs(self.data, self.since, self._seen)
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
