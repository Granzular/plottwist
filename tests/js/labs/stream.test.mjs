import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";
import { createDspEngine } from "../../../static/js/labs/engine.js";
const bytes=await readFile(new URL("../../../static/wasm/dsp-engine.wasm",import.meta.url));
const originalFetch=globalThis.fetch;globalThis.fetch=async()=>new Response(bytes);
const engine=await createDspEngine("local-test-wasm");globalThis.fetch=originalFetch;
test("continuous sine source yields sequential sample batches",()=>{
 const source=engine.createSineStream({amplitude:1,frequency:2,phase:0,sampleRate:16,batchSize:4});
 const a=source.next().value,b=source.next().value;
 assert.equal(a.startIndex,0);assert.equal(b.startIndex,4);
 assert.deepEqual([...a.coordinates],[0,1/16,2/16,3/16]);
 assert.deepEqual([...b.coordinates],[4/16,5/16,6/16,7/16]);
 assert.ok(Math.abs(a.samples[1]-Math.sin(Math.PI/4))<1e-12);
 assert.ok(Math.abs(b.samples[0])<1e-12);
});
test("frequency updates preserve phase and sample position between batches",()=>{
 const parameters={amplitude:1,frequency:1,phase:0,sampleRate:32,batchSize:8};
 const source=engine.createSineStream(parameters),a=source.next().value;
 parameters.frequency=2;const b=source.next().value;
 assert.equal(b.startIndex,8);assert.ok(Math.abs(b.samples[0]-a.samples[7])<0.1);
});
test("gain processing transforms a batch without mutating source samples",()=>{
 const input=Float64Array.from([1,-1,.5,-.5]),output=engine.scaleBatch(input,.25);
 assert.deepEqual([...input],[1,-1,.5,-.5]);assert.deepEqual([...output],[.25,-.25,.125,-.125]);
});
