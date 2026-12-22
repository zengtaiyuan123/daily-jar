// Deterministic capture of one night painting with all interface hidden.
// node film-clip.cjs BASE PAINTING OUTDIR SECONDS FPS [WARMUP_MS]
const {chromium}=require('playwright');const fs=require('fs');
const [base,painting,out,secs,fps,warm='9000']=process.argv.slice(2);
fs.mkdirSync(out,{recursive:true});
const HIDE=`.scene-cards,.painting-caption,.courier-discovery,.earth-dock,.world-header,.kindness-entrance,.drag-hint,.spatial-guide,.letter-notice,.world-notice,.daily-card,.solar-legend,.pulse-panel,[role=status],[role=alert]{display:none!important}
.scene-letters b,.scene-letters small,.scene-letters em{display:none!important}*{cursor:none!important;caret-color:transparent!important}`;
(async()=>{
 const b=await chromium.launch({executablePath:'/opt/pw-browsers/chromium',args:['--force-color-profile=srgb','--disable-lcd-text']});
 const ctx=await b.newContext({viewport:{width:1920,height:1080},locale:'zh-CN',deviceScaleFactor:1});
 const p=await ctx.newPage();const errors=[];p.on('pageerror',e=>errors.push(String(e).slice(0,140)));
 await p.clock.install({time:new Date('2026-12-21T22:30:00-05:00')});
 await p.goto(`${base}/?painting=${painting}&time=night`,{waitUntil:'load'});
 await p.addStyleTag({content:HIDE});
 // Let the page settle on the fake clock, with real time for images and fetches to arrive.
 for(let t=0;t<+warm;t+=500){await p.clock.runFor(500);await p.waitForTimeout(120);}
 await p.evaluate(()=>{window.__film={seen:new Map(),t:0};});
 const step=1000/ +fps, n=Math.round(+secs* +fps);
 const t0=Date.now();const track=[];
 for(let i=0;i<n;i++){
  await p.clock.runFor(step);
  await p.evaluate(dt=>{const f=window.__film;f.t+=dt;
   for(const a of document.getAnimations()){
    if(!f.seen.has(a)){f.seen.set(a,{base:Number(a.currentTime)||0,at:f.t-dt});a.pause();}
    const s=f.seen.get(a);a.currentTime=s.base+(f.t-s.at);
   }},step);
  if(process.env.TRACK){track.push(await p.evaluate(()=>[...document.querySelectorAll('.scene-letters > *')].map(e=>{const r=e.getBoundingClientRect();return [Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height)]})));}
  await p.screenshot({path:`${out}/f${String(i).padStart(5,'0')}.jpg`,type:'jpeg',quality:91});
 }
 if(process.env.TRACK)fs.writeFileSync(out+'/track.json',JSON.stringify(track));
 console.log(painting,'frames',n,'sec/frame',((Date.now()-t0)/n/1000).toFixed(3),'errors',errors.length?errors:'none');
 await b.close();
})();
