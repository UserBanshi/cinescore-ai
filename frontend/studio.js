// Studio interactions. Existing job, clip and render state stays in app.js.
document.addEventListener("DOMContentLoaded", () => {
  const library = $("library");
  const filterClips = () => {
    const query=$("findClip").value.trim().toLowerCase();
    let found=false;
    for (const clip of $("sampleList").querySelectorAll(".clip-item")) {
      clip.hidden=!clip.textContent.toLowerCase().includes(query);
      found ||= !clip.hidden;
    }
    $("noClips").hidden=found || !query;
  };
  $("libraryBtn").onclick=()=>{
    $("findClip").value="";
    filterClips();
    $("sourceVideo").pause();
    library.showModal();
  };
  $("libraryUpload").onclick=()=>{library.close();$("videoUploadInput").click()};
  $("findClip").oninput=filterClips;
  library.onclick=e=>{
    if(e.target!==library)return;
    const r=library.getBoundingClientRect();
    if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)library.close();
  };
  new MutationObserver(filterClips).observe($("sampleList"),{childList:true});
  const select=$("stylePresetSelect");
  const choices=document.querySelectorAll("[data-style]");
  function syncStyle(){
    choices.forEach(el=>{
      const on=el.dataset.style===select.value;
      el.setAttribute("aria-pressed",String(on));
      if(on)$("styleHint").textContent=el.dataset.hint;
    });
  }
  choices.forEach(el=>el.onclick=()=>{
    select.value=el.dataset.style;
    select.dispatchEvent(new Event("change",{bubbles:true}));
  });
  select.onchange=syncStyle;
  syncStyle();
  $("whole").onclick=()=>{
    if(!state.selectedVideo)return;
    state.startSec=0;
    state.endSec=Number(state.selectedVideo.duration_sec.toFixed(2));
    $("sourceVideo").currentTime=0;
    updateTrimmerUI();
  };
  $("sourceVideo").onclick=toggleSourcePlayback;
  $("timelineTrack").onclick=e=>{
    if(!state.selectedVideo || e.target.closest("button")) return;
    const rect=e.currentTarget.getBoundingClientRect();
    $("sourceVideo").currentTime=Math.max(state.startSec,Math.min(state.endSec,(e.clientX-rect.left)/rect.width*state.selectedVideo.duration_sec));
  };
  ["handleStart","handleEnd"].forEach((id,i)=>{
    $(id).onkeydown=e=>{
      if(!state.selectedVideo || !["ArrowLeft","ArrowRight"].includes(e.key))return;
      e.preventDefault();
      const input=$(i?"endSecInput":"startSecInput");
      input.value=(Number(input.value)+(e.shiftKey?1:.1)*(e.key==="ArrowLeft"?-1:1)).toFixed(2);
      input.dispatchEvent(new Event("change"));
    };
    $(id).onpointercancel=()=>{state.draggingHandle=null;$("trimmerTooltip").classList.add("hidden")};
  });
  const original=$("compareOriginalVideo");
  function constrainOriginal(){
    if(state.abMode!=="original" || !state.currentJob || !original.duration)return;
    const start=Number(state.currentJob.start_sec || 0);
    const end=Math.min(original.duration,Number(state.currentJob.end_sec || original.duration));
    if(start>=end)return;
    if(original.currentTime<start-.01)original.currentTime=start;
    if(original.currentTime>=end && !original.paused){
      original.pause();
      original.currentTime=start;
    }
  }
  original.addEventListener("timeupdate",constrainOriginal);
  original.addEventListener("play",constrainOriginal);
  $("editScene").onclick=()=>{
    if (state.currentJob) syncSourceVideoForJob(state.currentJob);
    switchTab("setup");
    $("tabBtnSetup").focus();
  };
  $("returnScene").onclick=()=>{
    switchTab("setup");
    $("tabBtnSetup").focus();
  };
  $("showTakes").onclick=()=>switchTab("results");
  for(const group of document.querySelectorAll('[role="tablist"],[role="radiogroup"],#sampleList')){
    group.addEventListener("keydown",e=>{
      const vertical=group.id==="sampleList";
      const index=(vertical?["ArrowUp","ArrowDown"]:["ArrowLeft","ArrowRight"]).indexOf(e.key);
      if(index<0)return;
      const all=[...group.querySelectorAll("button")].filter(b=>b.offsetWidth);
      if(!all.length)return;
      e.preventDefault();
      const next=all[(all.indexOf(e.target)+(index?1:-1)+all.length)%all.length];
      next.focus();
      if(!vertical){next.click();if(!next.isConnected)group.querySelector('[aria-selected=true]')?.focus()}
    });
  }
  // Keep focus within the two existing overlay dialogs, including on the home page.
  for(const modal of [$("settingsModal"),$("historyModal")]){
    let previous;
    new MutationObserver(()=>{
      const open=!modal.classList.contains("hidden");
      if(open)previous=document.activeElement;
      document.querySelectorAll(".lb,.topbar,.workspace").forEach(el=>el.inert=open);
      if(open)modal.querySelector("button")?.focus();
      else if(previous?.offsetWidth)previous.focus({preventScroll:true});
    }).observe(modal,{attributes:true,attributeFilter:["class"]});
  }
});
