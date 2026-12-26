import assert from "node:assert/strict";
import test from "node:test";
import {quantizeSamples,quantizationError,sampleUniformSource} from "../../../static/js/labs/sampling-math.js";

test("quantization maps values to the selected finite amplitude levels",()=>{
 const result=quantizeSamples([-1.5,-1,-.1,0,.1,1,1.5],2,1.5);
 assert.deepEqual([...new Set(result)],[-1.125,-.375,.375,1.125]);
 assert.ok([...result].every(value=>[-1.125,-.375,.375,1.125].includes(value)));
});
test("bit depth controls the number and spacing of quantization levels",()=>{
 const low=quantizeSamples([-.9,-.5,-.1,.1,.5,.9],2,1);
 const high=quantizeSamples([-.9,-.5,-.1,.1,.5,.9],4,1);
 assert.ok(new Set(high).size>=new Set(low).size);
 assert.ok(Math.abs(high[2]-.1)<Math.abs(low[2]-.1));
});
test("quantization error is quantized minus original and checks matching lengths",()=>{
 const error=quantizationError([.2,-.2],[.25,-.25]);
 assert.ok(Math.abs(error[0]-.05)<1e-12);
 assert.ok(Math.abs(error[1]+.05)<1e-12);
 assert.throws(()=>quantizationError([1],[1,2]),/matching lengths/);
});
test("quantization rejects invalid bit depth and full scale",()=>{
 assert.throws(()=>quantizeSamples([0],0),/Bit depth/);
 assert.throws(()=>quantizeSamples([0],2,0),/Full-scale/);
});

test("live source is sampled at uniform instants using interpolation",()=>{
 const source=Array.from({length:2001},(_,index)=>({x:index/2000,y:2*index/2000+1}));
 const sampled=sampleUniformSource(source,15,2000,1);
 assert.equal(sampled.length,16);
 for(const point of sampled){
  assert.ok(Math.abs(point.x*15-Math.round(point.x*15))<1e-12);
  assert.ok(Math.abs(point.y-(2*point.x+1))<1e-12);
 }
});
