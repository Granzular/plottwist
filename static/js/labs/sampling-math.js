export function quantizeSamples(samples,bits,fullScale=1.5){
 const depth=Number(bits),range=Number(fullScale);
 if(!Number.isInteger(depth)||depth<1||depth>16)throw new RangeError("Bit depth must be an integer from 1 to 16.");
 if(!Number.isFinite(range)||range<=0)throw new RangeError("Full-scale amplitude must be positive.");
 const levels=2**depth,step=2*range/levels;
 return Float64Array.from(samples,value=>Math.max(-range+step/2,Math.min(range-step/2,Math.floor((value+range)/step)*step-range+step/2)));
}
export function quantizationError(samples,quantized){
 if(samples.length!==quantized.length)throw new RangeError("Input and quantized sample arrays must have matching lengths.");
 return Float64Array.from(samples,(value,index)=>quantized[index]-value);
}
