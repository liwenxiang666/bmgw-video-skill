// A single travelling highlight draws the profile, then the lettering catches its light.
const {w:W,h:H,paths,symbol}=setup,V=H>W,pi=Math.PI
const clamp=x=>Math.min(1,Math.max(0,x)),u=(t,a,b)=>clamp((t-a)/(b-a)),ease=x=>x*x*(3-2*x),S=(t,a,b)=>ease(u(t,a,b))
const art=document.getElementById('art'), c=document.getElementById('vector').getContext('2d')
const icon=new Image(),word=new Path2D(paths.join(' '));icon.src=symbol
const span=W*(V?.663:.613),d=span*.226,s=span*.697/853,x=(W-span)/2+d/2,y=H*(V?.5:.5),cx=x+span*.190,sc=d/392
const trace=document.createElementNS('http://www.w3.org/2000/svg','path')
trace.setAttribute('d','M 148 34 C 167 106 294 97 299 203 Q 299 230 287 251 M 146 35 C 121 74 139 96 150 110 C 162 139 161 151 158 163 Q 155 171 166 171 C 188 169 182 195 182 195 Q 199 189 195 202 Q 209 202 216 218 Q 219 232 247 218 C 279 202 266 163 284 163 Q 302 164 300 219')
const L=trace.getTotalLength()
function ray(x,y,r,opacity,col='244,29,119'){
 if(opacity<=0)return
 const g=c.createRadialGradient(x,y,0,x,y,r)
 for(const [k,a] of [[0,.93],[.09,.59],[.32,.21],[1,0]])g.addColorStop(k,'rgba('+col+','+a+')')
 c.fillStyle=g;c.globalAlpha=opacity;c.fillRect(x-r,y-r,2*r,2*r)
}
function frame(t){
 c.clearRect(0,0,W,H)
 let k=S(t,0,.44),draw=S(t,.24,1.12),seal=S(t,.80,1.205),light=S(t,.94,1.74),fade=1-S(t,2.945,3.22)
 art.style.clipPath='circle('+(k*Math.hypot(W,H)*1.02)+'px at 94% 95%)'
 // Long low reflection that settles as the wordmark resolves.
 c.save()
 c.translate(x,y);c.scale(sc,sc);c.translate(-196,-196)
 let ring=2*pi*S(t,.23,1.06),alpha=S(t,.09,.31)*(1-S(t,1.01,1.26))
 c.strokeStyle='#fa3987';c.lineCap='round';c.shadowColor='#fc146b';c.shadowBlur=12
 c.beginPath();c.arc(196,196,190,pi*.33,pi*.33+ring);c.globalAlpha=alpha;c.lineWidth=6;c.stroke()
 let p=trace.getPointAtLength(L*draw)
 c.beginPath()
 for(let n=0;n<=220;n++){let b=trace.getPointAtLength(n/220*L*draw);if(!n||Math.hypot(b.x-pr.x,b.y-pr.y)>25)c.moveTo(b.x,b.y);else c.lineTo(b.x,b.y);var pr=b}
 c.strokeStyle='#ff78af';c.lineWidth=6.1;c.stroke()
 c.shadowBlur=0;ray(p.x,p.y,94,alpha)
 c.globalAlpha=alpha;c.fillStyle='#fff7fd';c.beginPath();c.arc(p.x,p.y,8,0,pi*2);c.fill()
 c.globalAlpha=seal*fade;c.fillStyle="#fff";c.beginPath();c.arc(196,196,195.3,0,pi*2);c.fill();c.drawImage(icon,0,0,392,392)
 c.restore()
 const entry=S(t,.02,.26),flight=1-entry
 ray(x+flight*(W*.94-x),y+flight*(H*.95-y)-220*Math.sin(entry*pi),36+46*flight,1-S(t,.16,.41))
 const edge=-125+light*1190
 c.save();c.translate(cx,y-d/2+span*.012);c.scale(s,s);c.translate(-113,-380)
 const g=c.createLinearGradient(113+edge-190,0,113+edge+35,0)
 g.addColorStop(0,'#fffafb');g.addColorStop(.61,'#fff');g.addColorStop(.79,'#ff8cb6');g.addColorStop(1,'#ff388100')
 c.globalAlpha=fade;c.fillStyle=g;c.fill(word,'evenodd');c.restore()
 c.save();c.translate(cx+s*(edge-54),y+1);c.scale(1.8,.37);ray(0,0,84,.43*Math.sin(pi*light));c.restore()
 let lines=document.getElementById('lines')
 lines.style.left=cx+'px';lines.style.top=y+d*.5-(V?37:61)+'px'
 lines.querySelectorAll('span').forEach((el,i)=>{
 let f=1-(1-u(t,1.53+.13*i,1.99+.13*i))**3
 el.style.transform='translateY('+(100-f*100)+'%)';el.style.opacity=f*(1-S(t,2.94,3.15))})
}
window.film={frame,duration:3.2,ready:Promise.all([icon.decode(),Promise.resolve(),document.fonts.load('400 36px "Noto Sans CJK SC"','赋能产康行业，让门店经营不再困难')])}
