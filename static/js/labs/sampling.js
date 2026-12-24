import {createDspEngine} from "./engine.js";
import {quantizeSamples,quantizationError} from "./sampling-math.js";

const root=document.querySelector("[data-sampling-workspace]");
if(root) initialise(root);

async function initialise(root){
 const $=selector=>root.querySelector(selector);
 const fields={amplitude:$("#sampling-amplitude"),frequency:$("#sampling-frequency"),rate:$("#sampling-rate"),bits:$("#sampling-bits")};
 const output={amplitude:$("#sampling-amplitude-value"),frequency:$("#sampling-frequency-value"),rate:$("#sampling-rate-value"),bits:$("#sampling-bits-value")};
 const charts={analog:$("#sampling-analog"),sampled:$("#sampling-sampled"),quantized:$("#sampling-quantized"),error:$("#sampling-error-chart")};
 const style=getComputedStyle(root),accent=style.getPropertyValue("--color-accent").trim()||"#36724d",secondary=style.getPropertyValue("--labs-processed").trim()||"#b36a36",muted=style.getPropertyValue("--color-muted").trim()||"#657066",rule=style.getPropertyValue("--color-rule").trim()||"#dce1da";
 const NS="http://www.w3.org/2000/svg",duration=1,fullScale=1.5;
 const status=$("#sampling-status");
 function node(tag,attrs={},parent){const el=document.createElementNS(NS,tag);for(const [key,value] of Object.entries(attrs))el.setAttribute(key,String(value));if(parent)parent.append(el);return el;}
 function draw(svg,series,{kind="line",min=-1.7,max=1.7,color=accent,levels=[]}={}){
  const width=Math.max(320,svg.clientWidth||640),height=250,left=48,right=14,top=12,bottom=32,plotW=width-left-right,plotH=height-top-bottom;
  svg.setAttribute("viewBox",`0 0 ${width} ${height}`);svg.replaceChildren();
  const X=t=>left+t/duration*plotW,Y=v=>top+(max-v)/(max-min)*plotH;
  for(let i=0;i<=4;i++){const value=min+(max-min)*i/4,y=Y(value);node("line",{x1:left,y1:y,x2:width-right,y2:y,stroke:rule,"stroke-width":1},svg);const label=node("text",{x:left-8,y:y+4,"text-anchor":"end",fill:muted,"font-size":10},svg);label.textContent=value.toFixed(1);}
  for(let i=0;i<=4;i++){const t=i/4,x=X(t);node("line",{x1:x,y1:top,x2:x,y2:height-bottom,stroke:rule,"stroke-width":1,opacity:.65},svg);const label=node("text",{x,y:height-10,"text-anchor":"middle",fill:muted,"font-size":10},svg);label.textContent=t.toFixed(2);}
  node("line",{x1:left,y1:Y(0),x2:width-right,y2:Y(0),stroke:muted,"stroke-width":1.2},svg);
  for(const level of levels)node("line",{x1:left,y1:Y(level),x2:width-right,y2:Y(level),stroke:secondary,"stroke-width":1,"stroke-dasharray":"4 4",opacity:.65},svg);
  if(kind==="stem"){
   for(const p of series){node("line",{x1:X(p.x),y1:Y(0),x2:X(p.x),y2:Y(p.y),stroke:color,"stroke-width":1.5},svg);node("circle",{cx:X(p.x),cy:Y(p.y),r:3.2,fill:color},svg);}
  }else{
   let d="";
   for(let i=0;i<series.length;i++){const p=series[i];d+=(i===0?"M":"L")+X(p.x).toFixed(2)+" "+Y(p.y).toFixed(2)+" ";}
   node("path",{d,fill:"none",stroke:color,"stroke-width":2.2,"stroke-linejoin":"round","stroke-linecap":"round"},svg);
  }
  const xLabel=node("text",{x:width-right,y:height-1,"text-anchor":"end",fill:muted,"font-size":9},svg);xLabel.textContent="Time (s)";
 }
 function update(){
  const amplitude=Number(fields.amplitude.value),frequency=Number(fields.frequency.value),rate=Number(fields.rate.value),bits=Number(fields.bits.value),levelsCount=2**bits,step=2*fullScale/levelsCount;
  const signal=engine.generate({type:"sine",domain:"continuous",start:0,end:duration,step:.002,amplitude,frequency,phase:0,offset:0});
  const sampled=engine.generate({type:"sine",domain:"continuous",start:0,end:duration,step:1/rate,amplitude,frequency,phase:0,offset:0});
  const samples=Array.from(sampled.coordinates,(x,i)=>({x,y:sampled.samples[i]}));
  const quantizedValues=quantizeSamples(samples.map(p=>p.y),bits,fullScale);
  const quantized=samples.map((p,i)=>({...p,y:quantizedValues[i]}));
  const errorValues=quantizationError(samples.map(p=>p.y),quantizedValues);
  const errors=samples.map((p,i)=>({x:p.x,y:errorValues[i]}));
  const maxError=Math.max(...errorValues.map(Math.abs));
  const nyquist=rate/2,alias=frequency>=nyquist;
  output.amplitude.textContent=amplitude.toFixed(2);output.frequency.textContent=frequency+" Hz";output.rate.textContent=rate+" Hz";output.bits.textContent=bits+" bits";
  $("#sampling-count").textContent=samples.length.toLocaleString();$("#sampling-levels").textContent=levelsCount.toLocaleString();$("#sampling-error").textContent=maxError.toFixed(3);
  $("#sampling-nyquist").textContent=`Nyquist frequency: ${nyquist} Hz. ${alias?"The source is at or above Nyquist; aliasing is expected.":"The source is below Nyquist."}`;
  $("#sampling-nyquist").dataset.state=alias?"warning":"";
  $("#sampling-resolution-label").textContent=levelsCount+" levels";
  $("#sampling-observation").textContent=alias?"The sampling rate is too low for this source frequency. The sampled points cannot uniquely represent the original waveform.":`The signal is sampled at ${rate} Hz and quantized to ${levelsCount} levels. Maximum observed quantization error: ${maxError.toFixed(3)}.`;
  draw(charts.analog,Array.from(signal.coordinates,(x,i)=>({x,y:signal.samples[i]})),{color:accent});
  draw(charts.sampled,samples,{kind:"stem",color:accent});
  draw(charts.quantized,quantized,{kind:"stem",color:secondary,levels:Array.from({length:levelsCount},(_,i)=>-fullScale+step*(i+.5))});
  draw(charts.error,errors,{kind:"stem",color:secondary,min:-Math.max(.2,step),max:Math.max(.2,step)});
  status.textContent=alias?"Ready · undersampling detected":"Ready · signal pipeline updated";
  status.dataset.state=alias?"warning":"success";
 }
 let engine;
 try{engine=await createDspEngine(root.dataset.wasmUrl);update();for(const field of Object.values(fields))field.addEventListener("input",update);window.addEventListener("resize",update,{passive:true});}
 catch(error){status.textContent="The experiment could not be loaded. Refresh the page to try again.";status.dataset.state="error";return;}
 const presets={"low-rate":{rate:10},"high-rate":{rate:100},"low-bits":{bits:2},"high-bits":{bits:8}};
 root.querySelectorAll("[data-exercise]").forEach(button=>button.addEventListener("click",()=>{for(const [key,value] of Object.entries(presets[button.dataset.exercise]))fields[key].value=String(value);update();}));
}
