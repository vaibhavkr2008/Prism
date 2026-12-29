// Opt-in end-to-end test. Only the synthetic label and question go to Gemini.
import { chromium } from "playwright-core";
import assert from "node:assert/strict";
import { writeFile } from "node:fs/promises";
const browser = await chromium.launch({
  channel: process.env.BROWSER_CHANNEL || "msedge",
});
try {
  const page = await browser.newPage({
    viewport: { width: 1280, height: 850 },
  });
  const fixture = await browser.newPage({
    viewport: { width: 720, height: 260 },
  });
  await fixture.setContent(
    '<body style="font:42px monospace;background:white;padding:26px">TEST LABEL<br>Box ID: JADE-783<br>Quantity: 46</body>',
  );
  const buffer = await fixture.screenshot();
  await page.goto("http://127.0.0.1:8765/", { waitUntil: "networkidle" });
  await page.locator("#mode").selectOption("JSON");
  await page
    .locator("#file")
    .setInputFiles({ name: "label.png", mimeType: "image/png", buffer });
  await page.locator("#preview img").waitFor();
  await page
    .locator("#prompt")
    .fill(
      "Read the label. Return exactly two keys, id (string) and quantity (number).",
    );
  const start = Date.now();
  await page.locator("#send").click();
  await page.locator(".tools").waitFor({ timeout: 150000 });
  const ms = Date.now() - start;
  const answer = await page.locator(".entry pre, .entry .error").innerText();
  console.log(answer, ms);
  await page.screenshot({ path: "sandbox-scan.png" });
  assert.deepEqual(JSON.parse(answer), { id: "JADE-783", quantity: 46 });
  await writeFile(
    "live-browser.json",
    JSON.stringify(
      { case: "Browser upload to Gemini to JSON", ok: true, ms, answer },
      null,
      2,
    ),
  );
} finally {
  await browser.close();
}
