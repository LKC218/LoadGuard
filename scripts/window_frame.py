"""LoadGuard 桌面顶栏。保留 Windows 的窗口样式、工作区和原生拖动行为。"""
import ctypes as ct
from ctypes import wintypes as wt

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


class WindowPos(ct.Structure):
    _fields_ = [("hwnd", wt.HWND), ("after", wt.HWND), ("x", ct.c_int), ("y", ct.c_int),
                ("cx", ct.c_int), ("cy", ct.c_int), ("flags", wt.UINT)]


class WindowFrame:
    def __init__(self, form):
        from System import Action

        self.form = form
        self.hwnd = form.Handle.ToInt64()
        self.custom = False
        self.last = None
        self._caption = 0
        self._positioning = False
        self._callback = SUBCLASS(self._proc)
        self._invoke = Action(self._toggle_pin)
        # 在 WinForms 第一次 Show 之前更新边框，避免启动时闪过系统标题栏。
        if install(self.hwnd, self._callback, 1, 0):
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
            remove(self.hwnd, self._callback, 1)
            self.custom = False
            self._refresh_frame()

    def _proc(self, hwnd, msg, wparam, lparam, key, _):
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
        if msg == con.WM_NCDESTROY:
            remove(hwnd, self._callback, key)
        return forward(hwnd, msg, wparam, lparam)

    def _ready(self, *_):
        self.last = None
        self._sync()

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
        if action == "pin":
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
