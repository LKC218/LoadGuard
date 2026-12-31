"""用独立事件和真实的 Windows 菜单检查托盘操作。设置、启动和日志打开均使用替身。"""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
import 负载监控 as app


class TrayTests(unittest.TestCase):
    def setUp(self):
        self.name = rf"Local\LoadGuard.TrayTest.{uuid4()}"
        self.patch(app, "PANEL_EXIT", self.name + ".Panel")
        self.patch(app, "STOP", self.name + ".Stop")
        self.tray = app.Tray.__new__(app.Tray)
        self.tray.hwnd = 0
        self.tray.stop = self.signal(app.STOP)
        self.tray.alert_times = {}
        self.settings = {"Optimize": 1, "Enabled": 0}
        self.patch(app.rescue, "setting", self.settings.get)
        self.patch(app.rescue, "remember", self.settings.__setitem__)
        self.start = self.patch(app.subprocess, "Popen", Mock())
        self.open_log = self.patch(os, "startfile", Mock())
        self.patch(app.gui, "SetForegroundWindow", Mock())
        self.patch(app.gui, "PostMessage", Mock())
        self.patch(app.gui, "FindWindow", Mock(return_value=0))
        self.patch(app, "find_panel", Mock(return_value=0))
        self.activate = self.patch(app, "activate_panel", Mock())
        self.patch(app.gui, "TrackPopupMenu", self.choose)
        self.append = self.patch(app.gui, "AppendMenu", Mock(wraps=app.gui.AppendMenu))
        self.destroy = self.patch(app.gui, "DestroyMenu", Mock(wraps=app.gui.DestroyMenu))
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.patch(app, "LOG", Path(folder.name) / "record.txt")
        self.patch(app, "DATA", Path(folder.name))
        self.patch(app, "STATUS", app.DATA / "status.json")

    def patch(self, owner, name, value):
        change = patch.object(owner, name, value)
        self.addCleanup(change.stop)
        return change.start()

    def signal(self, name):
        handle = app.event.CreateEvent(None, True, False, name)
        self.addCleanup(handle.Close)
        return handle

    def choose(self, menu, *_):
        self.ids = [app.gui.GetMenuItemID(menu, i) for i in range(app.gui.GetMenuItemCount(menu))]
        self.log_disabled = app.gui.GetMenuState(menu, 1, app.con.MF_BYCOMMAND) & app.con.MF_GRAYED
        return self.choice

    def select(self, choice):
        self.choice = choice
        self.append.reset_mock()
        self.destroy.reset_mock()
        self.tray.click(0, 0, 1, app.con.WM_RBUTTONUP)
        self.destroy.assert_called_once()
        self.assertEqual(self.ids, [3, 1, 0, 6, 8, 5, 7, 0, 2])
        return {c.args[2]: c.args[3] for c in self.append.call_args_list}

    def test_cancel_and_missing_log(self):
        self.select(0)
        self.assertTrue(self.log_disabled)
        self.assertFalse(app.exiting(app.STOP))
        self.assertEqual(self.settings, {"Optimize": 1, "Enabled": 0})
        self.start.assert_not_called()
        self.open_log.assert_not_called()
        app.LOG.touch()
        self.select(1)
        self.assertFalse(self.log_disabled)
        self.open_log.assert_called_once_with(app.LOG)

    def test_open_or_reuse_panel(self):
        self.select(3)
        self.assertEqual(self.start.call_args.args[0][-1], "dashboard")
        self.assertEqual(self.start.call_args.kwargs["env"]["LOADGUARD_TRAY_PID"], str(os.getpid()))
        app.find_panel.return_value = 42
        self.select(3)
        self.tray.click(0, 0, 1, app.con.WM_LBUTTONDBLCLK)
        self.assertEqual(self.activate.call_count, 2)
        self.activate.assert_called_with(42)
        self.start.assert_called_once()

    def test_pending_launch_aborts_when_tray_exits(self):
        with patch.dict(os.environ, LOADGUARD_TRAY_PID=str(os.getpid())), \
                patch.object(app, "session_tracker") as tracker:
            app.show_panel()
        tracker.assert_not_called()
        self.assertIsNone(app.open_signal(app.PANEL_EXIT, app.con.SYNCHRONIZE))

    def test_menu_exit_during_overdue_sample(self):
        def pump():
            self.select(2)
            return 0

        with patch.object(app.event, "MsgWaitForMultipleObjects", return_value=app.event.WAIT_OBJECT_0 + 1), \
                patch.object(app.gui, "PumpWaitingMessages", side_effect=pump) as dispatch:
            self.assertTrue(app.wait_for_stop(self.tray.stop, time.monotonic() - 10))
        dispatch.assert_called_once()

    def test_switches_are_independent(self):
        for key, value, choice, label in [
            ("Optimize", 0, 6, "暂停自动降载"), ("Enabled", 1, 5, "启用应急重启"),
            ("Optimize", 1, 6, "恢复自动降载"), ("Enabled", 0, 5, "停用应急重启")
        ]:
            expected = dict(self.settings, **{key: value})
            if choice == 5 and value:
                expected["Aggressive"] = 0
            self.assertEqual(self.select(choice)[choice], label)
            self.assertEqual(self.settings, expected)
            self.assertFalse(app.exiting(app.STOP))
        self.start.assert_not_called()

    def test_aggressive_needs_consent_and_can_be_revoked(self):
        self.select(7)
        self.assertNotIn("Aggressive", self.settings)
        self.select(5)
        with patch.object(app.gui, "MessageBox", return_value=app.con.IDNO) as dialog:
            self.select(7)
            self.assertFalse(app.rescue.aggressive())
            dialog.return_value = app.con.IDYES
            self.select(7)
            self.assertTrue(app.rescue.aggressive())
            self.select(7)
            self.assertFalse(app.rescue.aggressive())
            self.select(7)
            self.select(5)
            self.select(5)
            self.assertFalse(app.rescue.aggressive())
        self.start.assert_not_called()

    def test_local_alerts_independent_of_power_and_network(self):
        self.tray.icons = {"danger": 1}
        self.tray.added = True
        self.assertEqual(self.select(8)[8], "开启本机告警")
        self.assertEqual(self.settings, {"Optimize":1, "Enabled":0, "LocalAlerts":1})
        with patch.object(app.gui, "Shell_NotifyIcon") as notify, patch.object(app, "get_hook") as read, \
                patch.object(app, "post_wecom") as send, patch.object(app.time, "monotonic") as clock:
            for t, kind, expected in [(0,"危险",True),(5,"危险",False),(10,"极危",True),
                                      (12,"显卡超时",True),(17,"显卡超时",False),(600,"危险",True)]:
                clock.return_value = t
                self.tray.update("测试", kind+" · 仅本机", "danger")
                self.assertEqual(bool(notify.call_args.args[1][2] & app.gui.NIF_INFO), expected)
            self.assertEqual(self.select(8)[8], "关闭本机告警")
            self.tray.update("测试", "加急降载 · 仅本机", "danger")
            self.assertFalse(notify.call_args.args[1][2] & app.gui.NIF_INFO)
            read.assert_not_called()
            send.assert_not_called()
        self.assertFalse(app.rescue.enabled())
        self.start.assert_not_called()

    def test_countdown_notification_in_silent_mode(self):
        self.tray.icons = {"danger": 1}
        self.tray.added = True
        with patch.object(app.gui, "Shell_NotifyIcon") as notify:
            self.tray.update("激进重启", "请保存工作", "danger", countdown=True)
            data = notify.call_args.args[1]
            self.assertTrue(data[2] & app.gui.NIF_INFO)
            self.assertEqual(data[6], "请保存工作")

    def test_exit_wakes_both_and_stops_even_after_deadline(self):
        self.signal(app.PANEL_EXIT)
        self.assertIn("退出 LoadGuard", self.select(2)[2])
        self.assertTrue(app.exiting(app.PANEL_EXIT))
        self.assertTrue(app.wait_for_stop(self.tray.stop, time.monotonic() - 1))
        self.tray.click(0, 0, 1, app.con.WM_LBUTTONDBLCLK)
        self.start.assert_not_called()
        self.assertEqual(self.settings, {"Optimize": 1, "Enabled": 0})

    def test_exit_without_panel_and_repeated_requests(self):
        self.select(2)
        self.assertTrue(app.exiting(app.STOP))
        self.assertTrue(app.request_exit(self.tray.stop))
        self.assertFalse(app.request_exit(None))
        self.signal(app.PANEL_EXIT)
        self.assertTrue(app.request_exit(None))
        self.assertTrue(app.exiting(app.PANEL_EXIT))

    def test_quit_restores_adjustments_and_writes_stopped(self):
        self.signal(app.PANEL_EXIT)
        self.select(2)
        with patch.object(app.gpu_events, "Watcher"), patch.object(app.telemetry, "Sensors"), patch.object(app, "Recorder"), \
                patch.object(app.proc, "SetPriorityClass"), patch.object(app, "Tray") as tray, \
                patch.object(app, "Counters") as counters, patch.object(app, "reconcile") as restore:
            app.monitor(self.tray.stop, [])
        restore.assert_called_once_with({}, [])
        counters.assert_not_called()
        tray.return_value.close.assert_called_once()
        state = app.PanelData().read_status()
        self.assertEqual((state["状态"], state["未恢复进程数"]), ("已停止", 0))

    def test_start_does_not_reuse_exiting_instance(self):
        self.select(2)
        with patch.object(app.time, "sleep", side_effect=lambda _: app.event.ResetEvent(self.tray.stop)) as delay:
            app.wait_for_previous_exit()
        delay.assert_called_once()
        self.assertFalse(app.exiting(app.STOP))


if __name__ == "__main__":
    unittest.main()
