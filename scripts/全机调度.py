"""当前账户的应用占用与可逆降载策略。这里只生成候选列表，不控制进程或电源。"""
from dataclasses import dataclass
import json
import os
import re
import tempfile
from pathlib import Path, PureWindowsPath

import win32api
import win32con as con
import win32gui as gui
import win32process as proc
import win32security as security
import win32ts


# 扩展名按可执行文件名精确匹配，不接收路径或通配符。
MODES = ("日常", "渲染", "无人值守")
COMMIT_WARNING = 85
COMMIT_SURGE = 90
RENDERERS = {
    "Blender": ("blender.exe", "blender-launcher.exe"),
    "3ds Max": ("3dsmax.exe", "3dsmaxcmd.exe", "3dsmaxbatch.exe"),
    "D5 Render": ("d5.exe", "d5render.exe", "d5render-win64-shipping.exe"),
    "Lumion": ("lumion.exe", "lumionpro.exe"),
    "Unity": ("unity.exe", "unityshadercompiler.exe", "unitylightmapper.exe", "unity.burst.ilpostprocessor.exe"),
    "Unreal Engine": ("unrealeditor.exe", "unrealeditor-cmd.exe", "ue4editor.exe", "ue4editor-cmd.exe",
                      "unreallightmass.exe", "shadercompileworker.exe", "unrealpak.exe"),
    "Cinema 4D": ("cinema 4d.exe", "cinema4d.exe", "c4d.exe", "team render client.exe",
                  "team render server.exe", "c4dpy.exe"),
    "独立渲染器": ("vray.exe", "vraystandalone.exe", "corona.exe", "redshiftcmdline.exe",
                   "octane.exe", "mayabatch.exe", "husk.exe", "mantra.exe"),
}
BUILTIN = frozenset(n for names in RENDERERS.values() for n in names)


@dataclass(frozen=True)
class Preferences:
    mode: str = "日常"
    extra: tuple = ()
    blender: bool = True

    @property
    def protected(self):
        return BUILTIN.union(self.extra)

    @classmethod
    def parse(cls, mode, extra, blender=True):
        if not isinstance(blender, bool):
            raise ValueError("后台渲染限核选项无效")
        if mode not in MODES or not isinstance(extra, list) or len(extra) > 32:
            raise ValueError("模式或数量无效，最多添加 32 个进程名")
        names = set()
        for name in extra:
            if not isinstance(name, str):
                raise ValueError("请输入进程名")
            name = name.strip().lower()
            if not re.fullmatch(r"[\w][\w .()+-]{0,90}\.exe", name) or ".." in name:
                raise ValueError("请填写完整的 .exe 文件名，不能包含路径或通配符")
            if name not in BUILTIN:
                names.add(name)
        return cls(mode, tuple(sorted(names)), blender)

    def data(self):
        return {"mode": self.mode, "extra": list(self.extra), "blender": self.blender}


def read_preferences(path):
    try:
        with path.open(encoding="utf-8-sig") as f:
            raw = f.read(16385)
    except FileNotFoundError:
        return Preferences()
    if len(raw) > 16384:
        raise ValueError("设置文件过大")
    config = json.loads(raw)
    if not isinstance(config, dict) or set(config) not in ({"mode", "extra"}, {"mode", "extra", "blender"}):
        raise ValueError("无效的调度设置")
    return Preferences.parse(**config)


def save_preferences(path, mode, extra, blender=True):
    prefs = Preferences.parse(mode, extra, blender)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as f:
        tmp = Path(f.name)
        try:
            json.dump(prefs.data(), f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        except Exception:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    return prefs.data()


def protected_ids(rows, samples, protected):
    """保护名单进程，以及已确认创建顺序的可追溯子进程。"""
    direct = {pid for pid, s in samples.items() if s.name in protected}
    direct.update(p.pid for p in rows.values() if p.name in protected)
    guarded = set(direct)
    for p in rows.values():
        child = p
        for _ in range(12):
            parent = rows.get(child.parent)
            if parent is None:
                sample = samples.get(child.parent)
                if child.parent in direct and sample and sample.born <= child.timestamp():
                    guarded.add(p.pid)
                break
            if parent.timestamp() > child.timestamp():
                break
            if parent.pid in guarded:
                guarded.add(p.pid)
                break
            child = parent
    return guarded


COMPILERS = frozenset("msbuild ninja cl link clang clang++ clang-cl gcc g++ cc1 cc1plus rustc "
                      "lld-link ld.lld nvcc".split())
ARCHIVERS = {"7z", "7za", "7zz"}
BATCH = COMPILERS | ARCHIVERS | {"cmake", "blender", "ffmpeg", "handbrakecli"}
EXTRA = BATCH | {"windowsterminal", "conhost", "openconsole", "msedge", "chromium"}
BROWSERS = {"chrome.exe", "chrome-headless-shell.exe", "headless_shell.exe", "msedge.exe", "chromium.exe"}
TERMINALS = {"windowsterminal.exe", "conhost.exe", "openconsole.exe", "cmd.exe", "powershell.exe",
             "pwsh.exe", "python.exe", "pythonw.exe", "node.exe", "dotnet.exe"}
MEDIA = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".mp3", ".flac", ".ogg", ".m4a",
         ".wav", ".aac", ".opus", ".webp", ".png", ".gif", ".jpg", ".jpeg"}


def batch_kind(p):
    """服务、常规窗口和未识别命令都不按批处理处理。"""
    name = p.name.removesuffix(".exe")
    if not p.cmd or name not in BATCH | {"dotnet", "node", "python"}:
        return ""
    try:
        raw = win32api.CommandLineToArgv(p.cmd)[1:]
        args = [arg.lower() for arg in raw]
    except (ValueError, win32api.error):
        return ""
    if not args:
        return ""
    if name in COMPILERS or name == "cmake" and "--build" in args:
        return "编译构建"
    if name == "dotnet" and args[0] in {"build", "test", "publish", "msbuild", "pack"}:
        return "编译构建"
    if name == "node" and len(args) >= 2 and PureWindowsPath(args[0]).name == "npm-cli.js" and args[1] == "ci":
        return "依赖安装"
    if name == "node" and PureWindowsPath(args[0]).name in {"tsc", "tsc.js"} and "--noemit" in args:
        return "类型检查"
    if name == "node" and len(args) >= 2 and args[1] == "build" and PureWindowsPath(args[0]).stem in {
            "vite", "next", "nuxt", "webpack", "rollup", "vue-cli-service"}:
        return "前端构建"
    if name == "python" and args[:2] in (["-m", "pytest"], ["-m", "unittest"]):
        return "自动测试"
    if name == "blender":
        for arg in raw:
            if arg == "--":
                break
            if arg in {"--background", "-b"}:
                return "后台渲染"
    if name in ARCHIVERS and args[0] in {"a", "u", "x", "e", "t"}:
        return "压缩解压"
    if name in {"ffmpeg", "handbrakecli"}:
        # 只接收本地文件的离线转换。跳过采集、直播、管道、网络输入和多路输入。
        if args.count("-i") != 1 or any(a in {"-re", "-f", "-", "-listen", "-filter_complex"}
                                         or "://" in a or a.startswith(("pipe:", "audio=", "video=", "\\\\"))
                                         for a in args):
            return ""
        idx = args.index("-i")
        if idx + 2 >= len(args):
            return ""
        if name == "handbrakecli" and "-o" not in args:
            return ""
        if all(PureWindowsPath(a).suffix in MEDIA and ":" not in PureWindowsPath(a).name
               for a in (args[idx+1], args[-1])):
            return "离线转码"
    return ""


def large_archive(p, ram, known):
    """只识别新增或更新压缩包。工作集缩小后仍跟踪同一次运行，避免反复换序。"""
    try:
        args = win32api.CommandLineToArgv(p.cmd)[1:]
    except (ValueError, win32api.error):
        return False
    if not args or args[0].lower() not in {"a", "u"}:
        return False
    if known or ram >= 2**30:
        return True
    for arg in args[1:]:
        if arg == "--":
            break
        if re.fullmatch(r"-mx=?[79]|-mmt=?(?:[89]|[1-9][0-9]+)", arg, re.I):
            return True
    return False


def protects_job(p):
    # 对重启保护采用更宽的口径。无法确认是否适合调整的作业也受保护。
    return p.name.removesuffix(".exe") in BATCH | {"robocopy"} or bool(batch_kind(p))


@dataclass(frozen=True)
class Sample:
    name: str
    born: object
    ticks: int
    ram: int


def user_samples(session):
    token = security.OpenProcessToken(win32api.GetCurrentProcess(), con.TOKEN_QUERY)
    try:
        user = security.GetTokenInformation(token, security.TokenUser)[0]
    finally:
        token.Close()
    samples = {}
    for sid, pid, name, owner in win32ts.WTSEnumerateProcesses():
        if sid != session or not name or owner != user:
            continue
        try:
            h = win32api.OpenProcess(con.PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            try:
                times = proc.GetProcessTimes(h)
                samples[pid] = Sample(name.lower(), times["CreationTime"],
                                      times["UserTime"] + times["KernelTime"],
                                      proc.GetProcessMemoryInfo(h)["WorkingSetSize"])
            finally:
                h.Close()
        except win32api.error:
            continue  # 已退出或无权读取。没有对应快照就不能调度。
    if os.getpid() not in samples:
        raise RuntimeError("当前账户采样不完整")
    return samples


def windows():
    """不读取窗口标题。焦点无法确认时保留统计，暂停调度。"""
    visible = set()
    def visit(hwnd, _):
        if gui.IsWindowVisible(hwnd):
            visible.add(proc.GetWindowThreadProcessId(hwnd)[1])
        return True
    try:
        gui.EnumWindows(visit, None)
        hwnd = gui.GetForegroundWindow()
        foreground = proc.GetWindowThreadProcessId(hwnd)[1] if hwnd else 0
        if foreground:
            visible.add(foreground)
        return foreground, visible
    except win32api.error:
        return 0, set()


class Applications:
    def __init__(self):
        self.at = None
        self.last = {}
        self.hot = set()
        self.guarded = set()
        self.archives = set()
        self.followers = set()

    def observe(self, now, samples, gpu, focus):
        self.focus, self.visible = focus
        self.groups, self.cpu = {}, {}
        elapsed = now - self.at if self.at is not None else 0
        if not 0 < elapsed <= 12.5:
            self.last = {}
            self.hot.clear()
        divisor = elapsed * 100000 * (os.cpu_count() or 1)
        for pid, item in samples.items():
            a = self.groups.setdefault(item.name, dict(名称=item.name, 进程数=0, CPU=None, GPU=None,
                                                      内存MB=0, 前台=False, 已降载=0, 类型=""))
            a["前台"] |= pid == self.focus
            a["进程数"] += 1
            a["内存MB"] += item.ram
            before = self.last.get(pid)
            if before and (before.name, before.born) == (item.name, item.born):
                cpu = max(0, item.ticks - before.ticks) / divisor
                self.cpu[pid] = cpu
                a["CPU"] = (a["CPU"] or 0) + cpu
            if gpu is not None:
                a["GPU"] = (a["GPU"] or 0) + gpu.get(pid, 0)
        self.at, self.last, self.gpu = now, samples, gpu or {}
        for a in self.groups.values():
            a["内存MB"] = round(a["内存MB"] / 2**20)
            for key in ("CPU", "GPU"):
                if a[key] is not None:
                    a[key] = min(100, round(a[key], 1))

    def owned(self, p):
        item = self.last.get(p.pid)
        return (item is not None and item.name == p.name
                and abs((item.born - p.timestamp()).total_seconds()) < .001)

    def background(self, p, rows):
        if not self.focus or p.pid == self.focus or p.pid in self.visible or not self.owned(p):
            return False
        # 保护前台终端的直接工作、远控组件及其子进程。无界面测试可由前台 IDE 发起。
        for _ in range(12):
            parent = rows.get(p.parent)
            if not parent or parent.timestamp() > p.timestamp():
                break
            if parent.name.startswith("gameviewer") or (parent.pid == self.focus and
                    (parent.name in TERMINALS or parent.name in BROWSERS or parent.name in {"blender.exe"})):
                return False
            if parent.name in BROWSERS and parent.pid in self.visible:
                return False
            p = parent
        return True

    def choose(self, rows, browsers, tracked, load, active, prefs=Preferences(), *, surge=False, stagger=False):
        """浏览器按专用标志识别。其他作业需连续两次占用对应的紧张资源。"""
        chosen = []
        self.guarded = protected_ids(rows, self.last, prefs.protected)
        if active and surge and prefs.blender:
            # 仅放行独立、无窗口、同账户的 Blender 后台作业。其他白名单的子任务仍受保护。
            inherited = protected_ids(rows, self.last, prefs.protected - {"blender.exe"})
            for p in rows.values():
                if (p.name == "blender.exe" and p.pid not in inherited and batch_kind(p) == "后台渲染"
                        and self.background(p, rows)):
                    self.guarded.discard(p.pid)
        for pid in self.guarded:
            if pid in self.last:
                group = self.groups[self.last[pid].name]
                group["受保护"] = group.get("受保护", 0) + 1
        for p, is_gpu in browsers:
            if p.pid not in self.guarded and self.background(p, rows) and self.owned(rows[p.parent]):
                self.groups[p.name]["类型"] = "无界面测试"
                if active:
                    chosen.append((p, is_gpu))
        hot = set()
        archives = []
        eligible = set()
        for p in rows.values():
            kind = batch_kind(p)
            key = (p.pid, p.born)
            if (kind == "压缩解压" and self.owned(p)
                    and large_archive(p, self.last[p.pid].ram, key in self.archives)):
                archives.append((p.timestamp(), key))
            if p.pid in self.guarded or not kind or not self.background(p, rows):
                continue
            self.groups[p.name]["类型"] = kind
            eligible.add(key)
            cpu = self.cpu.get(p.pid, 0)
            high_cpu = load.cpu >= 85 and cpu >= 2
            if prefs.mode == "渲染":
                high_cpu = cpu >= 1 and (load.cpu >= 70 or (load.gpu or 0) >= 80 or bool(load.reasons()))
            elif prefs.mode == "无人值守":
                high_cpu = cpu >= 2 and (load.free <= 3 or load.commit >= COMMIT_WARNING or load.cpu >= 90
                                          or (load.gpu or 0) >= 95)
            if high_cpu:
                hot.add(key)
            if active and (surge or key in tracked or (key in hot and key in self.hot)):
                chosen.append((p, kind == "后台渲染"))
        self.hot = hot
        self.archives = {key for _, key in archives}
        self.followers = set()
        if stagger and prefs.mode == "无人值守":
            # 前台或白名单作业优先，其余按创建时间排序。仅调整可核实的后台作业。
            ordered = [key for _, key in sorted(archives) if key in eligible]
            if len(ordered) == len(archives):
                ordered = ordered[1:]
            self.followers = set(ordered)
            selected = {p.pid for p, _ in chosen}
            chosen.extend((rows[pid], False) for pid, _ in ordered if pid not in selected)
        return chosen

    def report(self, tracked):
        for item in tracked.values():
            if (item.cpu is not None or item.gpu is not None or item.affinity is not None) and self.owned(item.row):
                self.groups[item.row.name]["已降载"] += 1
        # 各榜单前八名和正在调整的应用。状态文件不包含命令行、路径或窗口标题。
        apps = list(self.groups.values())
        top = {a["名称"] for a in apps if a["已降载"] or a["前台"] or a["类型"] or a.get("受保护")}
        for k in ("CPU", "GPU", "内存MB"):
            top.update(a["名称"] for a in sorted(apps, key=lambda a: a[k] or 0, reverse=True)[:8]
                       if a[k])
        return dict(白名单保护进程数=len(self.guarded), 应用排行=[a for a in apps if a["名称"] in top], 已采样进程数=len(self.last),
                    前台已核实=bool(self.focus), 调度应用数=sum(bool(a["已降载"]) for a in apps))
