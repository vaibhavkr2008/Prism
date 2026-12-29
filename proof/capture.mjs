// Opt-in. Uses real model requests against the local desktop service with synthetic inputs.
import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'
import {readFile,writeFile,mkdir} from 'node:fs/promises'
import {unzipSync} from 'fflate'
const url=process.env.PRISM_URL||"http://127.0.0.1:8765/"
assert.ok(['127.0.0.1','localhost'].includes(new URL(url).hostname))
const browser=await chromium.launch({channel:'msedge'})
const page=await browser.newPage({viewport:{width:1440,height:940}})
page.setDefaultTimeout(15000)
const run=process.argv[2]||"all"
const base=process.env.PROOF_DIR||".memory/capture"
await mkdir(base,{recursive:true})
const results={}
const shot=async name=>page.screenshot({path:base+'/'+name+'.png'})
const click=selector=>page.click(selector)
const fill=(sel,text)=>page.fill(sel,text)
const save=async()=>writeFile(base+'/results-'+run+'.json',JSON.stringify(results,null,2)+'\n')
const post=async path=>{
 const ready=page.waitForResponse(r=>r.url().endsWith(path)&&r.request().method()==="POST",{timeout:125000})
 await click("#send")
 const res=await ready
 if(!res.ok())console.log(res.status(),(await res.json()).error?.message?.slice(0,80))
 assert.equal(res.status(),200)
 await page.locator(".tools").last().waitFor()
 return res.json()
}
page.on("pageerror",e=>console.log('Page error',e.message.slice(0,95)))
try{
 await page.goto(url,{waitUntil:"networkidle"})
 if(run==="all"||run==="home"){
    await shot("home")
    await page.setViewportSize({width:390,height:844})
    await shot("mobile")
    await page.setViewportSize({width:1440,height:940})
    await click("#roadmap")
    assert.equal(await page.inputValue("#mode"),"Mermaid")
    await page.fill("#prompt","")
    await page.selectOption("#mode","Auto")
 }
 if(run==="roadmap"||run==="all"){
    const prompt=(await readFile("proof/roadmap/prompt.txt","utf8")).trim()
    await fill("#prompt",prompt)
    const data=await post("/diagrams")
    await page.locator('.chart').waitFor()
    await page.waitForFunction(()=>document.querySelector('.chart').naturalWidth>0)
    await shot("roadmap")
    await page.click(".diagramBar button")
    assert.equal(await page.locator("pre").textContent(),data.mermaid)
    await page.click(".diagramBar button")
    await writeFile(base+"/auto.mmd",data.mermaid)
    await writeFile(base+"/auto.svg",data.svg)
    results.roadmap={prompt,mode:"Auto",counts:await page.locator(".diagramBar span").textContent(),details:await page.locator(".tools span").textContent()}
    await save()
    await click("#fresh")
 }
 if(run==="scan"||run==="all"){
    const scan=await browser.newPage({viewport:{width:640,height:280}})
    await scan.setContent('<style>body{margin:34px;background:#151637;color:white;font:24px Arial}b{color:#89ecda;font-size:18px}h2{margin:26px 0}</style><b>FIELD NOTES &nbsp; / &nbsp; SAMPLE 07</b><h2>Inventory · North lab</h2>Crate ID &nbsp; PM-7419<br>Verified &nbsp; 32 units')
    await scan.screenshot({path:base+'/inventory.png'})
    await scan.close()
    await page.setInputFiles("#file",base+'/inventory.png')
    await page.locator("#preview img").waitFor()
    await page.selectOption("#mode","Scan image")
    await fill("#prompt","Read the inventory card. Give the crate ID and quantity in a small table.")
    const data=await post("/v1/chat/completions")
    const content=data.choices[0].message.content
    results.scan={crate:content.includes('PM-7419'),quantity:content.includes('32'),details:await page.locator(".tools span").textContent()}
    await shot("scan")
    await save()
    assert.ok(results.scan.crate && results.scan.quantity)
    await click("#fresh")
 }
 if(run==="project"||run==="all"){
    await click("#studio")
    await page.getByLabel("Project name").fill("World clock")
    await click("#makeWork button")
    await fill("#notes","Use UTC as the default time zone.")
    await click("#buildNow")
    await fill("#prompt","Create a digital clock with a live time readout. Use the time zone in project memory. Return exactly index.html and clock.js. Keep both small.")
    await post("/v1/chat/completions")
    await click('[aria-label="Review files"]')
    await page.selectOption("#workFile","clock.js")
    await shot("project")
    await click("#saveWork")
    const pending=page.waitForEvent("download")
    await click("#zip")
    const zip=unzipSync(await readFile(await (await pending).path()))
    assert.deepEqual(Object.keys(zip).sort(),["clock.js","index.html"])
    await page.reload({waitUntil:"networkidle"})
    await click("#studio")
    assert.match(await page.inputValue("#notes"),/UTC/)
    await page.selectOption("#workFile","clock.js")
    assert.equal(await page.inputValue("#editor"),new TextDecoder().decode(zip["clock.js"]))
    results.project={zip:Object.keys(zip),reloaded:true,utc:/UTC/.test(await page.inputValue("#editor"))}
    await save()
    await page.keyboard.press("Escape")
    await click("#fresh")
 }
 if(run==="data"||run==="all"){
    if(run==="all")await page.goto(url,{waitUntil:"networkidle"})
    await click("#dataNav")
    await fill("#dataset","prism19k")
    await fill("#term","INC-07342")
    await click("#lookup")
    await page.getByText(/days: 29/).first().waitFor({timeout:90000})
    await shot("search")
    await fill("#group","city")
    await click("#count")
    await page.getByText('19,000',{exact:true}).waitFor()
    await shot("count")
    await click("#useIndex")
    await page.selectOption("#mode","Auto")
    await fill("#prompt","Look up INC-07342. Return the city, issue and days from the source row. Use submit_answer.")
    const out=await post("/v1/chat/completions")
    const answer=out.choices[0].message.content
    results.search={rows:19000,source:out.sources[0].id,city:/Miami/i.test(answer),days:/29/.test(answer),issue:/flicker/i.test(answer)}
    await save()
    await shot("grounded")
    assert.ok(results.search.city&&results.search.days&&results.search.issue)
 }
 console.log(results)
}finally{await browser.close()}
