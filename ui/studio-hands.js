// 统一在道具局部坐标中求指骨、腕部和肘点。只复用手型，不缓存会话或动画片段。
function createStudioHands(art){
'use strict';
const {proportions,layer,release,fleece}=art;
const {cos,sin,abs,min,max,sqrt,exp,round,floor,atan2,PI}=Math;
const mix=(a,b,t)=>a+(b-a)*t,clamp=x=>min(1,max(0,x));
const smo=(x,a,b)=>{const t=clamp((x-a)/(b-a));return t*t*(3-2*t)};
const beat=(t,a,b,c,d)=>smo(t,a,b)*(1-smo(t,c,d)),bump=(x,c,w)=>exp(-(((x-c)/w)**2));

function joint(k,p,side,hand){
 const shape=proportions[k], [ex,ey]=hand;
 let rootX=p.cx+side*(shape.shoulder-4)+p.roll*shape.rise,rootY=p.cy-shape.rise+side*shape.shoulder*p.roll;
 // With a gripped prop the wrist must remain on its mark. Ease the last
 // degrees of extension at the shoulder, without pulling the tool off target.
 const span=shape.upper+shape.lower,soft=span*.145;
 const reach=Math.hypot(ex-rootX,ey-rootY),over=max(0,reach-span+soft);
 const slide=(over-soft*(1-exp(-over/soft)))/max(1,reach);
 rootX+=(ex-rootX)*slide;rootY+=(ey-rootY)*slide;
 const dx=ex-rootX,dy=ey-rootY,d=Math.hypot(dx,dy);
 const fold=sqrt(max(0,1-(d/span)**2)),f=shape.upper/span;
 const braced=side>0&&(p.engineer||k);
 const pole=p.poles?.[side>0?1:0]||[side*(braced?3:k?12:19),braced?-6:k?18:26];
 const ox=pole[0]*fold,oy=pole[1]*fold;
 const radial=(x,y,len)=>{
  let a=ox*ox+oy*oy,b=ox*x+oy*y,c=x*x+y*y-len*len;
  return a<1e-6?1:max(0,(-b+sqrt(max(0,b*b-a*c)))/a)
 };
 const limit=min(radial(f*dx,f*dy,shape.upper),radial((f-1)*dx,(f-1)*dy,shape.lower));
 const lim=limit<.91?limit:limit>1.09?1:limit-(limit-.91)**2/.36;
 let elbowX=rootX+f*dx+lim*ox,elbowY=rootY+f*dy+lim*oy;
 let elbowZ=sqrt(max(0,shape.upper**2-(elbowX-rootX)**2-(elbowY-rootY)**2)),ez=elbowZ+sqrt(max(0,shape.lower**2-(ex-elbowX)**2-(ey-elbowY)**2));
 const ang=atan2(ex-elbowX,ey-elbowY),lift=smo(rootY-ey,4,42);

 return {rootX,rootY,elbowX,elbowY,elbowZ,ex,ey,ez,ang,side,press:hand[2]||0,lift,shape,k,nap:0,guard:lift}
}

function localPoint(h,x,y){
 const c=cos(h.a),s=sin(h.a);
 return [h.x+h.s*(h.m*c*x-s*y),h.y+h.s*(h.m*s*x+c*y)]
}
const interp=(p,q,t)=>p.map((v,j)=>mix(v,q[j],t));
function mixPose(p,q,t){
 if(t<=0)return p;
 if(t>=1)return q;
 return {
  wrist:interp(p.wrist,q.wrist,t),palm:interp(p.palm,q.palm,t),
  fingers:p.fingers.map((f,j)=>f.map((v,i)=>interp(v,q.fingers[j][i],t)))
 }
}
// The thumb points towards the space bar. Each fingertip has its own
// travel, with soft webbing at the roots instead of a single clenched fist.
function deskPose(lift,reach,pressure){
 const fingers=[
  [[-14,9,1,11],[-6,22,4,10],[7,24,4,8.5]],
 ];
 for(let j=0;j<3;j++){
  const q=reach[j],v=pressure[j],d=1-j;
  const y=d*15.4;
  const r=[8.2,8.8,8][j]+.72*v;
  const bend=[14.1,14.7,11.2][j]+q*5.4+v*.22;
  fingers.push([[-9,y*.78,4,11.8],[7,y*.94,18+lift*2-5*q,10.5],[bend,y,7.4-5*q,r]])
 }
 return {palm:[-8,0,1,22,22.2,18.7],wrist:[-20,-1],fingers}
}
function carryPose(c){
 // Xiaobai supports the lower left corner. The pad in front is the
 // thumb, the three curled fingers are behind and underneath the card.
 return {palm:[-12,5,0,22,22.5,17.8],wrist:[-22,8],
 fingers:[
   [[-17,6,6,13.4],[-8,-10,15,13],[5+8*c,-13+6*c,14-3*c,10.4+.83*c]],
   [[-14,0,-6,10.4],[8,-2,-11,10.3],[24,1,-11,8.8]],
   [[-14,10,-5,11],[16,24,-8,10],[28,22,-5,8.85]],
   [[-15,13,-1,11.7],[-4,25,1,11.3],[11,23,-2,10.5]]
 ]}
}
function pinchPose(p){
 // The smaller right hand receives the top third of the opposite side.
 // The hidden thumb closes on the reverse before the pads take the load.
 const fingers=[[[-16,-5,-6,10],[-11,-13,-11,9.4],[17,-12,-12,9.3]]];
 for(let j=0;j<3;j++){
  const f=p[j],d=j-1,ry=d*14.35+2;
  fingers.splice(1,0,[[-17,ry*.77+3,2,11.9],[-4,ry*1.04+3.6,20.6+f,10.6],
   [[20,17,7.2][j]-f*2.3,ry+[-2,1,1.5][j]-3*f,18-8*f,9.55+f*.53-(j===2?.94:0)]])
 }
 return {palm:[-14,5,1,20.4,22.8,18.5],wrist:[-23,10],fingers}
}
function raisedPose(openness,roll,load,mini){
 // Outstretched fingers fan out on the way up. Roll the hand on its
 // long axis before the palms meet. Their inner edges are solved below.
 const turn=roll,span=1-.44*turn;
 const fingers=[[[-15,10-6*turn,1-turn*4,11],[-7,22-16*turn,3-12*turn,10.7],
                 [2+8*openness,23-18*turn,4-17*turn,9.3]]];
 for(let j=0;j<3;j++){
  let d=1-j,wide=d*(14+openness*3),by=mix(wide,1.65+d*4.7,turn);
  const ext=[15.4,17.5,11][j]+openness*[10,10,9][j]-2*load+(mini?d:-d)*1.7;
  const depth=turn*(-d*10.8-1);
  fingers.push([[-10,by*.69,5+depth*.58,11.5-turn*.8],
   [8,by*.94+1,14+depth*.93-3*openness,10.9-1.2*turn],
   [ext,by,7+depth+2.3*(1-openness),8.65-turn*.5+.46*load]])
 }
 return {palm:[-7,.5,1,23,23.6*span,20],wrist:[-22,-1],fingers}
}
function paw(x,y,a,kind,opt={}){
 const h={x,y,a,kind,s:1,m:1,curl:0,load:0,roll:0,release:0,warm:0,cool:0,...opt};
 const d=h.m*h.s*(kind==='driver'?mix(19,-11,h.set):kind==='pen'?16:kind==='edge'?12:11);
 h.wrist=[x-d*cos(a),y-d*sin(a),h.load];
 return h
}
// Mini is facing us. His anatomical right hand is on the left of the
// screen. The pencil is the parent transform, with the wrist below the grip.
function rightPencil(x,y,a,options){
 const h=paw(x,y,a,'pencilR',{...options,m:1,s:.7});
 const u=-16,v=12+2*h.roll;
 h.wrist=[x+h.s*(cos(a)*u-sin(a)*v),y+h.s*(sin(a)*u+cos(a)*v),h.load];
 return h;
}
const keyboardX=[227,588];
function keyCenter(k,col,row){
 const scale=k?.795:1;
 return [keyboardX[k]+scale*(-79.1+col*17.55),442+scale*(-10.5+13*row)]
}
function cardPose(t){
 let x=342,y=467,a=-.05;
 function to(b,c,X,Y,A,arc=0,bow=0){
  if(t<=b)return;
  const f=smo(t,b,c),q=sin(PI*f);
  x=mix(x,X,f)+bow*q;y=mix(y,Y,f)-arc*q;a=mix(a,A,f)
 }
 to(.89,1.55,364,359,-.20,4);
 to(1.6,2.01,351,370,-.04);
 to(2.01,3.04,429,338,.033,17,-4);
 to(3.04,3.47,425,342,.009,1);
 to(3.47,3.86,426,343,.014);
 to(3.86,4.48,451,353,.146,11);
 to(4.48,5.06,430,389,0,4,4);
 to(5.06,5.78,430,465,0);

 const grip=d=>{
  const X=51*d,Y=d<0?14:-9;
  return [x+X*cos(a)-Y*sin(a),y+X*sin(a)+Y*cos(a)]
 };
 return {x,y,a,give:grip(-1),take:grip(1)}
}
// Each event specifies the time of contact, which finger plays, and the row.
// Different rhythms give the two characters distinct weight and habits.
const rhythms=[
 [[6.22,0,0],[6.54,1,0],[6.91,2,0],[7.31,1,1],[7.66,0,0],[8.18,0,1],[8.52,1,0],[8.90,0,0]],
 [[6.36,1,1],[6.71,0,0],[7.12,0,1],[7.52,2,0],[7.93,1,0],[8.33,2,0],[8.69,1,1],[9.09,0,0]],
 [[6.33,1,0],[6.59,0,1],[6.88,2,0],[7.15,1,0],[7.48,0,0],[7.77,2,0],[8.15,0,1],[8.47,1,0],[8.75,0,0],[9.08,1,1],[9.38,0,0]],
 [[6.47,0,0],[6.74,2,0],[7.05,1,1],[7.34,0,0],[7.61,1,1],[7.91,0,0],[8.28,2,0],[8.61,0,0],[8.91,1,0],[9.22,2,0]]
];
function typingHand(t,k,i,m,s,a){
 const sc=k?.795:1,notes=rhythms[2*k+i],span=k?.88:1;
 const mid=i?7:2,base=keyCenter(k,mid,0);
 const pressure=[0,0,0],reach=[0,0,0];
 const idle=.56*sin(4*PI*(t-6.08)/3.65+2*i+k);
 let x=base[0]+m*(k?2.2:3),y=base[1]-s*25.7+idle,active=null,dx=0,dy=0,hover=0;
 for(const [at,f,row] of notes){
  const v=(t-at)/span;
  if(v<-.185||v>.171)continue;
  const col=mid+(f-1)*m;
  const key=keyCenter(k,col,row);
  const tap=beat(v,0,.033,.062,.104);
  const arc=beat(v,-.093,0,.104,.164);
  const transfer=beat(v,-.151,0,.104,.17);
  const lift=bump(v,-.085,.037);
  pressure[f]=tap;
  reach[f]+=arc-.48*lift;
  for(let j=0;j<3;j++)if(j!==f)reach[j]-=.095*arc+.08*lift;
  hover+=lift;
  // 腕部先向目标键偏转，松键后回弹。用偏转后的指腹位置反求手掌中心。
  a+=m*((f-1)*.058*transfer-.039*lift+.028*beat(v,.068,.118,.128,.17));
  const tip=deskPose(0,reach,pressure).fingers[f+1][2];
  const [xx,yy]=touchOffset(tip,s,m,a);
  dx+=(key[0]-x-xx)*transfer;
  dy+=(key[1]+tap*2.5*sc-y-yy)*transfer-1.8*lift*(1-transfer);
  if(tap>0)active={col,row,f,tap,x:key[0],y:key[1]+tap*2.5*sc}
 }
 return {x:x+dx,y:y+dy,a,pose:deskPose(hover,reach,pressure),active,idle:!hover&&!active}
}
function touchOffset(tip,s,m,a){
 const [x,y,,r]=tip;
 return [s*(m*x*cos(a)-y*sin(a)),s*(m*x*sin(a)+y*cos(a)+r)]
}
// 持物、独立输入、完成击掌分别计时。无对手时完全跳过持物约束。
function keyboardHand(k,i,typing,transfer,celebrate,release=0){
 const t=transfer??celebrate;
 const inner=k?i===0:i===1,m=2*i-1,s=k?.707:.883;
 const e=inner&&transfer!=null?cardPose(t):null;
 let {x,y,a,pose,active,idle}=typingHand(typing,k,i,m,s,m*1.508);
 let follow=0,hold=0,meet=0,grasp=0,load=.20+(active?.tap||0)*.52;
 if(e){
  // Use the card's two local edges as independent grip constraints. The
  // carrier lets go only after the receiver's last pad has closed.
  const target=k?e.take:e.give;
  follow=k?beat(t,2.43,3.34,5.21,5.97):beat(t,.2,.84,3.97,4.95);
  grasp=k?beat(t,2.61,3.26,5.30,5.88):beat(t,.31,.84,4.06,4.74);
  const loads=[0,.059,.119].map(lag=>k?beat(t,3.245+lag,3.51+lag,5.04-lag*.39,5.31-lag*.34):beat(t,.6,.89,3.84+lag,4.10+lag));
  hold=loads[0];
  follow*=1-release;
  grasp*=1-release;
  const lifting=sin(follow*PI);
  let tx=target[0],ty=target[1];
  if(k&&t>5.21&&t<6){
   // The feed rollers now own the card. Follow them for 0.08 s, open
   // towards the right, then clear the lip before relaxing the wrist.
   const release=smo(t,5.21,5.56);
   tx+=release*21;
   ty=mix(ty,387,release);
  }
  const leave=k?smo(t,5.2,5.45):smo(t,4.0,4.4);
  x=mix(x,tx,follow)+m*lifting*(k?(-9-4*leave):(-14-4*leave));
  y=mix(y,ty,follow)-lifting*(k?20+4*leave:18+5*leave);
  a=mix(a,e.a,grasp);
  pose=mixPose(pose,k?pinchPose(loads):carryPose(hold),grasp);
  load=mix(load,.14+.78*hold,grasp);
 }
 if(inner&&celebrate!=null){
  // A short staggered wind-up, extension, contact and staggered return.
  const prep=beat(t,k?11.53:11.36,k?12.08:12.0,k?12.63:12.66,k?13.43:13.64);
  const open=beat(t,k?11.68:11.55,k?12.12:12,12.62,k?13.29:13.46);
  const up=beat(t,k?11.6:11.47,k?12.135:12.055,12.61,k?13.39:13.53);
  const attack=smo(t,k?11.995:11.94,12.288);
  const back=smo(t,12.389,k?12.79:12.89);
  meet=attack*(1-back);
  const hit=beat(t,12.286,12.337,12.341,12.406);
  const turn=beat(t,k?11.927:11.84,k?12.26:12.231,12.46,k?12.94:13.04);
  const spread=beat(t,k?11.82:11.7,k?12.145:12.07,12.64,k?12.99:13.12);
  const bend=sin(PI*prep),recoil=sin(back*PI);
  const raisedX=k?508:350,raisedY=k?324:313;
  const ux=429-m*s*(14.6-1.08*hit);
  const uy=298+(k?-3:3)+hit*2;
  x=mix(x,raisedX,prep)+m*(8*bend-10*recoil);
  y=mix(y,raisedY,prep)-13*bend+5*bump(t,k?11.55:11.41,.107);
  x=mix(x,ux,meet);
  y=mix(y,uy,meet)-(14+6*recoil)*sin(meet*PI);
  a=mix(a,-m*(1.12-.14*recoil),up);
  a=mix(a,-m*PI/2,meet);
  load=mix(load,.1+.72*hit,prep);
  pose=mixPose(pose,raisedPose(spread,turn,hit,k),open);
 }else if(celebrate!=null){
  const jump=k?beat(t,11.90,12.32,12.48,12.97):0;
  x+=m*jump*19;y-=jump*36;
  a-=m*jump*.47;
  pose=mixPose(pose,deskPose(1,[.23,.14,.02],[0,0,0]),jump*.55)
 }
 if(follow||meet||celebrate!=null)active=null;
 const h={x,y,a,m,s,pose,active,load,meet,grasp,hold,follow,card:e,idle:idle&&!grasp&&celebrate==null,
   warm:.33*grasp+.27*meet,cool:(active?.tap||0)*.46};
 h.wrist=localPoint(h,...pose.wrist);
 h.pads=pose.fingers.map(f=>{
  const [dx,dy]=touchOffset(f[2],s,m,a);
  return [x+dx,y+dy]
 });
 return h
}
function makeRaster(scale){
 const W=round(118*scale),H=round(86*scale),N=W*H;
 const surface=layer(W,H,()=>{}).c,ctx=surface.getContext('2d',{willReadFrequently:true});
 const img=ctx.createImageData(W,H),px=img.data,z=new Float32Array(N),plane=new Float32Array(N);
 // Short curls, short hairs and soft darker flecks stay fixed to the hand.
 const grain=new Float32Array(N),wool=fleece();
 for(let y=0,q=0;y<H;y++)for(let x=0;x<W;x++,q++){
  const id=((y+60)*390+x+48)*4;
  const salt=(Math.imul(q^q<<15,1352702593)>>>22)/1024;
  grain[q]=(wool[id]-164)*wool[id+3]*.00197+(salt-.5)*8;
 }
 const qscale=scale,ww=W,hh=H;
 function blob(x,y,d,rx,ry,rz,fillet=4){
  x=(x+59)*qscale;y=(y+43)*qscale;rx*=qscale;ry*=qscale;
  const i0=max(1,Math.ceil(x-rx)),i1=min(ww-2,floor(x+rx));
  const j0=max(1,Math.ceil(y-ry)),j1=min(hh-2,floor(y+ry));
  const inv=1/(rx*rx),fv=1/fillet;
  for(let j=j0;j<=j1;j++){
   const r=1-((j-y)/ry)**2;
   for(let i=i0,q=j*W+i0;i<=i1;i++,q++){
    const zz=r-(i-x)*(i-x)*inv;
    if(zz<=0)continue;
    const next=d+rz*sqrt(zz),old=z[q],k=max(0,fillet-abs(next-old));
    z[q]=max(old,next)+k*k*.25*fv;
   }
  }
 }
 // Sample each joint along a quadratic arc. Merge the sections before
 // smoothing against the pad next to them to keep the creases at the tips.
 function digit(a,b,c,softness=4){
  const kx=min(a[0],b[0],c[0])-15,ky=min(a[1],b[1],c[1])-15;
  const ix0=max(0,floor((kx+59)*qscale)),iy0=max(0,floor((ky+43)*qscale));
  const ix1=min(ww,Math.ceil((max(a[0],b[0],c[0])+74)*qscale)),iy1=min(hh,Math.ceil((max(a[1],b[1],c[1])+58)*qscale));
  for(let j=iy0;j<iy1;j++)plane.fill(-80,j*W+ix0,j*W+ix1);
  const steps=scale>1?22:9;
  for(let l=0;l<=steps;l++){
   const u=l/steps,v=1-u,q=v*v,p=2*u*v,r=u*u;
   const x=(59+a[0]*q+b[0]*p+c[0]*r)*qscale,y=(43+a[1]*q+b[1]*p+c[1]*r)*qscale;
   const d=a[2]*q+b[2]*p+c[2]*r,R=(a[3]*q+b[3]*p+c[3]*r)*qscale;
   const i0=max(ix0,Math.ceil(x-R)),i1=min(ix1-1,floor(x+R));
   for(let j=max(iy0,Math.ceil(y-R));j<=min(iy1-1,floor(y+R));j++){
    let A=R*R-(j-y)*(j-y);
    for(let i=i0,n=j*W+i0;i<=i1;i++,n++){
     let rad=A-(i-x)*(i-x);if(rad<=0)continue;
     let val=d+sqrt(rad)/qscale;
     if(val>plane[n])plane[n]=val;
    }
   }
  }
  for(let j=iy0;j<iy1;j++)for(let i=ix0,n=j*W+i;i<ix1;i++,n++){
   const f=plane[n],a=z[n];if(f<=-79)continue;
   let k=max(0,softness-abs(f-a));
   z[n]=max(f,a)+k*k*.25/softness
  }
 }
 function hold(h){
  const thick=h.kind==='driver',edge=h.kind==='edge',r=h.roll,force=h.load;
  const v=h.release,u=h.curl,w=h.set||0;
  let back=thick?mix(-18,9,w):edge?-11:-18;
  const loosen=smo(w,.48,1);
  const settle=(a,b)=>a.map((v,i)=>mix(v,b[i],loosen));
  blob(back,0,1+thick*4*sin(w*PI),thick?21.5+1.1*loosen:20,24+force,20+1.3*loosen,6);
  if(!edge){
   // Far thumb opposes the first finger on the other side of the tool.
   if(thick){
    digit(settle([back-2,-10,-2,12],[16,-12,1,12.3]),settle([3,-22+3*r,-4+v*8,11.2],[10,-23,3,11.7]),
     settle([mix(16+3*r,-5,w),-5-17*w,-2+v*7,9.7],[-5.5,-23.5,6,9.7]),7+loosen);
   }else if(h.m<0){
    digit([-20,-10,-3,12],[-5,-23,-5,11.3],[10,-3,-3,10.4],6);
   }else{
    digit([-20,-6,-4,12],[5,-20,-8,12.7],[11,-1,2,11.4],7);
   }
  }
  for(let j=0;j<3;j++){
   const b=j-1,mid=j===1,i=j===2;
   const flex=h.pressures?.[j]??force;
   let y=b*(15.5-.64*flex),tip=(mid?10:9.2)+flex*.46;
   let root=[back-3,y*.72,6,mid?13.9:12];
   if(thick){
    const roll=sin(PI*w),m=abs(b);
    let end=[mix(6+(mid?3:0)+6*r+1.4*flex,-12+3*m,w)-6*roll-6*v,y-2+v*2*b,14-4*r-m-6*w+1.5*(1-flex)+3*roll,tip];
    root[0]+=6*w;root[2]+=4*roll;
    digit(root,[-3+7*r-3*w,y*1.05+1,26-10*w+1.8*r+4*roll+1.7*(1-flex),10.8+flex*.7],end,4.1);
   }else if(edge){
    let n=(mid?21:i?15:16)+.95*flex;
    digit(root,[-4,y*1.18,19,11],[n-3*(1-u),y+1.6*b,7+1.9*u,tip],5);
   }else{
    // A light tripod grip, with a leading index and two shorter curled pads.
    if(h.m>0){
     const X=(i?4:mid?-10:-16)+u*1.4+r*2+1.5*flex;
     digit(root,[i?-6:-16,y*1.03-1,19+force,11],[X,y+(i?-4.8:mid?-2:-1),i?15:8.4,tip+.24],4.2);
    }else{
     digit(root,[-6+r*2,y*1.08+2,21+force,11.1],[(i?8:mid?9:5)+u*1.4+r*2,y-1,10.5-r*2,tip],6);
    }
   }
  }
 }
 function presentPencil(h){
  // A right-handed power grip with the index uppermost. The little
  // finger closes last. Fingertips curve around the front of the barrel.
  const r=h.roll,t=h.curl;
  blob(-16,4,0,20.5,23.5,18.5,7);
  blob(-15,13,-1,17,17,17,7);
  digit([-18,-9,-4,12],[10,-31,-7,11.6],[17+r,-9-2.1*t,8,11.45],6.1);
  for(let j=2;j>=0;j--){
   const y=(j-1)*15.2+.8,p=h.pressures[j],ln=[9,10.6,6.2][j]+1.7*r;
   digit([-20,y*.67+3,5,12],[-8,y+1.5,22.5+p,10.2],
    [ln,y+1.2-2.6*p+2*r,12.6-2*r,9.35+.63*p-.65*(j===2)],4.65)
  }
 }
 function open(h){
  let pressure=h.load,curl=h.curl;
  const reach=1-curl;
  blob(-9,0,1,22.6,24+1.4*pressure,21.3);
  digit([-16,-12,1,12.3],[-10,-23,3,11.7],[2+7*reach,-22-3*reach,4+4*curl,9.7],8);
  for(let j=0;j<3;j++){
   const l=j-1,m=abs(l),y=l*(15.2+reach*1.55+pressure*.72)+1;
   const flex=h.pressures?.[j]??pressure;
   const end=20-4*m+reach*3-8*curl-3*flex+(h.lead?.[j]||0);
   digit([-13,.68*y,5,13],[7,.89*y,18+curl*5-flex*4,11.4],
      [end,y+1,3+curl*10,10.2-.7*m+flex*.6],5.7);
  }
 }
 function paintPaw(h,blue){

  z.fill(-80);
  if(h.kind==='free')open(h);
  else if(h.kind==='pencilR')presentPencil(h);
  else if(h.kind)hold(h);
  else{
   const {palm,fingers}=h.pose;
  blob(...palm);
  for(let j of [3,2,1,0])digit(...fingers[j],j===0?5.8:4.7);
  }
  const co=cos(h.a),si=sin(h.a),dir=h.m;
  const lx=(-.33*co-.55*si)*dir,ly=.33*si-.55*co;
  const delta=qscale/2,oc=round(qscale*3);
  const e=h.card||h,dx=h.x-e.x,dy=h.y-e.y,cs=cos(e.a),sn=sin(e.a);
  const ux=dx*cs+dy*sn,uy=dy*cs-dx*sn,ca=cos(h.a-e.a)*h.s,sa=sin(h.a-e.a)*h.s;
  for(let j=0;j<hh;j++)for(let i=0,n=j*W;i<ww;i++,n++){
   const v=z[n],k=n*4;
   if(v<-79){px[k+3]=0;continue}
   const X=i/qscale-59,Y=j/qscale-43;
   let cover=1,contact=0;
   if(h.kind==='pencilR'||h.kind==='pen'){
    const mini=h.kind==='pencilR',r2=(mini?61.5:35.2)-X*X;
    if(r2>0)cover=smo(v-sqrt(r2),mini?5:8.8,mini?7:10.8);
   }
   if(h.grasp>.001){
    const x=ux+ca*dir*X-sa*Y,y=uy+sa*dir*X+ca*Y;
    const margin=min(51-abs(x),y+35,36-y);
    const edge=smo(margin,-.45,.63)*smo(h.grasp,.12,.66);
    cover=1-edge*(1-smo(v,6,8));
    if(cover<.001){px[k+3]=0;continue}
    contact=edge*smo(19-v,0,12);
   }
   // A shared contact plane prevents the side of either hand from passing
   // through the other at peak pressure. The pads broaden as they flatten.
   if(h.meet>.76){
    const depth=(429-h.x-h.s*(dir*X*co-Y*si))*dir;
    if(depth<0){px[k+3]=0;continue}
    contact+=.88*smo(depth,2.4,0);
   }
   let x=(max(v-8,z[n-1])-max(v-8,z[n+1]))*delta;
   let y=(max(v-8,z[n-W])-max(v-8,z[n+W]))*delta;
   let f=1/sqrt(1+x*x+y*y),nx=x*f,ny=y*f;
   let diffuse=clamp(.79*f+lx*nx+ly*ny);
   let a=0;
   if(j>oc&&j<hh-oc&&i>oc&&i<ww-oc){
    a=max(0,min(z[n-oc]-v,10)+min(z[n+oc]-v,10))+max(0,min(z[n-W*oc]-v,10)+min(z[n+W*oc]-v,10));
   }
   const ao=min(.31,a*.092)+.054*clamp((13-v)/17)+.15*contact+.067*(h.meet||0)*smo(Y,6,14);
   const hair=grain[n]*(.59+.23*f);
   const fill=clamp(.85-.76*diffuse+.046*(1-f)+ao,0,1.17);
   const hot=h.warm*clamp(.25+.68*(ny*co+nx*dir*si));
   const sky=h.cool*smo(X,1,24)*clamp(.34+.72*(ny*co+nx*dir*si));
   px[k]=(blue?213-77*fill:269-77*fill)+hair+hot*23-93*sky;
   px[k+1]=(blue?209-91*fill:250-109*fill)+hair+hot*10+9*sky;
   px[k+2]=(blue?262-54*fill:228-118*fill)+hair-hot*14+83*sky;
   // Let the sleeve show through at the heel, without thinning the silhouette.
   const seam=h.kind==='edge'?70:h.kind?18:12;
   const sign=h.kind==='driver'?1-2*h.set:1;
   const blend=smo(-X*sign,seam,seam+17)*smo(abs(Y-(h.pose?.wrist[1]||0)),20,9);
   px[k+3]=255*(1-.88*blend)*cover;
  }
  ctx.putImageData(img,0,0,0,0,ww,hh);
  return surface
 }
 return paintPaw
}

// 两档工作缓冲。普通桌只采样显示得出的像素，放大时保留指缝与毛绒细纹。
const raster=[],cache=new Map();
function draw(ctx,h,blue,detail){
 const scale=detail?1.8:.49;
 const render=raster[+detail]??=makeRaster(scale);
 // 只有完全相同的静态握姿可共享，卡边和击掌接触面逐帧求解。
 const fixed=h.idle||h.kind==='free'&&!h.pressures&&h.curl===.41||h.kind==='edge'&&h.fixedGrip;
 const key=fixed&&!detail?[h.kind,h.m,h.a,h.curl,h.load,h.warm,h.cool,blue].join('/'):null;
 let img=key&&cache.get(key);
 if(!img){
  img=render(h,blue);
  if(key){
   if(cache.size===24){
    const first=cache.keys().next().value;
    release(cache.get(first));cache.delete(first)
   }
   const tile=layer(img.width,img.height,()=>{}).c;
   tile.getContext('2d').drawImage(img,0,0);
   cache.set(key,tile);img=tile
  }
 }
 ctx.save();ctx.translate(h.x,h.y);ctx.rotate(h.a);ctx.scale(h.s*h.m,h.s);
 ctx.drawImage(img,-59,-43,img.width/scale,img.height/scale);
 ctx.restore()
}
return {joint,paw,rightPencil,keyboardHand,keyCenter,keyboardX,cardPose,draw};
}
