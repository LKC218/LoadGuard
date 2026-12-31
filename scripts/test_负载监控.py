"""只使用合成指标和测试进程自身，不给电脑施加真实负载。"""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import struct
import sys
import unittest
from contextlib import ExitStack
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))  # 与项目规范的 python -I 兼容
import 负载监控 as m
import 排队运行 as queue


NORMAL = m.Load(25, 25, 12, 60)
HOT = replace(NORMAL, gpu=96)


class MonitorTests(unittest.TestCase):
    def test_desktop_sample_delta_and_skipped_response(self):
        def reading(i, pid=42):
            return dict(更新时间=str(i), 监控进程=pid, 采样记录=[[n, 30, 25, 8, 70] for n in range(i, i + 180)])

        with TemporaryDirectory() as folder, patch.object(m, "STATUS", Path(folder) / "status.json"):
            def publish(i):
                m.STATUS.write_text(json.dumps(reading(i)), encoding="utf-8")
                os.utime(m.STATUS, (1000+i, 1000+i))

            api = m.PanelData()
            publish(0)
            self.assertEqual(api.read_status(), reading(0))
            self.assertIsNone(api.read_status(["0", 42]))
            publish(1)
            one = api.read_status(["0", 42])
            self.assertEqual(one["沿用样本数"], 179)
            self.assertEqual(one["采样记录"], reading(1)["采样记录"][-1:])
            publish(13)
            missed = api.read_status(["1", 42])
            self.assertEqual(missed["沿用样本数"], 168)
            self.assertEqual(missed["采样记录"], reading(13)["采样记录"][-12:])
            # 模拟桥接超时。客户端仍持有上一版，不能误判为最新或漏掉中间读数。
            self.assertEqual(api.read_status(["1", 42]), reading(13))
            self.assertEqual(api.read_status(["13", 99]), reading(13))
            self.assertEqual(api.read_status(), reading(13))
            publish(200)
            self.assertEqual(api.read_status(["13", 42]), reading(200))
            self.assertEqual(m.panel_delta(reading(0), reading(1, 99)), reading(1, 99))
            corrected = reading(1)
            corrected["采样记录"][20][1] = 95
            self.assertEqual(m.panel_delta(reading(0), corrected), corrected)

    def test_process_scan_consumes_short_batches_and_rechecks_each_snapshot(self):
        wmi = Mock()
        enum = wmi.ExecQuery.return_value._NewEnum.return_value._oleobj_
        proc = Mock(Name="Python.EXE", ProcessId=7, ParentProcessId=1, CreationDate="one",
                    CommandLine=None, KernelModeTime="200", UserModeTime="11", WorkingSetSize="4096")
        reused = Mock(Name="Node.exe", ProcessId=7, ParentProcessId=3, CreationDate="two",
                      CommandLine="node test.js", KernelModeTime=None, UserModeTime="7", WorkingSetSize=None)
        enum.Next.side_effect = [(Mock(CreationDate=None, Name="cmd.exe", KernelModeTime=0,
                                       UserModeTime=0, WorkingSetSize=0),), (proc,), (), (reused,), ()]
        with patch.object(m.win32com.client.dynamic, "DumbDispatch", side_effect=lambda obj: obj):
            self.assertEqual(m.snapshot(wmi), {7: m.Row("python.exe", 7, 1, "one", "", 211, 4096)})
            self.assertEqual(m.snapshot(wmi), {7: m.Row("node.exe", 7, 3, "two", "node test.js", 7, 0)})
        self.assertEqual(wmi.ExecQuery.call_count, 2)
        self.assertEqual(list(m.process_records([proc])), [proc])

    def test_incomplete_scan_is_not_used(self):
        result = Mock()
        result._NewEnum.return_value._oleobj_.Next.side_effect = [(object(),), OSError("中途失败")]
        with patch.object(m.win32com.client.dynamic, "DumbDispatch"), self.assertRaises(OSError):
            list(m.process_records(result))

    @unittest.skipUnless(struct.calcsize("P") == 8, "32 位监控使用 WMI")
    def test_native_process_identity_matches_wmi(self):
        pid = os.getpid()
        wmi = m.win32com.client.GetObject(r"winmgmts:\\.\root\cimv2")
        reference = m.snapshot(wmi)[pid]
        scan = m.process_scan
        command = scan._command

        # 只核验测试进程自身的命令行。
        def own_command(current, created, buffer):
            return command(current, created, buffer) if current == pid else ""

        with patch.object(scan, "_command", side_effect=own_command), \
                patch.object(m, "snapshot", side_effect=AssertionError("意外回退")):
            actual = m.sample_processes(wmi)[pid]
        self.assertEqual((actual.name, actual.parent, actual.timestamp()),
                         (reference.name, reference.parent, reference.timestamp()))
        self.assertTrue(actual.cmd == reference.cmd)
        self.assertGreaterEqual(actual.ticks, reference.ticks)
        self.assertGreater(actual.ram, 0)
        with self.assertRaises(OSError):
            command(pid, 0, m.ct.create_string_buffer(1024))

    def test_native_invalid_offsets_and_strings_rejected(self):
        scan = m.process_scan
        size = m.ct.sizeof(scan._Process)
        buffer = m.ct.create_string_buffer(size + 32)
        item = scan._Process.from_buffer(buffer)
        item.pid, item.session, item.created = 1, m.SESSION, 1
        item.image.length = item.image.capacity = 4
        item.image.address = m.ct.addressof(buffer) + size
        buffer[size:size+4] = "应用".encode("utf-16-le")
        self.assertEqual([n for n, _ in scan._entries(buffer, len(buffer), m.SESSION)], ["应用"])
        self.assertEqual(list(scan._entries(buffer, len(buffer), m.SESSION + 1)), [])
        for offset in (1, size + 1, len(buffer) + 8):
            item.next = offset
            with self.assertRaises(ValueError):
                list(scan._entries(buffer, len(buffer), m.SESSION))
        item.next = 0
        with self.assertRaises(ValueError):
            list(scan._entries(buffer, size + 2, m.SESSION))

    def test_native_scan_failures_retry_whole_query_and_do_not_cache(self):
        wmi = Mock()
        first = {1: m.Row("cmd.exe", 1, 0, "a", "")}
        second = {2: m.Row("node.exe", 2, 0, "b", "")}
        with patch.object(m.process_scan, "read", side_effect=[OSError(), ValueError(), first]) as read, \
                patch.object(m, "snapshot", side_effect=[second, RuntimeError("WMI 异常")]) as fallback:
            self.assertEqual(m.sample_processes(wmi), second)
            with self.assertRaises(RuntimeError):
                m.sample_processes(wmi)
            self.assertEqual(m.sample_processes(wmi), first)
            self.assertEqual(read.call_count, 3)
            self.assertEqual(fallback.call_count, 2)

    def test_version_file_and_runtime_version_use_semver(self):
        version = (m.ROOT / "VERSION").read_text(encoding="utf-8-sig").strip()
        self.assertRegex(version, r"^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?$")
        self.assertEqual(m.APP_VERSION, version)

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
        compiler = m.Row("cl.exe", 11, 1, born, "cl.exe /c sample.cpp")
        rows = {1: parent, 11: compiler}
        app = m.apps.Applications()
        first = {1: m.apps.Sample("cmd.exe", parent.timestamp(), 0, 2**20),
                 11: m.apps.Sample("cl.exe", compiler.timestamp(), 0, 4 * 2**20)}
        app.observe(0, first, {}, (999, set()))
        self.assertEqual(m.apps.batch_kind(compiler), "编译构建")
        self.assertEqual(app.choose(rows, [], {}, m.Load(95, 95, 2, 92), True), [])
        second = {1: first[1], 11: m.apps.Sample("cl.exe", compiler.timestamp(), 50_000_000, 4 * 2**20)}
        app.observe(5, second, {}, (999, set()))
        self.assertEqual(app.choose(rows, [], {}, m.Load(95, 95, 2, 92), True), [])
        third = {1: first[1], 11: m.apps.Sample("cl.exe", compiler.timestamp(), 100_000_000, 4 * 2**20)}
        app.observe(10, third, {}, (999, set()))
        self.assertEqual([(p.pid, gpu) for p, gpu in
                          app.choose(rows, [], {}, m.Load(95, 95, 2, 92), True)], [(11, False)])
        tracked = {(11, born): object()}
        self.assertFalse(app.choose(rows, [], tracked, HOT, False))
        for focus in [(0, set()), (11, set()), (1, {1}), (999, {11})]:
            app.observe(15, third, {}, focus)
            self.assertFalse(app.choose(rows, [], tracked, HOT, True))
        self.assertEqual(app.groups["cl.exe"]["内存MB"], 4)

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
        p = m.Row("cl.exe", 5, 4, "20261226064654.421588-480", "cl /c x.cpp")
        item = m.apps.Sample(p.name, p.timestamp(), 1, 0)
        a = m.apps.Applications()
        a.observe(0, {5: item}, {5: 80}, (9, set()))
        self.assertFalse(a.choose({5:p}, [], {}, HOT, True))
        a.observe(5, {5: item}, {5: 80}, (9, set()))
        self.assertEqual(a.choose({5:p}, [], {(5,p.born):object()}, HOT, True), [(p,False)])
        a.observe(10, {5: replace(item, born=p.timestamp()+m.timedelta(seconds=1))}, {5:80}, (9,set()))
        self.assertFalse(a.choose({5:p}, [], {(5,p.born):object()}, HOT, True))
        self.assertFalse(a.cpu)
        a.observe(15, {}, {5: 80}, (9, set()))
        self.assertFalse(a.choose({5:p}, [], {(5,p.born):object()}, HOT, True))
        a.observe(20, {5: item}, {5: 80}, (9, set()))
        self.assertFalse(a.choose({5:p,4:replace(p,pid=4,name="gameviewer.exe")}, [], {(5,p.born):object()}, HOT, True))
        self.assertNotIn("x.cpp", str(a.report({})))

    def test_extra_jobs_in_final_recheck(self):
        p = m.Row("handbrakecli.exe", 123, 0, "20261226064654.421588-480", "")
        with patch.object(m.process_scan, "read", side_effect=AssertionError("最终复核须独立查询 WMI")), \
                patch.object(m, "snapshot", return_value={123:p}) as query, \
                patch.object(m, "responsiveness",return_value="桌面无响应"), \
                patch.object(m.rescue, "remote_state", return_value="服务已停止"), patch.object(m, "Counters") as c:
            c.read.return_value = m.Load(99,99,.2,98)
            result, _ = m.final_reading(None, c, set())
            query.assert_called_once_with(None)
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
        with patch.object(m.gui, "Shell_NotifyIcon") as notify, patch.object(m.gui, "LoadImage", return_value=1):
            tray = m.Tray.__new__(m.Tray)
            tray.hwnd, tray.added, tray.icons = 1, False, {}
            tray.update("静默监控", alert, "danger")
            self.assertTrue(notify.called)
            for call in notify.call_args_list:
                self.assertFalse(call.args[1][2] & m.gui.NIF_INFO)

    def test_icon_state_prioritizes_errors_and_actual_throttling(self):
        self.assertEqual(m.icon_state("预警", "", True, False), "loadguard")
        self.assertEqual(m.icon_state("正常", "", True, True), "relief")
        self.assertEqual(m.icon_state("正常", "", False, False), "paused")
        for level in ("危险", "极危"):
            self.assertEqual(m.icon_state(level, "", False, True), "danger")
        self.assertEqual(m.icon_state("正常", "采样失败", True, False), "danger")

    def test_tray_reuses_and_releases_loaded_handles(self):
        tray = m.Tray.__new__(m.Tray)
        tray.hwnd, tray.added, tray.icons = 1, False, {}
        with patch.object(m.gui, "LoadImage", side_effect=[21, 35]) as load, \
                patch.object(m.gui, "DestroyIcon") as destroy, patch.object(m.gui, "DestroyWindow"):
            self.assertEqual(tray._icon("loadguard"), 21)
            self.assertEqual(tray._icon("danger"), 35)
            self.assertEqual(tray._icon("loadguard"), 21)
            self.assertEqual(load.call_count, 2)
            tray.close()
            self.assertEqual([c.args[0] for c in destroy.call_args_list], [21, 35])
            self.assertFalse(tray.icons)

    def test_icon_files_have_native_tray_and_desktop_sizes(self):
        for name in ("loadguard", "danger", "relief", "paused"):
            data = (m.BRAND / (name + ".ico")).read_bytes()
            reserved, kind, count = struct.unpack_from("<HHH", data)
            self.assertEqual((reserved, kind), (0, 1))
            sizes = set()
            for i in range(count):
                width, height, length, start = struct.unpack_from("<BB6xII", data, 6 + i * 16)
                self.assertEqual(width, height)
                self.assertGreater(length, 0)
                self.assertLessEqual(start + length, len(data))
                sizes.add(width or 256)
            self.assertTrue({16, 20, 24, 28, 32, 40, 48, 64} <= sizes)
            if name == "loadguard":
                self.assertTrue({96, 128, 256} <= sizes)

    def test_desktop_embeds_offline_brand_graphics(self):
        html = m.panel_html()
        self.assertIn(m.PANEL_TITLE, html)
        self.assertIn('data-mode="desktop"', html)
        self.assertIn('id="logo" src="data:image/svg+xml;base64,', html)
        self.assertIn('rel="icon" href="data:image/svg+xml;base64,', html)
        self.assertNotIn('="brand/', html)

    def test_glass_style_is_available_offline(self):
        css = (m.PANEL.parent / "glass.css").read_text(encoding="utf-8")
        html = m.panel_html()
        self.assertIn(css, html)
        self.assertNotIn('href="glass.css"', html)
        self.assertIn('href="glass.css"', m.PANEL.read_text(encoding="utf-8"))
        self.assertNotIn("url(", css)

    def test_panel_hints_are_available_offline(self):
        html = m.panel_html()
        self.assertIn(m.PANEL.with_name("hints.js").read_text(encoding="utf-8"), html)
        self.assertNotIn('src="hints.js"', html)
        self.assertIn('src="hints.js"', m.PANEL.read_text(encoding="utf-8"))
        self.assertNotIn(' title="', html)

    def test_session_studio_is_packaged_only_in_desktop_panel(self):
        html = m.panel_html()
        self.assertNotIn("<!-- desktop-studio -->", html)
        self.assertIn('<button>工作室</button>', html)
        for name in ("studio.css", "studio-hands.js", "studio-themes.js", "studio-workbenches.js",
                     "studio-art.js", "studio-match.js", "studio-layout.js", "studio.js"):
            source = m.PANEL.with_name(name).read_text(encoding="utf-8")
            self.assertIn(source, html)
            self.assertNotIn(source, m.PANEL.read_text(encoding="utf-8"))
            self.assertNotIn("Studio-Preview", source)
            self.assertNotIn("https://", source)

    def test_studio_layout_is_local_and_only_saves_valid_controls(self):
        with TemporaryDirectory() as tmp, patch.object(m, "ROOT", Path(tmp)):
            api = m.DesktopPanel(None)
            self.assertIsNone(m.read_studio_layout())
            normal = dict(mode="fixed", columns=8, zoom=40, labels="mini")
            saved = dict(normal=normal, immersive=dict(normal, mode="fit", zoom=150))
            self.assertTrue(api.save_studio_layout(saved))
            self.assertEqual(m.read_studio_layout(), saved)
            for extra in (dict(columns=9), dict(zoom=0), dict(zoom=True), dict(title="会话"),
                          dict(labels="other"), dict(mode="</script>")):
                self.assertFalse(api.save_studio_layout(dict(saved, normal=dict(normal, **extra))))
            self.assertEqual(m.read_studio_layout(), saved)
            self.assertTrue(api.save_studio_layout(False))
            self.assertIs(m.read_studio_layout(), False)
            (Path(tmp)/".local"/"studio-layout.json").write_text("{", encoding="utf-8")
            self.assertIsNone(m.read_studio_layout())

    def test_studio_motion_defaults_to_continuous_and_only_saves_modes(self):
        with TemporaryDirectory() as tmp, patch.object(m, "ROOT", Path(tmp)):
            api = m.DesktopPanel(None)
            self.assertEqual(m.read_studio_motion(), "continuous")
            for mode in ("continuous", "auto", "smooth", "paused"):
                self.assertTrue(api.save_studio_motion(mode))
                self.assertEqual(m.read_studio_motion(), mode)
            for value in (None, True, {}, [], "</script>", "other"):
                self.assertFalse(api.save_studio_motion(value))
            self.assertEqual(m.read_studio_motion(), "paused")
            self.assertIn('const savedStudioMotion="paused";', m.panel_html())
            self.assertIsNone(m.read_studio_layout())
            for invalid in ("{", '"</script>"', "[]"):
                (Path(tmp)/".local"/"studio-motion.json").write_text(invalid, encoding="utf-8")
                self.assertEqual(m.read_studio_motion(), "continuous")

    def test_panel_renderer_requires_explicit_local_software_choice(self):
        with TemporaryDirectory() as folder, patch.dict(os.environ), \
                patch.object(m, "PANEL_PREFERENCES", Path(folder) / "panel.json"):
            os.environ.pop(m.WEBVIEW_ARGUMENTS, None)
            self.assertEqual(m.panel_renderer(), "default")
            for source in ("{", "[]", '{"renderer":"other"}', '{"renderer":"software --extra"}'):
                m.PANEL_PREFERENCES.write_text(source, encoding="utf-8")
                self.assertEqual(m.panel_renderer(), "default")
            m.PANEL_PREFERENCES.write_text('{"renderer":"software"}', encoding="utf-8-sig")
            self.assertEqual(m.panel_renderer(), "software")
            os.environ[m.WEBVIEW_ARGUMENTS] = "--existing"
            with m.panel_rendering(Mock()):
                self.assertEqual(m.panel_renderer(), "external")
            self.assertEqual(os.environ[m.WEBVIEW_ARGUMENTS], "--existing")

    def test_software_renderer_only_applies_during_panel_startup(self):
        from webview.event import Event

        with patch.dict(os.environ), patch.object(m, "panel_renderer", return_value="software"):
            os.environ.pop(m.WEBVIEW_ARGUMENTS, None)
            window = Mock()
            window.events.before_show = Event(window, True)
            with m.panel_rendering(window):
                self.assertEqual(os.environ[m.WEBVIEW_ARGUMENTS], "--disable-gpu")
                observed = []
                window.events.before_show += lambda: observed.append(os.environ.get(m.WEBVIEW_ARGUMENTS))
                window.events.before_show.set()
                self.assertEqual(observed, [None])
            self.assertNotIn(m.WEBVIEW_ARGUMENTS, os.environ)
            with self.assertRaisesRegex(RuntimeError, "启动失败"):
                with m.panel_rendering(window):
                    raise RuntimeError("启动失败")
            self.assertNotIn(m.WEBVIEW_ARGUMENTS, os.environ)

    def test_panel_lookup_skips_shell_tab_proxies(self):
        classes = {1: "Windows.Internal.Shell.TabProxyWindow",
                   2: "Windows.Internal.Shell.TabProxyWindow",
                   3: "WindowsForms10.Window.8.app.0.aec740_r29_ad1"}
        with patch.object(m.gui, "FindWindow", return_value=1), \
                patch.object(m.gui, "FindWindowEx", side_effect=[2, 0, 2, 3]), \
                patch.object(m.gui, "GetClassName", side_effect=classes.__getitem__):
            self.assertEqual(m.find_panel(), 0)
            self.assertEqual(m.find_panel(), 3)

    def test_dashboard_already_visible_keeps_window_size(self):
        with patch.object(m, "find_panel", return_value=42), \
                patch.object(m.gui, "IsIconic", return_value=False), \
                patch.object(m.gui, "ShowWindow") as show, \
                patch.object(m.gui, "SetForegroundWindow") as focus:
            m.show_panel()
            show.assert_not_called()
            focus.assert_called_once_with(42)

    def test_panel_reopens_in_previous_window_state(self):
        for flags, expected in [(0, m.con.SW_RESTORE), (m.con.WPF_RESTORETOMAXIMIZED, m.con.SW_SHOWMAXIMIZED)]:
            with self.subTest(flags=flags), patch.object(m.gui, "IsIconic", return_value=True), \
                    patch.object(m.gui, "GetWindowPlacement", return_value=(flags, 2, None, None, None)), \
                    patch.object(m.gui, "ShowWindow") as show, patch.object(m.gui, "SetForegroundWindow"):
                m.activate_panel(42)
                show.assert_called_once_with(42, expected)

    def test_only_realign_displaced_webview_after_restore(self):
        form = Mock(IsDisposed=False, Disposing=False)
        form.webview.IsDisposed = False
        form.Handle.ToInt64.return_value = 41
        form.webview.Handle.ToInt64.return_value = 42
        with patch.object(m.gui, "IsIconic", side_effect=[True, False, False]), \
                patch.object(m.gui, "ClientToScreen", side_effect=[(275, 164), (275, 164),
                                                                  (275, 164), (32550, 32328)]), \
                patch.object(m.gui, "SetWindowPos") as move:
            m.align_panel(form)
            m.align_panel(form)
            move.assert_not_called()
            m.align_panel(form)
            move.assert_called_once_with(42, 0, 0, 0, 0, 0,
                                         m.con.SWP_NOSIZE | m.con.SWP_NOZORDER | m.con.SWP_NOACTIVATE)

    @patch.object(m, "REMINDERS_ENABLED", True)
    def test_no_wecom_message_without_config(self):
        with patch.object(m, "get_hook", return_value=""), patch.object(m, "post_wecom") as post:
            wx = m.WeCom()
            self.assertEqual(wx.update({"风险等级": "极危"}, HOT, 0, "time"), "待配置")
            post.assert_not_called()

    def test_no_power_control_in_view(self):
        public = {n for n in dir(m.PanelData) if not n.startswith("_")}
        self.assertEqual(public, {"read_status", "save_schedule"})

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




class DisplayEventTests(unittest.TestCase):
    def setUp(self):
        self.g = m.gpu_events
        with patch.object(self.g.threading.Thread, "start"):
            self.watch = self.g.Watcher()
        self.now = self.watch.started
        self.watch.started -= 60
        self.watch.results.put(("System", self.now, []))

    def test_select_only_windows_display_reports(self):
        xml = """<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event"><System>
        <Provider Name="Windows Error Reporting"/><EventID>1001</EventID><Channel>Application</Channel>
        <TimeCreated SystemTime="2026-12-29T03:56:48.1234567Z"/><EventRecordID>31</EventRecordID></System>
        <EventData><Data Name="EventName">LiveKernelEvent</Data><Data Name="P1">141</Data>
        <Data Name="ReportId">{ABC}</Data><Data Name="AttachedFiles">private.dmp</Data></EventData></Event>"""
        at, code, report = self.g.parse(xml)
        self.assertEqual((code, report), ("141","abc"))
        self.assertAlmostEqual(at, m.datetime(2026,12,29,3,56,48,123456,tzinfo=m.timezone.utc).timestamp())
        self.assertEqual(self.g.parse(xml.replace("141","117"))[1], "117")
        for old,new in [("141","a1000001"),("141","a2000002"),("141","144"),
                        ("LiveKernelEvent","APPCRASH"),("Windows Error Reporting","Other"),("1001","4101")]:
            self.assertIsNone(self.g.parse(xml.replace(old,new)))
        display = xml.replace("Application","System").replace("Windows Error Reporting","Display").replace("1001","4101")
        self.assertEqual(self.g.parse(display)[1], "4101")
        self.assertNotIn("private", str(self.g.parse(display)))

    def test_replay_no_popup_then_one_new_incident(self):
        old = [(self.now-120+i,"141","old") for i in range(4)]
        self.watch.results.put(("Application", self.now, old))
        self.assertEqual(self.watch.poll(), 0)
        self.assertFalse(self.watch.notification(""))
        self.assertEqual(self.watch.status([])["显卡超时次数"], 1)
        recent = [(self.now-10+i,"141","sensitive-id") for i in range(4)]
        self.watch.results.put(("Application", self.now, old+recent))
        self.watch.results.put(("System", self.now, [(self.now-8,"4101",("utc","9"))]))
        with self.assertLogs(level="WARNING") as log:
            self.assertEqual(self.watch.poll(), 1)
        self.assertNotIn("sensitive-id", str(log.output))
        self.assertEqual(self.watch.notification("危险"),"危险")
        alert = self.watch.notification("")
        self.assertIn("141", alert)
        self.assertIn("4101", alert)
        self.watch.results.put(("Application", self.now, recent))
        self.assertEqual(self.watch.poll(), 0)
        self.assertFalse(self.watch.notification(""))
        state = self.watch.status([["2000-01-01 00:00:00","正常","恢复"]])
        self.assertEqual(state["显卡事件监测"],"监测中")
        self.assertEqual(state["显卡超时次数"],2)
        self.assertEqual(state["告警历史"][0][1],"显卡超时")
        self.assertNotIn("sensitive-id", str(state))
        with patch.object(self.g.time,"time",return_value=self.now+86401):
            self.watch.poll()
            self.assertEqual(self.watch.status([])["显卡超时次数"],0)

    def test_partial_failure_recovers_without_losing_reports(self):
        self.watch.results.put(("Application",self.now,None))
        self.watch.results.put(("System",self.now,[(self.now-50,"4101",("utc","11"))]))
        with self.assertLogs(level="WARNING"):
            self.assertEqual(self.watch.poll(),1)
        self.assertEqual(self.watch.status([])["显卡事件监测"],"读取不完整")
        self.watch.results.put(("Application",self.now,[(self.now-6,"141","one"),(self.now-5,"141","two")]))
        with self.assertLogs(level="WARNING"):
            self.assertEqual(self.watch.poll(),2)
        self.assertEqual(self.watch.status([])["显卡超时次数"],3)
        self.assertEqual(self.watch.status([])["显卡事件监测"],"监测中")

    def test_counter_failure_still_notifies_without_power_or_scheduling(self):
        self.watch.results.put(("Application",self.now,[(self.now-1,"141","id")]))
        with ExitStack() as stack:
            def mock(owner, name, **kw):
                return stack.enter_context(patch.object(owner, name, **kw))
            mock(m.gpu_events,"Watcher",return_value=self.watch)
            mock(self.watch,"close")
            mock(m,"wait_for_stop",side_effect=[False,True])
            mock(m.proc,"SetPriorityClass")
            mock(m,"Counters",side_effect=OSError("合成故障"))
            mock(m,"Recorder")
            mock(m.telemetry,"Sensors")
            mock(m,"reconcile")
            mock(m.logging,"exception")
            mock(m.logging,"warning")
            power = mock(m.rescue,"request_restart")
            aid = mock(m.rescue,"Rescue").return_value
            tray = mock(m,"Tray").return_value
            status = mock(m,"write_status")
            m.monitor(None,[])
            self.assertIn("141",tray.update.call_args.args[1])
            self.assertEqual(status.call_args_list[1].kwargs["显卡超时次数"],1)
            power.assert_not_called()
            aid.update.assert_not_called()
            self.watch.close.assert_called_once()


class PressureTests(unittest.TestCase):
    def test_monitor_pressure_then_pause(self):
        row = m.Row("blender.exe", 11, 0, "20261226064654.421588-480", "blender -b sample.blend")
        samples = {11:m.apps.Sample(row.name,row.timestamp(),0,100)}
        with TemporaryDirectory() as folder, ExitStack() as stack:
            def mock(owner, name, **kwargs):
                return stack.enter_context(patch.object(owner, name, **kwargs))
            stack.enter_context(patch.object(m, "DATA", Path(folder)))
            mock(m, "wait_for_stop", side_effect=[False,False,False,True])
            mock(m.proc, "SetPriorityClass")
            mock(m, "Tray")
            mock(m, "Notices")
            mock(m.gpu_events, "read", return_value=[])
            mock(m.win32com.client, "GetObject")
            mock(m, "sample_processes", return_value={11:row})
            mock(m, "responsiveness", return_value="未发现无响应")
            mock(m.rescue, "remote_state", return_value="服务运行中")
            mock(m.rescue, "setting", side_effect=[1,0])
            aid = mock(m.rescue, "Rescue").return_value
            aid.update.return_value = {}
            mock(m.apps, "user_samples", return_value=samples)
            mock(m.apps, "windows", return_value=(99,set()))
            mock(m.apps, "read_preferences", return_value=m.apps.Preferences("无人值守"))
            mock(m.telemetry, "Sensors").return_value.latest.return_value = {"hotspot":72, "board":120}
            counters = mock(m, "Counters").return_value
            counters.gpu_pids = {11:95}
            counters.read.return_value = m.Load(40,95,12,99,10,95,8)
            item = mock(m, "Adjustment").return_value
            item.row, item.cpu, item.gpu, item.affinity = row, 32, 2, (65535,61440)
            item.exited.return_value = False
            state = mock(m, "write_status")
            m.monitor(None, [])
            first, paused = (call.kwargs for call in state.call_args_list[1:3])
            self.assertEqual((first["Blender限核数"],first["显卡计算百分比"],first["显卡热点"]), (1,95,72))
            self.assertEqual((paused["限核进程数"], paused["加急原因"]), (0,""))
            self.assertFalse(aid.update.call_args_list[0].kwargs["active"])
            item.restore.assert_called_once()
            records = (Path(folder)/"故障前采样.jsonl").read_text(encoding="utf8")
            self.assertNotIn("sample.blend", records)
            self.assertEqual([json.loads(line)["限核"] for line in records.splitlines()], [1,0])

    def test_pdh_separate_physical_engines(self):
        usage = {"pid_1_luid_a_phys_0_eng_1_engtype_Compute 0": 60,
                 "pid_2_luid_a_phys_0_eng_1_engtype_Compute 0": 30,
                 "pid_3_luid_b_phys_0_eng_1_engtype_Compute 0": 80,
                 "pid_1_luid_a_phys_0_eng_3_engtype_High Priority 3D": 55,
                 "pid_5_luid_a_phys_0_eng_0_engtype_3D": 20,
                 "pid_6_luid_a_phys_0_eng_5_engtype_Copy": 100}
        self.assertEqual(m.gpu_usage(usage), (55, 90, {1:60, 2:30, 3:80, 5:20}))
        self.assertEqual(m.gpu_usage({}), (None, None, None))

    def test_surge_hysteresis_stale_and_disabled(self):
        for field in [dict(free=1.5), dict(commit=90), dict(cpu=85, gpu=90), dict(hotspot=100)]:
            load = replace(NORMAL, **field)
            guard = m.Surge()
            self.assertFalse(guard.update(load, 0, True))
            self.assertFalse(guard.update(load, 20, True))
            self.assertTrue(guard.update(load, 25, True))
            for t in range(30, 90, 5):
                self.assertTrue(guard.update(NORMAL, t, True))
            self.assertFalse(guard.update(NORMAL, 90, True))
            self.assertTrue(guard.update(replace(NORMAL, commit=97), 95, True))
            self.assertFalse(guard.update(load, 100, False))
            self.assertFalse(guard.update(load, 105, True))

    def test_unattended_commit_boundary_selects_busy_jobs(self):
        policy, app = m.Policy(), m.apps.Applications()
        row = m.Row("7z.exe", 8, 0, "20261226064654.421588-480", "7z a out.7z input")
        prefs = m.apps.Preferences("无人值守")
        for t in range(0, 40, 5):
            load = replace(NORMAL, commit=84.99 if t < 20 else 85)
            active = policy.update(load, t, prefs.mode)
            self.assertEqual(active, t >= 35)
            self.assertEqual(bool(load.reasons()), t >= 20)
            ticks = t * 300000 * (os.cpu_count() or 1)
            app.observe(t, {8:m.apps.Sample(row.name, row.timestamp(), ticks, 0)}, {}, (99,set()))
            self.assertEqual(bool(app.choose({8:row}, [], {}, load, active, prefs)), active)
        self.assertFalse(replace(NORMAL, commit=89.99).surge())
        self.assertEqual(replace(NORMAL, commit=90).surge(), "内存压力过高")

    def test_archive_stagger_protection_order_and_release(self):
        app = m.apps.Applications()
        early = m.Row("7z.exe", 8, 0, "20261226064654.421588-480", "7z a -m0=lzma2 -mx=9 -mmt=8 a.7z in")
        late = replace(early, name="7za.exe", pid=2, born="20261226064655.421588-480", cmd="7za u -MX7 b.7z in")
        other = replace(late, name="7zz.exe", pid=6, cmd="7zz a -mmt=8 c.7z in")
        def pick(rows, focus=99, extra=(), enabled=True, mode="无人值守", surge=False):
            samples = {p.pid:m.apps.Sample(p.name, p.timestamp(), 0, p.ram) for p in rows}
            app.observe(0, samples, {}, (focus,set()))
            selected = app.choose({p.pid:p for p in rows}, [], {}, NORMAL, surge,
                                  m.apps.Preferences(mode,extra), surge=surge, stagger=enabled)
            return [p.pid for p,_ in selected]
        self.assertEqual(pick([other,late,early]), [2,6])
        self.assertEqual(pick([other,late]), [6])
        self.assertEqual(pick([other]), [])
        self.assertEqual(pick([late,early], focus=2), [8])
        self.assertEqual(pick([late,early], extra=("7za.exe",)), [8])
        self.assertEqual(pick([late,early], focus=0), [])
        self.assertEqual(pick([late,early], enabled=False), [])
        self.assertEqual(pick([late,early], mode="日常"), [])
        self.assertEqual(pick([late,early], surge=True), [2,8])
        self.assertEqual(app.followers, {(2,late.born)})
        for cmd in ("7za x -mx=9", "7za t", "7za a -mx=5", "7za a -- -mx=9"):
            self.assertEqual(pick([early,replace(late, cmd=cmd, pid=33)]), [])
        plain = replace(late, cmd="7za a out.7z in", pid=40)
        self.assertEqual(pick([early,replace(plain, ram=2**30)]), [40])
        self.assertEqual(pick([early,plain]), [40])
        self.assertEqual(pick([early,replace(plain, born="20261226064656.421588-480")]), [])

    def test_archive_and_surge_masks_change_without_overwriting_user(self):
        row = m.Row("7z.exe", 8, 0, "20261226064654.421588-480", "7z a -mx9 a.7z in")
        item = object.__new__(m.Adjustment)
        item.row, item.handle, item.is_gpu = row, Mock(), False
        current = 65535
        def apply(handle, mask):
            nonlocal current
            current = mask
        with patch.object(m.proc, "GetProcessAffinityMask", side_effect=lambda _: (current,65535)), \
                patch.object(m.proc, "SetProcessAffinityMask", side_effect=apply):
            for surge, follower, expected in [(False,False,4), (True,False,2), (True,True,1),
                                               (False,True,1), (True,False,2)]:
                item.limit(True, surge=surge, follower=follower)
                self.assertEqual(current.bit_count(), expected)
            item.restore()
            self.assertEqual(current, 65535)
            current = 15
            item.limit(True, follower=True)
            self.assertEqual(current, 15)
            current = 65535
            item.limit(True, follower=True)
            current = 63
            item.limit(True, surge=True)
            item.restore()
            self.assertEqual(current, 63)

    def test_only_headless_standalone_blender_can_opt_in(self):
        p = m.Row("blender.exe", 7, 6, "20261226064654.421588-480", "blender -b scene.blend")
        app = m.apps.Applications()
        for cmd, focus, allow, expected in (
                (p.cmd, (10,set()), True, True), (p.cmd, (7,set()), True, False),
                (p.cmd, (10,{7}), True, False), (p.cmd, (0,set()), True, False),
                (p.cmd, (10,set()), False, False), ("blender scene.blend -- -b", (10,set()), True, False)):
            row = replace(p, cmd=cmd)
            app.observe(0, {7:m.apps.Sample(p.name, p.timestamp(), 0, 100)}, {}, focus)
            prefs = m.apps.Preferences(blender=allow)
            result = app.choose({7:row}, [], {}, HOT, True, prefs, surge=True)
            self.assertEqual(result, [(row, True)] if expected else [])
            self.assertFalse(app.choose({7:row}, [], {}, HOT, False, prefs, surge=True))
        app.observe(5, {7:m.apps.Sample(p.name, p.timestamp(), 0, 100)}, {}, (10,set()))
        parent = replace(p, pid=6, parent=0, name="studio.exe")
        prefs = m.apps.Preferences(extra=("studio.exe",))
        self.assertFalse(app.choose({7:p,6:parent}, [], {}, HOT, True, prefs, surge=True))
        with patch.object(m, "Adjustment") as adjust:
            tracked = {}
            m.reconcile(tracked, [(p,True)], surge=True)
            adjust.assert_not_called()
            m.reconcile(tracked, [(p,True)], surge=True, blender=True)
            adjust.return_value.limit.assert_called_once_with(True, surge=True, follower=False)
            adjust.return_value.exited.return_value = False
            m.reconcile(tracked, [(p,True)])
            adjust.return_value.restore.assert_called_once()

    def test_first_sample_during_surge_and_safe_restore(self):
        for cmd in ("node npm-cli.js ci", "node tsc.js --noEmit", "dotnet build"):
            p = m.Row(cmd.split()[0]+".exe", 7, 6, "20261226064654.421588-480", cmd)
            app = m.apps.Applications()
            app.observe(0, {7:m.apps.Sample(p.name,p.timestamp(),0,100)}, {}, (10,set()))
            self.assertEqual(app.choose({7:p}, [], {}, HOT, True, surge=True), [(p,False)])
        row = m.snapshot(m.win32com.client.GetObject(r"winmgmts:\\.\root\cimv2"))[os.getpid()]
        h = m.win32api.GetCurrentProcess()
        before = (m.proc.GetProcessAffinityMask(h), m.proc.GetPriorityClass(h), m.gpu_priority(h))
        tracked = {}
        try:
            m.reconcile(tracked, [(row,True)], surge=True)
            if before[0][0] == before[0][1] and before[0][0].bit_count() >= 4:
                self.assertLess(m.proc.GetProcessAffinityMask(h)[0], before[0][0])
            m.reconcile(tracked, [(row,True)])
            self.assertEqual(m.proc.GetProcessAffinityMask(h), before[0])
        finally:
            m.reconcile(tracked, [])
        self.assertEqual((m.proc.GetProcessAffinityMask(h),m.proc.GetPriorityClass(h),m.gpu_priority(h)),before)

    def test_settings_compatibility_and_sample_rotation(self):
        with TemporaryDirectory() as d:
            path = Path(d)/"schedule.json"
            path.write_text('{"mode":"无人值守","extra":[]}', encoding="utf8")
            self.assertTrue(m.apps.read_preferences(path).blender)
            m.apps.save_preferences(path, "日常", [], False)
            self.assertFalse(m.apps.read_preferences(path).blender)
            with self.assertRaises(ValueError):
                m.apps.save_preferences(path, "日常", [], 1)
            file = Path(d)/"samples.jsonl"
            rec = m.Recorder(file)
            rec.file.maxBytes = 60
            try:
                for i in range(50):
                    rec.append(dict(提交=i))
                self.assertEqual(json.loads(file.read_text(encoding="utf8").splitlines()[-1])["提交"],49)
                self.assertEqual(len(list(Path(d).glob("samples*"))), 3)
            finally:
                rec.close()

    def test_queue_blocks_on_stale_or_high_samples(self):
        now = m.datetime.now()
        rows = [[(now-m.timedelta(seconds=t)).isoformat(),30,20,8,50] for t in (10,5,0)]
        state = dict(状态="监控中", 风险等级="正常", 加急原因="", 大型压缩数=0, 采样记录=rows)
        self.assertTrue(queue.ready(state, now))
        self.assertFalse(queue.ready(state, now+m.timedelta(seconds=11)))
        for change in [dict(状态="已停止"), dict(加急原因="高负载"), dict(异常="失败"), dict(显卡热点=99),
                       dict(大型压缩数=1), dict(大型压缩数=None)]:
            self.assertFalse(queue.ready(dict(state,**change), now))
        rows[0][-1] = 94
        self.assertFalse(queue.ready(state, now))


class ModeTests(unittest.TestCase):
    def test_modes_separate_from_warnings_and_cooldown(self):
        policy, alert = m.Policy(), m.Policy()
        for t in range(0, 100, 5):
            self.assertEqual(policy.update(replace(HOT, cpu=100), t, "无人值守"), t >= 15)
            alert.update(HOT, t)
        self.assertTrue(alert.active)
        for t in (100,105,110,115):
            active = policy.update(replace(HOT, free=1.9), t, "无人值守")
        self.assertTrue(active)
        for t in range(120,185,5):
            active = policy.update(NORMAL, t, "无人值守")
        self.assertFalse(active)
        for t in (185,190,195,200):
            active = policy.update(replace(NORMAL, commit=92), t, "无人值守")
        self.assertTrue(active)
        mild = replace(NORMAL, cpu=73)
        for t in range(205,225,5):
            active = policy.update(mild, t, "渲染")
        self.assertTrue(active)
        self.assertFalse(policy.update(mild, 225, "日常"))
        self.assertFalse(policy.update(HOT, 230, "无人值守"))

    def test_renderers_blocked_at_both_layers(self):
        for mode in m.apps.MODES:
            for name in ["blender.exe", "3dsmaxcmd.exe", "d5render.exe", "lumion.exe",
                         "unityshadercompiler.exe", "unrealeditor-cmd.exe", "cinema 4d.exe", "redshiftcmdline.exe"]:
                p = m.Row(name, 11, 5, "20261226064654.421588-480", name+" --background file")
                a = m.apps.Applications()
                samples = {11: m.apps.Sample(name, p.timestamp(), 0, 1024)}
                prefs = m.apps.Preferences(mode)
                for t in (0,5,10):
                    a.observe(t,samples,{11:99},(99,set()))
                    self.assertFalse(a.choose({11:p}, [], {(11,p.born):1}, HOT, True, prefs))
                self.assertEqual(a.report({})["白名单保护进程数"],1)
                with patch.object(m,"Adjustment") as adjustment:
                    m.reconcile({},[(p,True)],{5})
                    adjustment.assert_not_called()

    def test_browser_child_and_custom_names(self):
        born = "20261226064654.421588-480"
        parent = m.Row("studio.exe",1,0,born,"studio")
        browser = m.Row("chrome.exe",2,1,born,"chrome")
        worker = m.Row("chrome.exe",3,2,born,"chrome --type=renderer")
        rows = {2:browser,3:worker}
        samples = {p.pid:m.apps.Sample(p.name,p.timestamp(),0,1000) for p in [parent,browser,worker]}
        a = m.apps.Applications()
        a.observe(0,samples,{},(99,set()))
        self.assertEqual(a.choose(rows,[(worker,False)],{},HOT,True),[(worker,False)])
        for name in ("STUDIO.EXE","chrome.exe"):
            a.observe(5,samples,{},(99,set()))
            prefs=m.apps.Preferences.parse("渲染",[name])
            self.assertFalse(a.choose(rows,[(worker,False)],{},HOT,True,prefs))
        a.observe(10,samples,{},(99,set()))
        prefs=m.apps.Preferences.parse("日常",["chrom.exe"])
        self.assertEqual(a.choose(rows,[(worker,False)],{},HOT,True,prefs),[(worker,False)])

    def test_render_more_selective_than_unattended(self):
        p = m.Row("cl.exe",11,0,"20261226064654.421588-480","cl /c x.cpp")
        load = replace(NORMAL, cpu=74)
        for mode, count in (("日常",0), ("渲染",1), ("无人值守",0)):
            a = m.apps.Applications()
            for t in (0,5,10):
                sample=m.apps.Sample(p.name,p.timestamp(),t*500000*(os.cpu_count() or 1),0)
                a.observe(t,{11:sample},{},(99,set()))
                selected = a.choose({11:p},[],{},load,True,m.apps.Preferences(mode))
            self.assertEqual(len(selected), count)

    def test_adding_running_process_restores_prior_settings(self):
        wmi = m.win32com.client.GetObject(r"winmgmts:\\.\root\cimv2")
        row = m.snapshot(wmi)[os.getpid()]
        h = m.win32api.GetCurrentProcess()
        original = (m.proc.GetPriorityClass(h),m.gpu_priority(h),m.proc.GetProcessAffinityMask(h))
        tracked = {}
        try:
            m.reconcile(tracked,[(row,True)])
            self.assertEqual(m.proc.GetPriorityClass(h),m.CPU_LOW)
            m.reconcile(tracked,[(row,True)],{row.parent},m.apps.Preferences.parse("日常",[row.name]).protected)
            self.assertFalse(tracked)
            self.assertEqual((m.proc.GetPriorityClass(h),m.gpu_priority(h),m.proc.GetProcessAffinityMask(h)),original)
        finally:
            m.reconcile(tracked,[])

    def test_panel_validates_and_saves_only_schedule(self):
        with TemporaryDirectory() as temp, patch.object(m,"PREFERENCES",Path(temp)/"test.json"), \
                patch.object(m.rescue,"remember") as power, patch.object(m.subprocess,"run") as run:
            self.assertEqual(m.apps.read_preferences(m.PREFERENCES).mode,"日常")
            a=m.PanelData()
            self.assertEqual(a.save_schedule("渲染",["One.EXE","one.exe","blender.exe"])["saved"]["extra"],["one.exe"])
            for mode,names in (("未知",[]), ("日常",["a/b.exe"]), ("日常",["*.exe"]), ("日常",["../evil"]),
                               ("无人值守",["ok.exe"]*33),("日常",{"Enabled":1}),("日常",[42])):
                self.assertIn("error",a.save_schedule(mode,names))
            settings=m.apps.read_preferences(m.PREFERENCES)
            self.assertEqual(settings,m.apps.Preferences("渲染",("one.exe",)))
            with patch.object(m.apps.Path,"replace",side_effect=OSError):
                self.assertIn("error",a.save_schedule("无人值守",[]))
            self.assertEqual(m.apps.read_preferences(m.PREFERENCES),settings)
            self.assertEqual(len(list(Path(temp).iterdir())),1)
            m.PREFERENCES.write_text('{"Enabled":1}')
            with self.assertRaises(ValueError):
                m.apps.read_preferences(m.PREFERENCES)
            power.assert_not_called()
            run.assert_not_called()

    def test_whitelist_blocks_final_recheck(self):
        with patch.object(m,"snapshot",return_value={1:m.Row("explorer.exe",1,0,"","")}), \
                patch.object(m,"responsiveness",return_value="桌面无响应"), \
                patch.object(m.rescue,"remote_state",return_value="服务已停止"), \
                patch.object(m,"Counters") as c, patch.object(m.apps,"read_preferences",return_value=m.apps.Preferences()), \
                patch.object(m.win32ts,"WTSEnumerateProcesses",return_value=[
                    (m.SESSION,os.getpid(),"pythonw.exe",None), (m.SESSION,91,"UnrealEditor.exe",None)]):
            c.read.return_value=m.Load(100,100,.3,99)
            self.assertGreater(m.final_reading(None,c,set())[0].jobs,0)
            self.assertFalse(m.final_reading(None,c,set(),m.apps.Preferences("渲染"))[0].complete)

class RescueTests(unittest.TestCase):
    """强制替换所有真实副作用，包含服务恢复、注册表保存、系统重启和外部程序。"""

    def setUp(self):
        self.r = m.rescue
        for name, value in [("recover_uu", "已请求启动服务"), ("enabled", True), ("cooldown", False),
                            ("remember", None), ("task_guard", ""), ("request_restart", "模拟成功"),
                            ("aggressive", False), ("session_guard", "")]:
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

    def test_disabled_replay_and_sustained_pressure_never_request_restart(self):
        self.enabled.return_value = False
        self.aggressive.return_value = True
        notices = m.Notices()
        surge = m.Surge()
        alerts = []
        # 上次两路压缩时实测的提交量，此后再模拟超过冷却期的持续极危。
        with patch.object(m.logging, "log"):
            for i, value in enumerate([87.2,98.2,98.3,98.7,98.1,98.2,98.1] + [99]*100):
                self.cooldown.return_value = i < 8
                t = i*5
                load = replace(NORMAL,commit=value)
                state = self.step(t, commit=value, critical=load.restart_cause(False))
                self.assertFalse(state["自动重启"] or state["激进重启"] or state["重启冷却"])
                self.assertIsNone(state["重启倒计时"])
                self.assertEqual(state["重启保护"], "已停用应急重启")
                state.update(风险等级="正常", 建议人工复核=False, 加急原因=surge.update(load,t,True), 限核进程数=2)
                if message := notices.update(state,load,"",t,2,1,"测试"):
                    alerts.append(message)
        self.assertEqual(len(alerts),1)
        self.assertIn("加急降载",alerts[0])
        self.assertIn("提交 98%",alerts[0])
        self.request_restart.assert_not_called()
        self.remember.assert_not_called()

    def test_long_emergency_only_once(self):
        state = self.advance(360)
        self.recover_uu.assert_called_once()
        self.assertEqual(state["重启倒计时"], 60)
        self.request_restart.assert_not_called()
        for t in range(365, 900, 5):
            self.step(t)
        self.request_restart.assert_called_once()

    def test_aggressive_conditions(self):
        self.assertFalse(m.Load(100, 100, 8, 97.9).restart_cause(False))
        self.assertFalse(NORMAL.restart_cause(True))
        self.assertTrue(m.Load(10, 10, 8, 98).restart_cause(False))
        self.assertTrue(m.Load(10, 10, 1, 95).restart_cause(False))
        self.assertTrue(HOT.restart_cause(True))

    def prepare_fast(self):
        self.aggressive.return_value = True
        self.sample = self.final = self.r.Reading(True, True, False, 8, "服务运行中", False,
                                                  self.r.MEMORY_CAUSE, 96)
        self.task_guard.return_value = "有未保存的应用"

    def test_aggressive_skips_jobs_and_uu_but_rechecks(self):
        self.prepare_fast()
        self.assertIsNone(self.advance(10)["重启倒计时"])
        self.assertEqual(self.step(15)["重启倒计时"], 10)
        self.assertEqual(self.step(20, jobs=15)["重启倒计时"], 5)
        self.request_restart.assert_not_called()
        for t in range(25, 100, 5):
            self.step(t, jobs=20)
        self.request_restart.assert_called_once_with(fast=True)
        self.task_guard.assert_not_called()
        self.recover_uu.assert_not_called()

    def test_fast_cancel_before_request(self):
        for reason in ("cool","gap","changed","missing","disabled","policy","session","stop","lock","final","error"):
            self.prepare_fast()
            self.session_guard.return_value = ""
            self.stopping = False
            self.enabled.return_value = True
            self.cooldown.return_value = False
            self.aid = self.r.Rescue()
            self.assertEqual(self.advance(20)["重启倒计时"], 5)
            self.stopping = reason == "stop"
            self.aggressive.return_value = reason != "policy"
            self.enabled.return_value = reason != "disabled"
            self.cooldown.return_value = reason == "lock"
            if reason == "final":
                self.final = replace(self.sample, critical="")
            if reason == "error":
                self.final = replace(self.sample, complete=False)
            if reason == "session":
                self.session_guard.return_value = "有其他登录会话"
            cause = {"cool":"", "changed":"另一原因"}.get(reason,self.sample.critical)
            state = self.step(35 if reason == "gap" else 25, complete=reason!="missing", critical=cause)
            self.assertIsNone(state["重启倒计时"], reason)
            self.request_restart.assert_not_called()

    def pressure_step(self, t, commit, *, final=None, complete=True):
        def reading(value):
            load = replace(NORMAL, commit=value)
            return replace(self.sample, commit=value, complete=complete, critical=load.restart_cause(False))
        self.final = reading(commit if final is None else final)
        with patch.object(self.r.time, "monotonic", return_value=t):
            return self.aid.update(t, reading(commit), active=False, pressure=False, rows={},
                                   check=lambda: (self.final, {}), stop=lambda: self.stopping)

    def test_discontinuous_commit_seconds_and_ten_second_grace(self):
        self.prepare_fast()
        for t, value in enumerate([97, 97.8, 96, 96, 97.5, 97]):
            self.assertIsNone(self.pressure_step(t*5, value)["重启倒计时"])
        state = self.pressure_step(30, 97)
        self.assertEqual((state["提交高压秒数"], state["重启倒计时"]), (20, 10))
        self.assertEqual(self.pressure_step(35, 96)["重启倒计时"], 5)
        self.request_restart.assert_not_called()
        self.pressure_step(40, 95)
        self.request_restart.assert_called_once_with(fast=True)

    def test_independent_peaks_and_recovery(self):
        self.prepare_fast()
        for t in (0, 5, 10):
            state = self.pressure_step(t, 98)
            self.assertEqual(state["提交峰值次数"], 1)
            self.assertIsNone(state["重启倒计时"])
        self.pressure_step(15, 96)
        state = self.pressure_step(20, 99)
        self.assertEqual((state["提交峰值次数"], state["重启倒计时"]), (2, 10))
        self.assertIsNone(self.pressure_step(25, 94.99)["重启倒计时"])
        self.assertEqual(self.pressure_step(30, 98)["提交峰值次数"], 1)
        self.request_restart.assert_not_called()

    def test_second_peak_allows_dip_but_rechecks_fresh_data(self):
        self.prepare_fast()
        self.pressure_step(0, 98)
        self.pressure_step(5, 97)
        self.assertEqual(self.pressure_step(10, 98)["重启倒计时"], 10)
        self.assertEqual(self.pressure_step(15, 96)["重启倒计时"], 5)
        state = self.pressure_step(20, 96, final=92)
        self.assertEqual(state["重启保护"], "最终核查未通过")
        self.assertIsNone(self.pressure_step(25, 99)["重启倒计时"])
        self.request_restart.assert_not_called()

    def test_peak_window_expiry_and_clipped_intervals(self):
        self.prepare_fast()
        self.pressure_step(0, 98)
        self.pressure_step(6, 97)
        for t in range(11, 62, 5):
            state = self.pressure_step(t, 94)
        self.assertEqual(state["提交高压秒数"], 10)
        for t in range(66, 300, 5):
            self.pressure_step(t, 94)
        self.assertEqual(self.pressure_step(300, 98)["提交峰值次数"], 1)
        self.request_restart.assert_not_called()

    def test_cumulative_window_resets_on_missing_data_or_policy_change(self):
        self.prepare_fast()
        self.pressure_step(0, 98)
        self.pressure_step(5, 97, complete=False)
        self.assertEqual(self.pressure_step(10, 98)["提交峰值次数"], 1)
        self.assertEqual(self.pressure_step(20, 98)["提交高压秒数"], 0)
        self.aggressive.return_value = False
        self.assertEqual(self.pressure_step(25, 99)["提交峰值次数"], 0)
        self.aggressive.return_value = True
        self.assertIsNone(self.pressure_step(30, 99)["重启倒计时"])
        self.request_restart.assert_not_called()

    def test_cumulative_does_not_restart_an_existing_countdown(self):
        self.prepare_fast()
        for t in (0, 5, 10, 15):
            state = self.pressure_step(t, 99)
        self.assertEqual(state["重启倒计时"], 10)
        self.assertEqual(self.pressure_step(20, 98)["重启倒计时"], 5)
        self.pressure_step(25, 97)
        self.request_restart.assert_called_once_with(fast=True)

    def test_peak_trigger_requires_fresh_authorization_and_complete_readings(self):
        for block in ("disabled", "session", "stop", "lock", "missing", "gap", "policy"):
            self.aid = self.r.Rescue()
            self.prepare_fast()
            self.enabled.return_value = True
            self.cooldown.return_value = False
            self.session_guard.return_value = ""
            self.stopping = False
            for t, commit in enumerate([99,97,98,96]):
                state = self.pressure_step(5*t,commit)
            self.assertEqual(state["重启倒计时"], 5)
            self.stopping = block == "stop"
            self.enabled.return_value = block != "disabled"
            self.aggressive.return_value = block != "policy"
            self.cooldown.return_value = block == "lock"
            if block == "session":
                self.session_guard.return_value = "有其他登录会话"
            state = self.pressure_step(30 if block == "gap" else 20, 96, complete=block!="missing")
            self.assertIsNone(state["重启倒计时"], block)
            self.request_restart.assert_not_called()

    def test_two_peaks_then_normal_restart_request(self):
        self.prepare_fast()
        for t, commit in enumerate([99, 97, 98, 96, 96]):
            self.pressure_step(5*t,commit)
        self.request_restart.assert_called_once_with(fast=True)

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
    def test_aggressive_windows_request_stays_non_forced(self):
        store = {"Enabled":1,"Aggressive":1}
        with patch.object(m.rescue, "setting", side_effect=store.get), \
                patch.object(m.rescue, "remember", side_effect=store.__setitem__), \
                patch.object(m.subprocess, "run") as run:
            run.return_value.returncode = 0
            self.assertEqual(m.rescue.request_restart(), "已拦截")
            self.assertEqual(m.rescue.request_restart(fast=True), "已申请正常重启")
            self.assertEqual(run.call_args.args[0][1:], ["/r","/t","0"])
            self.assertEqual(m.rescue.request_restart(fast=True), "已拦截")
            run.assert_called_once()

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
            self.assertEqual(r.task_guard(rows), "无法核实登录会话")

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
