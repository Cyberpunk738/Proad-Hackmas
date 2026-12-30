const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM||'/usr/bin/chromium',headless:true,args:['--no-sandbox']});
 try{
  const page=await browser.newPage({viewport:{width:1280,height:900}});
  const errors=[];page.on('pageerror',e=>errors.push(String(e)));
  async function mobile(){await page.setViewportSize({width:390,height:844});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'mobile horizontal overflow');await page.setViewportSize({width:1280,height:900})}
  if(process.env.WORKSPACE_URL){
   await page.goto(process.env.WORKSPACE_URL);await page.locator('#submit').click();await page.locator('#error').waitFor();assert.match(await page.locator('#error').textContent(),/Select PCB/);
   await page.locator('#files').setInputFiles(path.join(__dirname,'../fixtures/duplicate-track.kicad_pcb'));await page.locator('#submit').click();
   await page.waitForFunction(()=>document.querySelector('#status').textContent==='complete',{},{timeout:60000});
   assert.match(await page.locator('#metrics').textContent(),/2/);await page.waitForFunction(()=>document.querySelector('#board').naturalWidth>0);assert.match(await page.locator('#trace').textContent(),/Finished/);
   await page.reload();await page.locator('#history button').first().click();await page.waitForFunction(()=>document.querySelector('#status').textContent==='complete');await mobile();
   console.log('Workspace upload, validation, DRC, preview, trace, history and mobile: PASS');
  }
  if(process.env.DEMO_URL){
   await page.goto(process.env.DEMO_URL);await page.waitForFunction(()=>document.querySelector('#status').textContent==='Verified',{},{timeout:30000});
   assert.equal(await page.locator('#n-before').textContent(),'1');assert.equal(await page.locator('#n-after').textContent(),'0');
   await page.locator('#before').click();assert.match(await page.locator('#pcb').getAttribute('src'),/before.svg/);await page.locator('#after').click();await page.waitForFunction(()=>document.querySelector('#pcb').naturalWidth>0);
   await page.locator('#play').click();await page.waitForFunction(()=>document.querySelector('#status').textContent==='Verified',{},{timeout:60000});await mobile();
   const r=await page.request.get(new URL('/design.zip',process.env.DEMO_URL).href);assert.equal(r.status(),200);assert.equal((await r.body()).subarray(0,2).toString(),'PK');
   for(const route of ['/api/history','/api/health','/workspace.py','/../workspace.py','/engine/proad.py'])assert.equal((await page.request.get(new URL(route,process.env.DEMO_URL).href)).status(),404);
   assert.equal((await page.request.post(new URL('/api/runs',process.env.DEMO_URL).href,{data:{operation:'generate'}})).status(),405);
   console.log('Judge replay, PCB tabs, ZIP, mobile and private route denial: PASS');
  }
  assert.deepEqual(errors,[]);
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
