const SIGNAL_TYPES=Object.freeze({impulse:0,step:1,ramp:2,sine:3,cosine:4,exponential:5,square:6});
const MAX_SAMPLES=4096,TWO_PI=Math.PI*2;
function finite(value,label){const n=Number(value);if(!Number.isFinite(n))throw new TypeError(label+" must be a finite number.");return n;}
function createAllocator(memory,heapBase){let cursor=heapBase;return{
 reset(){cursor=heapBase;},
 allocate(bytes){cursor=(cursor+7)&~7;const p=cursor;cursor+=bytes;if(cursor>memory.buffer.byteLength)memory.grow(Math.ceil((cursor-memory.buffer.byteLength)/65536));return p;},
 doubles(pointer,length){return new Float64Array(memory.buffer,pointer,length);}
};}
export async function createDspEngine(wasmUrl){
 const response=await fetch(wasmUrl);if(!response.ok)throw new Error("DSP engine could not be loaded ("+response.status+").");
 const {instance}=await WebAssembly.instantiate(await response.arrayBuffer(),{env:{sin:Math.sin,cos:Math.cos,exp:Math.exp}});
 const wasm=instance.exports,memory=wasm.memory,heapBase=wasm.__heap_base?.value;
 if(!Number.isInteger(heapBase)||heapBase<0||heapBase>=memory.buffer.byteLength)throw new Error("The WebAssembly module does not expose a valid heap boundary.");
 const heap=createAllocator(memory,heapBase);
 function inputPointer(values){const p=heap.allocate(values.length*8);heap.doubles(p,values.length).set(values);return p;}
 function outputPointer(length){return heap.allocate(length*8);}
 function read(pointer,length){return Float64Array.from(heap.doubles(pointer,length));}
 function generate(options){
  const type=options.type,domain=options.domain;if(!(type in SIGNAL_TYPES))throw new TypeError("Choose a supported signal family.");
  if(!["continuous","discrete"].includes(domain))throw new TypeError("Choose a supported signal domain.");
  const start=finite(options.start,"Start"),end=finite(options.end,"End"),step=domain==="discrete"?1:finite(options.step,"Step");
  if((domain==="discrete"&&(!Number.isInteger(start)||!Number.isInteger(end)))||step<=0||end<start||(domain==="continuous"&&end===start))throw new RangeError("The signal interval or step is invalid.");
  const intervals=(end-start)/step;if(domain==="continuous"&&Math.abs(intervals-Math.round(intervals))>1e-8)throw new RangeError("The continuous interval must contain a whole number of time steps.");
  const count=Math.round(intervals)+1;if(count<2||count>MAX_SAMPLES)throw new RangeError("Choose an interval containing between 2 and "+MAX_SAMPLES+" samples.");
  const p={amplitude:finite(options.amplitude??1,"Amplitude"),frequency:finite(options.frequency??1,"Frequency"),phase:finite(options.phase??0,"Phase"),offset:finite(options.offset??0,"Offset"),rate:finite(options.rate??1,"Rate"),origin:finite(options.origin??0,"Origin")};
  if(type==="impulse"&&domain==="discrete"&&!Number.isInteger(p.origin))throw new RangeError("A discrete impulse must be located at an integer sample index.");
  heap.reset();const xp=outputPointer(count),yp=outputPointer(count);let n;
  if(type==="impulse"&&domain==="continuous"){n=1;heap.doubles(xp,1)[0]=p.origin;heap.doubles(yp,1)[0]=p.amplitude;}
  else n=wasm.generate_signal(SIGNAL_TYPES[type],domain==="discrete"?1:0,start,end,step,p.amplitude,p.frequency,p.phase,p.offset,p.rate,p.origin,xp,yp,count);
  if(n<1)throw new Error("The DSP engine rejected the signal parameters.");
  return{type,domain,coordinates:read(xp,n),samples:read(yp,n),sampleRate:domain==="continuous"?1/step:finite(options.sampleRate??100,"Sample rate"),symbolic:type==="impulse"&&domain==="continuous",parameters:p};
 }
 function operate(signal,operation,options={},secondSignal=null){
  if(!signal||!signal.samples?.length)throw new TypeError("Choose a valid input signal.");
  if(secondSignal?.symbolic)throw new TypeError("A symbolic impulse cannot be used as a numerical operand.");
  if(secondSignal&&(signal.domain!==secondSignal.domain||signal.coordinates.length!==secondSignal.coordinates.length||signal.coordinates.some((v,i)=>Math.abs(v-secondSignal.coordinates[i])>1e-9)))throw new RangeError("Binary operations require matching signal domains and sample coordinates.");
  if(signal.symbolic)throw new TypeError("Apply numerical operations to a sampled signal, not a symbolic impulse.");
  const count=signal.samples.length;heap.reset();const xi=inputPointer(signal.coordinates),yi=inputPointer(signal.samples),xo=outputPointer(count),yo=outputPointer(count);let n=count,x;
  switch(operation){
   case"scale":wasm.scale_amplitude(yi,yo,count,finite(options.value,"Scale factor"));x=signal.coordinates;break;
   case"offset":wasm.shift_amplitude(yi,yo,count,finite(options.value,"Amplitude offset"));x=signal.coordinates;break;
   case"add":case"subtract":case"multiply":{if(!secondSignal)throw new TypeError("Choose a second input signal.");const b=inputPointer(secondSignal.samples);wasm.binary_operation(yi,b,yo,count,operation==="add"?0:operation==="subtract"?1:2);x=signal.coordinates;break;}
   case"time-shift":{const amount=finite(options.value,"Time shift");if(signal.domain==="discrete"&&!Number.isInteger(amount))throw new RangeError("Discrete-time shifts must use an integer number of samples.");wasm.shift_time(xi,yi,xo,yo,count,amount);x=read(xo,count);break;}
   case"reverse":wasm.reverse_time(xi,yi,xo,yo,count);x=read(xo,count);break;
   case"lowpass":n=wasm.fir_lowpass(yi,yo,count,finite(options.cutoff,"Cutoff frequency"),finite(signal.sampleRate,"Sample rate"),Number(options.taps));if(n<1)throw new RangeError("Use an odd tap count from 3 to 501 and a cutoff below the Nyquist frequency.");x=signal.coordinates;break;
   default:throw new TypeError("Choose a supported signal operation.");
  }
  return{type:"derived",domain:signal.domain,coordinates:Float64Array.from(x),samples:read(yo,n),sampleRate:signal.sampleRate,symbolic:false,parameters:{operation,...options}};
 }
 function* createSineStream(parameters){
  const sampleRate=finite(parameters.sampleRate,"Sample rate"),batchSize=Number(parameters.batchSize);
  if(!Number.isInteger(batchSize)||batchSize<1||batchSize>4096)throw new RangeError("Batch size must be an integer from 1 to 4096.");
  let sampleIndex=0,phase=finite(parameters.phase??0,"Phase");
  while(true){
   const amplitude=finite(parameters.amplitude,"Amplitude"),frequency=finite(parameters.frequency,"Frequency");
   if(sampleRate<=0||frequency<0||frequency>=sampleRate/2)throw new RangeError("Frequency must be non-negative and below the Nyquist frequency.");
   heap.reset();const out=outputPointer(batchSize),count=wasm.generate_sine_batch(amplitude,frequency,sampleRate,phase,out,batchSize);
   if(count!==batchSize)throw new Error("The WebAssembly signal source rejected this batch.");
   const samples=read(out,count),coordinates=Float64Array.from({length:count},(_,i)=>(sampleIndex+i)/sampleRate);
   const batch={startIndex:sampleIndex,coordinates,samples,sampleRate};sampleIndex+=count;
   phase=(phase+TWO_PI*frequency*count/sampleRate)%TWO_PI;yield batch;
  }
 }
 function* createWaveStream(parameters){
  const sampleRate=finite(parameters.sampleRate,"Sample rate"),batchSize=Number(parameters.batchSize);
  if(!Number.isInteger(batchSize)||batchSize<1||batchSize>4096)throw new RangeError("Batch size must be an integer from 1 to 4096.");
  let sampleIndex=0;
  while(true){
   const amplitude=finite(parameters.amplitude,"Amplitude"),frequency=finite(parameters.frequency,"Frequency"),phase=finite(parameters.phase??0,"Phase"),type=parameters.waveform==="square"?6:3;
   if(sampleRate<=0||frequency<0||frequency>=sampleRate/2)throw new RangeError("Frequency must be non-negative and below the Nyquist frequency.");
   const start=sampleIndex/sampleRate,end=(sampleIndex+batchSize-1)/sampleRate;
   heap.reset();const xp=outputPointer(batchSize),yp=outputPointer(batchSize);
   const count=wasm.generate_signal(type,0,start,end,1/sampleRate,amplitude,frequency,phase,0,1,0,xp,yp,batchSize);
   if(count!==batchSize)throw new Error("The WebAssembly signal source rejected this batch.");
   const samples=read(yp,count),coordinates=read(xp,count),batch={startIndex:sampleIndex,coordinates,samples,sampleRate};
   sampleIndex+=count;yield batch;
  }
 }
 function createSnapshot(coordinates,samples){if(!(coordinates instanceof Float64Array)||!(samples instanceof Float64Array)||coordinates.length!==samples.length||samples.length===0)throw new TypeError("A snapshot requires matching, non-empty coordinate and sample arrays.");return Object.freeze({coordinates:Float64Array.from(coordinates),samples:Float64Array.from(samples)});}
 function scaleBatch(samples,factor){
  heap.reset();const input=inputPointer(samples),output=outputPointer(samples.length);
  wasm.scale_amplitude(input,output,samples.length,finite(factor,"Gain"));return read(output,samples.length);
 }
 return Object.freeze({generate,operate,createSineStream,createWaveStream,createSnapshot,scaleBatch});
}
