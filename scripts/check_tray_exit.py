"""独立进程验证退出与关闭面板。只使用临时目录、测试窗口和专用命名事件。"""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_panel_restore import app, reading, t3_sessions, wait_for


def isolate(folder):
    app.ROOT = folder
    app.STATUS = folder / "status.json"
    app.LOG = folder / "test.log"
    app.PREFERENCES = folder / "settings.json"
    app.PANEL_TITLE = "LoadGuard · 退出测试 " + folder.name
    app.STOP = rf"Local\LoadGuard.ExitTest.{folder.name}"
    app.PANEL_EXIT = app.STOP + ".Panel"


def panel(folder, mode):
    import webview

    isolate(folder)
    tracker = t3_sessions.Tracker(folder)  # 故意没有 T3，验证离线重试期间退出也能即时响应。
    create = webview.create_window
    prepare = app.prepare_panel
    frames, errors = [], []

    def capture(window, api):
        prepare(window, api)
        frames.append(api._frame)

    def ready(window):
        try:
            hwnd = window.native.Handle.ToInt64()
            dock = frames[0].dock
            js = window.evaluate_js
            app.gui.ShowWindow(hwnd, app.con.SW_SHOWNOACTIVATE)
            wait_for(lambda: js("!paused && !!current.更新时间 && !$('windowDock').hidden"))
            if mode == "minimized":
                app.gui.ShowWindow(hwnd, app.con.SW_SHOWMINNOACTIVE)
                wait_for(lambda: js("paused && minimized"))
            elif mode == "docked":
                js("$('windowDock').click()")
                wait_for(lambda: dock.state == "hidden" and not app.gui.IsWindowVisible(hwnd))
                assert app.gui.IsWindowVisible(dock.tab)
            tmp = folder / "ready.tmp"
            tmp.write_text(json.dumps([hwnd, dock.tab]))
            tmp.replace(folder / "ready.json")
            if mode == "close":
                js("setTimeout(()=>$('windowClose').click(),100)")
            if not window.events.closed.wait(12):
                raise AssertionError("未收到关窗请求")
        except Exception as exc:
            errors.append(exc)
            if not window.events.closed.is_set():
                window.destroy()

    def window(title, **opts):
        opts.update(hidden=True, focus=False, width=460, height=720)
        win = create(title, **opts)
        win.events.loaded += ready
        return win

    with patch.object(webview, "create_window", window), patch.object(app, "prepare_panel", capture), \
            patch.object(app.DesktopPanel, "read_status", lambda self, since=None: reading()), \
            patch.object(app.os, "startfile"):
        app.show_panel(tracker=tracker)
    if errors:
        raise errors[0]
    assert tracker._stop.is_set()
    assert not frames[0].dock.tab


def exercise(folder, mode):
    isolate(folder)
    stop = app.event.CreateEvent(None, True, False, app.STOP)
    try:
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()), str(folder), mode]
        with subprocess.Popen(cmd, creationflags=subprocess.CREATE_NO_WINDOW) as child:
            ready = folder / "ready.json"
            deadline = time.monotonic() + 15
            while not ready.exists() and child.poll() is None and time.monotonic() < deadline:
                time.sleep(.04)
            assert ready.exists(), "测试面板未就绪"
            hwnd, tab = json.loads(ready.read_text())
            if mode != "close":
                assert app.proc.GetWindowThreadProcessId(hwnd)[1] == child.pid
                if tab:
                    assert app.proc.GetWindowThreadProcessId(tab)[1] == child.pid
                if mode == "minimized":
                    with patch.object(sys, "argv", ["test", "stop"]):
                        app.main()
                else:
                    tray = app.Tray.__new__(app.Tray)
                    tray.hwnd, tray.stop = 0, stop
                    with patch.object(app.gui, "SetForegroundWindow"), patch.object(app.gui, "PostMessage"), \
                            patch.object(app.gui, "TrackPopupMenu", return_value=2), \
                            patch.object(app.rescue, "setting", return_value=0), patch.object(app.rescue, "remember") as write:
                        tray.click(0, 0, 1, app.con.WM_RBUTTONUP)
                    write.assert_not_called()
            assert child.wait(timeout=6) == 0
            assert app.exiting(app.STOP) == (mode != "close")
            assert not app.gui.IsWindow(hwnd) and not (tab and app.gui.IsWindow(tab))
            assert app.open_signal(app.PANEL_EXIT, app.con.SYNCHRONIZE) is None
            print(mode, "通过")
    finally:
        stop.Close()


if __name__ == "__main__":
    if len(sys.argv) == 3:
        panel(Path(sys.argv[1]), sys.argv[2])
    else:
        for state in ("visible", "minimized", "docked", "close"):
            with TemporaryDirectory(prefix="lg-" + uuid4().hex) as temp:
                exercise(Path(temp), state)
