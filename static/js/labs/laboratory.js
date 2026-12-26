import {Chart,Legend,LinearScale,LineController,LineElement,PointElement,Tooltip} from "chart.js";
import {createDspEngine} from "./engine.js";
Chart.register(Legend,LinearScale,LineController,LineElement,PointElement,Tooltip);
const SAMPLE_RATE=2000,BATCH_SIZE=64,WINDOW_SAMPLES=2000,BATCH_INTERVAL=BATCH_SIZE/SAMPLE_RATE*1000;
const root=document.querySelector("[data-labs-workspace]");if(root)initialise(root);
async function initialise(root){
 const $=s=>root.querySelector(s),sourceCount=$("#labs-source-count"),processedCount=$("#labs-processed-count"),status=$("#labs-engine-status"),runButton=$("#labs-run-toggle"),freezeButton=$("#labs-freeze-toggle"),producedCount=$("#labs-sample-count");
 const parameters={amplitude:1,frequency:5,phase:0,sampleRate:SAMPLE_RATE,batchSize:BATCH_SIZE};
 const state={engine:null,stream:null,running:false,frozen:false,snapshot:null,timer:null,nextDeadline:0,produced:0,source:[],processed:[],sourceChart:null,processedChart:null};
 const format=v=>Number(v).toFixed(3),style=getComputedStyle(root);
 const sourceColor=style.getPropertyValue("--color-accent").trim()||"#36724d",outputColor=style.getPropertyValue("--labs-processed").trim()||"#b36a36",muted=style.getPropertyValue("--color-muted").trim()||"#657066",rule=style.getPropertyValue("--color-rule").trim()||"#dce1da";
 function setStatus(message,kind){status.textContent=message;status.dataset.state=kind||"";}
 function setToggle(button,active,activeLabel,idleLabel){button.setAttribute("aria-pressed",String(active));button.textContent=active?activeLabel:idleLabel;}
 function makeChart(canvas,label,color){return new Chart(canvas,{type:"line",data:{datasets:[{label,data:[],borderColor:color,backgroundColor:color,borderWidth:3,borderCapStyle:"round",borderJoinStyle:"round",pointRadius:0,pointHoverRadius:3,tension:0,fill:false}]},options:{
  responsive:true,maintainAspectRatio:false,animation:false,parsing:false,normalized:true,interaction:{mode:"nearest",intersect:false},
  plugins:{legend:{display:false},tooltip:{callbacks:{title(items){return"t = "+format(items[0].parsed.x)+" s";},label(item){return"Amplitude: "+format(item.parsed.y);}}}},
  scales:{x:{type:"linear",min:0,max:1,title:{display:true,text:"Time (s)",color:muted},ticks:{color:muted,maxTicksLimit:7},grid:{color:rule}},y:{title:{display:true,text:"Amplitude",color:muted},ticks:{color:muted,maxTicksLimit:5},grid:{color:rule}}}
 }});}
 function appendWindow(target,x,y){for(let i=0;i<y.length;i++)target.push({x:x[i],y:y[i]});if(target.length>WINDOW_SAMPLES)target.splice(0,target.length-WINDOW_SAMPLES);}
 function renderCharts(source=state.source,processed=state.processed){if(!state.sourceChart||!state.processedChart)return;const latestTime=source.length?source[source.length-1].x:0,windowEnd=Math.max(1,latestTime),windowStart=windowEnd-1;for(const chart of[state.sourceChart,state.processedChart]){chart.options.scales.x.min=windowStart;chart.options.scales.x.max=windowEnd;}state.sourceChart.data.datasets[0].data=source;state.processedChart.data.datasets[0].data=processed;state.sourceChart.update("none");state.processedChart.update("none");sourceCount.textContent=source.length.toLocaleString()+" samples";processedCount.textContent=processed.length.toLocaleString()+" samples";}
 function processBatch(batch){return state.engine.scaleBatch(batch.samples,Number($("#labs-gain").value));}
 function reprocessSnapshot(){if(!state.snapshot)return;const values=state.engine.scaleBatch(state.snapshot.data.samples,Number($("#labs-gain").value));state.snapshot.processed=state.snapshot.source.map((point,index)=>({x:point.x,y:values[index]}));renderCharts(state.snapshot.source,state.snapshot.processed);}
 function stop(){state.running=false;if(state.timer!==null)clearTimeout(state.timer);state.timer=null;setToggle(runButton,false,"Stop generation","Start generation");setStatus("Generation stopped. Sample position is preserved.");}
 function tick(){
  if(!state.running||!state.stream||!state.engine)return;
  try{
   const next=state.stream.next();if(next.done)throw new Error("The signal source stopped unexpectedly.");
   const batch=next.value;appendWindow(state.source,batch.coordinates,batch.samples);
   if(!state.frozen){const output=processBatch(batch);appendWindow(state.processed,batch.coordinates,output);renderCharts();}
   state.produced+=batch.samples.length;producedCount.textContent=state.produced.toLocaleString();
   state.nextDeadline=Math.max(state.nextDeadline+BATCH_INTERVAL,performance.now());state.timer=setTimeout(tick,Math.max(0,state.nextDeadline-performance.now()));
  }catch(error){stop();setStatus(error.message,"error");}
 }
 function start(){if(state.running||!state.engine)return;if(!state.stream)state.stream=state.engine.createSineStream(parameters);state.running=true;state.nextDeadline=performance.now();setToggle(runButton,true,"Stop generation","Start generation");setStatus("Signal generation running.","success");tick();}
 function freeze(){
  if(state.frozen){
   state.frozen=false;state.snapshot=null;
   $("#labs-amplitude").disabled=false;$("#labs-frequency").disabled=false;
   const lastFrozenIndex=state.source.findIndex(point=>point.x>state.freezeTime);
   const pending=lastFrozenIndex<0?[]:state.source.slice(lastFrozenIndex);
   if(pending.length){const values=state.engine.scaleBatch(Float64Array.from(pending,point=>point.y),Number($("#labs-gain").value));for(let i=0;i<pending.length;i++)state.processed.push({x:pending[i].x,y:values[i]});if(state.processed.length>WINDOW_SAMPLES)state.processed.splice(0,state.processed.length-WINDOW_SAMPLES);}
   setToggle(freezeButton,false,"Resume live data","Freeze signal");renderCharts();setStatus("Live processing resumed.","success");return;
  }
  if(!state.source.length){setStatus("Generate a signal before freezing it.","error");return;}
  state.snapshot={data:state.engine.createSnapshot(Float64Array.from(state.source,point=>point.x),Float64Array.from(state.source,point=>point.y)),source:state.source.map(point=>({x:point.x,y:point.y})),processed:state.processed.map(point=>({x:point.x,y:point.y}))};
  state.freezeTime=state.source.at(-1)?.x??-Infinity;state.frozen=true;
  setToggle(freezeButton,true,"Resume live data","Freeze signal");
  $("#labs-amplitude").disabled=true;$("#labs-frequency").disabled=true;
  renderCharts(state.snapshot.source,state.snapshot.processed);
  setStatus("Snapshot frozen. Processing and inspection use this captured signal; new samples remain outside it.","success");
 }
 $("#labs-amplitude").addEventListener("input",event=>{parameters.amplitude=Number(event.currentTarget.value);$("#labs-amplitude-value").textContent=format(parameters.amplitude);});
 $("#labs-frequency").addEventListener("input",event=>{parameters.frequency=Number(event.currentTarget.value);$("#labs-frequency-value").textContent=format(parameters.frequency)+" Hz";});
 $("#labs-gain").addEventListener("input",event=>{$("#labs-gain-value").textContent=format(Number(event.currentTarget.value))+"×";if(state.frozen)reprocessSnapshot();});
 runButton.addEventListener("click",()=>state.running?stop():start());
 freezeButton.addEventListener("click",freeze);
 window.addEventListener("pagehide",()=>{if(state.timer!==null)clearTimeout(state.timer);state.running=false;state.sourceChart?.destroy();state.processedChart?.destroy();},{once:true});
 try{state.engine=await createDspEngine(root.dataset.wasmUrl);state.sourceChart=makeChart($("#labs-source-chart"),"Original signal",sourceColor);state.processedChart=makeChart($("#labs-processed-chart"),"Processed signal",outputColor);runButton.disabled=false;freezeButton.disabled=false;setStatus("Ready. Start signal generation.","success");}
 catch(error){runButton.disabled=true;freezeButton.disabled=true;setStatus("The experiment could not be loaded. Refresh the page to try again.","error");}
}
