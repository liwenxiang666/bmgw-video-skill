// Run the local film kernel without Studio, account, analytics or network connectors.
import {pathToFileURL} from 'node:url'
import { readFileSync } from 'node:fs'
import { filmDiff } from './film-diff.mjs'
const home = process.env.BMGW_HOME + '/studio-video'
process.env.PLAYWRIGHT_BROWSERS_PATH = home + '/browsers'
const lib = pathToFileURL(home).href + '/node_modules/openfilm/plugins/film/lib/'
const [op, folder, out] = process.argv.slice(2)
if (op === 'add') {
  const { addToFilm } = await import(pathToFileURL(home).href + '/node_modules/openfilm/plugins/cut/add.mjs')
  console.log(JSON.stringify(await addToFilm(folder, process.argv.slice(4), { cwd: folder })))
} else if (op === 'diff' || op === 'read') {
  const { readFilmFile } = await import(lib + 'film-doc.mjs')
  const read = (path) => {
    const r = readFilmFile(readFileSync(path + '/film.html', 'utf8'))
    if (r.problems.length) throw Error(JSON.stringify(r.problems))
    return r.value
  }
  console.log(JSON.stringify(op === 'read' ? read(folder) : filmDiff(read(folder), read(out))))
} else if (op === 'look' || op === 'full') {
  const { look } = await import(lib + 'look.mjs')
  const result = await look([folder, ...process.argv.slice(4)], { offline: true, full: op === 'full' })
  console.log(JSON.stringify(result))
  if (!result.ok) process.exitCode = 1
} else if(op==='hardware'){
  const {inspect}=await import('./render-policy.mjs')
  console.log(JSON.stringify(await inspect(home)))
} else if (op === 'render') {
  const { render } = await import(lib + 'render.mjs')
  const {deliver}=await import('./render-policy.mjs')
  console.log(JSON.stringify(await deliver(render,home,folder,out)))
}
