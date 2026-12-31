"""LoadGuard · Windows 后台负载监控。用 python 负载监控.py start / status / stop。"""

import argparse
import base64
from collections import defaultdict, deque
from contextlib import contextmanager
import ctypes as ct
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import http.client
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

import win32api
import win32com.client
import win32con as con
import win32cred
import win32event as event
import win32gui as gui
import win32pdh as pdh
import win32process as proc
import win32ts
import importlib.util as util
from functools import lru_cache

# 登录快捷方式以 -I 启动，只从当前脚本旁加载救援模块。
_spec = util.spec_from_file_location("负载救援", Path(__file__).with_name("负载救援.py"))
rescue = util.module_from_spec(_spec)
sys.modules[_spec.name] = rescue
_spec.loader.exec_module(rescue)

# 全机占用观察与可逆的后台候选选择。该模块不提供电源、网络或远程控制接口。
_apps_spec = util.spec_from_file_location("全机调度", Path(__file__).with_name("全机调度.py"))
apps = util.module_from_spec(_apps_spec)
sys.modules[_apps_spec.name] = apps
_apps_spec.loader.exec_module(apps)

_gpu_spec = util.spec_from_file_location("显卡读数", Path(__file__).with_name("显卡读数.py"))
telemetry = util.module_from_spec(_gpu_spec)
_gpu_spec.loader.exec_module(telemetry)

_event_spec = util.spec_from_file_location("显卡事件", Path(__file__).with_name("显卡事件.py"))
gpu_events = util.module_from_spec(_event_spec)
_event_spec.loader.exec_module(gpu_events)

_scan_spec = util.spec_from_file_location("进程快照", Path(__file__).with_name("进程快照.py"))
process_scan = util.module_from_spec(_scan_spec)
_scan_spec.loader.exec_module(process_scan)


ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "runtime"
PREFERENCES = ROOT / ".local" / "scheduling.json"
PANEL_PREFERENCES = ROOT / ".local" / "panel.json"
WEBVIEW_ARGUMENTS = "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"
STATUS = DATA / "负载监控状态.json"
LOG = DATA / "负载监控记录.txt"
PANEL = ROOT / "ui" / "dashboard.html"
VERSION_FILE = ROOT / "VERSION"
try:
    APP_VERSION = VERSION_FILE.read_text(encoding="utf-8-sig").strip()
except OSError:
    APP_VERSION = "0.0.0-dev"
if not re.fullmatch(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?", APP_VERSION):
    raise RuntimeError("VERSION 不是有效的 SemVer")
BRAND = PANEL.parent / "brand"
APP_ICON = BRAND / "loadguard.ico"
PANEL_TITLE = "LoadGuard · 电脑负载与任务保护"
STOP = r"Local\PlaywrightLoadMonitor.v1.Stop"
PANEL_EXIT = r"Local\LoadGuard.PanelExit.v1"
SESSION = win32ts.ProcessIdToSessionId(os.getpid())
INTERVAL = 5
# 企业微信默认关闭。本机托盘告警使用独立的账户设置，不能开启外发。
REMINDERS_ENABLED = False
CPU_LOW = proc.BELOW_NORMAL_PRIORITY_CLASS
GPU_LOW = 1


def gpu_usage(engines):
    """同一物理引擎按 PID 累加，跨引擎取峰值，避免把并行队列重复计入。"""
    totals = defaultdict(float)
    per_pid = defaultdict(float)
    for name, value in engines.items():
        match = re.fullmatch(r"pid_(\d+)_luid_(.+)_engtype_(?:High Priority )?(3D|Compute)(?:[ _]\d+)?",
                             name, re.I)
        if match:
            pid, engine, kind = match.groups()
            totals[kind.lower(), engine] += max(0, value)
            per_pid[int(pid)] = max(per_pid[int(pid)], min(100, value))
    def peak(kind):
        return max((min(100, v) for (k, _), v in totals.items() if k == kind), default=None)
    return peak("3d"), peak("compute"), dict(per_pid) if totals else None


class Counters:
    """PDH 计数器按两次采样间隔计算，无需不断启动外部程序。"""

    def __init__(self):
        self.q = pdh.OpenQuery()
        self.cpu = pdh.AddEnglishCounter(self.q, r"\Processor(_Total)\% Processor Time")
        self.gpu = pdh.AddEnglishCounter(self.q, r"\GPU Engine(*)\Utilization Percentage")
        try:
            self.vram = pdh.AddEnglishCounter(self.q, r"\GPU Adapter Memory(*)\Dedicated Usage")
        except pdh.error:
            self.vram = None
        pdh.CollectQueryData(self.q)

    def read(self):
        pdh.CollectQueryData(self.q)
        cpu = pdh.GetFormattedCounterValue(self.cpu, pdh.PDH_FMT_DOUBLE)[1]
        try:
            engines = pdh.GetFormattedCounterArray(self.gpu, pdh.PDH_FMT_DOUBLE)
        except (pdh.error, pdh.counter_status_error):
            engines = {}
        graphics, compute, self.gpu_pids = gpu_usage(engines)
        gpu = max((v for v in (graphics, compute) if v is not None), default=None)
        vram = None
        try:
            if self.vram is not None:
                usage = pdh.GetFormattedCounterArray(self.vram, pdh.PDH_FMT_LARGE)
                vram = max((v / 2**30 for v in usage.values() if v >= 0), default=None)
        except (pdh.error, pdh.counter_status_error):
            pass
        mem = win32api.GlobalMemoryStatusEx()
        commit = 100 * (1 - mem["AvailPageFile"] / mem["TotalPageFile"])
        return Load(cpu, gpu, mem["AvailPhys"] / 2**30, commit, graphics, compute, vram)

    def close(self):
        pdh.CloseQuery(self.q)


@dataclass
class Load:
    cpu: float
    gpu: float | None
    free: float
    commit: float
    graphics: float | None = None
    compute: float | None = None
    vram: float | None = None
    hotspot: int | None = None

    def restart_cause(self, stalled):
        # 提交量可能先于物理内存耗尽。单纯计算满载不触发重启。
        if self.commit >= 98 or (self.commit >= 95 and self.free <= 1):
            return rescue.MEMORY_CAUSE
        if stalled and (self.cpu >= 95 or (self.gpu or 0) >= 95 or self.commit >= 95):
            return "桌面持续无响应且负载过高"
        return ""

    def surge(self):
        if self.commit >= apps.COMMIT_SURGE or self.free <= 1.5:
            return "内存压力过高"
        if (self.hotspot or 0) >= 100:
            return "显卡热点偏高"
        if self.cpu >= 85 and (self.gpu or 0) >= 90:
            return "CPU 和显卡同时高负载"
        return ""

    def reasons(self):
        return [name for name, high in (
            ("CPU", self.cpu >= 85), ("显卡", (self.gpu or 0) >= 90),
            ("可用内存", self.free <= 3), ("系统提交量", self.commit >= apps.COMMIT_WARNING)
        ) if high]

    def cool(self):
        return (self.cpu < 70 and self.gpu is not None and self.gpu < 75
                and self.free > 5 and self.commit < 78)

    def summary(self):
        gpu = "暂不可用" if self.gpu is None else f"{self.gpu:.0f}%"
        return f"CPU {self.cpu:.0f}%  GPU {gpu}  可用 {self.free:.1f} GB  提交 {self.commit:.0f}%"


class Policy:
    active = False
    since = None
    last_sample = None

    mode = "日常"

    def update(self, load, now, mode="日常"):
        if mode != self.mode:
            self.mode, self.active, self.since = mode, False, None
        # 采样中断期间不累计高负载或恢复时长。
        if self.last_sample is not None and now - self.last_sample > INTERVAL * 2.5:
            self.since = None
        self.last_sample = now
        if mode == "无人值守":
            condition = ((load.free > 4 and load.commit < apps.COMMIT_WARNING and load.cpu < 80
                          and load.gpu is not None and load.gpu < 85) if self.active
                         else (load.free <= 3 or load.commit >= apps.COMMIT_WARNING or load.cpu >= 90 or (load.gpu or 0) >= 95))
        elif mode == "渲染":
            condition = ((load.cpu < 60 and load.gpu is not None and load.gpu < 65
                          and load.free > 5 and load.commit < 78) if self.active
                         else (load.cpu >= 70 or (load.gpu or 0) >= 80 or bool(load.reasons())))
        else:
            condition = load.cool() if self.active else bool(load.reasons())
        if not condition:
            self.since = None
        elif self.since is None:
            self.since = now
        elif now - self.since >= (60 if self.active else 15):
            self.active = not self.active
            self.since = None
        return self.active


class Surge:
    """加急限核独立计时，不向救援模块授予任何操作权限。"""
    reason = ""
    since = last = None

    def update(self, load, now, valid):
        if not valid or (self.last is not None and not 0 < now - self.last <= 2.5 * INTERVAL):
            self.reason, self.since = "", None
        self.last = now
        if not valid:
            return ""
        cause = load.surge()
        if self.reason:
            if cause:
                self.reason, self.since = cause, None
            elif self.since is None:
                self.since = now
            elif now - self.since >= 60:
                self.reason, self.since = "", None
        elif not cause:
            self.since = None
        else:
            if self.since is None:
                self.since = now
            if now - self.since >= INTERVAL or load.commit >= 97 or load.free < 1:
                self.reason, self.since = cause, None
        return self.reason


class Recorder:
    """独立轮转，每次采样落盘，不记录命令行、项目、路径和窗口。"""
    def __init__(self, path):
        self.file = RotatingFileHandler(path, maxBytes=4*1024*1024, backupCount=2,
                                       delay=True, encoding="utf-8")
        self.failed = False

    def append(self, record):
        try:
            line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
            if self.file.stream is None:
                self.file.stream = self.file._open()
            if self.file.stream.tell() + len(line.encode()) >= self.file.maxBytes:
                self.file.doRollover()
                self.file.stream = self.file._open()
            stream = self.file.stream
            stream.write(line)
            stream.flush()
            os.fsync(stream.fileno())
            self.failed = False
        except OSError as exc:
            if not self.failed:
                logging.warning("采样记录写入失败 %s", exc)
            self.failed = True

    def close(self):
        self.file.close()


@dataclass
class Row:
    name: str
    pid: int
    parent: int
    born: str
    cmd: str
    ticks: int = 0
    ram: int = 0

    def timestamp(self):
        return born_time(self.born)


@lru_cache(maxsize=1024)
def born_time(born):
    offset = timezone(timedelta(minutes=int(born[21:])))
    return datetime.strptime(born[:21], "%Y%m%d%H%M%S.%f").replace(tzinfo=offset)


def process_records(result):
    """批量读取同一次 WMI 快照，无需对每个进程重新加载 COM 类型信息。"""
    try:
        enum = result._NewEnum()._oleobj_
    except AttributeError:
        # 其他版本的 COM 包装器可能只提供常规迭代。
        yield from result
        return
    # 即使某批不足 32 项也继续读到末尾。中途出错必须让监控按扫描失败处理。
    while batch := enum.Next(32):
        for record in batch:
            yield win32com.client.dynamic.DumbDispatch(record)


PROCESS_NAMES = frozenset(n + ".exe" for n in (
    "chrome", "chrome-headless-shell", "headless_shell", "node", "python", "pythonw", "dotnet",
    "powershell", "pwsh", "cmd", "codex", "t3 code (beta)", "explorer", "gameviewer",
    "gameviewerserver", "robocopy", *apps.EXTRA))
# 只有作业识别、测试分组和面板核验需要参数，其余进程只取名称、父子关系和读数。
COMMAND_NAMES = apps.BROWSERS | {n + ".exe" for n in apps.BATCH} | {
    "node.exe", "python.exe", "pythonw.exe", "dotnet.exe"}


def snapshot(wmi):
    where = " OR ".join(f"Name='{name}'" for name in sorted(PROCESS_NAMES))
    sql = ("SELECT Name,ProcessId,ParentProcessId,CreationDate,CommandLine,KernelModeTime,"
           "UserModeTime,WorkingSetSize FROM Win32_Process "
           f"WHERE SessionId={SESSION} AND ({where})")
    rows = (Row(p.Name.lower(), p.ProcessId, p.ParentProcessId, p.CreationDate, p.CommandLine or "",
                int(p.KernelModeTime or 0) + int(p.UserModeTime or 0), int(p.WorkingSetSize or 0))
            for p in process_records(wmi.ExecQuery(sql, "WQL", 48)))
    return {p.pid: p for p in rows if p.born}


def sample_processes(wmi):
    """常规采样优先批量读取。任一候选未核实就丢弃整批，最终重启复核始终独立查询 WMI。"""
    try:
        return process_scan.read(SESSION, PROCESS_NAMES, COMMAND_NAMES, Row)
    except (AttributeError, OSError, OverflowError, ValueError, win32api.error):
        return snapshot(wmi)


@lru_cache(maxsize=1)
def local_groups():
    """可选本机分组。仅影响显示，未配置时仍能识别无界面测试。"""
    try:
        config = json.loads((ROOT / ".local" / "groups.json").read_text(encoding="utf-8-sig"))
        if isinstance(config, dict):
            return tuple((part.casefold(), label.strip()) for part, label in config.items()
                         if isinstance(label, str) and label.strip() and part)
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        logging.warning("未能读取本机分组，改用默认名称")
    return ()


def browser_jobs(rows, sources):
    """验证无界面模式、独立测试配置和驱动来源。项目名只用于显示。"""
    jobs = {}
    for p in rows.values():
        if p.name not in apps.BROWSERS:
            continue
        if ("--type=" in p.cmd or not re.search(r" --headless(?:=|\s|$)", p.cmd)
                or "--remote-debugging-pipe" not in p.cmd or "playwright_chromiumdev_profile-" not in p.cmd):
            continue
        chain = [p]
        for _ in range(12):
            parent = rows.get(chain[-1].parent)
            if not parent or parent.timestamp() > chain[-1].timestamp():
                break
            chain.append(parent)
            if parent.name == "t3 code (beta).exe":
                break
        verified = (len(chain) >= 2 and chain[1].name == "node.exe" and
                    re.search(r"playwright(?:-core)?[\\/](?:driver|cli\.js|lib[\\/])",
                              chain[1].cmd, re.I))
        host = next((a for a in chain if a.name == "codex.exe"), None)
        paths = "\n".join([p.cmd] + [a.cmd for a in chain if a.name in {"python.exe", "pythonw.exe"}])
        normalized = paths.replace("\\", "/").casefold()
        default = "已核对的测试组" if host and (host.pid, host.born) in sources else "其他自动化测试"
        label = next((name for marker, name in local_groups() if marker in normalized), default)
        # 所有已核实的 Playwright 无界面测试都可进入降载候选，不再依赖项目名称或 Agent。
        eligible = bool(verified)
        jobs[p.pid] = (label, eligible)
    return jobs


def candidates(rows, sources, jobs=None):
    if jobs is None:
        jobs = browser_jobs(rows, sources)
    roots = {pid for pid, (_, eligible) in jobs.items() if eligible}
    for p in rows.values():
        if p.parent in roots and p.name == rows[p.parent].name and p.timestamp() >= rows[p.parent].timestamp():
            match = re.search(r" --type=(gpu-process|renderer)(?:\s|$)", p.cmd)
            if match:
                yield p, match[1] == "gpu-process"


def responsiveness(rows):
    """只检查桌面与 T3 窗口，不读取标题。单个窗口卡住不能推定整机失灵。"""
    hung = ct.windll.user32.IsHungAppWindow
    hung.argtypes = (ct.c_void_p,)
    shell = ct.windll.user32.GetShellWindow
    shell.restype = ct.c_void_p
    desktop = shell()
    windows = []

    def collect(hwnd, _):
        if gui.IsWindowVisible(hwnd):
            p = rows.get(proc.GetWindowThreadProcessId(hwnd)[1])
            if p and p.name == "t3 code (beta).exe":
                windows.append(bool(hung(hwnd)))
        return True

    gui.EnumWindows(collect, None)
    if desktop and not windows and hung(desktop) and not any(p.name == "t3 code (beta).exe" for p in rows.values()):
        return "桌面无响应"
    if not desktop or not windows:
        return "未核实"
    if hung(desktop) and all(windows):
        return "桌面与 T3 均无响应"
    return "部分窗口无响应" if hung(desktop) or any(windows) else "未发现无响应"


class Activity:
    """按自动化浏览器实例记录生命周期，退出不推断任务结果。"""

    def __init__(self):
        self.last = {}
        self.seen = None
        self.at = None
        self.events = deque(maxlen=10)

    def update(self, rows, sources, gpu, tracked, now, stamp, jobs=None):
        if jobs is None:
            jobs = browser_jobs(rows, sources)
        elapsed = now - self.at if self.at is not None else 0
        continuous = 0 < elapsed <= 2.5 * INTERVAL
        seen = {(pid, rows[pid].born): name for pid, (name, _) in jobs.items()}
        for k, name in seen.items():
            if self.seen is None or k not in self.seen:
                self.events.appendleft([stamp, name, k[0], "已检测到"])
        if self.seen is not None:
            for k, name in self.seen.items():
                if k not in seen:
                    self.events.appendleft([stamp, name, k[0], "已退出" if k[0] not in rows else "跟踪中断"])
        self.seen = seen
        self.at = now
        groups, ticks = {}, {}
        for pid, (name, eligible) in jobs.items():
            row = rows[pid]
            entry = groups.setdefault(name, dict(项目=name, 实例=0, 最长秒数=0, 内存MB=0,
                                                 CPU=None, GPU=None, 已降载=0, 可调实例=0))
            entry["实例"] += 1
            entry["可调实例"] += int(eligible)
            age = int((datetime.now(timezone.utc) - row.timestamp()).total_seconds())
            entry["最长秒数"] = max(entry["最长秒数"], age)
        for p in rows.values():
            owner = p.pid if p.pid in jobs else p.parent
            if (owner not in jobs or rows[owner].name != p.name
                    or p.timestamp() < rows[owner].timestamp()):
                continue
            group = groups[jobs[owner][0]]
            key = (p.pid, p.born)
            ticks[key] = p.ticks
            if continuous and key in self.last:
                cpu = max(0, p.ticks - self.last[key]) / 1e7 / elapsed / (os.cpu_count() or 1) * 100
                group["CPU"] = (group["CPU"] or 0) + cpu
            if gpu is not None:
                group["GPU"] = (group["GPU"] or 0) + gpu.get(p.pid, 0)
            group["内存MB"] += p.ram
            item = tracked.get(key)
            if item and (item.cpu is not None or item.gpu is not None):
                group["已降载"] += 1
        self.last = ticks
        for entry in groups.values():
            entry["内存MB"] = round(entry["内存MB"] / 2**20)
            for field in ("CPU", "GPU"):
                if entry[field] is not None:
                    entry[field] = round(min(100, entry[field]), 1)
        busy = sum(apps.protects_job(p) for p in rows.values())
        return {"项目": sorted(groups.values(), key=lambda e: e["GPU"] or 0, reverse=True),
                "测试实例数": len(jobs), "其他作业进程数": busy, "测试活动": list(self.events)}


class Risk:
    """只生成提醒和风险评估，不执行电源操作，也不保存任何重启授权。"""

    def __init__(self):
        self.since = {}
        self.last = None
        self.adjusted = False

    def check(self, load, active, now, adjusted, response, jobs, error):
        if self.last is None or now - self.last > 2.5 * INTERVAL or not active:
            self.since.clear()
            self.adjusted = False
        self.last = now
        self.adjusted |= bool(active and adjusted)
        known = not error and load.gpu is not None and jobs is not None
        flags = {
            "危险": load.free <= 2 or load.commit >= 92,
            "极危": load.free < 1 and load.commit > 95 and known,
            "失灵": response == "桌面与 T3 均无响应" and known,
            "降载": self.adjusted and known,
        }
        for k, enabled in flags.items():
            if active and enabled:
                self.since.setdefault(k, now)
            else:
                self.since.pop(k, None)
        duration = lambda key: max(0, int(now - self.since.get(key, now)))
        level = "预警" if active else "正常"
        if duration("危险") >= 15:
            level = "危险"
        if duration("极危") >= 180:
            level = "极危"
        review = False
        if not known:
            reason = "数据不完整，禁止据此判断重启"
        elif jobs:
            reason = "检测到测试或作业，先保护任务进度"
        elif level != "极危" or duration("降载") < 180 or duration("失灵") < 30:
            reason = "未满足极危、降载无效及持续无响应条件"
        else:
            review = True
            reason = "将继续核实任务、远控与应急条件"
        return dict(风险等级=level, 极端压力秒数=duration("极危"), 持续失灵秒数=duration("失灵"),
                    窗口响应=response, 建议人工复核=review, 重启保护=reason, 自动重启=False)


class Notices:
    def __init__(self):
        self.events = deque(maxlen=24)
        self.sent = {}
        self.previous = None
        self.bad_since = None
        self.offline = False
        self.last_surge = None
        # 从轮转记录恢复最近的真实告警，不把单次进程退出当作系统故障。
        for path in (Path(str(LOG) + ".1"), LOG):
            try:
                for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                    match = re.match(r"^(.{10} .{8}),\d+ (?:WARNING|INFO) \[(正常|预警|危险|极危|监测异常|加急降载)\] (.+)", line)
                    if match:
                        self.events.appendleft(list(match.groups()))
                    elif "持续高负载。已调低" in line and " WARNING " in line:
                        self.events.appendleft([line[:19], "预警", line.split(" WARNING ", 1)[1]])
            except OSError:
                continue

    def update(self, risk, load, error, now, cpus, gpus, stamp):
        level = risk["风险等级"]
        review = risk["建议人工复核"]
        if error:
            if self.bad_since is None:
                self.bad_since = now
        else:
            self.bad_since = None
        failure = self.bad_since is not None and now - self.bad_since >= 30
        messages = []
        if failure and (not self.offline or now - self.sent.get("监测异常", -1e9) >= 600):
            messages.append(("监测异常", "连续 30 秒数据不完整，请检查监控。"))
        self.offline = failure
        key = (level, review)
        if load:
            if level == "正常" and self.previous and self.previous[0] != "正常":
                messages.append(("正常", "负载已回落，解除高负载预警。"))
            elif level != "正常" and (key != self.previous or
                                      (load.reasons() and now - self.sent.get(level, -1e9) >= 600)):
                causes = "、".join(load.reasons()) or "恢复观察"
                info = f"{causes}。已调低 CPU {cpus} 个、GPU {gpus} 个进程的优先级。"
                if not cpus and not gpus:
                    info = f"{causes}。{risk.get('调度模式', '日常')}模式持续监测，未调整进程优先级。"
                if level in ("危险", "极危"):
                    info = (f"内存可用 {load.free:.1f} GB，提交量 {load.commit:.0f}%。"
                            f"降优先级 CPU {cpus} 个、GPU {gpus} 个，限核 {risk.get('限核进程数', 0)} 个。"
                            + risk["重启保护"])
                messages.append((level, info))
            self.previous = key
        # 加急限核可能早于常规预警。首次介入时就记录，恢复观察期间不重复提醒。
        surge = risk.get("加急原因")
        if load and surge and surge != self.last_surge and level not in ("危险", "极危") and not failure:
            messages.append(("加急降载", f"{surge}。{load.summary()}。已限核 {risk['限核进程数']} 个进程。"))
        self.last_surge = surge
        alert = ""
        for tag, msg in messages:
            self.events.appendleft([stamp, tag, msg])
            logging.log(logging.INFO if tag == "正常" else logging.WARNING, "[%s] %s", tag, msg)
            if tag != "正常" and (now - self.sent.get(tag, -1e9) >= 600 or review or tag != "预警"):
                self.sent[tag] = now
                alert = f"{tag} · {msg}"
        return alert


WX_TARGET = "PlaywrightLoadMonitor/WeCom"
WX_PREFIX = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key="


def valid_hook(value):
    return bool(re.fullmatch(re.escape(WX_PREFIX) + r"[A-Za-z0-9_-]{16,128}", value))


def save_hook(value):
    value = value.strip()
    if not valid_hook(value):
        raise ValueError("不是支持的企业微信群机器人地址")
    win32cred.CredWrite(dict(Type=win32cred.CRED_TYPE_GENERIC, TargetName=WX_TARGET,
                             UserName="WeCom", CredentialBlob=value.encode("utf-16-le"),
                             Persist=win32cred.CRED_PERSIST_LOCAL_MACHINE), 0)


def get_hook():
    try:
        record = win32cred.CredRead(WX_TARGET, win32cred.CRED_TYPE_GENERIC)
        blob = record["CredentialBlob"]
        url = blob.decode("utf-16-le") if isinstance(blob, bytes) else blob
        return url if valid_hook(url) else ""
    except (win32api.error, UnicodeError, KeyError, TypeError):
        return ""


def post_wecom(url, text):
    if not valid_hook(url):
        return False
    conn = http.client.HTTPSConnection("qyapi.weixin.qq.com", timeout=6)
    try:
        payload = json.dumps({"msgtype": "text", "text": {"content": text}}, ensure_ascii=False)
        conn.request("POST", url.removeprefix("https://qyapi.weixin.qq.com"),
                     payload.encode("utf-8"), {"Content-Type": "application/json; charset=utf-8"})
        result = conn.getresponse()
        return result.status == 200 and json.loads(result.read(8192)).get("errcode") == 0
    finally:
        conn.close()


class WeCom:
    """仅发送两级严重告警。网络请求不占用采样线程，日志不记录地址和响应原文。"""

    def __init__(self):
        self.last = {}
        self.worker = None
        self.configured = False
        self.check_at = 0
        self.state = ""

    def _send(self, url, text, level):
        try:
            success = post_wecom(url, text)
        except Exception:
            success = False
        self.state = datetime.now().strftime("%H:%M:%S ") + level + ("已发送" if success else "发送失败")
        logging.info("企业微信 %s", self.state)

    def update(self, risk, load, now, stamp):
        if not REMINDERS_ENABLED:
            return "已关闭"
        level = risk["风险等级"]
        if now >= self.check_at:
            self.configured = bool(get_hook())
            self.check_at = now + 15
        if not self.configured:
            return "待配置"
        if level in ("危险", "极危") and now - self.last.get(level, -1e9) >= 600:
            if not self.worker or not self.worker.is_alive():
                url = get_hook()
                if not url:
                    return "待配置"
                self.last[level] = now
                text = (f"【电脑负载 · {level}】{stamp}\n{load.summary()}\n"
                        "请检查任务进度及远程连接。监控不会重启电脑，群内回复不作为授权。")
                self.state = "正在发送"
                self.worker = threading.Thread(target=self._send, args=(url, text, level), daemon=True)
                self.worker.start()
        return self.state or "已配置，尚未发送"


def configure_wecom():
    from tkinter import Tk, messagebox, simpledialog
    root = Tk()
    root.withdraw()
    try:
        value = simpledialog.askstring("企业微信告警", "粘贴指定群的机器人 Webhook 地址。\n"
                                        "只推送危险和极危告警。留空并确认可停用。",
                                        show="●", parent=root)
        if value is None:
            return
        if not value.strip():
            if messagebox.askyesno("停用群告警", "删除本机保存的机器人地址？", parent=root):
                if get_hook():
                    win32cred.CredDelete(WX_TARGET, win32cred.CRED_TYPE_GENERIC)
            return
        save_hook(value)
        messagebox.showinfo("企业微信告警", "地址已存入 Windows 凭据管理器，未发送测试消息。", parent=root)
    except Exception:
        messagebox.showerror("企业微信告警", "无法保存，请检查机器人地址及 Windows 凭据管理器。", parent=root)
    finally:
        root.destroy()


get_gpu = ct.windll.gdi32.D3DKMTGetProcessSchedulingPriorityClass
get_gpu.argtypes = (ct.c_void_p, ct.POINTER(ct.c_int))
set_gpu = ct.windll.gdi32.D3DKMTSetProcessSchedulingPriorityClass
set_gpu.argtypes = (ct.c_void_p, ct.c_int)


def gpu_priority(h):
    value = ct.c_int()
    status = get_gpu(int(h), ct.byref(value))
    if status:
        raise OSError(f"读取 GPU 优先级失败 {status}")
    return value.value


def change_gpu(h, level):
    status = set_gpu(int(h), level)
    if status or gpu_priority(h) != level:
        raise OSError(f"调整 GPU 优先级失败 {status}")


class Adjustment:
    """用原进程句柄恢复，只撤销本程序确实做过且仍然生效的更改。"""
    cpu = gpu = affinity = None
    external = False

    def __init__(self, row, is_gpu):
        self.row, self.is_gpu = row, is_gpu
        self.handle = win32api.OpenProcess(
            con.PROCESS_QUERY_INFORMATION | con.PROCESS_SET_INFORMATION | con.SYNCHRONIZE, False, row.pid)
        actual = proc.GetProcessTimes(self.handle)["CreationTime"]
        if abs((actual - row.timestamp()).total_seconds()) >= .001:
            self.handle.Close()
            raise ValueError("进程已更换")

    def exited(self):
        return event.WaitForSingleObject(self.handle, 0) == event.WAIT_OBJECT_0

    def lower(self):
        h = self.handle
        current = proc.GetPriorityClass(h)
        if self.cpu is None and (current == proc.NORMAL_PRIORITY_CLASS or
                self.row.name in apps.BROWSERS and current == proc.ABOVE_NORMAL_PRIORITY_CLASS):
            proc.SetPriorityClass(h, CPU_LOW)
            self.cpu = current
        if self.is_gpu and self.gpu is None:
            level = gpu_priority(h)
            if level == 2 or (level == 3 and self.row.name in apps.BROWSERS):
                change_gpu(h, GPU_LOW)
                self.gpu = level

    def limit(self, restrict, *, surge=False, follower=False):
        """错峰共用一核，加急共用两核。只撤销本程序最后一次施加的限制。"""
        if (self.is_gpu and self.row.name in apps.BROWSERS) or (not restrict and self.affinity is None):
            return
        current, full = proc.GetProcessAffinityMask(self.handle)
        if self.affinity is not None:
            before, applied = self.affinity
            if current != applied:
                self.affinity = None
                self.external = True
                return
            if not restrict:
                proc.SetProcessAffinityMask(self.handle, before)
                self.affinity = None
                return
        elif self.external or current != full or full.bit_count() < 4:
            return
        else:
            before = current
        cores = [1 << i for i in range(before.bit_length()) if before & (1 << i)]
        count = 1 if follower else 2 if surge else max(2, len(cores)//4)
        reduced = sum(cores[-count:])
        if current != reduced:
            proc.SetProcessAffinityMask(self.handle, reduced)
            self.affinity = (before, reduced)

    def restore(self):
        self.limit(False)
        h = self.handle
        if self.cpu is not None:
            if proc.GetPriorityClass(h) == CPU_LOW:
                proc.SetPriorityClass(h, self.cpu)
            self.cpu = None
        if self.gpu is not None:
            if gpu_priority(h) == GPU_LOW:
                change_gpu(h, self.gpu)
            self.gpu = None


def reconcile(tracked, targets, limits=frozenset(), excluded=apps.BUILTIN, *, surge=False, blender=False,
              followers=frozenset()):
    wanted = {(row.pid, row.born): (row, gpu) for row, gpu in targets
              if row.name not in excluded or (surge and blender and row.name == "blender.exe"
                                               and apps.batch_kind(row) == "后台渲染")}
    for key, item in list(tracked.items()):
        try:
            if item.exited() or key not in wanted:
                if not item.exited():
                    item.restore()
                item.handle.Close()
                del tracked[key]
        except Exception as ex:
            logging.warning("恢复 PID %s 未完成，稍后重试 %s", key[0], ex)
    for key, (row, gpu) in wanted.items():
        try:
            if key not in tracked:
                tracked[key] = Adjustment(row, gpu)
            if gpu:
                tracked[key].is_gpu = True
            follower = key in followers and apps.batch_kind(row) == "压缩解压"
            tracked[key].limit(follower or surge or (row.name in apps.BROWSERS and row.parent in limits),
                               surge=surge, follower=follower)
            tracked[key].lower()
        except Exception as ex:
            # 采样和打开句柄之间，短时渲染进程可能已经退出。
            if getattr(ex, "winerror", None) != 87:
                logging.warning("调度 PID %s 未完成 %s", key[0], ex)


def launch_view(action):
    env = None
    if action == "dashboard":
        hwnd = find_panel()
        if hwnd:
            activate_panel(hwnd)
            return
        # 面板子进程加载期间可能已点退出。只约束托盘启动，不影响单独打开 dashboard。
        env = dict(os.environ, LOADGUARD_TRAY_PID=str(os.getpid()))
    cmd = [str(Path(sys.executable).with_name("pythonw.exe")), "-I", "-B",
           str(Path(__file__).resolve()), action]
    subprocess.Popen(cmd, cwd=ROOT, creationflags=subprocess.CREATE_NO_WINDOW, env=env)


def open_signal(name, access):
    try:
        return event.OpenEvent(access, False, name)
    except win32api.error as exc:
        if exc.winerror != 2:  # 仅忽略对应组件没有运行的情况。
            raise
        return None


def request_exit(stop):
    """两个进程各自清理。面板自己关闭窗口，不按标题或进程名关闭其他应用。"""
    if stop is not None:
        event.SetEvent(stop)
    panel = open_signal(PANEL_EXIT, con.EVENT_MODIFY_STATE)
    if panel is None:
        return stop is not None
    try:
        event.SetEvent(panel)
        return True
    finally:
        panel.Close()


def exiting(name):
    signal = open_signal(name, con.SYNCHRONIZE)
    if signal is None:
        return False
    try:
        return event.WaitForSingleObject(signal, 0) == event.WAIT_OBJECT_0
    finally:
        signal.Close()


def wait_for_previous_exit():
    # 快速启动不能复用正在退出的旧实例。每次检查都释放句柄，让命名事件正常消失。
    deadline = time.monotonic() + 5
    while exiting(STOP) or exiting(PANEL_EXIT):
        if time.monotonic() >= deadline:
            raise SystemExit("LoadGuard 仍在退出，请稍后再启动")
        time.sleep(.05)


def icon_state(level, error, optimize, adjusted):
    """托盘颜色独立于通知开关。仅实际调整资源时显示降载色。"""
    if error or level in {"危险", "极危"}:
        return "danger"
    if not optimize:
        return "paused"
    return "relief" if adjusted else "loadguard"


class Tray:
    """本地通知区域图标。退出由主循环完成，先恢复调度再释放句柄。"""

    local_alerts = False

    def __init__(self, stop):
        self.stop = stop
        self.local_alerts = rescue.setting("LocalAlerts", 0) == 1
        self.alert_times = {}
        self.added = False
        self.icons = {}
        wc = gui.WNDCLASS()
        wc.lpszClassName = "PlaywrightLoadMonitor"
        wc.hInstance = win32api.GetModuleHandle(None)
        wc.lpfnWndProc = {
            con.WM_APP + 1: self.click,
            gui.RegisterWindowMessage("TaskbarCreated"): self.reset,
            con.WM_ENDSESSION: self.end_session,
        }
        gui.RegisterClass(wc)
        self.hwnd = gui.CreateWindow(wc.lpszClassName, "后台测试负载监控", 0, 0, 0, 0, 0,
                                     0, 0, wc.hInstance, None)

    def reset(self, *_):
        self.added = False
        return 0

    def end_session(self, hwnd, msg, ending, param):
        if ending:
            event.SetEvent(self.stop)
        return 0

    def menu(self):
        menu = gui.CreatePopupMenu()
        try:
            gui.AppendMenu(menu, con.MF_STRING, 3, "打开 LoadGuard 面板")
            if REMINDERS_ENABLED:
                gui.AppendMenu(menu, con.MF_STRING, 4, "设置企业微信告警")
            gui.AppendMenu(menu, con.MF_STRING if LOG.is_file() else con.MF_GRAYED, 1, "查看监控记录")
            gui.AppendMenu(menu, con.MF_SEPARATOR, 0, "")
            optimize = rescue.setting("Optimize", 1) == 1
            gui.AppendMenu(menu, con.MF_STRING, 6, "暂停自动降载" if optimize else "恢复自动降载")
            gui.AppendMenu(menu, con.MF_STRING, 8, "关闭本机告警" if self.local_alerts else "开启本机告警")
            allow = rescue.enabled()
            gui.AppendMenu(menu, con.MF_STRING, 5, "停用应急重启" if allow else "启用应急重启")
            fast = allow and rescue.aggressive()
            gui.AppendMenu(menu, con.MF_STRING if allow else con.MF_GRAYED, 7,
                           "改回常规重启（保护任务）" if fast else "启用激进重启（忽略任务）")
            gui.AppendMenu(menu, con.MF_SEPARATOR, 0, "")
            gui.AppendMenu(menu, con.MF_STRING, 2, "退出 LoadGuard（恢复优先级）")
            try:
                gui.SetForegroundWindow(self.hwnd)
            except gui.error:
                pass
            choice = gui.TrackPopupMenu(menu, con.TPM_RETURNCMD | con.TPM_RIGHTBUTTON,
                                        *gui.GetCursorPos(), 0, self.hwnd, None)
            gui.PostMessage(self.hwnd, con.WM_NULL, 0, 0)
        finally:
            gui.DestroyMenu(menu)
        if event.WaitForSingleObject(self.stop, 0) != event.WAIT_TIMEOUT:
            return
        if choice == 1 and LOG.is_file():
            os.startfile(LOG)
        elif choice == 2:
            request_exit(self.stop)
        elif choice == 3:
            launch_view("dashboard")
        elif choice == 5:
            if not allow:
                rescue.remember("Aggressive", 0)
            rescue.remember("Enabled", int(not allow))
            logging.info("应急重启开关 %s", not allow)
        elif choice == 7 and allow and rescue.enabled():
            if not fast and gui.MessageBox(
                    self.hwnd, "持续极端压力下，即使有任务或键鼠操作也会倒计时并请求正常重启。"
                    "应用可拦截，但未保存的工作仍可能丢失。是否启用？",
                    "LoadGuard · 激进重启", con.MB_YESNO | con.MB_ICONWARNING | con.MB_DEFBUTTON2) != con.IDYES:
                return
            rescue.remember("Aggressive", int(not fast))
            logging.info("激进重启开关 %s", not fast)
        elif choice == 6:
            rescue.remember("Optimize", int(not optimize))
            logging.info("全机降载开关 %s", not optimize)
        elif choice == 8:
            rescue.remember("LocalAlerts", int(not self.local_alerts))
            self.local_alerts = not self.local_alerts
            self.alert_times.clear()
            logging.info("本机告警开关 %s", self.local_alerts)
        elif choice == 4 and REMINDERS_ENABLED:
            launch_view("wecom")

    def click(self, hwnd, msg, icon_id, action):
        try:
            if event.WaitForSingleObject(self.stop, 0) == event.WAIT_TIMEOUT:
                if action == con.WM_LBUTTONDBLCLK:
                    launch_view("dashboard")
                elif action == con.WM_RBUTTONUP:
                    self.menu()
        except (OSError, gui.error):
            logging.exception("托盘操作未完成")
        return 0

    def _icon(self, state):
        if state not in self.icons:
            try:
                size = max(16, win32api.GetSystemMetrics(con.SM_CXSMICON))
                handle = gui.LoadImage(0, str(BRAND / (state + ".ico")), con.IMAGE_ICON,
                                       size, size, con.LR_LOADFROMFILE)
                if not handle:
                    raise OSError("图标无效")
                self.icons[state] = handle
            except (gui.error, OSError):
                logging.warning("托盘图标不可用，切换备用图标 %s", state)
                self.icons[state] = None
        if self.icons[state]:
            return self.icons[state]
        if state != "loadguard":
            return self._icon("loadguard")
        # 资源被删除时也保留退出入口，共享系统句柄不归本进程释放。
        return gui.LoadIcon(0, con.IDI_APPLICATION)

    def update(self, title, alert, state="loadguard", *, countdown=False):
        if alert and not countdown:
            kind = alert.partition(" · ")[0]
            now = time.monotonic()
            if not self.local_alerts or now - self.alert_times.get(kind, -1e9) < 600:
                alert = ""
            else:
                self.alert_times[kind] = now
        icon = self._icon(state)
        flags = gui.NIF_ICON | gui.NIF_TIP | gui.NIF_MESSAGE
        data = (self.hwnd, 1, flags, con.WM_APP + 1, icon, title[:120])
        try:
            if not self.added:
                gui.Shell_NotifyIcon(gui.NIM_ADD, data)
                self.added = True
            if alert:
                data = (self.hwnd, 1, flags | gui.NIF_INFO, *data[3:], alert, 10000,
                        "LoadGuard · 应急重启" if countdown else "LoadGuard · 负载告警",
                        gui.NIIF_WARNING | gui.NIIF_NOSOUND)
            gui.Shell_NotifyIcon(gui.NIM_MODIFY, data)
        except gui.error:
            self.added = False

    def close(self):
        try:
            if self.added:
                gui.Shell_NotifyIcon(gui.NIM_DELETE, (self.hwnd, 1))
        finally:
            for handle in self.icons.values():
                if handle:
                    gui.DestroyIcon(handle)
            self.icons.clear()
            gui.DestroyWindow(self.hwnd)


def wait_for_stop(stop, deadline):
    while True:
        # 采样耗时超出间隔时也处理托盘消息，避免高负载下无法退出。
        ms = max(0, int((deadline - time.monotonic()) * 1000 + 1))
        code = event.MsgWaitForMultipleObjects((stop,), False, ms, con.QS_ALLINPUT)
        if code == event.WAIT_TIMEOUT:
            return False
        if code == event.WAIT_OBJECT_0 or gui.PumpWaitingMessages():
            return True
        if time.monotonic() >= deadline:
            # 菜单打开期间可能已过采样时间，退出后不再进行一次调度或救援核查。
            return event.WaitForSingleObject(stop, 0) == event.WAIT_OBJECT_0


def write_status(state, **data):
    record = {"更新时间": datetime.now().isoformat(timespec="seconds"), "版本": APP_VERSION, "监控进程": os.getpid(),
              "主动提醒": REMINDERS_ENABLED or bool(data.get("本机告警")),
              "状态": state, **data}
    tmp = STATUS.with_suffix(".tmp")
    try:
        DATA.mkdir(exist_ok=True)
        tmp.write_text(json.dumps(record, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        tmp.replace(STATUS)
    except OSError as ex:
        logging.warning("状态写入失败 %s", ex)


def protected_jobs(prefs):
    # 也保护未纳入 WMI 候选列表的引擎和自定义程序。只读进程名。
    guard = prefs.protected
    processes = {pid: name.lower() for sid, pid, name, _ in win32ts.WTSEnumerateProcesses()
                 if sid == SESSION and name}
    if os.getpid() not in processes:
        raise RuntimeError("最终进程检查不完整")
    return {pid for pid, name in processes.items() if name in guard}


def final_reading(wmi, counters, sources, expected=None):
    rows = snapshot(wmi)
    load = counters.read()
    counts = Activity().update(rows, sources, counters.gpu_pids, {}, time.monotonic(), "")
    prefs = apps.read_preferences(PREFERENCES)
    busy = counts["测试实例数"] + counts["其他作业进程数"]
    if protected_jobs(prefs):
        busy = max(1, busy)
    valid = expected is None or expected == prefs
    stalled = responsiveness(rows) in rescue.HUNG
    return rescue.Reading(valid and load.gpu is not None and bool(rows), load.free < 1 and load.commit > 95,
                          stalled, busy, rescue.remote_state(rows), False, load.restart_cause(stalled), load.commit), rows


def monitor(stop, hosts):
    proc.SetPriorityClass(win32api.GetCurrentProcess(), CPU_LOW)
    # 额外的项目进程号只用于给测试分组，不影响降载资格。
    wmi, sources = None, set()
    if hosts:
        wmi = win32com.client.GetObject(r"winmgmts:\\.\root\cimv2")
        sources = {(p.pid, p.born) for p in snapshot(wmi).values()
                   if p.name == "codex.exe" and p.pid in hosts}
    logging.info("开始监控，已指定的项目进程 %s", sorted(pid for pid, _ in sources))
    counters = None
    policy, alerts, tracked = Policy(), Policy(), {}
    surge = Surge()
    sensors = telemetry.Sensors()
    display = gpu_events.Watcher()
    recorder = Recorder(DATA / "故障前采样.jsonl")
    prefs = apps.Preferences()
    application_load = apps.Applications()
    risk, activity, notices, wx = Risk(), Activity(), Notices(), WeCom()
    aid = rescue.Rescue()
    counting = False
    total_ram = win32api.GlobalMemoryStatusEx()["TotalPhys"] / 2**30
    previous, history = None, deque(maxlen=180)
    tray = None
    try:
        try:
            tray = Tray(stop)
        except Exception:
            logging.exception("托盘不可用，监控继续运行")
        write_status("正在采样")
        due = time.monotonic()
        while not wait_for_stop(stop, due):
            now = time.monotonic()
            due = now + INTERVAL
            stamp = datetime.now().isoformat(sep=" ", timespec="seconds")
            new_timeouts = display.poll()
            try:
                if counters is None:
                    counters = Counters()
                    continue
                load = counters.read()
                amd = sensors.latest()
                load.hotspot = amd.get("hotspot")
            except Exception:
                aid.gap()
                counting = False
                surge = Surge()
                recorder.append(dict(时间=stamp, 异常="采样失败", 新增显卡超时=new_timeouts))
                reconcile(tracked, [])
                application_load = apps.Applications()
                logging.exception("采样异常，将重建计数器")
                if counters:
                    counters.close()
                    counters = None
                alert = notices.update({"风险等级": "预警", "建议人工复核": False},
                                       None, "采样失败", now, 0, 0, stamp)
                write_status("正在重试采样", 异常="采样失败", 自动重启=False, **display.status(notices.events),
                             本机告警=bool(tray and tray.local_alerts))
                if tray:
                    tray.update("LoadGuard · 采样失败，正在重试", display.notification(alert), "danger")
                continue
            # 原有预警独立采样，模式只改变调度，不能修改授权或降低应急门槛。
            warning = alerts.update(load, now)
            error = ""
            try:
                current = apps.read_preferences(PREFERENCES)
                if prefs != current:
                    logging.info("调度设置变更 %s，自定义保护 %d 项", current.mode, len(current.extra))
                    application_load.hot.clear()
                    aid.gap()
                    prefs = current
            except (OSError, ValueError):
                error = "调度设置无效，已暂停降载"
                aid.gap()
            regular = policy.update(load, now, prefs.mode)
            boost = ""
            counts = {"项目": [], "测试实例数": None, "其他作业进程数": None, "测试活动": []}
            jobs = None
            response = "未核实"
            uu, rows, limits = "未核实", {}, set()
            optimize = rescue.setting("Optimize", 1) == 1
            try:
                if wmi is None:
                    wmi = win32com.client.GetObject(r"winmgmts:\\.\root\cimv2")
                rows = sample_processes(wmi)
                if not rows:
                    raise RuntimeError("进程列表为空")
                uu = rescue.remote_state(rows)
                roots = browser_jobs(rows, sources)
                samples = apps.user_samples(SESSION)
                application_load.observe(now, samples, counters.gpu_pids, apps.windows())
                allowed = not error and optimize and load.gpu is not None and time.monotonic() - now <= 4
                boost = surge.update(load, now, allowed and bool(application_load.focus))
                targets = application_load.choose(rows, candidates(rows, sources, roots),
                                                  tracked, load, (regular or bool(boost)) and allowed,
                                                  prefs, surge=bool(boost), stagger=allowed)
                if regular and allowed and aid.limited_after is not None:
                    limits = {pid for pid, (_, eligible) in roots.items() if eligible and
                              rows[pid].timestamp().timestamp() >= aid.limited_after}
                reconcile(tracked, targets, limits, prefs.protected, surge=bool(boost), blender=prefs.blender,
                          followers=application_load.followers)
                counts = activity.update(rows, sources, counters.gpu_pids, tracked, now, stamp, roots)
                counts.update(application_load.report(tracked))
                direct = {pid for pid, item in samples.items() if item.name in prefs.protected}
                counts["其他作业进程数"] += sum(
                    pid not in rows or (not apps.protects_job(rows[pid]) and pid not in roots) for pid in direct)
                jobs = counts["测试实例数"] + counts["其他作业进程数"]
                response = responsiveness(rows)
            except Exception:
                logging.exception("应用扫描失败，恢复调度并重试")
                reconcile(tracked, [])
                surge, boost = Surge(), ""
                application_load = apps.Applications()
                error = "应用扫描失败"
                wmi = None
            cpus = sum(item.cpu is not None for item in tracked.values())
            gpus = sum(item.gpu is not None for item in tracked.values())
            staggered = sum(key in application_load.followers and item.affinity is not None
                            and item.affinity[1].bit_count() == 1 for key, item in tracked.items())
            active = regular or bool(boost)
            state = "高负载保护" if active else "监控中"
            if not active and application_load.followers:
                state = "压缩错峰"
            if not active and tracked and not application_load.followers:
                state = "正在重试恢复"
            if load.gpu is None:
                error = "显卡计数器不可用"
            assessment = risk.check(load, warning, now, cpus + gpus, response, jobs, error)
            sample = rescue.Reading(not error and time.monotonic()-now <= 4 and jobs is not None,
                                    load.free < 1 and load.commit > 95, response in rescue.HUNG,
                                    jobs, uu, bool(cpus + gpus), load.restart_cause(response in rescue.HUNG), load.commit)
            pressure = load.cpu >= 90 or (load.gpu or 0) >= 95 or load.free <= 2 or load.commit >= 92
            try:
                assessment.update(aid.update(now, sample, active=warning and regular and optimize, pressure=pressure, rows=rows,
                                  check=lambda: final_reading(wmi, counters, sources, prefs),
                                  stop=lambda: event.WaitForSingleObject(stop, 0) != event.WAIT_TIMEOUT))
            except Exception:
                logging.exception("救援检查失败")
                aid.gap()
                error = "救援检查失败"
                assessment.update(自动重启=False, 重启保护="核查失败，已暂缓")
            del rows
            pending = assessment.get("激进重启") and assessment.get("重启倒计时") is not None
            if pending:
                assessment["风险等级"] = "极危"
            assessment.update(调度模式=prefs.mode, 自定义白名单=prefs.extra, 内置白名单=apps.RENDERERS,
                              自动降载=optimize, 本机告警=bool(tray and tray.local_alerts),
                              调度设置异常=error.startswith("调度设置"))
            capped = [item.row.name for item in tracked.values() if item.affinity is not None]
            graphics = dict(显卡百分比=round(load.gpu, 1) if load.gpu is not None else None,
                            显卡3D百分比=round(load.graphics, 1) if load.graphics is not None else None,
                            显卡计算百分比=round(load.compute, 1) if load.compute is not None else None,
                            专用显存GB=round(load.vram, 2) if load.vram is not None else None,
                            显卡温度=amd.get("edge"), 显卡热点=load.hotspot, 板卡功耗W=amd.get("board"))
            assessment.update(大型压缩数=len(application_load.archives), 压缩错峰数=staggered,
                              加急原因=boost, 后台渲染限核=prefs.blender, 限核进程数=len(capped),
                              已限制渲染进程=sum(name in apps.BROWSERS for name in capped),
                              Blender限核数=capped.count("blender.exe"))
            since = surge.since if boost else policy.since
            assessment["恢复观察秒数"] = int(now - since) if active and since is not None else 0
            assessment["已用内存GB"] = round(total_ram-load.free, 2)
            assessment["物理内存GB"] = round(total_ram, 2)
            level = assessment["风险等级"]
            alert = notices.update(assessment, load, error, now, cpus, gpus, stamp)
            announce = bool(pending and not counting)
            counting = bool(pending)
            if announce:
                alert = assessment["重启保护"] + "。请保存工作，右键托盘可停用应急重启。"
            push = wx.update(assessment, load, now, stamp)
            history.append([stamp.replace(" ", "T"), round(load.cpu, 1),
                            None if load.gpu is None else round(load.gpu, 1),
                            round(load.free, 2), round(load.commit, 1)])
            recorder.append(dict(时间=stamp, 新增显卡超时=new_timeouts, CPU=round(load.cpu, 1), 可用GB=round(load.free, 2),
                                 提交百分比=round(load.commit, 1), 模式=prefs.mode, 风险=level, 加急原因=boost,
                                 CPU降级=cpus, GPU降级=gpus, 限核=len(capped), Blender限核=capped.count("blender.exe"),
                                 大型压缩数=len(application_load.archives), 压缩错峰数=staggered,
                                 作业数=jobs, 异常=error, 激进重启=assessment.get("激进重启", False),
                                 提交高压秒数=assessment.get("提交高压秒数"), 提交峰值次数=assessment.get("提交峰值次数"),
                                 激进原因=assessment.get("激进原因", ""),
                                 重启倒计时=assessment.get("重启倒计时"), 重启保护=assessment["重启保护"], **graphics))
            assessment["采样记录异常"] = recorder.failed
            stats = (state, cpus, gpus, len(capped), staggered, boost, error)
            if stats != previous:
                logging.info("%s %s CPU 调整 %d 个，GPU 调整 %d 个，限核 %d 个，压缩错峰 %d 个 %s %s %s",
                             state, load.summary(), cpus, gpus, len(capped), staggered, boost, "、".join(load.reasons()), error)
                previous = stats
            write_status(state, CPU百分比=round(load.cpu, 1),
                         **graphics,
                         可用内存GB=round(load.free, 2), 系统提交百分比=round(load.commit, 1),
                         当前超限项=load.reasons(), 已调低CPU优先级进程数=cpus,
                         已调低GPU优先级进程数=gpus, 异常=error, **display.status(notices.events),
                         采样记录=list(history), 企业微信=push, **assessment, **counts)
            if tray:
                style = icon_state("危险" if boost else level, error, optimize, cpus + gpus + len(capped))
                summary = {"paused": "降载已暂停", "relief": "正在降载",
                           "danger": error or level, "loadguard": state}[style]
                if boost:
                    summary = f"加急 · {boost}，限核 {len(capped)} 个"
                if pending:
                    summary = assessment["重启保护"]
                tray.update(f"LoadGuard · {prefs.mode} · {summary}\n{load.summary()}", display.notification(alert), style,
                            countdown=announce)
    finally:
        for _ in range(3):
            reconcile(tracked, [])
            if not tracked:
                break
            time.sleep(.2)
        logging.info("监控退出，尚未恢复 %d 个进程", len(tracked))
        write_status("已停止", 未恢复进程数=len(tracked))
        if counters:
            counters.close()
        recorder.close()
        display.close()
        sensors.close()
        if tray:
            tray.close()


def panel_delta(previous, state):
    """只有确认同一监控进程、相同连续样本时，才省略面板已有的历史。"""
    if not state.get("监控进程") or previous.get("监控进程") != state["监控进程"]:
        return state
    old, rows = previous.get("采样记录"), state.get("采样记录")
    if not isinstance(old, list) or not isinstance(rows, list) or not old or not rows:
        return state
    # 采样时间可能早于文件更新时间。按样本本身核对，允许最小化期间错过多轮。
    for kept in range(min(len(old), len(rows)), 0, -1):
        if rows[kept-1] == old[-1] and rows[:kept] == old[-kept:]:
            return dict(state, 沿用样本数=kept, 采样记录=rows[kept:])
    return state


class PanelData:
    """读取本机状态和保存调度选项，不能控制电源或执行命令。"""

    def save_schedule(self, mode, extra, blender=True):
        try:
            return {"saved": apps.save_preferences(PREFERENCES, mode, extra, blender)}
        except ValueError as exc:
            return {"error": str(exc)}
        except OSError:
            return {"error": "保存失败，请检查本机设置目录的写入权限"}

    def read_status(self, since=None):
        try:
            mtime = STATUS.stat().st_mtime_ns
            last, previous = getattr(self, "_last_status", (None, {}))
            stamp = previous.get("更新时间")
            matched = bool(stamp) and since == [stamp, previous.get("监控进程")]
            if mtime == last and (matched or (stamp and since == stamp)):
                return None
            state = json.loads(STATUS.read_text(encoding="utf-8"))
            if not isinstance(state, dict):
                return {}
            # 读完再一次性替换快照，超时或被丢弃的请求不能让下一次读取跳过样本。
            self._last_status = mtime, state
            return panel_delta(previous, state) if matched else state
        except (OSError, ValueError):
            return {}


def valid_studio_layout(value):
    if not isinstance(value, dict) or set(value) != {"normal", "immersive"}:
        return False
    for options in value.values():
        if (not isinstance(options, dict) or set(options) != {"mode", "columns", "zoom", "labels"}
                or options["mode"] not in ("auto", "fixed", "fit")
                or options["labels"] not in ("auto", "full", "short", "mini")
                or type(options["columns"]) is not int or not 1 <= options["columns"] <= 8
                or type(options["zoom"]) is not int or not 40 <= options["zoom"] <= 150):
            return False
    return True


STUDIO_MOTION_MODES = ("continuous", "auto", "smooth", "paused")


def read_studio_preference(name, valid, default):
    try:
        value = json.loads((ROOT / ".local" / name).read_text(encoding="utf-8-sig"))
        if valid(value):
            return value
    except (OSError, ValueError, RecursionError):
        pass
    return default


def read_studio_layout():
    return read_studio_preference("studio-layout.json", lambda v: v is False or valid_studio_layout(v), None)


def read_studio_motion():
    return read_studio_preference("studio-motion.json", lambda v: v in STUDIO_MOTION_MODES, "continuous")


def save_studio_preference(name, value):
    path = ROOT / ".local" / name
    try:
        path.parent.mkdir(exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(value), encoding="utf-8")
        tmp.replace(path)
        return True
    except OSError:
        return False


class DesktopPanel(PanelData):
    """只接受本次跟踪的轮次标识，页面不能指定文件路径或跳转地址。"""

    def __init__(self, tracker):
        self._tracker = tracker
        self._frame = None

    def window_action(self, action):
        return self._frame is not None and self._frame.send(action)

    def save_studio_layout(self, value):
        # 关闭记忆时只保留开关，不记录会话内容或运行标识。
        if value is not False and not valid_studio_layout(value):
            return False
        return save_studio_preference("studio-layout.json", value)

    def save_studio_motion(self, value):
        if value not in STUDIO_MOTION_MODES:
            return False
        return save_studio_preference("studio-motion.json", value)

    def read_sessions(self):
        return self._tracker.snapshot()

    def session_sound(self, enabled):
        self._tracker.set_sound(enabled)
        return self.read_sessions()

    def dismiss_session(self, run):
        self._tracker.dismiss(run)
        return self.read_sessions()

    def open_session(self, run):
        return self._tracker.open_run(run)


def session_tracker():
    # 仅打开桌面窗口时加载。后台负载监控不访问 T3。
    spec = util.spec_from_file_location("t3_sessions", Path(__file__).with_name("t3_sessions.py"))
    module = util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.Tracker()


def watch_sessions(form, tracker, exit_signal):
    from System import Action
    import winsound

    hwnd = form.Handle.ToInt64()

    def refresh():
        if not form.IsDisposed and not form.Disposing and not form.webview.IsDisposed:
            view = form.webview.CoreWebView2
            if view is not None:
                view.PostWebMessageAsString("loadguard:sessions")

    def notify(fresh, sound):
        try:
            visible = gui.IsWindowVisible(hwnd) and not gui.IsIconic(hwnd)
            if fresh:
                # 最小化过渡时前台句柄可能仍指向面板，用户已经看不到它。
                if not visible or hwnd != gui.GetForegroundWindow():
                    gui.FlashWindowEx(hwnd, con.FLASHW_TRAY, 3, 0)
                if sound:
                    winsound.MessageBeep()
            if visible:
                form.BeginInvoke(Action(refresh))
        except (gui.error, RuntimeError, OSError):
            pass  # 窗口可能刚刚关闭。

    def wait(seconds):
        # 复用会话线程原本的休眠，即使面板隐藏或 T3 离线，也能立即唤醒并正常关闭。
        if event.WaitForSingleObject(exit_signal, seconds * 1000) == event.WAIT_TIMEOUT:
            return False
        if not form.IsDisposed and not form.Disposing:
            form.BeginInvoke(Action(form.Close))
        return True

    threading.Thread(target=tracker.watch, args=(notify, wait), name="T3Sessions", daemon=True).start()


def panel_html():
    html = PANEL.read_text(encoding="utf-8").replace('data-mode="file"', 'data-mode="desktop"', 1)
    # 桌面 WebView 使用内存页面，没有相对资源根目录。
    material = PANEL.with_name("glass.css").read_text(encoding="utf-8")
    html = html.replace('<link rel="stylesheet" href="glass.css">', '<style>' + material + '</style>')
    hints = PANEL.with_name("hints.js").read_text(encoding="utf-8")
    html = html.replace('<script src="hints.js"></script>', '<script>' + hints + '</script>')
    studio = PANEL.with_name("studio.css").read_text(encoding="utf-8")
    scripts = "const savedStudioLayout=" + json.dumps(read_studio_layout()) + ";\n"
    scripts += "const savedStudioMotion=" + json.dumps(read_studio_motion()) + ";\n"
    scripts += "\n".join(PANEL.with_name(name).read_text(encoding="utf-8")
                        for name in ("studio-hands.js", "studio-themes.js", "studio-workbenches.js",
                                     "studio-art.js", "studio-match.js", "studio-layout.js", "studio.js"))
    html = html.replace('<!-- desktop-studio -->',
                        f"<style>{studio}</style><script>{scripts}</script>")
    for name in ("loadguard.svg", "compact.svg"):
        asset = BRAND / name
        if asset.is_file():
            data = base64.b64encode(asset.read_bytes()).decode("ascii")
            html = html.replace("brand/" + name, "data:image/svg+xml;base64," + data)
    return html


def find_panel():
    """按标题逐个查找 WinForms 主窗，包括已贴边隐藏的面板。"""
    # Windows 可能为同名浏览器标签创建多个 Shell 代理窗口。
    try:
        hwnd = gui.FindWindow(None, PANEL_TITLE)
        while hwnd:
            if gui.GetClassName(hwnd).startswith("WindowsForms10.Window."):
                return hwnd
            hwnd = gui.FindWindowEx(0, hwnd, None, PANEL_TITLE)
    except gui.error:
        pass  # 查找期间窗口可能已关闭，面板入口仍有单实例保护。
    return 0


def activate_panel(hwnd):
    """只还原最小化的窗口，重复打开时保留原来的最大化状态。"""
    if gui.IsWindow(hwnd):
        # 隐藏的主窗仍持有会话和原始尺寸。托盘、快捷方式都让原进程自行还原。
        try:
            gui.PostMessage(hwnd, gui.RegisterWindowMessage("LoadGuard.ShowPanel.1"), 0, 0)
        except gui.error:
            pass
    if gui.IsIconic(hwnd):
        flags = gui.GetWindowPlacement(hwnd)[0]
        gui.ShowWindow(hwnd, con.SW_SHOWMAXIMIZED if flags & con.WPF_RESTORETOMAXIMIZED else con.SW_RESTORE)
    try:
        gui.SetForegroundWindow(hwnd)
    except gui.error:
        pass


def align_panel(form):
    """窗口还原后以原生客户区为准，修正 WinForms 缓存未反映的子窗口偏移。"""
    if form.IsDisposed or form.Disposing or form.webview.IsDisposed:
        return
    hwnd, child = form.Handle.ToInt64(), form.webview.Handle.ToInt64()
    if gui.IsIconic(hwnd):
        return
    if gui.ClientToScreen(hwnd, (0, 0)) != gui.ClientToScreen(child, (0, 0)):
        gui.SetWindowPos(child, 0, 0, 0, 0, 0, con.SWP_NOSIZE | con.SWP_NOZORDER | con.SWP_NOACTIVATE)


def prepare_panel(window, api):
    """在 WinForms 界面线程上保留 WebView2 最后一次有效的显示区域。"""
    from System import Action
    from System.Windows.Forms import FormWindowState

    form = window.native
    view = form.webview
    # 保留 Dock.Fill 对子窗口位置的管理，最小化时阻止它把 WebView2 缩到 0×0。
    # 保留尺寸后页面可能收不到 visibilitychange，单独通知它暂停和恢复采样读取。
    minimized = False

    def notify(*_):
        if view.CoreWebView2 is not None:
            view.CoreWebView2.PostWebMessageAsString("loadguard:pause" if minimized else "loadguard:resume")

    def fit(*_):
        nonlocal minimized
        if form.Disposing or view.IsDisposed:
            return
        size = form.ClientSize
        hidden = form.WindowState == FormWindowState.Minimized or size.Width <= 0 or size.Height <= 0
        if not hidden:
            if view.MinimumSize != size:
                view.MinimumSize = size
            if view.Bounds != form.ClientRectangle:
                view.Bounds = form.ClientRectangle
        if minimized != hidden:
            minimized = hidden
            if not hidden:
                # 首次绘制前校正。跨进程还原时 Windows 还可能继续移动子窗口，
                # 当前消息处理完再复核一次，无偏移就不触发重绘。
                align_panel(form)
                form.BeginInvoke(Action(lambda: align_panel(form)))
            notify()

    form.ClientSizeChanged += fit
    view.NavigationCompleted += notify
    # -I 启动时只从面板脚本旁加载窗口模块，后台监控无需载入 WebView 代码。
    spec = util.spec_from_file_location("window_frame", Path(__file__).with_name("window_frame.py"))
    module = util.module_from_spec(spec)
    spec.loader.exec_module(module)
    api._frame = module.WindowFrame(form)
    if isinstance(api, DesktopPanel):
        spec = util.spec_from_file_location("edge_dock", Path(__file__).with_name("edge_dock.py"))
        dock = util.module_from_spec(spec)
        spec.loader.exec_module(dock)
        api._frame.dock = dock.EdgeDock(api._frame, api.read_sessions, STATUS,
                                       ROOT / ".local" / "edge-dock.json", APP_ICON)
    fit()


def panel_renderer():
    """仅接受本机明确选择的软件渲染，不从配置拼接浏览器参数。"""
    if WEBVIEW_ARGUMENTS in os.environ:
        return "external"
    try:
        options = json.loads(PANEL_PREFERENCES.read_text(encoding="utf-8-sig"))
        if isinstance(options, dict) and options.get("renderer") == "software":
            return "software"
    except (OSError, ValueError):
        pass
    return "default"


@contextmanager
def panel_rendering(window):
    """仅在独立面板创建 WebView2 环境时请求软件渲染。"""
    if panel_renderer() != "software":
        yield
        return

    def restore():
        if os.environ.get(WEBVIEW_ARGUMENTS) == "--disable-gpu":
            os.environ.pop(WEBVIEW_ARGUMENTS, None)

    # pywebview 在 before_show 前创建 Edge 控件。先还原再启动跟踪，避免传给后续子进程。
    window.events.before_show += restore
    os.environ[WEBVIEW_ARGUMENTS] = "--disable-gpu"
    try:
        yield
    finally:
        restore()  # 控件初始化异常时也还原。


def show_panel(check=None, tracker=None):
    if not check:
        hwnd = find_panel()
        if hwnd:
            activate_panel(hwnd)
            return
    # 在初始化 WebView2 前开始接收退出请求。独立测试窗口不参与本机工具的退出。
    exit_signal = event.CreateEvent(None, True, False, None if check else PANEL_EXIT)
    if not check and win32api.GetLastError() == 183:
        # 另一次打开已进入 WebView 初始化，尚未创建可查找的窗口。
        exit_signal.Close()
        return
    owner = os.environ.pop("LOADGUARD_TRAY_PID", None)
    if owner and not check:
        try:
            tray = gui.FindWindow("PlaywrightLoadMonitor", None)
            running = tray and str(proc.GetWindowThreadProcessId(tray)[1]) == owner and not exiting(STOP)
        except gui.error:
            running = False
        if not running:
            exit_signal.Close()
            return
    if not check and tracker is None:
        tracker = session_tracker()
    import webview
    html = panel_html()
    ct.windll.shell32.SetCurrentProcessExplicitAppUserModelID("LoadGuard.Desktop")
    api = DesktopPanel(tracker) if tracker is not None else PanelData()
    win = webview.create_window(PANEL_TITLE, html=html, js_api=api, text_select=True, width=1060,
                                background_color="#f2f5fc",
                                height=800, min_size=(430, 540), hidden=bool(check), focus=not check)
    try:
        with panel_rendering(win):
            win.events.before_show += lambda: prepare_panel(win, api)
            if tracker is not None:
                win.events.before_show += lambda: watch_sessions(win.native, tracker, exit_signal)
            webview.start(check, win if check else None, gui="edgechromium", http_server=False, private_mode=True,
                          icon=str(APP_ICON) if APP_ICON.is_file() else None)
    finally:
        if tracker is not None:
            tracker.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"LoadGuard {APP_VERSION}")
    parser.add_argument("action", choices=["start", "run", "stop", "status", "dashboard", "wecom"])
    parser.add_argument("--source", nargs="+", type=int, default=[], help="额外指定已核对的项目 Codex 进程")
    args = parser.parse_args()
    if args.action == "dashboard":
        try:
            show_panel()
        except Exception:
            logging.basicConfig(filename=LOG, encoding="utf-8", level=logging.ERROR)
            logging.exception("桌面看板打开失败")
            os.startfile(PANEL)
        return
    if args.action == "wecom":
        if REMINDERS_ENABLED:
            configure_wecom()
        else:
            print("当前为静默监控，已关闭提醒。")
        return
    if args.action == "run":
        stop = event.CreateEvent(None, True, False, STOP)
        if win32api.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            return
        DATA.mkdir(exist_ok=True)
        handler = RotatingFileHandler(LOG, maxBytes=256 * 1024, backupCount=1, encoding="utf-8")
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=[handler])
        try:
            monitor(stop, args.source)
        except Exception:
            logging.exception("监控异常退出")
            raise
        finally:
            stop.Close()
        return
    if args.action == "start":
        wait_for_previous_exit()
    stop = open_signal(STOP, con.EVENT_MODIFY_STATE)
    if args.action == "stop":
        try:
            print("已请求恢复优先级并退出 LoadGuard" if request_exit(stop) else "LoadGuard 未运行")
        finally:
            if stop is not None:
                stop.Close()
        return
    if args.action == "start" and not stop:
        cmd = [str(Path(sys.executable).with_name("pythonw.exe")), "-I", "-B", str(Path(__file__).resolve()), "run"]
        if args.source:
            cmd += ["--source", *map(str, args.source)]
        child = subprocess.Popen(cmd, cwd=ROOT, creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(50):
            if child.poll() is not None:
                raise SystemExit("启动未完成，请查看监控记录")
            if STATUS.exists() and json.loads(STATUS.read_text(encoding="utf-8"))["监控进程"] == child.pid:
                print(f"监控已启动，进程 {child.pid}")
                return
            time.sleep(.2)
        raise SystemExit("启动尚未确认，请检查监控记录")
    if not stop:
        print("监控未运行")
        return
    if STATUS.exists():
        state = PanelData().read_status()
        if state.get("应用排行"):
            state["应用排行"].sort(key=lambda a: (bool(a["已降载"]), max(a["CPU"] or 0, a["GPU"] or 0)), reverse=True)
        for key, n in (("采样记录", 1), ("告警历史", 4), ("测试活动", 3), ("应用排行", 6)):
            if key in state:
                state[key] = state[key][-n:] if key == "采样记录" else state[key][:n]
        print(json.dumps(state, ensure_ascii=False, indent=2))
    stop.Close()


if __name__ == "__main__":
    main()
