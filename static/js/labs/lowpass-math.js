const TWO_PI=Math.PI*2;
export function lowpassCoefficients(cutoff,sampleRate,taps){
 const fc=Number(cutoff),fs=Number(sampleRate),count=Number(taps);
 if(!Number.isFinite(fc)||!Number.isFinite(fs)||fs<=0||fc<=0||fc>=fs/2)throw new RangeError("Cutoff must be positive and below the Nyquist frequency.");
 if(!Number.isInteger(count)||count<3||count>501||count%2===0)throw new RangeError("Tap count must be an odd integer from 3 to 501.");
 const middle=(count-1)/2,coefficients=new Float64Array(count);let sum=0;
 for(let i=0;i<count;i++){
  const n=i-middle,ideal=n===0?2*fc/fs:Math.sin(TWO_PI*fc*n/fs)/(Math.PI*n);
  const window=.54-.46*Math.cos(TWO_PI*i/(count-1));
  coefficients[i]=ideal*window;sum+=coefficients[i];
 }
 for(let i=0;i<count;i++)coefficients[i]/=sum;
 return coefficients;
}
export function frequencyResponse(coefficients,sampleRate,points=256){
 if(!(coefficients instanceof Float64Array)||coefficients.length<3||!Number.isFinite(sampleRate)||sampleRate<=0||!Number.isInteger(points)||points<2)throw new TypeError("A valid FIR coefficient array, sample rate and response resolution are required.");
 const response=[];
 for(let index=0;index<=points;index++){
  const frequency=index/points*sampleRate/2,omega=TWO_PI*frequency/sampleRate;
  let real=0,imaginary=0;
  for(let tap=0;tap<coefficients.length;tap++){real+=coefficients[tap]*Math.cos(omega*tap);imaginary-=coefficients[tap]*Math.sin(omega*tap);}
  response.push({x:frequency,y:20*Math.log10(Math.max(1e-8,Math.hypot(real,imaginary)))});
 }
 return response;
}
export function visibleWindowBounds(length,windowSamples,taps){
 const count=Number(taps),window=Number(windowSamples);
 if(!Number.isInteger(count)||count<3||count%2===0||!Number.isInteger(window)||window<1)throw new RangeError("A valid odd tap count and positive window size are required.");
 const context=(count-1)/2;
 if(length<window+context*2)return null;
 return{start:context,end:context+window,context};
}
