// 包含一行工位的画面、信息条、内边距和行间距。
function studioRowHeight(size,labels){
 return size*156/266+{full:58,short:43,mini:25}[labels]+10;
}
// 一格是普通桌。四人桌连续占两格，单列时收进同一格，保持会话顺序。
function planStudioLayout(width,height,spans,options){
 const available=Math.max(1,width-24); // 两侧留白、滚动条和像素取整
 const slots=spans.reduce((a,b)=>a+b,0);
 // 手动指定信息量时给标题、徽标和计时留足空间，窄窗口相应减少列数。
 const minimum=Math.min(available,{full:172,short:128}[options.labels]||96);
 const limit=Math.max(1,Math.min(8,slots,Math.floor(available/minimum)));
 const capacity=n=>Math.floor(available/n);
 function pack(columns){
  let rows=1,used=0,last=0;
  for(let i=0;i<spans.length;i++){
   const span=Math.min(columns,spans[i]);
   if(used+span>columns){rows++;used=0;last=i}
   used+=span;
  }
  return {columns,rows,last,offset:columns-used};
 }
 function labels(size){
  if(options.labels!=='auto')return options.labels;
  return size<136?'mini':size<190?'short':'full';
 }
 function result(grid,size){
  return {...grid,size,labels:labels(size)};
 }
 if(options.mode==='fit'){
  // 各列数下挑能容纳所有行的最大桌面，自动密度的分界也参加计算。
  let best;
  for(let n=1;n<=limit;n++){
   const grid=pack(n);
   const perRow=(height-14+6)/grid.rows;
   let low=minimum,high=Math.min(360,capacity(n));
   while(low<=high){
    const size=Math.floor((low+high)/2);
    if(studioRowHeight(size,labels(size))<=perRow)low=size+1;
    else high=size-1;
   }
   if(high>=minimum&&(!best||high>best.size||high===best.size&&grid.rows<best.rows))best=result(grid,high);
  }
  return best||result(pack(limit),minimum);
 }
 const scale=options.zoom/100,w=width/scale;
 let n=options.columns;
 if(options.mode==='auto'){
  n=w<=310?1:w<565?2:w<860?3:Math.max(4,Math.floor(w/215));
  n=Math.min(limit,n);
  if(n===4&&[5,6].includes(slots)&&slots-spans.length<=1)n=3;
  if(n%2&&n>1&&spans.every(span=>span===2))n--;
 }
 const grid=pack(Math.min(limit,n));
 return result(grid,Math.max(minimum,Math.min(capacity(grid.columns),Math.round(240*scale))));
}

function studioLayoutControls(room,apply){
 const panel=$('layoutPanel'),trigger=$('studioLayout'),range=$('layoutZoom');
 const modes=['auto','fixed','fit'],labels=['auto','full','short','mini'];
 const presets=[40,55,70,85,100,125,150];
 const defaults=()=>({mode:'auto',columns:2,zoom:100,labels:'auto'});
 const settings=savedStudioLayout||{normal:defaults(),immersive:defaults()};
 const current=()=>immersive?settings.immersive:settings.normal;
 const remember=$('layoutRemember');
 remember.checked=savedStudioLayout!==false;
 let actual=100,saving=false,pending=false,failed=false,positionedAt=0;
 function close(focus=false){
  if(panel.hidden)return;
  panel.hidden=true;
  trigger.setAttribute('aria-expanded','false');
  if(focus)trigger.focus({preventScroll:true});
 }
 function position(){
  const r=trigger.parentElement.getBoundingClientRect(),top=$('windowBar').getBoundingClientRect().bottom+8;
  const bottom=innerHeight-10,below=Math.max(top,r.bottom+7),above=Math.min(bottom,r.top-7);
  // 高度不足时让菜单内部滚动，始终为整排工具和标题栏留出空间。
  const space=Math.floor(Math.max(bottom-below,above-top));
  panel.classList.toggle('compact',space<440);
  panel.style.maxHeight=space+'px';
  const height=panel.offsetHeight;
  const downward=below+height<=bottom;
  panel.style.top=(downward?below:above-height)+'px';
  const anchor=trigger.getBoundingClientRect();
  const left=Math.max(10,Math.min(document.body.clientWidth-panel.offsetWidth-10,anchor.right-panel.offsetWidth));
  panel.style.left=left+'px';
  panel.style.transformOrigin=(anchor.left+anchor.width/2-left)+'px '+(downward?'top':'bottom');
  positionedAt=document.body.scrollTop;
 }
 function render(plan){
  const o=current();
  actual=Math.round(plan.size/2.4);
  const zoom=o.mode==='fit'?actual:o.zoom;
  range.value=zoom;
  label('layoutPercent',zoom+'%');
  $('layoutMinus').disabled=zoom<=40;
  $('layoutPlus').disabled=zoom>=150;
  for(const [id,index] of [['layoutModes',modes.indexOf(o.mode)],['layoutColumns',o.mode==='fixed'?o.columns-1:-1],
   ['layoutPresets',presets.indexOf(zoom)],['layoutLabels',labels.indexOf(o.labels)]]){
   Array.from($(id).children).forEach((el,i)=>el.setAttribute('aria-pressed',String(i===index)));
  }
  label('layoutResult',failed?'保存失败，仅本次有效':(immersive?'沉浸':'普通')+' · '+plan.columns+' 列 × '+plan.rows+' 行 · 实际 '+actual+'%');
  if(!panel.hidden)position();
 }
 // 滑块拖动只预览，松手才落盘。串行保存，快速操作只保留最新状态。
 async function save(){
  const api=window.pywebview?.api;
  if(!api?.save_studio_layout)return;
  if(saving){pending=true;return}
  saving=true;
  do{
   pending=false;
   try{failed=!await api.save_studio_layout(remember.checked?settings:false)}
   catch{failed=true}
  }while(pending);
  saving=false;
  if(failed)label('layoutResult','保存失败，仅本次有效');
 }
 function change(values,commit=true){
  Object.assign(current(),values);
  failed=false;
  hints.hide();
  apply();
  if(commit)save();
 }
 function zoom(value,commit=true){
  const o=current();
  change({mode:o.mode==='fit'?'auto':o.mode,zoom:Math.max(40,Math.min(150,Math.round(value/5)*5))},commit);
 }
 function step(delta){zoom((current().mode==='fit'?actual:current().zoom)+delta)}
 function buttons(id,values,action){
  values.forEach((value,i)=>{
   let button=$(id).children[i];
   if(!button){
    button=document.createElement('button');
    button.textContent=id==='layoutColumns'?value:value+'%';
    $(id).append(button);
   }
   button.onclick=()=>action(value);
  });
 }
 buttons('layoutModes',modes,mode=>change({mode}));
 buttons('layoutColumns',[1,2,3,4,5,6,7,8],columns=>change({mode:'fixed',columns}));
 buttons('layoutLabels',labels,labels=>change({labels}));
 buttons('layoutPresets',presets,value=>zoom(value));
 range.oninput=()=>zoom(range.valueAsNumber,false);
 range.onchange=save;
 $('layoutMinus').onclick=()=>step(-5);
 $('layoutPlus').onclick=()=>step(5);
 $('layoutPercent').onclick=()=>zoom(100);
 $('layoutReset').onclick=()=>change(defaults());
 remember.onchange=save;
 trigger.onclick=()=>{
  if(!panel.hidden){close();return}
  panel.hidden=false;
  panel.scrollTop=0;
  trigger.setAttribute('aria-expanded','true');
  position();
  panel.querySelector('[aria-pressed=true]').focus({preventScroll:true});
  panelMotion.play(panel,'popup');
 };
 $('layoutClose').onclick=()=>close(true);
 document.addEventListener('pointerdown',e=>{
  if(!panel.hidden&&!panel.contains(e.target)&&!trigger.contains(e.target))close();
 },true);
 document.addEventListener('focusin',e=>{
  if(!panel.hidden&&!panel.contains(e.target)&&e.target!==trigger)close();
 });
 document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!panel.hidden){
   e.stopPropagation();e.preventDefault();close(true);
  }else if(e.ctrlKey&&e.key==='0'&&room.offsetWidth){
   e.preventDefault();zoom(100);
  }
 },true);
 room.addEventListener('wheel',e=>{
  if(!e.ctrlKey||!e.deltaY)return;
  e.preventDefault();
  step(e.deltaY<0?5:-5);
 },{passive:false});
 // 切换全览可能缩短页面并自动修正滚动位置，此时菜单已经重新定位。
 document.body.addEventListener('scroll',()=>{if(document.body.scrollTop!==positionedAt)close()});
 return {current,render,close};
}
