import {createDspEngine} from "./engine.js";
import {frequencyResponse,lowpassCoefficients,visibleWindowBounds} from "./lowpass-math.js";
const SAMPLE_RATE=2000,BATCH_SIZE=64,BATCH_INTERVAL=BATCH_SIZE/SAMPLE_RATE*1000,WINDOW_SAMPLES=SAMPLE_RATE;
const root=document.querySelector("[data-lowpass-workspace]");
if(root)initialise(root);
async function initialise(root){
 const $=selector=>root.querySelector(selector);
 const fields={waveform:$("#lowpass-waveform"),amplitude:$("#lowpass-amplitude"),frequency:$("#lowpass-frequency"),cutoff:$("#lowpass-cutoff"),taps:$("#lowpass-taps")};
 const outputs={amplitude:$("#lowpass-amplitude-value"),frequency:$("#lowpass-frequency-value"),cutoff:$("#lowpass-cutoff-value"),taps:$("#lowpass-taps-value")};
 const charts={input:$("#lowpass-input"),filtered:$("#lowpass-filtered"),response:$("#lowpass-response")};
 const status=$("#lowpass-status"),runButton=$("#lowpass-run-toggle"),freezeButton=$("#lowpass-freeze-toggle");
 const style=getComputedStyle(root),NS="http://www.w3.org/2000/svg";
 const colors={input:style.getPropertyValue("--color-accent").trim()||"#36724d",output:style.getPropertyValue("--labs-processed").trim()||"#b36a36",muted:style.getPropertyValue("--color-muted").trim()||"#657066",rule:style.getPropertyValue("--color-rule").trim()||"#dce1da"};
 const parameters={waveform:fields.waveform.value,amplitude:Number(fields.amplitude.value),frequency:Number(fields.frequency.value),phase:0,sampleRate:SAMPLE_RATE,batchSize:BATCH_SIZE};
 const state={engine:null,stream:null,running:false,frozen:false,snapshot:null,timer:null,nextDeadline:0,source:[],produced:0};
 const fmt=value=>Number(value).toFixed(2);
 function setStatus(message,kind=""){status.textContent=message;status.dataset.state=kind;}
 function toggle(button,active,on,off){button.setAttribute("aria-pressed",String(active));button.textContent=active?on:off;}
 function node(tag,attrs,parent){const el=document.createElementNS(NS,tag);for(const[key,value]of Object.entries(attrs))el.setAttribute(key,String(value));parent.append(el);return el;}
 function draw(svg,series,{min,max,color,xMax,xLabel,yLabel="Amplitude",ticks=4}={}){
  const width=Math.max(320,svg.clientWidth||640),height=250,left=52,right=14,top=14,bottom=34,plotW=width-left-right,plotH=height-top-bottom;
  svg.setAttribute("viewBox",`0 0 ${width} ${height}`);svg.replaceChildren();
  const xMin=series.length?series[0].x:0,X=x=>left+Math.max(0,Math.min(1,(x-xMin)/xMax))*plotW,Y=y=>top+(max-y)/(max-min)*plotH;
  for(let i=0;i<=ticks;i++){const value=min+(max-min)*i/ticks,y=Y(value);node("line",{x1:left,y1:y,x2:width-right,y2:y,stroke:colors.rule,"stroke-width":1},svg);const label=node("text",{x:left-8,y:y+4,"text-anchor":"end",fill:colors.muted,"font-size":10},svg);label.textContent=value.toFixed(2);}
  for(let i=0;i<=4;i++){const value=xMax*i/4,x=left+i/4*plotW;node("line",{x1:x,y1:top,x2:x,y2:height-bottom,stroke:colors.rule,"stroke-width":1,opacity:.65},svg);const label=node("text",{x,y:height-11,"text-anchor":"middle",fill:colors.muted,"font-size":10},svg);label.textContent=value.toFixed(xMax>10?0:2);}
  if(min<=0&&max>=0)node("line",{x1:left,y1:Y(0),x2:width-right,y2:Y(0),stroke:colors.muted,"stroke-width":1.2},svg);
  let path="";for(let i=0;i<series.length;i++){const p=series[i];path+=(i?"L":"M")+X(p.x).toFixed(2)+" "+Y(p.y).toFixed(2)+" ";}
  const clipId="lowpass-plot-clip-"+svg.id,defs=node("defs",{},svg),clip=node("clipPath",{id:clipId},defs);
  node("rect",{x:left,y:top,width:plotW,height:plotH},clip);
  node("path",{d:path,fill:"none",stroke:color,"stroke-width":2.1,"stroke-linejoin":"round","stroke-linecap":"round","clip-path":`url(#${clipId})`},svg);
  const xlabel=node("text",{x:width-right,y:height-1,"text-anchor":"end",fill:colors.muted,"font-size":9},svg);xlabel.textContent=xLabel;
  const ylabel=node("text",{x:left,y:10,fill:colors.muted,"font-size":9},svg);ylabel.textContent=yLabel;
 }
 function currentSource(){return state.frozen?state.snapshot:state.source;}
 function derive(source){
  const taps=Number(fields.taps.value),cutoff=Number(fields.cutoff.value),required=WINDOW_SAMPLES+taps-1;
  if(source.length<required)return null;
  const processingSource=source.slice(-required),bounds=visibleWindowBounds(processingSource.length,WINDOW_SAMPLES,taps);
  if(!bounds)return null;
  const coordinates=Float64Array.from(processingSource,p=>p.x),samples=Float64Array.from(processingSource,p=>p.y);
  const signal={type:"sampled",domain:"continuous",coordinates,samples,sampleRate:SAMPLE_RATE};
  const filtered=state.engine.operate(signal,"lowpass",{cutoff,taps});
  if(!filtered.samples.every(Number.isFinite))throw new Error("The FIR filter produced a non-finite output sample; this window was not plotted.");
  const visible=processingSource.slice(bounds.start,bounds.end);
  const output=Array.from(filtered.samples.slice(bounds.start,bounds.end),(y,index)=>({x:visible[index].x,y}));
  const input=visible.map(p=>({x:p.x,y:p.y}));
  return{input,output,bounds};
 }
 function render(source=currentSource()){
  const taps=Number(fields.taps.value),cutoff=Number(fields.cutoff.value),context=(taps-1)/2;
  const coefficients=lowpassCoefficients(cutoff,SAMPLE_RATE,taps);
  const response=frequencyResponse(coefficients,SAMPLE_RATE,320);
  draw(charts.response,response,{min:-100,max:5,color:colors.output,xMax:SAMPLE_RATE/2,xLabel:"Frequency (Hz)",yLabel:"Magnitude (dB)",ticks:5});
  outputs.amplitude.textContent=fmt(parameters.amplitude);outputs.frequency.textContent=fmt(parameters.frequency)+" Hz";outputs.cutoff.textContent=fmt(cutoff)+" Hz";outputs.taps.textContent=taps+" taps";
  $("#lowpass-context").textContent=`Look-ahead context: ${(context/SAMPLE_RATE*1000).toFixed(2)} ms each side.`;
  $("#lowpass-cutoff-note").textContent=`Nyquist frequency: ${SAMPLE_RATE/2} Hz. Cutoff is ${cutoff<SAMPLE_RATE/2?"within":"outside"} the valid range.`;
  if(!source?.length)return;
  const view=derive(source);
  $("#lowpass-visible-count").textContent=view?view.input.length.toLocaleString()+" samples":"Collecting filter context…";
  if(!view){setStatus(state.frozen?"Frozen snapshot has insufficient context for this filter length. Resume and freeze after more samples arrive.":"Collecting enough signal context for the selected filter length…",state.frozen?"warning":"pending");return;}
  const maxAmplitude=Math.max(1.2,parameters.amplitude*1.25),min=-maxAmplitude;
  draw(charts.input,view.input,{min,max:maxAmplitude,color:colors.input,xMax:WINDOW_SAMPLES/SAMPLE_RATE,xLabel:"Time (s)"});
  draw(charts.filtered,view.output,{min,max:maxAmplitude,color:colors.output,xMax:WINDOW_SAMPLES/SAMPLE_RATE,xLabel:"Time (s)"});
  $("#lowpass-observation").textContent=parameters.waveform==="square"?"The square wave contains odd harmonics. Components above the cutoff are attenuated, reducing the sharpness of its transitions.":"A sine wave contains one fundamental frequency. Compare its amplitude with the cutoff to observe passband and stopband behaviour.";
  setStatus(state.frozen?"Snapshot frozen · filter controls remain active":state.running?"Signal generation running · latest complete window shown":"Generation stopped · latest complete window shown","success");
 }
 function tick(){
  if(!state.running||!state.stream)return;
  try{
   const next=state.stream.next();if(next.done)throw new Error("The signal source stopped unexpectedly.");
   const batch=next.value;for(let i=0;i<batch.samples.length;i++)state.source.push({x:batch.coordinates[i],y:batch.samples[i]});
   const capacity=WINDOW_SAMPLES+250;
   if(state.source.length>capacity)state.source.splice(0,state.source.length-capacity);
   state.produced+=batch.samples.length;$("#lowpass-produced").textContent=state.produced.toLocaleString();
   if(!state.frozen)render(state.source);
   state.nextDeadline=Math.max(state.nextDeadline+BATCH_INTERVAL,performance.now());
   state.timer=setTimeout(tick,Math.max(0,state.nextDeadline-performance.now()));
  }catch(error){stop();setStatus(error.message,"error");}
 }
 function start(){if(state.running||!state.engine)return;if(!state.stream)state.stream=state.engine.createWaveStream(parameters);state.running=true;state.nextDeadline=performance.now();toggle(runButton,true,"Stop generation","Start generation");setStatus("Signal generation running.","success");tick();}
 function stop(){state.running=false;if(state.timer!==null)clearTimeout(state.timer);state.timer=null;toggle(runButton,false,"Stop generation","Start generation");setStatus("Generation stopped. Sample position is preserved.");}
 function freeze(){
  if(state.frozen){state.frozen=false;state.snapshot=null;fields.waveform.disabled=fields.amplitude.disabled=fields.frequency.disabled=false;toggle(freezeButton,false,"Resume live data","Freeze signal");render(state.source);return;}
  if(!state.source.length){setStatus("Generate a signal before freezing it.","error");return;}
  state.snapshot=state.source.map(p=>({x:p.x,y:p.y}));state.frozen=true;fields.waveform.disabled=fields.amplitude.disabled=fields.frequency.disabled=true;toggle(freezeButton,true,"Resume live data","Freeze signal");render(state.snapshot);
 }
 function sourceChanged(){
  parameters.waveform=fields.waveform.value;parameters.amplitude=Number(fields.amplitude.value);parameters.frequency=Number(fields.frequency.value);
  if(state.frozen&&state.snapshot)return;
  const angular=2*Math.PI*parameters.frequency;
  for(const point of state.source){const phase=angular*point.x+parameters.phase;point.y=parameters.amplitude*(parameters.waveform==="square"?(Math.sin(phase)>=0?1:-1):Math.sin(phase));}
  outputs.amplitude.textContent=fmt(parameters.amplitude);outputs.frequency.textContent=fmt(parameters.frequency)+" Hz";
  if(state.source.length)render(state.source);
 }
 function filterChanged(){
  const taps=Number(fields.taps.value),maxCutoff=Math.min(900,SAMPLE_RATE/2-1);
  fields.cutoff.max=String(maxCutoff);
  if(Number(fields.cutoff.value)>maxCutoff)fields.cutoff.value=String(maxCutoff);
  outputs.cutoff.textContent=fmt(Number(fields.cutoff.value))+" Hz";outputs.taps.textContent=taps+" taps";
  render(currentSource());
 }
 for(const field of [fields.waveform,fields.amplitude,fields.frequency])field.addEventListener("input",sourceChanged);
 for(const field of [fields.cutoff,fields.taps])field.addEventListener("input",filterChanged);
 runButton.addEventListener("click",()=>state.running?stop():start());freezeButton.addEventListener("click",freeze);
 window.addEventListener("resize",()=>render(currentSource()),{passive:true});
 window.addEventListener("pagehide",()=>{if(state.timer!==null)clearTimeout(state.timer);state.running=false;},{once:true});
 try{
  state.engine=await createDspEngine(root.dataset.wasmUrl);runButton.disabled=false;freezeButton.disabled=false;
  render();setStatus("Ready. Start signal generation.","success");
 }catch(error){runButton.disabled=true;freezeButton.disabled=true;setStatus("The experiment could not be loaded. Refresh the page to try again.","error");}
}
