// Browser regression tests, with deterministic replies for UI-only assertions.
import { chromium } from "playwright-core";
import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
const browser = await chromium.launch({
  channel: process.env.BROWSER_CHANNEL || "msedge",
});
const page = await browser.newPage({
  viewport: { width: 1440, height: 900 },
  acceptDownloads: true,
});
page.setDefaultTimeout(4500);
const errors = [],
  passed = [];
page.on("pageerror", (e) => errors.push(e.message));
page.on("response", (r) => {
  if (r.status() >= 400) errors.push(r.status() + " " + r.url());
});
const check = (test, label) => {
  assert.ok(test, label);
  passed.push(label);
};
try {
  await page.goto("http://127.0.0.1:8765/", { waitUntil: "networkidle" });
  await page.screenshot({ path: "sandbox-desktop.png" });
  const docs = await browser.newPage();
  await docs.goto("http://127.0.0.1:8765/docs");
  await docs.locator(".opblock").first().waitFor({ timeout: 9000 });
  check(
    (await docs.locator(".opblock").count()) >= 8,
    "Local interactive API docs",
  );
  await docs.close();
  console.log(await page.locator("body").innerText(), errors);
  const button = (name) => page.getByRole("button", { name, exact: true });
  await button("Run details").click();
  await page.locator("dialog[open]").waitFor();
  check(await page.locator("dialog").isVisible(), "Quota and request details");
  await page.keyboard.press("Escape");
  await button("Settings").click();
  await page.locator("#cache").fill("37");
  await button("Save settings").click();
  await page.reload();
  await button("Settings").click();
  check(
    (await page.locator("#cache").inputValue()) === "37",
    "Persistent settings",
  );
  await page.keyboard.press("Escape");
  await button("Scan image").click();
  await page.locator("#send").click();
  check(
    (await page.locator("#notice").innerText()).includes("Attach"),
    "Scan requires a file",
  );
  await page
    .locator("#file")
    .setInputFiles({
      name: "broken.png",
      mimeType: "image/png",
      buffer: Buffer.from("bad"),
    });
  await page.waitForFunction(
    () => document.querySelector("#notice").textContent.length > 0,
  );
  check(
    !(await page.locator("#preview").isVisible()),
    "Corrupt image rejected",
  );
  const img = await page.locator(".brand img").screenshot();
  await page
    .locator("#file")
    .setInputFiles({ name: "sample.png", mimeType: "image/png", buffer: img });
  await page.locator("#preview img").waitFor();
  check(await page.locator("#preview img").isVisible(), "Attachment preview");
  await button("Remove attachment").click();
  check(!(await page.locator("#preview").isVisible()), "Remove attachment");
  await page
    .locator("#file")
    .setInputFiles({ name: "sample.png", mimeType: "image/png", buffer: img });
  await page.locator("#preview img").waitFor();
  const inputs = [];
  await page.route("**/v1/chat/completions", (route) => {
    inputs.push(route.request().postDataJSON());
    return route.fulfill({
      json: {
        choices: [
          { message: { content: '**Good** <img src=x onerror="throw 1">' } },
        ],
        usage: { total_tokens: 45 },
        cache: "off",
      },
    });
  });
  await page.locator("#prompt").press("Enter");
  await page.locator(".tools").waitFor();
  check(
    inputs[0].image.startsWith("data:image/png") && inputs[0].cache_ttl === 0,
    "Image sent without cache",
  );
  check(
    (await page.locator(".entry strong").innerText()) === "Good" &&
      (await page.locator(".entry img[src=x]").count()) === 0,
    "Sanitized Markdown",
  );
  await page.locator("#mode").selectOption("Auto");
  await page.locator("#prompt").fill("Follow up");
  await page.locator("#prompt").press("Enter");
  await page.locator(".tools").nth(1).waitFor();
  check(
    inputs[1].messages.length === 3 && !inputs[1].image,
    "Follow-up history and attachment scope",
  );
  await page
    .locator("#file")
    .setInputFiles({
      name: "example.csv",
      mimeType: "text/csv",
      buffer: Buffer.from("a,b\n12,45"),
    });
  await page.locator("#preview span").waitFor();
  await page.locator("#mode").selectOption("Summarize");
  await page.locator("#send").click();
  await page.locator(".tools").nth(2).waitFor();
  check(
    inputs[2].messages.at(-1).content.includes("12,45") &&
      inputs[2].pins.includes("Summarize"),
    "CSV and summary mode",
  );
  await button("New chat").click();
  await page.locator("#recent button").first().click();
  check((await page.locator(".tools").count()) === 3, "Chat restored");
  await button("Test reports").click();
  const downloaded = page.waitForEvent("download");
  await button("Export JSON").click();
  const file = await downloaded;
  const meta = JSON.parse(await readFile(await file.path(), "utf8"));
  check(
    meta.length === 3 && !JSON.stringify(meta).includes("Follow up"),
    "Metadata-only report",
  );
  await page.keyboard.press("Escape");
  await button("New chat").click();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: "sandbox-mobile.png" });
  check(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
    "Mobile width",
  );
  await button("Toggle sidebar").click();
  check(await page.locator("#rail").isVisible(), "Mobile sidebar");
  await page.locator("#veil").click({ position: { x: 360, y: 90 } });
  check(!(await page.locator("#rail").isVisible()), "Sidebar dismissal");
  check(errors.length === 0, "No page or HTTP errors");
} finally {
  console.log(passed, errors);
  await writeFile(
    "browser-results.json",
    JSON.stringify({ passed, errors }, null, 2),
  );
  await browser.close();
}
