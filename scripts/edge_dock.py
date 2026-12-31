"""LoadGuard 左右贴边收纳。仅桌面面板加载，在原窗口的 UI 线程运行。"""
from contextlib import ExitStack
import ctypes as ct
from dataclasses import dataclass
import json
import logging
import threading
import time

import win32api as api
import win32con as con
import win32gui as gui


# 不向后台监控注册全局鼠标、键盘钩子。
WAKE = gui.RegisterWindowMessage("LoadGuard.ShowPanel.1")
FRAME = gui.RegisterWindowMessage("LoadGuard.DockFrame.1")
try:
    wait_frame = ct.windll.dcomp.DCompositionWaitForCompositorClock
    wait_frame.argtypes = (ct.c_uint, ct.c_void_p, ct.c_uint)
    wait_frame.restype = ct.c_uint
except (AttributeError, OSError):
    wait_frame = None
NO_FOCUS = con.SWP_NOACTIVATE | con.SWP_NOZORDER
# 从屏幕外滑入时，Windows 复制旧客户区可能带入尚未绘制的像素。
# 仅在贴边平移期间放弃旧像素，保持窗口尺寸和焦点不变。
MOVE_ONLY = NO_FOCUS | con.SWP_NOSIZE | con.SWP_NOCOPYBITS
NEAREST = con.MONITOR_DEFAULTTONEAREST


def screen(handle):
    info = api.GetMonitorInfo(handle)
    dpi = ct.c_uint(96)
    y = ct.c_uint(96)
    try:
        ct.windll.shcore.GetDpiForMonitor(ct.c_void_p(int(handle)), 0, ct.byref(dpi), ct.byref(y))
    except (AttributeError, OSError):
        pass
    return info["Device"], info["Work"], info["Monitor"], (dpi.value or 96) / 96


def clamp(value, low, high):
    return max(low, min(value, high))


@dataclass
class Slide:
    start: int
    end: int
    top: int
    hide: bool
    duration: float
    started: float
    returning: bool = False
    pending: bool = False

    def position(self, now):
        # 两端速度为零，避免第一帧跨过大半个窗口。
        p = clamp((now - self.started) / self.duration, 0., 1.)
        return round(self.start + (self.end - self.start) * p * p * (3 - 2 * p))


def custom_motion(hwnd, enabled):
    # 只在本面板贴边期间禁用系统叠加的显隐过渡，避免滑出后原位置又淡出一次。
    disabled = ct.c_int(enabled)
    ct.windll.dwmapi.DwmSetWindowAttribute(ct.c_void_p(hwnd), 3, ct.byref(disabled), 4)


def contains(box, point):
    x, y = point
    return box[0] <= x < box[2] and box[1] <= y < box[3]


def edge_for(rect, work, preferred="right", tolerance=0):
    left, right = rect[0] - work[0], work[2] - rect[2]
    if abs(left - right) <= tolerance:
        return preferred
    return "left" if left < right else "right"


def snap_edge(rect, work, scale):
    # 横向铺满的窗口没有唯一的停靠方向，保留 Windows 的贴靠结果。
    if rect[2] - rect[0] >= work[2] - work[0]:
        return None
    side = edge_for(rect, work)
    gap = rect[0] - work[0] if side == "left" else work[2] - rect[2]
    return side if abs(gap) <= round(12 * scale) else None


def tab_rect(work, side, center, scale, compact):
    x, y, r, b = work
    width, height = (9, 58) if compact else (32, 98)
    width, height = round(width * scale), round(height * scale)
    top = clamp(round(y + center * (b - y) - height / 2), y, b - height)
    return (x if side == "left" else r - width, top, width, height)


def panel_rect(work, side, center, size, inset):
    x, y, r, b = work
    w, h = min(size[0], r - x), min(size[1], b - y)
    offset = min(inset, r - x - w)
    left = x + offset if side == "left" else r - w - offset
    top = clamp(round(y + center * (b - y) - h / 2), y, b - h)
    return left, top, w, h


def read_location(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        device, side, center = data["display"], data["side"], data["center"]
        if (isinstance(device, str) and side in ("left", "right") and
                type(center) in (float, int) and 0 <= center <= 1):
            return device, side, center
    except (KeyError, TypeError, ValueError, OSError):
        pass
    return "", "right", .5


def covers_monitor(bounds, monitor):
    l, t, r, b = bounds
    x, y, right, bottom = monitor
    return l <= x and t <= y and r >= right and b >= bottom


def fullscreen(monitor, own):
    hwnd = gui.GetForegroundWindow()
    if not hwnd or hwnd in own:
        return False
    try:
        if gui.GetClassName(hwnd) in ("WorkerW", "Progman", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            return False
        bounds = gui.GetClientRect(hwnd)
        return covers_monitor(gui.ClientToScreen(hwnd, bounds[:2]) + gui.ClientToScreen(hwnd, bounds[2:]), monitor)
    except gui.error:
        return False


def animation_enabled():
    value = ct.c_int(1)
    ct.windll.user32.SystemParametersInfoW(0x1042, 0, ct.byref(value), 0)  # SPI_GETCLIENTAREAANIMATION
    return bool(value.value)


def can_slide(monitor, side, width, top, bottom):
    """平移只经过当前屏幕和桌面外部，避免闪到相邻屏幕或触发跨屏缩放。"""
    if not animation_enabled():
        return False
    x = monitor[0] - width if side == "left" else monitor[2]
    return not any(x < r and l < x + width and top < b and t < bottom
                   for _, _, (l, t, r, b) in api.EnumDisplayMonitors())


def draw_tab(hwnd, box, side, dark, icon_path, values, bright):
    """用现有 WinForms 绘图组件生成小尺寸预乘透明位图，不启动第二个 WebView。"""
    from System.Drawing import (Bitmap, Color, Font, FontStyle, Graphics, GraphicsUnit, Icon,
                                Pen, Rectangle, Size, SolidBrush, StringAlignment, StringFormat, RectangleF)
    from System.Drawing.Drawing2D import GraphicsPath, LinearGradientBrush, SmoothingMode
    from System.Drawing.Imaging import PixelFormat
    from System.Drawing.Text import TextRenderingHint

    x, y, w, h = box
    done, active, waiting, danger = values
    compact = not any(values)
    width, height = (9, 58) if compact else (32, 98)
    with ExitStack() as stack:
        def use(obj):
            stack.callback(obj.Dispose)
            return obj

        def color(rgb, alpha=255):
            return Color.FromArgb(alpha, rgb >> 16, (rgb >> 8) & 255, rgb & 255)

        def brush(rgb):
            return use(SolidBrush(color(rgb)))

        image = use(Bitmap(w, h, PixelFormat.Format32bppPArgb))
        g = use(Graphics.FromImage(image))
        g.SmoothingMode = SmoothingMode.AntiAlias
        g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit
        g.ScaleTransform(w / width, h / height)
        # 靠屏幕一侧平直，另一侧以两段圆弧连接。
        path = use(GraphicsPath())
        d = 12 if compact else 29
        if side == "right":
            path.AddArc(1, 1, d, d, 180, 90)
            path.AddLine(width + 1, 1, width + 1, height - 1)
            path.AddArc(1, height - d - 1, d, d, 90, 90)
        else:
            path.AddArc(width - d - 1, 1, d, d, 270, 90)
            path.AddArc(width - d - 1, height - d - 1, d, d, 0, 90)
            path.AddLine(-1, height - 1, -1, 1)
        path.CloseFigure()
        bg = (0x354F7F, 0x0C1833) if dark else (0xF1FAFF, 0xA4C4ED)
        mint = 0x79F3CD
        top = 0x783245 if danger else 0x177863 if bright else bg[0]
        fill = use(LinearGradientBrush(Rectangle(0, 0, width, height), color(top), color(bg[1]), 72.0))
        g.FillPath(fill, path)
        rim = 0xFF576C if danger else mint if bright else 0xB2D9FF if dark else 0x4778B8
        g.DrawPath(use(Pen(color(rim), 2.0 if danger or bright else 1.0)), path)
        if compact:
            g.DrawLine(use(Pen(color(0x91DBFF if dark else 0x365B90), 2.0)), 5, 19, 5, 39)
        else:
            if icon_path.is_file():
                face = use(Icon(str(icon_path), Size(32, 32)))
                g.DrawIcon(face, Rectangle(6, 9, 20, 20))
            align = use(StringFormat())
            align.Alignment = align.LineAlignment = StringAlignment.Center
            for count, cy, filled in ((done, 45, True), (active, 70, False)):
                if filled:
                    g.FillEllipse(brush(mint if count else 0x6682A6), 6, cy - 10, 20, 20)
                    ink = 0x073D39 if count else 0xFFFFFF
                else:
                    g.FillEllipse(brush(0x13274A), 6, cy - 10, 20, 20)
                    g.DrawEllipse(use(Pen(color(0x627FA8), 1.6)), 6, cy - 10, 20, 20)
                    if count:
                        g.DrawArc(use(Pen(color(0xA8D9FF), 2.0)), 6, cy - 10, 20, 20, -90, 240)
                    ink = 0xFFFFFF
                font = use(Font("Segoe UI", 11.0 if count < 10 else 9.0, FontStyle.Bold, GraphicsUnit.Pixel))
                g.DrawString(str(count) if count <= 99 else "99+", font, brush(ink),
                             RectangleF(3., cy - 10.5, 26., 20.), align)
            if waiting:
                g.FillEllipse(brush(0xFFAA36), 21, 55, 8, 8)
            grip = brush(0xFF546A if danger else 0xFFAE43 if waiting else 0x9FBDDC if dark else 0x375581)
            for dx in (10, 15, 20):
                g.FillEllipse(grip, dx, 86, 3, 3)
        g.Flush()
        bitmap = image.GetHbitmap(color(0, 0)).ToInt64()
        dc = gui.CreateCompatibleDC(0)
        prev = gui.SelectObject(dc, bitmap)
        try:
            gui.UpdateLayeredWindow(hwnd, 0, (x, y), (w, h), dc, (0, 0), 0,
                                    (0, 0, 255, con.AC_SRC_ALPHA), con.ULW_ALPHA)
        finally:
            gui.SelectObject(dc, prev)
            gui.DeleteDC(dc)
            gui.DeleteObject(bitmap)


class EdgeDock:
    """主窗口原尺寸平移。边条是无焦点的独立工具窗口，展开时停掉定时器。"""

    def __init__(self, frame, sessions, status, location, icon):
        from System.Windows.Forms import Timer

        self.frame = frame
        self.hwnd = frame.hwnd
        self.sessions, self.status, self.location, self.icon = sessions, status, location, icon
        self.saved = read_location(location)
        self.side = self.saved[1]
        self.last_direction = None
        self.state = "open"
        self.tab = 0
        self.timer = Timer()
        self.timer.Tick += self._tick
        self.slide = self.drag = self.motion = None
        self.departure = self.hover = self.double_click_until = 0
        self.flash_until = self.risk_at = self.paint_at = 0
        self.danger = self.blocked = False
        self.last_paint = self.recent = None
        self.origin = None

    def _post(self, value):
        core = self.frame.form.webview.CoreWebView2
        if core is not None:
            core.PostWebMessageAsString("loadguard:" + value)

    def _schedule(self):
        if self.state == "open" or (self.slide and wait_frame):
            self.timer.Stop()
        else:
            interval = 15 if self.slide or self.drag else 40 if self.hover or self.state == "peek" else 500
            if self.timer.Interval != interval:
                self.timer.Interval = interval
            self.timer.Start()

    def _pulse(self, slide):
        # 等待合成器时不阻塞 UI。最多挂一个帧消息，慢帧后直接按实际时间计算位置。
        while self.slide is slide:
            try:
                ready = wait_frame(0, None, 40) == 0
            except OSError:
                ready = False
            if not ready:
                # 远程桌面或显示设备暂时不可用时避免空转。
                time.sleep(.016)
            if self.slide is slide and not slide.pending:
                slide.pending = True
                try:
                    gui.PostMessage(self.hwnd, FRAME, id(slide), 0)
                except gui.error:
                    return  # 窗口已关闭。

    def _save(self):
        self.saved = self.display[0], self.side, self.center
        try:
            self.location.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.location.with_suffix(".tmp")
            tmp.write_text(json.dumps(dict(display=self.display[0], side=self.side,
                                           center=round(self.center, 5))), encoding="utf-8")
            tmp.replace(self.location)
        except OSError:
            logging.warning("无法保存边条位置，本次停靠仍有效")

    def _target(self):
        rect = gui.GetWindowRect(self.hwnd)
        display = screen(api.MonitorFromWindow(self.hwnd, NEAREST))
        l, _, r, _ = display[1]
        # 启动时主窗通常居中，沿用用户上次选择的屏幕和边缘。
        if abs((rect[0] - l) - (r - rect[2])) <= 32 * display[3] and self.saved[0]:
            for handle, _, _ in api.EnumDisplayMonitors():
                if api.GetMonitorInfo(handle)["Device"] == self.saved[0]:
                    return screen(handle), self.saved[1]
        return display, edge_for(rect, display[1], self.saved[1], 12 * display[3])

    def direction(self, force=False):
        if self.state == "open" and not gui.IsIconic(self.hwnd):
            side = self._target()[1]
            if force or self.last_direction != side:
                self.last_direction = side
                self._post("edge:" + side)

    def _paint(self, now):
        rows = self.sessions()
        active, recent = rows["active"], rows["recent"]
        latest = recent[0]["run"] if recent else ""
        if latest and self.recent is not None and latest != self.recent and animation_enabled():
            self.flash_until = now + .75
        self.recent = latest
        if now >= self.risk_at:
            self.risk_at = now + 5
            try:
                fresh = abs(time.time() - self.status.stat().st_mtime) <= 30
                data = json.loads(self.status.read_text(encoding="utf-8")) if fresh else {}
                self.danger = data.get("状态") != "已停止" and (
                    data.get("风险等级") in ("危险", "极危") or bool(data.get("加急原因")))
            except (OSError, ValueError, AttributeError):
                self.danger = False
        waiting = any(r.get("activity", "").startswith("等你") for r in active)
        counts = len(recent), len(active), waiting, self.danger
        box = tab_rect(self.display[1], self.side, self.center, self.display[3], not any(counts))
        dark = self.frame._dark
        bright = now < self.flash_until
        self.paint_at = min(now + .5, self.risk_at)
        if bright:
            self.paint_at = min(self.paint_at, self.flash_until)
        key = (box[2:], self.side, dark, counts, bright)
        if key != self.last_paint:
            draw_tab(self.tab, box, self.side, dark, self.icon, counts, bright)
            label = f"LoadGuard · {len(recent)} 条完成提醒，{len(active)} 个进行中"
            gui.SetWindowText(self.tab, label + ("，待确认" if waiting else "") + ("，负载危险" if self.danger else ""))
            self.last_paint = key
        if not gui.IsWindowVisible(self.tab) or gui.GetWindowRect(self.tab)[:2] != box[:2]:
            gui.SetWindowPos(self.tab, con.HWND_TOPMOST, *box, con.SWP_NOACTIVATE | con.SWP_SHOWWINDOW)

    def collapse(self, side=None, origin=None, *, preview_only=False):
        try:
            if self.state == "peek":
                # 预览沿用收纳前的位置和尺寸，不能用贴边坐标覆盖它们。
                self._return()
            elif (not preview_only and self.state == "open" and not gui.IsIconic(self.hwnd)
                  and gui.IsWindowVisible(self.hwnd)):
                self._collapse(side, origin)
        except Exception:
            # BeginInvoke 上的异常会中止 WinForms。边条绘制失败时必须保留主窗口入口。
            logging.exception("无法收纳，保留主面板")
            if self.state != "open":
                self.slide = None
                self.open(original=True, focus=False)
            elif self.tab and gui.IsWindow(self.tab):
                gui.ShowWindow(self.tab, con.SW_HIDE)

    def _collapse(self, side, origin):
        self.origin = origin or gui.GetWindowPlacement(self.hwnd)
        rect = gui.GetWindowRect(self.hwnd)
        handle = api.MonitorFromWindow(self.hwnd, NEAREST)
        if side:
            self.display, self.side = screen(handle), side
        else:
            self.display, self.side = self._target()
        device, work, _, _ = self.display
        self.center = self.saved[2] if device == self.saved[0] else clamp(
            ((rect[1] + rect[3]) / 2 - work[1]) / (work[3] - work[1]), 0, 1)
        if not self.tab:
            self.tab = self.frame.create_tab()
        self.risk_at = 0
        self.recent = None
        self.blocked = self._fullscreen()
        if not self.blocked:
            self._paint(time.perf_counter())
        self._save()
        normal = self.origin[4]
        self.size = (normal[2] - normal[0], normal[3] - normal[1])
        self.state = "hidden"
        self._post("dock")
        custom_motion(self.hwnd, True)
        if self.frame.maximized():
            # 只隐藏最大化窗口会保留 WS_MAXIMIZE，之后移动预览会破坏还原尺寸。
            gui.ShowWindow(self.hwnd, con.SW_RESTORE)
            gui.ShowWindow(self.hwnd, con.SW_HIDE)
        elif api.GetMonitorInfo(handle)["Device"] != device or self.blocked:
            gui.ShowWindow(self.hwnd, con.SW_HIDE)
        else:
            self._slide(True)
        self._schedule()

    def _slide(self, hide, *, returning=False):
        _, work, monitor, scale = self.display
        previous, self.slide = self.slide, None
        reverse = not hide and previous is not None and previous.hide
        if hide or reverse:
            x, y, r, b = gui.GetWindowRect(self.hwnd)
            w, h = r - x, b - y
        else:
            x, y, w, h = panel_rect(work, self.side, self.center, self.size, round(34 * scale))
        edge = monitor[0] - w if self.side == "left" else monitor[2]
        start, end = (x, edge) if hide else (edge, x)
        if reverse:
            # 从当前位置折返，不先隐藏再重开。
            start, end = x, previous.start
        animate = start != end and can_slide(monitor, self.side, w, y, y + h)
        if not hide:
            if not reverse or not animate:
                # 直接在起点显示，避免先在终点出现一帧。预览不改变置顶选择。
                gui.SetWindowPos(self.hwnd, con.HWND_TOPMOST if self.frame.form.TopMost else con.HWND_TOP,
                                 start if animate else end, y, w, h,
                                 con.SWP_NOACTIVATE | con.SWP_SHOWWINDOW | con.SWP_NOCOPYBITS)
                gui.SetWindowPos(self.tab, con.HWND_TOPMOST, 0, 0, 0, 0,
                                 con.SWP_NOACTIVATE | con.SWP_NOMOVE | con.SWP_NOSIZE)
        elif not animate:
            gui.ShowWindow(self.hwnd, con.SW_HIDE)
        if animate:
            duration = clamp(.22 * (abs(end - start) / (460 * scale)) ** .4, .085, .31)
            self.slide = Slide(start, end, y, hide, duration, time.perf_counter(), returning)
            if wait_frame:
                threading.Thread(target=self._pulse, args=(self.slide,), name="DockFrames", daemon=True).start()

    def _step(self, now):
        slide = self.slide
        x = slide.position(now)
        done = now - slide.started >= slide.duration
        if done and slide.hide:
            gui.ShowWindow(self.hwnd, con.SW_HIDE)
            x = slide.start
        if gui.GetWindowRect(self.hwnd)[0] != x:
            gui.SetWindowPos(self.hwnd, 0, x, slide.top, 0, 0, MOVE_ONLY)
        if done:
            self.slide = None
            if not slide.hide:
                self._post("undock")

    def peek(self):
        if self.state != "hidden" or self.blocked:
            return
        self.hover = self.departure = 0
        self.state = "peek"
        self._slide(False)
        if not self.slide:
            self._post("undock")
        self._schedule()

    def _return(self, immediate=False, *, automatic=False):
        if self.state != "peek":
            return
        self.state = "hidden"
        self.double_click_until = self.departure = self.hover = 0
        self._post("dock")
        if immediate:
            self.slide = None
            gui.ShowWindow(self.hwnd, con.SW_HIDE)
        else:
            self._slide(True, returning=automatic)
        self._schedule()

    def open(self, original=False, focus=True):
        if self.state == "open":
            return
        self.slide = None
        self.timer.Stop()
        self.state = "open"
        self.drag = None
        self.double_click_until = self.departure = self.hover = 0
        gui.ShowWindow(self.tab, con.SW_HIDE)
        if original:
            if self.origin[1] == con.SW_SHOWMAXIMIZED:
                gui.SetWindowPlacement(self.hwnd, (0, con.SW_HIDE, (-1, -1), (-1, -1), self.origin[4]))
            gui.SetWindowPlacement(self.hwnd, self.origin)
        elif not gui.IsWindowVisible(self.hwnd):
            x, y, w, h = panel_rect(self.display[1], self.side, self.center, self.size, 0)
            gui.ShowWindow(self.hwnd, con.SW_SHOWNOACTIVATE)
            if not self.frame.maximized():
                gui.SetWindowPos(self.hwnd, 0, x, y, w, h, NO_FOCUS)
        self._post("undock")
        custom_motion(self.hwnd, False)
        self.direction()
        if focus:
            try:
                gui.SetForegroundWindow(self.hwnd)
            except gui.error:
                pass

    def _fullscreen(self):
        return fullscreen(self.display[2], (self.hwnd, self.tab))

    def _tick(self, *_):
        try:
            self._update(time.perf_counter())
        except Exception:
            logging.exception("边条异常，恢复主面板")
            self.slide = None
            self.open(original=True, focus=False)

    def _update(self, now):
        if self.state == "open":
            return
        if self.slide:
            self._step(now)
            if not self.slide:
                self._schedule()
            return
        if self.drag:
            # 非激活窗口拖出界外后可能收不到 MouseMove/Up。只在按住边条时补查鼠标。
            if api.GetAsyncKeyState(con.VK_LBUTTON) & 0x8000:
                self._drag_to(gui.GetCursorPos(), now)
            elif now - self.pressed_at > .1:
                self._release(now)
            return
        blocked = self._fullscreen()
        if blocked:
            if not self.blocked:
                self._return(True)
                gui.ShowWindow(self.tab, con.SW_HIDE)
                self.hover = 0
                self.blocked = True
                self._schedule()
            return
        # 预览时每 40 毫秒检查鼠标，但会话统计和边条布局只需按空闲节奏更新。
        idle = self.state == "hidden" and not self.hover
        if self.blocked or idle or now >= self.paint_at or self.last_paint is None:
            self._paint(now)
        self.blocked = False
        if idle:
            return
        point = gui.GetCursorPos()
        over = contains(gui.GetWindowRect(self.tab), point)
        if self.state == "peek":
            if over or contains(gui.GetWindowRect(self.hwnd), point):
                self.departure = 0
            elif not self.departure:
                self.departure = now
            elif now - self.departure >= .6:
                self._return(automatic=True)
        elif self.hover:
            if not over:
                self.hover = 0
                self._schedule()
            elif now - self.hover >= .2:
                self.peek()

    def _drag_to(self, point, now):
        x, y = point
        if not self.moved and max(abs(x - self.drag[0]), abs(y - self.drag[1])) < 4:
            return
        self.moved = True
        self._return(True)
        self.display = screen(api.MonitorFromPoint(point, NEAREST))
        l, t, r, b = self.display[1]
        self.side = "left" if x < (l + r) / 2 else "right"
        self.center = clamp((y - self.grab_offset - t) / (b - t), 0, 1)
        self._paint(now)

    def _release(self, now):
        self.drag = None
        if gui.GetCapture() == self.tab:
            gui.ReleaseCapture()
        if self.moved:
            self._save()
        else:
            self.double_click_until = now + gui.GetDoubleClickTime() / 1000
            self.peek()
        self._schedule()

    def tab_message(self, msg, wparam, lparam):
        now = time.perf_counter()
        if msg == con.WM_NCHITTEST:
            return con.HTCLIENT
        if msg == con.WM_MOUSEACTIVATE:
            return con.MA_NOACTIVATE
        if msg in (con.WM_LBUTTONDOWN, con.WM_LBUTTONDBLCLK):
            self.hover = 0
            if now <= self.double_click_until:
                self.open(original=True)
                return 0
            self.drag = gui.GetCursorPos()
            _, top, _, bottom = gui.GetWindowRect(self.tab)
            self.grab_offset = self.drag[1] - (top + bottom) / 2
            self.pressed_at = now
            self.moved = False
            gui.SetCapture(self.tab)
            self._schedule()
            return 0
        if msg == con.WM_MOUSEMOVE:
            if self.drag:
                self._drag_to(gui.GetCursorPos(), now)
            elif not self.hover and self.state == "hidden" and not wparam & con.MK_LBUTTON:
                # 只有离开预览后的自动收回允许悬停折返。主动收起时，系统也可能发来鼠标消息。
                if self.slide and self.slide.returning and contains(gui.GetWindowRect(self.tab), gui.GetCursorPos()):
                    self.peek()
                elif not self.slide:
                    self.hover = now
                    self._schedule()
            return 0
        if msg == con.WM_LBUTTONUP and self.drag:
            self._release(now)
            return 0
        if msg == con.WM_CAPTURECHANGED:
            self.drag = None
            self._schedule()
        if msg == con.WM_SETCURSOR:
            gui.SetCursor(gui.LoadCursor(0, con.IDC_HAND))
            return 1
        if msg == con.WM_RBUTTONUP:
            self.open(original=True)
            return 0
        return None

    def message(self, msg, wparam, lparam):
        if msg == FRAME:
            if self.slide and wparam == id(self.slide) and self.slide.pending:
                self.slide.pending = False
                self._tick()
            return 0
        if msg == WAKE:
            self.open(original=True)
            return 0
        # 点击内容产生的 WM_ACTIVATE 不退出预览，窗口操作仍交给普通窗口处理。
        if msg == con.WM_ENTERSIZEMOVE:
            if self.state == "peek":
                self.open(focus=False)
            self.motion = gui.GetWindowPlacement(self.hwnd)
            self.moving = False
        elif msg == con.WM_SYSCOMMAND and self.state == "peek":
            if (wparam & 0xfff0) in (con.SC_MINIMIZE, con.SC_MAXIMIZE):
                self.open(focus=False)
        elif msg == con.WM_MOVING and self.motion:
            self.moving = True
        elif msg == con.WM_EXITSIZEMOVE and self.motion:
            old, self.motion = self.motion, None
            rect = gui.GetWindowRect(self.hwnd)
            if self.moving and not self.frame.maximized() and not gui.IsIconic(self.hwnd):
                _, work, _, scale = screen(api.MonitorFromWindow(self.hwnd, NEAREST))
                side = snap_edge(rect, work, scale)
                if side:
                    self.collapse(side, old)
            self.direction()
        elif msg == con.WM_MOVE and not self.motion and self.state == "open":
            self.direction()
        elif msg in (con.WM_DISPLAYCHANGE, con.WM_SETTINGCHANGE) and self.state != "open":
            if self.slide:
                self._step(float("inf"))
            self._return(True)
            self.display = screen(api.MonitorFromWindow(self.tab, NEAREST))
            self.last_paint = None
        return None

    def dispose(self):
        self.slide = None
        self.timer.Stop()
        self.timer.Dispose()
        if self.tab and gui.IsWindow(self.tab):
            gui.DestroyWindow(self.tab)
        self.tab = 0
