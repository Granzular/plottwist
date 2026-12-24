import {Chart,Legend,LinearScale,LineController,LineElement,PointElement,Tooltip} from "chart.js";
import {createDspEngine} from "./engine.js";
Chart.register(Legend,LinearScale,LineController,LineElement,PointElement,Tooltip);
const SAMPLE_RATE=2000,BATCH_SIZE=64,WINDOW_SAMPLES=2000,BATCH_INTERVAL=BATCH_SIZE/SAMPLE_RATE*1000;
const root=document.querySelector("[data-labs-workspace]");if(root)initialise(root);
async function initialise(root){
 const $=s=>root.querySelector(s),sourceCount=$("#labs-source-count"),processedCount=$("#labs-processed-count"),status=$("#labs-engine-status"),runButton=$("#labs-run-toggle"),freezeButton=$("#labs-freeze-toggle"),producedCount=$("#labs-sample-count");
 const parameters={amplitude:1,frequency:5,phase:0,sampleRate:SAMPLE_RATE,batchSize:BATCH_SIZE};
 const state={engine:null,stream:null,running:false,frozen:false,timer:null,nextDeadline:0,produced:0,source:[],processed:[],sourceChart:null,processedChart:null};
 const format=v=>Number(v).toFixed(3),style=getComputedStyle(root);
 const sourceColor=style.getPropertyValue("--color-accent").trim()||"#36724d",outputColor=style.getPropertyValue("--labs-processed").trim()||"#b36a36",muted=style.getPropertyValue("--color-muted").trim()||"#657066",rule=style.getPropertyValue("--color-rule").trim()||"#dce1da";
 function setStatus(message,kind){status.textContent=message;status.dataset.state=kind||"";}
 function setToggle(button,active,activeLabel,idleLabel){button.setAttribute("aria-pressed",String(active));button.textContent=active?activeLabel:idleLabel;}
 function makeChart(canvas,label,color){return new Chart(canvas,{type:"line",data:{datasets:[{label,data:[],borderColor:color,backgroundColor:color,borderWidth:3,borderCapStyle:"round",borderJoinStyle:"round",pointRadius:0,pointHoverRadius:3,tension:0,fill:false}]},options:{
  responsive:true,maintainAspectRatio:false,animation:false,parsing:false,normalized:true,interaction:{mode:"nearest",intersect:false},
  plugins:{legend:{display:false},tooltip:{callbacks:{title(items){return"t = "+format(items[0].parsed.x)+" s";},label(item){return"Amplitude: "+format(item.parsed.y);}}}},
  scales:{x:{type:"linear",title:{display:true,text:"Time (s)",color:muted},ticks:{color:muted,maxTicksLimit:7},grid:{color:rule}},y:{title:{display:true,text:"Amplitude",color:muted},ticks:{color:muted,maxTicksLimit:5},grid:{color:rule}}}
 }});}
 function appendWindow(target,x,y){for(let i=0;i<y.length;i++)target.push({x:x[i],y:y[i]});if(target.length>WINDOW_SAMPLES)target.splice(0,target.length-WINDOW_SAMPLES);}
 function renderCharts(){if(!state.sourceChart||!state.processedChart)return;state.sourceChart.data.datasets[0].data=state.source;state.processedChart.data.datasets[0].data=state.processed;state.sourceChart.update("none");state.processedChart.update("none");sourceCount.textContent=state.source.length.toLocaleString()+" samples";processedCount.textContent=state.processed.length.toLocaleString()+" samples";}
 function stop(){state.running=false;if(state.timer!==null)clearTimeout(state.timer);state.timer=null;setToggle(runButton,false,"Stop stream","Start stream");setStatus("Stream stopped. Sample position is preserved.");}
 function tick(){
  if(!state.running||!state.stream||!state.engine)return;
  try{
   const next=state.stream.next();if(next.done)throw new Error("The signal source stopped unexpectedly.");
   const batch=next.value,output=state.engine.scaleBatch(batch.samples,Number($("#labs-gain").value));
   appendWindow(state.source,batch.coordinates,batch.samples);appendWindow(state.processed,batch.coordinates,output);
   state.produced+=batch.samples.length;producedCount.textContent=state.produced.toLocaleString();
   if(!state.frozen)renderCharts();
   state.nextDeadline=Math.max(state.nextDeadline+BATCH_INTERVAL,performance.now());state.timer=setTimeout(tick,Math.max(0,state.nextDeadline-performance.now()));
  }catch(error){stop();setStatus(error.message,"error");}
 }
 function start(){if(state.running||!state.engine)return;if(!state.stream)state.stream=state.engine.createSineStream(parameters);state.running=true;state.nextDeadline=performance.now();setToggle(runButton,true,"Stop stream","Start stream");setStatus("Producing samples in 64-sample batches.","success");tick();}
 $("#labs-amplitude").addEventListener("input",event=>{parameters.amplitude=Number(event.currentTarget.value);$("#labs-amplitude-value").textContent=format(parameters.amplitude);});
 $("#labs-frequency").addEventListener("input",event=>{parameters.frequency=Number(event.currentTarget.value);$("#labs-frequency-value").textContent=format(parameters.frequency)+" Hz";});
 $("#labs-gain").addEventListener("input",event=>{$("#labs-gain-value").textContent=format(Number(event.currentTarget.value))+"×";});
 runButton.addEventListener("click",()=>state.running?stop():start());
 freezeButton.addEventListener("click",()=>{state.frozen=!state.frozen;setToggle(freezeButton,state.frozen,"Resume display","Freeze display");if(!state.frozen)renderCharts();setStatus(state.frozen?"Display frozen. Sample production and processing continue.":"Display resumed at the latest samples.","success");});
 window.addEventListener("pagehide",()=>{if(state.timer!==null)clearTimeout(state.timer);state.running=false;state.sourceChart?.destroy();state.processedChart?.destroy();},{once:true});
 try{state.engine=await createDspEngine(root.dataset.wasmUrl);state.sourceChart=makeChart($("#labs-source-chart"),"Original signal",sourceColor);state.processedChart=makeChart($("#labs-processed-chart"),"Processed signal",outputColor);runButton.disabled=false;freezeButton.disabled=false;setStatus("WebAssembly engine ready. Start the stream to begin.","success");}
 catch(error){runButton.disabled=true;freezeButton.disabled=true;setStatus("DSP engine unavailable: "+error.message,"error");}
}
