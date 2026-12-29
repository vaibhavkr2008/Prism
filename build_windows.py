"""Build from an isolated Python environment and the locked npm install."""
import subprocess
import sys
from pathlib import Path
import shutil

ROOT=Path(__file__).parent
args=[sys.executable,"-m","PyInstaller","--clean","--noconfirm","--windowed","--onefile","--name","Prism","--icon","web/prism.ico",
      "--collect-all","fastembed","--collect-all","onnxruntime","--copy-metadata","fastembed",
      "--collect-data","jsonschema_specifications","--collect-data","tiktoken","--hidden-import","websockets.sync.client",
      "--exclude-module","boto3","--exclude-module","botocore","--exclude-module","torch","--exclude-module","pytest"]
def include(source,target):
    args.extend(["--add-data",f"{source};{target}"])

include("web","web")
include("render.mjs",".")
include(shutil.which("node.exe"),".")
for folder in ("fflate/umd","lucide-static/icons","@fontsource-variable/inter/files","@fontsource-variable/manrope/files","dompurify/dist","marked/lib","swagger-ui-dist","playwright-core"):
    include("node_modules/"+folder,"node_modules/"+folder)
include("node_modules/mermaid/dist/mermaid.min.js","node_modules/mermaid/dist")
for package in ("mermaid","lucide-static"):
    include("node_modules/"+package+"/package.json","node_modules/"+package)
subprocess.run(args+["desktop.py"],check=True,cwd=ROOT)
