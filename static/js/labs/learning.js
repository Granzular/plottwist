const root=document.querySelector("[data-labs-workspace]");
if(root){
 const sidebar=root.querySelector(".labs-stream-sidebar");
 if(sidebar&&!root.querySelector(".labs-learning")){
  const section=document.createElement("section");section.className="labs-learning";
  section.innerHTML='<details class="labs-learning-notes"><summary>Practical notes</summary><div class="labs-learning-content"><p><strong>Signal generation</strong> defines the source waveform. Amplitude controls its vertical scale, while frequency determines how quickly it repeats over time.</p><p><strong>Amplitude gain</strong> multiplies every input sample by the selected gain. A gain above one increases amplitude; a gain between zero and one attenuates it. The original input remains unchanged.</p><h3>Explore</h3><p>1. Lower the source frequency and observe how the number of cycles in the visible window changes.</p><p>2. Raise the source frequency and compare the resulting cycle density.</p><p>3. Reduce the gain and observe how the processed signal changes relative to the original.</p><p>4. Increase the gain and compare the output amplitude with the input.</p></div></details>';
  root.querySelector(".labs-stream-layout").after(section);
 }
}
