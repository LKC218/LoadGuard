"""后台监控的本机分级救援。没有远程命令入口。"""
from collections import deque
from dataclasses import dataclass
import logging
import os
from pathlib import Path
import re
import subprocess
import time
import winreg

import win32api
import win32gui as gui
import win32process as proc
import win32service as scm
import win32ts

SERVICE = "GameViewerService"
OPTIONS = r"Software\PlaywrightLoadMonitor\Recovery"
WINDOW = 86400
NEED = 300
GRACE = 60
FAST_NEED = 15
FAST_GRACE = 10
MAX_GAP = 8
COMMIT_RECOVER = 95
MEMORY_CAUSE = "系统提交量接近上限"
DOWN = {"服务已停止", "远控进程缺失"}
HUNG = {"桌面与 T3 均无响应", "桌面无响应"}


def setting(name, default):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, OPTIONS) as key:
            return winreg.QueryValueEx(key, name)[0]
    except FileNotFoundError:
        return default
    except OSError:
        return None


def remember(name, value):
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, OPTIONS, 0, winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, name, 0, winreg.REG_QWORD, value)
        winreg.FlushKey(key)


def enabled():
    # 只有当前账户明确开启后才能申请重启。复制脚本、键值丢失或无法读取时均关闭。
    return setting("Enabled", 0) == 1


def aggressive():
    # 已开启旧版应急重启的账户也必须单独选择激进策略。
    return setting("Aggressive", 0) == 1


def cooldown(now):
    stamp = setting("LastRequest", 0)
    return not isinstance(stamp, int) or now - stamp < WINDOW


def _service(access, fn):
    manager = scm.OpenSCManager(None, None, scm.SC_MANAGER_CONNECT)
    try:
        h = scm.OpenService(manager, SERVICE, access)
        try:
            return fn(h)
        finally:
            scm.CloseServiceHandle(h)
    finally:
        scm.CloseServiceHandle(manager)


def remote_state(rows):
    try:
        state = _service(scm.SERVICE_QUERY_STATUS, scm.QueryServiceStatusEx)["CurrentState"]
    except Exception:
        return "未核实"
    server = any(p.name == "gameviewerserver.exe" for p in rows.values())
    if state == scm.SERVICE_RUNNING:
        return "服务运行中" if server else "远控进程缺失"
    if state == scm.SERVICE_STOPPED and not server:
        return "服务已停止"
    return "未核实"


def recover_uu(rows):
    """只启动缺失组件，绝不关闭正在使用的连接。"""
    state = remote_state(rows)
    if state not in DOWN:
        return "无需操作"
    try:
        config = _service(scm.SERVICE_QUERY_CONFIG, scm.QueryServiceConfig)
        if config[1] != scm.SERVICE_AUTO_START:
            return "未开启服务自启"
        exe = re.fullmatch(r'"([^"]+\\GameViewerService\.exe)"\s+--service', config[3], re.I)
        if not exe:
            return "安装路径未核实"
        if state == "服务已停止":
            try:
                _service(scm.SERVICE_START, lambda h: scm.StartService(h, None))
                return "已请求启动服务"
            except win32api.error as exc:
                if exc.winerror != 5:
                    return "服务启动未确认"
        if any(p.name == "gameviewer.exe" for p in rows.values()):
            return "保留现有客户端"
        launcher = Path(exe[1]).with_name("GameViewer.exe")
        if not launcher.is_file():
            return "缺少客户端"
        subprocess.Popen([str(launcher), "--auto-run"], cwd=launcher.parent, shell=False,
                         creationflags=subprocess.CREATE_NO_WINDOW)
        return "已尝试拉起客户端"
    except Exception:
        return "恢复未确认"


def session_guard():
    """不让当前账户替其他登录会话决定重启。"""
    try:
        session = win32ts.ProcessIdToSessionId(os.getpid())
        sessions = {s["SessionId"] for s in win32ts.WTSEnumerateSessions()}
        if session not in sessions:
            return "无法核实登录会话"
        if sessions - {0, session}:
            return "有其他登录会话"
        return ""
    except Exception:
        return "无法核实登录会话"


def task_guard(rows):
    """常规模式核实任务、窗口和交互状态。"""
    try:
        if reason := session_guard():
            return reason
        session = win32ts.ProcessIdToSessionId(os.getpid())
        idle = (win32api.GetTickCount() - win32api.GetLastInputInfo()) & 0xffffffff
        if idle < 300000:
            return "最近有键鼠操作"
        if not any(r.name == "explorer.exe" for r in rows.values()):
            return "未确认桌面状态"
        protected = {"codex", "claude", "gemini", "node", "powershell", "pwsh", "cmd", "python",
                     "git", "robocopy", "rclone", "rsync", "ffmpeg", "wsl", "wslhost", "7z", "winrar",
                     "excel", "winword", "powerpnt", "wps", "et", "wpp", "notepad", "code", "devenv",
                     "blender", "unity", "java", "cmake", "msbuild", "ninja", "cl", "link", "dotnet",
                     "cargo", "rustc", "gcc", "g++", "clang", "clang++", "clang-cl", "cc1", "cc1plus",
                     "lld-link", "ld.lld", "nvcc", "7z", "7za", "7zz", "handbrakecli", "tsc",
                     "chrome", "chrome-headless-shell", "headless_shell", "firefox", "photoshop", "autocad"}
        processes = {pid: name.lower() for sid, pid, name, _ in win32ts.WTSEnumerateProcesses()
                     if sid == session and name}
        if os.getpid() not in processes:
            return "进程扫描不完整"
        for pid, name in processes.items():
            if pid == os.getpid():
                continue
            if name.removesuffix(".exe") in protected:
                return "仍有工作程序，保存状态未知"
            if name == "pythonw.exe":
                dashboard = str(Path(__file__).with_name("负载监控.py").resolve())
                if pid not in rows or not rows[pid].cmd.endswith((
                        f' -I -B {dashboard} dashboard', f' -I -B "{dashboard}" dashboard')):
                    return "仍有后台脚本"
        safe = {"explorer.exe", "textinputhost.exe", "gameviewer.exe", "shellexperiencehost.exe",
                "startmenuexperiencehost.exe", "searchhost.exe"}
        windows = []
        def inspect(hwnd, _):
            if gui.IsWindowVisible(hwnd):
                pid = proc.GetWindowThreadProcessId(hwnd)[1]
                if pid != os.getpid() and processes.get(pid) not in safe:
                    if processes.get(pid) != "pythonw.exe":
                        windows.append(pid)
            return True
        gui.EnumWindows(inspect, None)
        return "有窗口未确认保存" if windows else ""
    except Exception:
        return "无法核实任务"


def request_restart(*, fast=False):
    """仅允许无强制关闭标志的 Windows 正常重启。倒计时在本进程内完成。"""
    now = int(time.time())
    if not enabled() or aggressive() != fast or cooldown(now):
        return "已拦截"
    try:
        remember("LastRequest", now)
        if setting("LastRequest", None) != now or not enabled() or aggressive() != fast:
            return "保护状态未写入"
        exe = Path(win32api.GetSystemDirectory()) / "shutdown.exe"
        result = subprocess.run([str(exe), "/r", "/t", "0"], shell=False, check=False, timeout=8,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        return "已申请正常重启" if result.returncode == 0 else "重启请求失败"
    except Exception:
        return "重启未确认"


@dataclass(frozen=True)
class Reading:
    complete: bool
    severe: bool
    stalled: bool
    jobs: int | None
    uu: str
    adjusted: bool
    critical: str = ""
    commit: float | None = None


class CommitWindow:
    """累计已过去的有效采样间隔，独立记录从 98% 以下升至线上的时刻。"""
    def __init__(self):
        self.intervals = deque()
        self.peaks = deque()
        self.last = None
        self.seconds = 0
        self.trigger = ""

    def update(self, now, commit):
        if self.last is not None:
            at, previous = self.last
            if previous >= 97:
                self.intervals.append((at, now))
        else:
            previous = 0
        self.last = now, commit
        if previous < 98 <= commit:
            self.peaks.append(now)
        while self.peaks and self.peaks[0] <= now - 300:
            self.peaks.popleft()
        cutoff = now - 60
        while self.intervals and self.intervals[0][1] <= cutoff:
            self.intervals.popleft()
        self.seconds = sum(end - max(start, cutoff) for start, end in self.intervals)
        if not self.trigger:
            if len(self.peaks) >= 2 and commit >= 98:
                self.trigger = "5 分钟内多次达到 98%"
            elif self.seconds >= 20 and max(previous, commit) >= 97 and commit >= COMMIT_RECOVER:
                self.trigger = "近 60 秒提交量 ≥ 97% 累计满 20 秒"


class Rescue:
    """每次采样复核。激进策略只跳过任务和远控等前提，保留撤销与最终复核。"""
    def __init__(self):
        self.prev = None
        self.start = {}
        self.attempted = False
        self.remedy = "未触发"
        self.last_try = None
        self.used = False
        self.limited_after = None
        self.did_adjust = False
        self.result = ""
        self.last_action = None
        self.policy = None
        self.cause = ""
        self.memory = CommitWindow()

    def duration(self, name, ok, now):
        if not ok:
            self.start.pop(name, None)
            return 0
        return max(0, int(now - self.start.setdefault(name, now)))

    def gap(self):
        self.start.clear()
        self.attempted = self.did_adjust = False
        self.limited_after = None
        self.prev = None
        self.cause = ""
        self.memory = CommitWindow()

    def update(self, now, reading, *, active, pressure, rows, check, stop):
        r = reading
        permit = enabled()
        fast = permit and aggressive()
        if (self.policy != (permit, fast) or
                (self.prev is not None and not 0 < now-self.prev <= MAX_GAP)):
            self.gap()
        self.policy = permit, fast
        self.prev = now
        ok = r.complete and r.jobs is not None
        if not ok or not active:
            self.did_adjust = False
        self.did_adjust |= bool(ok and active and r.adjusted)
        if not active:
            self.limited_after = None
        if self.duration("pressure", ok and active and pressure, now) >= 30 and self.limited_after is None:
            self.limited_after = time.time()
        down = ok and r.uu in DOWN
        if not down:
            self.attempted = False
        offline = self.duration("offline", down, now)
        if offline >= 60 and not self.attempted and (self.last_try is None or now-self.last_try >= 600):
            self.last_try = now
            self.remedy = recover_uu(rows)
            self.attempted = self.remedy in {"已尝试拉起客户端", "已请求启动服务"}
            logging.info("UU 远程恢复 %s", self.remedy)
        waited = self.duration("relief", ok and active and self.did_adjust, now)
        failed = self.duration("failed", down and self.attempted, now)
        elapsed = self.duration("severe", ok and active and r.severe, now)
        stalled = self.duration("hung", ok and r.stalled, now)
        quiet = self.duration("quiet", ok and r.jobs == 0, now)
        locked = cooldown(time.time()) or self.used
        valid_commit = r.commit is not None and 0 <= r.commit <= 100
        watching = fast and ok and valid_commit and not locked
        if not watching:
            self.memory = CommitWindow()
        else:
            # 已触发后明显回落，丢弃用过的证据。未触发的短暂波动仍纳入窗口。
            if self.memory.trigger and r.commit < COMMIT_RECOVER:
                self.memory = CommitWindow()
            self.memory.update(now, r.commit)
        cumulative = self.memory.trigger
        cause = (cumulative or r.critical) if watching else ""
        if cause != self.cause:
            self.start.pop("critical", None)
            # 持续高压倒计时期间也可能达到累计线，同一次内存压力不能从头倒计时。
            if not (cumulative and self.cause == MEMORY_CAUSE):
                self.start.pop("grace", None)
            self.cause = cause
        observed = self.duration("critical", bool(cause), now)
        reason = ""
        if not permit:
            reason = "已停用应急重启"
        elif locked:
            reason = self.result or "24 小时保护期"
        elif not ok or (fast and not valid_commit):
            reason = "数据不完整，暂缓处理"
        elif fast:
            if not cause:
                reason = "未达到激进重启条件，运行中的任务不会拦截"
            elif not cumulative and observed < FAST_NEED:
                reason = f"{cause}，持续观察 {observed}/{FAST_NEED} 秒"
            else:
                reason = session_guard()
                if reason and cumulative:
                    # 会话拦截后不能沿用此前的累计触发，须重新收集证据。
                    self.memory = CommitWindow()
        elif r.jobs:
            reason = "检测到运行中的任务，已拦截应急重启"
        elif elapsed < NEED or stalled < NEED or waited < NEED:
            reason = "未达到持续失灵条件"
        elif failed < NEED:
            reason = "未确认 UU 恢复失败"
        elif quiet < 120:
            reason = "等待作业状态稳定"
        else:
            reason = task_guard(rows)
        countdown = self.duration("grace", not reason, now)
        grace = FAST_GRACE if fast else GRACE
        if not reason and countdown >= grace:
            self.start.pop("grace", None)
            try:
                # 再次读取机器状态，不信任页面、缓存文件或上次扫描结果。
                fresh, live_rows = check()
                if fast:
                    still_high = (fresh.commit is not None and 0 <= fresh.commit <= 100 and
                                  (fresh.commit >= COMMIT_RECOVER if cumulative else fresh.critical == cause))
                    confirmed = bool(cause) and still_high and not session_guard()
                else:
                    confirmed = (fresh.severe and fresh.stalled and fresh.jobs == 0
                                 and fresh.uu in DOWN and not task_guard(live_rows))
                safe = (fresh.complete and confirmed and enabled() and aggressive() == fast
                        and not cooldown(time.time()) and 0 <= time.monotonic() - now <= 4 and not stop())
            except Exception:
                safe = False
            if safe:
                self.used = True
                self.result = request_restart(fast=fast)
                reason = self.result
                logging.warning("[极危] %s，%s", cause or "常规应急条件满足", reason)
            else:
                self.start.pop("critical", None)
                self.memory = CommitWindow()
                reason = "最终核查未通过"
        remaining = None if reason else grace-countdown
        action = (f"等待 {remaining} 秒后再次核查" if remaining is not None else reason)
        if fast and remaining is not None:
            action = f"{cause}，{remaining} 秒后复核并请求正常重启"
        if (remaining is not None) != bool(self.last_action):
            logging.info("应急观察 %s", action)
        self.last_action = remaining is not None
        return dict(自动重启=permit, 激进重启=fast, 激进原因=cause, 激进观察秒数=observed,
                    提交高压秒数=int(self.memory.seconds), 提交峰值次数=len(self.memory.peaks),
                    重启保护=action, 重启倒计时=remaining, 重启冷却=permit and (locked or self.used),
                    远控服务=r.uu, 远控恢复=self.remedy, 恢复失败秒数=failed, 应急压力秒数=elapsed,
                    应急失灵秒数=stalled, 降载观察秒数=waited, 限制新增测试=self.limited_after is not None)
