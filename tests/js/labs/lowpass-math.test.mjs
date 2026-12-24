import assert from "node:assert/strict";
import test from "node:test";
import {frequencyResponse,lowpassCoefficients,visibleWindowBounds} from "../../../static/js/labs/lowpass-math.js";

test("FIR coefficients are symmetric and normalized",()=>{
 const coefficients=lowpassCoefficients(20,2000,51);
 assert.equal(coefficients.length,51);
 assert.ok(Math.abs(coefficients.reduce((sum,value)=>sum+value,0)-1)<1e-12);
 for(let index=0;index<coefficients.length;index++)assert.ok(Math.abs(coefficients[index]-coefficients[coefficients.length-1-index])<1e-12);
});
test("FIR frequency response passes DC and attenuates frequencies above cutoff",()=>{
 const coefficients=lowpassCoefficients(40,2000,101),response=frequencyResponse(coefficients,2000,1000);
 assert.ok(Math.abs(response[0].y)<1e-8);
 const passband=response.find(point=>point.x===10),stopband=response.find(point=>point.x===200);
 assert.ok(passband.y>-1);
 assert.ok(stopband.y<-35);
});
test("FIR configuration rejects invalid cutoff and tap counts",()=>{
 assert.throws(()=>lowpassCoefficients(1000,2000,51),/Nyquist/);
 assert.throws(()=>lowpassCoefficients(20,2000,50),/odd integer/);
});
test("rolling window exposes only samples with complete left and right FIR context",()=>{
 assert.equal(visibleWindowBounds(2099,2000,101),null);
 assert.deepEqual(visibleWindowBounds(2100,2000,101),{start:50,end:2050,context:50});
});
