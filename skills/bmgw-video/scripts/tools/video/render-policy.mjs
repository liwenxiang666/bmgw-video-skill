// All probes use a generated pattern. Never send a user clip to a system profiler.
import {mkdtempSync, rmSync, readFileSync} from 'node:fs'
import {availableParallelism, cpus, totalmem, tmpdir} from 'node:os'
import {join} from 'node:path'
import {execFileSync} from 'node:child_process'
import {pathToFileURL} from 'node:url'

export function preferences(env=process.env) {
  const limit=Number(env.STUDIO_FILM_WORKERS || 0)
  if(!Number.isInteger(limit)||limit<0||limit>8) throw Error('STUDIO_FILM_WORKERS 0–8')
  return limit ? {workers:limit} : {}
}
export function automaticWorkers(hardware, cores=availableParallelism(), ram=totalmem(), model=cpus()[0]?.model||'') {
  // Let OpenFilm size the pool dynamically unless CPU rendering is constrained.
  if (cores<3 || ram<6*2**30) return {workers:1}
  if (!hardware && (cores<=4 || ram<12*2**30 || /Xeon.*E5-.*v[34]/i.test(model))) return {workers:2}
  return {}
}
function videoTest(args) {
  const dir=mkdtempSync(join(tmpdir(),'film-quality-'))
  const path=join(dir,'test.mp4')
  const opts={timeout:18000,windowsHide:true,stdio:['ignore','pipe','pipe'],killSignal:'SIGKILL'}
  try {
    const source='testsrc2=size=1280x720:rate=30:duration=1'
    execFileSync('ffmpeg',['-loglevel','error','-f','lavfi','-i',source,'-pix_fmt','yuv420p',...args,path],opts)
    const frames=execFileSync('ffprobe',['-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=nb_read_frames','-of','csv=p=0',path],opts)
    if(Number(frames.toString())!==30) throw Error('frame count')
    execFileSync('ffmpeg',['-v','error','-i',path,'-f','lavfi','-i',source,'-lavfi','ssim=stats_file=score.txt','-f','null','-'],{...opts,cwd:dir})
    const scores=Array.from(readFileSync(join(dir,'score.txt'),'utf8').matchAll(/All:([0-9.]+)/g),x=>Number(x[1]))
    if(scores.length!==30)throw Error('SSIM')
    return scores.reduce((a,b)=>a+b,0)/scores.length
  } finally {rmSync(dir,{recursive:true,force:true})}
}

export async function inspect(home) {
  const enc=await import(pathToFileURL(join(home,'node_modules/openfilm/src/encoders.mjs')))
  const decode=await enc.hardwareDecoding().catch(()=>[])
  const result={decode,hardware:false}
  try {
    const name=await enc.hardwareEncoder('h264',await enc.encoders())
    if(!name)return {...result,reason:'无通过 OpenFilm 测试的硬件编码器'}
    result.candidate=name
    const quality=await enc.holdsQuality(name)?'high':undefined
    result.ssim=videoTest(enc.hardwareOptions(name,4561920,{quality,gop:60}))
    result.reference=videoTest(['-c:v','libx264','-preset','medium','-crf','16'])
    if(result.ssim>=Math.max(.98,result.reference-.003))result.hardware=true
    else result.reason='同源画面质量不达标'
  } catch(e) {result.reason='硬件试编码失败，使用软件编码'}
  return result
}

export async function deliver(render,home,folder,out) {
  const start=Date.now()
  const probe=await inspect(home)
  const settings=preferences().workers ? preferences() : automaticWorkers(probe.hardware)
  const report={probe,encoders:[],workers:settings.workers||'auto'}
  const options={out,fps:Number(process.env.STUDIO_FILM_FPS||25),offline:true,...settings,
    onWorkerLimit: n=>{report.workers=n},
    hardware:probe.hardware,
    onEncoder: name=>report.encoders.push(name),
    onChunkRoute: info=>{ if(info?.state==='reused')report.reused=(report.reused||0)+1 }
  }
  try {await render([folder],options)}
  catch(err) {
    if(!probe.hardware && !/out of memory|allocat|ENOMEM|memory limit|gpu process|encoder stall|ffmpeg ran out/i.test(String(err))) throw err
    report.fallback='硬件或资源异常，单进程软件重试'
    report.workers=1
    await render([folder],{...options,workers:1,hardware:false})
  }
  report.seconds=(Date.now()-start)/1000
  return report
}
