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

export function sampleUniformSource(source,rate,sourceRate=2000,windowSeconds=1){
 const samplingRate=Number(rate),inputRate=Number(sourceRate),window=Number(windowSeconds);
 if(!Array.isArray(source)||source.length<2||!source.every(point=>Number.isFinite(point.x)&&Number.isFinite(point.y)))throw new TypeError("A source requires at least two finite time-amplitude points.");
 if(!Number.isFinite(samplingRate)||samplingRate<=0||!Number.isFinite(inputRate)||inputRate<=0||!Number.isFinite(window)||window<=0)throw new RangeError("Sampling rates and window duration must be positive finite numbers.");
 for(let index=1;index<source.length;index++)if(source[index].x<=source[index-1].x)throw new RangeError("Source coordinates must be strictly increasing.");
 const firstTime=Math.max(source[0].x,source[source.length-1].x-window),lastTime=source[source.length-1].x;
 const firstSample=Math.ceil((firstTime-1e-10)*samplingRate),lastSample=Math.floor((lastTime+1e-10)*samplingRate),sampled=[];
 for(let index=firstSample;index<=lastSample;index++){
  const time=index/samplingRate,position=(time-source[0].x)*inputRate;
  if(position< -1e-8||position>(source.length-1)+1e-8)continue;
  const left=Math.max(0,Math.min(source.length-1,Math.floor(position))),right=Math.min(source.length-1,left+1),fraction=Math.max(0,Math.min(1,position-left));
  sampled.push({x:time,y:source[left].y+(source[right].y-source[left].y)*fraction});
 }
 return sampled;
}
