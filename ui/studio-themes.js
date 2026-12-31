// 道具与手臂共用工位坐标。ctx() 总是指向当前图层，材质建立和释放由主绘制器管理。
function createStudioThemes(api){
'use strict';
const {ctx,material,layer,save,rest,stamp,blit,box,line,halo,glow,reset,oval,dot,grad,hg,vg,rad,
 metal,steel,copper,fill,path,paint,poly,grit,ran,rectClip,alpha,twinkle,hints,pulse,beat,mod,smo,
 mix,clamp,bump,paw,rightPencil,atPalm,park,puppet,assistant,deskTop,visorContact}=api;
const {sin,cos,min,max,abs,round,floor,sqrt,pow,atan2,PI}=Math,tau=2*PI;

const palettes=['#e04b71','#fe7852','#ff942f','#ffcb32','#9ac559','#48bbae','#529ae5','#6f60da','#bd84dd'];
function pencil(h,c){
 const w=h*.055;
 save();glow('#61241555',3,1,2);
 box(-w,-h,w*2,h*1.22,.45,hg(-w,w,'#963618',c,'#ffae32',c,'#903923'));reset();
 box(-w*.51,-h,w*.21,h*1.18,.35,'#fff5ab8a');
 save(0,-h);ctx().scale(w,w);
 path('M-1 0L0 -3.7L1 0 Q.68 .65 .31 .29 Q0 .99 -.43 .37 Q-.7 .53 -1 0Z',hg(-1,1,'#b96637','#ffe4ae','#ffcc79','#bb662c'));
 path('M-.39 -2.26Q0 -2 .39 -2.26L.05 -3.64Q0 -3.78 -.05 -3.64Z',hg(-.39,.39,'#ba4618',c,'#f8a23d'));rest();rest()
}
const kit=material(795,()=>layer(807,249,()=>{
 save(109,174);halo(10,28,85,25,'#6d291a9b');
 oval(0,-24,43,13,'#4a261c','#fde0b0',6);
 for(let i=0;i<10;i++){save(ran(-24,24),2,ran(-.35,.36));pencil(ran(86,124),palettes[i%9]);rest()}
 path('M-45 -24Q-5 4 45 -24L38 23C32 47 -31 47 -38 23Z',hg(-44,45,'#a1522e','#ffdfa9','#ffdea7','#cf7b40','#85442b'),'#a46947',1.6);
 for(let i=-4;i<=4;i++){let x=i*9.3,b=x*x*.005;line(x,-9-b,x*.89,35-b,'#782d1554',2);line(x+2,-8-b,x*.89+2,35-b,'#fff5bfad',1.3)}
 path('M-43 -22Q0 4 43 -22',null,'#fff1c5',4);rest();
 save(557,146);ctx().scale(.96,.48);halo(14,52,202,104,'#642614a7');
 for(let i=8;i>=0;i--){save(0,0,.13+(8-i)*.268);glow('#50142180',4,3,4);
 box(-14,-21,163,42,8,vg(-20,21,'#fffbe7','#ffcc9e'),'#905432',1);reset();
 box(18,-17,125,34,6,palettes[i]);box(21,-16,117,2,1,'#ffffff4a');rest()}dot(0,0,10,copper(-11,10));dot(0,0,4,'#763818');rest()
},.64));
function sky(){
 fill(-116,-140,232,122,vg(-141,-28,'#594598','#ad61b3','#fe8677','#ffbf6e','#fff3a1'));
 halo(30,-70,95,90,'#ffda5b9f');
 for(let j=0;j<32;j++){let x=sin(j*137)*114,y=-129+31*(.5+.5*sin(j*331));dot(x,y,.42+j%4*.11,'#fff3deae')}
 path('M-120 -105L-81 -103Q-73 -107 -66 -106C-57 -121 -33 -119 -31 -110Q-18 -110 -17 -105L4 -102L-77 -100Z M60 -110L77 -114Q85 -122 95 -118Q98 -129 119 -127L119 -109Z','#fbb1ab9e');
 dot(33,-75,28,vg(-103,-50,'#fff9b8','#ffb14e'));
 path('M-121 -64L-75 -79 -45 -69 -16 -78 18 -61 65 -84 91 -76 120 -92V-14H-120Z',vg(-80,-18,'#b55892','#473674'));
 path('M-120 -69L-102 -76 -70 -65 -32 -72 4 -51 44 -74 73 -67 86 -71 121 -64V-14H-120Z',vg(-76,-18,'#9268b8','#65448f','#362f77'));
 path('M4 -51L44 -74 73 -67 46 -69 38 -63 27 -61 22 -53Z M-94 -58L-32 -72 -47 -66 -49 -62 -67 -60Z','#e285a4');
 path('M-122 -45L-78 -61 -32 -37 -6 -38 39 -29 74 -55 89 -52 120 -69V-14H-122Z',vg(-66,-16,'#4d3b84','#25235b'));
 path('M-120 -35Q-26 -56 5 -36L100 -26H-117Z','#b494dc99');
}
const artboard=material(28,()=>layer(320,360,()=>{
 glow('#2a1322b9',10,-6,8);box(-141,-156,280,156,12,vg(-156,0,'#797184','#1b1728','#262032','#756078'),'#161423',4);reset();
 box(-136,-153,273,147,11,vg(-150,-9,'#31273f','#131221'),'#a398ad',1.5);
 box(-122,-143,244,129,6,'#110d21','#4b4158',2);
 save();rectClip(-117,-139,234,120,5);sky();grit(4);rest();
 dot(0,-147,2,'#aab8db');box(-21,-12,42,2.5,2,'#ddd7f0');box(127,-89,3,27,2,'#766781');
},.92,true));
const point=u=>[-104+79*u,-80-6*u-11*sin(u*PI)+3*sin(4*u*PI)];
function board(u,lit,fade){
 // Board coordinates are relative to its bottom centre.
 stamp(artboard(),0,0);
 save();rectClip(-117,-139,234,120,5);
 if(u>.002){
 save();ctx().globalAlpha*=fade;
 let pts=Array.from({length:44},(_,i)=>point(i*u/43));
 glow('#ffd170',8);poly(pts,null,'#ff9438',6,false);reset();
 poly(pts,null,'#ffcf77',3.8,false);poly(pts.map(([x,y])=>[x,y-1.4]),null,'#fff6b2',1.5,false);
 alpha(u,()=>{path('M-109 -73Q-74 -77 -55 -82M-41 -84L-21 -81',null,'#ffba6b',2.3);
 halo(18,-78,100,77,'#ffce7029')});rest()}
 alpha(lit,()=>{let [x,y]=point(u);halo(x,y,29,29,'#ffba51ec');dot(x,y,3.5,'#fffde7')});
 path('M-104 -142L-48 -142 -116 -45V-126Z M-34 -142L-26 -142 -108 -20H-115Z','#fff9ff12');rest()
}
function artist(scene){
 const {time:t,actors}=scene,[lead,helper]=actors,solo=scene.solo*88;
 const event=helper?.arrival??-10;
 save(solo,0);
 let w=pulse(t),offer=beat(event,.08,.96,4.7,5.8),notice=beat(event,.45,1.13,1.35,2.16),show=lead.work*beat(t,3.8,4.95,6.28,7.44);
 const work=lead.work*beat(t,1.32,2.08,3.7,4.66),u=smo(t,2.13,3.63);
 const bright=lead.work*beat(t,2.10,2.27,3.53,3.76),press=beat(t,1.97,2.37,3.17,3.66);
 const finish=beat(t,3.63,3.88,3.94,4.62),lean=beat(t,1.25,2.23,3.75,4.9);
 let nod=bump(t,1.44,.19)+bump(t,5.99,.18),joy=beat(t,4.76,5.13,5.78,6.15);
 let dx=notice*15+lean*(14*smo(t,2.23,3.77)+4)+show*22,dy=nod*12+lean*6-show*16;
 const bX=348-show*21,bY=480-11*show,aa=1+.03*show,bb=-.126+.107*show,cc=.26-.24*show,dd=.96+.12*show;
 let [sx,sy]=point(u),tipX=bX+sx*aa+sy*cc,tipY=bY+sx*bb+sy*dd;
 // Solve the wrist from the actual ink contact. Let the arm follow the
 // stroke with a small delay, then carry the lifted nib past the end.
 const trailing=smo(t,2.19,3.76),rollPen=sin(PI*trailing)*sin(PI*3*trailing);
 let styl=.82+.123*work*sin(trailing*PI)-.53*show+work*.059*rollPen-.14*finish+.09*notice;
 const dist=71,arc=sin(work*PI),restX=201-32*show-17*notice;
 let left=[mix(restX,tipX-dist*sin(styl),work)-13*arc+8*finish,
  mix(348-34*show-18*notice+sin(w*3)*2.1,tipY-dist*cos(styl),work)-12*arc-9*finish];
 // Wind up, present, hold, and withdraw. Rotation trails the wrist;
 // the chalk tip and eraser remain rigidly tied to the same point.
 const prep=bump(event,.216,.096),up=beat(event,.21,.96,4.93,6.02);
 const sweep=beat(event,.14,1.045,4.75,5.93);
 const display=beat(event,.34,1.12,4.86,6.07);
 const lift=bump(event,.917,.16)-.41*bump(event,1.19,.136);
 const cheer=bump(event,4.64,.205)+.65*bump(event,5.16,.2);
 const roll=display*.57+.22*lift-.23*prep+.34*cheer;
 const pen=[564-21*sweep-6*sin(sweep*PI)-2.3*lift+2.5*sin(w*2),387-48*up+3.7*prep-5*lift-8.5*cheer+1.64*cos(3*w)];
 const smallAngle=-.24-.196*display+.071*prep-.064*bump(event,1.05,.145)+.035*bump(event,1.28,.157)-.057*cheer+.025*sin(w*3);
 const pressures=[0,.047,.091].map(delta=>.24+.57*beat(event,.06+delta,.34+delta,5.61+delta,6.19+delta)+.14*bump(event,4.55+delta,.22));
 const pencilHand=rightPencil(...pen,smallAngle,{roll,curl:display,pressures,load:pressures[0],warm:.34});
 const brushHand=paw(...left,-styl,'pen',{s:1.02,roll:.54*sin(PI*u*2)*work-.29*show,curl:.41+.55*press,load:.29+.55*press+.10*rollPen*work,warm:.18+bright*.45});
 const support=paw(bX+aa*138-cc*78,bY+bb*138-dd*78,-atan2(cc,dd),'edge',{m:-1,s:.82,curl:.32+show*.65,load:.3+.6*show});
 const hop=bump(event,.81,.22)*19+bump(event,4.57,.19)*20+bump(event,5.11,.19)*11;
 park(brushHand,199,441,-1.34,lead.work);
 park(support,470,449,-1.46,lead.work);
 park(pencilHand,554,423,-1.31,helper?.work??0);
 const miniRest=paw(666-1.4*up,406.8-.035*hop,-1.52-.055*up,'free',{s:.647,m:-1,curl:.42+.034*up,load:.7+.013*hop});
 let light=p=>alpha(.17+.22*bright+.17*show,()=>{halo(97,174,216,160,'#ff935cff')});

 let main=puppet(scene,0,276,215,.92,{poles:[[-18-7*lean,23+6*lean-9*finish],[18,18]],dx,dy,yaw:.13+.20*notice+.14*show+.06*work*u,tilt:-.07+.13*notice+.075*show+.04*sin(w*2),look:.1+.82*notice+.65*show+.38*u*work,down:.16-.17*notice-.175*show+.07*work,close:joy,joy,open:joy*.96+notice*.43,smile:.86,roll:.034*work},[brushHand,support],light);

 let mjoy=beat(t,4.89,5.12,6.04,6.33),m=helper&&puppet(scene,1,620,279,.72,{poles:[[-18-4*display,20+4*cheer],[6,-5]],dx:-10*offer,dy:-hop-4*show,tilt:.05-.16*offer+.054*sin(w*3),down:.13-.22*offer-.1*show,yaw:-.27-.09*offer,look:-.85,joy:mjoy,close:mjoy,open:.24+offer*.44+mjoy*.49,smile:.91},[pencilHand,miniRest],p=>alpha(.25*offer,()=>halo(-112,113,130,161,'#ffaf55ff')));
 rest();deskTop(scene,0);save(solo,0);
 halo(bX,bY+10,212,32,'#621d289f');
 save(-26-21*show,-10*show);path('M211 473L231 361 294 338 280 482Z',hg(205,295,'#15131d','#665467','#1e1e34'),'#272637',3);rest();

 save(bX,bY);ctx().transform(aa,bb,cc,dd,0,0);board(u,bright,1-smo(t,7.16,7.91));rest();
 atPalm(support);halo(10,3,37,31,'#27101b99');rest();main(1);
 if(m){halo(665,422,34,8,'#622810c5');m(1);
 m(-1,()=>{
 save(pencilHand.x,pencilHand.y,pencilHand.a);pencil(101,'#ff8822');halo(1,0,12,34,'#853915b3');box(-5.4,19,10.8,6,2,metal(-5,5));box(-4.95,24,9.9,7,2,hg(-5,5,'#d55735','#ff8775','#ec5e3a'));rest()})}
 main(-1,()=>{
 alpha(work,()=>{save(brushHand.x,brushHand.y,brushHand.a);halo(2,60,16,43,'#34133299');halo(1,70,6,4,'#3b122bb8');rest()});
 save(brushHand.x,brushHand.y,brushHand.a);glow('#5125319a',5,0,4);box(-6,-65,12,122,6,hg(-6,6,'#dbbbad','#fffdf4','#fff5e1','#c79d82'));reset();
 box(-6,-50,12,6,2,metal(-6,6));path('M-6 52H6L1 71H-1Z','#fff3d8','#dcb68f',1);path('M-4 -47H4 M-4 -44H4',null,'#9b715c',.6);line(-3,-40,-3,52,'#fffdea',1.15);
 halo(0,7,13,32,'#692b208a');rest()});
 twinkle(tipX,tipY,9,bright);
 // 宽桌把色卡放在两位助手之间，保留主角左边的笔筒。
 if(actors.length<3)blit(kit(),0,317);
 else{
  save();rectClip(-10,298,267,286);blit(kit(),0,317);rest();
  save(actors.length===3?380:420,168);ctx().scale(.62,.62);
  rectClip(480,310,338,260);blit(kit(),0,317);rest()
 }
 hints(504,245,beat(event,.58,.82,1.24,1.59),.73);
 twinkle(477,274,15,bump(t,4.79,.24));twinkle(460,248,8,bump(t,5.06,.25));
 twinkle(168,123,12,bump(t,5.49,.27));rest()
}

// The two axles and the plane of every hub use the same orthographic camera.
// Local axes: across axle, vertical, forward. Steering stays neutral at the bench.
const runningGear=(()=>{
 const s=.665,c=Math.sqrt(1-s*s),e=.208,h=Math.sqrt(1-e*e);
 const project=(u,y,z)=>[c*u-s*z,e*(s*u+c*z)-h*y,h*(s*u+c*z)+e*y];
 const hubHalf=16.8;
 const origin=[433,475.5],wheelbase=126,track=151;
 function mount(side,back){
  const [x,y,d]=project(side*track*.5,0,back?-wheelbase:0);
  return [origin[0]+x,origin[1]+y];
 }
 // Bake a curved rubber surface and raised, bevelled chevron blocks only once.
 function rubber(){
  const S=2,N=90*S;
  const Z=new Float32Array(N*N).fill(-99),tread=new Float32Array(N*N);
  const o=layer(N,N,()=>{}).c,ctx=o.getContext('2d',{willReadFrequently:true});
  function tri(a,b,d){
   let ax=a[0],ay=a[1],dx=b[0]-ax,dy=b[1]-ay,px=d[0]-ax,py=d[1]-ay;
   let det=dx*py-dy*px;
   if(abs(det)<.00005)return;
   let x0=Math.ceil(min(ax,b[0],d[0])),x1=floor(max(ax,b[0],d[0]));
   let y0=Math.ceil(min(ay,b[1],d[1])),y1=floor(max(ay,b[1],d[1]));
   const k=1/det;
   for(let y=y0;y<=y1;y++)for(let x=x0,q=y*N+x;x<=x1;x++,q++){
    const g=((x-ax)*py-(y-ay)*px)*k,l=((y-ay)*dx-(x-ax)*dy)*k;
    if(g<-.00001||l<-.00001||g+l>1.00001)continue;
    const m=1-g-l,z=m*a[2]+g*b[2]+l*d[2];
    if(z>Z[q]){Z[q]=z;tread[q]=m*a[3]+g*b[3]+l*d[3]}
   }
  }
  let last;
  function ring(U,R,shoulder=0){
   const row=[];
   for(let i=0;i<=396;i++){
    const t=i/396,a=t*tau;
    // Rounded slots in tyre coordinates, not painted stripes in screen space.
    const lane=abs(U),phase=18*t+.045*lane-.08*max(0,lane-9)+.035;
    const lug=smo(abs(phase-round(phase)),.43,.306)*smo(lane,16,12.7);
    const slit=smo(abs(lane-6.6),.25,1.35);
    const height=shoulder*lug*(.24+.76*slit);
    const r=R+height*2.65;
    const [X,Y,D]=project(U,max(-33.2,r*cos(a)),r*sin(a));
    const v=[N/2+X*S,N/2+Y*S,D,1-shoulder+height];
    row.push(v);
    if(last&&i){tri(last[i-1],last[i],v);tri(last[i-1],v,row[i-1])}
   }last=row
  }
  for(let k=0;k<=68;k++){
   const u=-15.3+k*.45,absU=abs(u);
   ring(u,32.75-.004*u*u-.19*max(0,absU-11)**2,smo(absU,15.3,12.7))
  }
  for(let pair of [[15.96,27.6],[16.52,26],[16.94,24],[16.8,23.6],[16.97,23.2],[16.9,21.9],[16.53,21.5],[16.95,20.8],[16.8,19],[15,17.6],[10,17],[10,0]])ring(...pair);
  const img=ctx.createImageData(N,N),p=img.data;
  for(let j=6;j<N-6;j++)for(let i=6,n=j*N+i;i<N-6;i++,n++){
   const d=Z[n];if(d<-90)continue;
   const ix=(max(d-3,Z[n-2])-max(d-3,Z[n+2]))*S*.25;
   const iy=(max(d-3,Z[n-2*N])-max(d-3,Z[n+2*N]))*S*.25;
   const scale=1/sqrt(1+ix*ix+iy*iy),x=ix*scale,y=iy*scale;
   const key=max(0,.51*scale-.76*y-.4*x),rim=pow(max(0,.78*x-.58*y+.22*scale),4);
   const catchLight=pow(max(0,.84*scale-.49*y-.22*x),19);
   const table=max(0,.72*y+.37*x+.28*scale);
   const occl=clamp(.68+.32*tread[n]-.12*(max(0,Z[n-6]+Z[n+6]-2*d)+max(0,Z[n-6*N]+Z[n+6*N]-2*d)));
   const b=(26+key*46+catchLight*26+ran(-4,4))*occl*(1-.44*smo(j/N,.72,.9));
   let f=4*n;
   p[f]=b+rim*32+table*21;
   p[f+1]=b*.92+rim*40+table*10;
   p[f+2]=b*.98+rim*59+table*5;
   p[f+3]=255;
  }
  ctx.putImageData(img,0,0);return o;
 }
 const tire=material(23183,rubber);
 function hub(far){
  const [x,y]=project(hubHalf,0,0);
  save(x,y);ctx().transform(s,-e*c,0,h,0,0);
  oval(0,0,19.5,19.5,'#15141f','#403638',.65);
  if(far){
   dot(0,0,16.5,vg(-17,17,'#151321','#594839','#2b242b'));dot(0,0,11,'#171521');dot(0,0,7,'#62534a');
  }else{
   const brass=grad(-9,-18,9,18,'#70441f','#ffb949','#ffe49a','#a96529','#ffc563','#fff1bb');
   oval(0,0,17.8,17.8,brass,'#efab50',.85);
   oval(0,0,15.5,15.5,vg(-15,15,'#40252a','#82421d','#c87a27'),'#704319',1);
   dot(1.4,0,13.5,rad(-3,-6,18,'#f8bb57','#db8120','#b3591c'));
   for(let i=0;i<5;i++){
    let a=i*tau/5+.32,xx=10.6*sin(a),yy=-10.6*cos(a);
    oval(xx,yy,2.68,2.85,'#663614','#ffd376',.55);
    dot(xx-.15,yy-.45,2.1,'#39282b');dot(xx+.4,yy+.46,.7,'#aa7c48');
   }
   dot(0,0,7.1,'#703a1e');dot(0,.1,6.55,brass);
   const pts=Array.from({length:6},(_,i)=>[cos(i*PI/3)*4.9,sin(i*PI/3)*4.9]);
   poly(pts,vg(-5,5,'#3e2e2a','#29232c','#836142'),'#8a562b',.65);
   dot(0,0,2.5,vg(-3,3,'#dcba84','#664126'));dot(-.8,-.92,.74,'#fff0c9');
   ctx().beginPath();ctx().arc(0,0,16.7,PI*1.1,PI*1.57);paint(null,'#fff8c2',.9);
  }
  rest()
 }
 function wheel(side,back){
  const [x,y]=mount(side,back);
  save(x,y);ctx().drawImage(tire(),-45,-45,90,90);hub(side<0);rest()
 }
 function under(){
  halo(475,489,168,38,'#061920ed');
  for(const side of [-1,1])for(const rear of [0,1]){
   const [x,y]=mount(side,rear);
   save(x,y+32.6,.12);halo(-3,0,55,13,'#0e1119ec');halo(0,1,33,6,'#0d0d15f7');rest()
  }
  wheel(-1,1);wheel(-1,0);
  for(const rear of [0,1]){
   const [x,y]=mount(-1,rear),[x1,y1]=mount(1,rear);
   line(x+9,y+1,x1-2,y1,'#130f17',12);
   line(x+9,y-2,x1-2,y1-3,'#74665b',2.7)
  }
  path('M383 427L495 399 579 424 579 457 495 486 383 472Z',vg(424,486,'#342439','#161322','#33282a'),'#1e151e',2);
  path('M475 462L577 431 575 453 475 483Z',vg(440,480,'#593a28','#201b28','#463832'));
 }
 function outer(){
  wheel(1,1);wheel(1,0)
 }
 return {under,outer,mount,project};
})();

function bolt(x,y,a=0){
 save(x,y);ctx().scale(1,.53);dot(0,2,11,'#462119');dot(0,0,10,steel(-10,10));ctx().rotate(a);
 line(-6,0,6,0,'#322a34',3);line(0,-6,0,6,'#322a34',3);rest()
}
const buggy=material(251,()=>layer(328,210,()=>{
 save(-323,-339);runningGear.under();
 path('M393 406L521 371 580 389V425L490 461 417 447Z',vg(383,457,'#ffce57','#ff9222','#cc490c','#733223'),'#6a3016',3);
 path('M466 421L579 389 578 425 469 466Z',vg(389,457,'#ffac28','#bd3f11','#7f2c0f'),'#86351d',2);
 path('M395 397L513 368 571 379Q591 383 577 392L484 426 380 412Z',vg(370,421,'#fff18d','#ffa129','#f46b12'),'#ffbf49',2);
 path('M394 400L497 374 M491 417L572 389',null,'#fff3bb',2);
 box(370,408,124,61,21,vg(408,469,'#ffe188','#ff9a17','#f36409','#9d3c16'),'#9b3b0d',3);
 box(379,417,107,43,17,vg(417,460,'#662716','#b45615','#f59a20'));
 for(let i=0;i<4;i++)line(424,428+6*i,440,428+6*i,'#452423',3);
 box(372,460,108,15,7,vg(460,475,'#665656','#27202b','#140f19'));
 box(404,458,42,18,5,vg(458,476,'#e3dbca','#786864','#43323f'));
 box(492,350,53,33,5,metal(492,545),'#6c2d22',2);box(498,354,37,22,5,'#251f28');
 dot(514,364,9,'#565367');dot(514,364,7,rad(511,361,10,'#7cddfa','#15182d','#170d20'));dot(516,360,2,'#fbf4d6');
 for(let j=0;j<4;j++)line(449+j*7,394-j*2,466+j*7,397-j*2,'#b45012',2.6);
 path('M500 426L575 400 575 416 500 440Z','#b9450c66');
 for(let i=0;i<4;i++){
  let u=519+i*5,Y=426-i*1.63;
  line(u,Y+1,u+1,Y+11,'#ffc35c',2.5);line(u,Y,u+1,Y+10,'#823813',2.45)
 }
 path('M516 460L548 450 548 456 516 466Z',vg(450,464,'#78624a','#392928','#15101c'));
 for(const x of [520,542]){let y=x===520?461:454;dot(x,y,1.6,copper(y-1.6,y+1.6))}
 halo(488,462,44,31,'#42180d8c');halo(573,432,41,27,'#4e1c108c');
 runningGear.outer();
 for(let x of [398,464]){dot(x,438,23,'#994318');dot(x,438,21,copper(417,459));dot(x,438,17,'#482520');
 dot(x,438,14,rad(x-6,434,18,'#ffe2a4','#ab6c34','#43323b'));dot(x-4,432,3,'#ffeac99f')}
 rest();grit(5)
},1.55));
function bulb(x,a){
 alpha(a,()=>{
 save(x,438);
 path('M-10 1L-111 68Q-51 86 10 61L10 2Z',vg(0,70,'#ffd8767a','#ffcb5100'));
 halo(-40,58,95,18,'#ffbd4f59');halo(0,0,83,79,'#ff9f26af');halo(0,0,47,43,'#ffc428');
 glow('#ffba2c',18);dot(0,0,15,'#fff7a0');reset();dot(0,0,12,'#fffddd');halo(0,0,48,5,'#fff6bf97');rest()})
}
function driver(x,y,ang,tw){
 save(x,y,ang);glow('#2e121b71',4,1,3);
 box(-4,-77,8,78,2,steel(-4,4));reset();path('M-4 -15L-4 -8 -2 1H2L4 -8V-15Z',steel(-4,4),'#4e5168',.6);
 line(1.4*sin(tw),-12,1.7*sin(tw),-.3,'#3a374e',1.6);
 line(2.45*cos(tw),-42,2.45*cos(tw),-15,'#fcf4df8c',1.1);
 box(-14,-134,28,83,12,hg(-14,14,'#9e2412','#ff8a45','#fc3f18','#aa1e0c','#6c1515'),'#8f3519',1);
 for(let j=0;j<4;j++){let a=tw+j*PI/2;if(cos(a)>0){let b=sin(a)*12;line(b,-123,b,-73,'#78100c92',4*cos(a));line(b-1.4,-121,b-1.4,-73,'#fff5bb88',cos(a)*2)}}
 box(-14,-67,28,8,4,metal(-14,14));box(-14,-121,28,3,1,hg(-14,14,'#741a12','#ffad43','#ea5d1e','#9b220f'));box(-10,-56,20,9,2,steel(-10,10));rest()
}
const toolBox=material(81,()=>layer(800,256,()=>{
 save(111,169,-.06);
 halo(0,34,122,27,'#441d1897');
 save(-83,-15);ctx().transform(.95,-.13,.19,1,0,0);
 box(42,-109,62,30,8,null,'#b6311b',8);
 box(0,-103,152,115,14,vg(-103,12,'#ff7045','#b12214','#772123'),'#7d1714',3);
 box(10,-91,132,83,9,vg(-91,-10,'#271823','#5b312a'),'#ff8862',2);
 save(47,-55,-.18);glow('#1d1124',5,2,4);box(-7,0,14,54,6,steel(-7,7));reset();
 path('M-9 -25L-10 -7Q1 4 10 -7L9 -25C30 -15 25 14 0 15C-24 14 -29 -14 -9 -25',steel(-20,21),'#d9c6b3',1.3);rest();
 box(95,-49,8,53,2,steel(95,103));box(88,-83,22,44,10,hg(88,110,'#962011','#ff9b57','#ce1f06'));box(87,-49,24,5,2,metal(87,111));rest();
 path('M-86 -28L57 -46 97 -28 92 15 -51 40 -86 20Z',hg(-86,97,'#9c2015','#fe5428','#aa210d','#bb2714','#781318'),'#7d171a',2);
 path('M-87 -30L59 -50 96 -28 -48 -5Z','#42232b','#ff7143',5);
 save(1,-28,-.14);box(-56,-3,108,9,4,vg(-3,6,'#ffecd1','#aa8b67','#605457'));box(-42,-7,57,12,5,vg(-7,5,'#8af3ff','#2973a2','#17253d'));rest();
 box(12,-13,36,19,4,copper(-13,7),'#541a15',2);box(18,-8,23,8,3,'#96251a');rest();
 save(677,180);halo(0,-6,86,25,'#432315ac');
 box(-42,-31,83,24,5,vg(-31,-7,'#bcc5d8','#565269','#242435'));
 box(-25,-73,47,53,3,hg(-25,22,'#272332','#575366','#262536'));
 box(-35,-87,78,32,8,vg(-87,-55,'#bcc1c7','#605869','#31263d'));
 box(-48,-106,64,42,4,vg(-106,-64,'#aaabc3','#58556b','#212335'),'#31212a',2);
 path('M-48 -106L-26 -117H35L16 -106Z','#9c9fac','#e3dfce',1);
 for(let x of [-37,2]){dot(x,-82,4.6,steel(x-5,x+5));dot(x,-82,1.7,'#302837')}
 for(let j=0;j<5;j++)line(-43+j*10,-107,-33+j*10,-114,'#453c536a',2);
 box(17,-94,51,30,6,vg(-94,-64,'#abb1c1','#484864','#242333'));
 box(62,-80,7,76,4,metal(62,69));dot(65,-79,12,metal(53,76));dot(65,-9,9,metal(55,74));rest();
},.77));
function mechanic(scene){
 const {time:t,actors}=scene,working=actors[0].work;
 let w=pulse(t),turn=beat(t,.45,.74,2.38,2.62),twist=0,tight=0;
 for(let i=0;i<3;i++){
  const local=t-.54-i*.62;
  twist+=beat(local,-.02,.33,.37,.60);
  tight+=smo(local,-.02,.33);
 }
 const wristTurn=twist-.41*turn;
 // Separate compression from the three turns and release the outer
 // fingers before the thumb lets the driver come to rest.
 const forces=[0,.037,.078].map((lag,j)=>{
  let n=.14+.38*beat(t,.28+lag,.56+lag,2.42,2.7);
  for(let i=0;i<3;i++)n+=.39*beat(t-lag-.62*i,.41,.58,.8,.947);
  return n+.31*beat(t,3.24+.02*j,3.45+.02*j,3.52-lag,3.71-lag)
    +.39*beat(t,6.76+lag,6.99+lag,7.58,7.87);
 });
 const effort=forces[1]-.14;
 const release=mix(1,beat(t,2.52,3.64,7,7.84),working);
 let leftLamp=beat(t,2.7,2.85,6.52,6.88),rightLamp=beat(t,3.25,3.4,6.55,6.91),ok=beat(t,5.32,5.65,6.15,6.57);
 let observe=beat(t,4.38,5.19,5.58,6.35),flip=beat(t,4.21,4.68,6,6.63);
 let jaw=bump(t,2.84,.22)+bump(t,3.3,.22);
 let drop=beat(t,3.66,4.26,6.36,6.95);
 let dx=6*turn+24*observe+5*ok,dy=turn*7+effort*6+twist*1.35+release*(1-drop)*8-jaw*9+31*observe-9*ok;
 let away=beat(t,2.48,2.87,7.67,8);
 let ang=mix(-.962+wristTurn*.093+.036*effort,-1.555,release);
 let tx=mix(413,345,release)-away*22*(1-release),ty=mix(395,463,release)-away*22*(1-release)-58*sin(release*PI);
 let grab=beat(t,3.64,4.25,4.54,5.46);
 let lX=tx+92*sin(ang),lY=ty-92*cos(ang);
 let unload=beat(t,3.51,3.77,6.83,7.08);
 let set=smo(release,.22,.98);
 let hold=paw(lX,lY,ang,'driver',{roll:1.13*wristTurn,curl:turn,load:forces[1],pressures:forces,release:unload,set,warm:.46});
 const swivel=beat(t,3.73,4.22,4.7,5.44);
 const tilt=-.096+.032*twist+.066*grab+.14*observe-.08*ok;
 const yaw=.13+.12*observe,down=.22-.18*ok-.15*grab-.065*jaw;
 // Transform the point under the left rim through the visor and head
 // rotations. The leading pad maintains contact during the actual push.
 const follow=beat(t,3.8,4.21,4.61,5.18);
 const rim=visorContact(355,209,.925,dx,dy+2.5*sin(actors[0].phase*3),tilt,yaw,down,flip);
 const handAngle=-1.555-.14*drop-2.43*swivel-.113*flip*swivel;
 const pressGlass=beat(t,4.14,4.29,4.56,4.82);
 const curl=.5-.345*grab+.25*sin(PI*swivel),load=.06+.48*pressGlass+.52*drop*(1-grab);
 const pad=33-11*curl-3*load;
 const onRimX=rim[0]+cos(handAngle)*pad+sin(handAngle)*2;
 const onRimY=rim[1]+sin(handAngle)*pad-cos(handAngle)*2;
 const up=smo(t,3.655,4.21);
 const palmX=t<4.21?mix(lX,onRimX,up)-20*sin(PI*up):mix(mix(lX,284,drop)-24*sin(PI*grab),onRimX,follow);
 const palmY=t<4.21?mix(lY,onRimY,up)-9*sin(PI*up):mix(mix(lY,397,drop)-112*grab+8*observe,onRimY,follow);
 const hand=paw(palmX,palmY,handAngle,'free',{m:-1,curl,load,warm:leftLamp*.69});
 const left=drop>0?hand:hold;
 if(drop>0)park(left,261,449,-1.55,working);
 const brace=.46+.52*effort;
 const support=paw(465+.35*twist,375+1.6*effort-6*ok,-1.52-.045*turn,'free',
   {m:-1,curl:.235+.12*turn+.29*ok,load:brace*(1-ok),warm:.75+leftLamp*.44});
 const right=park(support,388,403,-1.52,working);
 let bounce=sin((t-3.18)*18)*bump(t,3.4,.43);

 let small=puppet(scene,0,355,209,.925,{engineer:true,spec:flip,dx,dy,look:.62+.17*observe,tilt,yaw,down,poles:[[-20-8*swivel-5*release,23-9*release-7*grab+3*wristTurn],[7,-4-2*effort]],smile:.26+.6*leftLamp,think: .5*turn,joy:ok,close:ok,shock:jaw*.7,open:jaw*.41+ok*.83},[left,right],()=>alpha(.12+.26*leftLamp,()=>halo(98,191,191,171,'#ffb031ff')));
 scene.reaction=working*jaw;
 const helper=actors[1]&&assistant(scene,1,actors.length>2?717:699,'rover');
 deskTop(scene,1);
 if(helper)helper();
 twinkle(522,210,14,ok);
 alpha(smo(release,.69,1),()=>halo(262,477,96,15,'#122227b7'));
 alpha(drop*(1-grab),()=>halo(281,427,47,11,'#07171ddb'));
 blit(buggy(),323,339);
 const bite=1-away;
 alpha(bite,()=>{halo(411,396,38,10,'#6a2e1988');halo(411,395,17,8,'#48201499')});
 bolt(413,395,tight*PI*.5);
 save(552,381,.057+.18*bounce+.018*sin(4*w));box(-4,-94,8,90,4,metal(-4,4));box(-9,-21,18,21,4,metal(-9,9));dot(0,-92,13,rad(-5,-98,19,'#fff3a5','#ff9610','#b23212'));alpha(rightLamp,()=>{halo(0,-92,37,37,'#ff9808af');dot(0,-92,7,'#fff7a1')});rest();
 alpha(1-.78*ok,()=>{save(467,398,-.16);halo(0,0,54,17,'#713016c6');halo(0,0,37,8,'#4618208f');rest()});
 alpha(1-.96*ok,()=>{for(let x of [-1,0,1])halo(465+x*16,401-4*abs(x),17,5,'#612208bd')});small(1);
 if(release>.95)driver(tx,ty,ang,twist*PI*.5);
 alpha(pressGlass,()=>halo(rim[0],rim[1],33,17,'#8e30146b'));small(-1,()=>{
  if(release<=.95)driver(tx,ty,ang,twist*PI*.5)
 });
 bulb(398,leftLamp);bulb(464,rightLamp);if(helper){save();rectClip(-5,280,236,258);blit(toolBox(),0,304);rest()}
 else blit(toolBox(),0,304);
 hints(550,251,beat(t,3.14,3.35,3.71,4),-.68);
 twinkle(497,467,10,bump(t,3.32,.21));twinkle(537,184,16,bump(t,5.61,.22));twinkle(559,166,8,bump(t,5.78,.18))
}

const arcDesk='M26 473C29 408 114 399 200 399H600C686 399 771 408 774 473C779 539 657 550 400 550C143 550 21 539 26 473Z';
function nightDesk(){
 path('M67 485H733V595C733 661 67 661 67 595Z',hg(67,733,'#070e23','#242c49','#151a35','#11162b','#1b2242','#090d26'),'#0d132c',3);
 path('M70 584C70 649 730 649 730 584',null,'#485171',2);
 glow('#ff9b45',18);path('M69 535C69 608 731 608 731 535',null,'#ffb358',7);reset();path('M69 535C69 608 731 608 731 535',null,'#fff2c2',3.5);
 save(0,24);glow('#050821b5',12,0,7);path(arcDesk,hg(26,774,'#070822','#22294a','#151632','#242a48','#060c24'),'#0b142e',3);rest();
 path(arcDesk,vg(399,550,'#272945','#4b5079','#393751','#24233d'),'#777997',2);
 save();ctx().clip(new Path2D(arcDesk));halo(189,452,219,151,'#ffb37566');halo(684,492,159,93,'#8558fa74');rest();
 path('M70 521Q119 552 400 550Q681 552 730 521',null,hg(70,730,'#595475','#ffe09c','#a4a0cf','#8eb3ec','#524978'),2.4);
}
function basePlate(){
 halo(414,504,217,38,'#020621e9');
 save(0,-9);
 path('M239 474L251 443H579L591 474 Q602 528 415 528 Q228 528 239 474Z',hg(239,591,'#101327','#454967','#1d2240','#565276','#212951','#101224'),'#0a0f28',3);
 oval(415,458,165,45,vg(416,501,'#1c2340','#626788','#282943'),'#10152a',3);
 oval(415,451,159,43,vg(408,494,'#505976','#3f3959','#323452'),'#6f7494',2);
 oval(415,451,135,35,vg(418,489,'#0b0f2d','#1f2654'),'#030b28',2);rest();
}
function towerCase(){
 save(662,457);
 halo(1,0,112,29,'#0c0b24ec');
 path('M-76 -204L-14 -173V14L-76 -21Z',hg(-76,-14,'#161c3d','#314064','#16192c'),'#596f95',2);
 path('M-68 -187L-20 -162V-7L-68 -32Z',vg(-180,-30,'#0a0f22','#162c4c','#192e58'),'#56baf4',2);
 for(let i=0;i<3;i++){box(-60+i*10,-148+i*5,5,72,2,'#366699');box(-60+i*10,-100+i*5,4,19,2,'#6acedc')}
 path('M-76 -204L12 -219 78 -189 -14 -173Z',vg(-216,-174,'#4d5174','#293250'),'#6181a3',1.7);
 save(-14,-173);ctx().transform(1,-.15,0,1,0,0);
 box(0,0,92,189,7,hg(0,92,'#0b0f28','#30334b','#191b38','#0c1123'),'#100e24',2);
 box(6,7,79,173,5,vg(6,180,'#0c0a22','#241b47','#0f142c'),'#49506a',1);
 box(13,163,9,4,2,'#a384d6');dot(72,166,3,'#70fff2');rest();rest()
}
function tower(t,a){
 save(648,284);ctx().transform(1,-.15,0,1,0,0);
 for(let j=0;j<2;j++){
 save(46,48+j*73);
 const c=j?'#ac6bff':'#8d7af9';
 halo(0,0,54,53,c+'80');dot(0,0,31,'#171336');
 save(0,0,pulse(t)*(5+j));for(let k=0;k<9;k++){ctx().rotate(tau/9);path('M-4 -5Q-15 -22 0 -29 Q9 -29 13 -25 Q5 -20 4 -7Z',vg(-29,0,c+'da','#382575'))}
 rest();
 glow(c,11);oval(0,0,30,30,null,'#9955ff',4);dot(0,0,9,c);reset();
 oval(0,0,30,30,null,'#e8cbff',1.8);oval(0,0,10,10,null,'#ffefff',1.9);
 alpha(.25+a*.6,()=>halo(0,0,49,50,'#af69ffb2'));rest()
 }
 rest()
}
// Elliptical emitter and mechanically independent sweep ticks.
function emitter(t,v){
 halo(414,451,246,87,'#41c9ff3d');
 alpha(.26+.74*v,()=>{
  glow('#4ad6ff',10);path('M247 461C247 520 583 520 583 461',null,'#47c9ff',5);
  oval(415,442,135,35,null,'#70feff',3.5);reset();
  path('M248 461C248 519 582 519 582 461',null,'#c7fcff',1.9);
  halo(418,443,144,40,'#54d6ff');halo(415,490,54,41,'#bd75fcd6');
  halo(415,500,27,23,'#ecb9ffb1');
  save(415,442);ctx().scale(1,.255);
  for(let j=0;j<48;j++){ctx().rotate(tau/48);line(0,141,0,j%4?145:152,j%4?'#7bbee998':'#cbffff',2.9)}
  for(let j=0;j<4;j++){let a=pulse(t,4)+j*PI/2;ctx().beginPath();ctx().arc(0,0,112,a,a+1.24);paint(null,'#c8fcff',4.3);ctx().beginPath();ctx().arc(0,0,89,-a,-a+.7);paint(null,'#718cfc',5)}
  rest()
 });
 save(415,442);ctx().scale(1,.259);ctx().beginPath();ctx().arc(0,0,135,-PI*.5,-PI*.5+clamp((t-.1)/1.13)*tau);alpha(beat(t,.08,.18,.95,1.45),()=>paint(null,'#fff',7));rest()
}
function rocket(t,rise,on){
 // Transparent surface patches are depth sorted after pitch, yaw and bank.
 let v=smo(t,.69,4.55),spin=-.34+v*PI+.26*sin(tau*v)-.25*sin(pulse(t)),bank=.035+rise*(.36+.065*sin(pulse(t)*2));
 let cx=415+rise*64,cy=345-116*rise+rise*10*sin(pulse(t)*3),pitch=.15+.15*rise;
 const mesh=[],segments=ctx().getTransform().a>.8?12:8;
 function project([x,y,z]){
  let X=x*cos(spin)+z*sin(spin),d=z*cos(spin)-x*sin(spin);
  let Y=y*cos(pitch)+d*sin(pitch),Z=d*cos(pitch)-y*sin(pitch);
  let sz=(.76+.27*rise)*900/(900-Z);
  return [sz*(X*cos(bank)-Y*sin(bank)),sz*(X*sin(bank)+Y*cos(bank)),Z]
 }
 const add=(verts,kind=0)=>{let a=verts.map(project);mesh.push({a,z:a.reduce((n,p)=>n+p[2],0)/a.length+(kind===4?.3:0),kind})};
 const body=[[0,-163],[22,-143],[43,-110],[59,-68],[65,-20],[62,25],[54,60],[44,83],[39,89],[37,101],[32,108]];
 const at=([r,y],a)=>[r*sin(a),y,r*cos(a)];
 for(let j=0;j<body.length-1;j++){
  for(let i=0;i<segments;i++){
   let a=tau*i/segments,b=tau*(i+1)/segments;
   add([at(body[j],a),at(body[j],b),at(body[j+1],b),at(body[j+1],a)],j===7||j>=9?2:0)
  }
 }
 for(let i=0;i<4;i++){
  const a=i*PI*.5;
  let fin=(r,y,d=0)=>[r*sin(a)+d*cos(a),y,r*cos(a)-d*sin(a)];
  let edge=[[57,8],[86,33],[100,62],[103,119],[78,95],[42,78]];
  for(let s of [-1,1]){for(let j=1;j<edge.length-1;j++)add([edge[0],edge[j],edge[j+1]].map(q=>fin(...q,s*4)),1)}
  for(let j=0;j<edge.length;j++){let a=edge[j],b=edge[(j+1)%edge.length];add([fin(...a,4),fin(...a,-4),fin(...b,-4),fin(...b,4)],2)}
 }
 // Portholes on either side of the rotating body.
 for(let s of [-1,1])for(let r of [30,23]){
  let ps=[];for(let i=0;i<36;i++)ps.push([r*cos(i*tau/36),-41+r*sin(i*tau/36),s*65]);add(ps,r===30?3:4)
 }
 mesh.sort((a,b)=>a.z-b.z);
 save(cx,cy);
 save(0,0,bank);halo(0,14,150,208,'#393bffa4');halo(0,-84,124,142,'#19bfff68');
 halo(0,65,134,98,'#a942ffa8');rest();
 const blue=vg(-164,109,'#91fcff69','#458dff4c','#471fff62','#9596ff47');
 const edge=vg(-164,114,'#beffff','#69e9ff','#83baff','#beb2ff','#b9f7ff');
 for(const {a,z,kind} of mesh){
  let front=smo(z,-39,44);
  if(kind>=3&&z<0) continue;
  ctx().globalAlpha=on*(.25+.75*front);
  let col=kind===0?blue:['','#4463ff79','#5ceaf884','#579cffee','#252675f8'][kind];
  poly(a,col,kind>=3?'#cefcff':edge,kind>2?2.6:1+front*.92);
  if(kind===0&&z>3)line(a[0][0],a[0][1],a[2][0],a[2][1],'#bdfbff8a',1.04);
  if(kind===4){save();ctx().clip();let [x,y]=a[24];halo(x,y,37,32,'#70e9ffb5');rest()}
 }
 ctx().globalAlpha=on;
 for(let i=0;i<10;i++){
  let [x,y,z]=project(at(body[1+i%8],i*PI*1.5));if(z>0){halo(x,y,12,12,'#4fddffcc');dot(x,y,1.9,'#e9ffff')}
 }
 save(0,0,bank);
 alpha(rise,()=>{
 let n=27+6*sin(12*pulse(t));halo(0,117,40,46,'#54cbffb3');
 path('M-17 108 Q-19 126 0 '+(113+n)+'Q20 119 17 108Z',vg(108,145,'#b7f9ffeb','#50ccff24'),'#b7fcff',1.5)
 });
 rest();rest()
}
const ledge=material(88,()=>layer(810,268,()=>{save(5,-380);nightDesk();rest()},.74));
const emitterBase=material(91,()=>layer(503,174,()=>{save(-168,-368);basePlate();rest()},.75));
const server=material(94,()=>layer(220,279,()=>{save(-550,-208);towerCase();rest()},.76));
// 收手后共用一份低亮度投影，避免每张等待桌都重新排序网格。
const standby=material(95,()=>layer(366,446,()=>{
 save(-232,-122);alpha(.44,()=>rocket(0,0,.44));rest()
},.73));
function projection(scene){
 const {time:t,actors,center,width}=scene,working=actors[0].work;
 let w=pulse(t),on=working*beat(t,.15,1.38,6.51,7.81),rise=working*beat(t,1.02,3.18,5.88,7.59),look=beat(t,1.6,3.4,5.92,7.6);
 let yay=beat(t,4.78,5.19,5.7,6.01),awe=beat(t,2.05,2.95,4.65,5.15),wash=bump(t,3.38,.62)+bump(t,5.46,.53);
 // The emitter-side hand reacts first. Each hand follows a separate arc
 // with a brief compression, a small overshoot and a staggered finger curl.
 const pair=[-1,1].map(dir=>{
  const near=dir>0,dt=t-(near?0:.23),a=beat(dt,1.12,2.91,5.89,7.43);
  const anticipation=bump(dt,1.04,.19),high=bump(dt,2.93,.24),bob=bump(dt,5.2,.21);
  const hinge=beat(dt,1.25,3.09,5.96,7.54),g=sin(PI*a);
  let x=near?329-19*a+10*g:174+8*a-13*g;
  let y=(near?392:396)-(near?97:89)*a-5*high+3.3*anticipation-7*bob+1.7*a*sin(3*w+dir);
  const angle=-dir*(1.44-2.52*hinge-.18*high+.2*bob+dir*.09);
  const pressures=[0,.061,.108].map(lag=>1-beat(dt-lag,1,1.63,6.91,7.53));
  return paw(x,y,angle,'free',{m:-dir,cool:(.2+.64*on+(near?.17:0)),load:1-a,pressures,
   lead:[1.9*g,0,-1.4*g],curl:.29+.55*hinge-.17*bob+.08*high,s:.945})
 });
 pair.forEach((h,i)=>park(h,i?299:169,400,i?-1.53:1.35,working));
 let hands=puppet(scene,0,232,213,.92,{poles:[[-10-10*rise,3+19*rise],[7+14*rise,2+18*rise]],dx:6-14*look,dy:-14*look+5*sin(2*w)+yay*6,yaw:.17+.135*rise,tilt:-.048-.14*look+.085*yay,down:.22-.39*look,look:.86,shock:.82*awe,joy:yay,close:yay,smile:.65+.25*yay,open:.14*on+.49*awe+.75*yay},pair,p=>{
 alpha(on*.68,()=>{halo(196,109,242,272,'#44bbfff7');halo(111,162,231,120,'#7390ffb9')});
 alpha(wash*.66*working,()=>{halo(116,24,186,152,'#994affef');save(62+91*sin(w*3),0,.52);halo(0,13,54,226,'#ff9fff9d');rest()})
 });
 const helper=actors[1]&&assistant(scene,1,677,'orbit');
 save(center,0);ctx().scale(width/800,1);blit(ledge(),-405,380);rest();
 blit(emitterBase(),168,368);
 save();
 if(helper){ctx().translate(actors.length===3?73:33,473);ctx().scale(.68,.68);ctx().translate(-662,-457)}
 blit(server(),550,208);tower(t,on);rest();
 if(helper)helper();
 emitter(t,on);
 for(const grip of pair)alpha(grip.load,()=>halo(grip.x,417,49,14,'#090f2199'));
 hands(-1);hands(1);
 alpha(on,()=>{
 path('M284 442L365 202H521L549 442Z',vg(210,459,'#3281ff00','#2795ff0f','#52e1ff75'));
 halo(416,444,119,26,'#abf9ffc9');halo(416,421,115,90,'#51acff81');
 for(let j=0;j<25;j++){
  let g=mod(2*t/8+.381*j,1),x=415+(93-12*g)*sin(27.6*j+g*1.12)+rise*g*43,y=444-g*(119+170*rise);
  alpha(sin(g*PI),()=>{halo(x,y,8,9,'#55bdff75');dot(x,y,j%3?1.3:2.3,'#c0faff')})
 }
 });
 if(!working){blit(standby(),232,122);return}
 alpha(.44+on*.56,()=>rocket(t,rise,.44+on*.56));
 twinkle(390,106,17,bump(t,3.12,.39));twinkle(414,76,10,bump(t,3.48,.44));
 twinkle(571,214,11,bump(t,4.33,.36),'#b7f6ff');twinkle(514,102,11,bump(t,5.03,.21));
}

// 第三、四席使用各自的双手和道具。左侧相邻的萌芽专门参与主角的交接。
function extra(scene,i,x,style){
 const p=scene.actors[i],t=pulse(p.time),w=p.work,far=i===3;
 const lift=w*(.5-.5*cos(t*2)),turn=w*.36*sin(t*3),dy=4*w*cos(t*4);
 const two=(a,b,draw,tilt=turn*.22)=>{
  const hand=puppet(scene,i,x,273,.75,{tilt,look:-.24+.53*sin(t),down:.17,dy},[a,b]);
  return ()=>{
   hand(-1,'arm');hand(1,'arm');
   hand.prop(()=>{save(x,0);draw();rest()});
   hand(-1,'fingers');hand(1,'fingers')
  }
 };
 const grip=(d,y,r)=>paw(x+d*r,y,-d*.06,'edge',{s:.68,m:-d,load:.65,curl:.68,fixedGrip:true});
 if(style==='rover'){
  // 一人扶轮毂，一人装配齿轮，不向相邻座位伸扳手。
  const y=438-34*lift,r=far?58:66;
  return two(grip(-1,y+4,r),grip(1,y+4,r),()=>{
   halo(0,489,96,19,'#081823ce');
   save(0,y,turn);
   if(far){
    for(let j=0;j<12;j++){ctx().rotate(PI/6);box(-10,-66,20,28,4,steel(-10,10),'#24334b',2)}
    dot(0,0,54,copper(-54,54))
   }else{
    dot(0,0,67,rad(-16,-19,84,'#607080','#202839','#090e20'));
    for(let j=0;j<22;j++){ctx().rotate(tau/22);line(-7,-64,6,-58,'#666d77',4)}
   }
   dot(0,0,45,steel(-40,42));dot(0,0,35,'#233349');
   for(let j=0;j<6;j++){ctx().rotate(PI/3);line(0,-11,0,-33,steel(-6,6),10)}
   dot(0,0,14,copper(-13,13));dot(0,0,6,'#3b3544');rest()
  })
 }
 if(style==='paint'&&!far){
  const y=444-35*lift;
  return two(grip(-1,y,80),grip(1,y,80),()=>{
   halo(0,482,96,18,'#30202a84');
   box(-86,y-38,172,79,19,vg(y-38,y+39,'#fff6cb','#eab884'),'#966249',3);
   for(let j=0;j<8;j++)dot(-48+32*(j%4),y-15+31*floor(j/4),13,palettes[j])
  })
 }
 if(style==='orbit'&&!far){
  const y=439-25*lift;
  return two(grip(-1,y,75),grip(1,y,75),()=>{
   box(-82,y-11,164,45,12,vg(y-10,y+33,'#494f97','#141b40'),'#98c3ff',2);
   oval(0,y-8,59,15,'#407aad','#6bfaff',3);
   halo(0,y-37,90,86,'#4dbaff8d');
   save(0,y-49,turn);dot(0,0,34,rad(-13,-16,51,'#c5faff','#4cbdff','#5131ba'));
   oval(0,0,57,15,null,'#aafaff',4,-.32);rest()
  })
 }
 // 最右席分别批注任务卡、画色样或核对星轨。笔尖和笔迹使用同一条曲线。
 const space=style==='orbit',color=style==='paint',q=smo(p.time,1,5);
 const mark=u=>[-56+85*u,440+14*sin(u*tau*1.4)-10*u];
 // 笔迹留在纸上，笔尖先抬起再沿弧线返回，避免跨周期瞬移。
 const back=smo(p.time,5.6,7.7),[tx,ty]=mark(q*(1-back)),a=-.58-.11*turn;
 const pen=paw(x+tx+57*sin(a),ty-57*cos(a)-13*(1-w*beat(p.time,.47,1,5,5.6))-10*sin(PI*back),a,'pen',{s:.72,curl:.7,load:.63});
 return two(pen,grip(1,449,80),()=>{
  box(-89,401,178,96,11,space?'#172449':'#f9e7c0',space?'#78ccff':'#bb8156',3);
  for(let j=0;j<4;j++)line(-63,418+j*19,61,418+j*19,space?'#394c94':'#d9b688',2);
  const ink=space?'#64efff':color?'#ed6783':'#298f89';
  alpha(1-smo(p.time,6.7,7.74),()=>poly(Array.from({length:34},(_,j)=>mark(q*j/33)),null,ink,color?9:4,false));
  for(let j=0;j<4;j++)dot(-43+j*27,478,6,color?palettes[j+2]:ink);
  save(pen.x-x,pen.y,pen.a);box(-5,-44,10,89,3,space?'#98e9ff':color?'#ff842a':'#167c84','#33324f',1.6);
  path('M-5 45L0 57L5 45Z',ink);rest()
 })
}
return {paint:artist,rover:mechanic,orbit:projection,extra}
}
