"""Produce a credential-free, static, bring-your-own-key site."""
import shutil
from pathlib import Path
import re

out = Path("dist/pages")
if out.exists():
    shutil.rmtree(out)
out.mkdir(parents=True,exist_ok=True)
source=Path("web")
mods=Path("node_modules")
for directory in ["web","icons","assets"]:
    (out/directory).mkdir(exist_ok=True)
# Only these client files belong in the public artifact. Desktop endpoints
# and local connection settings are served separately by the Python adapter.
for name in ["ui.js", "studio.js", "logo.svg", "spectrum.svg", "style.css", "verification.html", "scale.html"]:
    contents = (source / name).read_text(encoding="utf8")
    if name.endswith(".html"):
        contents = contents.replace('href="/web/', 'href="./').replace('href="/"', 'href="../"')
    elif name.endswith(".css"):
        contents = contents.replace("url(/assets/", "url(../assets/")
    elif name == "ui.js":
        # Icon URLs are CSS custom properties. Their base can be the stylesheet.
        contents = contents.replace('"url(/icons/"', '"url(" + new URL("./icons/", document.baseURI).href')
        contents = contents.replace('"/web/', '"./web/')
        contents = contents.replace('href="/docs"', 'href="https://github.com/vaibhavkr2008/Prism#api"')
    (out / "web" / name).write_text(contents, encoding="utf8", newline="\n")
(out / "web/hosted.js").write_text(
    Path("hosted.js").read_text(encoding="utf8"), encoding="utf8", newline="\n"
)
html=(source/"index.html").read_text(encoding="utf8")
html=html.replace('src="/web/ui.js"','src="/assets/mermaid.js"></script><script defer src="/web/ui.js"></script><script defer src="/web/hosted.js"')
html=html.replace('href="/docs"', 'href="https://github.com/vaibhavkr2008/Prism#api"')
html=html.replace('<button id="details">','<a id="getBeta" href="https://github.com/vaibhavkr2008/Prism/releases/tag/v0.1.0-beta.2">Download beta</a><button id="details">')
html=html.replace('<button id="fresh">','<button id="connectKey"><i data-i="key-round"></i>Connect Gemini</button><button id="fresh">')
html=html.replace('<button id="dataNav">','<button hidden id="dataNav">')
html=html.replace('<meta charset="UTF-8" />', """<meta charset="UTF-8" />
    <meta http-equiv="Content-Security-Policy" content="default-src 'self'; connect-src 'self' wss://generativelanguage.googleapis.com; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'; form-action 'none'">""")
html=html.replace('name="viewport"', 'name="referrer" content="no-referrer"><meta name="viewport"')
html=html.replace('placeholder="Ask anything, paste an image, or drop a file..."','placeholder="Ask Prism, paste an image or describe an app..."')
html=html.replace('What would you like to test?', 'What would you like to build?')
# Document links resolve from the current project URL, including /Prism/.
html = html.replace('="/web/', '="./web/').replace('="/assets/', '="./assets/')
(out/"index.html").write_text(html,encoding="utf8",newline="\n")
with (out/"web/style.css").open("a",encoding="utf8",newline="\n") as f:
    f.write("""
#connectKey{color:#6941db;background:#ece7ff;margin-bottom:10px;justify-content:center}
#getBeta{color:#6845d9;font-size:14px;font-weight:600;white-space:nowrap;margin-left:auto}
#details{margin-left:0}
#webKey{width:100%;display:block;margin:15px 0}
#connectNow,#disconnect{margin:10px 0}
#inside a{color:#5937ce;margin:10px 0}
#dataNav,.quota{display:none}
@media(max-width:650px){#getBeta{display:none} #details{margin-left:auto}}
""")
paths={"zip.js":"fflate/umd/index.js","mermaid.js":"mermaid/dist/mermaid.min.js"}
sandbox=Path("sandbox.py").read_text(encoding="utf8")
for path,asset in re.findall(r'"([^"]+\.(?:woff2|js))":\s*"([^"]+)"',sandbox):
    paths[path]=asset
for file,rel in paths.items():
    shutil.copyfile(mods/rel,out/"assets"/file)
icons=mods/"lucide-static"/"icons"
scripts = [(source / file).read_text(encoding="utf8") for file in ("ui.js", "studio.js")]
for file in icons.glob("*.svg"):
    if file.stem in html or any(file.stem in code for code in scripts):
        shutil.copyfile(file,out/"icons"/file.name)
print("Static beta assets",len(list((out/"assets").iterdir())))
