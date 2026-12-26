"""只使用合成指标和测试进程自身，不给电脑施加真实负载。"""
from dataclasses import replace
import os
import unittest
from unittest.mock import patch

import 负载监控 as m


NORMAL = m.Load(25, 25, 12, 60)
HOT = replace(NORMAL, gpu=96)


class MonitorTests(unittest.TestCase):
    def test_pause_or_foreground_restores_only_test_process(self):
        wmi = m.win32com.client.GetObject(r"winmgmts:\\.\root\cimv2")
        pid = os.getpid()
        p = replace(m.snapshot(wmi)[pid], cmd="python.exe -m unittest", parent=0)
        h = m.win32api.GetCurrentProcess()
        original = m.proc.GetPriorityClass(h)
        tracked = {}
        try:
            m.proc.SetPriorityClass(h, m.proc.NORMAL_PRIORITY_CLASS)
            a = m.apps.Applications()
            for i in range(6):
                sample = m.apps.Sample(p.name, p.timestamp(), 20_000_000 * (m.os.cpu_count() or 1) * i, 0)
                a.observe(i*5, {pid:sample}, {}, (pid if i==5 else 123456789, set()))
                selected = a.choose({pid:p}, [], tracked, replace(NORMAL,cpu=96), i!=3)
                m.reconcile(tracked, selected)
                expected = m.CPU_LOW if i in (2,4) else m.proc.NORMAL_PRIORITY_CLASS
                self.assertEqual(m.proc.GetPriorityClass(h), expected)
            self.assertFalse(tracked)
        finally:
            m.reconcile(tracked, [])
            m.proc.SetPriorityClass(h, original)

    @patch.object(m.apps.os, "cpu_count", return_value=16)
    def test_whole_computer_batch_detection_needs_two_hot_samples(self, _):
        born = "20261226064654.421588-480"
        parent = m.Row("cmd.exe", 1, 0, born, "")
        blender = m.Row("blender.exe", 11, 1, born, "blender.exe -b scene.blend")
        rows = {1: parent, 11: blender}
        app = m.apps.Applications()
        first = {1: m.apps.Sample("cmd.exe", parent.timestamp(), 0, 2**20),
                 11: m.apps.Sample("blender.exe", blender.timestamp(), 0, 4 * 2**20)}
        app.observe(0, first, {}, (999, set()))
        self.assertEqual(m.apps.batch_kind(blender), "后台渲染")
        self.assertEqual(app.choose(rows, [], {}, m.Load(95, 95, 2, 92), True), [])
        second = {1: first[1], 11: m.apps.Sample("blender.exe", blender.timestamp(), 50_000_000, 4 * 2**20)}
        app.observe(5, second, {}, (999, set()))
        self.assertEqual(app.choose(rows, [], {}, m.Load(95, 95, 2, 92), True), [])
        third = {1: first[1], 11: m.apps.Sample("blender.exe", blender.timestamp(), 100_000_000, 4 * 2**20)}
        app.observe(10, third, {}, (999, set()))
        self.assertEqual([(p.pid, gpu) for p, gpu in
                          app.choose(rows, [], {}, m.Load(95, 95, 2, 92), True)], [(11, False)])
        tracked = {(11, born): object()}
        self.assertFalse(app.choose(rows, [], tracked, HOT, False))
        for focus in [(0, set()), (11, set()), (1, {1}), (999, {11})]:
            app.observe(15, third, {}, focus)
            self.assertFalse(app.choose(rows, [], tracked, HOT, True))
        self.assertEqual(app.groups["blender.exe"]["内存MB"], 4)

    def test_background_only_classification(self):
        for program, args, expected in (
                ("ffmpeg", "-i src.mp4 out.webm", True), ("ffmpeg", "-i rtsp://server/in.mp4 out.mp4", False),
                ("ffmpeg", "-f gdigrab -i desktop out.mp4", False), ("ffmpeg", "-i pipe:0 out.mp4", False),
                ("blender", "-B 0 1", False), ("blender", "file.blend", False),
                ("blender", "--background file.blend", True), ("7z", "a output.7z in", True),
                ("7z", "l output.7z", False), ("cl", "/c x.cpp", True), ("dotnet", "run", False),
                ("python", "-m pytest", True), ("python", "app.py", False), ("dotnet", "build", True),
                ("node", r"node_modules\vite\bin\vite.js build", True), ("node", "app.js", False),
                ("GameViewer", "--auto-run", False), ("explorer", "-b", False),
                ("msedge", "--type=renderer", False), ("codex", "exec", False)):
            p = m.Row(program.lower()+".exe", 7, 0, "", program+".exe "+args)
            self.assertEqual(bool(m.apps.batch_kind(p)), expected, program+' '+args)
            if expected:
                self.assertTrue(m.apps.protects_job(p))

    def test_foreground_missing_identity_and_reuse(self):
        p = m.Row("blender.exe", 5, 4, "20261226064654.421588-480", "blender -b x.blend")
        item = m.apps.Sample(p.name, p.timestamp(), 1, 0)
        a = m.apps.Applications()
        a.observe(0, {5: item}, {5: 80}, (9, set()))
        self.assertFalse(a.choose({5:p}, [], {}, HOT, True))
        a.observe(5, {5: item}, {5: 80}, (9, set()))
        self.assertEqual(a.choose({5:p}, [], {}, HOT, True), [(p,True)])
        a.observe(10, {5: replace(item, born=p.timestamp()+m.timedelta(seconds=1))}, {5:80}, (9,set()))
        self.assertFalse(a.choose({5:p}, [], {}, HOT, True))
        self.assertFalse(a.cpu)
        a.observe(15, {}, {5: 80}, (9, set()))
        self.assertFalse(a.choose({5:p}, [], {}, HOT, True))
        a.observe(20, {5: item}, {5: 80}, (9, set()))
        self.assertFalse(a.choose({5:p,4:replace(p,pid=4,name="gameviewer.exe")}, [], {}, HOT, True))
        self.assertNotIn("x.blend", str(a.report({})))

    def test_extra_jobs_in_final_recheck(self):
        p = m.Row("handbrakecli.exe", 123, 0, "20261226064654.421588-480", "")
        with patch.object(m, "snapshot", return_value={123:p}), patch.object(m, "responsiveness",return_value="桌面无响应"), \
                patch.object(m.rescue, "remote_state", return_value="服务已停止"), patch.object(m, "Counters") as c:
            c.read.return_value = m.Load(99,99,.2,98)
            result, _ = m.final_reading(None, c, set())
            self.assertEqual(result.jobs, 1)

    def test_silent_mode_preserves_history_without_notifications(self):
        self.assertFalse(m.REMINDERS_ENABLED)
        risk = {"风险等级": "极危", "建议人工复核": False, "重启保护": "保持任务运行"}
        with patch.object(m.logging, "log"):
            notices = m.Notices()
            alert = notices.update(risk, HOT, "", 0, 1, 1, "time")
            self.assertEqual(notices.events[0][1], "极危")
        with patch.object(m, "get_hook") as read, patch.object(m, "post_wecom") as send:
            self.assertEqual(m.WeCom().update(risk, HOT, 0, "time"), "已关闭")
            read.assert_not_called()
            send.assert_not_called()
        with patch.object(m.gui, "Shell_NotifyIcon") as notify, patch.object(m.gui, "LoadIcon", return_value=1):
            tray = m.Tray.__new__(m.Tray)
            tray.hwnd, tray.added = 1, False
            tray.update("静默监控", alert)
            self.assertTrue(notify.called)
            for call in notify.call_args_list:
                self.assertFalse(call.args[1][2] & m.gui.NIF_INFO)

    @patch.object(m, "REMINDERS_ENABLED", True)
    def test_no_wecom_message_without_config(self):
        with patch.object(m, "get_hook", return_value=""), patch.object(m, "post_wecom") as post:
            wx = m.WeCom()
            self.assertEqual(wx.update({"风险等级": "极危"}, HOT, 0, "time"), "待配置")
            post.assert_not_called()

    def test_no_power_control_in_view(self):
        public = {n for n in dir(m.PanelData) if not n.startswith("_")}
        self.assertEqual(public, {"read_status"})

    def test_reading_loss_is_an_alert_not_authorization(self):
        with patch.object(m.logging, "log"):
            notices = m.Notices()
            risk = {"风险等级": "预警", "建议人工复核": False}
            for t in range(0, 30, 5):
                self.assertFalse(notices.update(risk, None, "失去读数", t, 0, 0, "time"))
            self.assertIn("监测异常", notices.update(risk, None, "失去读数", 30, 0, 0, "time"))
            self.assertFalse(notices.update(risk, None, "失去读数", 35, 0, 0, "time"))

    def test_review_is_not_a_restart(self):
        risk = m.Risk()
        danger = m.Load(98, 99, .6, 98)
        for t in range(0, 186, 5):
            result = risk.check(danger, True, t, 2, "桌面与 T3 均无响应", 1, "")
            self.assertFalse(result["建议人工复核"])
            self.assertFalse(result["自动重启"])
            expected = "极危" if t >= 180 else "危险" if t >= 15 else "预警"
            self.assertEqual(result["风险等级"], expected)
        review = risk.check(danger, True, 190, 0, "桌面与 T3 均无响应", 0, "")
        self.assertTrue(review["建议人工复核"])
        self.assertFalse(review["自动重启"])
        self.assertFalse(risk.check(danger, True, 195, 0, "未核实", 0, "")["建议人工复核"])
        self.assertFalse(risk.check(danger, True, 200, 0, "桌面与 T3 均无响应", None, "未知")["建议人工复核"])
        self.assertFalse(risk.check(danger, True, 235, 2, "桌面与 T3 均无响应", 0, "")["建议人工复核"])

    def test_no_review_for_busy_gpu_or_unverified_relief(self):
        for load, adjusted in [(HOT, 4), (m.Load(10, 10, .5, 98), 0)]:
            risk = m.Risk()
            for t in range(0, 250, 5):
                result = risk.check(load, True, t, adjusted, "桌面与 T3 均无响应", 0, "")
                self.assertFalse(result["建议人工复核"])
                self.assertFalse(result["自动重启"])

    def test_activity_is_separate_from_permission(self):
        activity = m.Activity()
        born = "20261226064654.421588-480"
        rows = {1: m.Row("chrome.exe", 1, 0, born,
                         "chrome --headless --remote-debugging-pipe --user-data-dir=playwright_chromiumdev_profile-z"),
                2: m.Row("chrome.exe", 2, 1, born, "chrome --type=gpu-process ", 0, 2**20),
                3: m.Row("msbuild.exe", 3, 0, born, "")}
        self.assertFalse(list(m.candidates(rows, set())))
        a = activity.update(rows, set(), {2: 60}, {}, 0, "start")
        self.assertEqual(a["其他作业进程数"], 1)
        self.assertIsNone(a["项目"][0]["CPU"])
        rows[2].ticks = 25_000_000
        b = activity.update(rows, set(), {2: 45}, {}, 5, "next")
        self.assertEqual(b["项目"][0]["GPU"], 45)
        self.assertEqual(b["项目"][0]["内存MB"], 1)
        self.assertGreater(b["项目"][0]["CPU"], 0)
        self.assertEqual(b["项目"][0]["可调实例"], 0)
        self.assertEqual(activity.update({}, set(), {}, {}, 10, "end")["测试活动"][0][-1], "已退出")

    def test_wecom_rejects_wrong_hosts_and_redirects(self):
        url = m.WX_PREFIX + "a"*36
        self.assertTrue(m.valid_hook(url))
        with patch.object(m.http.client, "HTTPSConnection") as conn:
            for invalid in [url.replace("https:", "http:"), url+"&other=1", url.replace(".com/", ".com.test/")]:
                self.assertFalse(m.post_wecom(invalid, "mock"))
            conn.assert_not_called()
            reply = conn.return_value.getresponse.return_value
            reply.status = 302
            self.assertFalse(m.post_wecom(url, "mock"))
            reply.status = 200
            reply.read.return_value = b'{"errcode":40014}'
            self.assertFalse(m.post_wecom(url, "mock"))
            reply.read.return_value = b'{"errcode":0}'
            self.assertTrue(m.post_wecom(url, "mock"))

    @patch.object(m, "REMINDERS_ENABLED", True)
    def test_notifications_rate_limits_and_severity(self):
        wx = m.WeCom()
        with patch.object(m, "get_hook", return_value="mock"), patch.object(m, "post_wecom", return_value=True) as send:
            for t, level, expected in [(0, "预警", 0), (5, "危险", 1), (10, "危险", 1),
                                       (25, "极危", 2), (30, "正常", 2), (640, "极危", 3)]:
                wx.update({"风险等级": level}, HOT, t, "time")
                if wx.worker:
                    wx.worker.join(1)
                self.assertEqual(send.call_count, expected)
            self.assertNotIn("项目名", send.call_args.args[1])
            self.assertNotIn("mock", send.call_args.args[1])

    def test_credentials_round_trip_without_real_key(self):
        url = m.WX_PREFIX + "b"*36
        with patch.object(m.win32cred, "CredWrite") as write, patch.object(m.win32cred, "CredRead") as read:
            m.save_hook(url)
            read.return_value = write.call_args.args[0]
            self.assertEqual(m.get_hook(), url)
            with self.assertRaises(ValueError):
                m.save_hook("https://example.org/")
            self.assertEqual(write.call_count, 1)

    def test_thresholds_and_recovery(self):
        for field, value in dict(cpu=85, gpu=90, free=3, commit=85).items():
            with self.subTest(field=field):
                policy = m.Policy()
                high = replace(NORMAL, **{field: value})
                for t in (0, 5, 10):
                    self.assertFalse(policy.update(high, t))
                self.assertTrue(policy.update(high, 15))
                for t in range(20, 80, 5):
                    self.assertTrue(policy.update(NORMAL, t))
                self.assertFalse(policy.update(NORMAL, 80))

    def test_short_spikes_gaps_and_hysteresis(self):
        policy = m.Policy()
        for t, load in [(0, HOT), (5, HOT), (10, NORMAL), (15, HOT), (30, HOT), (35, HOT), (40, HOT)]:
            self.assertFalse(policy.update(load, t))
        self.assertTrue(policy.update(HOT, 45))
        for t in range(50, 135, 5):
            self.assertTrue(policy.update(replace(NORMAL, gpu=80), t))
        for t in range(135, 210, 5):
            self.assertTrue(policy.update(replace(NORMAL, gpu=None), t))

    def test_all_verified_headless_renderers_without_agent(self):
        born = "20261226064654.421588-480"
        rows = {n: m.Row(name + ".exe", n, n - 1, born, "") for n, name in enumerate(
            ["t3 code (beta)", "codex", "pwsh", "python", "node", "chrome", "chrome"], 1)}
        rows[5].cmd = r"playwright\driver\node.exe run-driver"
        rows[6].cmd = "chrome --headless --remote-debugging-pipe --user-data-dir=playwright_chromiumdev_profile-x"
        rows[7].cmd = "chrome --type=gpu-process "
        rows[8] = m.Row("chrome.exe", 8, 6, born, "chrome --type=renderer ")
        rows[9] = m.Row("chrome.exe", 9, 6, born, "chrome --type=utility ")
        rows[10] = m.Row("chrome.exe", 10, 1, born, "chrome --type=gpu-process ")
        selected = {(2, born)}
        self.assertEqual([(r.pid, gpu) for r, gpu in m.candidates(rows, selected)], [(7, True), (8, False)])
        # 来源标记只用于展示名称，已核实的 Playwright 链都可自动降载。
        for excluded in [set(), {(2, "其他启动时间")}]:
            self.assertEqual([(r.pid, gpu) for r, gpu in m.candidates(rows, excluded)],
                             [(7, True), (8, False)])
        rows[4].cmd = r"python Temp\example-project\test.py"
        with patch.object(m, "local_groups", return_value=(("/example-project/", "样例项目"),)):
            self.assertEqual(m.browser_jobs(rows, set())[6], ("样例项目", True))
        self.assertEqual(len(list(m.candidates(rows, set()))), 2)
        standalone = {k: v for k, v in rows.items() if k >= 5}
        self.assertEqual(len(list(m.candidates(standalone, set()))), 2)
        for number, change in [(6, dict(cmd="chrome")), (5, dict(cmd="node server.js")),
                               (5, dict(name="explorer.exe")), (5, dict(born="20261226064655.000000-480"))]:
            self.assertFalse(list(m.candidates({**rows, number: replace(rows[number], **change)}, selected)))

    def test_restore_real_handle(self):
        wmi = m.win32com.client.GetObject(r"winmgmts:\\.\root\cimv2")
        row = m.snapshot(wmi)[os.getpid()]
        h = m.win32api.GetCurrentProcess()
        initial = m.proc.GetPriorityClass(h), m.gpu_priority(h)
        tracked = {}
        try:
            m.reconcile(tracked, [(row, True)])
            self.assertEqual(m.proc.GetPriorityClass(h), m.CPU_LOW)
            self.assertEqual(m.gpu_priority(h), m.GPU_LOW)
            m.reconcile(tracked, [(row, True)])
        finally:
            m.reconcile(tracked, [])
        self.assertEqual((m.proc.GetPriorityClass(h), m.gpu_priority(h)), initial)
        self.assertFalse(tracked)

    def test_preexisting_and_external_priority_changes(self):
        wmi = m.win32com.client.GetObject(r"winmgmts:\\.\root\cimv2")
        row = m.snapshot(wmi)[os.getpid()]
        h = m.win32api.GetCurrentProcess()
        original = m.proc.GetPriorityClass(h)
        tracked = {}
        try:
            m.proc.SetPriorityClass(h, m.CPU_LOW)
            m.reconcile(tracked, [(row, False)])
            m.reconcile(tracked, [])
            self.assertEqual(m.proc.GetPriorityClass(h), m.CPU_LOW)
            m.proc.SetPriorityClass(h, m.proc.NORMAL_PRIORITY_CLASS)
            m.reconcile(tracked, [(row, False)])
            m.proc.SetPriorityClass(h, m.proc.IDLE_PRIORITY_CLASS)
            m.reconcile(tracked, [])
            self.assertEqual(m.proc.GetPriorityClass(h), m.proc.IDLE_PRIORITY_CLASS)
        finally:
            m.proc.SetPriorityClass(h, original)



class RescueTests(unittest.TestCase):
    """强制替换所有真实副作用，包含服务恢复、注册表保存、系统重启和外部程序。"""

    def setUp(self):
        self.r = m.rescue
        for name, value in [("recover_uu", "已请求启动服务"), ("enabled", True), ("cooldown", False),
                            ("remember", None), ("task_guard", ""), ("request_restart", "模拟成功")]:
            p = patch.object(self.r, name, return_value=value)
            setattr(self, name, p.start())
            self.addCleanup(p.stop)
        for name in ("Popen", "run"):
            p = patch.object(m.subprocess, name, side_effect=AssertionError("禁止启动外部程序"))
            p.start()
            self.addCleanup(p.stop)
        self.aid = self.r.Rescue()
        self.sample = self.r.Reading(True, True, True, 0, "服务已停止", True)
        self.final = self.sample
        self.stopping = False

    def step(self, t, **changes):
        with patch.object(self.r.time, "monotonic", return_value=t):
            return self.aid.update(t, replace(self.sample, **changes), active=True, pressure=True,
                                   rows={}, check=lambda: (self.final, {}), stop=lambda: self.stopping)

    def advance(self, until, **changes):
        for t in range(0, until+1, 5):
            state = self.step(t, **changes)
        return state

    def test_long_emergency_only_once(self):
        state = self.advance(360)
        self.recover_uu.assert_called_once()
        self.assertEqual(state["重启倒计时"], 60)
        self.request_restart.assert_not_called()
        for t in range(365, 900, 5):
            self.step(t)
        self.request_restart.assert_called_once()

    def test_only_monitor_when_condition_missing(self):
        for case in [dict(complete=False), dict(severe=False), dict(stalled=False),
                     dict(jobs=None), dict(jobs=1), dict(uu="服务运行中"), dict(uu="未核实"),
                     dict(adjusted=False)]:
            self.aid = self.r.Rescue()
            self.assertIsNone(self.advance(450, **case)["重启倒计时"])
        self.request_restart.assert_not_called()

    def test_abort_before_countdown_expires(self):
        for case in (dict(jobs=1), dict(uu="服务运行中"), dict(stalled=False), dict(severe=False),
                     dict(complete=False)):
            self.aid = self.r.Rescue()
            self.advance(415)
            self.assertIsNone(self.step(420, **case)["重启倒计时"])
        self.aid = self.r.Rescue()
        self.advance(415)
        self.assertIsNone(self.step(430)["重启倒计时"])
        self.request_restart.assert_not_called()

    def test_final_safety_checks(self):
        for signal in ("busy", "disabled", "cooldown", "unverified", "stop", "uu", "noRepair"):
            self.aid = self.r.Rescue()
            self.enabled.return_value = signal != "disabled"
            self.cooldown.return_value = signal == "cooldown"
            self.task_guard.return_value = "未核实" if signal == "unverified" else ""
            self.recover_uu.return_value = "恢复未确认" if signal == "noRepair" else "已请求启动服务"
            self.stopping = signal == "stop"
            self.final = replace(self.sample, jobs=int(signal=="busy"),
                                 uu="服务运行中" if signal=="uu" else "服务已停止")
            self.advance(440)
        self.request_restart.assert_not_called()

    def test_uu_not_touched_when_healthy(self):
        self.advance(90, uu="服务运行中")
        self.recover_uu.assert_not_called()
        self.assertTrue(self.aid.limited_after)

    def test_temporary_cpu_limit_and_restore(self):
        w = m.win32com.client.GetObject(r"winmgmts:\\.\root\cimv2")
        row = m.snapshot(w)[os.getpid()]
        item = m.Adjustment(row, False)
        mask = m.proc.GetProcessAffinityMask(item.handle)
        try:
            item.limit(True)
            if mask[0] == mask[1] and mask[0].bit_count() >= 4:
                self.assertLess(m.proc.GetProcessAffinityMask(item.handle)[0].bit_count(), mask[0].bit_count())
            item.restore()
            self.assertEqual(m.proc.GetProcessAffinityMask(item.handle), mask)
        finally:
            m.proc.SetProcessAffinityMask(item.handle, mask[0])
            item.handle.Close()


class RequestSafetyTests(unittest.TestCase):
    def test_missing_permission_prevents_request(self):
        with patch.object(m.rescue, "setting", side_effect=lambda k, default: default), \
                patch.object(m.rescue, "remember") as save, patch.object(m.subprocess, "run") as run:
            self.assertFalse(m.rescue.enabled())
            self.assertEqual(m.rescue.request_restart(), "已拦截")
            save.assert_not_called()
            run.assert_not_called()

    def test_secondary_task_checks(self):
        r = m.rescue
        rows = {1: m.Row("explorer.exe", 1, 0, "", "")}
        samples = [(1, os.getpid(), "pythonw.exe", None), (1, 1, "explorer.exe", None)]
        with patch.object(r.win32ts, "ProcessIdToSessionId", return_value=1), \
                patch.object(r.win32ts, "WTSEnumerateSessions", return_value=[{"SessionId": 1}]) as sessions, \
                patch.object(r.win32ts, "WTSEnumerateProcesses", return_value=samples), \
                patch.object(r.win32api, "GetTickCount", return_value=500000), \
                patch.object(r.win32api, "GetLastInputInfo", return_value=100000) as last, \
                patch.object(r.gui, "EnumWindows") as windows, \
                patch.object(r.gui, "IsWindowVisible", return_value=True), \
                patch.object(r.proc, "GetWindowThreadProcessId", return_value=(0, 21)):
            self.assertEqual(r.task_guard(rows), "")
            for exe in ("codex.exe", "chrome-headless-shell.exe", "pythonw.exe", "winword.exe"):
                samples.append((1, 11, exe, None))
                self.assertTrue(r.task_guard(rows))
                samples.pop()
            windows.side_effect = lambda visit, _: visit(5, None)
            self.assertEqual(r.task_guard(rows), "有窗口未确认保存")
            last.return_value = 499990
            self.assertEqual(r.task_guard(rows), "最近有键鼠操作")
            sessions.return_value = [{"SessionId": 1}, {"SessionId": 2}]
            self.assertEqual(r.task_guard(rows), "有其他登录会话")
            sessions.side_effect = OSError
            self.assertEqual(r.task_guard(rows), "无法核实任务")

    def test_windows_command_is_not_forced(self):
        store = {"Enabled": 1}
        def mock_setting(k, default):
            return store.get(k, default)
        with patch.object(m.rescue, "setting", side_effect=mock_setting), \
                patch.object(m.rescue, "remember", side_effect=lambda k,v: store.update({k:v})), \
                patch.object(m.subprocess, "run") as run:
            run.return_value.returncode = 0
            self.assertEqual(m.rescue.request_restart(), "已申请正常重启")
            self.assertEqual(run.call_args.args[0][1:], ["/r", "/t", "0"])
            self.assertEqual(m.rescue.request_restart(), "已拦截")
            run.assert_called_once()

    def test_disk_or_registry_failure_blocks_power_request(self):
        with patch.object(m.rescue, "enabled", return_value=True), \
                patch.object(m.rescue, "cooldown", return_value=False), \
                patch.object(m.rescue, "remember", side_effect=OSError), \
                patch.object(m.subprocess, "run") as run:
            m.rescue.request_restart()
            run.assert_not_called()

    def test_uu_uses_only_missing_installed_client(self):
        config = (16,2,1, r'"F:\Example\GameViewerService.exe" --service')
        def service(access, fn):
            if access == m.rescue.scm.SERVICE_QUERY_CONFIG:
                return config
            raise AssertionError("禁止触碰服务")
        with patch.object(m.rescue, "_service", side_effect=service), \
                patch.object(m.rescue, "remote_state", return_value="远控进程缺失"), \
                patch.object(m.rescue.Path, "is_file", return_value=True), \
                patch.object(m.subprocess, "Popen") as launch:
            m.rescue.recover_uu({1: m.Row("gameviewer.exe",1,0,"","")})
            launch.assert_not_called()
            m.rescue.recover_uu({})
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0][1:], ["--auto-run"])


if __name__ == "__main__":
    unittest.main()
