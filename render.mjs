import { chromium } from "playwright-core";
import {fileURLToPath} from "node:url";

const bundle = fileURLToPath(new URL("./node_modules/mermaid/dist/mermaid.min.js",import.meta.url));
const browser = await chromium.launch({
  channel: process.env.BROWSER_CHANNEL || "msedge",
  chromiumSandbox: true,
});
try {
  const page = await browser.newPage();
  await page.route("**/*", route => route.abort());
  await page.addScriptTag({ path: bundle });
  let input = "";
  process.stdin.setEncoding("utf8");
  for await (const part of process.stdin) input += part;
  const result = await page.evaluate(async ({ source, colors }) => {
    mermaid.initialize({
      startOnLoad: false, securityLevel: "strict", theme: "base",
      maxEdges: 1500, maxTextSize: 50000,
      themeVariables: colors, flowchart: { htmlLabels: false },
    });
    try {
      await mermaid.parse(source);
      const { svg } = await mermaid.render("projectDiagram", source);
      return { svg };
    } catch (error) {
      return { error: error.message.slice(0, 500) };
    }
  }, JSON.parse(input));
  process.stdout.write(JSON.stringify(result));
} finally {
  await browser.close();
}
