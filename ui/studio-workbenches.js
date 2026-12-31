// 工作室扩展工位。所有笔迹、按键和握物均在同一局部坐标系内求解。
// 只用生产绘制器提供的角色、状态和材质缓存，不持有会话和播放时钟。
function createStudioWorkbenches(api){
'use strict';
const {ctx,material,layer,save,rest,blit,box,line,halo,glow,reset,oval,dot,grad,hg,vg,rad,
 metal,steel,copper,fill,path,paint,poly,grit,ran,rectClip,alpha,twinkle,hints,pulse,beat,mod,smo,
 mix,clamp,bump,paw,park,puppet,grain,rand,badgeStar,text}=api;
const {sin,cos,min,max,abs,round,floor,exp,PI}=Math,tau=2*PI;
const inks=['#ffcb78','#95f3c3','#ff94da','#6be6ff'];
function ring(x,y,r,s,w=2){oval(x,y,r,r,null,s,w)}
function arc(x,y,r,start,end,col,w){ctx().beginPath();ctx().arc(x,y,r,start,end);paint(null,col,w)}
function shadow(x,y,w,h,a='#160e1bbb'){halo(x,y,w,h,a)}
function speck(x,y,w,h,n){for(let i=0;i<n;i++){let u=ran(x,x+w),v=ran(y,y+h);dot(u,v,ran(.7,2.3),i%3?'#ffffff1c':'#12102121')}}
function pose(x,y,a,dx,dy){return [x+cos(a)*dx-sin(a)*dy,y+sin(a)*dx+cos(a)*dy]}
function hold(x,y,a,side=1,s=.76,grip=.64){return paw(x,y,a,'edge',{s,m:side,curl:grip,load:grip})}
function wrist(h,cb){save(h.x,h.y,h.a);cb();rest()}
const lensBlue=(y,Y)=>vg(y,Y,'#ebfbff','#8ad7f0','#83aeee','#546380','#172443');
function brassBolt(x,y,r=5){dot(x,y,r+1,'#3d241e');dot(x,y,r,metal(x-r,x+r));line(x-r*.54,y,x+r*.54,y,'#603721',r*.34)}
function gemStar(x,y,s){save(x,y);badgeStar(s);rest()}
function wallBooks(x,y,w){
 const col=['#995148','#a98951','#53777a','#63577c','#8c4650','#427161','#916448','#78565c'];
 let i=0;
 while(i<w-12){
  const b=Math.min(w-i,ran(13,31)),h=ran(78,127);
  save(x+i,y,-.02);
  box(1,-h,b-1,h,3,hg(0,b,'#180f1e',col[floor(ran(0,col.length))],col[floor(ran(0,col.length))],'#211421'));
  for(const a of [-h+7,-h+12,-12,-9])line(4,a,b-3,a,'#ffdb8a7f',1.5);
  box(4,-h+25,b-8,27,2,'#efd4a646');rest();i+=b
 }
}
function night(x,y,w,h,mode){
 save();rectClip(x,y,w,h);
 const violet=mode===0;
 fill(x,y,w,h,vg(y,y+h,'#0c153d',violet?'#3e4386':'#194a70',violet?'#dc8385':'#368594'));
 for(let i=0;i<100;i++){const a=ran(x,x+w),b=ran(y,y+h*.63);dot(a,b,ran(.3,1.6),'#fff8deaf')}
 for(let k=0;k<2;k++){
  let xx=x-8;
  while(xx<x+w){
   const b=ran(45,107),v=y+h*ran(.32,.79)+k*77;
   box(xx,v,b,h,2,vg(v,y+h,k?'#111933':'#252e59','#112233'));
   if(rand()>.53){fill(xx+b*.35,v-16,b*.26,16,'#1b2445');line(xx+b*.48,v-40,xx+b*.48,v,'#273861',3);dot(xx+b*.48,v-40,2,'#ffa39f')}
   for(let j=xx+9;j<xx+b-4;j+=14)for(let q=v+11;q<y+h;q+=22)if(rand()>.57){
    const c=rand()>.54?'#77d0ff':violet?'#ffb878':'#c3ecff';
    halo(j,q,14,14,c+'55');box(j-3,q,7,6,1,c+'b4')
   }
   xx+=b+4
  }
 }
 fill(x,y,w,h,vg(y,y+h,'#17213d32','#252e5f16','#0d1934d4'));rest()
}
function pendant(x,y,s,green=false){
 save(x,y);ctx().scale(s,s);
 box(-3,-290,6,264,2,metal(-3,3));box(-16,-59,32,32,6,copper(-61,-32));halo(0,15,190,190,'#ffbc558a');
 const form='M-80 3Q-65 -49 -19 -47H19Q65 -49 80 3Z';
 path(form,green?hg(-78,83,'#0c433b','#5ad4a2','#11795e','#063f39','#116258'):hg(-78,80,'#8c5020','#ffde92','#c77e37','#8f4d31','#e8994f'),'#fddd91',2);
 path('M-59 -15Q-42 -39 -24 -39',null,'#fff2caa6',4);
 oval(0,4,80,12,copper(-6,13));glow('#ffc85a',26);oval(0,5,72,8,'#ffeda9');oval(0,8,34,12,'#fffddd');reset();halo(0,15,128,110,'#ffcd6076');rest()
}
function foliage(x,y,scale){
 save(x,y);ctx().scale(scale,scale);
 for(let i=-6;i<=6;i++){save(0,-34,i*.205+ran(-.09,.09));const l=ran(56,131);
 line(0,0,0,-l,'#71985c',3);save(0,-l,.03);ctx().scale(.68+rand()*.36,.72+rand()*.45);
 path('M0 16Q-34 -12 0 -65Q32 -14 0 16',hg(-20,19,'#2c664f','#74aa58','#265441','#1a393d'));line(0,12,0,-54,'#b2d87788',2);rest();rest()}
 box(-38,-57,76,64,11,hg(-37,37,'#644039','#edbb80','#ae6b49','#754332'));oval(0,-55,41,8,'#95613e','#efb67e',3);rest()
}
function studyWall(k){
 const office=k===1;
 fill(-132,-50,1070,665,vg(-45,531,office?'#112e38':'#23182b',office?'#2e635c':'#67363b','#201726'));
 if(office){
  for(let x=-130;x<920;x+=19)box(x,-38,10,485,4,hg(x,x+10,'#163941','#2b504b','#346456'));
  save();const arch='M42 411 V147 Q42 -22 211 -22H'+(511)+'Q'+(684)+' -22 '+(684)+' 147V411Z';ctx().clip(new Path2D(arch));
  night(35,-31,656,445,1);
  for(let x=43;x<680;x+=162)box(x,-40,11,482,0,hg(x,x+11,'#a88856','#182d37','#0e222c'));
  box(24,110,660,12,1,vg(110,122,'#997449','#192e36','#183034'));
  rest();path(arch,null,'#29222a',18);path(arch,null,'#bf8958',5);
  for(let j=0;j<2;j++)for(let i=0;i<5;i++){
   let x=710+114*j,y=35+i*73;
   box(x,y,109,69,4,vg(y,y+65,'#4f3732','#805045','#644136'),'#211827',2);
   box(x+26,y+17,57,24,3,copper(y+16,y+42));box(x+32,y+21,45,15,2,'#dcb58b');box(x+36,y+44,40,8,4,'#35201e');line(x+38,y+43,x+75,y+43,'#df985e',3)
  }
  foliage(-21,390,1.56);pendant(746,105,.76,true)
 }else{
  night(108,-45,580,439,0);
  for(let x=108;x<=680;x+=184)box(x,-40,14,476,0,hg(x,x+14,'#3e2b36','#160f23','#96634a'));
  for(const x of [-134,666]){
   for(let y of [91,241,392]){
    box(x,y-140,279,140,6,vg(y-140,y,'#180f20','#4f2c30'));wallBooks(x,y-4,278);
    box(x-5,y-6,282,17,2,vg(y-6,y+10,'#b47a45','#683c2d','#291a22'));line(x,y,x+266,y,'#ffcb8077',1.3)
   }
   for(let d of [-4,261])box(x+d,-54,22,481,4,hg(x+d,x+d+22,'#44202a','#8b5840','#45212b'))
  }
  pendant(574,50,.76);halo(52,265,175,206,'#ffb2444c')
 }
}
function speakers(x,y,s){
 save(x,y);ctx().scale(s,s);box(-70,-104,140,261,16,hg(-70,70,'#26274c','#554467','#121832'),'#69507c',2);
 box(-64,-102,125,246,12,vg(-104,150,'#312745','#101328'));
 for(let [cy,r] of [[55,53],[-52,27]]){
  dot(0,cy,r,'#181322');ring(0,cy,r-2,'#9558ae',3);
  dot(0,cy,r-9,rad(6,cy+7,r,'#16162f','#433562','#111026','#6f5897'));
  dot(0,cy,r*.4,rad(-7,cy-10,r*.55,'#655789','#45325c','#13172b'))
 }
 rest()
}
function controlWall(k){
 if(k===2){
  fill(-124,-40,1054,670,vg(-30,460,'#171738','#513372','#170d2c'));
  for(let x=-120;x<936;x+=51)for(let y=-59;y<390;y+=54){
   const a=(x+120)/51%2;save(x,y);
   box(0,0,50,53,4,hg(0,51,'#281546','#392052','#150f2d'));
   poly([[2,2],[26,26],[48,3]],a?'#734b7d63':'#64458878');
   poly([[2,2],[26,26],[2,50]],'#a16fbc1c');rest()
  }
  box(34,8,720,295,23,'#100f25','#914b88',5);box(44,19,699,271,19,vg(24,298,'#372253','#482065','#151630'),'#d874dd',3);
  for(let y=45;y<290;y+=25)line(50,y,736,y,'#ff8cfc14');
  glow('#e861ef',15);line(-112,300,912,300,'#ff8af5',6);reset();
  speakers(-19,241,.86);speakers(826,236,.91);
  halo(700,100,292,202,'#8a3def70')
 }else{
  fill(-112,-42,1030,639,'#121931');night(-118,-38,1046,452,3);
  for(let x=-13;x<978;x+=228){
   box(x,-40,18,463,0,hg(x,x+18,'#10304c','#121c37','#1d3457'));
   line(x+17,-42,x+17,371,'#9cddff25',2)
  }
  const cx=684,cy=20;
  shadow(cx,cy,200,187,'#5bbfff50');
  dot(cx,cy,40,rad(cx-10,cy-13,54,'#e0fffa','#9de7fe','#56a1ea'));
  save(cx,cy,-.23);oval(0,0,73,11,null,'#c3f7feac',3);rest();
  for(let i=0;i<8/135;i++){save(31+i*135,307);box(-62,-22,121,98,9,'#102947bf','#7bd8ff24',1.6);
   for(let j=0;j<9;j++)box(-46+11*j,59,6,-ran(8,60),2,j%4?'#6bd4ec4d':'#ffd97869');rest()}
  glow('#2dbaf2',13);line(-130,390,940,390,'#6ff7ff',6);reset()
 }
}
// 每种背景只保留一张小纹理。沿中段拉伸，边缘渐隐融入共用窗景。
const walls=[0,1,2,3].map(k=>material(314+k,()=>layer(1024,620,()=>{
 save(112,34);if(k<2)studyWall(k);else controlWall(k);rest();
 fill(0,0,1024,620,vg(0,620,'#060d2748','#130c261a','#070d2398','#071127'));
 ctx().globalCompositeOperation='destination-in';
 fill(0,0,1024,620,hg(0,1024,'#0000',[.15,'#000'],[.85,'#000'],'#0000'));
 fill(0,0,1024,620,vg(0,620,'#0000',[.17,'#000b'],[.65,'#000b'],[.89,'#0000']));
},.48)));

// 弧形厚桌沿和带金属包角的脚架。随机木纹在生成时固定。
const tables=[0,1,2,3].map(k=>material(404+k,()=>layer(986,241,()=>{
 save(93,-366);
 const steel=k>1,col=inks[k],front=steel?'#14132d':k?'#865030':'#4f2820';
 const frame=['#7c4227','#d39c62','#484073','#1a5380'][k];
 const under=['#24171e','#523025','#181632','#10233f'][k];
 const top=['#b56537','#f5c48e','#4c4878','#264f7d'][k];
 for(let x of [12,713])box(x,518,75,107,12,hg(x,x+75,under,frame,top,under));
 box(40,524,720,80,6,vg(524,604,front,under));
 const shape='M37 409H763Q792 409 804 423L854 501Q878 548 808 548H-8Q-78 548 -54 501L-4 423Q8 409 37 409Z';
 save(0,24);path(shape,under,under,4);rest();
 box(-59,520,918,28,5,hg(-60,860,under,frame,front,frame,under));
 save(0,16);path(shape,hg(-58,863,under,frame,front,frame,under),steel?col+'9f':'#ffc5819c',2);rest();
 if(steel){glow(col,8);for(const x of [10,582])box(x,555,208,3,1,col);reset()}
 path(shape,vg(408,550,frame,top,frame),steel?col+'be':'#ffd599',2.2);
 save();ctx().clip(new Path2D(shape));
 if(!steel)grain(-68,409,964,138,920);else speck(-64,409,928,150,2300);
 shadow(420,405,456,80,'#160d32bd');
 fill(-62,405,930,146,hg(-62,838,'#ffe2ac46','#ffffff04','#ffffff03',col+'42'));rest();
 if(!steel){
  const mat='M107 421H672Q685 421 689 428L734 514Q738 529 721 529H45Q30 529 36 518L91 428Q96 421 107 421Z';
  glow('#32112289',6,0,5);path(mat,k?vg(420,529,'#104544','#217263','#18564c'):vg(420,529,'#502528','#844038','#653431'),k?'#103c34':'#472321',5);reset();
  save();ctx().clip(new Path2D(mat));ctx().setLineDash([6,6]);path(mat,null,'#f8ce8078',5);rest()
 }else{
  for(let a of [-1,1]){
   save(400,0);ctx().scale(a,1);
   path('M348 421L384 421 435 512 Q438 529 422 529H355Z',vg(420,532,'#293052','#20253f'),col+'63',1.4);
   for(let j=0;j<7;j++)line(378+j*4,473+j*6,395+j*4,473+j*6,'#0a132f',3.2);
   rest()
  }
 }
 rest();grit(7)
},.66)))
function widen(o,x,y,a,b){
 if(!extension){blit(o,x,y);return}
 const scale=o.c.width/o.w;
 // 原样保留两端，延长中段。分界多取一个采样点，避免亚像素接缝。
 const portion=(u,w,dest,size)=>ctx().drawImage(o.c,u*scale,0,w*scale,o.c.height,x+dest,y,size,o.h);
 portion(0,a+1,0,a+1);portion(a,b-a+1,a,b-a+extension+1);portion(b,o.w-b,b+extension,o.w-b)
}
function kitEnds(o,x,y,cut){
 if(!extension){blit(o,x,y);return}
 save();rectClip(-140,0,cut+140,577);blit(o,x,y);rest();
 save(extension,0);rectClip(cut,0,950-cut,577);blit(o,x,y);rest()
}
function desk(k){widen(tables[k](),-93,366,304,670)}
// 只移动主角和主操作区，第一位助手入场时不挤占下一席。
function leadSeat(scene,...args){
 save(scene.solo*132,0);
 const hands=puppet(scene,0,...args);
 rest();
 return hands
}
function eyeGlasses(p,r){
 const {yaw,down}=p;
 save(p.x,p.y,p.tilt);save(sin(yaw)*r.rx*.78+18*yaw,36+sin(down)*r.ry*.72+down*15);
 ctx().scale(cos(yaw*.87),cos(down*.58));
 for(let d of [-1,1]){
  save(d*53,2-d*yaw*5);line(d*33,-7,d*53,-15,'#4e2723',7);
  glow('#4c271ece',5,0,4);ring(0,0,35,'#382021',9);reset();ring(0,0,35,copper(-36,36),4.5);
  dot(0,0,31,grad(-28,-34,24,32,'#fffdd692','#ffeacc12','#9cf0ff11','#d6eaff4f'));arc(0,0,27,-2.88,-1.85,'#ffffffa8',4);
  brassBolt(d*35,-6,4);rest()
 }
 path('M-17 -2 Q0 -15 17 -2',null,'#4a2a21',7);path('M-17 -4 Q0 -16 17 -4',null,copper(-16,-4),3.4);rest();rest()
}
function helpMate(scene,x,opts,grips,tint){
 if(!scene.actors[1])return null;
 return puppet(scene,1,x,266,.78,{tilt:.045*sin(scene.actors[1].time*PI*.75),look:-.6,down:.11,yaw:-.2,open:.25,...opts},grips,tint)
}
function glowOnFace(x,y,c,a){return ()=>{alpha(a,()=>halo(x,y,180,180,c+'aa'))}}
function impact(x,y,amount,color){
 alpha(amount,()=>{for(let j=0;j<3;j++){save(x,y,-.42+j*.62);box(-3,-25-15*amount,6,13+amount*7,3,color);rest()}})
}
function pinwheel(x,y,scale,angle){
 save(x,y,angle);ctx().scale(scale,scale);
 path('M-37 0H37M0 -39V39',null,'#ffb45894',1.3);ring(0,0,28,'#bc6b28',1.7);ring(0,0,25,'#fff4ae',1.5);
 for(let j=0;j<8;j++){
  save(0,0,j*PI/4);ctx().scale(j%2?.58:1,j%2?.58:1);
  poly([[0,-36],[8,0],[-8,0]],'#d27829');poly([[0,-36],[8,0],[0,0]],'#fedd7f');rest()
 }
 dot(0,0,6,'#a24324');dot(0,0,4,'#ffec9f');rest()
}
let extension=0;
function sleeves(hand){hand(-1,'arm');hand(1,'arm')}
function fingers(hand){hand(-1,'fingers');hand(1,'fingers')}

// 每个指节以手掌为坐标原点。将选中的指腹对准目标，反推掌根和腕点。
// 另一根手指在换位时抬起，直到指腹接触才压动按键。
function wristPose(x,y,a,m,s,pose,load,cool=.14,warm=0){
 const h={x,y,a,m,s,pose,load,cool,warm,roll:0};
 const [wx,wy]=pose.wrist;
 h.wrist=[...posePoint(h,wx,wy),load];
 return h
}
function posePoint(h,x,y){
 return [h.x+h.s*(cos(h.a)*h.m*x-sin(h.a)*y),h.y+h.s*(sin(h.a)*h.m*x+cos(h.a)*y)]
}
function padPoint(h,i){
 const [x,y,,r]=h.pose.fingers[i+1][2];
 const p=posePoint(h,x,y);p[1]+=r*h.s;return p
}
function touch(x,y,m,s,load,digit=0,lift=0,twist=0,spread=0){
 const r=sin(twist),a=m*1.51+twist,hold=.18+.69*load;
 const pose={palm:[-10,0,1,21.6,21.4,17.9],wrist:[-20,0],
  fingers:[[[-16,-6,1,10.9],[-11,-22+4*r,6,10.3],[-1+6*lift,-23+4*hold,4,9.4]]]};
 for(let j=0;j<3;j++){
  const side=j-1,active=1-clamp(abs(digit-j)),reach=active+(1-active)*spread;
  const pressure=load*active,follow=1.2*lift*(j===1?-1:1);
  const lateral=side*(14.5+2*lift),tip=12.3+(j===1?.9:0)+reach*(10.1-1.5*lift)-pressure*.83+follow;
  const curl=18.3+3.1*(1-reach)+2.8*lift-5.8*pressure;
  pose.fingers.push([[-13,lateral*.76,4,11.7],[5+reach*5,lateral*.92,curl,10.8],
   [tip,lateral+1.3*r,8.9-reach*6+lift*3,8.9-.45*abs(side)+.65*pressure]])
 }
 const h=wristPose(0,0,a,m,s,pose,hold,.27);
 const low=floor(digit),hi=Math.ceil(digit),p=padPoint(h,low),q=padPoint(h,hi);
 const dx=x-mix(p[0],q[0],digit-low),dy=y-mix(p[1],q[1],digit-low)-lift*13.5;
 h.x+=dx;h.y+=dy;h.wrist[0]+=dx;h.wrist[1]+=dy;
 h.contact={x,y,load,digit,lift};return h
}
function keyAction(t,keys,m,size,phase=0,work=1){
 const pos=mod(t/8*keys.length+phase,keys.length),i=floor(pos),r=pos-i;
 const a=keys[i],b=keys[(i+1)%keys.length];
 const pressure=work*beat(r,.034,.15,.245,.4);
 const lift=1-work+work*beat(r,.4,.615,.675,.976);
 const shift=smo(r,.42,.96),x=mix(a[0],b[0],shift),y=mix(a[1],b[1],shift);
 const spin=m*.085*sin(t*PI*.75+phase)+.11*(b[0]-a[0])/55*lift;
 const h=touch(x,y+2.8*pressure,m,size,pressure,mix(a[2],b[2],shift),lift,spin);
 h.button=a[3];h.depth=pressure;return h
}
// 翻书。先把拇指送到纸页背面，食指拉起纸角，翻过书脊时依次松指。
function pageHand(t,f){
 const pinch=beat(t,4.43,4.88,5.61,5.90),unfold=beat(t,5.62,5.98,6.32,6.97);
 const reach=beat(t,4.27,4.88,5.79,6.96),settle=bump(t,6.98,.17);
 // 在书脊稍前开始制动，纸页依靠惯性向左落。右腕留在书脊这一侧。
 const limit=.407,F=f<limit?f:limit+.094*(1-exp(-(f-limit)/.094));
 const curl=sin(PI*F),wing=cos(PI*F);
 const x=mix(410,287+144*wing,reach)+6*unfold;
 const y=mix(438+3*settle,422-92*curl,reach)-19*sin(PI*reach)+6*unfold;
 const a=-.46+.42*reach+.39*curl*reach-.41*unfold;
 const pose={palm:[-13,2,0,21.4,22,17.5],wrist:[-21,2],
  fingers:[[[-10,-7,-1,11],[-1,-23,0,11],[10+9*pinch,-19+9*pinch-5*unfold,1+6*unfold,9.3]]]};
 for(let j=0;j<3;j++){
  const d=j-1,y=d*(14.2+unfold*3)+2;
  const open=unfold+(.5-.5*pinch)*.27;
  const length=[19.7,17.6,11.5][j]+6*open-(j+1)*2.2*pinch;
  pose.fingers.push([[-14,y*.65+3,5,11.3],[1,y*.98,21+2*pinch,10.5],
   [length,y+2.1*pinch,8-4*open,9.5-.37*abs(d)]])
 }
 return wristPose(x,y,a,-1,.83,pose,.33+.52*pinch,.02,.22)
}

function volume(x,y,w,h,c,skew=0){
 save(x,y,skew);
 const b=w*.5;
 shadow(0,1,b+20,12);box(-b,-h,2*b,h,6,c,'#33182a',1.4);
 box(-b,-h+3,2*b,h-6,5,hg(-b,b,'#29171d94','#ffffff20','#15092330','#09071b77'));
 for(let d of [-1,1])for(let xx of [b-11,b-16])line(d*xx,-h+3,d*xx,-3,'#fcc675cf',1.8);
 box(-.27*w,-h*.73,w*.54,h*.47,3,'#170d1b45','#eac3749b',.85);
 line(-w*.17,-h*.5,w*.17,-h*.5,'#ffdfa49e',1.6);
 poly([[-b+2,-h+2],[-b+15,-h-5],[b-12,-h-5],[b-2,-h+2]],'#f7dab0');
 line(-b+3,-h+2,b-3,-h+2,'#ffd78488',1.5);rest()
}
const scholarKit=material(924,()=>layer(980,438,()=>{
 save(89,-99);
 save(20,468);
 shadow(0,8,102,22);oval(0,-2,54,12,copper(-14,9));
 box(-6,-150,12,146,4,metal(-6,6));oval(0,-8,40,10,copper(-21,1));box(-15,-38,30,31,9,metal(-15,15));
 path('M-1 -104Q-34 -128 -45 -169M1 -104Q39 -131 47 -169',null,'#733c21',9);
 path('M-1 -104Q-34 -128 -45 -169M1 -104Q39 -131 47 -169',null,'#f5cc78',4);
 halo(0,-128,151,150,'#ffbc4473');
 save(4,-157,.024);
 glow('#ffb334',24);oval(0,8,78,12,'#fffab7');reset();
 path('M-82 5Q-85 -55 -50 -55H53Q84 -55 81 5Z',hg(-83,79,'#18302c','#0d7654','#57c486','#109168','#063831'),'#ead590',2.5);
 path('M-62 -17Q-60 -43 -44 -44H24',null,'#c4ffcb85',6);
 path('M-78 2H79',null,'#f4bb4a',6);line(-68,6,67,6,'#ffffdf',5);
 halo(0,24,160,118,'#ffb82470');halo(0,7,81,22,'#fffebeaa');
 line(56,9,56,65,'#cb8a36',2);dot(56,65,5,metal(51,61));rest();rest();
 volume(782,486,142,26,'#364d65',-.01);volume(776,454,136,31,'#8c3b30',.03);
 volume(775,421,130,25,'#286253',-.026);
 save(801,392);ctx().scale(.91,.91);
 shadow(0,-1,51,11);oval(0,-5,36,7,copper(-14,1));
 box(-6,-55,12,51,4,metal(-6,6));save(0,-70,.32);
 dot(0,0,53,rad(-15,-15,72,'#75caba','#267880','#143443'));
 const map='#dda75d';
 path('M-46 -21L-25 -40 -19 -26 -5 -26 6 -13 -7 6 -14 6 -12 18 -21 21 -30 6 -44 4Z M19 -41Q45 -31 50 -7L39 3 34 23 13 41 8 23 16 11 7 2 9 -10 0 -15 20 -23Z',map);
 for(let i of [-1,1])oval(0,0,23,53,null,'#fff7c185',1.3,i*.14);
 oval(0,0,53,10,null,'#ffd491a6',1.9);ring(0,0,55,copper(-56,57),5);
 arc(0,0,65,-1.56,1.58,metal(-30,68),6);line(0,-65,0,-55,'#efc376',7);line(0,55,0,65,'#efc376',7);rest();rest();
 rest();grit(5)
},.68))
const atlas=material(75,()=>layer(382,186,()=>{
 save(190,127);
 const skin='M0 -80Q-60 -106 -134 -98L-166 4Q-85 -12 0 13Q82 -10 166 4L134 -98Q60 -106 0 -80Z';
 glow('#3b101dc7',13,4,12);save(0,12);path(skin,'#1c3c38','#f5c05b',4);rest();reset();
 for(let a of [-1,1]){
  save();ctx().scale(a,1);
  const page='M0 -89Q60 -113 137 -109L160 -7Q63 -14 0 6Z';
  for(let k=16;k>0;k-=2){save(0,k);path(page,k%4?'#c48d55':'#ffdf96','#c18b4b',1);rest()}
  path(page,hg(0,158,'#98613e','#f8d489','#fff3bc','#ffebba','#e8b673'),'#ffeaae',2);
  path('M9 -83Q60 -104 128 -101L147 -16Q56 -18 10 -4Z',null,'#bc8154',1.4);
  for(let i=0;i<8;i++){
   save(18,-77+i*9.1);ctx().transform(1,-.108,.12,1,0,0);
   for(let j=0;j<(i%3===2?2:4);j++){let l=ran(14,22);box(j*26+ran(0,3),0,l,2,1,'#8853348c')}rest()
  }
  rest()
 }
 line(0,-88,0,5,'#a56939b3',2);
 path('M46 -2L53 39L67 29L82 36L73 -7Z',hg(43,77,'#88132a','#e44735','#a41b32'),'#ffcb5e',1);
 save(-70,-56,-.13);oval(0,0,43,36,'#f9de98');pinwheel(0,0,1,-.08);rest();
 rest();grit(6)
},.88))
function flipLeaf(f){
 if(f<=0||f>=1)return;
 const c=cos(PI*f),r=sin(PI*f);
 const X=140*c,Y=-85-93*r;
 save(287,499);ctx().globalAlpha*=beat(f,0,.045,.87,1);
 const a=[0,-90],b=[X,Y-22],d=[1.13*X, Y+79];
 shadow(X*.47,-7,155,16,'#682e2954');
 const page=new Path2D();page.moveTo(...a);page.quadraticCurveTo(74*c-r*12,-117-66*r,...b);
 page.lineTo(...d);page.quadraticCurveTo(87*c-r*22,-19-70*r,0,6);page.closePath();
 ctx().fillStyle=hg(-90,115,'#efc378','#ffebb0','#fff6cd','#eed39c');ctx().fill(page);ctx().strokeStyle='#edc67a';ctx().lineWidth=2;ctx().stroke(page);
 ctx().clip(page);
 if(abs(c)>.06)for(let j=0;j<8;j++){
  ctx().beginPath();ctx().moveTo(16*c,-78+j*9);ctx().quadraticCurveTo(74*c-r*16,-98+j*9-67*r,X*.91,Y-5+j*9);paint(null,'#90563687',2.1)
 }
 rest()
}
function magnifier(h,m){
 wrist(h,()=>{
  const cy=-93;
  box(-7,-43,14,80,6,metal(-7,7));
  box(-11,-35,22,79,10,hg(-11,11,'#402120','#d4853e','#653121','#281622'),'#4d2620',2);
  for(const y of [-36,-29,32,38])box(-12,y,24,5,2,copper(y,y+5));
  save(0,cy);
  glow('#33181678',9,4,7);ring(0,0,54,'#562a12',13);reset();
  ring(0,0,54,copper(-54,54),9);ring(0,0,49,'#fff1b8',2);
  dot(0,0,47,grad(-40,-33,36,45,'#ffffff90','#abfaff60','#7fe0ff48','#5376a975'));
  save();ctx().beginPath();ctx().arc(0,0,47,0,tau);ctx().clip();
  const [cx,cy2]=pose(h.x,h.y,h.a,0,-93);
  save(0,0,-h.a);ctx().scale(1.32,1.32);
  blit(atlas(),287-cx-190,499-cy2-127);
  rest();rest();
  arc(0,0,40,-3.21,-1.89,'#ffffffbb',5);arc(0,0,42,-1.7,-1.48,'#fffce0bb',4);arc(0,0,41,.52,1.07,'#eef8ffbc',2.7);
  twinkle(-34,-38,18,m);rest()
 })
}
function research(scene){
 const {time:t,actors:[lead,mate]}=scene,w=lead.work,u=pulse(t),scan=w*beat(t,.20,1.58,3.72,4.84),f=smo(t,4.85,6.70),curl=w*sin(PI*f);
 const find=bump(t,2.82,.19)+.5*bump(t,3.16,.16);
 const lensX=166-18*curl+scan*(49+18*sin(2*u-2.81)),lensY=345+scan*(96+5*sin(3*u));
 const angle=1.24+.26*scan+.05*sin(u*3);
 const left=paw(lensX-93*sin(angle),lensY+93*cos(angle),angle,'driver',{s:.91,set:0,roll:.16,load:.67,curl:.8,warm:.32});
 const right=park(pageHand(t,f),423,442,-.57,w);
 park(left,87,435,1.54,w);
 const v=mate?.time??0,busy=mate?.work??0;
 const carry=busy*beat(v,.04,1.35,3.73,4.57),rock=sin(pulse(v)*5)*carry,thud=busy*bump(v,4.57,.10);
 const bx=595-19*carry+8*rock,by=498-57*carry+5*rock+1*thud,ba=-.045*carry+.07*rock;
 const handles=[-1,1].map(d=>hold(...pose(bx,by,ba,d*69,-44),ba+d*.13,-d,.69,.5+carry*.35));
 const a=leadSeat(scene,261,207,.94,{dx:6*scan-8*curl,dy:9*scan+5*curl-8*find,down:.17+.06*scan,yaw:-.094*scan+.21*curl+.07,look:-.67*scan+.6*curl,tilt:-.045-.07*scan+.19*curl,accessory:eyeGlasses,open:find*.73,joy:find,roll:.036*sin(u*2)},[left,right],glowOnFace(-117,93,'#ffc444',.49));
 const b=helpMate(scene,609,{dx:-10*carry+4*rock,dy:-12*carry+9*thud+3*rock,tilt:-.09*rock-.07*carry,down:.12+.11*thud,yaw:-.19*scan-.09,open:.15+.59*carry,close:thud,hop:thud,joy:thud},handles);
 desk(0);kitEnds(scholarKit(),-89,99,390);
 save(scene.solo*132,0);
 blit(atlas(),97,372);alpha(w,()=>flipLeaf(f));
 halo(43,462,164,72,'#ffbf554a');rest();
 if(b){shadow(588,500,121,22,'#290f21a8');
 sleeves(b);b.prop(()=>{save(bx,by,ba);volume(0,0,161,26,'#26514f',-.012);volume(-7,-31,141,26,'#b85131',.026);volume(1,-62,152,24,'#38527d',-.012);rest()});
 fingers(b)}
 save(scene.solo*132,0);a(1);a(-1,()=>magnifier(left,find));hints(389,147,find,.87);rest();
 if(b)twinkle(671,399,11,busy*bump(v,4.7,.15))
}

// 办公 · 笔尖与签名使用同一条曲线，印章底面触纸后才留下印色。
function seal(x,y,s,ink=false){
 save(x,y,-.24);ctx().scale(s,s);
 if(!ink){
  glow('#64202ca6',4,2,4);
  for(let i=0;i<13;i++)dot(19*cos(i*tau/13),19*sin(i*tau/13),7.5,'#c43938');
  reset();dot(0,0,23,rad(-7,-10,36,'#ff855b','#eb463b','#931932','#641327'));
  ring(0,0,19,'#ff9773',2);ring(0,0,16,'#981e2a',1.7);gemStar(0,0,14)
 }else{
  const red='#bd3530';
  ring(0,0,30,red,4);ring(0,0,23,red,1.6);
  path('M-15 -2L-6 9L14 -9',null,red,6);
  for(let i=0;i<10;i++)dot(26*cos(i*tau/10),26*sin(i*tau/10),1.4,red)
 }
 rest()
}
function letter(x,y,r,size=1){
 save(x,y,r);ctx().scale(size,size);glow('#6326148f',7,0,7);
 box(-81,-44,162,94,6,vg(-41,50,'#fff8d7','#f6cf86'),'#e7b260',2);reset();
 path('M-79 45L-6 -7Q0 -11 6 -7L79 45',null,'#ce8446',1.8);
 glow('#763a2b9e',5,0,4);
 path('M-80 -37Q-80 -46 -73 -46H73Q81 -46 81 -37L9 9Q0 15 -9 9Z',vg(-44,11,'#fff9e1','#ffe2ab'),'#d29e59',1.8);reset();
 path('M-75 -37L-8 6Q0 10 7 6L75 -37',null,'#fffbe8',2.3);
 seal(0,5,.88);rest()
}
const supplies=material(152,()=>layer(967,363,()=>{
 save(88,-174);
 // 金属文件筐、错落的文件夹和纸张。
 save(810,467);ctx().scale(.89,.97);shadow(0,6,94,18);
 box(-57,-102,114,108,9,vg(-99,0,'#995435','#5b3831'));
 for(let i=0;i<4;i++){
  save(-22+i*15,-38,(i-1.5)*.16);
  const base=['#c59030','#358579','#c05a38','#3c7177'][i],h=[145,115,132,99][i];
  box(-44,-h,87,h,7,base,'#59382f',1.9);
  box(-39,-h+3,77,h-7,4,'#f8e3b8');box(-35,-h+8,69,h-13,4,'#fff9da','#b6996c',1);
  box(-44,-h+16,88,h-11,6,base,'#71402a',1.3);
  box(-43,-h+6,36,24,7,base);line(-36,-h+12,-15,-h+12,'#ffefbdad',2);rest()
 }
 path('M-65 -77H-12L0 -59H68V-1Q68 7 56 7H-53Q-65 7 -65 -3Z',vg(-77,10,'#cc8350','#a6633a','#73422e'),'#f5b46d',2);
 for(let a of [-1,1])brassBolt(52*a,-13);
 box(-24,-39,48,24,4,copper(-38,-15));box(-19,-34,38,14,3,'#fff1bf');line(-12,-27,10,-27,'#98663a',2);rest();
 // 黄铜笔架与羽毛笔。
 save(18,469);shadow(5,9,78,21);
 save(5,-68,-.25);glow('#2a133850',6,2,5);
 const feather='M0 2Q-50 -36 -41 -100L-27 -89Q-49 -137 -9 -201Q11 -171 18 -132L10 -120L21 -124Q39 -87 8 -45L25 -59Q24 -18 0 2Z';
 path(feather,hg(-45,24,'#bf6931','#f8b24a','#fff0ad','#e88130'),'#ffdb8d',1.1);reset();
 save();ctx().clip(new Path2D(feather));
 for(let j=-180;j<-12;j+=4){line(-48,j-1,-6,j+26,'#fffab454',.97);line(-6,j+27,38,j-11,'#a3522547',1.35)}
 rest();path('M0 5Q-15 -98 -9 -193',null,'#fff4c3',3);rest();
 box(-42,-60,84,66,13,hg(-41,44,'#0d1528','#475373','#2d465a','#0c182b'),'#332538',2.4);
 box(-24,-76,48,25,7,metal(-23,25));oval(0,-75,24,5,'#221b2b','#ffc971',3);
 box(-37,-46,74,6,2,copper(-46,-40));box(-39,-5,78,9,4,copper(-5,4));
 gemStar(1,-23,13);rest();
 shadow(598,503,123,20);
 box(486,452,213,50,8,vg(452,502,'#683324','#bc7843','#714127'),'#5f321e',2);
 for(let i=0;i<3;i++){
  save(591,478-6*i);ctx().scale(1,.48);letter(i*3,0,(i-1)*.06,1.17);rest()
 }
 rest();grit(4)
},.68))
const agreement=material(184,()=>layer(430,186,()=>{
 save(220,96,-.034);glow('#3410129f',9,0,5);
 path('M-136 -60H144L166 64H-173Z','#a96031','#582d24',3);
 path('M-129 -58H136L159 59H-162Z','#f3cd80','#aa703c',2);
 for(let i=3;i>=0;i--){save(i*.94,i*1.5);
 path('M-124 -65H127L150 49H-151Z',vg(-66,54,'#ffecc9','#fff7d4','#ffe8b5'),'#b4946b',1.4);reset();rest()}
 path('M-115 -58H118L139 42H-140Z',null,'#ca9d62',1.2);
 for(let j=0;j<3;j++)for(let l=0;l<4;l++){let x=-100+l*39-j*2;line(x,-25+j*10,x+ran(24,34),-25+j*10,'#af7e5391',3)}
 line(-50,-42,47,-42,'#a25a32',5);line(-104,30,36,30,'#ae745c',1);
 box(-49,-72,99,21,5,vg(-72,-51,'#a7662b','#fff1b8','#b47331'),'#854b22',1.6);
 box(-26,-83,53,13,5,metal(-26,26));brassBolt(-36,-60,4);brassBolt(36,-60,4);
 rest();grit(6)
},.84))
function scriptPoint(v){
 let z=v*tau;
 return [177+121*v+4.1*sin(z*5),471-6*v-7.6*sin(z*4)-1.92*sin(z*8)-8*bump(v,.13,.06)]
}
function fountain(hand){
 wrist(hand,()=>{
  glow('#371b264b',5,3,3);
  box(-7,-100,14,148,6,hg(-7,7,'#0c1b33','#4c8c86','#174d4d','#101526'),'#122b38',1);reset();
  box(-7,-100,14,12,4,metal(-7,7));box(-8,-78,16,5,1,metal(-8,8));box(-7,36,14,8,2,metal(-7,7));
  path('M-5 44L-8 54 0 72 8 54 5 44Z',metal(-8,8),'#935b31',1);dot(0,53,2,'#633520');line(0,54,0,72,'#312233',1.6);
  box(-6,-91,2.7,38,1,metal(-7,-3))
 })
}
function stamper(g,hit){
 wrist(g,()=>{
  glow('#5e172465',6,1,4);
  oval(0,61,39,8,vg(53,69,'#70251f','#391522'));box(-39,46,78,17,4,vg(46,63,'#813220','#3c1418','#a42e25'),'#5c170e',1.2);
  box(-37,29,74,22,5,hg(-37,37,'#8d1f21','#ff7053','#e03726','#a72223','#6b111c'),'#7e1418',1.5);reset();
  box(-39,42,78,7,2,metal(-39,39));box(-25,22,50,10,3,metal(-25,25));
  path('M-22 25Q-6 11 -19 -17C-57 -65 54 -68 19 -17Q6 11 22 25Z',hg(-25,25,'#85292c','#f64c36','#d3241e','#741614'),'#811c19',1.4);
  oval(-8,-43,9,3,'#ffae91',null,1,-.25);box(-20,-26,40,6,2,metal(-20,20));
  line(-28,33,9,33,'#ffad81',2);alpha(hit,()=>halo(0,62,69,20,'#ffac376b'))
 })
}
function office(scene){
 const {time:t,actors:[main,mate]}=scene,u=pulse(t),v=smo(t,.82,3.43);
 const writing=beat(t,.27,.82,3.43,4.15),sign=beat(t,3.45,4.37,5.49,6.55);
 const [xt,yt]=scriptPoint(v),a=-.82-.075*sin(v*tau*5)+.32*sign;
 const progress=beat(t,0,.38,7.37,7.99);
 const pen=paw(mix(141+v*41*progress,xt+72*sin(a),writing),mix(365+6*cos(3*u)-17*sign,yt-72*cos(a),writing)-10*sin(writing*PI),a,'pen',{s:1,load:.53+.33*writing,curl:.67+.15*writing,pressures:[0,1,2].map(j=>.32+writing*(.47+.12*sin(v*11+j))),roll:.21*sin(v*18)*writing});
 const drive=beat(t,4.38,4.76,5.04,5.59),kick=bump(t,4.77,.068),up=beat(t,3.68,4.39,5.62,6.35);
 const sx=389+12-12*sign,sy=mix(379+6*cos(2*u)-60*up,463-63,drive);
 const stamp=paw(sx,sy,-.17*(1-sign),'driver',{set:0,m:-1,s:.9,load:.56+.4*drive,curl:.54+.26*drive,roll:.15*up});
 park(pen,138,418,-1.33,main.work);
 park(stamp,408,403,0,main.work);
 const mt=mate?.time??0,busy=mate?.work??0;
 const deliver=busy*beat(mt,.35,1.65,3.18,4.23),fold=busy*beat(mt,5.32,6.15,6.73,7.73);
 const ex=592-31*deliver+11*fold,ey=453-64*deliver-51*fold,ang=-.04-.18*deliver+.13*fold+.024*sin(3*pulse(mt));
 const hands=[-1,1].map(d=>hold(...pose(ex,ey,ang,d*77,2),ang,-d,.71,.71));
 const lead=leadSeat(scene,258,214,.94,{dx:16*writing*v+29*sign,dy:12*writing-11*up+17*drive+6*kick,yaw:-.14+.24*v*progress+.18*sign,look:-.6+v*progress+.45*sign,down:.17+.082*writing,open:.06+.44*up,tilt:-.075+.18*sign+.023*sin(u*3),close:beat(t,4.67,4.78,4.94,5.05),joy:up,poles:[[-19,24],[24,21]]},[pen,stamp]);
 const mini=helpMate(scene,609,{dx:-31*deliver,dy:-8*deliver-11*fold+9*bump(mt,4.9,.14),tilt:.06-.2*deliver,look:-.51-.29*deliver,down:.12+.06*drive,yaw:-.19-.11*deliver,close:fold,joy:fold,open:.1+.49*fold+.3*deliver,hop:fold},hands);
 desk(1);
 if(mini)kitEnds(supplies(),-88,174,707);
 else{
  save();rectClip(-100,120,290,430);blit(supplies(),-88,174);rest();
  save();rectClip(710,120,185,430);blit(supplies(),-88,174);rest()
 }
 save(scene.solo*132,0);blit(agreement(),65,363);
 alpha(1-smo(t,7.34,7.92),()=>{
  const pts=Array.from({length:99},(_,i)=>scriptPoint(i*v/98));
  if(v>.001)poly(pts,null,'#193256',3.1,false);
  alpha(smo(t,5.04,5.16),()=>seal(389,463,.93,true))
 });
 shadow(sx,464,64,24,'#59351a91');shadow(174+107*v*progress,484,67,14,'#3820153d');
 lead(-1,()=>fountain(pen));lead(1,()=>stamper(stamp,kick));
 impact(427,428,main.work*bump(t,4.81,.129),'#ffd66a');twinkle(419,446,17,bump(t,5.58,.21));
 rest();
 if(mini){
  sleeves(mini);mini.prop(()=>letter(ex,ey,ang));fingers(mini);
 box(483,488,218,21,5,vg(488,509,'#efa967','#ae6430','#784229'),'#642828',1.5);
 box(560,491,61,14,3,metal(560,623));box(572,495,37,4,2,'#643a28');
  twinkle(ex+26,ey-8,13,busy*bump(mt,6.38,.21))
 }
}

// 影音 · 场记板铰链、右手和活动拍杆共用旋转轴。
const soundLight=['#7cafff63','#ff81cd63'].map(color=>material(13,()=>layer(32,222,()=>{
 halo(16,111,15,109,color)
},.45)));
function wallMusic(t){
 const u=pulse(t);
 save();ctx().globalAlpha*=.48;
 for(let i=0;i<44+extension/15.1;i++){
  const x=67+i*15.1,h=7+(.5+.5*sin(i*.25+u*3))*(36+30*sin(i*1.7+u*9))*mix(.48,1,beat(t,1,1.39,6.6,7.7));
  const left=x<400+extension/2;
  blit(soundLight[left?0:1](),x-16,2);
  box(x,113-h,6,h*2,4,left?'#7cafff':'#ff81cd')
 }
 rest();
 for(let x of [-18,825+extension]){
  const b=.5+.5*sin(u*12+.35*sin(4*u));
  alpha(.4+.5*b,()=>{ring(x,289,44+b,inks[2],3);halo(x,289,61,61,'#e545c47e')})
 }
}
function headset(p){
 save(p.x,p.y,p.tilt);
 for(let d of [-1,1]){
  save(d*(147-11*abs(p.yaw))+p.yaw*28,16-p.down*10,d*.035);
  ctx().scale(d*(1-p.yaw*d*.75),1);
  glow('#db87ff',11);
  oval(7,0,38,73,hg(-32,41,'#65469f','#332446','#593886'),'#ffbcee',3);reset();
  oval(12,-1,29,58,grad(3,-58,40,63,'#352957','#170d32','#3f3075'),'#a799fc',2.4);
  for(let j=-2;j<=2;j++){
   const h=13+7*cos(j*1.45)+5*sin(p.lag*22+j);
   box(10+j*7,-h,4,h*2,3,j>0?'#7edbff':'#ff8ccd')
  }
  rest()
 }
 rest()
}
function reelAt(x,y,r,a){
 save(x,y,a);ctx().scale(r/65,r/65);glow('#180a2fbd',11,1,5);
 dot(0,0,66,steel(-66,65));reset();
 dot(0,0,61,grad(-48,-42,49,62,'#f7f6ff','#9dafed','#47527e','#c2b5fc'));ring(0,0,58,'#effaffaa',1.7);
 for(let i=0;i<6;i++){save(0,0,i*tau/6);
  dot(0,-38,15.5,'#181126','#f3d8ffbf',1.3);arc(0,-38,11,-PI,0,'#525171',2);rest()}
 dot(0,0,16,'#333151','#8c8db7',2);
 dot(0,0,11,steel(-11,11));dot(0,0,5,'#382045');rest()
}
function clapBar(width,top){
 box(0,-23,width,23,3,vg(-24,0,'#4d4665','#201c33','#131427'),'#262637',1.4);
 save();rectClip(0,-23,width,23,3);
 if(!top){ctx().translate(0,-23);ctx().scale(1,-1)}
 for(let x=9;x<width;x+=44)poly([[x,-23],[x+23,-23],[x+42,0],[x+19,0]],vg(-23,0,'#fffdf2','#d7d6f4'));
 rest();line(5,-22,width-4,-22,'#ffffff88',1.2)
}
function slate(x,y,r,a){
 save(x,y,r);
 glow('#170e2eb0',11,2,8);box(-92,-51,184,101,8,vg(-51,46,'#343856','#1c223e','#17192d'),'#76618d',1.6);reset();
 save(-92,-16);clapBar(184,false);rest();
 save(-92,-39);ctx().translate(6,0);ctx().rotate(-a);ctx().translate(-6,0);clapBar(184,true);rest();
 path('M-90 -58H-79L-61 -23H-90Z',steel(-92,-60),'#141525',1.7);
 for(let [bx,by] of [[-85,-51],[-83,-29],[-71,-29]])dot(bx,by,3,'#222137');
 for(let j=0;j<5;j++)box(-73+j*30,-11,25,4,1,['#ff585d','#ffd17b','#9ef9b4','#79d7ff','#caa8ff'][j]);
 line(-38,-1,-38,39,'#e3e7f2',1.8);line(17,-1,17,39,'#e3e7f2',1.8);
 line(-79,37,78,37,'#e3e7f2',1.8);text('03',-58,19,20,'#f7fcff');text('01',-11,18,25,'#fff9e8');text('TAKE',49,8,9,'#9cace8');text('02',49,24,17,'#fff');
 rest()
}
function jog(x,y,theta,r){
 save(x,y);ctx().scale(r,r*.63);glow('#0b0b18d4',8,3,11);dot(0,5,70,'#101433');reset();
 ring(0,2,65,'#fb8dff',3);
 for(let j=0;j<48;j++){save(0,0,j*tau/48);line(0,-62,0,j%4?-59:-55,'#d6acff',2);rest()}
 save(0,0,theta);
 dot(0,0,51,grad(-30,-38,36,40,'#6276ad','#132044','#7684b3'),'#9691d4',3);
 dot(0,0,41,'#202344');ring(0,0,35,'#ab8bdf',1.7);
 dot(0,0,30,hg(-31,30,'#353769','#394778','#2e2e54'));
 line(0,-49,0,-31,'#ee87ff',6);dot(0,-40,4,'#fff6fc');rest();
 poly([[-6,-14],[15,0],[-6,14]],'#d8e9ff');rest()
}
const mixer=material(2385,()=>layer(507,196,()=>{
 save(-17,-368);
 const shape='M99 398H460L504 501Q510 517 482 517H54Q38 517 48 495L81 411Q86 398 99 398Z';
 glow('#120f2ade',9,2,6);save(0,14);path(shape,vg(398,516,'#8b8bce','#332343','#16132b'),'#100e21',3);rest();reset();
 path(shape,vg(398,517,'#151d3d','#384068','#282843'),'#8fa4da',2.5);
 save();ctx().clip(new Path2D(shape));
 path('M104 400H302L285 517H62Z','#0c13235f');
 for(let j=0;j<5;j++){
  const x=121+34*j;
  box(x-4,411,8,70,3,'#0a0b20','#585680',1);
  for(let a=0;a<9;a++)line(x-11,415+7.6*a,x-7,415+7.6*a,'#d2d7fd',1)
 }
 for(let j=0;j<7;j++){
  box(84+j*27,489,22,16,3,'#0b0d27');
  box(85+j*27,487,20,15,3,['#f46089','#ffbf62','#f3e467','#57d7bf','#6fc8ff','#be89ff','#f478bb'][j])
 }
 box(266,410,32,73,3,'#0b1424','#5c6595',1.5);
 for(let i=0;i<6;i++){
  const x=315+i*27;dot(x,410,10,'#080d22');dot(x,407,9,steel(x-9,x+9));line(x,407,x+4,401,'#252c45',2)
 }
 for(let i=0;i<4;i++){box(296,491+i*5,130,2,1,'#0d1026')}
 rest();rest();grit(5)
},.68))
function media(scene){
 const {time:t,actors:[lead,mate]}=scene,u=pulse(t);
 const mt=mate?.time??0,busy=mate?.work??0,mu=pulse(mt);
 const hit=busy*(bump(mt,1.68,.092)+bump(mt,6.19,.094));
 const open=.49*beat(mt,.24,1.07,1.39,1.68)+.38*beat(mt,5.09,5.75,5.93,6.19);
 const angle=busy*(.92*open+.057*bump(mt,1.76,.061)+.046*bump(mt,6.28,.062));
 const lift=busy*(beat(mt,.08,.76,2.1,2.78)+beat(mt,4.95,5.45,6.56,7.38));
 const x=617+6*sin(mu*2),y=456-9*lift+5*hit,tilt=-.058-.048*lift+.018*sin(3*mu);
 const handA=hold(...pose(x,y,tilt,-83,-3),tilt,1,.72);
 const [hingeX,hingeY]=pose(x,y,tilt,-86,-39);
 const handB=hold(...pose(hingeX,hingeY,tilt-angle,151,-11),tilt-angle,-1,.69,.58+.29*lift+.11*hit);
 const move=beat(t,1.59,2.78,4.87,5.87)+.27*beat(t,6.13,6.52,7.22,7.87);
 const yF=463-40*move+7*sin(5*u)+2*sin(9*u);
 const h0=touch(189,yF-1,1,.89,.51+.17*move,.12,0,.04*sin(3*u),.22);
 const angleJ=-.64+.38*cos(2*u)+.38*sin(u*3)+1.24*move;
 const h1=touch(381+41*sin(angleJ),454-25.83*cos(angleJ),-1,.87,.59+.14*move,.21,0,.31*angleJ,.68);
 park(h0,152,410,1.36,lead.work);
 park(h1,403,408,-1.42,lead.work);
 const beatHead=sin(8*u)*3.2+3.8*bump(t,1.82,.11)+5*bump(t,6.31,.14);
 const main=leadSeat(scene,261,208,.94,{dx:12*move,dy:beatHead,tilt:.069*sin(4*u)-.04,yaw:.23*lift+.08*sin(2*u),down:.13+.085*move,look:.92*lift-.58*move,joy:lift,close:hit,open:.4*lift,accessory:headset},[h0,h1],glowOnFace(82,97,'#e566ff',.46));
 const b=helpMate(scene,615,{dx:7*sin(2*mu),tilt:-.085*lift+.046*cos(4*mu),dy:-12*lift+8*hit,yaw:-.113,down:.14-.12*lift,hop:hit,joy:lift,close:hit,open:.77*lift+.12},[handA,handB],glowOnFace(93,93,'#c85bff',.49));
 desk(2);
 save(2,413);shadow(0,62,79,17);path('M0 49Q-35 43 -35 63Q-35 79 28 83T39 106',null,'#181423',19);
 ctx().setLineDash([3,6]);path('M0 49Q-35 43 -35 63Q-35 79 28 83T39 106',null,'#c398b8',12);ctx().setLineDash([]);box(-37,19,78,47,10,steel(-40,40));reelAt(0,-7,68,u);rest();
 save(extension,0);shadow(790,469,72,26);box(747,352,83,108,16,hg(746,826,'#141531','#4d4d77','#171731'),'#867baf',2);
 for(let j=0;j<7;j++){const h=15+(1+sin(u*7+j*2))*20;
  box(758+j*9.7,404-h*.5,5.5,h,3,j%2?'#67d5f7':'#ff80c1')}
 for(let j of [0,1]){dot(769+j*42,443,10,steel(758+j*42,780+j*42));dot(769+j*42,443,5,'#1b1f3b')}rest();
 save(scene.solo*132,0);blit(mixer(),17,368);jog(381,454,angleJ,1);
 for(let j=0;j<5;j++){
  const xx=121+j*34,yy=j===2?yF:[452,433,0,460,443][j];
  box(xx-12,yy-5,24,17,4,'#14142b');box(xx-12,yy-10,24,15,3,lensBlue(yy-10,yy+5));line(xx-10,yy-4,xx+10,yy-4,j===2?'#ff568e':'#234575',2)
 }
 for(let j=0;j<3;j++){
  const lv=5+5*sin(6*u+j)+2*cos(u*17+j);
  for(let i=0;i<12;i++)box(269+j*9,476-i*5.35,6,3.7,1,i>lv?'#252842':i>9?'#ff7474':i>6?'#ffd067':'#56ffd2')
 }
 shadow(188,yF-4,32,11);main(-1);main(1);rest();
 if(!b)return;
 shadow(x,508,116,21);sleeves(b);b.prop(()=>slate(x,y,tilt,angle));fingers(b);
 impact(x+8,y-82,hit,'#fff2ac');twinkle(x-40,y-64,14,hit,'#ff7bc7')
}

// 数据 · 桌上全息柱与笔尖共享一个选中点，柱高随选中项变化。
function pieHUD(t,g){
 save(10,468);shadow(0,7,83,19);
 oval(0,-1,64,16,lensBlue(-14,16));oval(0,-7,63,14,'#1b2752','#9dcaff',2);
 glow('#39ceff',13);oval(0,-9,41,8,'#65f2ffb3','#66ffff',2);reset();
 poly([[-34,-8],[-77,-134],[72,-134],[34,-8]],vg(-142,-4,'#4fffff00','#49faff47'));
 save(0,-111+4*sin(t*tau/4),-.13);ctx().scale(.86,1);
 halo(0,0,125,125,'#1cf7ff56');dot(0,0,72,'#103456ce');ring(0,0,73,'#a0ffff8e',1.5);
 const q=.56+.19*g;
 save(0,0,-PI/2);
 for(let j=0;j<48;j++){save(0,0,tau*j/48);line(62,0,j%4?65:69,0,j%4?'#7de8ff9a':'#9defff',2);rest()}
 ctx().lineCap='butt';arc(0,0,45,0,tau*q,'#4effce',15);arc(0,0,45,tau*q+.073,5.2,'#ffd367',15);arc(0,0,45,5.27,tau-.06,'#768fff',15);
 rest();poly([[-25,9],[-9,-5],[4,3],[24,-14]],null,'#effefe',4,false);rest();rest()
}
function platform(){
 shadow(265,513,248,30);
 const form='M172 405H421L476 486Q491 516 440 516H129Q80 516 97 484L146 411Q152 405 172 405Z';
 save(0,13);path(form,vg(430,526,'#192144','#5866a1','#0b1431'),'#13162a',3);rest();
 glow('#39cfff',9);path(form,vg(405,513,'#123766','#295279','#152448'),'#6dcbe9',2);reset();
 save();ctx().clip(new Path2D(form));for(let i=-7;i<=7;i++)line(275+i*19,406,275+i*30,511,'#76d2ff40',1.25);
 for(let y=417;y<507;y+=14)line(60,y,487,y,'#9ddfff39');
 rest();
 for(let j=0;j<5;j++)box(196+j*31,507,19,4,2,'#6eefff');
 line(159,523,403,523,'#77eafc',2.3)
}
function luminousBar(x,y,h,j,select){
 const colors=[['#88ffff','#12a8ff','#294dbc'],['#98fffa','#4af5cf','#17a5a3'],['#fffec0','#ffc94f','#ee7737'],['#daaaff','#a185ff','#4e5adb'],['#86faff','#36daff','#0d77df']];
 const [a,b,c]=colors[j],d=y-h;
 halo(x,d+18,64,95,b+'62');oval(x,y,30,8,b+'37');
 save();ctx().globalAlpha*=.86;
 poly([[x-16,y],[x+10,y+5],[x+10,d+5],[x-16,d]],vg(d,y,a,b,c),a,1.32);
 poly([[x+10,d+5],[x+21,d-1],[x+21,y-1],[x+10,y+5]],vg(d,y,b,c),a,1.1);
 for(let j=1;j<h/15;j++)line(x-14,y-j*15,x+9,y-j*15+4,'#ffffff45');
 rest();glow(b,9);poly([[x-16,d],[x-5,d-6],[x+21,d-1],[x+10,d+5]],a,'#f0ffff',1.45);reset();
 if(select>.01)alpha(select,()=>{halo(x,d,55,50,b+'a6');ring(x,d,14+5*select,'#fffffa',2);dot(x,d,4,'#fff')})
}
function printout(){
 glow('#0b18346f',7,1,6);
 box(-52,-67,104,126,5,vg(-67,60,'#f7fffb','#cee5ff'),'#619cdf',2);reset();
 box(-39,-56,41,5,2,'#2b569d');
 for(let j=0;j<4;j++)box(-40,-43+6*j,62-j*8,2.2,1,'#6d85a7');
 let pts=[[-38,10],[-18,-3],[4,5],[16,-6],[36,-18]];
 poly(pts,null,'#358bbc',3,false);
 for(const [x,y] of pts)dot(x,y,4,'#ff9647');
 for(let j=0;j<4;j++)box(-39,22+j*7,j===3?42:74,2,1,'#698db6')
}
function calculator(x,y,key){
 save(x,y);
 glow('#100d2899',6,2,6);box(-46,-50,92,99,9,vg(-52,48,'#728cc1','#1d2c50'),'#1b2439',3);reset();
 box(-45,-57,90,96,8,vg(-57,41,'#cfedff','#738db7'),'#9dcaff',1.7);
 box(-36,-48,72,21,3,'#163c4d');text((237+key.button*8).toString(),11,-37,15,'#a0ffdc');
 for(let i=0;i<4;i++)for(let j=0;j<3;j++){
  const x0=-36+i*19,pressed=(key.button===i+4*j?key.depth:0),y0=-21+j*18+pressed*2.8;
  alpha(pressed,()=>halo(x0+8,y0+8,25,22,'#50fff0ed'));
  box(x0,y0,16,14,3,'#152944');box(x0,y0-2,16,13,3,i===3?'#ff9f44':j===0?'#34cbbb':'#486690');line(x0+5,y0+4,x0+10,y0+4,'#e0ffff',1.5)
 }
 rest()
}
function analysisDesk(scene){
 const {time:t,actors:[main,mate]}=scene,u=pulse(t),g=beat(t,.6,2.75,5.33,7.32);
 const step=beat(t,.4,1.55,6.31,7.84)+beat(t,2.17,3.42,5.04,6.25);
 const weights=[0,1,2,3,4].map(i=>bump(step,i,.44));
 const bars=[57,85,94,69,116].map((v,j)=>v+12*sin(u*2+j*1.54)+weights[j]*24+(j===2?g*18:0));
 const by=471,barX=i=>181+i*44;
 const points=bars.map((h,j)=>[barX(j),by-h-17]);
 const q=floor(step),p=step-q;
 const tip=[barX(step),mix(points[q][1],points[q+1][1],p)-24*sin(PI*p)];
 const a=1.012-.27*g+.065*cos(2*u);
 const hand=paw(tip[0]-93*sin(a),tip[1]+93*cos(a),a,'driver',{s:.87,set:0,roll:.21,load:.63,curl:.5,cool:.59});
 const slide=417-15*g;
 const control=touch(slide,476,-1,.85,.62+.17*g,.34,0,.02-.17*g,.36);
 park(hand,131,424,1.44,main.work);
 park(control,427,427,-1.55,main.work);
 const mt=mate?.time??0,busy=mate?.work??0,mu=pulse(mt);
 const show=busy*beat(mt,1.9,3.68,5.66,6.88);
 const [xx,yy,ang]=[649+14*show,444-53*show,.08+.13*show+.023*cos(2*mu)];
 const keys=[1,2,6,5,9,5,6,2,1,5,4,0,1,2,6,5].map((id,j)=>[511+19*(id%4),444+18*floor(id/4),j%2,id]);
 const calcHand=keyAction(mt,keys,1,.68,.14,busy);
 const grip=[calcHand,hold(...pose(xx,yy,ang,45,4),ang,-1,.68)];
 const lead=leadSeat(scene,246,201,.93,{dx:9*g,dy:-8*g+3*sin(u*2),yaw:.22*step-.15,down:.2-.074*g,look:-.75+.72*step,open:.48*g,tilt:.1*g-.055,joy:g,roll:.02*sin(u*3),poles:[[-18,15],[16,19]]},[hand,control],glowOnFace(76,133,'#44e0ff',.58+.22*g));
 const mini=helpMate(scene,613,{dx:12*show,dy:-10*show+3*sin(mu*6),look:-.56+.96*show,down:.18-.1*show,yaw:-.16+.33*show,tilt:.036*sin(3*u)+.075*show,open:.29+.4*show,joy:show,close:bump(mt,4.97,.23),hop:bump(mt,4.85,.26)},grip,glowOnFace(-95,111,'#45f1ff',.48));
 desk(3);pieHUD(t,g);
 save(794+extension,474);
 shadow(0,2,69,26);for(let j=0;j<3;j++){
  const y=-26-j*26;
  box(-45,y,90,28,7,vg(y,y+24,'#8399c6','#1e2c4b','#141e34'),'#122345',1.5);
  box(-38,y+7,52,6,2,'#142540');for(let z=0;z<2;z++){dot(24+z*9,y+13,3,sin(9*u+j+z)>.3?'#58ffe1':'#3b8490')}
 }
 poly([[-45,-75],[45,-75],[31,-91],[-43,-91]],'#728bb6','#b4deff',1.7);rest();
 save(scene.solo*132,0);platform();
 const track=points.map(([x,y])=>[x,y-1]);halo(285,420,209,95,'#389dff6b');
 for(let j=0;j<5;j++)luminousBar(barX(j),by,bars[j],j,weights[j]);
 glow('#53f5ff',9);poly(track,null,'#affbff',2.6,false);reset();
 for(const [x,y] of track){dot(x,y,6,'#e5ffff');dot(x,y,3.4,'#2381ad')}
 line(382,476,441,476,'#0c1531',8);box(slide-12,467,24,13,4,'#71fddd','#a0ebff',1.7);
 lead(1);
 lead(-1,()=>wrist(hand,()=>{
  box(-3.5,-92,7,139,3,steel(-4,4));box(-7,-24,14,68,5,hg(-7,7,'#20385c','#70a1c6','#243052'));
  for(let y of [-22,28,36])box(-8,y,16,4,1,metal(-8,8));
  glow('#ff9628',12);dot(0,-93,7,'#ffe386');reset();dot(0,-93,4.5,'#fffde1')
 }));
 twinkle(tip[0],tip[1]-1,14,bump(t,3.64,.23),'#ffed89');rest();
 if(mini){calculator(539,460,calcHand);shadow(649,497,78,13);
 mini(1,'arm');mini.prop(()=>{save(xx,yy,ang);printout();rest()});mini(-1);mini(1,'fingers')}
}

// 第三、第四个座位按角色拆分为两道工序。准备阶段仅放置身体，返回的函数在桌面之后合成。
function prepareHelper(scene,i,k){
 const x=607+(i-1)*312,y=i===2?270:264,s=.77;
 const {time:t,work}=scene.actors[i],u=pulse(t)+(i-2)*2.38+.32*k;
 const w=work*(.5+.5*sin(u*2)),z=work*(.5+.5*cos(3*u+.42));
 const float=1.6*work*sin(u*3);
 const two=(op,grips)=>puppet(scene,i,x,y,s,{
  yaw:-.06+.084*sin(u),down:.12+.039*cos(u*2),tilt:.059*sin(u*2),dy:float*1.31,look:-.33+.29*sin(u*2),
  joy:w,open:.07+.29*z,...op},grips,k>=2?glowOnFace(0,113,inks[k],.25):undefined);
 const arms=(a,b,options={})=>two(options,[a,b]);
 const edge=(px,py,ang,d)=>paw(x+px,py,ang,'edge',{s:.67,m:d,curl:.64,load:.64,fixedGrip:true});
 const both=hand=>{hand(-1);hand(1)};
 const floorShadow=()=>shadow(x,493,115,22,k<2?'#220e1c9b':'#050b25d9');
 if(k===0&&i===2){
  const h=483-w*49,r=-.045+.077*sin(u);
  const poses=[-1,1].map(d=>hold(...pose(x,h,r,86*d,-38),r-d*.05,-d,.68));
  const agent=two({look:.8*cos(u*4),down:.21-.06*w,dy:5*w,tilt:r*.64,open:.1+.45*z},poses);
  return ()=>{
   floorShadow();sleeves(agent);agent.prop(()=>{save(x,h,r);ctx().scale(.61,.79);blit(atlas(),-190,-127);rest()});
   fingers(agent);twinkle(x-47,h-46,9,bump(w,.94,.04)*z)
  }
 }
 if(k===0){
  const a=.67+sin(u*3)*.095,xx=-5-26*cos(u),yy=425-7*w;
  const grip=paw(x+xx-60*sin(a),yy+60*cos(a),a,'driver',{set:0,s:.64,curl:.53,load:.64});
  const agent=arms(grip,edge(83,451,-.15,-1),{look:xx/54,down:.22,yaw:xx/260,tilt:-a*.18});
  return ()=>{
   floorShadow();agent(1,'arm');save(x,453);glow('#24122b9c',6,0,6);
   box(-90,-35,180,85,7,hg(-92,96,'#ba7435','#ffdd91','#fff2c5','#f3c77c','#b17538'));reset();
   for(let d of [-1,1]){
    save(d*87,0);box(-7,-46,14,107,5,hg(-7,7,'#ae6528','#ffeba6','#b55529'));oval(0,60,7,3,'#70361a','#ffe59a');rest()
   }
   save();ctx().setLineDash([4,6]);path('M-71 39Q-70 5 -38 18T4 18Q13 0 52 6',null,'#ab3b25',3);rest();
   pinwheel(43,-3,.61,sin(u)*.32);poly([[-68,-8],[-54,-24],[-39,-6],[-29,-13],[-11,1]],'#659f7e','#416e64',2,false);
   rest();
   agent(1,'fingers');agent(-1,()=>wrist(grip,()=>{
    box(-5,-26,10,55,5,metal(-5,5));box(-6,-16,12,39,5,hg(-6,6,'#573128','#c46038','#852f20'));
    dot(0,-60,37,grad(-27,-90,24,-45,'#e6fffcdd','#81dae373','#7b9ed77c'));
    ring(0,-60,36,metal(-36,36),7);arc(0,-60,28,-3,-1.8,'#ffffffcc',3.7)
   }))
  }
 }
 if(k===1&&i===2){
  const top=394-43*w,slide=11*sin(u*2);
  const hand=arms(edge(-76+slide,top+24,-.04,1),edge(80,450,.03,-1),{yaw:.13-.16*w,dy:float-8*w,look:.46-w});
  return ()=>{
   floorShadow();sleeves(hand);hand.prop(()=>{save(x,0);
   box(-91,394,182,101,11,vg(393,490,'#854b2a','#cf7c39'),'#613925',2);
   box(10,379,77,23,7,'#d9923e');box(18,385,41,6,2,'#ffe196');
   for(let j=0;j<3;j++)box(-82,401+j*6,163,86,6,'#fff0d0','#c09565',1.5);
   save(slide,top,-.03);
   box(-76,0,152,91,5,vg(0,91,'#fffbea','#ead4a6'),'#d1a174',1.8);
   for(let j=0;j<4;j++)box(-65,12+j*11,72+13*(j%2),3,1,'#748391');seal(38,31,.49,true);
   rest();
   agentBack();
   function agentBack(){
    path('M-93 417H-18L-3 430H93V491Q93 500 80 500H-83Q-93 500 -93 490Z',vg(416,497,'#58b49e','#216761'),'#113b3e',2);
    line(-80,439,78,439,'#9ad6b4',1.5);box(-32,453,64,29,5,metal(-31,32));box(-26,458,52,18,2,'#ffe6ad');
    line(-15,467,17,467,'#895538',3)
   }
   rest()});fingers(hand)
  }
 }
 if(k===1){
  const f=mod(t+.75,4),p=smo(f,.68,1.55),v=beat(f,1.86,2.8,3.08,3.92),tap=beat(f,.14,.68,1.56,2.03);
  const xx=x-46+19*p+20*max(0,p-.68),yy=440+16*sin(PI*p)-8*p;
  const angle=-.59+.23*v,hand=paw(mix(x-75,xx+51*sin(angle),tap*work),mix(370+5*sin(u*3),yy-51*cos(angle),tap*work),angle,'pen',{s:.72,load:.62,curl:.7});
  const agent=arms(hand,edge(82,445,.05,-1),{look:-.45+.54*v,yaw:-.09+.1*v,dy:6*tap-4*v,down:.19});
  return ()=>{
   floorShadow();agent(1,'arm');save(x,448);
   box(-96,-51,192,106,8,hg(-94,92,'#b47136','#ffe997','#92562c'),'#773f22',2);
   box(-88,-46,176,91,5,'#fff3cd','#f1c483',2);box(-28,-58,56,21,4,steel(-28,28));
   for(let j=0;j<3;j++){
    box(0,-25+22*j,65-j*7,4,2,'#d09b77');box(0,-17+22*j,35,2,1,'#ad8261')
   }
   box(-55,-25,39,40,5,null,'#988968',2);
   alpha(1-smo(f,3.58,3.97),()=>poly(Array.from({length:36},(_,j)=>{let r=j*p/35;return [-46+19*r+20*max(0,r-.68),-8+16*sin(PI*r)-8*r]}),null,'#229467',4.9,false));
   rest();agent(1,'fingers');agent(-1,()=>wrist(hand,()=>{ctx().scale(.71,.708);fountain({x:0,y:0,a:0})}))
  }
 }
 if(k===2&&i===2){
  const sing=(.5+.49*sin(14*u+.75*sin(4*u)))*(.62+.38*cos(4*u)),level=work*beat(t,1.69,2.3,5.6,6.2);
  const angle=.39+.07*sin(2*u),X=x-70+24*level,Y=411-23*level+float;
  const mic=paw(X,Y,angle,'driver',{s:.74,set:0,load:.71,curl:.65});
  const on=work*(beat(t,1.24,1.52,1.81,2.31)+beat(t,5.87,6.14,6.37,6.92));
  const agent=arms(mic,touch(x+63,459+2.8*on,-1,.69,on,0,.8*(1-on),.075*sin(2*u)),{open:.21+.78*sing*level,dy:sin(8*u)*3,tilt:.13*sin(u*2),look:-.7,close:level*w,joy:level,down:.03});
  return ()=>{
   floorShadow();save(x,457);
   box(-88,-27,176,62,14,vg(-27,36,'#573f87','#161731'),'#ab93e8',2);
   box(-73,-18,96,42,6,'#141330','#9266d7',1.5);
   for(let j=0;j<12;j++){
    const h=6+24*(.5+.48*sin(12*u+j*.9))*(.3+.7*level);
    box(-66+j*7,-h*.5+3,4,h,2,j<7?'#73fdee':'#ff97ea')
   }
   glow('#ff4381',11);dot(63,2+on*2.8,16,on>.38?'#fff2aa':'#ff4281');reset();ring(63,2,19,'#dbabed');rest();
   agent(1);agent(-1,()=>wrist(mic,()=>{
    box(-10,-35,20,90,9,steel(-10,10),'#251f3f',2);
    box(-8,-15,16,59,4,hg(-8,8,'#121426','#584584','#211739'));
    dot(0,-48,27,rad(-9,-59,38,'#b0bdef','#454767','#11182e'),'#101831',2);
    for(let j=-2;j<=2;j++){oval(0,-48,6+j*j*4,25,null,'#141d42a5',1.5);oval(0,-48,25,5+j*j*4,null,'#171e38b9',1.6)}
    box(-23,-51,46,5,2,steel(-21,21));box(-13,-28,26,6,2,'#ff9add')
   }))
  }
 }
 if(k===2){
  const pads=(seq,m,phase)=>keyAction(t,seq.map((j,l)=>[x-77.5+j%6*31,424+floor(j/6)*30,l%2,j]),m,.67,phase,work);
  const a=pads([7,1,7,6,7,13,7,6,0,1,7,13],1,.11),b=pads([4,10,11,10,16,10,4,5,11,10,16,10],-1,.6);
  const hands=arms(a,b,{tilt:.08*sin(4*u),dy:3*cos(12*u),look:sin(4*u)*.7,open:.31+.32*w});
  return ()=>{
   floorShadow();save(x,455);
   box(-102,-43,204,102,13,vg(-42,56,'#423964','#121631'),'#7a6eaa',2);
   box(-101,-52,202,99,12,vg(-52,46,'#272242','#201e39'),'#8279b2',2);
   for(let j=0;j<3;j++)for(let l=0;l<6;l++){
    const hit=a.button===j*6+l?a.depth:b.button===j*6+l?b.depth:0;
    const X=-77.5+31*l,Y=-31+30*j+hit*2.8,c=['#ff737a','#ffbd6c','#6affcb','#4fbeff','#9186ff','#fb72da'][l];
    const amount=.12+.08*cos(7*u+l+3*j)+.79*hit;
    if(amount>.6)glow(c,15);box(X-13,Y-10,26,20,4,c);reset();box(X-11,Y-8,22,16,3,'#32234d75');
    alpha(amount,()=>{box(X-11,Y-9,22,18,3,'#fff7e9');halo(X,Y,29,27,c+'a8')})
   }
   rest();both(hands)
  }
 }
 if(i===2){
  const Y=398+float-5*w+21*(1-work),a=.31+.41*sin(u*2);
  const agent=arms(edge(-73,Y+20,.08,1),edge(73,Y+18,-.09,-1),{look:.67*sin(2*u),yaw:.17*sin(2*u),tilt:-.07*sin(2*u),open:.1+.4*z});
  return ()=>{
   floorShadow();save(x,476);
   oval(0,0,91,20,lensBlue(-21,24));oval(0,-6,89,20,'#172548','#5fb4ff',2);glow('#6feaff',8);oval(0,-7,67,13,'#308ee8','#b1fffa',3);reset();
   poly([[-64,-11],[-81,-87],[81,-87],[64,-11]],vg(-84,-10,'#88fff100','#58e7f580'));rest();
   sleeves(agent);agent.prop(()=>{save(x,Y,a);ctx().scale(1,.88);halo(0,0,121,107,'#32effe80');ring(0,0,72,'#65faff9c',2);
   ctx().lineCap='butt';
   const borders=[0,1.12+.75*w,3.62+.49*z,4.73,tau];
   for(let j=0;j<4;j++){
    let mid=(borders[j]+borders[j+1])*.5;
    save((j===0?6:1)*cos(mid),(j===0?6:1)*sin(mid));
    arc(0,0,45,borders[j]+.035,borders[j+1]-.035,['#ffd766','#4ff6ef','#6e90ff','#df83fc'][j],37);
    arc(0,0,62,borders[j]+.033,borders[j+1]-.033,'#eafffc',1.6);rest()
   }
   rest()});fingers(agent)
  }
 }
 const xx=-47+94*w,yy=412-18*sin(w*6.2)-19*w;
 const row=(m,p)=>keyAction(t,[0,0,0,0,0,0,0,0].map((_,j)=>[x-76*m,466,0,m>0?0:5]),m,.71,p,work);
 const a=row(1,.25),b=row(-1,.75);
 const agent=arms(a,b,{look:xx/85,yaw:xx/305,down:.15,open:.42*z+.1});
 return ()=>{
  floorShadow();save(x,0);
  box(-103,438,206,58,13,vg(432,497,'#385a9a','#15193e'),'#76b4ef',2);
  for(let j=0;j<6;j++){
   const depth=j===0?a.depth:j===5?b.depth:0;
   if(depth>.1)glow('#6fffff',9);
   box(-89+j*31,457+2.8*depth,26,22,5,depth>.44?'#ddfff8':j%3?'#7baff0':'#61edda');reset();box(-89+j*31,474+depth*2.8,26,4,1,'#30569b')
  }
  box(-69,357,138,86,10,'#0c2957e3','#6edffc',2);
  for(let j=0;j<4;j++)line(-66,379+j*17,66,379+j*17,'#42a2b272');
  const pts=Array.from({length:63},(_,j)=>{const s=j/62;return [-47+94*s,412-18*sin(s*6.2)-19*s]});
  poly(pts,null,'#50fed4',3,false);line(xx,yy,xx,430,'#fff5b6',1.5);halo(xx,yy,33,29,'#ffbc66ba');dot(xx,yy,6,'#ffde6c','#fff',2);rest();both(agent)
 }
}

function station(k,job){
 return scene=>{
  const n=scene.actors.length;
  extension=max(0,n-2)*312;
  widen(walls[k](),-112,-34,280,718);
  if(k===2)wallMusic(scene.time);
  const fore=[];
  for(let i=2;i<n;i++)fore.push(prepareHelper(scene,i,k));
  job(scene);
  for(const paint of fore)paint()
 }
}
return {research:station(0,research),office:station(1,office),media:station(2,media),analysis:station(3,analysisDesk)}
}
