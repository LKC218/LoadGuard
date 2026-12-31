"""贴边位置、显示器边界和动画选择，全部使用模拟屏幕。"""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import edge_dock as dock


class EdgeTests(unittest.TestCase):
    work = (-1920, -240, 0, 792)
    monitor = (-1920, -240, 0, 840)

    def test_snap_only_at_edges(self):
        self.assertEqual(dock.snap_edge((-1932, 0, -1472, 720), self.work, 1), "left")
        self.assertEqual(dock.snap_edge((-478, 0, -18, 720), self.work, 1.5), "right")
        self.assertIsNone(dock.snap_edge((-478, 0, -18, 720), self.work, 1))
        self.assertIsNone(dock.snap_edge(self.work, self.work, 1))
        self.assertIsNone(dock.snap_edge((-150, 0, 310, 720), self.work, 2))

    def test_centered_window_keeps_preferred_side(self):
        rect = (-1190, 0, -730, 720)
        self.assertEqual(dock.edge_for(rect, self.work, "left"), "left")
        self.assertEqual(dock.edge_for(rect, self.work), "right")

    def test_tab_avoids_taskbar_and_scales(self):
        self.assertEqual(dock.tab_rect(self.work, "right", 1, 1.5, False), (-48, 645, 48, 147))
        self.assertEqual(dock.tab_rect(self.work, "left", 0, 1, True), (-1920, -240, 9, 58))

    def test_peek_fits_work_area(self):
        self.assertEqual(dock.panel_rect(self.work, "right", 1, (460, 720), 34), (-494, 72, 460, 720))
        self.assertEqual(dock.panel_rect(self.work, "left", 0, (2200, 1200), 34), (-1920, -240, 1920, 1032))

    def test_fullscreen_on_same_screen_only(self):
        self.assertTrue(dock.covers_monitor(self.monitor, self.monitor))
        self.assertFalse(dock.covers_monitor(self.work, self.monitor))
        self.assertFalse(dock.covers_monitor((0, 0, 1920, 1080), self.monitor))

    def test_skip_motion_toward_another_display_and_when_disabled(self):
        displays = [(1, None, self.monitor), (2, None, (0, 0, 1920, 1080))]
        with patch.object(dock.api, "EnumDisplayMonitors", return_value=displays), \
                patch.object(dock, "animation_enabled", return_value=True) as enabled:
            self.assertFalse(dock.can_slide(self.monitor, "right", 460, 0, 720))
            self.assertTrue(dock.can_slide(self.monitor, "left", 460, 0, 720))
            enabled.return_value = False
            self.assertFalse(dock.can_slide(self.monitor, "left", 460, 0, 720))

    def test_slide_in_discards_clipped_pixels_until_final_frame(self):
        for start, end in ((1920, 1426), (-460, 34)):
            panel = SimpleNamespace(hwnd=1, slide=dock.Slide(start, end, 93, False, .22, 0), _post=Mock())
            with patch.object(dock.gui, "SetWindowPos") as move, \
                    patch.object(dock.gui, "GetWindowRect", return_value=(start, 93, 0, 0)):
                dock.EdgeDock._step(panel, .11)
                panel._post.assert_not_called()
                dock.EdgeDock._step(panel, .23)
            self.assertEqual(move.call_count, 2)
            for call in move.call_args_list:
                flags = call.args[-1]
                self.assertTrue(flags & dock.con.SWP_NOCOPYBITS)
                self.assertTrue(flags & dock.con.SWP_NOSIZE)
                self.assertTrue(flags & dock.con.SWP_NOACTIVATE)
            self.assertEqual(move.call_args.args[2:4], (end, 93))
            self.assertIsNone(panel.slide)
            panel._post.assert_called_once_with("undock")

    def test_interpolation_is_monotone_and_slow_at_both_ends(self):
        for start, end in ((1920, 1456), (1456, 1920), (-430, 34), (34, -430)):
            slide = dock.Slide(start, end, 0, end < start, .22, 5.)
            self.assertEqual(slide.position(4.9), start)
            self.assertEqual(slide.position(6.), end)
            for hz in (60, 120, 165):
                steps = [slide.position(5 + i / hz) for i in range(int(.22 * hz) + 2)]
                self.assertEqual(steps, sorted(steps, reverse=start > end))
                self.assertLess(abs(steps[1] - start), 10)
                self.assertLess(abs(steps[-2] - end), 10)

    def test_stale_frame_does_not_advance_reversed_slide(self):
        old = dock.Slide(1456, 1920, 0, True, .22, 0)
        new = dock.Slide(1600, 1456, 0, False, .14, .08, pending=True)
        panel = SimpleNamespace(slide=new, _tick=Mock())
        dock.EdgeDock.message(panel, dock.FRAME, id(old), 0)
        panel._tick.assert_not_called()
        dock.EdgeDock.message(panel, dock.FRAME, id(new), 0)
        dock.EdgeDock.message(panel, dock.FRAME, id(new), 0)
        panel._tick.assert_called_once()

    def test_idle_skips_mouse_and_preview_keeps_pointer_responsive(self):
        panel = SimpleNamespace(state="hidden", slide=None, drag=None, blocked=False, hover=0,
                                _fullscreen=Mock(return_value=False), _paint=Mock(), tab=1, hwnd=2,
                                last_paint=("drawn",), paint_at=1.5, departure=0, _return=Mock())
        with patch.object(dock.gui, "GetCursorPos", return_value=(200, 200)) as cursor, \
                patch.object(dock.gui, "GetWindowRect", return_value=(0, 0, 100, 100)):
            dock.EdgeDock._update(panel, 1)
            cursor.assert_not_called()
            panel._paint.assert_called_once()
            panel.state = "peek"
            panel._paint.reset_mock()
            for i in range(1, 13):
                dock.EdgeDock._update(panel, 1 + .04 * i)
            panel._paint.assert_not_called()
            self.assertEqual(cursor.call_count, 12)
            self.assertEqual(panel.departure, 1.04)
            dock.EdgeDock._update(panel, 1.65)
            panel._paint.assert_called_once()
            panel._return.assert_called_once_with(automatic=True)

    def test_activation_keeps_preview_even_during_slide(self):
        panel = SimpleNamespace(state="peek", open=Mock(), double_click_until=0)
        for panel.slide in (True, None):
            dock.EdgeDock.message(panel, dock.con.WM_ACTIVATE, dock.con.WA_CLICKACTIVE, 0)
            panel.open.assert_not_called()
            self.assertEqual(panel.double_click_until, 0)
        for command in (dock.con.SC_MINIMIZE, dock.con.SC_MAXIMIZE):
            dock.EdgeDock.message(panel, dock.con.WM_SYSCOMMAND, command, 0)
            panel.open.assert_called_once_with(focus=False)
            panel.open.reset_mock()

    def test_local_preferences(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "dock.json"
            default = ("", "right", .5)
            self.assertEqual(dock.read_location(path), default)
            for value in ("{", "null", '{"side":"right"}', '{"display":"A","side":"left","center":2}'):
                path.write_text(value, encoding="utf-8")
                self.assertEqual(dock.read_location(path), default)
            path.write_text(json.dumps(dict(display="A", side="left", center=.27)), encoding="utf-8")
            self.assertEqual(dock.read_location(path), ("A", "left", .27))


if __name__ == "__main__":
    unittest.main()
