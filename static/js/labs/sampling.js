import {createDspEngine} from "./engine.js";
import {quantizeSamples,quantizationError} from "./sampling-math.js";

const SAMPLE_RATE=2000,BATCH_SIZE=64,BATCH_INTERVAL=BATCH_SIZE/SAMPLE_RATE*1000,WINDOW_SAMPLES=SAMPLE_RATE,WINDOW_SECONDS=1,FULL_SCALE=1.5;
const root=document.querySelector("[data-sampling-workspace]");
if(root)initialise(root);

async function initialise(root){
 const $=selector=>root.querySelector(selector);
 const fields={amplitude:$("#sampling-amplitude"),frequency:$("#sampling-frequency"),rate:$("#sampling-rate"),bits:$("#sampling-bits")};
 const output={amplitude:$("#sampling-amplitude-value"),frequency:$("#sampling-frequency-value"),rate:$("#sampling-rate-value"),bits:$("#sampling-bits-value")};
 const charts={analog:$("#sampling-analog"),sampled:$("#sampling-sampled"),quantized:$("#sampling-quantized"),error:$("#sampling-error-chart")};
 const status=$("#sampling-status"),runButton=$("#sampling-run-toggle"),freezeButton=$("#sampling-freeze-toggle");
 const style=getComputedStyle(root),accent=style.getPropertyValue("--color-accent").trim()||"#36724d",secondary=style.getPropertyValue("--labs-processed").trim()||"#b36a36",muted=style.getPropertyValue("--color-muted").trim()||"#657066",rule=style.getPropertyValue("--color-rule").trim()||"#dce1da";
 const NS="http://www.w3.org/2000/svg";
 const parameters={amplitude:Number(fields.amplitude.value),frequency:Number(fields.frequency.value),phase:0,sampleRate:SAMPLE_RATE,batchSize:BATCH_SIZE};
 const state={engine:null,stream:null,running:false,frozen:false,snapshot:null,timer:null,nextDeadline:0,produced:0,source:[],lastView:null};
 const format=value=>Number(value).toFixed(3);
 function node(tag,attrs={},parent){const element=document.createElementNS(NS,tag);for(const [key,value] of Object.entries(attrs))element.setAttribute(key,String(value));if(parent)parent.append(element);return element;}
 function setStatus(message,kind=""){status.textContent=message;status.dataset.state=kind;}
 function setToggle(button,active,activeLabel,idleLabel){button.setAttribute("aria-pressed",String(active));button.textContent=active?activeLabel:idleLabel;}
 function draw(svg,series,{kind="line",min=-3,max=3,color=accent,levels=[]}={}){
  const width=Math.max(320,svg.clientWidth||640),height=250,left=48,right=14,top=12,bottom=32,plotW=width-left-right,plotH=height-top-bottom;
  svg.setAttribute("viewBox",`0 0 ${width} ${height}`);svg.replaceChildren();
  const end=series.length?series[series.length-1].x:WINDOW_SECONDS,start=Math.max(0,end-WINDOW_SECONDS),span=Math.max(WINDOW_SECONDS,end-start);
  const X=time=>left+Math.max(0,Math.min(1,(time-start)/span))*plotW,Y=value=>top+(max-value)/(max-min)*plotH;
  for(let i=0;i<=4;i++){const value=min+(max-min)*i/4,y=Y(value);node("line",{x1:left,y1:y,x2:width-right,y2:y,stroke:rule,"stroke-width":1},svg);const label=node("text",{x:left-8,y:y+4,"text-anchor":"end",fill:muted,"font-size":10},svg);label.textContent=value.toFixed(1);}
  for(let i=0;i<=4;i++){const t=i/4,x=left+t*plotW;node("line",{x1:x,y1:top,x2:x,y2:height-bottom,stroke:rule,"stroke-width":1,opacity:.65},svg);const label=node("text",{x,y:height-10,"text-anchor":"middle",fill:muted,"font-size":10},svg);label.textContent=t.toFixed(2);}
  node("line",{x1:left,y1:Y(0),x2:width-right,y2:Y(0),stroke:muted,"stroke-width":1.2},svg);
  for(const level of levels)node("line",{x1:left,y1:Y(level),x2:width-right,y2:Y(level),stroke:secondary,"stroke-width":1,"stroke-dasharray":"4 4",opacity:.65},svg);
  if(kind==="stem"){
   for(const point of series){node("line",{x1:X(point.x),y1:Y(0),x2:X(point.x),y2:Y(point.y),stroke:color,"stroke-width":1.5},svg);node("circle",{cx:X(point.x),cy:Y(point.y),r:3.2,fill:color},svg);}
  }else{
   let path="";for(let i=0;i<series.length;i++){const point=series[i];path+=(i===0?"M":"L")+X(point.x).toFixed(2)+" "+Y(point.y).toFixed(2)+" ";}
   node("path",{d:path,fill:"none",stroke:color,"stroke-width":2.2,"stroke-linejoin":"round","stroke-linecap":"round"},svg);
  }
  const xLabel=node("text",{x:width-right,y:height-1,"text-anchor":"end",fill:muted,"font-size":9},svg);xLabel.textContent="Time (s)";
 }
 function derive(source){
  if(!source.length)return null;
  const rate=Number(fields.rate.value),bits=Number(fields.bits.value),frequency=parameters.frequency;
  const firstTime=Math.max(0,source[source.length-1].x-WINDOW_SECONDS),lastTime=source[source.length-1].x;
  const firstSample=Math.ceil((firstTime-1e-10)*rate),lastSample=Math.floor((lastTime+1e-10)*rate),sampled=[];
  const sourceStartIndex=Math.round(source[0].x*SAMPLE_RATE);
  for(let index=firstSample;index<=lastSample;index++){
   const sourceIndex=Math.round(index*SAMPLE_RATE/rate)-sourceStartIndex;
   if(sourceIndex>=0&&sourceIndex<source.length){const point=source[sourceIndex];sampled.push({x:index/rate,y:point.y});}
  }
  const quantizedValues=quantizeSamples(sampled.map(point=>point.y),bits,FULL_SCALE);
  const quantized=sampled.map((point,index)=>({...point,y:quantizedValues[index]}));
  const errors=quantizationError(sampled.map(point=>point.y),quantizedValues);
  const errorSeries=sampled.map((point,index)=>({x:point.x,y:errors[index]}));
  const levelsCount=2**bits,step=2*FULL_SCALE/levelsCount,maxError=errors.length?Math.max(...Array.from(errors,Math.abs)):0,nyquist=rate/2,alias=frequency>=nyquist;
  return{source,sampled,quantized,errorSeries,levelsCount,step,maxError,nyquist,alias,bits,rate};
 }
 function render(source){
  const view=derive(source);state.lastView=view;if(!view)return;
  const visibleSource=source.filter(point=>point.x>=Math.max(0,source[source.length-1].x-WINDOW_SECONDS));
  const min=-3,max=3;
  $("#sampling-count").textContent=view.sampled.length.toLocaleString();
  $("#sampling-levels").textContent=view.levelsCount.toLocaleString();
  $("#sampling-error").textContent=view.maxError.toFixed(3);
  output.amplitude.textContent=format(parameters.amplitude);output.frequency.textContent=format(parameters.frequency)+" Hz";output.rate.textContent=view.rate+" Hz";output.bits.textContent=view.bits+" bits";
  $("#sampling-nyquist").textContent=`Nyquist frequency: ${view.nyquist} Hz. ${view.alias?"The source is at or above Nyquist; aliasing is expected.":"The source is below Nyquist."}`;
  $("#sampling-nyquist").dataset.state=view.alias?"warning":"";
  $("#sampling-resolution-label").textContent=view.levelsCount+" levels";
  const overload=visibleSource.some(point=>Math.abs(point.y)>FULL_SCALE);
  $("#sampling-observation").textContent=view.alias?"The sampling rate is too low for this source frequency. The sampled points cannot uniquely represent the original waveform.":overload?"The source exceeds the quantizer's ±1.5 full-scale range. Values outside that range are saturated.":`The signal is sampled at ${view.rate} Hz and quantized to ${view.levelsCount} levels. Maximum observed quantization error: ${view.maxError.toFixed(3)}.`;
  draw(charts.analog,visibleSource,{min,max,color:accent});
  draw(charts.sampled,view.sampled,{kind:"stem",min,max,color:accent});
  draw(charts.quantized,view.quantized,{kind:"stem",min,max,color:secondary,levels:Array.from({length:view.levelsCount},(_,index)=>-FULL_SCALE+view.step*(index+.5))});
  draw(charts.error,view.errorSeries,{kind:"stem",min:-Math.max(.2,view.step),max:Math.max(.2,view.step),color:secondary});
  setStatus(view.alias?"Stream running · undersampling detected":state.frozen?"Snapshot frozen · experiment controls remain active":"Stream running · signal pipeline updated",view.alias?"warning":"success");
 }
 function tick(){
  if(!state.running||!state.stream||!state.engine)return;
  try{
   const next=state.stream.next();if(next.done)throw new Error("The signal source stopped unexpectedly.");
   const batch=next.value;
   for(let index=0;index<batch.samples.length;index++)state.source.push({x:batch.coordinates[index],y:batch.samples[index]});
   if(state.source.length>WINDOW_SAMPLES)state.source.splice(0,state.source.length-WINDOW_SAMPLES);
   state.produced+=batch.samples.length;
   if(!state.frozen)render(state.source);
   else if(state.snapshot)render(state.snapshot);
   state.nextDeadline=Math.max(state.nextDeadline+BATCH_INTERVAL,performance.now());
   state.timer=setTimeout(tick,Math.max(0,state.nextDeadline-performance.now()));
  }catch(error){stop();setStatus(error.message,"error");}
 }
 function start(){
  if(state.running||!state.engine)return;
  if(!state.stream)state.stream=state.engine.createSineStream(parameters);
  state.running=true;state.nextDeadline=performance.now();setToggle(runButton,true,"Stop stream","Start stream");setStatus("Stream running.","success");tick();
 }
 function stop(){
  state.running=false;if(state.timer!==null)clearTimeout(state.timer);state.timer=null;
  setToggle(runButton,false,"Stop stream","Start stream");setStatus("Stream stopped. Sample position is preserved.");
 }
 function freeze(){
  if(state.frozen){state.frozen=false;state.snapshot=null;fields.amplitude.disabled=false;fields.frequency.disabled=false;setToggle(freezeButton,false,"Resume live data","Freeze signal");if(state.source.length)render(state.source);else setStatus("Live stream resumed. Waiting for samples.","success");return;}
  if(!state.source.length){setStatus("Start the stream before freezing a signal.","error");return;}
  state.snapshot=state.source.map(point=>({x:point.x,y:point.y}));state.frozen=true;fields.amplitude.disabled=true;fields.frequency.disabled=true;setToggle(freezeButton,true,"Resume live data","Freeze signal");render(state.snapshot);
 }
 function updateSource(){
  parameters.amplitude=Number(fields.amplitude.value);parameters.frequency=Number(fields.frequency.value);
  output.amplitude.textContent=format(parameters.amplitude);output.frequency.textContent=format(parameters.frequency)+" Hz";
  if(state.stream){state.stream=state.engine.createSineStream(parameters);}
  if(state.frozen&&state.snapshot)render(state.snapshot);
 }
 for(const field of [fields.amplitude,fields.frequency])field.addEventListener("input",updateSource);
 for(const field of [fields.rate,fields.bits])field.addEventListener("input",()=>{if(state.frozen&&state.snapshot)render(state.snapshot);else if(state.source.length)render(state.source);else{output.rate.textContent=fields.rate.value+" Hz";output.bits.textContent=fields.bits.value+" bits";}});
 runButton.addEventListener("click",()=>state.running?stop():start());freezeButton.addEventListener("click",freeze);
 window.addEventListener("resize",()=>{const source=state.frozen?state.snapshot:state.source;if(source?.length)render(source);},{passive:true});
 window.addEventListener("pagehide",()=>{if(state.timer!==null)clearTimeout(state.timer);state.running=false;},{once:true});
 try{
  state.engine=await createDspEngine(root.dataset.wasmUrl);
  runButton.disabled=false;freezeButton.disabled=false;
  setStatus("Ready. Start the stream to begin.","success");
 }catch(error){runButton.disabled=true;freezeButton.disabled=true;setStatus("The experiment could not be loaded. Refresh the page to try again.","error");}
}
