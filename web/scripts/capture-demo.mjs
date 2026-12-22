/* Actual browser captures of the bundled workbench for repository media. */
import {chromium} from 'playwright-core';
import {readFile,mkdir,access} from 'node:fs/promises';
import {createServer} from 'node:http';
import {resolve,extname} from 'node:path';
import {fileURLToPath} from 'node:url';
const site=resolve(fileURLToPath(new URL('../dist/',import.meta.url)));
const screenshot=fileURLToPath(new URL('../../docs/assets/workbench-v4.png',import.meta.url));
const frames=process.argv[2]||'/tmp/icerx-renewable-demo-frames';
await mkdir(frames,{recursive:true});
const server=createServer(async(req,res)=>{
 try{const route=new URL(req.url,'http://localhost').pathname.replace(/^\/demo\/?/,'')||'index.html';
 const path=resolve(site,route);if(!path.startsWith(site+'/'))throw new Error('Invalid path');
 res.writeHead(200,{'Content-Type':({'.html':'text/html','.js':'text/javascript','.css':'text/css'})[extname(path)]||'application/octet-stream'});res.end(await readFile(path));
 }catch{res.writeHead(404);res.end('Not found')}
});
await new Promise(r=>server.listen(0,'127.0.0.1',r));
let browser;
try{
 let exe;for(const p of [process.env.ICERX_CHROMIUM,chromium.executablePath(),'/usr/bin/chromium'])if(p){try{await access(p);exe=p;break}catch{}}
 if(!exe)throw Error('Chromium unavailable')
 browser=await chromium.launch({executablePath:exe,args:['--no-sandbox',...(exe==='/tmp/chromium'?['--no-zygote','--single-process','--disable-gpu']:[])],headless:true})
 const page=await browser.newPage({viewport:{width:1360,height:880},deviceScaleFactor:1})
 await page.goto(`http://127.0.0.1:${server.address().port}/demo/`);await page.getByRole('heading',{name:'Renewable value-chain pulse'}).waitFor();
 await page.locator('canvas').first().waitFor();await page.waitForTimeout(500);await page.screenshot({path:screenshot})
 let n=0;const frame=async()=>{await page.waitForTimeout(150);await page.screenshot({path:resolve(frames,'frame-'+String(n++).padStart(2,'0')+'.png')})}
 await page.getByRole('button',{name:/Claim auditor/}).click();await frame();await frame()
 await page.getByRole('button',{name:'Audit claim'}).click();await frame();await frame()
 await page.getByRole('button',{name:/Example · verified/}).click();await page.getByRole('button',{name:'Audit claim'}).click();await frame();await frame()
 await page.getByRole('button',{name:/Value-chain pulse/}).click();await frame()
 await page.getByLabel('Focus year').selectOption('2024');await frame()
 await page.getByRole('button',{name:/Compare editions/}).click();await frame()
 await page.getByRole('button',{name:'Global Ember',exact:true}).click();await page.getByRole('heading',{name:'Global comparison lab'}).waitFor();await frame();await frame()
 await page.getByRole('button',{name:/AI & BESS sandbox/}).click();await frame()
 await page.getByLabel('Continuous IT / campus load').focus();await page.keyboard.press('ArrowRight');await page.keyboard.press('ArrowRight');await frame()
 await page.getByRole('button',{name:/Research desk/}).click();await page.getByRole('button',{name:'Global 2025 wind and solar generation share and emissions intensity'}).click();await page.getByRole('button',{name:'Run frozen example'}).click();await page.getByText('Frozen preset: Global 2025',{exact:false}).waitFor();await frame();await frame()
 console.log('Actual screenshots captured:',n,frames)
}finally{if(browser)await browser.close();server.close()}
