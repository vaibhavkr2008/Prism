import {chromium} from "playwright-core"
import assert from 'node:assert/strict'
const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL||"msedge"})
const page=await browser.newPage()
page.setDefaultTimeout(30000)
const failures=[]
page.on("pageerror",e=>failures.push(e.message))
try{
 await page.goto(process.env.SANDBOX_URL||"http://127.0.0.1:8765/",{waitUntil:"networkidle"})
 await page.click("#dataNav")
 await page.fill("#dataset","prism19k")
 await page.fill("#term","INC-07342")
 await page.click("#lookup")
 await page.getByText(/days: 29/).first().waitFor()
 assert.match(await page.locator("#matches").innerText(),/Miami/)
 await page.fill("#group","city")
 await page.click("#count")
 await page.getByText("19,000",{exact:true}).waitFor()
 assert.match(await page.locator("#matches").innerText(),/Seattle/)
 await page.click("#useIndex")
 await page.locator("#mode").selectOption("Mermaid")
 await page.fill("#prompt","flowchart TD\nA-->B\nB-->C")
 await page.click("#send")
 await page.locator('img.chart').waitFor()
 await page.locator('img.chart').click()
 await page.click("#zoomToggle")
 assert.ok(await page.locator("#zoomArea img").evaluate(img=>img.naturalWidth>0))
 await page.keyboard.press("Escape")
 assert.equal(failures.length,0)
 console.log("Search, counts, chat project, local rendering, zoom OK")
}finally{
 console.log(failures)
 await browser.close()
}
