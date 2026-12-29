import {chromium} from 'playwright-core'
import assert from 'node:assert/strict'
import {readFile} from 'node:fs/promises'
import {unzipSync,strFromU8} from 'fflate'

const origin=process.env.PRISM_URL||"http://127.0.0.1:8788"
const hosted=process.env.PRISM_WEB==="1"
const browser=await chromium.launch({channel:"msedge"})
const page=await browser.newPage()
page.setDefaultTimeout(8500)
const errors=[]
page.on("pageerror",e=>errors.push(e.stack?.slice(0,250)||e.message))
page.on("response",r=>{if(r.status()>=400)errors.push([r.status(),r.url().split('?')[0]])})
const proposal=JSON.stringify({summary:"Created a two-file app.",files:[{path:"index.html",content:"<h1>Hello Prism</h1>"},{path:"src/main.js",content:"console.log(42)"}]})
try{
 if(hosted){
   await page.addInitScript(answer=>{
     window.WebSocket=class {
       constructor(){setTimeout(()=>this.onopen(),5)}
       send(data){
         let body=JSON.parse(data)
         if(body.setup){this.onmessage({data:JSON.stringify({setupComplete:{}})});return}
         if(body.clientContent){
           window.testPrompt=body.clientContent
           this.onmessage({data:JSON.stringify({toolCall:{functionCalls:[{id:"a",name:"submit_answer",args:{content:answer}}]}})})
         }
       }
       close(){}
     }
   },proposal)
 }else{
   await page.route("**/v1/chat/completions",r=>r.fulfill({json:{choices:[{message:{content:proposal}}]}}))
 }
 await page.goto(origin,{waitUntil:'networkidle'})
 if(hosted){
    await page.click("#connectKey")
    await page.fill("#webKey","mock-browser-credential")
    await page.click("#connectNow")
 }
 await page.click("#studio")
 await page.getByLabel("Project name").fill("Clock")
 await page.locator("#makeWork button").click()
 await page.fill("#notes","UTC default")
 await page.click("#buildNow")
 await page.fill("#prompt","Make a sample")
 await page.click("#send")
 await page.locator('[aria-label="Review files"]').click()
 assert.equal(await page.locator("#workFile option").count(),2)
 await page.click("#saveWork")
 await page.selectOption("#workFile","src/main.js")
 await page.fill("#editor","console.log(55)")
 await page.click("#saveWork")
 await page.reload({waitUntil:"networkidle"})
 await page.click("#studio")
 assert.equal(await page.inputValue("#notes"),"UTC default")
 await page.selectOption("#workFile","src/main.js")
 assert.equal(await page.inputValue("#editor"),"console.log(55)")
 page.once("dialog",modal=>modal.accept())
 await page.click("#revert")
 await page.selectOption("#workFile","src/main.js")
 assert.equal(await page.inputValue("#editor"),"console.log(42)")
 const pending=page.waitForEvent("download")
 await page.click("#zip")
 const file=await pending
 const entries=unzipSync(await readFile(await file.path()))
 assert.equal(strFromU8(entries["src/main.js"]),"console.log(42)")
 assert.equal(strFromU8(entries["index.html"]),"<h1>Hello Prism</h1>")
 assert(!await page.evaluate(()=>JSON.stringify(localStorage).includes("mock-browser-credential")))
 assert.deepEqual(errors,[])
 console.log("Project creation, approval, editing, reload, notes, restore, ZIP contents and credential check passed.")
}finally{console.log(errors.slice(0,8));await browser.close()}
