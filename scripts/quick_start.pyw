"""桌面和开始菜单共用的 LoadGuard 本机启动入口。"""

import ctypes
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "scripts" / "负载监控.py"
TITLE = "LoadGuard · 电脑负载与任务保护"


def monitor_running(name):
    import win32api
    import win32con
    import win32event

    try:
        stop = win32event.OpenEvent(win32con.SYNCHRONIZE, False, name)
    except win32api.error:
        return False
    try:
        return win32event.WaitForSingleObject(stop, 0) == win32event.WAIT_TIMEOUT
    finally:
        stop.Close()


def launch():
    import win32api
    import win32event
    import win32gui
    import winerror

    # 在面板创建窗口之前，合并连续双击产生的启动请求。
    gate = win32event.CreateMutex(None, False, r"Local\LoadGuard.QuickStart")
    try:
        if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
            return
        # 监控和面板都在时，在当前进程直接唤回窗口，无需再启动两个解释器。
        hwnd = win32gui.FindWindow(None, TITLE)
        if hwnd:
            from runpy import run_path
            app = run_path(str(APP))
            if "activate_panel" in app and monitor_running(app["STOP"]) and win32gui.FindWindow(None, TITLE) == hwnd:
                app["activate_panel"](hwnd)
                return

        cmd = [sys.executable, "-I", "-B", str(APP)]
        subprocess.run([*cmd, "start"], cwd=ROOT, check=True, timeout=20,
                       creationflags=subprocess.CREATE_NO_WINDOW)

        # 使用原有面板入口，已打开时由它负责恢复窗口并置前。
        panel = subprocess.Popen([*cmd, "dashboard"], cwd=ROOT,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and not win32gui.FindWindow(None, TITLE):
            if panel.poll() is not None:
                if panel.returncode:
                    raise RuntimeError("可视化面板未能启动")
                break
            time.sleep(0.1)
    finally:
        gate.Close()


if __name__ == "__main__":
    try:
        launch()
    except Exception as exc:
        ctypes.windll.user32.MessageBoxW(
            None, f"快速启动未完成。请查看监控记录。\n{ROOT / 'runtime' / '负载监控记录.txt'}\n\n{exc}",
            "LoadGuard", 0x10)
