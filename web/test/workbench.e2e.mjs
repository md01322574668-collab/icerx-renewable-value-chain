import {chromium} from 'playwright-core';
import assert from 'node:assert/strict'
import {readFile,access,stat} from 'node:fs/promises';
import {createServer} from 'node:http'
import {resolve,join,extname} from 'node:path'
import {fileURLToPath} from 'node:url'
import {after,before,test} from 'node:test'
const dist=resolve(fileURLToPath(new URL('../dist/',import.meta.url))),types={'.html':'text/html','.js':'text/javascript','.css':'text/css','.json':'application/json'}
let server,origin,launchOptions
before(async()=>{
 server=createServer(async(req,res)=>{
  try{
   let route=new URL(req.url,'http://localhost').pathname.replace(/^\/(icerx-renewable-value-chain|workbench)\/?/,'');
   if(route.startsWith('/'))route=route.slice(1);if(!route)route='index.html'
   const path=resolve(dist,decodeURIComponent(route));if(path!==dist&&!path.startsWith(dist+'/'))throw Error('Invalid path')
   const body=await readFile(path);res.writeHead(200,{'Content-Type':types[extname(path)]||'application/octet-stream'});res.end(body)
  }catch{res.writeHead(404);res.end('Not found')}
 });await new Promise(r=>server.listen(0,'127.0.0.1',r));origin=`http://127.0.0.1:${server.address().port}`
 const candidates=[process.env.ICERX_CHROMIUM,chromium.executablePath(),'/usr/bin/chromium'].filter(Boolean);let executablePath
 for(const c of candidates){try{await access(c);executablePath=c;break}catch{}}
 if(!executablePath)throw Error('Chromium unavailable. Run npx playwright-core install chromium or set ICERX_CHROMIUM.')
 launchOptions={executablePath,headless:true,args:['--no-sandbox',...(executablePath==='/tmp/chromium'?['--no-zygote','--single-process','--disable-gpu']:[])],env:{...process.env,XDG_CACHE_HOME:process.env.XDG_CACHE_HOME||'/tmp/icerx-browser-cache'}}
});
after(()=>{if(server)server.close()})
async function check(viewport){
 const browser=await chromium.launch(launchOptions); try{
 const page=await browser.newPage({viewport});page.setDefaultTimeout(5000);const errors=[],external=[],api=[]
 page.on('pageerror',e=>errors.push(e.message));page.on('request',r=>{if(!r.url().startsWith(origin)&&!r.url().startsWith('blob:'+origin))external.push(r.url());if(r.url().includes('/api/'))api.push(r.url())})
 await page.goto(origin+'/icerx-renewable-value-chain/');await page.getByRole('heading',{name:'Renewable value-chain pulse'}).waitFor()
 assert.equal(await page.getByText('312.38',{exact:false}).count()>0,true)
 assert.ok(await page.getByRole('button',{name:'Connected',exact:true}).isDisabled())
 await page.locator('canvas').first().waitFor();await page.locator('canvas').first().evaluate(el=>el.dataset.instanceProbe='retained');await page.getByLabel('Focus year').selectOption('2024');assert.ok((await page.getByText('2024 energy mix').count())>0);assert.equal(await page.locator('canvas').first().getAttribute('data-instance-probe'),'retained')
 await page.getByRole('button',{name:'Inspect L1 / L2'}).click();await page.getByRole('heading',{name:'ATB representative technology benchmarks'}).waitFor();await page.getByText('163.8419',{exact:false}).first().waitFor();await page.getByRole('button',{name:'Hide source panels'}).click()
 await page.getByRole('button',{name:'Global Ember',exact:true}).click();await page.getByRole('heading',{name:'Global electricity pulse'}).waitFor()
 await page.getByLabel('Area',{exact:true}).selectOption('CN');assert.ok(await page.getByText('China · Wind and solar history').count()>0)
 assert.ok((await page.getByText('2,301.16',{exact:false}).count())>0)
 await page.getByRole('button',{name:/Compare editions/}).click();await page.getByRole('heading',{name:'Compare renewable build-out'}).waitFor()
 await page.getByLabel('From year').selectOption('2024');assert.ok((await page.getByText('2024 → 2025',{exact:false}).count())>0)
 const dl=page.waitForEvent('download');await page.getByRole('button',{name:/Download CSV/}).click();const csv=await dl;assert.equal(csv.suggestedFilename(),'icerx-renewable-compare.csv')
 await page.getByRole('button',{name:'Global Ember',exact:true}).click();await page.getByRole('heading',{name:'Global comparison lab'}).waitFor();assert.ok((await page.getByText('China minus United States',{exact:false}).count())>0)
 await page.getByRole('button',{name:/Across years/}).click();await page.getByLabel('From year').selectOption('2024');assert.ok(await page.getByText('2025 minus 2024',{exact:false}).count()>0)
 await page.getByRole('button',{name:/AI & BESS sandbox/}).click();await page.getByRole('heading',{name:'AI load & battery sandbox'}).waitFor()
 assert.ok((await page.getByText('4.38',{exact:false}).count())>0)
 await page.getByLabel('Continuous IT / campus load').focus();await page.keyboard.press('ArrowRight')
 await page.getByText('4.468',{exact:false}).first().waitFor()
 await page.getByRole('button',{name:/Reset assumptions/}).click();await page.getByLabel('Scenario year').selectOption('2028');await page.getByText('4.392',{exact:false}).first().waitFor()
 await page.getByRole('button',{name:/Claim auditor/}).click();await page.getByRole('heading',{name:'Evidence-backed claim auditor'}).waitFor()
 await page.getByRole('button',{name:'Audit claim'}).click();await page.getByText('MISLEADING UNIT',{exact:true}).waitFor()
 await page.getByRole('button',{name:/Example · verified/}).click();await page.getByRole('button',{name:'Audit claim'}).click();await page.getByText('VERIFIED',{exact:true}).waitFor()
 await page.getByLabel('Claim value').fill('<img src=x onerror="window.evil=1">');await page.getByRole('button',{name:'Audit claim'}).click();await page.getByText('UNVERIFIABLE',{exact:true}).waitFor();assert.equal(await page.evaluate(()=>window.evil),undefined)
 // V4 cards, advanced solver fixture, research and actual Chinese view.
 await page.getByRole('button',{name:/Example · verified/}).click();await page.getByRole('button',{name:'Audit claim'}).click()
 let graphic=page.waitForEvent('download');await page.getByRole('button',{name:'SVG',exact:true}).click();assert.equal((await graphic).suggestedFilename(),'icerx-claim-audit.svg')
 graphic=page.waitForEvent('download');await page.getByRole('button',{name:'PNG 2×',exact:true}).click();assert.equal((await graphic).suggestedFilename(),'icerx-claim-audit.png')
 await page.getByRole('button',{name:/AI & BESS sandbox/}).click()
 await page.getByRole('heading',{name:'Advanced scenario engines'}).waitFor()
 await page.getByRole('button',{name:'24h synthetic dispatch'}).click()
 await page.getByText('Maximum balance error',{exact:false}).waitFor()
 await page.getByRole('button',{name:/Research desk/}).click()
 await page.getByRole('button',{name:'Run frozen example'}).click()
 await page.getByText('Frozen preset:',{exact:false}).waitFor()
 assert.equal(await page.locator('tbody tr').count(),18)
 await page.getByRole('button',{name:'Model a hypothetical 500 MW AI data center wind, solar and storage scenario'}).click();await page.getByRole('button',{name:'Run frozen example'}).click();await page.getByText('Frozen scenario:',{exact:false}).waitFor();assert.equal(await page.locator('tbody tr').count(),6)
 await page.getByRole('button',{name:'Global 2025 wind and solar generation share and emissions intensity'}).click();await page.getByRole('button',{name:'Run frozen example'}).click();await page.getByText('Frozen preset: Global 2025',{exact:false}).waitFor();assert.ok(await page.locator('tbody tr').count()>=3)
 await page.getByRole('button',{name:'中文',exact:true}).click()
 await page.getByRole('heading',{name:'来源可追溯研究工作台'}).waitFor();assert.equal(await page.locator('html').getAttribute('lang'),'zh-CN');await page.getByRole('button',{name:'全球 2025 年风光发电占比及排放强度'}).waitFor()
 await page.getByRole('button',{name:/价值链脉冲/}).click()
 await page.getByRole('heading',{name:'新能源价值链脉冲'}).waitFor()
 await page.getByText('风光装机',{exact:true}).first().waitFor()
 await page.getByRole('button',{name:'EN',exact:true}).click()
 await page.getByRole('heading',{name:'Renewable value-chain pulse'}).waitFor()
 assert.deepEqual(errors,[]);assert.deepEqual(external,[]);assert.deepEqual(api,[])
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),`Horizontal overflow at ${viewport.width}`)
 await page.close()
 }finally{await browser.close()}
}
test('desktop 1440px: five views, data, exports, explicit offline and XSS checks',async()=>check({width:1440,height:1000}))
test('mobile 320px: complete five-view interaction without horizontal overflow',async()=>check({width:320,height:844}))
