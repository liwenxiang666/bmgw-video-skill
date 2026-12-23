import assert from 'node:assert/strict'
import {automaticWorkers,preferences} from '../skills/bmgw-video/scripts/tools/video/render-policy.mjs'
assert.deepEqual(preferences({}),{})
assert.deepEqual(preferences({STUDIO_FILM_WORKERS:'4'}),{workers:4})
assert.throws(()=>preferences({STUDIO_FILM_WORKERS:'-1'}))
assert.deepEqual(automaticWorkers(false,2,8*2**30,''),{workers:1})
assert.deepEqual(automaticWorkers(false,24,32*2**30,'Xeon CPU E5-2600 v3'),{workers:2})
assert.deepEqual(automaticWorkers(true,12,32*2**30,'Apple M4'),{})
