// All units are film pixels or seconds. Particle paths are a pure function of local time.
const {w,h,tail,paths}=setup,W=w,H=h,V=H>W,D=tail?3.2:3.4,ink='#202124',pink='#e81770',paper='#faf9f7'
const clip=x=>Math.min(1,Math.max(x,0)),lin=(t,a,b)=>clip((t-a)/(b-a)),smooth=x=>x*x*(3-2*x),S=(t,a,b)=>smooth(lin(t,a,b)),mix=(a,b,u)=>a+(b-a)*u,pi=Math.PI
const $=id=>document.getElementById(id), stage=$('art'),surface=$('vector'),c=surface.getContext('2d'),gl=$('dots').getContext('webgl2',{alpha:true,premultipliedAlpha:true,preserveDrawingBuffer:true,antialias:true})
if(!gl)throw Error("WebGL 2 required")
const bx=W*.5,by=H*.5,pack=W*(V?.663:.613),left=bx-pack/2,dia=pack*.226,ix=left+dia/2,wordX=left+pack*.303,size=pack*.697/853,topY=by-dia*.5+pack*.012
const mark=new Path2D(paths.join(' ')),icon=new Image()
icon.src=setup.symbol
let seed=756321
function rand(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296}
let points=[]
// Sample the alpha silhouettes, giving additional weight to the profile and hairline.
function sample(){
 const cv=document.createElement('canvas');cv.width=853;cv.height=392
 let m=cv.getContext('2d',{willReadFrequently:true})
 for(const emblem of [1,0]){
 m.clearRect(0,0,853,392)
 if(emblem)m.drawImage(icon,0,0)
 else {m.save();m.translate(-113,-380);m.fill(mark,'evenodd');m.restore()}
 const data=m.getImageData(0,0,853,392).data
 const inside=(x,y)=>data[4*(Math.floor(y)*853+Math.floor(x))+3]>142
 for(let i=0;i<(emblem?2750:6160);){
 let u=rand()*(emblem?392:853),v=rand()*(emblem?392:166)
 if(!inside(u,v))continue
 let edge=(!inside(u-3,v)||!inside(u+3,v)||!inside(u,v-3)||!inside(u,v+3))
 if(emblem&&i<1150&&!edge)continue
 const a=u/392-.5,b=v/392-.5,angle=(Math.atan2(b,a)+Math.PI*2.5)%(Math.PI*2)
 let order=emblem?(edge?.045+.50*angle/(Math.PI*2):.5+.5*v/392):u/853
 let x=emblem?ix+dia*a:wordX+u*size,y=emblem?by+dia*b:topY+v*size
 points.push(x,y,order,emblem,rand(),rand(),rand(),rand(),rand(),rand(),rand(),rand());i++
 }
 }
 gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(points),gl.STATIC_DRAW)
 for(let i=0;i<3;i++){gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,4,gl.FLOAT,false,48,i*16)}
}
const vs=`#version 300 es
precision highp float;
layout(location=0) in vec4 p;
layout(location=1) in vec4 r;
layout(location=2) in vec4 a;
uniform vec2 res,center;
uniform float t,sz;

out vec4 pigment;
out float sharp;
const float tau=6.283185307;
void main(){
 bool icon=p.w>.5;
 float h=t;
 float age=clamp((h-.49-.14*r.x)/.88,0.,1.);
 float expan=1.-pow(1.-age,3.35);
 float z0=2.*r.z-1.,rad=pow(r.w,.694)*sqrt(max(0.,1.-z0*z0));
 float az=tau*r.y+.53*(1.-expan)+.41*h+.48*rad;
 vec3 cloud=vec3(575.*cos(az)*rad,321.*sin(az)*rad,471.*z0*r.w);
 cloud.y+=53.*sin(az*2.+h*2.8)*rad+cloud.x*.062;
 // Two curved wakes in perspective carry the outer particles.
 float k=2.*r.w-1.;
 float wing=r.y>.5?1.:-1.;
 float ring=6.283*(.15+r.w*.49)+h*2.15;
 vec3 wake=vec3(k*456.,wing*(125.*sin(k*3.25+h*2.9)+34.*cos(ring)) + k*126.,176.*cos(k*2.+h*2.5)+wing*60.);
 float ribbon=.90*smoothstep(.52,.9,a.z);
 cloud=mix(cloud,wake,ribbon);
 float tilt=age*.19+h*.13;
 cloud.xz=mat2(cos(tilt),sin(tilt),-sin(tilt),cos(tilt))*cloud.xz;
 cloud*=sz*expan;
 float arrive=icon?1.39+.30*p.z+.037*a.y:1.715+.33*p.z+.044*a.z;
 float start=icon?1.075+.245*p.z:.99+.36*p.z+.107*a.x;
 float b=smoothstep(start,arrive,h),u=1.-b;
 float rot=sin(b*3.14159265);
 vec3 f=vec3(p.xy-center,0.);
 vec3 travel=cloud*u+f*b+rot*vec3(69.*(r.z-.5),104.*(r.x-.5)-45.*sin(4.*p.z),a.x*144.);
 // Small, damped overshoot along the last part of the path.
 travel+=vec3(f.xy-cloud.xy,0.)*.008*sin(max(h-arrive,0.)*33.)*exp(-max(h-arrive,0.)*22.);
 float persp=1140./(1140.-travel.z);
 vec2 xy=center+travel.xy*persp;
 float coc=smoothstep(150.,485.,abs(travel.z));
 sharp=1.-coc;
 float hero=step(.984,a.x);
 float vis=smoothstep(.50+.09*r.x,.60+.09*r.x,h);
 vis*=mix(smoothstep(.53,.56,a.w),1.,smoothstep(.26,.8,b));
 vis*=1.-smoothstep(arrive+.009,arrive+.14,h);
 float o=(.36+.63*a.z)*(1.-coc*.67)*vis;
 float rose=max(max(step(.959,a.y),smoothstep(.915,.997,a.z)*.76),icon?smoothstep(.3,.94,b):0.);
 vec3 col=mix(mix(vec3(.055,.058,.074),vec3(.30,.32,.34),a.y),vec3(.903,.052,.414),rose);
 pigment=vec4(col,o);
 gl_PointSize=max(1.6,(1.92+3.4*a.x*a.x+hero*6.*u+coc*7.)*persp*sz);
 gl_Position=vec4((xy/res*2.-1.)*vec2(1.,-1.),0.,1.);
}`
const fs=`#version 300 es
precision highp float;
in vec4 pigment;
in float sharp;
out vec4 outColor;
void main(){float d=length(gl_PointCoord-.5);float a=mix(exp(-17.*d*d),1.-smoothstep(.265,.50,d),sharp)*pigment.a;outColor=vec4(pigment.rgb*a,a);}`
const prog=gl.createProgram()
for(let [type,src] of [[gl.VERTEX_SHADER,vs],[gl.FRAGMENT_SHADER,fs]]){
 let sh=gl.createShader(type);gl.shaderSource(sh,src);gl.compileShader(sh);if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(sh));gl.attachShader(prog,sh)
}
gl.linkProgram(prog);if(!gl.getProgramParameter(prog,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(prog))
gl.useProgram(prog);gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA)
const loc=n=>gl.getUniformLocation(prog,n)
gl.uniform2f(loc('res'),w,h);gl.uniform2f(loc('center'),bx,by);gl.uniform1f(loc('sz'),V?.965:1.22);
function draw(x,y,r,alpha=1,rx=1,color=pink){
 if(alpha<=0||r<=0)return;c.globalAlpha=clip(alpha);c.fillStyle=color;c.beginPath();c.ellipse(x,y,r*rx,r,0,0,pi*2);c.fill()
}
function core(x,y,r,o=1,stretch=1){
 const f=c.createRadialGradient(x,y,0,x,y,r*3.6);f.addColorStop(0,'#ff499060');f.addColorStop(1,'#ff499000');draw(x,y,r*3.6,o,1,f);draw(x,y,r,o,stretch)
}
function lock(t){
 c.save()
 if(t>1.245){
 const progress=S(t,1.245,1.732)
 c.save()
 c.beginPath();c.moveTo(ix,by);c.arc(ix,by,dia,-pi/2,-pi/2+2*pi*progress);c.closePath();c.clip()
 c.globalAlpha=S(t,1.245,1.69);c.drawImage(icon,left,by-dia*.5,dia,dia)
 c.restore()
 }
 if(t>1.53){
 const edge=mix(-.06,1.19,lin(t,1.705,2.113))
 c.save();c.translate(wordX,topY);c.scale(size,size);c.translate(-113,-380)
 const grad=c.createLinearGradient(113+853*edge-145,0,113+853*edge,0)
 grad.addColorStop(0,ink);grad.addColorStop(.43,ink);grad.addColorStop(1,'#20212400')
 c.fillStyle=grad;c.fill(mark,'evenodd');c.restore()
 }
 c.restore()
}
function frame(t){
 const h=t
 gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT);gl.uniform1f(loc('t'),t)
 if(h<2.25)gl.drawArrays(gl.POINTS,0,points.length/12)
 gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array(4))
 c.clearRect(0,0,W,H);c.globalAlpha=1
 {
 const pos=u=>{let m=1-(1-clip(u/.49))**3;return [mix(bx-.39*W,bx,m),by-61*Math.sin(pi*m)*(1-m*.2)]}
 for(let j=25;j>=1;j--){let [x,y]=pos(t-j*.002);draw(x,y,8*(1-j/25),.19*(1-S(t,.23,.42)),1.2)}
 let [x,y]=pos(t),squish=Math.sin(pi*lin(t,.322,.563))
 core(x,y,(17+4*size)*(1-.47*squish)*(1-S(t,.515,.7)),1,1+1.14*squish)
 const p=S(t,.48,1.02)
 if(p>0&&p<1){
 c.save();c.lineWidth=1.4;c.strokeStyle=pink;c.globalAlpha=.48*(1-p)**2;c.beginPath();c.ellipse(bx,by,12+p*pack*.486,4+p*pack*.129,-.16,0,pi*2);c.stroke();c.restore()}
 }
 if(h>1.032&&h<1.826){
 const k=S(h,1.035,1.38),j=S(h,1.365,1.815),theta=-pi/2+2*pi*j
 let x=mix(bx,ix+dia*.5*Math.cos(theta),k),y=mix(by,by+dia*.5*Math.sin(theta),k)-48*Math.sin(k*pi)
 core(x,y,8.5,S(h,1.035,1.2)*(1-S(h,1.605,1.826)))
 }
 lock(h)
 const lines=$('lines'),v=S(t,1.70,2.12)
 lines.style.left=wordX+'px';lines.style.top=(by+dia*.5-(V?37:61))+'px'
 lines.firstElementChild.style.opacity=v*(1-S(t,3.05,3.23))
 lines.querySelector('span').style.transform='translateY('+(1-v)*89+'%)'
 const p=$('pointer')
 {
 const f=S(t,3.05,3.39),x=mix(ix,W*.907,f),y=by-dia*.5*(1-f)-Math.sin(pi*f)*32
 if(f>0){
 c.globalAlpha=1;c.globalCompositeOperation='destination-out'
 const a=mix(left-55,W*1.04,f),m=c.createLinearGradient(a-89,0,a+40,0)
 m.addColorStop(0,'#000');m.addColorStop(1,'#0000');c.fillStyle=m;c.fillRect(0,0,W,H);c.globalCompositeOperation='source-over'}
 const z=clip((f-.23)*1.30)
 stage.style.clipPath='inset(0 0 0 '+100*z+'%)'
 p.style.opacity=S(t,3.05,3.13);p.style.left=x+'px';p.style.top=y+'px';p.style.width=(21+47*Math.sin(pi*f))+'px'
 }
}
window.film={frame,duration:D,ready:Promise.all([Promise.all([icon.decode(),Promise.resolve()]).then(sample),document.fonts.load('400 36px "Noto Sans CJK SC"','赋能产康行业，让门店经营不再困难')])}
