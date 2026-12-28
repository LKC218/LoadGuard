"""在独立的 WebView2 窗口验证最小化恢复。只使用合成读数，不操作正在运行的面板。"""
import ctypes
from datetime import datetime, timedelta
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

import win32ui

sys.path.insert(0, str(Path(__file__).resolve().parent))
import t3_sessions
import 负载监控 as app


def reading():
    stamp = datetime.now().replace(microsecond=0)
    rows = [[(stamp - timedelta(seconds=5 * i)).isoformat(), 25, 40 + i % 20, 12, 60]
            for i in reversed(range(180))]
    return dict(更新时间=stamp.isoformat(), 状态="监控中", 调度模式="日常", 远控服务="服务运行中",
                CPU百分比=25, 显卡3D百分比=40, 可用内存GB=12, 系统提交百分比=60,
                测试实例数=0, 其他作业进程数=0, 采样记录=rows)


def check_frame(hwnd):
    """只取测试窗口客户区的首帧，在内存中检查是否为纯色。"""
    _, _, width, height = app.gui.GetClientRect(hwnd)
    dc = app.gui.GetDC(hwnd)
    source = win32ui.CreateDCFromHandle(dc)
    target = source.CreateCompatibleDC()
    bitmap = win32ui.CreateBitmap()
    bitmap.CreateCompatibleBitmap(source, width, height)
    previous = target.SelectObject(bitmap)
    try:
        if not ctypes.windll.user32.PrintWindow(hwnd, target.GetSafeHdc(), 3):
            raise RuntimeError("无法读取测试窗口画面")
        if len(set(bitmap.GetBitmapBits(True)[::4 * 173])) < 12:
            raise AssertionError("恢复后首帧缺少内容")
    finally:
        target.SelectObject(previous)
        app.gui.DeleteObject(bitmap.GetHandle())
        target.DeleteDC()
        source.DeleteDC()
        app.gui.ReleaseDC(hwnd, dc)


def wait_for(test):
    end = time.monotonic() + 3
    while not test():
        if time.monotonic() >= end:
            raise AssertionError("面板状态未按预期切换")
        time.sleep(.025)


def main():
    gui, con = app.gui, app.con
    errors = []

    class Source:
        calls = 0

        def read_status(self, since=None):
            self.calls += 1
            return reading()

    source = Source()
    tracker = t3_sessions.Tracker()
    task = dict(id="fake", run="test", project="离线测试", title="<模拟任务>",
                started=tracker.since, status="running", activity="执行中")

    def check(window):
        try:
            if not window.events.loaded.wait(15):
                raise RuntimeError("WebView2 初始化超时")
            hwnd = window.native.Handle.ToInt64()
            child = window.native.webview.Handle.ToInt64()
            gui.ShowWindow(hwnd, con.SW_SHOWNOACTIVATE)
            js = window.evaluate_js
            wait_for(lambda: js("!paused && current.更新时间 && !bad"))
            wait_for(lambda: js("sessions?.ready && sessions.active.length===1"))
            js("navigate('sessions')")
            wait_for(lambda: js("$('sessionList').querySelector('strong')?.textContent==='<模拟任务>'"))
            for i in range(9):
                if i % 3 == 0 and i:
                    gui.ShowWindow(hwnd, con.SW_RESTORE)
                    gui.SetWindowPos(hwnd, 0, 0, 0, 680 if i == 3 else 1060, 730,
                                     con.SWP_NOACTIVATE | con.SWP_NOMOVE | con.SWP_NOZORDER)
                    js("document.getElementById('theme').click()")
                time.sleep(.15)
                size = gui.GetClientRect(child)
                gui.ShowWindow(hwnd, con.SW_SHOWMINNOACTIVE)
                wait_for(lambda: js("paused"))
                if gui.GetClientRect(child) != size or not size[2] or not size[3]:
                    raise AssertionError("最小化时丢失有效显示区域")
                before = source.calls
                if i == 0:
                    task.update(status="completed", ended=t3_sessions.utc_now())
                time.sleep(5.3 if i == 0 else .16)
                if source.calls != before:
                    raise AssertionError(f"第 {i+1} 次最小化期间仍读取负载，次数 {before} → {source.calls}")
                if i == 0 and (not tracker.snapshot()["recent"] or js("sessions.recent.length")):
                    raise AssertionError("最小化时应继续跟踪会话并暂停界面刷新")
                if i % 3 == 1:
                    gui.ShowWindow(hwnd, con.SW_SHOWMAXIMIZED)
                elif i == 3:
                    # 模拟快捷方式从其他进程唤回本次测试窗口。
                    subprocess.run([sys.executable, "-I", "-B", "-c",
                                    "import os,sys,win32gui,win32process; h=int(sys.argv[1]); "
                                    "assert win32process.GetWindowThreadProcessId(h)[1]==os.getppid(); "
                                    "win32gui.ShowWindow(h,9)", str(hwnd)],
                                   check=True, timeout=5, creationflags=subprocess.CREATE_NO_WINDOW)
                else:
                    app.activate_panel(hwnd)
                check_frame(hwnd)
                wait_for(lambda: source.calls > before and js("!paused && !bad"))
                if i == 0:
                    wait_for(lambda: js("!$('sessionRecent').hidden && $('sessionAlerts').children.length===1"))
                    js("document.querySelector('.session-dismiss').click()")
                    wait_for(lambda: js("$('sessionRecent').hidden"))
                    js("navigate('home')")
                if (gui.GetClientRect(child) != gui.GetClientRect(hwnd)
                        or gui.ClientToScreen(child, (0, 0)) != gui.ClientToScreen(hwnd, (0, 0))):
                    raise AssertionError("恢复后显示区域不匹配")
                if (gui.GetWindowPlacement(hwnd)[1] == con.SW_SHOWMAXIMIZED) != (i % 3 != 0):
                    raise AssertionError("最大化状态不正确")
        except Exception as exc:
            errors.append(exc)
        finally:
            window.destroy()

    with patch.object(app, "PANEL_TITLE", "LoadGuard · 窗口恢复测试"), \
            patch.object(app.DesktopPanel, "read_status", source.read_status), \
            patch.object(t3_sessions, "read_runs", side_effect=lambda *_: [task.copy()]), \
            patch.object(gui, "FlashWindowEx") as flash:
        app.show_panel(check, tracker)
    if errors:
        raise errors[0]
    flash.assert_called_once()
    print("共 9 次窗口恢复，首帧、暂停负载刷新、会话跟踪和提醒检查通过。")


if __name__ == "__main__":
    main()
