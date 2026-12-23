// All cues use the unbroken lesson clock. A tap points to a control, an underline only marks information.
const pointer=document.createElement('div')
pointer.style.cssText='position:absolute;inset:0;pointer-events:none;overflow:hidden'
const railHeight=info.h===1920?84:64
pointer.style.clipPath='inset(0 0 '+railHeight+'px)'
pointer.innerHTML=`<svg viewBox="0 0 1080 1920" width="1080" height="1920">
<defs>
 <linearGradient id="glove" x2=".3" y2="1"><stop stop-color="#fff"/><stop offset=".7" stop-color="#fff"/><stop offset="1" stop-color="#eeeafa"/></linearGradient>
 <filter id="shadow" x="-50%" y="-50%" width="220%" height="240%"><feDropShadow dx="0" dy="6" stdDeviation="5" flood-color="#24093d" flood-opacity=".21"/></filter>
</defs>
<g id="touchMotion">
<g id="rings" fill="none"><circle r="48" stroke="#fff" stroke-width="10"/><circle r="48" stroke="#eb166e" stroke-width="6"/></g>
<g id="hand" stroke="#272333" stroke-linecap="round" stroke-linejoin="round" stroke-width="5.5" fill="url(#glove)" filter="url(#shadow)">
<path d="M-12 70V10C-12 -5 12 -5 12 10V48C12 34 35 35 35 49V54C35 41 56 42 56 57V63C57 50 76 51 76 67V88Q76 103 62 123H5Q2 115 -7 108L-40 79C-54 66 -39 49 -26 59L-12 70Z"/>
<path fill="none" d="M12 44V60M35 50V65M56 59V71"/>
<rect x="1" y="118" width="66" height="22" rx="8" fill="#eb1468"/><circle cx="52" cy="129" r="3.7" fill="white" stroke="none"/>
</g></g>
<g id="checkline" stroke-linecap="round"><path id="strokeWhite" stroke="#fff" stroke-width="11"/><path id="strokePink" stroke="#ea1268" stroke-width="6"/></g></svg>`
pointer.querySelector('svg').setAttribute('viewBox','0 0 '+info.w+' '+info.h)
pointer.querySelector('svg').setAttribute('width',info.w)
pointer.querySelector('svg').setAttribute('height',info.h)
document.body.appendChild(pointer)
// Hold the fingertip on the free side of each target so text is visible.
const taps=info.taps
const marks=info.lines.map(([stop,move,x,y,end])=>[Math.ceil(stop*30)/30+5/30,move-.06,x,y,end])
function guide(t){
 const tap=taps.find(([at])=>t>=at-.56&&t<at+.21)
 const motion=q('#touchMotion'),hand=q('#hand'),wave=q('#rings')
 motion.style.display=tap?'block':'none'
 if(tap){
  const [at,x,y]=tap,d=t-at
  const f=(a,b)=>smooth((d-a)/(b-a)),approach=1-f(-.56,-.15),lift=f(.025,.195),press=f(-.13,0)*(1-lift)
  motion.setAttribute('transform','translate('+x+' '+y+')')
  const fit=Math.max(.42,Math.min(1,(info.h-railHeight-7-y)/178,(info.w-2-x)/140))
  const dx=approach*64+lift*35+8*(1-press),dy=approach*55+lift*30+15*(1-press)
  hand.setAttribute('transform','translate('+(dx*fit)+' '+(dy*fit)+') rotate(-25) scale('+(fit*(1-.13*press))+' '+(fit*(1-.16*press))+')')
  hand.style.opacity=f(-.56,-.39)*(1-f(.045,.19))
  wave.setAttribute('transform','scale('+(.24+f(-.05,.205)*1.05)+')')
  wave.style.opacity=f(-.05,0)*(1-f(.04,.195))
 }
 const mark=marks.find(([a,b])=>t>=a&&t<b)
 const g=q('#checkline')
 g.style.display=mark?'block':'none'
 if(mark){
  const [a,b,x,y,end]=mark
  g.style.opacity=smooth((t-a)/.12)*smooth((b-t)/.18)
  const length=(end-x)*smooth((t-a)/.32)
  for(const e of g.children)e.setAttribute('d','M'+x+' '+y+'h'+length)
 }
}
