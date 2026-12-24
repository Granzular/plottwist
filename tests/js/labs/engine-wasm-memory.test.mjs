import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import test from "node:test";
import {createDspEngine} from "../../../static/js/labs/engine.js";
import {lowpassCoefficients} from "../../../static/js/labs/lowpass-math.js";

const wasmBytes=await readFile(new URL("../../../static/wasm/dsp-engine.wasm",import.meta.url));
async function withEngine(run){
 const originalFetch=globalThis.fetch;
 globalThis.fetch=async()=>new Response(wasmBytes,{status:200});
 try{return await run(await createDspEngine("/dsp-engine.wasm"));}
 finally{globalThis.fetch=originalFetch;}
}
function reference(input,cutoff,taps,sampleRate){
 const coefficients=lowpassCoefficients(cutoff,sampleRate,taps),middle=(taps-1)/2;
 return input.map((_,index)=>{
  let value=0;
  for(let tap=0;tap<taps;tap++){
   const source=index-(tap-middle);
   if(source>=0&&source<input.length)value+=input[source]*coefficients[tap];
  }
  return value;
 });
}
function assertMatchesReference(actual,input,cutoff,taps,sampleRate){
 const expected=reference(input,cutoff,taps,sampleRate);
 assert.equal(actual.length,expected.length);
 for(let index=0;index<actual.length;index++){
  assert.ok(Number.isFinite(actual[index]),`non-finite output at ${index}`);
  assert.ok(Math.abs(actual[index]-expected[index])<1e-9,`unexpected output at ${index}: ${actual[index]} vs ${expected[index]}`);
 }
}

test("WASM exports a heap boundary after its stack reservation",async()=>{
 const {instance}=await WebAssembly.instantiate(wasmBytes,{env:{sin:Math.sin,cos:Math.cos,exp:Math.exp}});
 assert.equal(typeof instance.exports.__heap_base?.value,"number");
 assert.ok(instance.exports.__heap_base.value>=65536);
});

test("FIR output remains correct at the previously colliding buffer sizes",async()=>{
 await withEngine(async engine=>{
  for(const length of [2030,2100,2250]){
   const coordinates=Float64Array.from({length},(_,index)=>index/2000);
   const samples=Float64Array.from(coordinates,t=>Math.sin(2*Math.PI*5*t));
   for(const taps of [31,101,251]){
    const result=engine.operate({type:"sampled",domain:"continuous",coordinates,samples,sampleRate:2000},"lowpass",{cutoff:20,taps});
    assertMatchesReference(Array.from(result.samples),Array.from(samples),20,taps,2000);
   }
  }
 });
});

test("continuous 64-sample stream filtering stays finite and matches the reference",async()=>{
 await withEngine(async engine=>{
  const stream=engine.createWaveStream({waveform:"sine",amplitude:1,frequency:5,phase:0,sampleRate:2000,batchSize:64});
  const source=[];
  let evaluations=0;
  for(let batchIndex=0;batchIndex<60;batchIndex++){
   const batch=stream.next().value;
   for(let index=0;index<batch.samples.length;index++)source.push({x:batch.coordinates[index],y:batch.samples[index]});
   if(source.length>2250)source.splice(0,source.length-2250);
   if(source.length<2250)continue;
   const window=source.slice(-2250),coordinates=Float64Array.from(window,p=>p.x),samples=Float64Array.from(window,p=>p.y);
   const result=engine.operate({type:"sampled",domain:"continuous",coordinates,samples,sampleRate:2000},"lowpass",{cutoff:20,taps:251});
   assertMatchesReference(Array.from(result.samples),Array.from(samples),20,251,2000);
   evaluations++;
  }
  assert.equal(evaluations,36);
 });
});
