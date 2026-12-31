// 工作室的本地 Canvas 绘制器。只在工位可见时创建材质和角色帧缓存。
function createStudioArt(){
'use strict';
let cols=2;

const PI=Math.PI,tau=2*PI,{cos,sin,abs,min,max,pow,sqrt,exp,round,floor,atan2}=Math;
let lightScale=1,C=null,seed=0;const rand=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296),ran=(a,b)=>a+(b-a)*rand();
const mix=(a,b,t)=>a+(b-a)*t,clamp=(x,a=0,b=1)=>min(b,max(a,x)),ss=x=>(x=clamp(x),x*x*(3-2*x)),smo=(x,a,b)=>ss((x-a)/(b-a)),bump=(x,c,w)=>exp(-(((x-c)/w)**2)),mod=(x,n)=>(x%n+n)%n;
function save(x=0,y=0,a=0){C.save();C.translate(x,y);if(a)C.rotate(a)}
function rest(){C.restore()}
function stops(g,cs){cs.forEach((color,i)=>Array.isArray(color)?g.addColorStop(...color):g.addColorStop(i/(cs.length-1),color));return g}
const grad=(x,y,x2,y2,...cs)=>stops(C.createLinearGradient(x,y,x2,y2),cs),vg=(y,y2,...cs)=>grad(0,y,0,y2,...cs),hg=(x,x2,...cs)=>grad(x,0,x2,0,...cs),rad=(x,y,r,...cs)=>stops(C.createRadialGradient(x,y,0,x,y,r),cs);
function paint(fill,stroke,w=1){if(fill){C.fillStyle=fill;C.fill()} if(stroke){C.lineWidth=w;C.strokeStyle=stroke;C.stroke()}}
function path(p,f,s,w=1){const pp=new Path2D(p);if(f){C.fillStyle=f;C.fill(pp)}if(s){C.strokeStyle=s;C.lineWidth=w;C.stroke(pp)}}
function box(x,y,w,h,r,f,s,l){C.beginPath();C.roundRect(x,y,w,h,r);paint(f,s,l)}
function oval(x,y,a,b,f,s,w=1,ang=0){C.beginPath();C.ellipse(x,y,a,b,ang,0,tau);paint(f,s,w)}
function dot(x,y,r,f){oval(x,y,r,r,f)}
function halo(x,y,rx,ry,color){save(x,y);C.scale(rx,ry);dot(0,0,1,rad(0,0,1,color,color.slice(0,7)+'00'));rest()}
function glow(s,n,dx=0,dy=0){if(lightScale<.8)return;C.shadowColor=s;C.shadowBlur=n*lightScale;C.shadowOffsetX=dx*lightScale;C.shadowOffsetY=dy*lightScale}
function reset(){glow('#0000',0)}
// 角色需要频繁读写像素。用独立的离屏位图合成，避免在大量小画布之间传输 GPU 纹理。
const surfaces=new Set();
function layer(w,h,draw,quality=1,center=false){
 const old=C,c=new OffscreenCanvas(round(w*quality),round(h*quality));
 surfaces.add(c);
 C=c.getContext('2d',{willReadFrequently:true});
 C.scale(quality,quality);C.lineCap=C.lineJoin='round';
 if(center)C.translate(w/2,h/2);
 try{draw();return {c,w,h}}finally{C=old}
}
function release(canvas){
 surfaces.delete(canvas);
 canvas.width=0;
}
// 保留原先每块材质的随机序列起点。首次用到才绘制，出场顺序、角色缩放都不改变纹理和阴影。
function material(initial,make){
 let value,tile;
 return ()=>{
  if(lightScale<.8&&tile)return tile;
  if(!value){
   const previous=seed,scale=lightScale;
   seed=initial;lightScale=1;
   try{value=make()}
   finally{seed=previous;lightScale=scale}
  }
  // 普通工位只驻留预缩后的纹理。放大时用相同种子重建原图，避免从小图放大。
  if(lightScale>=.8||!value.c||value.c.width<=value.w*.7)return value;
  const {c,w,h}=value;
  tile=layer(w,h,()=>{
   C.imageSmoothingQuality='medium';C.drawImage(c,0,0,w,h)
  },.55);
  release(c);
  value=null;
  return tile
 }
}
function blit(o,x=0,y=0,center=false){
 C.drawImage(o.c,x-(center?o.w/2:0),y-(center?o.h/2:0),o.w,o.h)
}
const stamp=(o,x=0,y=0)=>blit(o,x,y,true);
function grit(strength){const w=C.canvas.width,h=C.canvas.height,im=C.getImageData(0,0,w,h),d=im.data;for(let i=0;i<d.length;i+=4){let a=(rand()+rand()-1)*strength;d[i]+=a;d[i+1]+=a;d[i+2]+=a}C.putImageData(im,0,0)}
function sparkle(x,y,r,f){save(x,y);C.scale(r,r);path('M-.095 -.909 Q0 -1.12 .095 -.909 C.224 -.319 .319 -.224 .909 -.095 Q1.12 0 .909 .095 C.319 .224 .224 .319 .095 .909 Q0 1.12 -.095 .909 C-.224 .319 -.319 .224 -.909 .095 Q-1.12 0 -.909 -.095 C-.319 -.224 -.224 -.319 -.095 -.909Z',f);rest()}
function star(x,y,r){save(x,y);C.beginPath();for(let j=0;j<10;j++){let a=j*PI/5,b=j%2?r*.55:r;C.lineTo(b*sin(a),-b*cos(a))}C.closePath();paint(vg(-r,r,'#fff4bc','#ffc951','#ea9414'),'#ffe49e',2.2);rest()}
function text(s,x,y,size,c,wt=600){C.textAlign='center';C.textBaseline='middle';C.font=wt+' '+size+'px "Segoe UI","Microsoft YaHei UI","Microsoft YaHei",sans-serif';C.fillStyle=c;C.fillText(s,x,y)}
function knot(x,y,size){
save(x,y,-.11);C.scale(size,size);const p='M-.24 -.34 L-.24 -.65 C-.24 -1 .21 -1.13 .49 -.85 Q.65 -.68 .59 -.42 L.04 -.1';
for(let n=0;n<6;n++){C.rotate(PI/3);path(p,null,'#102922a0',.19);path(p,null,'#fff2d7',.115)}
C.beginPath();for(let j=0;j<6;j++)C.lineTo(.295*sin(j*PI/3),-.295*cos(j*PI/3));C.closePath();paint('#18483e','#fff4da',.1);rest()}

function chair(x,y,w){save(x,y);glow('#030e2399',19,0,10);box(-w/2,0,w,313,72,hg(-w/2,w/2,'#886f67','#efd6b7','#8b807a','#efe3d3','#ac9584'));reset();box(-w/2+10,6,w-20,299,64,vg(10,255,'#566c81','#2e455d','#12223a'),'#172a45',3);C.setLineDash([3,5]);box(-w/2+19,15,w-38,282,55,null,'#97aab877',1.5);C.setLineDash([]);halo(0,160,w*.72,174,'#05162ac9');rest()}
function lamp(){
save();C.scale(.84,.94);glow('#7f3a19ad',10,0,7);const brass=hg(-12,11,'#754011','#d08b33','#ffefa2','#e4a74f','#834415');
box(-53,-37,106,50,10,vg(-37,14,'#f3bb68','#985018'));reset();
box(-53,-47,106,49,10,grad(-40,-40,40,0,'#e58f31','#ffec9d','#eaaa52'),'#ffedb5',2);
oval(0,-19,19,8,'#8b5029');
path('M0 -19V-188 Q0 -218 23 -218H70',null,'#784214',24);path('M0 -19V-188 Q0 -218 23 -218H70',null,brass,21);
box(31,-242,160,46,12,vg(-242,-196,'#fff2ca','#db994f','#8f530e','#ffd56a'),'#ffe4b5',2);
box(39,-219,144,22,10,'#be8858');box(42,-218,138,16,9,'#edbc85');rest()}
function plant(){
save();C.scale(.91,1);halo(0,32,99,24,'#562613b8');
box(-47,-39,94,85,31,hg(-47,46,'#846044','#f8dab2','#dfbc95','#88684e'),'#9a795d',1);
oval(0,-27,46,15,'#543520','#f3ca97',5);
for(let j=0;j<17;j++){const s=j%2?-1:1;save(0,-27,s*ran(.05,.99));C.scale(s*ran(.72,1.2),1.27-j*.042);
path('M0 0Q-27 -102 8 -123 Q23 -132 40 -117 Q15 -111 17 -42 Q12 -11 0 0Z',grad(-7,-90,24,-58,'#536e19','#c8dd48','#8ea827','#3f5912'),'#c0c93d',1);
path('M2 -4Q-8 -86 24 -118',null,'#e4ef7799',1.4);rest()}rest()}
// Independent wool, short pile, satin and leather surfaces.
const ivory=['#fffefb','#fff9eb','#fff3de','#efd2b7','#bc8268'], lilac=['#f9edff','#d0c6ff','#a89af5','#8575db','#5844a8'],lapis=['#edffff','#c4e2ff','#94bcff','#888aec','#5146c2'],skin=['#fff3e1','#ffe6cf','#ffdfc8','#f6c4a7','#c67b58'],cream=['#fffcef','#fff4e1','#ffebcf','#ffcfb2','#db9882'];
const bluePile=c=>c===lapis||c===lilac;
// 先绘制两排卷毛样本。外圈多一层绒边，旋转和疏密仍由材质的随机种子决定。
function curls(palette){
 const blue=bluePile(palette);
 return layer(320,80,()=>{
  for(let edge=0;edge<2;edge++)for(let i=0;i<8;i++){
   save(20+40*i,20+40*edge);C.scale(16,16);
   dot(0,0,1.15,rad(-.12,-.22,1.24,'#fffcfa30','#ffffff0c',blue?'#23238022':'#99582e15','#46122700'));
   if(edge){
    C.globalAlpha=.65;dot(0,0,.69,rad(-.38,-.64,1.51,palette[1],palette[2],palette[3]));C.globalAlpha=1
   }
   C.beginPath();
   for(let j=0;j<=20;j++){
    const b=-2+(i+.5)*5/8+j*.36,rr=.89-j*.033;
    C.lineTo(rr*cos(b),rr*sin(b))
   }
   C.lineWidth=.21;C.strokeStyle=blue?'#30277b27':'#aa5b2818';C.stroke();
   C.translate(-.08,-.15);C.lineWidth=.19;C.strokeStyle='#fffdfa43';C.stroke();
   C.beginPath();C.arc(0,0,.74,3.7,5.43);C.strokeStyle='#ffffff39';C.lineWidth=.2;C.stroke();
   rest()
  }
 }).c
}
function plush(rx,ry,palette,fuzz=1){
const w=2*rx+30,h=2*ry+30,outer=fuzz>0;
return layer(w,h,()=>{
 save();C.scale(rx,ry);dot(0,0,1,stops(C.createRadialGradient(-.32,-.51,0,.05,.01,1.12),palette));rest();
 const unit=fuzz*10.7;
 if(outer){
 const puffs=[];
 for(let j=-ry;j<ry+unit;j+=unit*.86)for(let i=-rx;i<rx+unit;i+=unit*.92){
 let x=i+ran(-.36,.36)*unit,y=j+ran(-.36,.36)*unit,dist=(x/rx)**2+(y/ry)**2;
 if(dist>.999)continue;puffs.push([dist,x,y])}
 puffs.sort((a,b)=>b[0]-a[0]);
 const samples=curls(palette);
 for(const [d,x,y] of puffs){
 const r=unit*ran(.73,1.19)*(1-.3*d*d);
 save(x,y,ran(-.91,.91));C.scale(r,r*.94);
 C.drawImage(samples,40*floor(rand()*8),d>.93?40:0,40,40,-1.25,-1.25,2.5,2.5);
 rest()}
 release(samples);
 }
 save();C.scale(rx,ry);dot(0,0,1,rad(.02,-.04,1.04,'#ede9ff00',[.58,'#ffead000'],[.9,bluePile(palette)?'#15146525':'#77322613'],bluePile(palette)?'#a8bafa46':'#ffe5c858'));
 dot(0,0,1,vg(-1,1,'#ffffff54','#fffdf800','#fff1d700','#833b5115'));rest();
 const area=rx*ry,light=new Path2D(),dark=new Path2D();
 C.lineWidth=.72;
 for(let i=0;i<area*(outer?.44:.57);i++){
 let a=ran(0,tau),d=sqrt(rand()),x=cos(a)*rx*d,y=sin(a)*ry*d;
 let l=ran(.4,outer?3:1.8),angle=ran(-1,1)+a;
 const strand=rand()<.59?light:dark;
 strand.moveTo(x,y);strand.lineTo(x+l*cos(angle),y+l*sin(angle))
 }
 C.strokeStyle=bluePile(palette)?'#32256826':'#844b2b1c';C.stroke(dark);
 C.strokeStyle='#ffffff4a';C.stroke(light);
 grit(outer?9:6)
},1.25,true)}

const rigs=[{rx:151,ry:136,x:428,y:256,bw:126,fx:111,fy:81},{rx:126,ry:115,x:859,y:300,bw:98,fx:92,fy:66}];
const pileSeeds=[
 {mask:[15323,3189269718],hood:[142222517,3742684895],body:[1508179660,498118713]},
 {mask:[3452236982,845890348],hood:[1448694130,3948650424],body:[2558430308,1989803052]}
];
for(let [i,r] of rigs.entries()){
 const seeds=pileSeeds[i];
 r.masks=[skin,cream].map((col,j)=>material(seeds.mask[j],()=>plush(r.fx,r.fy,col,0)));
 r.hoods=[ivory,lapis].map((col,j)=>material(seeds.hood[j],()=>plush(r.rx,r.ry,col,1.15)));
 r.bodies=[ivory,lilac].map((col,j)=>material(seeds.body[j],()=>plush(r.bw,i?101:121,col,1.08)));
}
const muff=material(2620244511,()=>layer(111,192,()=>{
 glow('#35151169',12,2,5);box(-42,-79,62,158,28,hg(-42,20,'#9a6643','#ffda9f','#fff5d9','#c79972'));reset();
 for(let j=-66;j<=66;j+=2)path('M-39 '+j+'h22',null,'#88512924',.8);
 box(-21,-75,57,151,27,hg(-21,33,'#132e28','#589887','#2d675b','#123d37'),'#092a29',1.3);
 oval(13,0,31,59,grad(-8,-40,38,56,'#488f7d','#1d574a','#0c352f','#2b6254'),'#7ca893',1.5);
 save(15,-2);C.scale(.65,1);knot(0,0,34);rest();glow('#5bffc6',10);box(1,42,24,4,2,'#93ffdb');reset();grit(7)
},1.45,true));
const tuft=material(3616290667,()=>layer(129,117,()=>{
 const shape='M-34 38 C-52 21 -34 -4 -11 -9 Q24 -15 16 -33 Q13 -40 6 -39 C13 -54 43 -40 42 -14 C42 25 -24 6 -23 40 Q-30 44 -34 38Z';
 glow('#673e2366',6,2,5);path(shape,vg(-37,40,'#fffbee','#ffead5','#ffdcc0','#d19773'));reset();
 C.save();C.clip(new Path2D(shape));
 for(let j=0;j<36;j++){
 let u=j*.84;path('M'+(-49+u)+' 46 C'+(-55+u)+' '+(-22+u)+' '+(46+u)+' '+(15-u*.9)+' '+(8+u*.25)+' -45',null,j%3?'#fffcf483':'#9f5f3436',1.1)}
 C.restore();grit(7)
},1.45,true));
const fleece=material(200915879,()=>{
 // 手掌和袖口只读局部绒毛，复用一个小样铺满采样区。
 const tile=layer(130,131,()=>{
  for(let j=0;j<356;j++){
   let x=ran(0,130),y=ran(0,131),r=ran(1.8,6);
   C.beginPath();C.arc(x,y,r,ran(-1,1),ran(3.8,5.8));C.lineWidth=ran(.7,1.9);C.strokeStyle='#62245615';C.stroke();
   C.beginPath();C.arc(x-1,y-1,r,ran(-1,1),ran(3.8,5.8));C.strokeStyle='#fffff843';C.stroke()
  }
  for(let i=0;i<2222;i++){C.fillStyle=i%2?'#6a263817':'#ffffff33';C.fillRect(ran(0,130),ran(0,131),1,2)}
 }).c;
 const {c}=layer(390,392,()=>fill(0,0,390,392,C.createPattern(tile,'repeat')));
 release(tile);
 const data=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
 release(c);
 return data
});

const gem=material(3889183719,()=>layer(113,113,()=>{
 glow('#20136699',6,2,4);sparkle(0,0,50,grad(-.5,-.49,.45,.62,'#dddfff','#52deff','#e6d6ff','#ba83ff','#7446bb'));reset();
 sparkle(0,-1,45,grad(-.51,-.26,.16,.65,'#afbaff','#65c5ff','#8077ff','#ffc7ff'));sparkle(-2,-3,43,rad(-.07,-.13,.79,'#fffeff','#ffffff94','#e5ffff05'));sparkle(-12,-11,7,'#ffffff');grit(5)
},1.45,true));
const scarf=material(318268935,()=>layer(282,136,()=>{
 glow('#71291360',5,0,4);path('M-117 -41 Q-68 -8 0 -7 Q71 -9 117 -41 Q102 -3 65 19 L8 57 Q0 61 -8 57 L-87 6 Q-111 -17 -117 -41Z',grad(-64,-24,24,51,'#306958','#19493b','#123e38','#25564b'),'#143b36',2.4);reset();
 C.setLineDash([2,3]);path('M-98 -11 L-3 50 Q0 52 3 50L100 -12',null,'#729880',1.25);C.setLineDash([]);knot(0,18,20);grit(13)
},1.5,true));
const indigo=material(3461469359,()=>layer(282,136,()=>{
 path('M-117 -41 Q0 18 117 -41 Q110 -10 65 19 L8 57 Q0 61 -8 57 L-87 6 Q-111 -17 -117 -41Z',grad(-64,-24,24,51,'#6577bd','#41498f','#1f295c','#283669'),'#243061',2.4);
 C.setLineDash([2,3]);path('M-98 -11 L-3 50 Q0 52 3 50L100 -12',null,'#b6cced',1.25);C.setLineDash([]);sparkle(0,17,21,'#e0eeff');grit(13)
},1.25,true));
function eye(x,y,k,close,joy,startle,look,up){
 save(x,y);let r=(12.3+k*.1)*(1+startle*.19),h=1-ss((close-.04)/.8);
 if(h>.13){
 C.scale(1,h);glow('#7c3d244d',4,0,2);oval(0,0,r,r*1.04,rad(-3,-4,1.52*r,'#55494c','#1b1517','#0a080c','#513527'));reset();
 dot(-r*.29+look*2,-r*.35+up,2.85,'#fffef7');dot(r*.31,r*.27,1.32,'#ebd4cd');rest()
 }else{C.beginPath();C.moveTo(-11,0);C.bezierCurveTo(-8,10-23*joy,8,10-23*joy,11,0);paint(null,'#301d1b',5.4);rest()}
}
function face(r,k,p){
 const {yaw,down,close,joy,shock,look,smile,open,nap,think}=p;
 const w=r.fx,h=r.fy,ox=sin(yaw)*r.rx*.78,oy=(k?26:35)+sin(down)*r.ry*.72;
 save(ox,oy);C.scale(cos(yaw*.87),cos(down*.58));glow('#863e166a',8,0,-3);stamp(r.mask);reset();
 save(yaw*18,down*15);const d=w*.47;
 for(let s of [-1,1]){let x=s*d,y=(k?0:2)-s*yaw*5;
 halo(s*(d+13),y+19,w*.29,h*.29,k?'#ff6966be':'#ff6a668b');
 eye(x+look*5,y,k,close,joy,shock,look,down*3);
 if(shock>.42){save(x,y-22);C.globalAlpha=shock;path('M-9 0Q0 -7 9 -3',null,'#8a5038',3);rest()}}
 save(0,12+3*nap);const mw=(k?13:15)*(1-.47*shock-.6*think+.23*joy),mh=smile*10;
 if(open>.14){
 C.beginPath();C.moveTo(-mw,-2);C.quadraticCurveTo(0,7*smile-13*shock-7*think,mw,-2);C.bezierCurveTo(mw*.82,open*26,-mw*.82,open*26,-mw,-2);paint('#552126','#30191a',3.6);C.clip();oval(0,open*18+1,mw*.79,open*8,'#ff8881')
 }else{C.beginPath();C.moveTo(-mw,0);C.bezierCurveTo(-mw*.66,mh,mw*.66,mh,mw,0);paint(null,'#2b1717',4.9)}
 rest();rest();rest()
}
function head(r,k,p,t){
 const scale=k?.837:1;
 save(p.x,p.y,p.tilt);const {yaw,down}=p;
 if(!r.blue&&!r.neutral){save();C.scale(scale,scale);
 glow('#15233174',7,0,5);
 oval(0,-8,160,136,'#dcc3a0');path('M-163 11C-166 -198 166 -198 163 11',null,'#f9e2b9',20);
 path('M-165 9C-171 -211 171 -211 165 9',null,vg(-155,6,'#9ed7c5','#285f59','#204b43','#183730'),17);
 reset();rest()}
 glow('#42152048',13,0,9);stamp(r.hood);reset();face(r,k,p);
 if(r.neutral){
  save(yaw*91,-r.ry+15+down*42,p.lag*.12);C.scale(scale,scale);stamp(tuft());rest()
 }else if(!r.blue){save();C.scale(scale,scale);
 for(let s of [-1,1]){
 save(s*(147-11*abs(yaw))+yaw*28,16-down*10, s*.035);
 C.scale(s*(1-yaw*s*.75),1);stamp(muff());rest()}
 save(yaw*91,-98+down*68,p.lag*.16+.09);C.scale(1.09,1.11);stamp(tuft());rest();rest();
 }else{
 save(yaw*r.rx*.75,-r.ry+5+down*37+p.lag*6,-.09+sin(t*tau/3)*.08-p.lag*.26);C.scale(scale*1.28,scale*1.28);halo(0,0,80,80,'#c177ff5f');stamp(gem());rest()
 }
 rest()
}

const proportions=[{shoulder:101,rise:54,upper:60,lower:76,radius:33.5,tip:33},
                   {shoulder:74,rise:38,upper:58,lower:69,radius:31,tip:25.4}];
function armBuffer(){
 // 普通工位最大臂展 136，加两端毛边后以 3.45 为步长，68 个采样点足够。
 const n=detail?204:68,make=()=>layer(n,n,()=>{}).c;
 const back=make(),front=make();
 return {n,back,front,b:back.getContext('2d'),f:front.getContext('2d'),
   pixels:new ImageData(n,n),near:new ImageData(n,n)}
}
const armBuffers=[];
function shadeArm(a,seat){
 const {rootX,rootY,elbowX,elbowY,elbowZ,ex,ey,ez,shape,side,ang,k,nap,lift,guard}=a;
 // 每位角色的前臂要保留到桌面铺好，不能按主角、助手两类复用同一对缓冲。
 const buf=armBuffers[+detail*8+seat*2+(side>0?1:0)]??=armBuffer(),{n,pixels,near}=buf,B=pixels.data,F=near.data;
 const wool=fleece();
 const margin=shape.radius+5, step=detail?1.14:3.45;
 const x0=floor(min(rootX,elbowX,ex)-margin),y0=floor(min(rootY,elbowY,ey)-margin);
 const W=Math.ceil((max(rootX,elbowX,ex)+margin-x0)/step),H=Math.ceil((max(rootY,elbowY,ey)+margin-y0)/step);
 if(W>n||H>n)throw Error('Arm exceeds local drawing bounds');
 const ux=elbowX-rootX,uy=elbowY-rootY,vx=ex-elbowX,vy=ey-elbowY;
 const i1=1/max(1,ux*ux+uy*uy),i2=1/max(1,vx*vx+vy*vy);
 const shr=shape.radius,elr=shr*.84,tip=shape.tip*.706;
 const tx=sin(ang),ty=cos(ang);
 const ca=tx,sa=ty;
 const roundness=(ez-elbowZ)/shape.lower;
 const softness=15+roundness*5,smooth=10+.09*tip;

 const hidden=1-smo(lift,.17,.59);
 const palmBound=(tip+6)**2;
 for(let j=0;j<H;j++){
  const y=y0+(j+.5)*step,ya=y-rootY,yb=y-elbowY,yc=y-ey;
  const deskCover=smo(y,k?83:115,k?104:137);
  for(let i=0,q=j*n*4;i<W;i++,q+=4){
   const x=x0+(i+.5)*step,xa=x-rootX,xb=x-elbowX,xc=x-ex;
   const u=clamp((xa*ux+ya*uy)*i1),v=clamp((xb*vx+yb*vy)*i2);
   const ax=xa-ux*u,ay=ya-uy*u,bx=xb-vx*v,by=yb-vy*v;
   const fore=ss(v),r1=shr+(elr-shr)*ss(u),r2=elr+(tip*.854-elr)*fore;
   const d1=sqrt(ax*ax+ay*ay)-r1,d2=sqrt(bx*bx+by*by)-r2;
   const len2=xc*xc+yc*yc;
   if(min(d1,d2)>6.5&&len2>palmBound){B[q+3]=F[q+3]=0;continue}
   const h=clamp(.5+.5*(d1-d2)/softness);
   const arm=mix(d1,d2,h)-softness*h*(1-h);
   const palm=sqrt(len2)-tip;
   const hand=clamp(.5+.5*(arm-palm)/smooth);
   const d=mix(arm,palm,hand)-smooth*hand*(1-hand);
   if(d>1.3){B[q+3]=F[q+3]=0;continue}
   const r=mix(r1,r2,h);
   const nx=mix(mix(ax,bx,h)/r,xc/tip+.035*tx,hand);
   const ny=mix(mix(ay,by,h)/r,yc/tip+.035*ty,hand);
   const nz=sqrt(max(0,1-nx*nx-ny*ny));
   const level=clamp(.72*nz-.23*nx-.46*ny+.09+.052*fore);
   const light=.84*level+.16*smo(-d,0,5);
   const group=mix(u,.88+v,h);
   const depth=clamp((group-.18)*1.65);
   const aa=clamp(.52-d*.41);
   const rear=(1-depth)*(.62+.16*guard);
   const foldShadow=(1-hand)*hand*(1.0-.32*roundness);
   const dim=1-light+.091*rear-.023*hand+.4*foldShadow+.029*lift*(1-fore);
   const fr=floor(182+xc*ca+yc*sa);
   const fc=floor(182+yc*ca-xc*sa);
   // The longest fingertip-to-shoulder reach, including fur, is under 170 px.
   const id=(fc*390+fr)*4;
   const yarn=(wool[id]-168)*wool[id+3]*.00184;
   const grain=yarn*(1.11-.54*fore);
   const rr=(rigs[k].blue?202-79*dim:266-62*dim)+grain;
   const gg=(rigs[k].blue?191-91*dim:246-96*dim)+grain;
   const bb=(rigs[k].blue?255-57*dim:224-108*dim)+grain;
   B[q]=F[q]=rr;B[q+1]=F[q+1]=gg;B[q+2]=F[q+2]=bb;B[q+3]=255*aa;
   const front=d2-1.25*(1-h),blend=clamp(.5+.5*(front-palm)/smooth);
   const foreEdge=mix(front,palm,blend)-smooth*blend*(1-blend);
   const cover=max(smo(-foreEdge,-.75,.75),smo(group,.44,.73)*hidden*smo(d2,6,0));
   F[q+3]=255*aa*max(cover,deskCover);
  }
 }
 for(const ctx of [buf.b,buf.f]){
  ctx.clearRect(W,0,2,H+2);ctx.clearRect(0,H,W+2,2)
 }
 buf.b.putImageData(pixels,0,0,0,0,W,H);buf.f.putImageData(near,0,0,0,0,W,H);
 return {buf,x0,y0,W,H,step}
}
function coat(part,front){
 const {buf,x0,y0,W,H,step}=part;
 C.drawImage(front?buf.front:buf.back,0,0,W,H,x0,y0,W*step,H*step)
}
// 窗景、家具和工位

let W=540;
const colors=['#59f4ca','#78caff','#ffce66','#ff8578','#73f7b1','#ccb9ff'];
function line(x,y,x2,y2,c,w=1){C.beginPath();C.moveTo(x,y);C.lineTo(x2,y2);paint(null,c,w)}
function plantAt(x,y,s){save(x,y);C.scale(s,s);plant();rest()}
function potTree(x,y,dir){
 save(x,y);C.scale(dir,1);
 halo(0,0,39,10,'#040b1df6');
 path('M0 -16Q-3 -65 10 -111 M0 -40Q0 -52 -14 -78 M0 -30Q-5 -47 18 -68',null,'#614734',4.2);
 path('M1 -14Q-3 -61 11 -111 M0 -40Q0 -52 -14 -78',null,'#b28654',1.2);
 box(-16,-24,32,25,7,hg(-16,16,'#645341','#d6b89b','#eed8bb','#947961'));
 oval(0,-23,15,4.5,'#452e26','#ecd0aa',1.6);
 for(let i=0;i<39;i++){
  let u=ran(-1,1),h=ran(-111,-59);
  save(4+u*14,h,u*1.59+ran(-.9,.9));C.scale(ran(.75,1.34),ran(.7,1.3));
  path('M0 6C-2 -1 -16 -14 0 -25C14 -19 7 -6 0 6',grad(-6,-21,4,-2,i%4?'#74972a':'#b0bc45','#345724','#102d24'),'#213f25',.43);
  path('M0 6Q-3 -9 0 -24',null,'#bfcc6177',.66);rest()
 }
 rest()
}
function cabinet(x){
 save(x,170);glow('#000927cc',13,0,8);box(-92,1,184,31,2,'#584436');reset();
 box(-93,1,186,28,2,vg(1,29,'#ecd3b9','#ab9185'));
 for(let i=-1;i<2;i++){
  const u=i*61.5;
  box(u-30.5,2,61,26,1,hg(u-30.5,u+30.5,'#b59884','#ddc3ac','#c3a796'),'#6b594b',.58);
  line(u+21,6,u+21,13,'#715741',1.8);line(u+21.8,7,u+21.8,12,'#d6b594',.53)
 }
 path('M-94 2L-91 -7H91L94 2Z',vg(-7,2,'#b99478','#ffe5c8'),'#f9e0c3',.5);
 save(x>270?-6:62,-2);
 for(let j=0;j<5;j++){
  let u=-20+j*8,h=ran(21,29);
  box(u,-h,7.7,h,1,['#363c5b','#72697a','#425374','#294269','#d5b793'][j]);
  box(u+1,-h+4,5,h*.4,.5,'#e7dcc8');dot(u+3.8,-4,1.4,'#20263e')
 }rest();
 const lx=x>270?52:-57;
 halo(lx,-6,69,48,'#ffac5280');halo(lx,6,38,40,'#ffc1686a');
 save(lx,-2);oval(0,0,9,2.7,'#b8803c');oval(0,-1,8,1.8,'#ffe6a8');
 box(-2,-14,4,14,1,hg(-2,2,'#a36d39','#ffefb7','#ce9854'));
 glow('#ffb53c',27);path('M-14 -12C-14 -31 14 -31 14 -12Q0 -7 -14 -12',vg(-25,-8,'#fffade','#ffd77b','#ff9921'),'#ffeea4',.7);glow('#ffee97',12);oval(0,-12,13,2,'#ffffed');rest();
 let px=x>270?-56:-15;
 plantAt(px,-8,.205);
 for(let i=0;i<7;i++){
  let u=px+ran(-19,19),h=ran(6,26);line(u,-8,u+4,h-10,'#3b5215',1.3);
  for(let j=0;j<h;j+=5){save(u+j*.15,-7+j,j%2?.87:-.87);path('M0 0C-8 -1 -3 6 0 10C3 7 8 -1 0 0',grad(-3,0,3,6,'#bed14b','#6e901f','#324e17'));line(0,0,0,7,'#dff38477',.65);rest()}
 }rest()
}
const lights=[];
function cityscape(){
 box(0,0,W,164,0,vg(60,160,'#101a43','#294c8c','#c7938f'));
 halo(358,147,240,110,'#bc86aa56');
 for(let j=0;j<58;j++)dot(ran(0,W),ran(59,123),ran(.2,.72),'#f4e3ff77');
 for(let k=0;k<3;k++){
  let x=-16;
  while(x<W){
   let y=ran(98-k*9,138)+5*k,w=ran(19,42);
   if(k===1&&x>235&&x<295)y=77;
   if(y<100){box(x+w*.27,y-5,w*.46,6,0,'#1b2e52');line(x+w/2,y-4,x+w/2,y-11,'#355887',1);lights.push([x+w/2,y-11,'#ff8f99'])}
   box(x,y,w,88,1,vg(y,y+70,['#394d7c','#1d345c','#142649'][k],'#12233c'));
   box(x+w*.74,y,w*.26,86,0,'#09163755');
   for(let hy=y+4;hy<154;hy+=6.5)for(let hx=x+3;hx<=x+w-5;hx+=6.3)if(rand()>.62){
    let c=rand()<.48?'#88c6ff':['#ffb763','#ffdb9c','#ffc7a8'][floor(ran(0,3))];
    C.globalAlpha=ran(.33,.97);glow(c,6);box(hx,hy,ran(2.5,4.5),2.7,.6,c);reset();C.globalAlpha=1;
    if(rand()>.93)lights.push([hx+1,hy+1,c])
   }
   x+=w+ran(1,5)
  }
 }
}
function room(){
 const H=220;lights.length=0;
 seed=486;
 box(0,0,W,H,0,vg(147,960,'#202c43','#344863','#283955','#212d43'));
 for(let y=165;y<H;y+=110){
  box(0,y,W,110,0,vg(y,y+110,'#111f370b','#8f90b208'));line(0,y,W,y,'#26385439',.7)
 }
 for(let x=-120;x<W+155;x+=112)line(W*.5+(x-W*.5)*.75,169,x,962,'#1725393e',1);
 for(let y=173;y<H;y+=1.55)line(0,y,W,y,'#adb9ec0e',.7);
 for(let x=0;x<W;x+=1.55)line(x,173,x,H,'#151b2f14',.8);
 grit(21);
 let sky=layer(W,165,cityscape,2);
 save();box(0,60,W,100,0);C.clip();C.filter='blur(2.1px)';blit(sky);C.filter='none';
 release(sky.c);
 for(let x=0;x<W;x+=67.5){box(x,60,67.5,100,0,grad(x,65,x+52,82,'#bedaff1c','#8294ff03','#86b7ff12'))}
 rest();
 for(let x=0;x<=W;x+=67.5){
  box(x-4,60,8,100,0,hg(x-4,x+4,'#35517a','#101e3b','#06132a','#1e3156'))
 }
 for(let y of [136,154]){
  box(0,y,W,y===154?11:3.5,0,vg(y,y+4,'#14223f','#07122b','#334d71'))
 }
 box(0,165,W,11,0,vg(165,176,'#4e4a59','#182339','#0c192d'));
 halo(W/2,221,W/2,90,'#ecb98142');for(let j=0;j<cols;j++)cabinet(161+j*(W-322)/(cols-1));
 potTree(35,207,1);potTree(W-35,207,-1);
 halo(270,502,350,593,'#729de91f');
}
function glass(t){
 save();C.globalCompositeOperation='lighter';
 for(let [i,[x,y,c]] of lights.entries()){
  if(abs(x/67.5-round(x/67.5))<.077||y>151||abs(y-138)<3)continue;
  C.globalAlpha=.32+.3*sin(t*(i%3+1)+i*17);
  halo(x,y,5,4,c+'b6');dot(x,y,.92,c)
 }
 let u=mod(t,30)/30,x=W-60-(W-120)*u,y=78+13*sin(t*.12);
 C.globalAlpha=.8*sin(PI*u)**.6;
 if(abs(x/67.5-round(x/67.5))>.067){
  line(x,y,x+16,y-.2,'#a1caff43',.75);halo(x,y,6,5,'#debaf9ae');dot(x,y,1.1,'#fff3d7')
 }
 rest()
}

function dusk(t){
 save();C.globalCompositeOperation='screen';
 // Skyline bloom, dim reflections on the window panes, light from the cabinets.
 halo(226,127,175,60,'#7f91ff3d');halo(405,109,137,55,'#e28abd23');
 for(let j=0;j<cols;j++){
  const cx=161+j*(W-322)/(cols-1),x=cx+(cx>270?52:-57);
  C.globalAlpha=.9+.07*sin(.77*t+j);
  halo(x,155,55,43,'#ff9d317e');halo(x,161,21,17,'#ffe4839e');
  halo(x,188,32,50,'#ffc57046')
 }
 for(let j=0;j<19*cols;j++){
  const x=48+mod(j*73.23,W-100),y=76+mod(j*13.65,56);
  if(abs(x/67.5-round(x/67.5))<.08)continue;
  let a=(.5+.5*sin(t*(.45+.1*(j%4))+j*2.73));
  C.globalAlpha=.15+.58*a*a;
  const c=j%3?'#ffd897':'#affdff';
  halo(x,y,5+j%4,4+j%4,c+'8d');dot(x,y,.6+a,c)
 }
 for(let j=0;j<4;j++){
  const u=mod(t*(.046+j*.01)+j*.28,1),x=j%2?W-40-(W-71)*u:31+(W-71)*u;
  if(abs(x/67.5-round(x/67.5))<.063)continue;
  const y=140+j*3;
  C.globalAlpha=.84*sin(u*PI);
  halo(x,y,12,2.7,j%2?'#ff814aab':'#7ceaff95');
  line(x-1,y,x+1.6,y,j%2?'#ffcb8b':'#d7faff',1.1)
 }
 rest()
}

const beat=(t,a,b,c,d)=>smo(t,a,b)*(1-smo(t,c,d)),pulse=(t,d=8)=>tau*t/d;
const fill=(x,y,w,h,f)=>{C.fillStyle=f;C.fillRect(x,y,w,h)};
function poly(p,f,s,w=1,loop=true){C.beginPath();p.forEach(([x,y],i)=>i?C.lineTo(x,y):C.moveTo(x,y));if(loop)C.closePath();paint(f,s,w)}
function rectClip(x,y,w,h,r=0){C.beginPath();C.roundRect(x,y,w,h,r);C.clip()}
function alpha(v,cb){if(v>.002){save();C.globalAlpha*=clamp(v);cb();rest()}}
const metal=(x,X)=>hg(x,X,'#412e31','#b9762d','#ffdb7b','#fff0ad','#ea9a32','#704023');
const steel=(x,X)=>hg(x,X,'#2c2a43','#93aaff','#ecf6ff','#8892ab','#4c4f62');
const copper=(y,Y)=>vg(y,Y,'#fffac3','#ffd68a','#d6903c','#823d18','#b5662e');
function twinkle(x,y,r,v,col='#ffdb70'){alpha(v,()=>{halo(x,y,r*3.5,r*3.5,col+'65');sparkle(x,y,r*min(1,v*1.5),col);sparkle(x,y,r*.6,'#fffbe0')})}
function hints(x,y,v,s=1){
 alpha(v,()=>{save(x,y);C.scale(s*(.68+.32*v),.68+.32*v);glow('#ffab3677',12);
 for(let a of [-1.18,-.72,-.22]){save(0,0,a);path('M-3 -25 L-5 -51 Q0 -55 5 -51 L3 -25Z',vg(-52,-24,'#fff5b3','#ffbd36'),'#ffefa5',.9);rest()}rest()})
}
function grain(x,y,w,h,n){for(let i=0;i<n;i++){
 let X=ran(x-96,x+w),Y=ran(y,y+h),l=ran(24,420);
 C.beginPath();C.moveTo(X,Y);C.bezierCurveTo(X+l*.32,Y+ran(-5,5),X+l*.75,Y+ran(-4,4),X+l,Y+.5);
 paint(null,i%4?'#6f26100f':'#fffede39',ran(.38,1.5))}}
function deskWood(i){
 const eng=i===1;
 const slab=eng?'M77 410H723Q745 410 751 433L779 518Q785 548 748 548H52Q15 548 21 518L49 433Q55 410 77 410Z':'M92 410H708L777 491Q788 507 768 522L737 546H63L32 522Q12 507 23 491Z';
 box(81,520,638,89,9,vg(520,614,'#2e161a','#6c382a','#a76136','#71402d'));
 for(let x of [65,664]){
  halo(x+35,628,98,28,'#010820');box(x,532,71,95,12,hg(x,x+71,'#52271e','#94522b','#c98049','#b16a3e','#713820'));
  for(let j=3;j<68;j+=2)line(x+j,565,x+j+ran(-2,2),618,'#401b1021',.8)}
 save(0,eng?35:30);glow('#12091984',12,0,7);
 path(slab,hg(20,780,'#71351c','#cf8042','#ffc579','#e69d52','#ffd288','#b66b38','#71351c'),'#824225',2);reset();
 C.clip(new Path2D(slab));grain(0,503,779,50,180);rest();
 const wall=hg(20,780,'#834123','#c5793c','#eead68','#e69b55','#f9bf7a','#bd733a','#74361b');
 fill(eng?21:20,eng?523:505,eng?758:760,eng?32:31,wall);
 path(slab,vg(410,548,'#eca260','#ffc98c','#ffe1ab','#ffce87'),'#ffe2ab',2);
 save();C.clip(new Path2D(slab));grain(5,405,782,150,630);
 halo(440,414,400,111,'#67221087');fill(0,401,800,164,hg(0,800,'#ffedbb6b','#ffeb9a08','#fffde92e','#ffdd9d11','#ffedbb7b'));rest();
 path(slab,null,'#fff6cf90',2);
 save(eng?399:389,421);C.transform(1,0,0,.88,0,0);
 let mat=eng?'M-196 0H196L224 124Q224 129 211 129H-211Q-224 129 -224 124Z':'M-191 0H191L223 105Q224 118 209 118H-209Q-224 118 -223 105Z';
 glow('#61311b9e',7,0,4);path(mat,eng?vg(0,132,'#15434a','#2a6d68','#245954'):vg(0,126,'#a84136','#ef7655','#f79371'),eng?'#162f35':'#b54b3a',3);reset();C.clip(new Path2D(mat));
 if(eng){for(let j=-10;j<=10;j++)line(19*j,0,22*j,132,'#bfe7c78c',j%5?1:1.7);
 for(let j=0;j<9;j++)line(-220,5+j*15,220,5+j*15,'#edf7cf86',1)}
 else{C.setLineDash([4,4]);path(mat,null,'#ffe1ac96',8)}
 rest();
}
function visorContact(x,y,s,dx,dy,tilt,yaw,down,lift){
 const a=-.021*lift,U=-101*(1-.10*lift),V=41*(.9-.14*lift);
 const X=yaw*94+U*cos(a)-V*sin(a),Y=27+down*95-101*lift+U*sin(a)+V*cos(a);
 return [x+s*(dx+X*cos(tilt)-Y*sin(tilt)),y+s*(dy+X*sin(tilt)+Y*cos(tilt))]
}
const specs=material(26,()=>layer(359,132,()=>{
 const frame='M-128 -18Q-125 -47 -92 -47H92Q124 -47 128 -18L123 18Q118 44 81 44H50C24 44 26 9 0 9S-24 44 -51 44H-82Q-119 44 -123 16Z';
 for(let s of [-1,1]){save();C.scale(s,1);box(109,-14,61,31,7,vg(-14,17,'#935530','#512e25','#2a1922'),'#28152a',2);box(131,-18,13,38,4,metal(130,143));rest()}
 glow('#912b0fa6',7,0,8);path(frame,null,'#a13808',17);reset();path(frame,vg(-42,43,'#fc880a6b','#ffc46b22','#ffdf9229'),copper(-46,45),14);
 path(frame,null,'#ff8c16',8);path(frame,null,'#ffde7e',2);
 C.clip(new Path2D(frame));path('M-106 -42L-70 -42 -44 40 -78 40Z M-62 -42L-54 -42 -29 30 -36 29Z M54 -42L68 -42 95 40 81 40Z','#fff9dd65');
 path('M-116 -17Q-113 -38 -89 -38H68',null,'#fffbdd',3)
},1.4,true));
// Separate custom materials for the short-pile hood, corduroy and the two felt leaves.
const hood=material(53176,()=>plush(129,108,['#ffffff','#fffbee','#ffecd7','#efd0af','#a96643'],.50));
const cheeks=material(44317,()=>plush(99,69,['#fff1dd','#ffe6cf','#ffdfc8','#fbc6a9','#c98265'],0));
const leaves=[0,1].map(i=>material(3157+i,()=>layer(122,92,()=>{
 save(11,55);
 const blade='M-3 1C-2 -28 26 -49 69 -42Q101 -37 97 -23C90 5 44 25 6 10Q-2 8 -3 1Z';
 path(blade,grad(31,-45,51,15,'#f7fca1','#bedf47','#82b42e','#52761a','#2e520f'),'#779722',1.8);
 save();C.clip(new Path2D(blade));
 halo(50,-25,49,25,i?'#d4ec49cc':'#e2f773d9');
 path('M-5 7Q22 -25 91 -26Q35 -20 8 15Z','#395f136e');
 path('M-2 4Q29 -26 88 -26',null,'#4c751a87',3.3);
 path('M2 6Q35 -24 86 -25',null,'#deef6c99',2);
 for(let j=0;j<2100;j++){
  const x=ran(0,99),y=ran(-43,14),k=y< -14?-1:1;
  line(x,y,x+ran(.5,3.8),y+ran(-2.4,1.2)+k*1.2,rand()>.36?'#fffacc2d':'#2d531518',ran(.5,1.5))
 }
 path('M5 -15Q37 -55 87 -35',null,'#fffac53b',4);rest();
 for(let i=0;i<140;i++){
  const a=ran(0,6.28),x=49+47*cos(a),y=-13+26*sin(a)-11*cos(a);
  line(x,y,x+2,y-2,rand()>.6?'#e2eb8082':'#87ae2f87',.8)
 }
 rest();grit(8)
},2)));
const bib=material(941231,()=>layer(230,205,()=>{
 save(115,93);
 const shape='M-84 11Q-53 9 -53 -36L-48 -50H48L53 -36Q53 9 84 11L91 63Q64 96 2 96Q-64 94 -91 63Z';
 for(const d of [-1,1]){
  save(d*48,-53,d*.31);
  box(-11,-34,22,68,6,hg(-11,11,'#ac5314','#ffbf29','#ffcc3a','#db7b0a'),'#b4621c',1.1);
  box(-9,-33,18,61,4,null,'#fff3a475',1.6);rest()
 }
 path(shape,hg(-90,90,'#9c4713','#f59b0e','#ffca3c','#ffac0b','#994508'),'#b65f09',2);
 save();C.clip(new Path2D(shape));
 for(let j=-20;j<=20;j++){
  let x=j*4.51;
  path('M'+x+' -52q'+x*.12+' 70 0 144',null,'#ad520e69',1.3);
  path('M'+(x+1.48)+' -52q'+x*.12+' 70 0 144',null,'#fff8b74a',1.7)
 }
 halo(0,-40,105,36,'#8631099b');rest();
 for(const d of [-1,1]){
  const x=d*43;
  glow('#7a290489',3,0,3);dot(x,-33,9.5,copper(-44,-22));reset();
  dot(x,-33,6.4,'#fcac2e');dot(x-1.9,-33,1.4,'#8d5415');dot(x+1.9,-33,1.4,'#8d5415');
  line(x-1,-33,x+1,-33,'#fff5ae',1.3)
 }
 save(0,-7);glow('#8138098a',3,1,4);box(-34,-10,68,49,10,vg(-11,41,'#ffe36a','#ffb623','#ee8f13'),'#b65f11',1.7);reset();
 C.setLineDash([2,2]);box(-30,-6,60,41,8,null,'#ffef9e',1.3);C.setLineDash([]);
 path('M0 23V12Q-2 -3 -18 1Q-18 14 -2 13M0 16Q3 0 17 2Q15 16 0 15',vg(0,23,'#9fc54b','#327022'),'#4a7e2f',2.1);rest();
 rest();grit(12)
},1.8));
const earphone=material(566277,()=>layer(100,119,()=>{
 glow('#6b290f7d',8,0,5);
 oval(-4,0,33,46,hg(-37,25,'#c56412','#ffb313','#ffcf3d','#f38508','#a24c14'));reset();
 oval(8,-2,25,39,grad(-9,-39,20,33,'#fff4a2','#ffcb4f','#dc7a18'),'#b6610e',1.6);
 oval(12,-3,20,34,rad(7,-22,45,'#fff6af','#ffcf55','#faa21d'),'#fff29e',1.3);
 path('M0 -22Q9 -39 19 -28',null,'#fffbe7ab',3);grit(5)
},1.9,true));
// 两片叶子错开回弹，根部始终随头部转动。
function leafPose(d,p){
 const u=p.arrival-(d===1?.068:0),w=p.phase;
 const response=(at,width)=>bump(u,at,width)-.36*bump(u,at+width*1.44,width*.85);
 const nod=response(1.78,.145),jump=p.hop||0;
 const flex=.043*sin(w*4+d)+.021*sin(w*7-d)+.325*beat(u,.55,.85,1.58,2.25)+.26*response(.85,.164)
   -.35*nod+.34*jump-.19*p.nap-.09*p.think;
 return {angle:.18-d*.045+flex,bank:.1*sin(3*w+d)+.34*nod+.26*jump}
}
function babyHead(r,p){
 const {yaw,down}=p;
 save(p.x,p.y,p.tilt);
 glow('#723e2150',13,0,9);stamp(hood());reset();
 const ax=yaw*62,ay=-106+down*32;
 save(ax,ay);halo(0,3,36,11,'#a2621d65');
 save(0,0,.055*sin(p.phase*2.5)-p.tilt*.38);
 path('M-6 5L-8 -26Q0 -30 8 -26L6 5Q0 9 -6 5Z',hg(-8,8,'#506e1b','#a0c02c','#b1ce45','#4e841c'));
 for(const d of [-1,1]){
  const f=leafPose(d,p);
  save(0,-19);C.scale(d,1);C.rotate(-f.angle);C.scale(d===1?.986:1,cos(f.bank));
  glow('#16280756',5,0,3);blit(leaves[d===1?1:0](),-11,-55);rest()
 }
 rest();rest();
 face(r,1,p);
 const hx=118+yaw*27,hy=26-down*14;
 save(hx,hy,.05);
 glow('#89440d6e',5,0,3);
 path('M-8 -20C3 -62 -24 -97 -56 -113',null,'#ba6718',13);
 path('M-8 -20C3 -62 -24 -97 -56 -113',null,hg(-52,4,'#ffe178','#ffc327','#ff8e12'),10);reset();
 path('M-4 -32Q-8 -80 -47 -107',null,'#fff2a997',2);
 oval(-55,-112,8,7,copper(-121,-104));dot(-55,-112,4,'#ffcd5c');C.scale(1-.43*yaw,1);stamp(earphone());
 dot(13,-2,17,'#fff0b3');
 dot(13,-2,14,['#238678','#737ce7','#9a7560'][p.skin]);
 if(p.skin===1)sparkle(13,-2,11,'#dfffff');
 else if(!p.skin)knot(13,-2,10);
 else dot(13,-2,5,'#ffefd0');
 rest();
 const end=46+sin(yaw)*94,base=78+down*78;
 save();glow('#7028037d',4,0,3);
 for(const [a,b] of [[8,'#a45a0d'],[5,'#ffb920'],[1.5,'#ffef9d']]){
   C.beginPath();C.moveTo(hx-16,hy+28);C.quadraticCurveTo(hx-26,base,end,base);paint(null,b,a);reset()
 }
 oval(end,base,13,10,rad(end-3,base-4,15,'#fffaa1','#ffb525','#bf5905'),'#b66413',.6);
 dot(end-3,base-4,2.5,'#fff9c1');rest();
 rest()
}
const slotX=430,slotY=425;
const mail=material(91754,()=>layer(136,104,()=>{
 save(68,51);
 box(-51,-34,102,71,7,vg(-34,37,'#fffae6','#d68d46'),'#a15a25',1.7);
 box(-51,-35,102,68,6,vg(-34,33,'#fffbe8','#ffe6a0','#ffd584'),'#ffe8b8',1.5);
 path('M-49 30L-1 -7L49 30',null,'#cd7d37',1.3);
 glow('#91451088',4,0,3);
 path('M-50 -29Q-50 -35 -42 -35H42Q51 -35 50 -28L6 4Q0 9 -6 4Z',vg(-34,7,'#fffce6','#ffeabc','#ffdd8f'),'#d18037',1.1);reset();
 path('M-47 -30L-5 0Q0 4 5 0L47 -30',null,'#fffdf2',2.1);
 save(0,4);glow('#79351299',3,1,3);dot(0,0,17,copper(-18,17));reset();
 dot(0,0,14.6,rad(-5,-8,22,'#52b9a1','#1b675a','#0d3934'),'#ffffb0',.9);
 badgeStar(11);rest();rest();grit(6)
},2.4));
function badgeStar(r){
 save();C.scale(r,r);C.beginPath();
 for(let j=0;j<10;j++){
  let a=j*PI/5,b=j%2?.51:1.05;
  C.lineTo(b*sin(a),-b*cos(a))
 }
 C.closePath();paint(vg(-1,1,'#fff8ab','#ffce39','#d77c06'),'#fff2a3',.12);
 for(let i=0;i<5;i++){path('M0 0L0 -1L-.30 -.41Z','#fff9a98f');C.rotate(PI*.4)}
 rest()
}
function envelope(e){
 save();rectClip(0,0,800,slotY+1);
 save(e.x,e.y,e.a);glow('#49150488',6,0,5);blit(mail(),-68,-51);reset();
 halo(0,4,37,33,'#ffc60c36');rest();rest()
}
const keysArt=material(363,()=>layer(222,98,()=>{
 save(111,48);
 halo(0,12,108,29,'#331818d4');
 box(-96,-13,192,52,10,vg(-15,39,'#fdf8d5','#bc885d','#b37742','#673d31'),'#733f2a',1.6);
 box(-96,-20,192,51,9,vg(-20,31,'#e8c9a2','#fff6da','#fce2a4'),'#fff4d2',1.6);
 box(-90,-17,180,42,6,vg(-18,30,'#12232b','#0a3934','#36534c'),'#aca48c',1.2);
 for(let i=0;i<10;i++)for(let j=0;j<3;j++){
  if(j===2&&i>2&&i<7)continue;
  let x=-87+i*17.55,y=-15+13*j,w=j===2&&i===2?86:15.8,ink=i===9||j===2&&i===0;
  box(x,y+1.5,w,11,2,ink?'#ae501b':'#347c77');
  box(x,y,w,9,2,ink?vg(y,y+9,'#ffeba0','#ffb735'):vg(y,y+9,'#d6ffec','#99e3ce','#60b7ad'),'#faf6cd',.55);
  box(x+4,y+2,w===86?26:4,1.3,.5,'#244d4d99')
 }
 rest();grit(6)
},2));
function keybed(k,hands){
 const sc=k?.795:1;
 save(keyboardX[k],442);C.scale(sc,sc);blit(keysArt(),-111,-48);
 for(const h of hands){
  if(!h.active)continue;
  const {col,row,tap}=h.active;
  const a=-87+col*17.55,b=-15+13*row;
  box(a-.35,b-.3,16.45,13,2,'#153536');
  box(a,b+2.5*tap,15.8,9,2,vg(b,b+11,'#d6ffec','#99e3ce','#60b7ad'),'#faf6cd',.55);
  box(a+4,b+2.5*tap+2,4,1.3,.5,'#244d4d99');
  alpha(tap,()=>{
   glow('#6cf8ff',7);box(a,b+2.5*tap,15.8,9,2,'#dcfff6');reset();
   halo(a+8,b+9,34,21,'#3ff6ffd2');
   line(a+1,b+11,a+14,b+11,'#beffff',1.8)
  })
 }
 rest()
}
const reader=material(26465,()=>layer(224,156,()=>{
 save(112,48);
 halo(0,63,111,34,'#092318ea');
 box(-76,2,152,74,16,vg(0,76,'#32554f','#1a363b','#0a202b','#7f581e','#2d2317'),'#0d2427',2);
 box(-75,7,150,59,14,hg(-75,75,'#183436','#3d746d','#205754','#194340','#092a2b'));
 box(-76,-13,152,49,14,vg(-12,36,'#89bbae','#508c7e','#366c64','#17363c'),'#284638',1.6);
 box(-74,-12,148,42,12,vg(-12,29,'#66aa94','#34726d'),'#9ecfae',1.25);
 box(-66,-5,132,15,6,copper(-6,10),'#63482c',1.2);
 box(-62,-2,124,8,4,'#081420');
 for(let x of [-62,62]){
  dot(x,21,3,copper(18,24));line(x-1,22,x+1,20,'#442b22',.9)
 }
 box(-46,40,92,16,6,'#0c252d','#609487',1.2);
 for(let x of [-59,59]){dot(x,48,6.5,metal(x-7,x+7));dot(x,48,3.4,'#26454a')}
 rest();grit(6)
},2));
function lip(t){
 save(slotX,slotY);
 box(-61,1,122,5,2,vg(1,6,'#452d1f','#dcac63','#ffec9f'));
 alpha(beat(t,4.94,5.42,5.91,6.28),()=>{halo(0,0,74,14,'#5effefb3');box(-59,0,118,2,1,'#c3fff2')});
 rest()
}
function burstFX(t){
 const play=smo(t,12.26,13.54);
 if(play>0&&play<1){
  let x=429,y=274;
  alpha(bump(t,12.34,.085)*.86,()=>{halo(x,y,67,59,'#ffe09297');sparkle(x,y-12,14,'#fff7c3')});
  for(let j=0;j<24;j++){
   let a=.29+j*2.399,k=(j*73%11)/10;
   let s=(1-(1-play)**2.64)*(63+101*k);
   let X=x+cos(a)*s,Y=y-17+sin(a)*s-144*play+167*play**2;
   let strength=beat(play,.002,.09,.43+.14*k,1);
   if(j%3===0)twinkle(X,Y,6+6*k,strength);
   else alpha(strength,()=>{save(X,Y,a+play*8);C.scale(1,.33+.65*abs(cos(8*play+a)));box(-3,-6,6,12,2,['#ffba58','#ff8557','#76e7b3','#ffed85'][j%4]);rest()})
  }
 }
}
const hands=createStudioHands({proportions,layer,release,fleece});
const {joint,paw,rightPencil,keyCenter,keyboardX,cardPose,keyboardHand}=hands;
let detail=false;
const atPalm=h=>{save(h.x,h.y,h.a);C.scale(h.s*h.m,h.s)};
const pawSkin=(h,blue=false)=>hands.draw(C,h,blue,detail);
const furniture=[0,1].map(k=>material(410+k,()=>layer(380,202,()=>{
 save(190,4);chair(0,0,k?267:320);rest()
},.61)));
const benches=[0,1].map(i=>material(5369+i,()=>layer(820,293,()=>{
 save(10,-380);deskWood(i);rest();grit(5)
},.68)));
const fittings=material(725,()=>layer(260,288,()=>{save(66,258);lamp();rest()},.64));
const greenery=material(103,()=>layer(240,272,()=>plantAt(120,210,1),.68));
const palette=['#62f6d2','#87ceff','#ffce5f','#ff8578','#a0f9b5','#ccb9ff'];
function dispose(){
 for(const canvas of surfaces)release(canvas)
}
function deskTop(scene,index){
 const {center,width}=scene;
 save(center,0);C.scale(width/800,1);blit(benches[index](),-410,380);rest()
}
function deskLight(scene){
 const x=scene.actors.length===3?59:scene.actors.length===4?0:scene.center-scene.width*.41;
 save(x,491);
 const size=scene.actors.length===3?.51:.8;
 C.scale(size,size);blit(fittings(),-66,-258);
 halo(77,-192,243,179,'#ffad40a6');halo(77,-192,130,44,'#ffe996cc');
 box(36,-204,115,14,6,'#fff8cf');rest()
}
function badge(scene){
 const {center,width,mode,clock}=scene,x=center-width*.39;
 if(mode===2||mode===3){
  const col=palette[mode];
  save(x,177+4*sin(clock*4));halo(0,0,68,70,col+'99');
  box(-39,-36,78,65,23,col,'#fff7ca',3);
  path('M5 25L19 45L21 25Z',col);text(mode===2?'?':'!',0,-2,51,'#322034',800);rest()
 }
}
// 身体先入座，前臂和手留给道具层。手指和工具共享同一个变换。
function puppet(scene,index,x,y,s,opt,grips,light){
 const {clock:t,actors}=scene,actor=actors[index],k=+actor.helper;
 const r=rigs[k],blue=!k&&actor.skin===1;
 r.neutral=actor.skin===2;r.blue=blue;
 r.body=r.bodies[+blue]();r.hood=k?hood():r.hoods[+blue]();r.mask=k?cheeks():r.masks[+blue]();
 const {arrival,think,nap,ask,fail,work,age,skin}=actor;
 const entrance=smo(age,0,.65),step=1-entrance;
 const nod=k?bump(arrival,1.69,.16)-.48*bump(arrival,1.92,.19)+.36*bump(arrival,2.15,.15):0;
 const f=actor.phase,off=1-work;
 // 胸肩的重心转移稍落后于头部。腕点仍由道具决定，避免呼吸时笔尖漂移。
 const sway=sin(f*2-.42),breath=sin(f*3-.47);
 const dx=(opt.dx||0)*work-8*think,dy=(opt.dy||0)*work+sin(f*3)*2.5+14*nod+20*nap-8*ask;
 const p={tilt:0,look:0,joy:0,open:0,smile:.77,yaw:0,down:.11,roll:0,shock:0,lag:.12*sin(f*4),
  ...opt,skin,arrival,phase:f,x:dx,y:dy,cx:dx*.54+2.7*sway,cy:(k?167:207)+dy*.55+2*breath,think,nap};
 p.roll=p.roll*work+.017*sway+.018*nod;
 p.tilt=p.tilt*work-.12*think+.07*nap-.08*ask+.04*nod;
 p.yaw=p.yaw*work-.19*think;p.look=p.look*work-.68*think;
 p.down=p.down*work-.14*think+.22*nap+.12*nod;
 p.shock=max(fail,p.shock*work);p.joy*=work;
 p.open=p.open*work+.55*ask+.54*fail;
 p.smile=p.smile*work+.17*off-1.18*fail;
 p.close=max((p.close||0)*work,nap,bump(mod(f,PI),1.73,.059),bump(mod(f,2*PI),5.84,.061));
 const joints=grips.map((h,i)=>joint(k,p,2*i-1,[(h.wrist[0]-x)/s,(h.wrist[1]-y)/s,h.load]));
 const parts=joints.map(j=>shadeArm(j,index));
 const enter=()=>{
  save((opt.slide||0)+(k?1:-1)*59*step,-step*(7+4*sin(age*18)));C.globalAlpha*=entrance
 };
 enter();
 save(x,k?315:277);C.scale(k?.82:1,k?.75:1);blit(furniture[k](),-190,-4);rest();
 save(x,y);C.scale(s,s);
 save();rectClip(-290,-240,580,(411-y)/s+240);
 save(p.cx,p.cy,p.roll);stamp(r.body);
 if(k)blit(bib(),-115,-93);
 else if(opt.engineer){
  box(-81,-52,162,158,18,hg(-81,81,'#254147','#336267','#163d45'),'#153841',3);
  for(const d of [-1,1]){save(d*62,-46,d*.27);box(-12,-41,24,55,5,hg(-12,12,'#35202a','#985132','#74402f'));dot(0,4,7,copper(-3,11));rest()}
 }
 rest();rest();
 for(const part of parts)coat(part,false);
 if(k)babyHead(r,p);
 else{
  head(r,0,p,t);
  if(opt.accessory)opt.accessory(p,r);
  if(opt.engineer){
   const lift=opt.spec;
   save(p.x,p.y,p.tilt);save(p.yaw*94,27+p.down*95-101*lift,-.021*lift);
   C.scale(1-.10*lift,.9-.14*lift);stamp(specs());rest();rest()
  }
  if(!r.neutral){
   save();rectClip(-265,-220,530,(412-y)/s+220);
   save(p.cx+(p.x-p.cx)*.55,p.y+131,p.roll*.45+p.tilt*.29);
   C.scale(.83,.85);C.beginPath();C.moveTo(-125,-61);C.quadraticCurveTo(0,38,125,-61);
   C.lineTo(125,96);C.lineTo(-125,96);C.closePath();C.clip();stamp(blue?indigo():scarf());rest();rest()
  }
 }
 if(light)light(p);
 rest();rest();
 const arm=(side,tool)=>{
  enter();
  const i=side>0?1:0;
  if(tool!=='fingers'){save(x,y);C.scale(s,s);coat(parts[i],true);rest()}
  if(typeof tool==='function')tool();
  if(tool!=='arm')pawSkin(grips[i],blue);
  rest()
 };
 // 双手托着同一件道具时，握物和两侧手指在入场期间也必须一起移动。
 arm.prop=draw=>{enter();draw();rest()};
 return arm
}
// 物体放回桌面时，腕点和握点同步移动。角度总是取较短一侧。
function park(h,x,y,a,work){
 if(work===1)return h;
 const da=atan2(sin(a-h.a),cos(a-h.a))*(1-work);
 const dx=h.wrist[0]-h.x,dy=h.wrist[1]-h.y;
 h.x=mix(x,h.x,work);h.y=mix(y,h.y,work)-10*sin(work*PI);h.a+=da;
 h.wrist=[h.x+dx*cos(da)-dy*sin(da),h.y+dx*sin(da)+dy*cos(da)];
 h.load*=work;h.cool*=work;h.warm*=work;
 h.active=null;
 return h
}
// 庆祝结束后双手离开按键。挥手时腕点和前臂一起运动，平时复用放松的手型。
function restingHands(k,wave,stretch,phase){
 const swing=sin(phase*8)*wave;
 return [-1,1].map(d=>{
  const lift=stretch*.64+(d<0?wave:0);
  const x=keyboardX[k]+d*((k?53:74)+lift*(k?36:60))+swing*10;
  return paw(x,446-lift*(k?76:114),d*(2.56*lift-1.28)+swing*.32,'free',
   {s:k?.707:.883,m:-d,curl:lift?.24:.41,load:.24});
 });
}
function keyboard(scene){
 const {clock,actors,relay,clap,mode,withdraw}=scene,duo=actors.length>1,solo=scene.solo*143;
 const pass=relay!=null&&relay<6.12?relay:null;
 const e=pass!=null?cardPose(pass):null;
 const grips=[],arms=[];
 for(let k=0;k<(duo?2:1);k++){
  const p=actors[k],typing=mode===4?6.08:p.typing;
  const interrupted=withdraw&&(!k||withdraw.same)&&pass==null;
  const age=clock-scene.start,done=mode===4,resting=done&&age>=2.8;
  const cycle=resting?mod(age-3.1+p.offset,16):0;
  const wave=resting&&!k?beat(cycle,3,3.6,4.8,5.5):0;
  const stretch=resting?beat(cycle,10,11,11.7,12.8):0;
  const pair=resting?restingHands(k,wave,stretch,cycle):[0,1].map(i=>park(
   keyboardHand(k,i,typing,interrupted?withdraw.at:pass,clap,interrupted?withdraw.release:0),
   keyboardX[k]+(2*i-1)*(k?53:74),446,(2*i-1)*1.28,done?1-smo(age,2.1,2.8):p.work));
  grips.push(pair);
  const peer=pass!=null?beat(pass,.41,.94,2.12,2.9):0;
  const shift=pass!=null?beat(pass,2.01,3.17,3.96,5.86):0;
  const hop=clap!=null?bump(clap,12.31,.24):0,dir=k?-1:1;
  const joy=done?beat(age,.22,.53,1.95,2.8)+.43*wave+.65*stretch:0;
  // 交接前先看对方，随后目光跟随卡片落入卡槽。手腕保持自己的输入节奏。
  const glance=.5+.5*sin(p.phase*2);
  const track=pass==null?0:beat(pass,1.82,2.56,5.27,5.96);
  const gaze=dir*(.16+.67*peer+.55*hop)+.23*sin(p.phase*4);
  const look=track?mix(gaze,clamp((e.x-(k?575:239))/225,-1,1),track):gaze;
  arms.push(puppet(scene,k,k?575:239,k?266:218,k?.755:.873,{
   slide:k?0:solo,dx:dir*(peer*12+shift*23+hop*27+glance*4),dy:-hop*31-peer*9+shift*6-12*stretch,
   tilt:dir*(peer*.12-shift*.05-hop*.13)+.028*sin(p.phase*2)-.09*wave,hop,
   yaw:dir*(.05+.38*peer+.22*shift+.25*hop),look,
   down:.19-.33*peer+.05*shift-.31*hop+track*((e?.y??350)-350)*.0012,open:.08+.36*peer+.7*joy,joy,close:joy,
   poles:k?[[14,19],[9,9]]:[[-15,11],[-19,22]]
  },pair,()=>halo(k?-86:86,120,155,117,'#7fffe32e')))
 }
 deskTop(scene,1);
 if(duo)blit(reader(),slotX-112,slotY-48);
 for(let k=0;k<arms.length;k++){save(k?0:solo,0);keybed(k,grips[k]);rest()}
 if(e&&pass<5.78){
  if(pass<2){save(e.x+solo,e.y,e.a);blit(mail(),-68,-51);rest()}
  else envelope(e)
 }else if(!duo){
  save(410+solo,452,-.12);blit(mail(),-68,-51);rest()
 }
 for(const arm of arms){arm(-1);arm(1)}
 if(duo){
  lip(pass??0);
  const scanning=mode===4||!actors.some(a=>a.work) ? .5 : pass==null?mod(clock*.55,1):smo(pass,5.13,6);
  halo(slotX,slotY+48,56,18,'#69ffcd57');
  box(slotX-30+44*scanning,slotY+46,16,4,2,'#8ffff0')
 }
 if(clap!=null)burstFX(clap);
 if(pass!=null)twinkle(e.x+9,e.y-8,13,bump(pass,3.66,.18));
 deskLight(scene);
 if(actors.length!==3){
  save(actors.length===4?1570:785,479);C.scale(.68,.68);blit(greenery(),-120,-210);rest()
 }
}
function extraKeyboard(scene,i,x){
 const p=scene.actors[i];
 const pair=scene.mode===4?restingHands(1,0,0,0):
  [0,1].map(j=>park(keyboardHand(1,j,p.typing,null,null),588+(j?57:-57),443,(j?1:-1)*1.3,p.work));
 save(x-575,0);
 const arms=puppet(scene,i,575,277,.72,{yaw:-.12,look:-.4,down:.17,tilt:.04*sin(p.phase*2)},pair);
 rest();
 return ()=>{save(x-575,0);keybed(1,pair);arms(-1);arms(1);rest()}
}
function assistant(scene,i,x,style){
 const p=scene.actors[i],w=p.work,f=p.phase;
 const offer=w*beat(p.arrival,.84,1.53,2.54,3.47),react=scene.reaction||0;
 const watch=style==='orbit',engineer=style==='rover';
 const up=watch?w*max(offer,beat(scene.time,2,3.51,5.25,6.74)):offer;
 const wave=w*(.5+.5*sin(4*f));
 const left=x-54-(engineer?3:12)*offer,high=404-47*up-7*wave;
 const hand=engineer?paw(left,high,-.36-.42*offer,'driver',{s:.66,set:0,load:.5,curl:.5}):
   paw(left,high,1.5-2.63*up,'free',{s:.68,curl:.4,load:.55,cool:watch?.5:0});
 const pair=[hand,paw(x+51,406-28*up-6*w*(1-wave),-1.52+1.3*up,'free',{s:.68,m:-1,curl:.41,load:.65})];
 const arms=puppet(scene,i,x,285,.695,{
  dx:-9*up,dy:-7*up-7*react,look:-.75,yaw:-.21-.14*up,tilt:-.08*up+.035*sin(f*2),
  down:.18-(watch?.38:.12)*up,open:.18+.45*up+.32*react
 },pair,()=>{if(watch)halo(-73,50,209,171,'#53d3ff52')});
 return ()=>{
  save(x,450);
  if(watch){
   box(-80,-24,160,63,16,vg(-24,39,'#393969','#0d1529'),'#758bcb',2);
   for(let d of [-1,1]){
    oval(d*45,1,24,13,vg(-12,14,'#7389d0','#1d2557'),'#7be4ff',2);
    oval(d*45,-3,17,8,'#3e5587','#a7caff',2);
    dot(d*45+11*cos(f),-3+5*sin(f),3,'#99ffff')
   }
  }else if(engineer){
   box(-77,-23,154,50,9,'#304f50','#a2d6b5',3);
   for(let j=0;j<4;j++)boltHead(-45+j*30,0)
  }else{
   box(-87,-27,174,63,11,'#ffecd4','#995548',2);
   for(let j=0;j<5;j++)dot(-62+31*j,0,13,['#f5684f','#ffb633','#93c64b','#32bab9','#7563b7'][j])
  }
  rest();arms(1);arms(-1,engineer?()=>{
   save(hand.x,hand.y,hand.a);
   box(-6,-53,12,77,4,steel(-6,6));
   path('M-6 -50Q-30 -65 -10 -80V-63H10V-80Q30 -66 6 -50Z',steel(-18,18));rest()
  }:null)
 }
}
function boltHead(x,y){oval(x,y,10,8,steel(x-10,x+10));line(x-5,y,x+5,y,'#293132',3)}
function actorState(person,i,item,t){
 const helper=person.helper??i>0,mode=i?person.mode??0:item.mode;
 const start=i?person.start:item.start,previous=i?person.previous:item.previous;
 const change=smo(t-start,0,.52);
 const weight=m=>mix(+(previous===m),+(mode===m),change);
 const offset=mod(person.key*.618,1)*2.1;
 const activity=(person.heldAt??t)-(person.rested||0)+offset;
 return {helper,skin:person.skin,age:t-person.birth,arrival:t-(person.greeting??-10),
  offset,phase:pulse(t)+offset,time:mod(activity,8),typing:6.08+mod(activity-6.08,3.65),
  work:item.mode===4?1:weight(0),think:weight(1),ask:weight(2),fail:weight(3),nap:weight(5)}
}
function compose(item,t){
 const n=item.members.length,actors=item.members.map((p,i)=>actorState(p,i,item,t));
 const width=[0,934,934,1160,1780][n],center=[0,400,400,555,780][n];
 const relay=!item.mode&&item.relay&&item.members[1]?.id===item.relay.id?t-item.relay.start:null;
 const withdraw=item.withdraw&&t-item.withdraw.start<.53?{at:item.withdraw.at,
  same:item.withdraw.id===item.members[1]?.id,release:smo(t-item.withdraw.start,0,.53)}:null;
 const shift=item.shift,slide=shift?smo(t-shift.start,0,.61):1;
 const solo=n===1?slide:shift&&!shift.solo?1-slide:0;
 const clap=item.mode===4&&item.five!=null&&n===2&&t-item.start<2.8?12.33+t-item.five:null;
 const time=mod((item.heldAt??t)-(item.rested||0)+mod(item.key*.618,1)*8,8);
 actors[0].time=time;
 return {actors,width,center,clock:t,mode:item.mode,start:item.start,relay,clap,time,solo,withdraw}
}
const roomGlow=['#ffb35c42','#738eff48'].map(color=>material(0,()=>layer(256,170,()=>{
 halo(128,85,128,85,color)
})));
const api={ctx:()=>C,material,layer,save,rest,stamp,blit,box,line,halo,glow,reset,oval,dot,
 grad,hg,vg,rad,metal,steel,copper,fill,path,paint,poly,grit,ran,rectClip,alpha,twinkle,hints,pulse,beat,mod,
 smo,mix,clamp,bump,paw,rightPencil,atPalm,park,puppet,assistant,deskTop,visorContact,grain,rand,badgeStar,text};
const themes=createStudioThemes(api),workbenches=createStudioWorkbenches(api);
function renderStation(canvas,item,t,theme){
 const scene=compose(item,t),n=scene.actors.length;
 const bench=workbenches[theme];
 if(bench)scene.center=400+max(0,n-2)*156;
 const span=bench?(n===4?1980:n===3?1300:1000):(n===4?1880:n===3?1230:962);
 const z=canvas.width/span;
 detail=z>.8;lightScale=z;
 C=canvas.getContext('2d',{willReadFrequently:true});
 C.resetTransform();C.clearRect(0,0,canvas.width,canvas.height);
 C.setTransform(z,0,0,z,canvas.width/2-scene.center*z,n===3?(bench?96:72)*z:0);
 C.lineJoin=C.lineCap='round';
 C.drawImage(roomGlow[+(theme==='orbit')]().c,scene.center-scene.width*.58,-71,scene.width*1.16,760);
 // 所有后排座位先绘制椅背、身体和上臂。主工位只铺一次桌面，再合成前景。
 if(bench)bench(scene);
 else{
  const fronts=[];
  for(let i=2;i<n;i++){
   const x=n===3?946:i===2?1005:1385;
   fronts.push(theme==='keyboard'&&(i===2||item.mode===4)?extraKeyboard(scene,i,x):themes.extra(scene,i,x,theme))
  }
  if(theme==='keyboard')keyboard(scene);
  else themes[theme](scene);
  for(const front of fronts)front()
 }
 badge(scene);
 return scene.clap!=null||scene.relay!=null&&scene.relay<6.15||scene.actors.some(a=>a.arrival<3.6)
}
const failed=new Set();
function paintStation(canvas,item,t){
 const old=C,scale=lightScale;
 // 完成提示用相邻双人击掌，其他人数在各自位置短暂欢呼。
 const theme=item.mode===4?'keyboard':item.theme||'keyboard';
 try{
  if(theme==='keyboard'||failed.has(theme))return renderStation(canvas,item,t,'keyboard');
  try{return renderStation(canvas,item,t,theme)}
  catch(error){
   failed.add(theme);
   canvas.getContext('2d').reset();
   console.error('工位已切换至键盘',theme,error);
   return renderStation(canvas,item,t,'keyboard')
  }
 }finally{C=old;lightScale=scale}
}
function panorama(canvas,count){
 cols=count;W=8+266*cols;
 const old=C;
 canvas.width=round(W*1.5);canvas.height=225;
 C=canvas.getContext('2d',{willReadFrequently:true});C.scale(1.5,1.5);C.translate(0,-65);
 room();glass(0);dusk(0);C=old
}
return {paintStation,panorama,dispose}
}

