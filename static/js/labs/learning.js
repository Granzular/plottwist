const root=document.querySelector("[data-labs-workspace]");
if(root){
 const sidebar=root.querySelector(".labs-stream-sidebar");
 if(sidebar&&!root.querySelector(".labs-learning")){
  const section=document.createElement("section");section.className="labs-learning";
  section.innerHTML='<details class="labs-learning-notes"><summary>Practical notes</summary><div class="labs-learning-content"><p><strong>Signal generation</strong> defines the source waveform. Amplitude controls its vertical scale, while frequency determines how quickly it repeats over time.</p><p><strong>Amplitude gain</strong> multiplies every input sample by the selected gain. A gain above one increases amplitude; a gain between zero and one attenuates it. The original input remains unchanged.</p></div></details>';
  const exercises=document.createElement("section");exercises.className="labs-stage labs-shared-exercises";exercises.innerHTML='<div class="labs-stage-heading"><span>04</span><div><p class="eyebrow">Explore</p><h2>Mini exercises</h2></div></div><p class="labs-control-note">Try each adjustment and observe how the source and processed plots respond.</p><div class="labs-exercise-list"><button class="labs-toggle-button" type="button" data-stream-exercise="frequency-low">Lower the source frequency</button><button class="labs-toggle-button" type="button" data-stream-exercise="frequency-high">Raise the source frequency</button><button class="labs-toggle-button" type="button" data-stream-exercise="gain-low">Reduce the gain</button><button class="labs-toggle-button" type="button" data-stream-exercise="gain-high">Increase the gain</button></div>';
  sidebar.append(exercises);root.querySelector(".labs-stream-layout").after(section);
  const presets={"frequency-low":{"#labs-frequency":"2"},"frequency-high":{"#labs-frequency":"15"},"gain-low":{"#labs-gain":"0.25"},"gain-high":{"#labs-gain":"1.5"}};
  exercises.querySelectorAll("[data-stream-exercise]").forEach(button=>button.addEventListener("click",()=>{for(const [selector,value] of Object.entries(presets[button.dataset.streamExercise])){const input=root.querySelector(selector);input.value=value;input.dispatchEvent(new Event("input",{bubbles:true}));}}));
 }
}
