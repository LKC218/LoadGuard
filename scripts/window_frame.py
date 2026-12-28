"""LoadGuard 桌面顶栏。保留 Windows 的窗口样式、工作区和原生拖动行为。"""
import ctypes as ct
from ctypes import wintypes as wt
import logging
import sys
import winreg

import win32con as con
import win32gui as gui


# SetWindowSubclass 使用指针宽度的 LRESULT、WPARAM、LPARAM 及两个上下文参数。
SUBCLASS = ct.WINFUNCTYPE(ct.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM,
                          ct.c_size_t, ct.c_size_t)
controls = ct.WinDLL("comctl32", use_last_error=True)
install = controls.SetWindowSubclass
install.argtypes = [wt.HWND, SUBCLASS, ct.c_size_t, ct.c_size_t]
install.restype = wt.BOOL
remove = controls.RemoveWindowSubclass
remove.argtypes = [wt.HWND, SUBCLASS, ct.c_size_t]
remove.restype = wt.BOOL
forward = controls.DefSubclassProc
forward.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
forward.restype = ct.c_ssize_t
zoomed = ct.windll.user32.IsZoomed
zoomed.argtypes = [wt.HWND]
zoomed.restype = wt.BOOL


def transparency_enabled():
    from System.Windows.Forms import SystemInformation

    if SystemInformation.HighContrast:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return bool(winreg.QueryValueEx(key, "EnableTransparency")[0])
    except OSError:
        return True


class CompositionData(ct.Structure):
    _fields_ = [("attribute", ct.c_int), ("data", ct.c_void_p), ("size", ct.c_size_t)]


def set_backdrop(hwnd, dark, enabled):
    """由桌面合成器模糊窗口后方的内容，不采集屏幕，也不改变文字的透明度。"""
    if sys.getwindowsversion().build < 22621:
        return False
    dwm = ct.windll.dwmapi
    handle = wt.HWND(hwnd)
    # DWMWA_USE_IMMERSIVE_DARK_MODE。关闭透明效果时同时撤销之前的合成设置。
    dwm.DwmSetWindowAttribute(handle, 20, ct.byref(ct.c_int(dark)), 4)
    accent = getattr(ct.windll.user32, "SetWindowCompositionAttribute", None)
    if accent is not None:
        # 标准的瞬态背景会在失焦时变成实色。优先使用不依赖焦点的亚克力模糊，
        # 保留置顶面板在切到其他应用后的透光效果。颜色格式为 AABBGGRR。
        dwm.DwmSetWindowAttribute(handle, 38, ct.byref(ct.c_int(0 if enabled else 1)), 4)
        margins = (ct.c_int * 4)(0, 0, 0, 0)
        dwm.DwmExtendFrameIntoClientArea(handle, ct.byref(margins))
        tint = 0x301C1008 if dark else 0x30FFF5E8
        policy = (wt.DWORD * 4)(4 if enabled else 0, 0, tint if enabled else 0, 0)
        data = CompositionData(19, ct.addressof(policy), ct.sizeof(policy))  # WCA_ACCENT_POLICY
        if accent(handle, ct.byref(data)):
            return enabled
    if not enabled:
        dwm.DwmSetWindowAttribute(handle, 38, ct.byref(ct.c_int(1)), 4)
        return False
    # 兼容路径：由系统决定何时显示瞬态背景。
    if dwm.DwmSetWindowAttribute(handle, 38, ct.byref(ct.c_int(3)), 4):
        return False
    margins = (ct.c_int * 4)(-1, -1, -1, -1)
    return dwm.DwmExtendFrameIntoClientArea(handle, ct.byref(margins)) == 0


class WindowPos(ct.Structure):
    _fields_ = [("hwnd", wt.HWND), ("after", wt.HWND), ("x", ct.c_int), ("y", ct.c_int),
                ("cx", ct.c_int), ("cy", ct.c_int), ("flags", wt.UINT)]


class WindowFrame:
    def __init__(self, form):
        from System import Action

        self.form = form
        self.hwnd = form.Handle.ToInt64()
        self.custom = False
        self.dock = None
        self.last = None
        self._caption = 0
        self._positioning = False
        self._callback = SUBCLASS(self._proc)
        self._invoke = Action(self._toggle_pin)
        self._dark = bool(form.is_dark_theme())
        self._refresh_material = Action(self._material)
        self._material()
        # 在 WinForms 第一次 Show 之前更新边框，避免启动时闪过系统标题栏。
        self.installed = bool(install(self.hwnd, self._callback, 1, 0))
        if self.installed:
            self.custom = True
            self._refresh_frame()
        view = form.webview
        if view.CoreWebView2 is not None:
            self._enable()
        else:
            view.CoreWebView2InitializationCompleted += self._enable
        view.NavigationCompleted += self._ready
        form.Resize += self._sync

    def _refresh_frame(self):
        gui.SetWindowPos(self.hwnd, 0, 0, 0, 0, 0, con.SWP_FRAMECHANGED | con.SWP_NOMOVE |
                         con.SWP_NOSIZE | con.SWP_NOZORDER | con.SWP_NOACTIVATE)

    def _material(self):
        from System.Drawing import Color, ColorTranslator

        if self.form.Disposing or self.form.IsDisposed:
            return
        view = self.form.webview
        enabled = transparency_enabled()
        if set_backdrop(self.hwnd, self._dark, enabled):
            # 使用系统合成时，让 WebView 的透明区域透出窗口材质。
            self.form.BackColor = Color.Black
            view.DefaultBackgroundColor = Color.Transparent
            self.material = "glass"
        else:
            color = ColorTranslator.FromHtml("#101524" if self._dark else "#f2f5fc")
            self.form.BackColor = view.DefaultBackgroundColor = color
            self.material = "local" if enabled else "solid"
        if view.CoreWebView2 is not None:
            view.CoreWebView2.PostWebMessageAsString("loadguard:material:" + self.material)

    def _enable(self, *_):
        core = self.form.webview.CoreWebView2
        if not self.custom:
            return
        try:
            core.Settings.IsNonClientRegionSupportEnabled = True
            # 关闭通过单向事件处理，避免在释放页面后回写 JS 调用结果。
            core.WindowCloseRequested += self._close
        except Exception:
            # 旧版 WebView2 没有原生拖动区域时恢复系统标题栏，置顶仍可用。
            self.custom = False
            self._refresh_frame()

    def maximized(self):
        return bool(zoomed(self.hwnd))

    def create_tab(self):
        styles = con.WS_EX_TOOLWINDOW | con.WS_EX_NOACTIVATE | con.WS_EX_TOPMOST | con.WS_EX_LAYERED
        hwnd = gui.CreateWindowEx(styles, "STATIC", "LoadGuard · 贴边收纳", con.WS_POPUP,
                                  0, 0, 32, 98, 0, 0, 0, None)
        if not install(hwnd, self._callback, 2, 0):
            gui.DestroyWindow(hwnd)
            raise OSError("无法创建收纳边条")
        return hwnd

    def _proc(self, hwnd, msg, wparam, lparam, key, _):
        if self.dock is not None:
            try:
                if key == 2:
                    result = self.dock.tab_message(msg, wparam, lparam)
                else:
                    result = self.dock.message(msg, wparam, lparam)
                    if msg == con.WM_NCDESTROY:
                        self.dock.dispose()
                if result is not None:
                    return result
            except Exception:
                logging.exception("贴边窗口消息处理失败")
        if msg == con.WM_NCDESTROY:
            remove(hwnd, self._callback, key)
        if key == 2:
            return forward(hwnd, msg, wparam, lparam)
        if msg == con.WM_SETTINGCHANGE and not self.form.Disposing:
            self.form.BeginInvoke(self._refresh_material)
        if not self.custom:
            return forward(hwnd, msg, wparam, lparam)
        if msg == con.WM_NCCALCSIZE and lparam:
            # 两种 WM_NCCALCSIZE 的首字段都是客户区 RECT。其余三边交给系统。
            rect = wt.RECT.from_address(lparam)
            left, top = rect.left, rect.top
            forward(hwnd, msg, wparam, lparam)
            if zoomed(hwnd):
                # 最大化时，顶部和左右两侧的调整边框都在屏幕外。
                rect.top = top + rect.left - left
            elif not gui.IsIconic(hwnd):
                self._caption = rect.top - top
                rect.top = top
            return 0
        if msg == con.WM_WINDOWPOSCHANGED and not self._positioning:
            self._positioning = True
            try:
                return forward(hwnd, msg, wparam, lparam)
            finally:
                self._positioning = False
        if msg == con.WM_WINDOWPOSCHANGING and self._positioning and lparam:
            # WinForms 还原时会嵌套请求一次尺寸调整，重复加回原生标题栏高度。
            # 仅拦截这一次精确匹配的请求，不干预用户拖动、贴靠或 DPI 调整。
            pos = WindowPos.from_address(lparam)
            if pos.flags & con.SWP_NOMOVE and not pos.flags & con.SWP_NOSIZE:
                x, y, right, bottom = gui.GetWindowRect(hwnd)
                if pos.cx == right - x and pos.cy == bottom - y + self._caption:
                    pos.cy = bottom - y
        return forward(hwnd, msg, wparam, lparam)

    def _ready(self, *_):
        self.last = None
        self._sync()
        self._material()
        if self.dock and self.installed:
            self.dock.direction(force=True)

    def _sync(self, *_):
        if self.form.Disposing or self.form.IsDisposed or gui.IsIconic(self.hwnd):
            return
        state = (self.custom, bool(self.form.TopMost), bool(zoomed(self.hwnd)))
        if state == self.last:
            return
        core = self.form.webview.CoreWebView2
        if core is not None:
            self.last = state
            core.PostWebMessageAsString("loadguard:frame:" + "".join(str(int(x)) for x in state))

    def _toggle_pin(self):
        if not self.form.Disposing and not self.form.IsDisposed:
            self.form.TopMost = not self.form.TopMost
            self._sync()

    def _close(self, *_):
        gui.PostMessage(self.hwnd, con.WM_CLOSE, 0, 0)

    def send(self, action):
        """页面只能控制当前窗口。窗口句柄和系统命令全部在本机确定。"""
        if action == "dock" and self.dock and self.installed:
            from System import Action
            self.form.BeginInvoke(Action(self.dock.collapse))
        elif action in ("dark", "light"):
            self._dark = action == "dark"
            self.form.BeginInvoke(self._refresh_material)
        elif action == "pin":
            self.form.BeginInvoke(self._invoke)
        elif action == "minimize":
            gui.PostMessage(self.hwnd, con.WM_SYSCOMMAND, con.SC_MINIMIZE, 0)
        elif action == "maximize":
            code = con.SC_RESTORE if zoomed(self.hwnd) else con.SC_MAXIMIZE
            gui.PostMessage(self.hwnd, con.WM_SYSCOMMAND, code, 0)
        elif action == "resizeTop" and not zoomed(self.hwnd):
            x, y = gui.GetCursorPos()
            gui.PostMessage(self.hwnd, con.WM_NCLBUTTONDOWN, con.HTTOP, (y & 0xffff) << 16 | (x & 0xffff))
        else:
            return False
        return True
