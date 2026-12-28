"""在独立的 WebView2 窗口验证顶栏和最小化恢复。只使用合成读数，不操作正在运行的面板。"""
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


def check_title_bar(hwnd, js):
    gui, con = app.gui, app.con
    wait_for(lambda: js("root.dataset.frame==='custom' && !$('windowBar').hidden"))
    if gui.ClientToScreen(hwnd, (0, 0))[1] != gui.GetWindowRect(hwnd)[1]:
        raise AssertionError("原生标题栏仍占用空间")
    js("$('windowPin').click()")
    wait_for(lambda: gui.GetWindowLong(hwnd, con.GWL_EXSTYLE) & con.WS_EX_TOPMOST
             and js("$('windowPin').ariaPressed==='true'"))
    origin = gui.GetWindowRect(hwnd)
    js("$('windowMax').click()")
    wait_for(lambda: js("$('windowMax').title==='向下还原'"))
    work = app.win32api.GetMonitorInfo(app.win32api.MonitorFromWindow(hwnd))["Work"]
    if gui.ClientToScreen(hwnd, (0, 0)) != work[:2] or gui.ClientToScreen(hwnd, gui.GetClientRect(hwnd)[2:]) != work[2:]:
        raise AssertionError("最大化没有贴合显示器工作区")
    js("$('windowMax').click()")
    wait_for(lambda: js("$('windowMax').title==='最大化'"))
    if gui.GetWindowRect(hwnd) != origin:
        raise AssertionError("还原后窗口尺寸变化")


def check_material(window):
    from System import Boolean, Func

    js = window.evaluate_js
    wait_for(lambda: js("['glass','local','solid'].includes(root.dataset.material)"))
    material = js("root.dataset.material")
    transparent = window.native.Invoke(Func[Boolean](lambda: window.native.webview.DefaultBackgroundColor.A == 0))
    if transparent != (material == "glass"):
        raise AssertionError("桌面材质和 WebView 背景不一致")
    if js("matchMedia('(forced-colors:active)').matches || matchMedia('(prefers-reduced-transparency:reduce)').matches"):
        return
    try:
        # 只切换合成页面样式，不改动系统的透明度或高对比度设置。
        js("root.dataset.material='solid'")
        if js("getComputedStyle(document.querySelector('.card')).backdropFilter!=='none'"):
            raise AssertionError("关闭透明效果后仍在模糊背景")
        js("root.dataset.material='local'")
        if not js("getComputedStyle($('nav')).backdropFilter.includes('blur')"):
            raise AssertionError("未加载本地玻璃样式")
    finally:
        js("root.dataset.material=" + repr(material))


def check_lenses(js):
    """比较高光实际位置和目标按钮，允许网格按设备像素取整。"""
    wait_for(lambda: js("""[...document.querySelectorAll('[data-lens]')].every(g=>{
        if(!g.offsetWidth)return true;
        const style=getComputedStyle(g,'::before');
        if(style.content==='none')return true;
        const first=g.firstElementChild.getBoundingClientRect();
        const box=g.querySelector('[aria-current=page],[aria-pressed=true]').getBoundingClientRect();
        const shift=new DOMMatrix(style.transform);
        return Math.abs(first.x+shift.e-box.x)<1 && Math.abs(first.y+shift.f-box.y)<1 &&
               Math.abs(parseFloat(style.width)-box.width)<1 && Math.abs(parseFloat(style.height)-box.height)<1
    })"""))


def check_history(js):
    """同一批合成样本全量和分段到达时应得到完全相同的曲线。"""
    if not js("""(()=>{
        const full=current, samples=full.采样记录, baseline=JSON.stringify(historyRows);
        const first={...full,监控进程:123,更新时间:samples[174][0],采样记录:samples.slice(0,175)};
        apply(first);
        const saved=historyRows[0];
        apply({...full,监控进程:123,沿用样本数:175,采样记录:samples.slice(175)});
        const same=historyRows[0]===saved && JSON.stringify(historyRows)===baseline &&
                   JSON.stringify(current.采样记录)===JSON.stringify(samples);
        apply({...full,监控进程:124,采样记录:samples.slice(-1)});
        const reset=historyRows.length===1;
        apply(full);
        return same && reset && JSON.stringify(historyRows)===baseline;
    })()"""):
        raise AssertionError("增量历史、监控重新启动或全量恢复后的曲线不一致")


def check_interactions(hwnd, js):
    gui, con = app.gui, app.con
    for width in (460, 735, 1060):
        gui.SetWindowPos(hwnd, 0, 0, 0, width, 730,
                         con.SWP_NOACTIVATE | con.SWP_NOMOVE | con.SWP_NOZORDER)
        client = gui.GetClientRect(hwnd)[2]
        wait_for(lambda: js(f"Math.abs(innerWidth*devicePixelRatio-{client})<2"))
        if not js("""(()=>{
            const x=$('windowClose').offsetLeft,w=$('nav').offsetWidth;
            for(const id of ['rules','events','apps','projects','home','sessions']){
                $('go-'+id).click();
                if(page!==id || $('windowClose').offsetLeft!==x || $('nav').offsetWidth!==w ||
                   root.scrollWidth>root.clientWidth || document.body.scrollWidth>document.body.clientWidth)return false;
            }
            return !document.getAnimations().some(a=>['width','height'].includes(a.transitionProperty));
        })()"""):
            raise AssertionError(f"{width} 像素宽度下快速切页发生偏移或溢出")
        check_lenses(js)
        if not js("""(()=>{
            const link=$('sessionList').querySelector('.session-link');
            link.focus({preventScroll:true});
            const original=sessions;
            sessions={...original,revision:original.revision+1,
                      active:original.active.map(r=>({...r,activity:'计划',total:3,done:1}))};
            showSessions();
            const ok=link.isConnected && document.activeElement===link && !!link.querySelector('.session-ring');
            sessions=original;
            showSessions();
            return ok && link.isConnected && !link.querySelector('.session-ring');
        })()"""):
            raise AssertionError("进度变化替换了会话按钮或丢失焦点")
        if width == 460:
            js("navigate('home');document.body.scrollTop=120")
            wait_for(lambda: js("document.body.scrollTop>0 && $('windowBar').classList.contains('scrolled')"))
            if js("$('windowBar').getBoundingClientRect().top") != 0:
                raise AssertionError("长页面滚动时顶栏移出窗口")
            js("navigate('sessions')")
            wait_for(lambda: js("document.body.scrollTop===0 && !$('windowBar').classList.contains('scrolled')"))
            top = js("$('sessions').offsetTop")
            # 写入已由测试替身拦截。连续点选，最后一项立即高亮。
            js("[1,0,2].forEach(i=>$('modeSwitch').children[i].click())")
            if js("choice()") != "无人值守" or js("$('sessions').offsetTop") != top:
                raise AssertionError("改选模式未立即反馈或保存提示挤动正文")
            wait_for(lambda: js("!writing && waiting?.mode==='无人值守'"))
            if js("$('sessions').offsetTop") != top:
                raise AssertionError("等待生效时正文发生偏移")
            js("$('modeSwitch').firstElementChild.click()")
            wait_for(lambda: js("!writing && choice()==='日常'"))
            js("render()")
            check_lenses(js)


def main():
    gui, con = app.gui, app.con
    errors = []

    class Source:
        calls = 0

        def read_status(self, since=None):
            self.calls += 1
            self.since = since
            return dict(reading(), 自定义白名单=[], 监控进程=111)

        def save_schedule(self, mode, extra):
            time.sleep(.08)
            return {"saved": {"mode": mode, "extra": extra}}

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
            check_history(js)
            check_material(window)
            check_title_bar(hwnd, js)
            check_interactions(hwnd, js)
            wait_for(lambda: js("$('sessionList').querySelector('strong')?.textContent==='<模拟任务>'"))
            for i in range(9):
                if i % 3 == 0 and i:
                    gui.ShowWindow(hwnd, con.SW_RESTORE)
                    gui.SetWindowPos(hwnd, 0, 0, 0, 487 if i == 3 else 1060, 730,
                                     con.SWP_NOACTIVATE | con.SWP_NOMOVE | con.SWP_NOZORDER)
                    js("document.getElementById('theme').click()")
                time.sleep(.15)
                size = gui.GetClientRect(child)
                if i == 0:
                    js("$('windowMin').click()")
                else:
                    gui.ShowWindow(hwnd, con.SW_SHOWMINNOACTIVE)
                wait_for(lambda: js("paused"))
                if gui.GetClientRect(child) != size or not size[2] or not size[3]:
                    raise AssertionError("最小化时丢失有效显示区域")
                before = source.calls
                if i == 0:
                    wait_for(lambda: gui.IsIconic(hwnd))
                    # 模拟窗口已最小化，系统尚未将前台句柄交给下一个窗口。
                    with patch.object(gui, "GetForegroundWindow", return_value=hwnd):
                        task.update(status="completed", ended=t3_sessions.utc_now())
                        time.sleep(5.3)
                    flash.assert_called_once_with(hwnd, con.FLASHW_TRAY, 3, 0)
                else:
                    time.sleep(.16)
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
                if not source.since or source.since[1] != 111:
                    raise AssertionError("恢复后没有携带已显示的监控进程信息")
                if i == 0:
                    if not gui.GetWindowLong(hwnd, con.GWL_EXSTYLE) & con.WS_EX_TOPMOST:
                        raise AssertionError("最小化后丢失置顶状态")
                    js("$('windowPin').click()")
                    wait_for(lambda: not gui.GetWindowLong(hwnd, con.GWL_EXSTYLE) & con.WS_EX_TOPMOST
                             and js("$('windowPin').ariaPressed==='false'"))
                    wait_for(lambda: js("!$('sessionRecent').hidden && $('sessionAlerts').children.length===1"))
                    js("document.querySelector('.session-dismiss').click()")
                    wait_for(lambda: js("$('sessionRecent').hidden"))
                    js("navigate('home')")
                if (gui.GetClientRect(child) != gui.GetClientRect(hwnd)
                        or gui.ClientToScreen(child, (0, 0)) != gui.ClientToScreen(hwnd, (0, 0))):
                    raise AssertionError("恢复后显示区域不匹配")
                if (gui.GetWindowPlacement(hwnd)[1] == con.SW_SHOWMAXIMIZED) != (i % 3 != 0):
                    raise AssertionError("最大化状态不正确")
                if not js("$('windowClose').getBoundingClientRect().right <= innerWidth && document.body.scrollWidth <= innerWidth"):
                    raise AssertionError("顶栏按钮或面板内容超出窗口宽度")
                check_lenses(js)
            # 先让 WebView2 返回脚本执行结果，再由页面触发关闭。
            js("setTimeout(()=>$('windowClose').click(),100)")
            if not window.events.closed.wait(5):
                raise AssertionError("关闭按钮未退出窗口")
        except Exception as exc:
            errors.append(exc)
        finally:
            if not window.events.closed.is_set():
                window.destroy()

    with patch.object(app, "PANEL_TITLE", "LoadGuard · 窗口恢复测试"), \
            patch.object(app.DesktopPanel, "read_status", source.read_status), \
            patch.object(app.DesktopPanel, "save_schedule", source.save_schedule), \
            patch.object(t3_sessions, "read_runs", side_effect=lambda *_: [task.copy()]), \
            patch.object(gui, "FlashWindowEx") as flash:
        app.show_panel(check, tracker)
    if errors:
        raise errors[0]
    flash.assert_called_once()
    print("快速切页、模式改选、会话焦点、玻璃高光、置顶、窗口按钮及 9 次窗口恢复检查通过。")


if __name__ == "__main__":
    main()
