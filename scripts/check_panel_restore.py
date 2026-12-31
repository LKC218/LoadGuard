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
                显卡计算百分比=56, 显卡热点=62, 板卡功耗W=98, 专用显存GB=7.5, 后台渲染限核=True,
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


def check_memory_target(window, expected):
    from System import Func, String

    def target():
        try:
            return str(window.native.webview.CoreWebView2.MemoryUsageTargetLevel)
        except Exception:
            return "unsupported"

    actual = window.native.Invoke(Func[String](target))
    if actual not in (expected, "unsupported"):
        raise AssertionError(f"WebView2 内存目标应为 {expected}，实际为 {actual}")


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
    wait_for(lambda: js("$('windowMax').dataset.hint==='向下还原'"))
    work = app.win32api.GetMonitorInfo(app.win32api.MonitorFromWindow(hwnd))["Work"]
    if gui.ClientToScreen(hwnd, (0, 0)) != work[:2] or gui.ClientToScreen(hwnd, gui.GetClientRect(hwnd)[2:]) != work[2:]:
        raise AssertionError("最大化没有贴合显示器工作区")
    wait_for(lambda: js("""!wideBar.matches ||
        Math.abs($('title').getBoundingClientRect().left-$('banner').getBoundingClientRect().left)<1"""))
    js("$('windowMax').click()")
    wait_for(lambda: js("$('windowMax').dataset.hint==='最大化'"))
    if gui.GetWindowRect(hwnd) != origin:
        raise AssertionError("还原后窗口尺寸变化")


def check_opaque_background(window):
    from System import Boolean, Func

    form = window.native
    if not form.Invoke(Func[Boolean](lambda: form.Opacity == 1 and form.BackColor.A == 255
                                     and form.webview.DefaultBackgroundColor.A == 255)):
        raise AssertionError("窗口或 WebView 底色未完全不透明")
    if not window.evaluate_js("""(()=>{
        if(matchMedia('(forced-colors:active)').matches)return true;
        const ctx=document.createElement('canvas').getContext('2d');
        return [root,$('windowBar'),$('nav'),$('banner'),document.querySelector('.card'),
                document.querySelector('.metric')].every(el=>{
            const style=getComputedStyle(el);
            ctx.clearRect(0,0,1,1);
            ctx.fillStyle=style.backgroundColor;
            ctx.fillRect(0,0,1,1);
            return ctx.getImageData(0,0,1,1).data[3]===255 && style.backdropFilter==='none';
        });
    })()"""):
        raise AssertionError("面板背景仍有透明或模糊效果")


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


def check_session_groups(js):
    """交错的同项目会话要聚合，同名不同项目仍可分别折叠。"""
    if not js("""(()=>{
        const original=sessions, list=$('sessionList'), view=$('sessionView');
        const task=original.active[0], name='<项目>'+'测试'.repeat(40);
        const rows=[
            {...task,run:'a',project_id:'p1',project:name,step:'当前步骤'},
            {...task,run:'b',project_id:'p2',project:name},
            {...task,run:'c',project_id:'p1',project:name,activity:'等你答复'},
            {...task,run:'d',project_id:null,project:null}
        ];
        function refresh(active){
            sessions={...sessions,active,revision:sessions.revision+1};
            showSessions();
        }
        try{
            refresh(Array.from({length:12},(_,i)=>({...task,run:'test'+i})));
            const box=el=>el.getBoundingClientRect();
            const badge=box($('sessionBadge')), nav=box($('go-sessions'));
            if(badge.left<box($('go-sessions').querySelector('.ic')).right ||
               badge.right>nav.right || badge.top<nav.top || badge.bottom>nav.bottom)return false;
            refresh(rows);
            const [first,second,last]=list.children;
            // 项目标题和会话都有圆角高亮，展开时两者之间要留出空隙。
            const [a,c]=first.querySelectorAll('.session-link');
            if(box(a).top-box(first.querySelector('summary')).bottom<4 ||
               box(c).top-box(a).bottom<4 || box(second).top-box(c).bottom<4)return false;
            if(list.children.length!==3 || $('sessionCount').textContent!=='4' ||
               first.querySelector('b').textContent!==name || !last.querySelector('summary').textContent.includes('未归类') ||
               first.querySelector('.project-count').textContent!=='2' ||
               first.querySelector('.session-link small').textContent!=='当前步骤' ||
               document.body.scrollWidth>document.body.clientWidth)return false;
            first.querySelector('summary').click();
            const updated=[...rows.slice(0,3),{...rows[2],run:'e',activity:'等你确认'}];
            refresh(updated);
            if(first.open || box(first).height>box(first.querySelector('summary')).height+1 ||
               !first.isConnected || !second.open || last.isConnected ||
               first.querySelector('.project-wait').textContent!=='2 项待处理')return false;
            view.children[1].click();
            if(list.children.length!==4 || list.querySelector('details') ||
               list.querySelector('.session-link small').textContent!==name+' · 当前步骤')return false;
            view.children[2].click();
            const floor=$('studioFloor'), seat=floor.querySelector('[data-run="a"]');
            if(!list.hidden || floor.childElementCount!==4 || !seat ||
               $('studioWait').textContent!=='2 项待处理')return false;
            const center=el=>{const r=el.getBoundingClientRect();return r.top+r.height/2};
            const focusY=center($('studioFocus'));
            if(![view,$('sessionSound')].some(el=>Math.abs(center(el)-focusY)<1) ||
               box($('studioWait')).right+4>box($('studioLayout')).left ||
               box($('studioLayout')).right+4>box($('studioPlayback')).left ||
               box($('studioMotion')).right>box($('studioLayout').parentElement).right ||
               floor.scrollWidth>floor.clientWidth)return false;
            seat.click();
            if($('studioDetail').hidden || $('studioProject').textContent!==name ||
               $('studioStep').textContent!=='当前步骤' ||
               document.body.scrollWidth>document.body.clientWidth)return false;
            const agents=[
                {id:'a',model:'gemini-test',origin:'main',status:'running'},
                {id:'helper',model:'gpt-test',origin:'provider_native',status:'waiting'},
                {id:'delegated',model:'<model>',origin:'app_owned',status:'running'},
                {id:'pending',model:null,origin:'app_owned',status:'pending'},
                {id:'extra',model:'gpt-extra',origin:'provider_native',status:'running'}
            ];
            refresh([...sessions.active.slice(1),{...rows[0],activity:'计划',done:2,total:5,agents}]);
            if(!seat.isConnected || seat.ariaExpanded!=='true' ||
               $('studioProgress').value!==2 || $('studioProgress').max!==5)return false;
            const team=$('studioAgents').children;
            if(!seat.classList.contains('wide') || team.length!==5 ||
               team[0].dataset.variant!=='1' || team[1].dataset.variant!=='0' ||
               team[1].lastChild.textContent!=='等待中' || team[2].dataset.variant!=='2' ||
               team[2].querySelector('b').textContent!=='<model>' ||
               team[3].querySelector('b').textContent!=='模型未提供' ||
               team[4].querySelector('b').textContent!=='gpt-extra' ||
               document.body.scrollWidth>document.body.clientWidth)return false;
            agents[1]={id:'new',model:'gemini-next',origin:'app_owned',status:'pending'};
            refresh(sessions.active);
            if(team[1].dataset.variant!=='1' || team[1].lastChild.textContent!=='准备中')return false;
            refresh([...sessions.active.slice(0,3),rows[0]]);
            if(team.length!==1 || seat.classList.contains('wide') || seat.ariaExpanded!=='true')return false;
            refresh(sessions.active.slice(0,3));
            if(seat.isConnected || !$('studioDetail').hidden || floor.childElementCount!==3)return false;
            refresh(updated);
            // 工位超出时在工位区内滚动，首排标签不应被窗口底边裁掉。
            setImmersive(true);
            const firstDesk=floor.firstElementChild.getBoundingClientRect();
            const room=floor.getBoundingClientRect();
            setImmersive(false);
            if(room.bottom>innerHeight+1 || firstDesk.bottom>room.bottom+1)return false;
            view.firstElementChild.click();
            if(list.children.length!==2 || list.firstElementChild.open ||
               list.querySelectorAll('.session-link').length!==4)return false;
            refresh([]);
            return !list.childElementCount && !$('sessionEmpty').hidden;
        }finally{
            view.firstElementChild.click();
            sessions=original;
            showSessions();
        }
    })()"""):
        raise AssertionError("会话分组、折叠、待处理数、窄屏布局或工作室切换异常")


def check_session_alerts(js):
    """完成提醒的高亮覆盖两个操作，关闭图标与正文居中对齐。"""
    if not js("""(()=>{
        const original=sessions, alerts=$('sessionAlerts');
        const recent=['first','second'].map(run=>({
            run,title:'长标题'.repeat(30),project:'示例项目',ended:new Date().toISOString()
        }));
        try{
            sessions={...original,recent,revision:original.revision+1};
            showSessions();
            const row=alerts.firstElementChild, close=row.querySelector('.session-dismiss');
            const highlight=getComputedStyle(row,'::before');
            const box=el=>el.getBoundingClientRect();
            const center=el=>box(el).top+box(el).height/2;
            return alerts.scrollWidth<=alerts.clientWidth && highlight.content!=='none' &&
                   Math.abs(parseFloat(highlight.width)-box(row).width)<1 &&
                   parseFloat(highlight.bottom)>0 && highlight.pointerEvents==='none' &&
                   Math.abs(center(row)-center(close.firstElementChild))<1 &&
                   Math.abs(box(close).width-box(close).height)<1;
        }finally{
            sessions=original;
            showSessions();
        }
    })()"""):
        raise AssertionError("完成提醒高亮范围、关闭按钮或长标题布局异常")


def check_session_hints(js):
    """使用独立窗口的模拟会话，验证浮卡不会触发工位选择或截走下一次 Esc。"""
    js("""(()=>{
        $('sessionView').lastElementChild.click();
        const seat=$('studioFloor').firstElementChild;
        seat.scrollIntoView({block:'center'});
        // 测试窗口不抢用户的键盘焦点，模拟 Tab 进入时的 :focus-visible。
        const matches=seat.matches.bind(seat);
        seat.matches=selector=>selector===':focus-visible'||matches(selector);
        seat.dispatchEvent(new FocusEvent('focusin',{bubbles:true}));
    })()""")
    try:
        wait_for(lambda: js("!$('panelHint').hidden"))
        if not js("""(()=>{
            const seat=$('studioFloor').firstElementChild, card=$('panelHint');
            const r=card.getBoundingClientRect();
            if(seat.title || seat.getAttribute('aria-describedby')!==card.id ||
               card.querySelector('.hint-title')?.textContent!=='<模拟任务>' ||
               r.left<10 || r.right>innerWidth-10 || r.top<10 || r.bottom>innerHeight-10 ||
               !$('studioDetail').hidden)return false;
            const esc=()=>seat.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true,cancelable:true}));
            if(esc() || !card.hidden || seat.hasAttribute('aria-describedby') || !esc())return false;
            seat.click();
            return !$('studioDetail').hidden && card.hidden;
        })()"""):
            raise AssertionError("浮卡位置、转义、Esc 或点击详情异常")
    finally:
        js("""(()=>{
            delete $('studioFloor').firstElementChild.matches;
            $('studioClose').click();
            $('sessionView').firstElementChild.click();
            document.body.scrollTop=0;
        })()""")


def check_studio_motion(js):
    """放大接触点与三档画布均从生产绘制器取样，验证倒序重建和故障回退。"""
    report = js("""(()=>{
        const canvas=document.createElement('canvas');
        const themes=['keyboard','paint','rover','orbit','research','office','media','analysis'];
        const members=Array.from({length:4},(_,id)=>({id,key:18+id,helper:!!id,skin:id%3,
            birth:-10,mode:0,previous:0,start:-10,greeting:0}));
        function desk(theme,n){
            return {theme,key:0,members:members.slice(0,n),entry:-10,ready:0,start:-10,
                previous:0,mode:0,relay:n>1?{start:0,id:1}:null,five:null}
        }
        function capture(art,theme,n,width,time,waiting=false){
            canvas.width=n===4?width*2:width;
            canvas.height=Math.round(width*156/266);
            const state=desk(theme,n);
            if(waiting){
                Object.assign(state,{mode:2,previous:2,heldAt:time-.7,relay:null});
                state.members=state.members.map((actor,i)=>i===2?
                    {...actor,mode:5,previous:5,heldAt:time-.6}:actor);
            }
            if(time>11)Object.assign(state,{mode:4,start:11.38,five:12.33,relay:null});
            // 记录实际出现在主画布上的椅背和桌面。多人桌不能在桌面上补画椅背。
            const ctx=canvas.getContext('2d',{willReadFrequently:true}),draw=ctx.drawImage;
            let seats=0,laid=false;
            ctx.drawImage=function(...args){
                const w=args.at(-2),h=args.at(-1);
                if(w===380 && h===202){
                    if(laid)throw Error('椅背越过桌面 '+[theme,n]);
                    seats++;
                }
                if(w===820&&h===293 || w===810&&h===268 || h===241)laid=true;
                return draw.apply(this,args)
            };
            let moving;
            try{moving=art.paintStation(canvas,state,time)}
            finally{delete ctx.drawImage}
            if(!laid || seats!==n)throw Error('桌椅数量异常 '+[theme,n,laid,seats]);
            if(theme==='keyboard'&&n===2&&time===3.63&&!moving)throw Error('接卡被降频');
            return canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data
        }
        const cases=[];
        for(const w of [266,346,426])for(let n=1;n<=4;n++)for(const theme of themes)
            cases.push([theme,n,w,3.63]);
        for(const [theme,times] of Object.entries({keyboard:[.4,4.19,5.32,6.63,11.86,12.33],
            paint:[1.21,3.42,3.91],rover:[1.36,4.46],orbit:[2.12,4.56],
            research:[2.82,5.69,6.13],office:[2.31,4.76,5.55],
            media:[1.07,1.68,2.32],analysis:[.72,2.67,5.17]}))
            for(const t of times)cases.push([theme,2,426,t]);
        for(const theme of themes)cases.push([theme,4,346,4.35,true]);
        // 完成后的常驻提醒也需要覆盖独自挥手、多人待机与伸展。
        for(let n=1;n<=4;n++)for(const t of [15,18,25])
            cases.push(['keyboard',n,192,t]);
        const old=console.error,issues=[];
        console.error=(...args)=>issues.push(args.join(' '));
        try{
            const art=createStudioArt(), before=cases.map(args=>capture(art,...args));
            art.dispose();
            const read=()=>canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data;
            if(!read().every((v,i)=>v===before.at(-1)[i]))throw Error('回收清空了可见画面');
            const fresh=createStudioArt();
            for(let i=cases.length-1;i>=0;i--){
                const pixels=capture(fresh,...cases[i]);
                if(!pixels.some(v=>v>0)||!pixels.every((v,j)=>v===before[i][j]))
                    throw Error('画面不一致 '+cases[i]);
                before[i]=null
            }
            if(issues.length)throw Error(issues.join(' '));
            const fallback=capture(fresh,'missing',2,346,3.63);
            if(issues.length!==1||!capture(fresh,'keyboard',2,346,3.63).every((v,i)=>v===fallback[i]))
                throw Error('键盘回退失效');
            fresh.dispose()
        }finally{console.error=old}
        const {keyboardHand}=createStudioHands({}),taps=new Set();
        let error=0,clearance=Infinity,hold=0,step=0,last=[];
        for(let frame=0;frame<14*120;frame++){
            const t=frame/120;
            for(let k=0;k<2;k++)for(let j=0;j<2;j++){
                const h=keyboardHand(k,j,t,t<6.12?t:null,t>=11?t:null);
                if(h.active){
                    const {x,y,f}=h.active,[u,v]=h.pads[f+1];
                    error=Math.max(error,Math.hypot(x-u,y-v));taps.add(k+'-'+j+'-'+f)
                }
                if(k===1&&j===0&&t>=5&&t<5.7)
                    for(const [x,y] of h.pads)if(x<=491.5)clearance=Math.min(clearance,425-y);
                if(k!==j&&t>=3.63&&t<=3.84&&h.hold===1)hold++;
                const key=2*k+j,prev=last[key],pt=h.wrist;
                if(prev)step=Math.max(step,Math.hypot(pt[0]-prev[0],pt[1]-prev[1]));
                last[key]=pt
            }
        }
        return {frames:cases.length,contacts:taps.size,error,clearance,hold,step}
    })()""")
    assert report["contacts"] == 12 and report["error"] < .01 and report["clearance"] > 4, report
    assert report["hold"] >= 48 and report["step"] < 10, report
    print("固定画布及指尖接触", report, flush=True)



def check_overview_layout(js):
    """长异常信息须能完整换行，读数变化不能把最后一项挤到单独一行。"""
    if not js("""(()=>{
        const saved=current;
        try{
            current={...saved,显卡3D百分比:99.8,显卡计算百分比:90.4,专用显存GB:21.55,
                     显卡温度:78,显卡热点:102,板卡功耗W:327,异常:'SampleError'.repeat(15)};
            render();
            const banner=$('banner'),gpu=$('gpuDetail');
            const rows=new Set([...gpu.children].map(el=>el.offsetTop));
            const columns=matchMedia('(max-width:500px)').matches?3:6;
            return banner.scrollWidth<=banner.clientWidth && gpu.scrollWidth<=gpu.clientWidth &&
                   rows.size===6/columns && [...rows].every(y=>
                       [...gpu.children].filter(el=>el.offsetTop===y).length===columns);
        }finally{current=saved;render()}
    })()"""):
        raise AssertionError("概览异常信息被截断或显卡读数换行错位")


def check_panel_motion(js):
    """快速切换只保留当前操作的反馈，轮询、降载和隐藏不重复播放。"""
    if not js("""(()=>{
        const effects=()=>document.getAnimations().filter(a=>a.id.startsWith('panel-'));
        const saved=current, originalSort=appSort;
        try{
            for(const id of ['apps','projects','events','rules','apps'])navigate(id);
            const quiet=matchMedia('(prefers-reduced-motion: reduce), (forced-colors: active)').matches;
            const buttons=$('appSort').children, target=buttons[(appSort+1)%buttons.length];
            target.click();
            const active=effects();
            if(quiet?active.length:!active.some(a=>a.effect.target===$('appList')))return false;
            if(active.some(a=>a.effect.target.closest('[hidden]')))return false;
            target.click();
            render();
            if(effects().some(a=>!active.includes(a)))return false;
            current={...saved,状态:'高负载保护'};
            render();
            navigate('projects');
            return !effects().length && page==='projects' &&
                getComputedStyle($('nav'),'::before').transitionDuration==='0s';
        }finally{
            current=saved;
            appSort=originalSort;
            press('appSort',appSort);
            navigate('home');
        }
    })()"""):
        raise AssertionError("快速切页、轮询或高负载期间出现多余的面板动效")


def check_interactions(hwnd, js):
    gui, con = app.gui, app.con
    for width, height in ((430, 540), (460, 730), (735, 540), (1060, 730)):
        gui.SetWindowPos(hwnd, 0, 0, 0, width, height,
                         con.SWP_NOACTIVATE | con.SWP_NOMOVE | con.SWP_NOZORDER)
        client = gui.GetClientRect(hwnd)[2]
        wait_for(lambda: js(f"Math.abs(innerWidth*devicePixelRatio-{client})<2"))
        js("navigate('home')")
        check_overview_layout(js)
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
        check_session_alerts(js)
        check_session_groups(js)
        if width in (430, 1060):
            check_session_hints(js)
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
            js("navigate('home')")
            if not js("$('gpuDetail').textContent.includes('热点 62°C') && $('gpuDetail').textContent.includes('计算 56%')"):
                raise AssertionError("显卡读数显示异常")
            if not js("""(()=>{
                const before=current;
                try {
                    current={...before,自动重启:false,激进重启:false,重启冷却:true,本机告警:true};
                    banner(); rules();
                    if($('gate').textContent!=='应急重启已停用'||!$('guardList').textContent.includes('本机告警')||
                       !$('restartRule').textContent.includes('不会发起重启'))return false;
                    current={...before,显卡事件监测:'监测中',显卡超时次数:1,最近显卡超时:'2026-12-28 19:56:48',
                             告警历史:[['2026-12-28 19:56:48','显卡超时','显卡引擎响应超时（LiveKernelEvent 141）']]};
                    rules(); log();
                    if(!$('guardList').textContent.includes('近 24 小时 1 次')||!$('log').textContent.includes('LiveKernelEvent 141'))return false;
                    current.显卡事件监测='读取不完整';rules();
                    if(!$('guardList').textContent.includes('正在重试'))return false;
                    current={...before,状态:'压缩错峰',风险等级:'正常',大型压缩数:2,压缩错峰数:1,
                             自动降载:true,加急原因:'',重启倒计时:null};
                    banner(); rules();
                    if($('health').textContent!=='大型压缩错峰'||!$('guardList').textContent.includes('限速 1 个')||
                       !$('action').textContent.includes('1 个逻辑核'))return false;
                    current={...before,自动重启:true,激进重启:true,其他作业进程数:9};
                    banner();
                    if(!$('gate').textContent.includes('忽略任务'))return false;
                    current={...current,重启倒计时:10,重启保护:'10 秒后复核',加急原因:'内存压力过高',
                             提交高压秒数:20,提交峰值次数:2};
                    rules();
                    if(!$('guardList').textContent.includes('20 秒') || !$('guardList').textContent.includes('2 次'))return false;
                    banner();
                    return $('health').textContent==='激进重启倒计时' && $('action').textContent.includes('10 秒');
                } finally { current=before;banner() }
            })()"""):
                raise AssertionError("激进重启策略或倒计时显示错误")
            js("navigate('rules');$('blenderLimit').click()")
            wait_for(lambda: js("!writing && waiting?.blender===false && !$('blenderLimit').checked"))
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

        def save_schedule(self, mode, extra, blender=True):
            time.sleep(.08)
            return {"saved": {"mode": mode, "extra": extra, "blender": blender}}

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
            check_opaque_background(window)
            check_title_bar(hwnd, js)
            check_studio_motion(js)
            check_panel_motion(js)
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
                    check_memory_target(window, "Low")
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
                check_memory_target(window, "Normal")
                check_opaque_background(window)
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
    print("快速切页、模式改选、项目分组、会话焦点、不透明背景、导航高光、置顶及 9 次窗口恢复检查通过。")


if __name__ == "__main__":
    main()
