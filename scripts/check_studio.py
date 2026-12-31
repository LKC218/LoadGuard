"""用独立 WebView2 面板测量工作室。默认使用固定样例，--live 只读本机 T3 并匿名化。"""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import statistics
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_panel_restore import app, reading, t3_sessions, wait_for


def fixture():
    start = t3_sessions.utc_now()
    rows = []
    for i, count in enumerate((2, 1, 3, 2, 4)):
        agents = [dict(id=f"{i}-{j}", model="gemini-test" if (j+i) % 2 else "gpt-test",
                       origin="provider_native" if j else "main", status="running") for j in range(count)]
        rows.append(dict(id=str(i), run=str(i), project="实机验证", title=f"样例 {i+1}",
                         started=start, status="running", agents=agents,
                         activity=("执行中", "等你确认", "执行命令", "搜索资料", "修改文件")[i]))
    return rows


def anonymous(rows):
    # 不显示真实标题、计划、项目和实例名。保留模型及状态以验证本机解析。
    return [dict(row, title="本机会话", project="只读验证", step="") for row in rows]


class Meter:
    """只统计本测试进程和独立 WebView2 环境，不混入其他窗口的用量。"""
    def __init__(self, window, *, live=False):
        from System import Action

        def collect():
            browser = window.native.webview.CoreWebView2
            self.pids = {os.getpid()}
            self.pids.update(int(p.ProcessId) for p in browser.Environment.GetProcessInfos())

        self.collect = Action(collect)
        self.invoke = window.native.Invoke
        self.js = window.evaluate_js
        self.live = live
        self.renderer = app.panel_renderer()
        self.counters = None
        self.vram = None
        try:
            self.counters = app.Counters()
            self.vram = app.pdh.AddEnglishCounter(
                self.counters.q, r"\GPU Process Memory(*)\Dedicated Usage")
        except app.pdh.error:
            pass

    def close(self):
        if self.counters:
            self.counters.close()

    def resources(self):
        cpu = {}
        private = 0
        for pid in self.pids:
            try:
                h = app.win32api.OpenProcess(app.con.PROCESS_QUERY_INFORMATION | app.con.PROCESS_VM_READ,
                                             False, pid)
                try:
                    times = app.proc.GetProcessTimes(h)
                    cpu[pid, times["CreationTime"]] = (times["KernelTime"] + times["UserTime"]) / 1e7
                    private += app.proc.GetProcessMemoryInfo(h)["PagefileUsage"]
                finally:
                    h.Close()
            except app.win32api.error:
                continue
        assert len(cpu) > 1
        return cpu, private / 2**20

    def gpu(self):
        if not self.counters:
            return None, None
        pdh = app.pdh
        try:
            pdh.CollectQueryData(self.counters.q)
            values = pdh.GetFormattedCounterArray(self.counters.gpu, pdh.PDH_FMT_DOUBLE)
        except (pdh.error, pdh.counter_status_error):
            return None, None
        names = tuple(f"pid_{pid}_" for pid in self.pids)
        graphics, compute, _ = app.gpu_usage({k: v for k, v in values.items() if k.startswith(names)})
        dedicated = None
        if self.vram is not None:
            try:
                counts = pdh.GetFormattedCounterArray(self.vram, pdh.PDH_FMT_DOUBLE)
                usage = [v for k, v in counts.items() if k.startswith(names)]
                if usage:
                    dedicated = sum(usage) / 2**20
            except (pdh.error, pdh.counter_status_error):
                pass
        return max((x for x in (graphics, compute) if x is not None), default=None), dedicated

    def sample(self, name, seconds, *, static=False):
        time.sleep(.7)
        self.invoke(self.collect)
        assert len(self.pids) > 1
        self.gpu()
        self.js("void resetSample()")
        start, mem = self.resources()
        then = time.monotonic()
        gpu = []
        dedicated = []
        memory = [mem]
        while time.monotonic() - then < seconds:
            time.sleep(min(2, max(.01, seconds - (time.monotonic() - then))))
            load, vram = self.gpu()
            if load is not None:
                gpu.append(load)
            if vram is not None:
                dedicated.append(vram)
            end, mem = self.resources()
            memory.append(mem)
        duration = time.monotonic() - then
        times = sum(end[key]-start[key] for key in start.keys() & end.keys())
        data = self.js("({...window.sample,elapsed:(performance.now()-sample.start)/1000,"
                       "errors:window.failures,active:sessions.active.length,"
                       "agents:sessions.active.reduce((n,r)=>n+r.agents.length,0)})")
        # 绘制统计用页面自己的起止时间，排除读取计数器和跨进程通信的误差。
        rates = [round(count/data["elapsed"], 2) for count in data["counts"]]
        print(json.dumps(dict(phase=name, renderer=self.renderer, seconds=round(duration, 2), processes=len(end),
                              cpu_pct=round(100*times/duration/os.cpu_count(), 3),
                              gpu_pct=round(statistics.mean(gpu), 3) if gpu else None,
                              dedicated_mib=round(statistics.median(dedicated), 1) if dedicated else None,
                              peak_dedicated_mib=round(max(dedicated), 1) if dedicated else None,
                              private_mib=round(statistics.median(memory), 1),
                              start_mib=round(memory[0], 1), end_mib=round(mem, 1),
                              peak_mib=round(max(memory), 1), batches_per_second=round(data["frames"]/data["elapsed"], 2),
                              batch_ms=round(data["ms"]/max(1, data["frames"]), 2),
                              desk_fps=None if self.live else rates,
                              desks=data["desks"], active=data["active"], agents=data["agents"],
                              errors=data["errors"])), flush=True)
        assert not data["errors"], "页面脚本出错"
        if static:
            assert not data["desks"], "后台或静帧状态仍在绘制"
        data["desks_per_second"] = data["desks"] / data["elapsed"]
        data["rates"] = rates
        return data


def check_resize(js):
    """用固定样例跨过列数断点，验证重排不触发 ResizeObserver 循环。"""
    for width, columns in ((510, 2), (720, 3), (510, 2)):
        js(f"$('sessionStudio').style.width='{width}px'")
        wait_for(lambda: js(f"$('studioFloor').style.getPropertyValue('--cols')==='{columns}'"))
    js("$('sessionStudio').style.removeProperty('width')")
    assert js("!failures")


def check_cadence(meter, seconds):
    """固定样例的第二桌独自等待，第四桌主角思考、助手仍在工作。"""
    js = meter.js
    desks = "$('studioFloor').children"
    baseline = meter.sample("studio", seconds)
    assert baseline["agents"] == 12 and baseline["frames"] > 0
    rates = baseline["rates"]
    visible = js(f"Array.from({desks},d=>d.firstChild.width>0)")
    assert [r > 0 for r in rates] == visible, (rates, visible)
    assert visible[0] and visible[1] and 0 < rates[1] < .75 * rates[0], rates
    if visible[3]:
        assert rates[3] > 1.5 * rates[1], rates
    try:
        js(f"{desks}[0].dispatchEvent(new PointerEvent('pointerover',{{bubbles:true,pointerType:'mouse'}}))")
        focused = meter.sample("hover", min(seconds, 6))["rates"]
        assert focused[0] > 1.5 * rates[0] and focused[1] < .5 * focused[0], focused
    finally:
        js(f"{desks}[0].dispatchEvent(new PointerEvent('pointerout',{{bubbles:true,pointerType:'mouse'}}))")
    # 选中等待工位也能提速。详情展开后，原来可见的工位可能已经滚出视口。
    js(f"{desks}[1].click()")
    selected = meter.sample("selected", 3)["rates"]
    assert selected[1] > 2 * rates[1], selected
    js("$('studioClose').click()")
    return baseline


def set_motion(js, mode):
    js(f"""(()=>{{
        const select=$('studioMotionMode');
        select.value='{mode}';
        select.dispatchEvent(new Event('change'));
    }})()""")
    wait_for(lambda: app.read_studio_motion() == mode)


def check_changes(js, push):
    """通过测试跟踪器和桌面桥依次送入变化，避免操作任何真实任务。"""
    rows = fixture()
    if not js("immersive"):
        js("$('studioFocus').click()")
    assert js("immersive && !$('nav').offsetWidth && $('sessionCount').textContent.includes('12 位')")
    js("$('studioFloor').firstElementChild.click()")
    assert js("$('studioAgents').childElementCount===2")
    helpers = [dict(id=f"agent-{i}", model="gemini-test", origin="app_owned", status="pending")
               for i in range(4)]
    lead = rows[0]["agents"][0]
    push([dict(rows[0], agents=[lead, *helpers]), *rows[1:]])
    assert js("$('studioAgents').childElementCount===5 && $('studioFloor').firstElementChild.matches('.wide')")
    time.sleep(1.2)
    push([dict(rows[0], agents=[lead]), *rows[1:]])
    assert js("$('studioAgents').childElementCount===1 && !sessions.recent.length")
    push(None)
    assert js("""!!sessions.error && !$('studioMotion').disabled && $('studioFloor').childElementCount===5 &&
                 $('studioActivity').textContent==='同步中断' &&
                 [...$('studioFloor').children].every(d=>d.dataset.pose==='6')""")
    wait_for(lambda: js("""window.latest?.item.mode===6 && latest.item.heldAt!=null &&
                         latest.item.members.every(a=>a.mode===6 && a.heldAt!=null)"""))
    js("window.frozen=$('studioFloor').firstChild.firstChild.toDataURL();void 0")
    wait_for(lambda: js("frozen!==$('studioFloor').firstChild.firstChild.toDataURL()"))
    set_motion(js, "auto")
    assert js("$('studioMotion').disabled")
    time.sleep(.4)
    before = js("sample.desks")
    time.sleep(.6)
    assert js("sample.desks") == before
    push(rows)
    wait_for(lambda: js(f"!sessions.error && sample.desks>{before}"))
    set_motion(js, "continuous")
    completed = dict(rows[0], status="completed", ended=t3_sessions.utc_now())
    del completed["agents"]
    push([completed])
    assert js("!$('sessionEmpty').hidden && !$('studioAlerts').hidden && $('studioDetail').hidden")
    assert js("document.querySelectorAll('.studio-award').length===1")
    wait_for(lambda: js("window.award?.state.five!=null && award.state.members.length===2"))
    js("window.once=document.querySelector('.studio-award');void sessionRequest()")
    time.sleep(3.4)
    assert js("""once.isConnected && document.querySelectorAll('.studio-award').length===1 &&
                 $('sessionRecent').contains($('studioPlayback')) && $('studioMotion').offsetWidth>0""")
    js("window.after=once.toDataURL();void 0")
    wait_for(lambda: js("after!==once.toDataURL() && !award.interacting"))
    js("$('studioMotion').click()")
    wait_for(lambda: app.read_studio_motion() == "paused")
    time.sleep(.4)
    before = js("sample.desks")
    time.sleep(.7)
    assert js("sample.desks") == before
    js("$('studioMotion').click()")
    wait_for(lambda: js(f"sample.desks>{before} && award.state.five===null"))
    js("$('studioAlerts').click()")
    assert js("document.activeElement.dataset.run==='0'")
    js("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape'}))")
    assert js("!immersive && $('nav').offsetWidth>0 && !failures")
    js("$('sessionView').children[1].click()")
    assert js("!renderers && !once.isConnected && !$('studioPlayback').offsetWidth")
    js("$('sessionView').children[2].click()")
    wait_for(lambda: js("""award.canvas.isConnected && award.canvas.width>0 && award.state.five===null &&
                         award.state.start<0 && award.state.members.length===2"""))
    print(json.dumps(dict(lifecycle="ok", recovery="ok", immersive="ok")), flush=True)


def check_matcher(js):
    """直接核对内联匹配器，避免均衡分配碰巧选中预期工位。"""
    cases = [
        ("keyboard", dict(title="修复视频剪辑软件的闪退", project="影音视频", activity="搜索资料")),
        ("paint", dict(title="给播客画张封面", project="音频工作室")),
        ("rover", dict(title="在 Blender 里校核齿轮的装配间隙")),
        ("orbit", dict(title="给机器人做三维模型", step="研究电机选型方案")),
        ("research", dict(title="对比视频压缩方案的优缺点")),
        ("office", dict(title="把调研结果写成项目汇报", project="竞品调研")),
        ("media", dict(title="把产品渲染图剪成短片")),
        ("analysis", dict(title="统计每个视频的播放量", project="视频平台")),
        ("analysis", dict(title="分析新版本的崩溃率", project="软件开发", activity="执行命令")),
        ("analysis", dict(title="画一个季度营收折线图")),
        ("keyboard", dict(title="修复更新后应用崩溃的问题")),
        ("keyboard", dict(title="继续", step="定位内存泄漏")),
        ("analysis", dict(title="报表", step="整理销售额同比变化")),
        ("paint", dict(title="换个颜色", project="插画素材")),
        ("research", dict(title="查下出处", activity="搜索资料")),
        ("orbit", dict(title="ＢＬＥＮＤＥＲ_scene")),
        ("office", dict(title="Proofread the recording notes")),
        ("keyboard", dict(title="加入数据库接口", step="修复请求超时", project="视频录制")),
        # 标签可带日期、组名或括号。通用标签不能压过具体任务。
        ("keyboard", dict(title="0314｜修复｜设置菜单在窄屏下被遮挡")),
        ("keyboard", dict(title="【优化】首页加载速度")),
        ("keyboard", dict(title="客户端|修复|按钮 UI 错位")),
        ("paint", dict(title="【优化】设置界面布局与排版", step="Verify builds and tests")),
        ("paint", dict(title="设计｜构建 UI / UX 规范站", project="demo-threejs")),
        ("paint", dict(title="人物组｜V017 群体外观与造型设计")),
        ("research", dict(title="0512 | 探索 | 核对提示词规范", project="blender-assets")),
        ("office", dict(title="发布｜起草版本更新公告", project="sample-launcher")),
        ("office", dict(title="排版需求文档")),
        ("orbit", dict(title="动作组｜V012 动作库和动画衔接", project="sample-game")),
        ("rover", dict(title="设计｜校核车架受力", project="ui_design")),
        ("media", dict(title="修复｜对齐采访字幕时间码", project="client")),
        ("analysis", dict(title="研究｜统计每个版本的崩溃率", project="game")),
        ("keyboard", dict(title="再次打包", project="product_Launcher")),
        ("orbit", dict(title="调整相机", project="viewer-threejs")),
        ("keyboard", dict(title="修复｜弹窗", project="资料库")),
        ("paint", dict(title="设计｜界面", project="资料库")),
        (None, dict(title="再次打包")),
        (None, dict(title="调整相机")),
        (None, dict(title="优化｜继续", project="sample_Launcher", activity="执行命令")),
        (None, dict(title="设计｜待补充", project="ui_design")),
        (None, dict(title="编程和排版两项任务")),
        (None, dict(title="换个颜色")),
        (None, dict(title="查下出处")),
        (None, dict(title="模拟一下", project="视频剪辑", activity="执行命令")),
        (None, dict(title="继续", project="代码", activity="修改文件", body="翻译会议纪要")),
        (None, dict(title="视频 视频 视频 和 文档", activity="思考中")),
        (None, dict(title="重构代码并翻译邮件", project="后端开发", activity="修改文件")),
        (None, dict(title="素材", step="素材", project="素材")),
        (None, dict(title="调整大语言模型", project="Blender")),
        (None, dict(title="unity of purpose")),
        (None, dict(title=None, step=42, project=[], activity="搜索资料")),
    ]
    rows = json.dumps([row for _, row in cases], ensure_ascii=False)
    actual = js("(() => {const {match}=createStudioMatcher();return " + rows +
                ".map(row=>match(row)||'none')})()")
    assert len(actual) == len(cases)
    for (expected, row), result in zip(cases, actual):
        assert result == (expected or "none"), (row, expected, result)
    print(json.dumps(dict(matcher="ok", cases=len(cases))), flush=True)


def check_themes(js, push):
    """按本机桥的 revision 送入快照，检查一次性交接、换座、静帧与恢复。"""
    rows = fixture()
    pair = dict(rows[0], id="pair", run="pair")
    lead, helper = pair["agents"]
    solo = dict(pair, agents=[lead])
    pending = dict(pair, agents=[lead, dict(helper, status="pending")])

    def themes():
        return js("""Object.fromEntries(Array.from($('studioFloor').children,
                  el=>[el.dataset.run,el.dataset.theme]))""")

    def inspect(expr):
        wait_for(lambda: js("window.latest?.canvas?.isConnected && (" + expr + ")"))

    push([])
    push([pair])
    assert themes() == {"pair": "keyboard"}
    inspect("latest.item.members.length===2")
    push([solo])
    inspect("latest.item.members.length===1 && !latest.item.relay")
    push([pair])
    inspect("latest.item.members.length===2 && !latest.item.relay")
    assert js("sessions.recent.length===1")
    push([])
    push(rows[:3])
    three = set(themes().values())
    assert len(three) == 3 and "keyboard" not in three
    push([])
    plain = [dict(rows[i % len(rows)], id=f"plain-{i}", run=f"plain-{i}") for i in range(8)]
    push(plain)
    assert len(set(themes().values())) == 8
    push([])
    jobs = {"keyboard": "调试代码", "paint": "绘制海报", "rover": "齿轮装配",
            "orbit": "Blender 建模", "research": "文献调研", "office": "合同排版",
            "media": "剪辑视频", "analysis": "数据清洗"}
    named = [dict(rows[-1], id=f"task-{i}", run=f"task-{i}", title=title)
             for i, title in enumerate(jobs.values())]
    push(named)
    expected = dict(zip((row["run"] for row in named), jobs))
    assert themes() == expected
    push([dict(row, title="换标题", step="重构代码") for row in reversed(named)])
    assert themes() == expected
    push([])
    # 同项目的不同任务分开判断，重复主题无配额，新增轮次也可以继续使用已有主题。
    batch = [
        ("orbit", "吉祥物的造型与建模风格", "宠物设计"),
        ("research", "0406｜探索｜评估提示词规范工具", "blender-demo"),
        ("office", "角色系统｜组长协调与开组讨论", "模拟项目"),
        ("research", "0405｜研究｜角色模型和旧资产退役", "模拟项目"),
        ("keyboard", "角色系统｜V023 群体行为和智能仿真", "模拟项目"),
        ("keyboard", "角色系统｜V024 战斗交互及攻击机制", "模拟项目"),
        ("keyboard", "0406｜修复｜排查 UI 错位和响应式问题", "桌面工具"),
        ("paint", "0406｜设计｜构建整套 UIUX 规范浏览站", "viewer-threejs"),
        ("keyboard", "工作室角色与工位实施和实机验证", "桌面工具"),
        ("paint", "0405｜优化｜定位通用文本按钮 UI", "sample_Launcher"),
        ("keyboard", "0406｜发布｜定位测试服安装包和检查更新", "sample_Launcher"),
    ]
    tasks = [dict(solo, run=f"batch-{i}", id=f"batch-{i}", title=title, project=project)
             for i, (_, title, project) in enumerate(batch)]
    expected = {row["run"]: job[0] for row, job in zip(tasks, batch)}
    push(tasks[:-1])
    assert themes() == {row["run"]: expected[row["run"]] for row in tasks[:-1]}
    push(tasks)
    assert themes() == expected
    push([dict(row, title="调研新方案", activity="计划", step="查找相关资料") for row in reversed(tasks)])
    assert themes() == expected
    push([])
    print(json.dumps(dict(same_themes="ok", tasks=len(tasks))), flush=True)
    # 双人首桌偏好、空闲主题均不能挤掉有依据的候选。相同的两项任务分在这两类中。
    mixed_pair = dict(pair, title="视频和文档")
    push([mixed_pair])
    initial = themes()["pair"]
    assert initial in ("media", "office")
    push([mixed_pair, dict(solo, title="视频和文档", id="also", run="also")])
    assert themes()["pair"] == initial and set(themes().values()) == {"media", "office"}
    push([])
    # 先分配明确任务，即使它排在有歧义的会话之后。
    push([mixed_pair, dict(solo, title="剪辑视频", id="film", run="film")])
    assert themes() == {"pair": "office", "film": "media"}
    push([])
    # 通过正式快照验证项目和活动进入分配逻辑，已有工位在后续更新时保持不变。
    mixed = [dict(pair, title="调整灯光", project="Blender", activity="执行中"),
             dict(rows[2], title="查找出处", activity="搜索资料"),
             dict(rows[3], title="给视频设计封面", project="视频平台")]
    push(mixed)
    assert themes() == {"pair": "orbit", "2": "research", "3": "paint"}
    push([dict(row, title="统计播放量", activity="计划", project="数据分析", step="清理重复行")
          for row in mixed])
    assert themes() == {"pair": "orbit", "2": "research", "3": "paint"}
    push([])
    # 计划只用于初次匹配，真实成员变化不改变工位，也不合成补位成员。
    for key in ("research", "office", "media", "analysis"):
        task = dict(rows[-1], run="check-" + key, title="本轮任务", step=jobs[key])
        for count in (1, 3, 4, 2, 1):
            push([dict(task, agents=task["agents"][:count])])
            inspect(f"latest.item.theme==='{key}' && latest.item.members.length==={count}")
            assert themes() == {task["run"]: key}
        push([dict(task, activity="等你答复")])
        inspect("latest.item.mode===2 && latest.item.members.slice(1).every(p=>p.heldAt==null)")
        push([dict(task, agents=[lead, dict(helper, status="waiting")])])
        inspect("latest.item.mode===0 && latest.item.members[1]?.heldAt!=null")
        push([])
    assert js("!failures && sessions.recent.length===1")
    push([])
    push([solo])
    first = themes()["pair"]
    push([pending])
    inspect("latest.item.members[1]?.mode===1 && !latest.item.relay")
    push([pair])
    inspect("latest.item.relay?.id==='0-1' && latest.item.members[1].helper")
    start = js("latest.item.relay.start")
    js("void resetSample()")
    time.sleep(1)
    assert js("sample.counts[0]") >= 16, "接卡未提速"
    push([dict(pair, title="换标题", activity="执行命令")])
    assert js("latest.item.relay.start") == start
    push([dict(pair, activity="等你答复")])
    inspect("latest.item.mode===2 && !latest.item.relay && !latest.item.members[1].mode")
    js("$('studioWait').click()")
    assert js("!$('studioDetail').hidden && $('studioPlan').hidden && $('studioOpen')===document.activeElement")
    js("$('studioClose').click()")
    push([pair])
    inspect("!latest.item.mode && !latest.item.relay")
    replacement = dict(pair, agents=[lead, dict(helper, id="new", origin="app_owned")])
    push([replacement])
    inspect("latest.item.relay?.id==='new'")
    push([solo])
    inspect("!latest.item.relay && latest.item.members.length===1")
    assert themes()["pair"] == first
    push(None)
    push([dict(pair, agents=[lead, dict(helper, id="after-error")])])
    inspect("latest.item.members[1]?.id==='after-error' && !latest.item.relay")
    js("$('studioMotion').click()")
    push([dict(pair, agents=[lead, dict(helper, id="paused")])])
    inspect("latest.item.members[1]?.id==='paused' && !latest.item.relay")
    js("$('studioMotion').click()")
    inspect("!latest.item.relay")
    for count in range(2, 5):
        prior = themes()
        push([pair, *rows[1:count]])
        current = themes()
        assert prior.items() <= current.items() and len(set(current.values())) == count
    push([*reversed(rows[1:4]), pair])
    assert themes() == current
    js("$('sessionView').children[1].click();$('sessionView').children[2].click()")
    wait_for(lambda: js("renderers===1"))
    assert themes() == current
    # 20 张宽桌往返滚动，只给可见工位保留像素缓冲。
    many = [dict(rows[-1], id=f"big-{i}", run=f"big-{i}") for i in range(20)]
    push(many)
    wait_for(lambda: js("$('studioFloor').lastElementChild.firstChild.width===0"))
    for target, other in (("last", "first"), ("first", "last")):
        js("$('studioFloor').scrollTop=" + ("1e6" if target == "last" else "0"))
        wait_for(lambda: js(f"""$('studioFloor').{other}ElementChild.firstChild.width===0 &&
                                 $('studioFloor').{target}ElementChild.firstChild.width>0"""))
    assert js("!failures && sessions.recent.length===1")
    push([])
    js("document.querySelector('.session-dismiss').click()")
    wait_for(lambda: js("!sessions.recent.length && !document.querySelector('.studio-award')"))
    wait_for(lambda: js("!renderers"))
    completed = [dict(row, status="completed", ended=t3_sessions.utc_now()) for row in many[:4]]
    push(completed)
    assert js("""(()=>{
        const clear=$('sessionClear').getBoundingClientRect(), motion=$('studioPlayback').getBoundingClientRect();
        return $('sessionAlerts').childElementCount===4 && clear.width>0 && motion.width>0 &&
            (motion.right<=clear.left || motion.top>=clear.bottom);
    })()"""), "完成提醒的清理按钮与动画控件重叠"
    js("$('sessionClear').click()")
    wait_for(lambda: js("""$('sessionRecent').hidden && $('sessionBadge').hidden &&
        !$('sessionAlerts').childElementCount && !sessions.recent.length && !renderers"""))
    js("$('sessionView').children[1].click()")
    print(json.dumps(dict(themes="ok", arrivals="ok", interrupts="ok", scrolling="ok")), flush=True)


def check_sizes(window, meter, seconds):
    """沿用面板逻辑尺寸，在不同 DPI 下核对实际可见桌数。"""
    hwnd = window.native.Handle.ToInt64()
    js = window.evaluate_js
    for width, height in ((600, 800), (1060, 800), (1570, 925), (640, 840), (1830, 990)):
        ratio = js("devicePixelRatio")
        app.gui.SetWindowPos(hwnd, 0, 25, 25, round(width * ratio), round(height * ratio),
                             app.con.SWP_NOACTIVATE | app.con.SWP_NOZORDER)
        time.sleep(.65)
        if width == 600:
            check_cadence(meter, seconds)
        elif width in (1060, 1830):
            wait_for(lambda: js("Array.from($('studioFloor').children).every(d=>d.firstChild.width>0)"))
            print(json.dumps(dict(size=[width, height], scale=ratio,
                                  viewport=js("[innerWidth,innerHeight]"))), flush=True)
            data = meter.sample(f"{width}x{height}", seconds)
            assert data["agents"] == 12 and len(data["rates"]) == 5 and min(data["rates"]) > 0
            assert data["rates"][1] < .75 * data["rates"][3], data["rates"]
    assert js("$('studioMotionMode').value==='continuous'")
    set_motion(js, "smooth")
    smooth = meter.sample("smooth", seconds)["rates"]
    assert smooth[0] > 11 and 5 < smooth[1] < smooth[0], smooth
    js("$('studioMotion').click();$('studioMotion').click()")
    wait_for(lambda: app.read_studio_motion() == "smooth")
    assert js("$('studioMotionMode').value==='smooth'")
    set_motion(js, "continuous")
    # 逐步叠加条件，验证交互提速也不能突破负载上限。
    load = {"调度模式": "渲染"}
    # 桌面桥在窗口启动时已绑定 read_status。让后续定时刷新也返回同一组模拟负载。
    base_reading = reading
    with patch(__name__ + ".reading", lambda: dict(base_reading(), **load)):
        js("""$('studioFloor').firstChild.dispatchEvent(
            new PointerEvent('pointerover',{bubbles:true,pointerType:'mouse'}))""")
        for name, cap, extra in (("render", 6, {}), ("protected", 4, {"状态": "高负载保护"}),
                                 ("danger", 3, {"风险等级": "危险"}), ("critical", 2, {"风险等级": "极危"})):
            load.update(extra)
            js(f"Object.assign(current,{json.dumps(load)});render()")
            data = meter.sample(name, seconds)
            assert data["limits"] == [cap], data["limits"]
            rates = data["rates"]
            assert min(rates) > 0 and max(rates) <= cap + .5 and rates[0] >= cap - 1, rates
        set_motion(js, "smooth")
        assert 0 < max(meter.sample("smooth-critical", 3)["rates"]) <= 2.5
        set_motion(js, "auto")
        meter.sample("auto-static", 5, static=True)
        assert js("!renderers && $('studioMotion').disabled")
        set_motion(js, "continuous")
        wait_for(lambda: js("renderers===1 && sample.desks>0"))
        js("testMotion.matches=true;void testMotion.dispatchEvent(new Event('change'))")
        meter.sample("reduced-motion", 3, static=True)
        assert js("$('studioMotion').disabled")
        js("testMotion.matches=false;void testMotion.dispatchEvent(new Event('change'))")
        wait_for(lambda: js("!$('studioMotion').disabled && sample.desks>0"))


def check_layouts(window, meter, push, seconds):
    """用合成会话实测多桌全览、独立偏好和滚动降级。"""
    js = meter.js
    ratio = js("devicePixelRatio")
    app.gui.SetWindowPos(window.native.Handle.ToInt64(), 0, 25, 25, round(1120*ratio), round(820*ratio),
                         app.con.SWP_NOACTIVATE | app.con.SWP_NOZORDER)
    js("""setImmersive(false);$('studioLayout').click();$('layoutColumns').children[2].click();
          $('layoutPresets').children[2].click();$('layoutClose').click();setImmersive(true);
          $('layoutModes').lastElementChild.click()""")
    wait_for(lambda: (app.read_studio_layout() or {}).get("immersive", {}).get("mode") == "fit")
    normal = app.read_studio_layout()["normal"]
    assert normal == dict(mode="fixed", columns=3, zoom=70, labels="auto"), normal
    base = fixture()[0]
    for count in (12, 20, 30, 36):
        rows = [dict(base, run=f"d{i}", id=f"d{i}", title=f"样例 {i+1}", agents=base["agents"][:1])
                for i in range(count)]
        push(rows)
        wait_for(lambda: js(f"""$('studioFloor').childElementCount==={count} &&
            Array.from($('studioFloor').children).every(d=>d.firstChild.width>0)"""))
        time.sleep(2)
        assert js("""(f=>f.scrollWidth===f.clientWidth && f.scrollHeight===f.clientHeight &&
                   f.getBoundingClientRect().bottom<=innerHeight+1)($('studioFloor'))"""), js("$('layoutResult').textContent")
        sample = meter.sample(f"fit-{count}", seconds)
        assert len(sample["rates"]) == count and min(sample["rates"]) > 0, sample["rates"]
    js("window.firstDesk=$('studioFloor').firstElementChild;firstDesk.click()")
    wait_for(lambda: js("!$('studioPreview').hidden && $('studioPreview').width>0"))
    js("$('studioClose').click();setImmersive(false)")
    assert js("""$('layoutZoom').value==='70' && $('layoutColumns').children[2].ariaPressed==='true'
              && firstDesk===$('studioFloor').firstElementChild""")
    js("""firstDesk.dispatchEvent(new WheelEvent('wheel',{bubbles:true,ctrlKey:true,deltaY:-100}))""")
    assert js("$('layoutZoom').value==='75'")
    js("document.dispatchEvent(new KeyboardEvent('keydown',{ctrlKey:true,key:'0'}))")
    assert js("$('layoutZoom').value==='100'")
    js("$('layoutColumns').lastElementChild.click();$('sessionStudio').style.width='380px'")
    wait_for(lambda: js("$('studioFloor').style.getPropertyValue('--cols')==='3'"))
    assert js("""(f=>f.scrollWidth===f.clientWidth && f.scrollHeight>f.clientHeight)($('studioFloor'))""")
    js("$('layoutRemember').click()")
    wait_for(lambda: app.read_studio_layout() is False)
    js("$('sessionStudio').style.removeProperty('width');setImmersive(true)")
    team = fixture()[-1]["agents"]
    push([dict(row, agents=team) if i % 3 == 2 else row for i, row in enumerate(rows)])
    js("""$('layoutColumns').children[4].click();$('layoutPresets').children[1].click();
          $('studioFloor').children[20].click()""")
    # 四人桌跨两列，与普通工位共用信息条基线。缩放和重排不能丢失当前选中项。
    assert js("""(()=>{
        const floor=$('studioFloor'), selected=floor.children[20];
        const inView=()=>{
            const a=selected.getBoundingClientRect(),b=floor.getBoundingClientRect();
            return a.top>=b.top-1 && a.bottom<=b.bottom+1;
        };
        const aligned=()=>{
            const tops=new Map();
            for(const desk of floor.children){
                const y=desk.querySelector('.desk-label').getBoundingClientRect().top;
                if(Math.abs((tops.get(desk.offsetTop)??y)-y)>1)return false;
                tops.set(desk.offsetTop,y);
            }
            return floor.scrollWidth===floor.clientWidth;
        };
        if(!inView() || !aligned())return false;
        $('layoutColumns').children[1].click();
        for(const preset of $('layoutPresets').children){
            preset.click();
            if(!inView() || !aligned())return false;
        }
        floor.scrollTop=0;
        $('layoutPresets').children[4].click();
        return floor.scrollTop===0;
    })()"""), "混排标签错位或缩放后工位定位错误"
    js("$('studioClose').click();setImmersive(false);$('layoutReset').click()")
    app.gui.SetWindowPos(window.native.Handle.ToInt64(), 0, 25, 25, round(540*ratio), round(550*ratio),
                         app.con.SWP_NOACTIVATE | app.con.SWP_NOZORDER)
    wait_for(lambda: js("innerWidth<600 && innerHeight<600"))
    js("""$('layoutColumns').firstElementChild.click();$('layoutPresets').lastElementChild.click();
          $('studioFloor').scrollTop=0;document.body.scrollTop=0""")
    wait_for(lambda: js("$('studioFloor').firstElementChild.offsetHeight+12<=$('studioFloor').clientHeight"))
    js("$('studioLayout').click()")
    assert js("""(()=>{
        const panel=$('layoutPanel').getBoundingClientRect();
        const tools=$('studioLayout').parentElement.getBoundingClientRect();
        return panel.height>0 && panel.top>=$('windowBar').getBoundingClientRect().bottom &&
            panel.bottom<=innerHeight && (panel.top>=tools.bottom || panel.bottom<=tools.top);
    })()"""), "小窗布局菜单遮挡工具栏或超出窗口"
    js("$('layoutClose').click()")
    assert js("!failures")


def exercise(window, args, push):
    js = window.evaluate_js
    hwnd = window.native.Handle.ToInt64()
    app.gui.ShowWindow(hwnd, app.con.SW_SHOWNOACTIVATE)
    wait_for(lambda: js("!paused && sessions?.ready && !bad"))
    # 只在测试页面计时，不修改正式面板的绘制函数。
    js("""(()=>{
        window.failures=0;window.renderers=0;
        addEventListener('error',()=>failures++);
        const logError=console.error;
        console.error=(...args)=>{failures++;logError(...args)};
        addEventListener('unhandledrejection',()=>failures++);
        const factory=createStudioArt;
        let indices;
        window.resetSample=()=>{
            const desks=Array.from($('studioFloor').children);
            indices=new WeakMap(desks.map((d,i)=>[d.firstElementChild,i]));
            window.sample={start:performance.now(),frames:0,desks:0,ms:0,last:-1,counts:desks.map(()=>0),limits:[]};
        };
        resetSample();
        createStudioArt=()=>{
            const renderer=factory(), paint=renderer.paintStation, dispose=renderer.dispose;
            renderers++;
            renderer.dispose=()=>{dispose();renderers--};
            renderer.paintStation=(canvas,item,t)=>{
                if(window.inspectDesk && canvas.closest('.studio-desk'))window.latest={canvas,item};
                const before=performance.now();
                const interacting=paint(canvas,item,t);
                if(canvas.classList.contains('studio-award'))window.award={canvas,state:item,interacting};
                sample.ms+=performance.now()-before;
                const i=indices.get(canvas);
                if(i!==undefined)sample.counts[i]++;
                if(sample.last!==t){
                    sample.frames++;sample.last=t;
                    const cap=studioFpsLimit();
                    if(sample.limits.at(-1)!==cap)sample.limits.push(cap);
                }
                sample.desks++;
                return interacting;
            };
            return renderer;
        };
        navigate('sessions');
        // 固定样例只接受测试合成的指针事件，避免窗口恰好在实际光标下方。
        for(const type of ['pointerover','pointerout']){
            $('studioFloor').addEventListener(type,event=>{
                if(event.isTrusted)event.stopImmediatePropagation();
            },true);
        }
    })()""")
    meter = Meter(window, live=args.live)
    try:
        if not args.live and not args.soak:
            meter.sample("grouped", 5, static=True)
            # 在独立面板内模拟焦点，不从用户当前使用的窗口抢焦点。
            js("""(()=>{
                document.hasFocus=()=>true;
                window.testMotion=Object.assign(new EventTarget(),{matches:false});
                const media=window.matchMedia;
                window.matchMedia=q=>q.includes('prefers-reduced-motion')?testMotion:media.call(window,q);
            })()""")
        js("$('sessionView').children[2].click()")
        wait_for(lambda: js("!sessions.active.length || sample.desks>0"))
        if args.immersive:
            js("$('studioFocus').click()")
            assert js("immersive && !document.querySelector('aside').offsetWidth")
        time.sleep(3)
        if args.layouts:
            check_layouts(window, meter, push, args.seconds)
            return
        if args.sizes:
            check_sizes(window, meter, args.seconds)
            return
        if args.live or args.soak:
            remaining = args.seconds
            while remaining:
                duration = min(60, remaining)
                data = meter.sample("live" if args.live else "soak", duration)
                if args.soak:
                    assert data["frames"] and data["agents"] == 12, "固定场景未持续绘制"
                assert js("!sessions.error && $('studioFloor').childElementCount===sessions.active.length")
                assert js("renderers>=0 && renderers<=1")
                remaining -= duration
            return
        result = check_cadence(meter, args.seconds)
        if not args.immersive and args.idle:
            js("""(()=>{
                document.hasFocus=()=>false;
                const room=$('sessionStudio'), matches=room.matches.bind(room);
                room.matches=selector=>selector!==':hover' && matches(selector);
                window.dispatchEvent(new Event('blur'));
            })()""")
            time.sleep(15)
            idle = meter.sample("idle", args.idle)
            assert 0 < idle["desks_per_second"] < result["desks_per_second"], "闲置工位未降频"
            assert 0 < max(idle["rates"]) < .7 * result["rates"][0], idle["rates"]
            js("delete $('sessionStudio').matches;document.hasFocus=()=>true;void dispatchEvent(new Event('focus'))")
            resumed = meter.sample("resumed", 3)
            assert resumed["rates"][0] > 1.5 * idle["rates"][0], resumed["rates"]
            assert resumed["desks_per_second"] > idle["desks_per_second"], "重新聚焦后未恢复绘制频率"
        js("$('studioMotion').click()")
        time.sleep(.4)
        js("window.stillImage=$('studioFloor').querySelector('canvas').toDataURL();void 0")
        meter.sample("paused", 7, static=True)
        assert js("!renderers"), "暂停后没有释放离屏资源"
        assert js("stillImage===$('studioFloor').querySelector('canvas').toDataURL()"), "暂停后静帧发生变化"
        js("delete window.stillImage")
        js("$('studioMotion').click()")
        wait_for(lambda: js("renderers===1 && sample.desks>0"))
        app.gui.ShowWindow(hwnd, app.con.SW_SHOWMINNOACTIVE)
        wait_for(lambda: js("paused"))
        meter.sample("minimized", 6, static=True)
        assert js("!renderers")
        app.gui.ShowWindow(hwnd, app.con.SW_SHOWNOACTIVATE)
        wait_for(lambda: js("!paused && sample.desks>0"))
        js("$('sessionView').children[1].click()")
        meter.sample("list", 4, static=True)
        assert js("!renderers")
        js("$('sessionView').children[2].click()")
        wait_for(lambda: js("sample.desks>0"))
        check_resize(js)
        js("window.inspectDesk=true")
        check_changes(js, push)
        check_matcher(js)
        check_themes(js, push)
    finally:
        meter.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=30, help="工作室持续观察秒数")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--live", action="store_true", help="只读本机 T3 会话，报告只含汇总值")
    source.add_argument("--soak", action="store_true", help="持续观察固定样例，每分钟输出汇总")
    source.add_argument("--sizes", action="store_true", help="测量普通、大窗口、负载降频与静帧")
    source.add_argument("--layouts", action="store_true", help="验证多桌布局和缩放，测量 12 至 36 桌")
    parser.add_argument("--idle", type=int, default=0, help="追加普通视图失焦后的观察秒数")
    parser.add_argument("--immersive", action="store_true", help="在沉浸模式下观察")
    parser.add_argument("--renderer", choices=("default", "software"),
                        help="仅覆盖本次测试的面板渲染方式，默认沿用本机配置")
    args = parser.parse_args()
    if args.seconds < 3:
        parser.error("至少观察 3 秒")
    if args.sizes and args.immersive:
        parser.error("--sizes 仅用于普通视图")
    if args.idle and (args.idle < 3 or args.immersive or args.live or args.soak or args.sizes or args.layouts):
        parser.error("--idle 适用于普通视图的固定样例，至少观察 3 秒")
    inherited = os.environ.get(app.WEBVIEW_ARGUMENTS)
    if args.renderer and inherited is not None:
        parser.error("现有 WebView2 启动参数优先，无法指定测试渲染方式")
    errors = []
    tracker = t3_sessions.Tracker()
    original = t3_sessions.read_runs
    rows = fixture()
    polls = 0
    helpers = 0

    def read(*values):
        nonlocal polls, helpers
        if not args.live:
            if rows is None:
                raise OSError("模拟 T3 读取中断")
            return rows
        live = anonymous(original(*values))
        polls += 1
        helpers = max(helpers, sum(len(r["agents"]) - 1 for r in live if r["status"] != "completed"))
        return live

    def check(window):
        def push(next_rows):
            nonlocal rows
            rows = next_rows
            tracker.poll()
            revision = tracker.snapshot()["revision"]
            window.evaluate_js("void sessionRequest()")
            wait_for(lambda: window.evaluate_js(f"sessions.revision==={revision}"))

        try:
            assert window.events.loaded.wait(15), "面板加载超时"
            assert os.environ.get(app.WEBVIEW_ARGUMENTS) == inherited, "面板初始化参数未还原"
            exercise(window, args, push)
        except Exception as exc:
            errors.append(exc)
        finally:
            window.destroy()

    with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
        if args.renderer:
            config = Path(tmp) / "panel.json"
            config.write_text(json.dumps({"renderer": args.renderer}), encoding="utf-8")
            stack.enter_context(patch.object(app, "PANEL_PREFERENCES", config))
        for obj, key, value in (
            (app, "ROOT", Path(tmp)), (app, "STATUS", Path(tmp)/"status.json"),
            (app, "PANEL_TITLE", "LoadGuard · 工作室实机验证"),
            (app.DesktopPanel, "read_status", lambda self, since=None: reading()),
            (app.DesktopPanel, "save_schedule", lambda *a: {"error": "只读验证"}),
            (app.DesktopPanel, "open_session", lambda *a: False),
            (app.DesktopPanel, "session_sound", lambda self, enabled: self.read_sessions()),
            (t3_sessions, "read_runs", read), (app.gui, "FlashWindowEx", lambda *a: None),
        ):
            stack.enter_context(patch.object(obj, key, value))
        app.show_panel(check, tracker)
    if errors:
        raise errors[0]
    if args.live:
        print(json.dumps(dict(polls=polls, peak_helpers=helpers)))


if __name__ == "__main__":
    main()
