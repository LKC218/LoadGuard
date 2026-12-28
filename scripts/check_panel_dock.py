"""独立 WebView2 贴边测试。只对自己的窗口发消息，使用临时目录、模拟会话与鼠标位置。"""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_panel_restore import app, check_frame, reading, t3_sessions, wait_for
from edge_dock import read_location


def exercise(window, dock, pointer):
    from System import Action

    gui, con = app.gui, app.con
    hwnd = window.native.Handle.ToInt64()
    js = window.evaluate_js

    def hidden():
        return dock.state == "hidden" and not dock.slide and not gui.IsWindowVisible(hwnd)

    def opened():
        return dock.state == "open" and gui.IsWindowVisible(hwnd) and js("!paused && !docked")

    def collapse():
        js("$('windowDock').click()")
        wait_for(hidden)
        wait_for(lambda: js("docked && paused"))
        assert gui.IsWindowVisible(dock.tab)

    def send(msg, buttons=0):
        gui.SendMessage(dock.tab, msg, buttons, 0)

    def click():
        send(con.WM_LBUTTONDOWN, con.MK_LBUTTON)
        send(con.WM_LBUTTONUP)

    def point_at_tab():
        x, y, r, b = gui.GetWindowRect(dock.tab)
        pointer[0] = ((x + r) // 2, (y + b) // 2)

    left, top, right, bottom = app.win32api.GetMonitorInfo(app.win32api.MonitorFromWindow(hwnd))["Work"]
    gui.SetWindowPos(hwnd, 0, right - 540, top + 40, 460, 720, con.SWP_NOACTIVATE | con.SWP_NOZORDER)
    gui.ShowWindow(hwnd, con.SW_SHOWNOACTIVATE)
    wait_for(lambda: js("!paused && sessions?.ready && $('windowDock').dataset.edge==='right'"))
    js("navigate('sessions');$('windowPin').click()")
    wait_for(lambda: js("$('windowPin').ariaPressed==='true'"))
    origin = gui.GetWindowRect(hwnd)
    collapse()
    assert dock.last_paint[-2] == (0, 1, True, False)
    foreground = gui.GetForegroundWindow()
    point_at_tab()
    send(con.WM_MOUSEMOVE)
    time.sleep(.09)
    assert hidden()
    wait_for(lambda: dock.state == "peek" and not dock.slide and js("!paused"))
    assert gui.GetForegroundWindow() == foreground
    x, y, r, b = gui.GetWindowRect(hwnd)
    assert (r - x, b - y) == (origin[2] - origin[0], origin[3] - origin[1])
    check_frame(hwnd)
    if not js("""(()=>{
        const surface=getComputedStyle(document.body,'::before');
        return surface.content==='none' || Math.abs(parseFloat(surface.width)-innerWidth)<1;
    })()"""):
        raise AssertionError("贴边预览的玻璃背景没有覆盖滚动槽")
    # 在同一 UI 帧模拟鼠标半途返回，避免测试线程的调度延迟影响判断。
    positions = []

    def reenter():
        dock._return()
        if dock.slide:
            halfway = dock.slide.started + dock.slide.duration / 2
            dock._step(halfway)
            positions.append(gui.GetWindowRect(hwnd)[0])
            send(con.WM_MOUSEMOVE)
            positions.append(gui.GetWindowRect(hwnd)[0])
        else:
            dock.peek()  # 减少动态效果或有相邻显示器时直接切换。

    window.native.Invoke(Action(reenter))
    if positions:
        assert positions[0] == positions[1] and positions[0] > x
    wait_for(lambda: dock.state == "peek" and not dock.slide and js("!paused"))
    assert gui.GetWindowRect(hwnd) == (x, y, r, b)
    assert gui.GetForegroundWindow() == foreground
    pointer[0] = (left + 50, top + 50)
    time.sleep(.25)
    assert dock.state == "peek"
    wait_for(hidden)
    with patch.object(dock, "_fullscreen", return_value=True):
        wait_for(lambda: not gui.IsWindowVisible(dock.tab))
        assert hidden()
    wait_for(lambda: gui.IsWindowVisible(dock.tab))

    # 验证空闲、完成、危险和过期读数，即使面板未展开也更新边条。
    rows = dict(active=[], recent=[])
    with patch.object(dock, "sessions", return_value=rows):
        wait_for(lambda: dock.last_paint[-2] == (0, 0, False, False))
        width = dock.last_paint[0][0]
        rows["recent"] = [dict(run="done")]
        app.STATUS.write_text(json.dumps(dict(风险等级="危险")), encoding="utf-8")
        dock.risk_at = 0
        wait_for(lambda: dock.last_paint[-2] == (1, 0, False, True))
        assert dock.last_paint[0][0] > width and js("paused")
        old = time.time() - 60
        os.utime(app.STATUS, (old, old))
        dock.risk_at = 0
        wait_for(lambda: not dock.danger)

    point_at_tab()
    send(con.WM_LBUTTONDOWN, con.MK_LBUTTON)
    pointer[0] = (left + 10, top + (bottom - top) * 2 // 3)
    send(con.WM_MOUSEMOVE, con.MK_LBUTTON)
    send(con.WM_LBUTTONUP)
    device, side, center = read_location(dock.location)
    assert device and side == "left" and abs(center - 2 / 3) < .01
    assert gui.GetWindowRect(dock.tab)[0] == left
    click()
    click()
    wait_for(opened)
    assert gui.GetWindowRect(hwnd) == origin and js("page==='sessions'")
    assert gui.GetWindowLong(hwnd, con.GWL_EXSTYLE) & con.WS_EX_TOPMOST

    # 模拟移动窗口并松手，不移动真实鼠标。仅调整尺寸不应触发收纳。
    for edge in ("left", "right"):
        x = left + 2 if edge == "left" else right - (origin[2] - origin[0]) - 2
        for moving in (False, True):
            gui.SendMessage(hwnd, con.WM_ENTERSIZEMOVE, 0, 0)
            gui.SetWindowPos(hwnd, 0, x, origin[1], 0, 0, con.SWP_NOACTIVATE | con.SWP_NOSIZE | con.SWP_NOZORDER)
            if moving:
                rect = wintypes.RECT(*gui.GetWindowRect(hwnd))
                gui.SendMessage(hwnd, con.WM_MOVING, 0, ctypes.addressof(rect))
            gui.SendMessage(hwnd, con.WM_EXITSIZEMOVE, 0, 0)
            if not moving:
                assert opened()
                gui.SetWindowPos(hwnd, 0, *origin[:2], 0, 0, con.SWP_NOACTIVATE | con.SWP_NOSIZE | con.SWP_NOZORDER)
        wait_for(hidden)
        assert dock.side == edge
        app.activate_panel(hwnd)
        wait_for(opened)
        assert gui.GetWindowRect(hwnd) == origin

    js("$('windowMax').click()")
    wait_for(lambda: js("$('windowMax').title==='向下还原'"))
    collapse()
    point_at_tab()
    click()
    click()
    wait_for(opened)
    assert gui.GetWindowPlacement(hwnd)[1] == con.SW_SHOWMAXIMIZED
    js("$('windowMax').click()")
    wait_for(lambda: gui.GetWindowRect(hwnd) == origin)
    collapse()
    point_at_tab()
    click()
    wait_for(opened)
    assert not gui.IsWindowVisible(dock.tab) and not dock.timer.Enabled
    pointer[0] = (left + 50, top + 50)
    collapse()  # 窗口关闭时同时销毁边条。
    return dock.tab


def main():
    errors, frames, tabs = [], [], []
    pointer = [(0, 0)]
    tracker = t3_sessions.Tracker()
    task = dict(id="example", run="test", project="离线测试", title="模拟会话",
                started=tracker.since, status="running", activity="等你确认")
    prepare = app.prepare_panel

    def capture(window, api):
        prepare(window, api)
        frames.append(api._frame)

    def check(window):
        try:
            assert window.events.loaded.wait(15)
            tabs.append(exercise(window, frames[0].dock, pointer))
        except Exception as exc:
            errors.append(exc)
        finally:
            window.destroy()

    with tempfile.TemporaryDirectory() as tmp, \
            patch.object(app, "ROOT", Path(tmp)), patch.object(app, "STATUS", Path(tmp) / "status.json"), \
            patch.object(app, "PANEL_TITLE", "LoadGuard · 贴边测试"), patch.object(app, "prepare_panel", capture), \
            patch.object(app.DesktopPanel, "read_status", lambda self, since=None: reading()), \
            patch.object(app.DesktopPanel, "save_schedule", lambda self, mode, extra: {"error": "只读测试"}), \
            patch.object(t3_sessions, "read_runs", side_effect=lambda *_: [task.copy()]), \
            patch.object(app.gui, "GetCursorPos", side_effect=lambda: pointer[0]), \
            patch.object(app.gui, "FlashWindowEx"), patch.object(app.os, "startfile"):
        app.show_panel(check, tracker)
    if errors:
        raise errors[0]
    assert not app.gui.IsWindow(tabs[0])
    print("贴边、预览焦点、会话与危险提示、全屏避让、位置记忆、置顶、唤回和最大化还原检查通过。")


if __name__ == "__main__":
    main()
