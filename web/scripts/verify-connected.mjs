import {chromium} from 'playwright-core';
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import {createServer} from 'node:net'
import {fileURLToPath} from 'node:url'
import {resolve} from 'node:path'
import {access} from 'node:fs/promises'
import assert from 'node:assert/strict'
const root=resolve(fileURLToPath(new URL('../../',import.meta.url)))
let py=process.env.ICERX_PYTHON||resolve(root,'.venv/bin/python')
try{await access(py)}catch{py=process.env.ICERX_PYTHON||'python'}
const temp=createServer();await new Promise(r=>temp.listen(0,'127.0.0.1',r))
const port=temp.address().port;await new Promise(r=>temp.close(r));const origin=`http://127.0.0.1:${port}`
const child=spawn(py,['-m','uvicorn','icerx_renewable.api.app:create_app','--factory','--host','127.0.0.1','--port',String(port)],{cwd:root,env:{...process.env,PYTHONPATH:resolve(root,'src')},stdio:['ignore','ignore','pipe']})
let logs='';child.stderr.on('data',x=>logs+=x.toString())
let browser
try{
 let ready=false
 for(let i=0;i<50;i++){try{if((await fetch(origin+'/healthz')).ok){ready=true;break}}catch{}await new Promise(r=>setTimeout(r,150))}
 assert.ok(ready,'local application failed to start: '+logs.slice(-2000))
 let executablePath;for(const x of [process.env.ICERX_CHROMIUM,chromium.executablePath(),'/usr/bin/chromium'])if(x){try{await access(x);executablePath=x;break}catch{}}
 browser=await chromium.launch({executablePath,headless:true,args:['--no-sandbox',...(executablePath==='/tmp/chromium'?['--no-zygote','--single-process','--disable-gpu']:[])]})
 const page=await browser.newPage({viewport:{width:1440,height:1000}});page.setDefaultTimeout(7000)
 const successful=[],errors=[];let annual=null,dispatch=null;
 page.on('response',async r=>{if(r.ok()&&r.url().endsWith('/api/v2/simulate/ai-datacenter'))annual=await r.json()});
 page.on('request',r=>{if(r.url().endsWith('/api/v2/grid/dispatch'))dispatch=r.postDataJSON()})
 page.on('response',r=>{if(r.url().includes('/api/v2/')&&r.ok())successful.push(new URL(r.url()).pathname)})
 page.on('pageerror',e=>errors.push(e.message))
 await page.goto(origin+'/workbench/');await page.getByRole('heading',{name:'Renewable value-chain pulse'}).waitFor()
 await page.getByRole('button',{name:'Connected',exact:true}).click();await page.getByText('Fixed EIA reference, not a live refresh.',{exact:false}).first().waitFor();
 assert.ok(successful.includes('/api/v2/value-chain'))
 await page.getByRole('button',{name:'Global Ember',exact:true}).click()
 await page.getByLabel('Area',{exact:true}).selectOption('CN')
 await page.getByText('CN · all-sectors',{exact:false}).first().waitFor()
 await page.getByRole('button',{name:/Compare editions/}).click();await page.getByText('Fixed EIA reference, not a live refresh.',{exact:false}).first().waitFor()
 assert.ok(successful.includes('/api/v2/compare'))
 await page.getByRole('button',{name:/AI & BESS sandbox/}).click();await page.getByRole('button',{name:'Run connected scenario'}).click();await page.getByText('Annual load',{exact:true}).waitFor()
 assert.ok(successful.includes('/api/v2/simulate/ai-datacenter'))
 await page.getByRole('button',{name:'24h synthetic dispatch'}).click();await page.getByRole('button',{name:'Run configured engine'}).click();await page.getByText('Connected computed result',{exact:true}).waitFor({timeout:60000});assert.ok(dispatch&&annual);assert.equal(dispatch.load_mw,500);for(const [a,b] of [['solar_capacity_mw','solar_capacity_gw'],['wind_capacity_mw','wind_capacity_gw'],['battery_power_mw','bess_power_gw'],['battery_energy_mwh','bess_energy_gwh']])assert.ok(Math.abs(dispatch[a]-Number(annual.data[b])*1000)<1e-6);assert.ok(successful.includes('/api/v2/grid/dispatch'))
 await page.getByRole('button',{name:/Claim auditor/}).click();await page.getByRole('button',{name:/Example · verified/}).click();await page.getByRole('button',{name:'Audit claim'}).click();await page.getByText('VERIFIED',{exact:true}).waitFor()
 await page.getByRole('button',{name:/Research desk/}).click()
 await page.getByRole('button',{name:'Run research'}).click()
 await page.getByRole('heading',{name:'Evidence and workflow'}).waitFor()
 assert.equal(await page.locator('tbody tr').count(),54)
 assert.ok(successful.includes('/api/v2/research'))
 // UI-only model mock from the real deterministic reference, no external provider call.
 const fixtureResponse=await fetch(origin+'/api/v2/research',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:'Compare China, US, and Germany solar generation 2020-2025',mode:'deterministic'})});const fixture=await fixtureResponse.json();const ev=fixture.evidence[0];fixture.narrative_summary=`${ev.value} ${ev.unit} [${ev.source_id}].`;fixture.mode='model';await page.route('**/api/v2/research',async route=>{assert.equal(route.request().postDataJSON().mode,'model');await route.fulfill({json:fixture})});
 await page.getByLabel('Research mode',{exact:true}).selectOption('model');await page.getByRole('button',{name:'Run research'}).click();await page.getByRole('heading',{name:'Model-assisted narrative · numeric citations checked'}).waitFor();await page.getByRole('button',{name:'Show evidence '+ev.source_id}).click();assert.equal(await page.locator('tr.evidence-highlight').count(),1)
 assert.ok(successful.includes('/api/v2/audit'));assert.deepEqual(errors,[])
 console.log('Real connected FastAPI research views verified:',[...new Set(successful)].join(', '))
}finally{if(browser)await browser.close();child.kill();await once(child,'exit').catch(()=>{})}
