// 浮卡和工位共用状态分类。
function sessionPose(activity){
 if(activity?.startsWith('等你'))return 2;
 if(activity==='执行异常')return 3;
 if(['等待中','排队中','等待子任务'].includes(activity))return 5;
 if(['思考中','整理上下文','查找文件','搜索资料','准备中','启动中'].includes(activity))return 1;
 return 0;
}
// 桌面会话快照的另一种视图。数据读取、计时、完成提醒和跳转均由面板管理。
function createSessionStudio(openSession){
 'use strict';
 const root=$('sessionStudio'),floor=$('studioFloor'),room=root.querySelector('.studio-room');
 const detail=$('studioDetail'),motion=$('studioMotion'),wait=$('studioWait');
 const playback=$('studioPlayback'),modeSelect=$('studioMotionMode');
 const preview=$('studioPreview'),layoutControls=studioLayoutControls(room,layout);
 const reduced=matchMedia('(prefers-reduced-motion: reduce)');
 const desks=new Map(),visible=new Set(),targets=new WeakMap(),awards=new Map();
 const {themes,candidates}=createStudioMatcher();
 let art,selected=null,revision=null,shown=false,limit=Infinity,error=false;
 let preference=savedStudioMotion,previousMode='continuous',saving=false;
 let timer=0,frame=0,idleFrame=0,cols=0,waiting=[],skyVisible=false,previewVisible=false;
 let recycle=0,fullRateUntil=0,slowed=false,hovered=null,phase=0;
 const now=()=>performance.now()/1000;
 const stopped=()=>reduced.matches||preference==='paused'||preference==='auto'&&(limit!==Infinity||error);
 // 只有失焦且无人操作的普通视图降低刷新频率。保留真实时钟，不把动作整体放慢。
 function attention(){
  if(!shown)return;
  fullRateUntil=now()+15;
  if(slowed&&!stopped()){
   for(const desk of visible)desk.nextPaint=0;
   schedule();
  }
 }
 window.addEventListener('focus',attention);
 window.addEventListener('blur',attention);
 root.addEventListener('pointerenter',attention);
 root.addEventListener('pointerleave',attention);
 root.addEventListener('keydown',attention);
 function highlight(desk){
  if(!desk||!visible.has(desk)||stopped()||error||limit!==Infinity)return;
  desk.nextPaint=0;
  schedule();
 }
 // 桌内标题、计时和状态之间移动时不重置绘制时钟。触屏点击沿用选中状态。
 floor.addEventListener('pointerover',event=>{
  if(event.pointerType==='touch')return;
  const button=event.target.closest('.studio-desk');
  if(!button||button.contains(event.relatedTarget))return;
  hovered=desks.get(button.dataset.run);
  highlight(hovered);
 });
 floor.addEventListener('pointerout',event=>{
  if(hovered&&!hovered.button.contains(event.relatedTarget))hovered=null;
 });
 floor.addEventListener('pointercancel',()=>{hovered=null});
 function seedOf(id){
  let hash=0;
  for(const c of String(id))hash=(Math.imul(hash,31)+c.charCodeAt(0))>>>0;
  return hash%997;
 }
 // 工位跟随运行轮次。只分配新桌，已离开的轮次随 desk 一同释放。
 function assignThemes(rows){
  const fresh=rows.filter(row=>!desks.has(row.run));
  const assigned=new Map();
  if(!fresh.length)return assigned;
  const counts=new Map(themes.map(theme=>[theme,0]));
  let last;
  for(const {state} of desks.values()){
   last=state.theme;
   counts.set(last,counts.get(last)+1);
  }
  function take(row,theme){
   assigned.set(row.run,theme);
   counts.set(theme,counts.get(theme)+1);
   last=theme;
  }
  function balance(row,options){
   const least=Math.min(...options.map(theme=>counts.get(theme)));
   const choices=options.filter(theme=>counts.get(theme)===least);
   const others=choices.filter(theme=>theme!==last);
   const pool=others.length?others:choices;
   take(row,pool[seedOf(row.run)%pool.length]);
  }
  // 明确命中不限制同类桌数。多种主题均有依据时只在这些主题内选择。
  const ties=[],unknown=[];
  for(const row of fresh){
   const options=candidates(row);
   if(options.length===1)take(row,options[0]);
   else if(options.length)ties.push([row,options]);
   else unknown.push(row);
  }
  for(const [row,options] of ties)balance(row,options);
  if(!desks.size&&fresh.length<=2&&!counts.get('keyboard')){
   const pair=unknown.find(row=>row.agents?.length>1);
   if(pair)take(pair,'keyboard');
  }
  const fallback=desks.size||fresh.length>=4?themes:themes.filter(theme=>theme!=='keyboard');
  for(const row of unknown)if(!assigned.has(row.run))balance(row,fallback);
  return assigned;
 }
 // 角色外观只看本轮模型，不根据服务商、任务名或座位顺序猜测。
 function variant(model){
  const name=(model||'').trim().toLowerCase().split('/').pop();
  if(/^gemini(?:$|[\s.\d:_-])/.test(name))return 1;
  if(/^(?:gpt|chatgpt|codex|o[134])(?:$|[\s.\d:_-])/.test(name))return 0;
  return 2;
 }
 const agentStatus={running:'执行中',pending:'准备中',waiting:'等待中'};
 function showTeam(team,activity){
  const list=$('studioAgents');
  label('studioTeamCount',team.length>4?team.length+' 位 · 工位显示前 4 位':team.length+' 位');
  // 更新已有行，保留长名单的滚动位置。模型名只作为文本写入。
  while(list.childElementCount>team.length)list.lastElementChild.remove();
  team.forEach((agent,i)=>{
   let line=list.children[i];
   if(!line){
    line=document.createElement('li');
    line.innerHTML='<span></span><b></b><small></small>';
    list.append(line);
   }
   line.dataset.variant=variant(agent.model);
   put(line.firstChild,i===0?'主控':agent.origin==='app_owned'?'委派':'原生');
   put(line.children[1],agent.model||'模型未提供');
   put(line.lastChild,error?'同步中断':i===0?activity:agentStatus[agent.status]||'状态未知');
  });
 }
 function cancel(){
  clearTimeout(timer);
  cancelAnimationFrame(frame);
  cancelIdleCallback(idleFrame);
  timer=frame=idleFrame=0;
 }
 function dropCache(){
  clearTimeout(recycle);
  recycle=0;
  art?.dispose();
  art=null;
 }
 // 暂停或滚出可见区域时只回收离屏资源。短暂切换共用缓存，保留最后一帧和窗景。
 function deferRelease(){
  if(art&&!recycle)recycle=setTimeout(dropCache,4000);
 }
 function releaseArt(){
  dropCache();
  sky.width=0;
  delete room.dataset.cols;
 }
 function schedule(){
  if(!shown||frame||(!visible.size&&!skyVisible))return;
  cancel();
  frame=requestAnimationFrame(draw);
 }
 function rate(desk,t,idle,interacting,count){
  if(desk.finished)return t-desk.state.start<3.1?24:3;
  if(error)return 3;
  if(interacting||t<desk.state.ready)return count>12?10:24;
  if(idle)return count>20?2:4;
  const smooth=preference==='smooth';
  if(desk===hovered||desk===desks.get(selected))return smooth?24:20;
  const fps=count<=6?10:count<=12?8:count<=20?6:count<=30?4:Math.max(2,Math.floor(120/count));
  const target=smooth&&count<=12?fps*1.5:fps;
  return desk.state.members.some(person=>person.mode===0)?target:Math.min(smooth?8:5,target);
 }
 function sizeCanvas(desk){
  const {canvas,state}=desk,units=state.members.length===4?2:1;
  // 保留少量超采样。按 16 像素分档，拖动窗口时避免连续重建位图。
  const large=desk===desks.get(selected)&&!preview.hidden?preview.clientWidth/units:0;
  const pixels=Math.max(large,Math.min(canvas.clientWidth/units,canvas.clientHeight*266/156))*devicePixelRatio;
  const width=desk.finished?192:Math.min(426,Math.max(128,16*Math.ceil(pixels*1.2/16)));
  desk.resize=false;
  if(canvas.width===units*width)return;
  canvas.width=units*width;
  canvas.height=Math.round(width*156/266);
  desk.painted=false;
  desk.nextPaint=0;
 }
 function copyPreview(desk){
  const {canvas}=desk;
  if(preview.hidden||!canvas.width)return;
  if(preview.width!==canvas.width||preview.height!==canvas.height){
   preview.width=canvas.width;
   preview.height=canvas.height;
  }
  const ctx=preview.getContext('2d');
  ctx.globalCompositeOperation='copy';
  ctx.drawImage(canvas,0,0);
 }
 function draw(){
  idleFrame=frame=0;
  if(!shown)return;
  const t=now(),still=stopped();
  const idle=!still&&t>=fullRateUntil&&!immersive&&!document.hasFocus()&&!root.matches(':hover');
  let next=Infinity,started=false,pending=false;
  let count=visible.size;
  for(const award of awards.values())if(visible.has(award))count--;
  if(cols&&!root.hidden&&skyVisible&&room.dataset.cols!==String(cols)){
   (art??=createStudioArt()).panorama(sky,cols);
   room.dataset.cols=cols;
  }
  for(const desk of visible){
   const {canvas,state}=desk;
   // 首次出现的主题会生成材质。每批至少完成一桌，超过预算后让浏览器先响应输入。
   if(!canvas.width&&!desk.finished){
    if(started&&now()-t>.012){pending=true;continue}
    started=true;
   }
   if(!canvas.width||desk.resize)sizeCanvas(desk);
   if(desk.painted&&still)continue;
   if(!still&&desk.nextPaint>t+.008){
    next=Math.min(next,desk.nextPaint);
    continue;
   }
   // 静帧直接显示最终姿态，避免定格在入场或动作切换的中途。
   const interacting=(art??=createStudioArt()).paintStation(canvas,state,still?t+3.2:t);
   if(desk===desks.get(selected))copyPreview(desk);
   desk.painted=still;
   if(desk.painted)continue;
   // 多桌分四批错峰，渲染超时直接跳到当前动作，不补画积压帧。
   const fps=Math.min(limit,rate(desk,t,idle,interacting,count));
   const offset=count>6&&!desk.finished?desk.phase:0;
   desk.nextPaint=(Math.floor((t+.008)*fps-offset)+1+offset)/fps;
   next=Math.min(next,desk.nextPaint);
  }
  slowed=idle&&next!==Infinity;
  if(pending||next!==Infinity){
   clearTimeout(recycle);
   recycle=0;
   if(pending){
    idleFrame=requestIdleCallback(draw,{timeout:20});
    return;
   }
   // 给下一次屏幕刷新留出半帧，绘制耗时计入本轮间隔。
   timer=setTimeout(schedule,Math.max(0,(next-now())*1000-8));
  }else if(!desks.size)releaseArt();
  else deferRelease();
 }
 // 窄窗的详情会滚到工位下方。任意一处可见时共用同一张画布。
 function visibility(desk){
  if(!desk)return;
  if(desk.inView||desk===desks.get(selected)&&previewVisible&&!preview.hidden)visible.add(desk);
  else{
   visible.delete(desk);
   desk.canvas.width=0;
   desk.painted=false;
   desk.nextPaint=0;
  }
 }
 // 两层滚动区域（面板和工位）都可能裁掉角色，浏览器负责计算可见交集。
 const observer=new IntersectionObserver(entries=>{
  if(!shown)return;
  for(const entry of entries){
   const canvas=entry.target;
   if(canvas===sky)skyVisible=entry.isIntersecting;
   else if(canvas===preview){
    previewVisible=entry.isIntersecting;
    visibility(desks.get(selected));
   }else{
    const desk=targets.get(canvas);
    if(!desk)continue;
    desk.inView=entry.isIntersecting;
    visibility(desk);
   }
  }
  if(!visible.size){cancel();deferRelease()}
  schedule();
 });
 const sky=room.querySelector('canvas'),head=$('studioFocus').parentElement;
 let lastStart,lastPlan,lastHeight=0;
 function layout(){
  if(!shown||root.hidden)return;
  // 窗景与工位区等宽，不受工位换行、滚动条和内容高度影响。
  const w=room.clientWidth;
  const active=desks.get(selected);
  const anchor=floor.querySelector(':focus')||active?.button;
  // 只跟随当前可见的焦点或选中项，用户主动滚到别处后不拉回。
  // 窗口变矮时 CSS 会先于 resize 回调缩短可视区。
  const follow=anchor&&anchor.offsetTop+anchor.offsetHeight>floor.scrollTop&&
   anchor.offsetTop<floor.scrollTop+(lastHeight||floor.clientHeight);
  if(immersive)room.style.setProperty('--head-height',head.offsetHeight+'px');
  const options=layoutControls.current();
  room.dataset.layout=options.mode;
  if(!immersive&&options.mode==='fit'){
   // 扣除换行后的导航、工具和窗景。提醒区可单独滚过，不挤占全览空间。
   const top=floor.getBoundingClientRect().top+document.body.scrollTop-$('sessionRecent').offsetHeight;
   room.style.setProperty('--fit-height',Math.max(180,Math.floor(innerHeight-top-22))+'px');
  }
  const spans=Array.from(desks.values(),desk=>desk.state.members.length===4?2:1);
  const plan=planStudioLayout(w,parseFloat(getComputedStyle(floor).maxHeight),spans,options);
  floor.style.setProperty('--cols',plan.columns);
  floor.style.setProperty('--half',plan.size/2+'px');
  floor.style.setProperty('--row-height',Math.ceil(studioRowHeight(plan.size,plan.labels)+8)+'px');
  floor.dataset.labels=plan.labels;
  floor.classList.toggle('single',plan.columns===1);
  // 每格拆成两条网格轨道，末行可居中半格，不移动节点或改变 Tab 顺序。
  if(lastStart)lastStart.style.removeProperty('grid-column-start');
  lastStart=floor.children[plan.last];
  if(lastStart&&plan.offset)lastStart.style.gridColumnStart=plan.offset+1;
  const height=floor.clientHeight;
  if(follow&&(lastHeight!==height||lastPlan?.columns!==plan.columns||lastPlan.size!==plan.size||lastPlan.labels!==plan.labels)){
   // 只滚动工位区，不带动详情、菜单或整个窗口。
   const top=anchor.offsetTop-3,bottom=anchor.offsetTop+anchor.offsetHeight+3;
   if(top<floor.scrollTop)floor.scrollTop=top;
   else if(bottom>floor.scrollTop+height)floor.scrollTop=bottom-height;
  }
  lastPlan=plan;
  lastHeight=height;
  preview.hidden=!active||plan.size>=200;
  if(!preview.hidden){
   preview.style.aspectRatio=active.state.members.length===4?'532/156':'266/156';
   copyPreview(active);
  }
  visibility(active);
  layoutControls.render(plan);
  for(const desk of visible)if(!desk.finished)desk.resize=true;
  // 窗景按可用宽度独立绘制，避免拖动缩放滑块时反复重建。
  cols=w>=860?4:w>=565?3:2;
  schedule();
 }
 // 改列数也会改变工位区高度。将同一轮的尺寸通知合并，避免在观察回调内再次触发布局。
 let layoutFrame=0;
 function requestLayout(){
  if(!shown||layoutFrame)return;
  layoutFrame=requestAnimationFrame(()=>{
   layoutFrame=0;
   layout();
  });
 }
 const resize=new ResizeObserver(requestLayout);
 window.addEventListener('resize',requestLayout);
 function settle(){
  for(const desk of desks.values()){
   const {state}=desk;
   desk.nextPaint=0;
   state.relay=null;
   state.shift=null;
   state.withdraw=null;
   state.entry=state.start=state.ready=-10;
   for(const person of state.members)person.birth=person.start=person.greeting=-10;
  }
  for(const award of awards.values()){
   award.state.start=-10;
   award.state.five=null;
   award.nextPaint=0;
  }
 }
 function controls(reset=false){
  if(!shown)return;
  if(stopped())settle();
  else if(reset)for(const desk of visible)desk.nextPaint=0;
  modeSelect.value=preference;
  const manual=preference==='paused';
  motion.disabled=reduced.matches||!manual&&stopped();
  const action=reduced.matches?'跟随系统减少动态效果':motion.disabled?'自动节能已停绘':manual?'继续动画':'暂停动画';
  motion.setAttribute('aria-label',action);
  motion.dataset.hint=motion.disabled?action:action+' · 会话继续更新';
  modeSelect.dataset.hint=motion.disabled?action:preference==='auto'?'渲染、高负载或同步中断时静帧':
   manual?'仅暂停动画，会话继续更新':preference==='smooth'?'提高日常帧率，高负载时降频':'可见时持续播放，高负载时降频';
  markup('studioMotion',icon(stopped()?'play':'pause'));
  cancel();
  schedule();
 }
 async function chooseMode(value){
  if(preference===value)return;
  if(preference!=='paused')previousMode=preference;
  preference=value;
  hints.hide();
  controls(true);
  panelMotion.play(motion.firstElementChild,'accent');
  // 异步桌面桥串行写入，避免快速切换时旧选择覆盖新选择。
  if(saving)return;
  saving=true;
  let requested,ok;
  do{
   requested=preference;
   try{ok=await window.pywebview.api.save_studio_motion(requested)}
   catch{ok=false}
  }while(requested!==preference);
  saving=false;
  const message='动画偏好保存失败，仅本次有效。';
  if(!ok||$('sessionAction').textContent===message)label('sessionAction',ok?'':message);
 }
 modeSelect.onchange=()=>chooseMode(modeSelect.value);
 motion.onclick=()=>chooseMode(preference==='paused'?previousMode:'paused');
 reduced.addEventListener('change',()=>controls(true));
 function setFpsLimit(value){
  if(limit===value)return;
  limit=value;
  controls(true);
 }
 function describe({row,team}){
  const title=row.title||'未命名会话';
  const planned=row.total>0;
  label('studioTitle',title);
  label('studioActivity',error?'同步中断':row.activity||'执行中');
  label('studioProject',row.project||'未归类');
  $('studioElapsed').dateTime=row.started;
  detail.dataset.pose=error?6:sessionPose(row.activity);
  $('studioPlan').hidden=!planned;
  if(planned){
   label('studioCount',row.done+' / '+row.total);
   $('studioProgress').max=row.total;
   $('studioProgress').value=row.done;
  }
  label('studioStep',row.step||'');
  showTeam(team,row.activity||'执行中');
 }
 function select(run,move=false){
  const previous=desks.get(selected),desk=desks.get(run);
  previous?.button.setAttribute('aria-expanded','false');
  selected=desk?run:null;
  visibility(previous);
  preview.width=0;
  detail.hidden=!desk;
  if(desk){
   highlight(desk);
   desk.button.setAttribute('aria-expanded','true');
   describe(desk);
   put($('studioElapsed'),desk.clock.textContent);
  }
  if(move){
   // 展开详情可能使工位从三列改排为两列，在新布局中定位一次。
   layout();
   if(desk)desk.button.scrollIntoView({block:'nearest'});
   const target=desk?$('studioOpen'):previous?.button;
   target?.focus({preventScroll:true});
   (desk?detail:target)?.scrollIntoView({block:'nearest'});
   if(desk)panelMotion.play(detail,previous?'update':'enter');
  }
 }
 $('studioClose').onclick=()=>select(null,true);
 $('studioOpen').onclick=()=>{if(desks.has(selected))openSession(selected)};
 root.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&selected!==null){event.preventDefault();select(null,true)}
 });
 wait.onclick=()=>{
  const run=waiting[(waiting.indexOf(selected)+1)%waiting.length];
  if(!run)return;
  select(run,true);
 };
 function createDesk(row){
  const button=document.createElement('button');
  button.className='studio-desk';
  button.dataset.run=row.run;
  button.setAttribute('aria-controls','studioDetail');
  button.setAttribute('aria-expanded','false');
  button.innerHTML='<canvas width="0" height="0" aria-hidden="true"></canvas>'+
   '<span class="desk-label"><span class="desk-name"><strong></strong><span class="desk-team"></span></span>'+
   '<span class="desk-state"><b></b><time class="desk-clock"></time></span><i></i></span>';
  button.onclick=()=>select(selected===row.run?null:row.run,true);
  const canvas=button.firstElementChild;
  const desk={button,canvas,phase:phase++%4/4,clock:button.querySelector('time'),title:button.querySelector('strong'),
   status:button.querySelector('b'),progress:button.querySelector('i'),badge:button.querySelector('.desk-team')};
  desks.set(row.run,desk);
  floor.append(button);
  targets.set(canvas,desk);
  observer.observe(canvas);
  return desk;
 }
 function unwatch(desk){
  if(desk===hovered)hovered=null;
  observer.unobserve(desk.canvas);
  targets.delete(desk.canvas);
  visible.delete(desk);
  desk.canvas.width=0;
 }
 // 仅对亲眼看到从进行中转成完成提醒的同一轮任务播放庆祝，恢复窗口时不补播。
 function syncAwards(t,resume){
  for(const [run,award] of awards){
   if(award.canvas.isConnected)continue;
   unwatch(award);
   awards.delete(run);
  }
  for(const line of $('sessionAlerts').children){
   const run=line.session.run,desk=desks.get(run);
   if(line.session.status!=='completed'||awards.has(run))continue;
   const celebrate=desk&&!resume&&!error&&!stopped();
   // 提醒只记住座位和外观。未见过的轮次使用中性角色，不推测模型或助手。
   const members=line.awardMembers??=(desk?.state.members||[{key:seedOf(run),skin:2}]).map(
    ({key,skin},i)=>({key,skin,helper:i>0,birth:-10,start:-10,mode:4,previous:4}));
   const canvas=document.createElement('canvas');
   canvas.className='studio-award';
   canvas.width=canvas.height=0;
   line.querySelector('.session-icon').append(canvas);
   const award={canvas,finished:true,state:{key:seedOf(run),members,previous:4,mode:4,start:celebrate?t:-10,
    five:celebrate&&members.length===2?t+.95:null}};
   awards.set(run,award);
   targets.set(canvas,award);
   observer.observe(canvas);
  }
 }
 function updateDesk(desk,row,t,enter,theme){
  // 同步中断时全桌收手，冻结道具时钟，保留真实快照供恢复后比较。
  const mode=error?6:sessionPose(row.activity),birth=enter?t:-10;
  const team=row.agents?.length?row.agents:[{id:row.run,origin:'main'}];
  desk.team=team;
  const state=desk.state??={key:seedOf(row.run),theme,members:[],entry:birth,relay:null,
   heldAt:mode?t:null,rested:0,
   start:birth,ready:birth+1.2,mode,previous:mode,five:null};
  desk.button.dataset.theme=state.theme;
  // 按轮次记录已开始的助手。首屏、恢复和屏外成员也计入，避免换座补演。
  const started=desk.started??=new Set();
  // 按助手标识延续动作相位。换人时只有新成员入场，主角色和仍在场的助手保持原动作。
  const old=state.members;
  const members=team.slice(0,4).map((agent,i)=>{
   const skin=variant(agent.model);
   const helper=i!==0,active=helper&&!error?sessionPose(agentStatus[agent.status]||'等待中'):mode;
   const prior=old.find(person=>person.helper===helper&&person.id===agent.id);
   const joined=helper&&enter&&!active&&!started.has(agent.id);
   if(prior&&prior.skin===skin&&prior.mode===active&&!joined)return prior;
   const changed=!prior||prior.mode!==active;
   const greeting=joined?t:!active&&enter?prior?.greeting??-10:-10;
   // 各座位单独暂停、续接道具动作。主角色等待时不冻结还在工作的助手。
   const heldAt=active?(prior?.heldAt??t):null;
   const rested=(prior?.rested||0)+(!active&&prior?.heldAt!=null?t-prior.heldAt:0);
   return {id:agent.id,key:seedOf(agent.id),skin,helper,mode:active,greeting,
    heldAt,rested,
    start:changed?birth:prior.start,previous:changed?prior?.mode??active:prior.previous,
    birth:prior?.birth??(birth+i*.12)};
  });
  for(const agent of team.slice(1))if(agent.status!=='pending')started.add(agent.id);
  const partner=members[1];
  if(enter&&old.length&&(old.length===1)!==(members.length===1)){
   state.shift={start:t,solo:members.length===1};
  }
  if(!enter||mode||!partner||partner.mode||partner.id!==state.relay?.id){
   if(enter&&state.relay&&t-state.relay.start<5.97){
    state.withdraw={start:t,at:t-state.relay.start,id:state.relay.id};
   }
   state.relay=null;
  }
  if(enter&&!mode&&partner?.greeting===t&&partner!==old[1])state.relay={id:partner.id,start:t};
  if(old.length!==members.length||members.some((person,i)=>person!==old[i])){
   state.members=members;
   state.ready=birth+1.2;
   desk.painted=false;
   desk.nextPaint=0;
   desk.button.classList.toggle('wide',members.length===4);
   if((old.length===4)!==(members.length===4))desk.canvas.width=0;
  }
  if(mode!==state.mode){
   // 主角色收手时冻结道具相位。助手的独立动作和面板计时照常前进。
   if(mode===0){state.rested+=t-state.heldAt;state.heldAt=null}
   else if(!state.mode)state.heldAt=t;
   state.previous=state.mode;
   state.mode=mode;
   state.start=birth;
  }
  desk.row=row;
  const title=row.title||'未命名会话',planned=row.total>0;
  const status=planned&&mode===0?'计划 '+row.done+'/'+row.total:row.activity||'执行中';
  desk.button.dataset.pose=mode;
  const family=['GPT','Gemini',''][members[0].skin];
  desk.badge.hidden=team.length===1&&!family;
  desk.badge.dataset.variant=team.length===1?members[0].skin:2;
  put(desk.badge,team.length===1?family:team.length+' 位');
  desk.button.session=error?{...row,activity:'同步中断'}:row;
  put(desk.title,title);
  put(desk.status,error?'同步中断':status);
  desk.clock.dateTime=row.started;
  desk.progress.hidden=!planned;
  if(planned)desk.progress.style.setProperty('--done',Math.max(0,Math.min(100,100*row.done/row.total))+'%');
 }
 function show(snapshot,fpsLimit){
  const resume=!shown||error&&!snapshot.error;
  if(!resume&&revision===snapshot.revision){setFpsLimit(fpsLimit);return}
  const reset=resume||limit!==fpsLimit||error!==!!snapshot.error;
  shown=true;
  limit=fpsLimit;
  error=!!snapshot.error;
  const active=snapshot.active,t=now(),runs=new Set(active.map(row=>row.run));
  syncAwards(t,resume);
  if(selected!==null&&!runs.has(selected)){
   const focused=detail.contains(document.activeElement);
   const alert=awards.get(selected)?.canvas.closest('button');
   select(null);
   if(focused)(alert||$('sessionView').children[2]).focus({preventScroll:true});
  }
  for(const [run,desk] of desks){
   if(runs.has(run))continue;
   unwatch(desk);
   desk.button.remove();
   desks.delete(run);
  }
  // 保留已有工位的 DOM 顺序和焦点，后台排序变化不打断选择。
  const assigned=assignThemes(active);
  for(const row of active){
   const desk=desks.get(row.run)||createDesk(row);
   updateDesk(desk,row,t,!resume&&!error&&revision!==null&&!stopped(),assigned.get(row.run));
  }
  revision=snapshot.revision;
  if(selected!==null)describe(desks.get(selected));
  waiting=error?[]:active.filter(row=>sessionPose(row.activity)===2).map(row=>row.run);
  wait.hidden=!waiting.length;
  put(wait,waiting.length+' 项待处理');
  root.hidden=!active.length;
  if(root.hidden)layoutControls.close();
  // 只剩完成提醒时仍可暂停，离开工作室后不显示这排控件。
  const host=root.hidden?$('sessionRecent').querySelector('.session-head'):$('studioLayout').parentElement;
  if(playback.parentElement!==host)host.insertBefore(playback,root.hidden?$('sessionClear'):null);
  playback.hidden=false;
  if(resume||error)settle();
  if(resume){
   attention();
   resize.observe(head,{box:'border-box'});
   resize.observe(sky);
   observer.observe(sky);
   observer.observe(preview);
   for(const {canvas} of desks.values())observer.observe(canvas);
  }
  if(!active.length&&!awards.size){cancel();releaseArt();return}
  layout();
  controls(reset);
 }
 function suspend(){
  if(!shown)return;
  layoutControls.close();
  playback.hidden=true;
  preview.width=0;
  settle();
  shown=false;
  hovered=null;
  slowed=false;
  cancel();
  resize.disconnect();
  cancelAnimationFrame(layoutFrame);
  layoutFrame=0;
  observer.disconnect();
  for(const {canvas} of awards.values()){
   targets.delete(canvas);
   canvas.remove();
  }
  awards.clear();
  visible.clear();
  skyVisible=previewVisible=false;
  for(const desk of desks.values()){desk.canvas.width=0;desk.painted=desk.inView=false}
  releaseArt();
 }
 return {show,suspend,setFpsLimit,layout};
}
