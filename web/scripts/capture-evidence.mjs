/* Export actual generated audit SVG cards at 2×, with no external resources. */
import {chromium} from 'playwright-core'
import {readFile,access} from 'node:fs/promises'
import {resolve} from 'node:path'
import {fileURLToPath} from 'node:url'
const dir=process.argv[2]
if (!dir) throw Error('Supply directory containing audited SVG cards')
const out=resolve(fileURLToPath(new URL('../../docs/assets/',import.meta.url)))
let executablePath
for(const p of [process.env.ICERX_CHROMIUM,chromium.executablePath(),'/usr/bin/chromium']) if(p){try{await access(p);executablePath=p;break}catch{}}
const browser=await chromium.launch({executablePath,headless:true,args:['--no-sandbox',...(executablePath==='/tmp/chromium'?['--no-zygote','--single-process','--disable-gpu']:[])]})
try{
 const page=await browser.newPage({viewport:{width:800,height:300},deviceScaleFactor:2})
 await page.route('**/*',r=>r.abort())
 for(const kind of ['china-solar','germany-solar','us-unit']){
  const svg=await readFile(resolve(dir,kind+'.svg'),'utf8')
  await page.setContent('<!DOCTYPE html><html><body style="margin:0;background:white">'+svg+'</body></html>')
  await page.locator('svg').screenshot({path:resolve(out,'evidence-'+kind+'.png')})
 }
}finally{await browser.close()}
