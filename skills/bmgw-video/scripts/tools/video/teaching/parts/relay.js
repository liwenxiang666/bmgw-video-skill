(()=>{
const mobile=window.mode==='mobile', accent='#da075c'
const {title,hint,size,label}=window.handoff[window.mode]
const icon=mobile?'<rect x="10" y="3" width="24" height="38" rx="5"/><path d="M19 35h6"/>':'<rect x="2" y="7" width="40" height="27" rx="4"/><path d="M14 41h16M22 34v6M12 22h6l3-7 5 12 3-5h4"/>'
document.body.insertAdjacentHTML('afterbegin',`<style>
#scene{position:absolute;inset:0;overflow:hidden;background:#fff;color:#18181c;font-family:"Noto Sans CJK SC",sans-serif} .glass{background:#07070b!important}
#head{position:absolute;top:196px;width:100%;text-align:center;z-index:2}
#target{display:flex;align-items:center;justify-content:center;gap:14px;font-size:43px;font-weight:600;color:${accent};letter-spacing:3px}
#headline{white-space:nowrap;font-size:${size}px;line-height:1.26;font-weight:700;letter-spacing:-2px;margin:28px auto 24px}
#hint{font-size:50px;color:#54545d;font-weight:400}
#space{position:absolute;inset:0;perspective:2400px}
#halo{position:absolute;left:540px;top:1160px;width:0;height:0}
#halo i{position:absolute;border-radius:50%;border:2px solid #ea146922;transform:translate(-50%,-50%)}
#halo:before{content:"";position:absolute;width:1320px;height:1320px;left:-660px;top:-660px;background:radial-gradient(closest-side,#ffdfea 15%,#fef3f7 60%,#fff0 100%)}
.unit{position:absolute;transform-origin:center;box-shadow:0 55px 80px -35px #40142655,0 9px 17px -9px #24182e55}
.glass{position:absolute;overflow:hidden;background:white}
.glass img{position:absolute;width:1080px;height:1920px;transform-origin:top left}
#mask{position:absolute;inset:0;pointer-events:none;background:linear-gradient(115deg,#ffffff30,transparent 30%,transparent 72%,#ffffff16)}
#lens{position:absolute;left:50%;transform:translateX(-50%);top:24px;width:126px;height:32px;border-radius:40px;background:#09090a}
#lens:after{content:"";position:absolute;right:12px;top:8px;width:15px;height:15px;border-radius:50%;background:radial-gradient(#37304b,#0a1421)}
#scanbox{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:318px;height:318px}
#scanbox svg{filter:drop-shadow(0 1px 4px #44224455)}
#beam{position:absolute;width:100%;height:4px;background:linear-gradient(90deg,transparent,#f51d78 14%,#ff77ac 50%,#f51d78 86%,transparent);box-shadow:0 0 22px #ff1078}
#beam:before{content:"";position:absolute;bottom:100%;width:100%;height:60px;background:linear-gradient(#f72a7300,#ff388927)}
</style><div id="scene"><div id="halo"><i></i><i></i><i></i></div>
<div id="head"><div id="target"><svg width="49" height="49" viewBox="0 0 44 44" fill="none" stroke="currentColor" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round">${icon}</svg>${label}</div>
<div id="headline">${title}</div><div id="hint">${hint}</div></div>
<div id="space">
<div class="unit" id="phone"><div class="glass"><img src="assets/${mobile?'code':'list'}.png"><img id="store" style="height:2400px" src="assets/store.png"><div id="mask"></div><div id="scanbox"><svg viewBox="0 0 320 320" fill="none" stroke="white" stroke-width="8" stroke-linecap="round"><path d="M6 54V20Q6 6 20 6H54M266 6H300Q314 6 314 20V54M314 266V300Q314 314 300 314H266M54 314H20Q6 314 6 300V266"/></svg><div id="beam"></div></div></div><div id="lens"></div></div>
<div class="unit" id="monitor"><div class="glass"><img src="assets/panel.png"></div></div>
</div></div>`)
const get=id=>document.getElementById(id),sat=x=>Math.max(0,Math.min(1,x)),sm=x=>sat(x)**2*(3-2*sat(x)),lerp=(a,b,f)=>a+(b-a)*f
function unit(id,u,x,y,w,h,dx,dy,s,r,ry,rz){
 const e=get(id),g=e.firstElementChild,img=g.firstElementChild,ph=id==='phone'
 const width=lerp(1080,w,u),height=lerp(1920,h,u),pad=(ph?20:9)*u
 Object.assign(e.style,{left:(x-width/2)+'px',top:(y-height/2)+'px',width:width+'px',height:height+'px',background:ph?'linear-gradient(109deg,#676472,#ddd 9%,#373740 28%,#efeef3 60%,#50505a 87%,#a7a6af)':'linear-gradient(110deg,#fc86a7,#de1855 65%,#971342)',borderRadius:r*u+'px',transform:'rotateY('+ry+'deg) rotateZ('+rz+'deg)'})
 Object.assign(g.style,{inset:(ph?6:0)*u+'px',border:((ph?14:9)*u)+'px solid '+(ph?'#0c0b0f':'#e82c63'),borderRadius:(r-(ph?6:0))*u+'px'})
 img.style.transform='translate('+((dx)*u)+'px,'+dy*u+'px) scale('+lerp(1,s,u)+')'
}
window.film={duration:2.4,ready:Promise.all([document.fonts.ready,document.fonts.load('500 43px "Noto Sans CJK SC"','扫码'),document.fonts.load('600 43px "Noto Sans CJK SC"','仪器端手机端'),document.fonts.load('700 36px "Noto Sans CJK SC"','开机扫码绑定增次启动停止'),...Array.from(document.images,e=>e.decode()),document.fonts.load('700 '+size+'px "Noto Sans CJK SC"',title),document.fonts.load('400 50px "Noto Sans CJK SC"',hint)]),frame(t){

 const f=(a,b)=>sm((t-a)/(b-a)),start=f(0,.46),leave=f(1.86,2.36),settle=f(.38,1.94),u=start*(1-leave)
 ;['target','headline','hint'].forEach((name,i)=>{
 const a=f(.24+i*.06,.45+i*.078),b=f(1.86-i*.025,2.04-i*.04)
 Object.assign(get(name).style,{opacity:a*(1-b),transform:'translateY('+(37*(1-a)-26*b)+'px)'})})
 const h=get('halo');h.style.opacity=u
 Array.from(h.children).forEach((e,i)=>{let d=645+i*156+116*f(.25+i*.13,1.8+i*.18);e.style.width=e.style.height=d+'px';e.style.opacity=1-.22*i})
 const p=get('phone'),m=get('monitor'),store=get('store')
 store.style.display=mobile&&t>1.025?'block':'none'
 const fold=f(0,.36),slide=f(.18,.62),k=f(.19,.73)*(1-leave)
 if(mobile){
 m.style.display='none'
 unit('phone',u,540+49*Math.sin(Math.PI*start),960+u*(212-12*settle),532,1080,-150,-174,.88,84,19*Math.sin(Math.PI*start)-3*u*(1-settle),3*Math.sin(Math.PI*start))
 const reveal=1-(1-sat((t-1.025)/.31))**3
 // Native 1080 x 2400 screenshot; top inset matches the original store shot.
 const zoom=lerp(492/1080,1,leave)
 store.style.transform='translateY('+(52*leave+1040*(1-reveal))+'px) scale('+zoom+')'
 store.style.borderRadius=(42*(1-reveal))+'px';store.style.boxShadow=reveal>0&&reveal<1?'0 -14px 48px #190b2e22':'none'
 p.querySelector('img').style.opacity=t<1.34?'1':'0'
 }else{
 p.style.display=slide>=1?'none':'block'
 unit('phone',fold,540-1060*slide,960+200*fold,526,1046,-172,0,.77,84,-18*slide,-8*slide)
 m.style.display=t<.19?'none':'block'
 const a=f(.19,.73)
 unit('monitor',1-leave,540+1140*(1-a),960+(1-leave)*(182-12*settle),922,998,-23,-243,.88,76,22*(1-a),-5*(1-a))
 }
 get('head').style.zIndex='0'
 get('lens').style.opacity=mobile?u:fold
 get('mask').style.opacity=mobile?u*(1-f(1,1.28)):fold
 get('scanbox').style.opacity=mobile?f(.35,.52)*(1-f(.98,1.10)):0
 get('beam').style.top=(14+285*f(.55,1.05))+'px'
 get('beam').style.opacity=f(.49,.62)*(1-f(.99,1.08))
}}
})()
