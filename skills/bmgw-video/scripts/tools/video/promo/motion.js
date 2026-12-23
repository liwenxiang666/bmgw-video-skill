// Original Film helpers. All inputs are local seconds, normalized progress or CSS pixels.
// No timers, network I/O, implicit playback or accumulated transform state.
export const ease = (t,start=0,end=1) => {
  if (!(end>start)) throw Error('镜头时间应递增')
  const p=Math.min(1,Math.max(0,(t-start)/(end-start)))
  return p*p*(3-2*p)
}
const mix=(a,b,p)=>a+(b-a)*p
export function reveal(light,p,color='#ff2375') {
  Object.assign(light.style,{background:'linear-gradient(100deg,transparent,'+color+',#fff,transparent)',
    transform:'translateX('+mix(-100,100,p)+'%)',opacity:Math.sin(Math.PI*p)})
}
export function orbit(camera,target,p,{from=-0.45,to=0.32,height=1,radius=4}={}) {
  const a=mix(from,to,p)
  camera.position.set(target.x+radius*Math.sin(a),target.y+height,target.z+radius*Math.cos(a))
  camera.lookAt(target)
}
export function match(element,from,to,p) {
  // Both rectangles are measured in stage coordinates before animation.
  const box={}
  for (const key of ['left','top','width','height','borderRadius'])
    box[key]=mix(from[key]??0,to[key]??0,p)+'px'
  Object.assign(element.style,box)
}
export function layers(elements,t,start,duration,{delay=.12,depth=140,gap=45}={}) {
  elements.forEach((el,i)=>{
    const p=ease(t,start+i*delay,start+i*delay+duration)
    el.style.transform='translate3d(0,'+(i-(elements.length-1)/2)*gap*p+'px,'+depth*p+'px)'
  })
}
export function focus(el,p,active=true) {
  el.style.filter=active?'none':'blur('+p*4+'px) brightness('+(1-.25*p)+')'
  el.style.transform='scale('+(1+(active ? .08 : -.02)*p)+')'
}
export function input(el,frames,t) {
  // One prepared result for each prefix, including the blank state.
  const state=frames.filter(x=>t>=x.at).at(-1)??frames[0]
  el.textContent=state.value
  frames.forEach(x=>{x.result.style.visibility=x===state?'visible':'hidden'})
}
export function counter(el,p,a,b,format=Math.round) {el.textContent=String(format(mix(a,b,p)))}
export function route(path,nodes,p) {
  path.setAttribute('pathLength','1')
  path.style.strokeDasharray='1'
  path.style.strokeDashoffset=1-p
  for (const {el,at} of nodes) el.style.opacity=p>=at?1:.18
}
export function type(el,p) {
  el.style.clipPath='inset(0 0 '+(100-100*p)+'% 0)'
  el.style.letterSpacing=(1-p)*.09+'em'
  el.style.transform='translateY('+(1-p)*.35+'em)'
}
export function push(el,p,scale=1.3) {el.style.transform='scale('+mix(1,scale,p)+')'}
export function stack(cards,p,spacing=90) {
  cards.forEach((el,i)=>{
    const k=i-(cards.length-1)/2
    el.style.transform='translate3d('+k*p*spacing+'px,'+Math.abs(k)*p*12+'px,'+(-Math.abs(k)*p*64)+'px) rotate('+k*6*p+'deg)'
  })
}
// Timeline time for an independent audio clip at a local motion cue.
export function hit(at,local,inPoint=0,speed=1) {return at+(local-inPoint)/speed}
