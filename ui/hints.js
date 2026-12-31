// 面板共用一个固定定位的提示层，独立于工位和会话列表的滚动区域。
function createPanelHints(card){
 'use strict';
 const selector='[data-hint],.session-link,.studio-desk';
 let owner=null,timer=0,focusFrame=0,anchorY=0,pointerY=0;

 function sessionContent(row,desk,completed){
  const planned=row.total>0&&!completed;
  const status=completed?'已完成':!row.activity||row.activity==='计划'?'执行中':row.activity;
  card.dataset.pose=completed?0:sessionPose(row.activity);
  const date=new Date(completed?row.ended:row.started);
  const stamp=Number.isFinite(date.getTime())?
   date.getFullYear()+'/'+(date.getMonth()+1)+'/'+date.getDate()+' '+date.toTimeString().slice(0,8):'—';
  const count=row.agents?.length||1,model=row.agents?.[0]?.model;
  const team=count+' 位 Agent'+(model?' · '+model:'');
  return '<strong class="hint-title">'+esc(row.title||'未命名会话')+'</strong>'+
   '<div class="hint-project">'+icon('projects')+'<span>'+esc(row.project||'未归类')+'</span></div>'+
   '<div class="hint-state"><b>'+esc(status)+'</b>'+
    (planned?'<span>计划 '+esc(row.done)+' / '+esc(row.total)+'</span>':'')+'</div>'+
   (planned?'<progress max="'+Number(row.total)+'" value="'+Number(row.done)+'"></progress>':'')+
   (row.step?'<p class="hint-step">'+esc(row.step)+'</p>':'')+
   '<div class="hint-foot">'+(completed?'完成于 '+stamp:
    '<span>'+esc(team)+'</span><time></time>')+'</div>'+
   (desk?'':'<div class="hint-action">'+(completed?'':'开始于 '+stamp+' · ')+'点击打开原会话</div>');
 }
 function tick(now){
  if(!owner)return;
  const time=card.querySelector('time');
  if(!time)return;
  const seconds=Math.max(0,Math.floor((now-Date.parse(time.dateTime))/1000));
  put(time,Number.isFinite(seconds)?duration(seconds):'—');
 }
 function position(){
  const rect=owner.getBoundingClientRect(),edge=12,gap=10;
  const right=document.body.clientWidth-edge,bottom=innerHeight-edge;
  const top=Math.max(edge,$('windowBar').getBoundingClientRect().bottom+gap);
  const leftSpace=rect.left-edge-gap,rightSpace=right-rect.right-gap;
  const above=rect.top-top-gap,below=bottom-rect.bottom-gap;
  const desk=owner.classList.contains('studio-desk');
  const side=desk&&Math.max(leftSpace,rightSpace)>=280;
  card.style.maxWidth=Math.min(right-edge,side?Math.max(leftSpace,rightSpace):Infinity)+'px';
  card.style.maxHeight=(bottom-top)+'px';
  card.classList.toggle('compact',right-edge<300||bottom-top<350);
  if(!side&&card.offsetHeight>Math.max(above,below))card.classList.add('compact');
  const w=card.offsetWidth,h=card.offsetHeight;
  let x=rect.left+(rect.width-w)/2,y=rect.top+(rect.height-h)/2;
  if(side)x=rightSpace>=leftSpace?rect.right+gap:rect.left-gap-w;
  else if(below>=h)y=rect.bottom+gap;
  else if(above>=h)y=rect.top-gap-h;
  else{
   // 极矮窗口只剩部分工位可见，贴近远离触发点的边缘，避免盖住鼠标。
   const dockBottom=anchorY<=(top+bottom)/2;
   const room=dockBottom?bottom-anchorY:anchorY-top;
   card.style.maxHeight=(room-gap)+'px';
   y=dockBottom?bottom-card.offsetHeight:top;
  }
  card.style.left=Math.max(edge,Math.min(x,right-w))+'px';
  card.style.top=Math.max(top,Math.min(y,bottom-h))+'px';
 }
 function refresh(){
  if(!owner)return;
  if(!owner.isConnected||!owner.getClientRects().length){hide();return}
  const desk=owner.classList.contains('studio-desk');
  const row=desk?owner.session:owner.matches('.session-link')?owner.parentElement.session:null;
  const heading=owner.dataset.hintHeading;
  card.dataset.kind=row?'session':heading?'info':'label';
  if(row){
   markup(card.id,sessionContent(row,desk,!!owner.closest('#sessionAlerts')));
   const time=card.querySelector('time');
   if(time)time.dateTime=row.started;
   tick(Date.now());
  }else{
   delete card.dataset.pose;
   markup(card.id,(heading?'<strong>'+esc(heading)+'</strong>':'')+esc(owner.dataset.hint));
  }
  card.hidden=false;
  position();
 }
 function hide(){
  clearTimeout(timer);
  cancelAnimationFrame(focusFrame);
  focusFrame=0;
  if(owner)owner.removeAttribute('aria-describedby');
  owner=null;
  card.hidden=true;
 }
 function show(el,y){
  if(!$('layoutPanel').hidden)return;
  hide();
  owner=el;
  anchorY=y??el.getBoundingClientRect().top+el.offsetHeight/2;
  refresh();
  if(!owner)return;
  card.scrollTop=0;
  el.setAttribute('aria-describedby',card.id);
  panelMotion.play(card,'popup');
 }
 // 给鼠标穿过工位与浮卡间的空隙留出时间，跨过子元素时不重启延时。
 document.addEventListener('pointermove',e=>{pointerY=e.clientY},{passive:true});
 document.addEventListener('pointerover',e=>{
  if(e.pointerType==='touch'||e.buttons||focusFrame)return;
  if(card.contains(e.target)){clearTimeout(timer);return}
  const el=e.target.closest(selector);
  if(!el||el.contains(e.relatedTarget))return;
  clearTimeout(timer);
  pointerY=e.clientY;
  if(el!==owner){
   const start=el.getBoundingClientRect();
   timer=setTimeout(()=>{
    const now=el.getBoundingClientRect();
    if(now.top!==start.top||now.left!==start.left||!el.matches(':hover'))hide();
    else show(el,pointerY);
   },owner?110:400);
  }
 });
 document.addEventListener('pointerout',e=>{
  const from=e.target.closest(selector)||(card.contains(e.target)?card:null);
  if(!from||from.contains(e.relatedTarget))return;
  clearTimeout(timer);
  if(owner)timer=setTimeout(hide,150);
 });
 document.addEventListener('focusin',e=>{
  const el=e.target.closest(selector);
  if(!el?.matches(':focus-visible'))return;
  hide();
  // 先让键盘导航的自动滚动和工位重排完成，避免低帧率下滚动事件晚于浮卡。
  focusFrame=requestAnimationFrame(()=>{
   focusFrame=requestAnimationFrame(()=>{
    focusFrame=0;
    if(el.matches(':focus-visible'))show(el);
   });
  });
 });
 document.addEventListener('focusout',e=>{if(focusFrame||e.target===owner)hide()});
 document.addEventListener('keydown',e=>{
  if(e.key!=='Escape')return;
  if(owner){e.preventDefault();e.stopPropagation()}
  hide();
 },true);
 document.addEventListener('pointerdown',e=>{if(!card.contains(e.target))hide()},true);
 document.addEventListener('click',e=>{if(!card.contains(e.target))hide()},true);
 document.addEventListener('scroll',e=>{if(owner&&e.target!==card)hide()},true);
 window.addEventListener('blur',hide);
 window.addEventListener('resize',hide);
 return {hide,refresh,tick};
}
