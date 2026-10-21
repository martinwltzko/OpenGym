/* Apply the saved theme before styles paint; system mode follows live OS changes. */
(() => {
  const key='opengym.theme', modes=['system','light','dark'];
  const media=window.matchMedia('(prefers-color-scheme: dark)');
  let mode='system';
  try { const saved=localStorage.getItem(key); if(modes.includes(saved))mode=saved; } catch {}
  function apply(){
    const dark=mode==='dark'||(mode==='system'&&media.matches);
    document.documentElement.dataset.theme=dark?'dark':'light';
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content',dark?'#101014':'#ffffff');
    document.dispatchEvent(new CustomEvent('opengym:theme',{detail:{mode,dark}}));
  }
  window.OpenGymTheme={get mode(){return mode},set(value){
    if(!modes.includes(value))return;
    mode=value;try{localStorage.setItem(key,mode)}catch{}apply();
  }};
  media.addEventListener('change',()=>{if(mode==='system')apply()});
  window.addEventListener('storage',event=>{
    if(event.key===key||event.key===null){mode=modes.includes(event.newValue)?event.newValue:'system';apply()}
  });
  apply();
})();
