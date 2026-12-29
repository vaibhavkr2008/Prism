"""Prepare beta downloads using only the explicitly listed files. No keys or data."""
import hashlib
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

dist=Path("dist")
with ZipFile(dist/"Prism-Lambda.zip") as bundle:
    assert bundle.testzip() is None
    names=bundle.namelist()
    for name in ("lambda_handler.py","sandbox_image.py","live.py","bedrock_bridge.py"):
        assert bundle.read(name)==Path(name).read_bytes()
    assert not any(name.endswith((".pyd",".dll",".exe",".pem.key",".env",".sqlite",".db")) for name in names)
    assert any(name.endswith(".so") and "PIL" in name for name in names)
    assert sum(i.file_size for i in bundle.infolist())<250*1024*1024

with ZipFile(dist/"Prism-client.zip","w",ZIP_DEFLATED) as out:
    for file in ["prism_runtime.py","lambda/README.md","lambda/template.yaml","lambda/requirements.txt"]:
        out.write(file)
    out.writestr("requirements.txt","boto3>=1.35,<2\n")
    out.writestr("example.py",'''import os
from prism_runtime import PrismRuntime

runtime = PrismRuntime(os.environ["PRISM_FUNCTION"], region_name=os.environ.get("AWS_DEFAULT_REGION"))
result = runtime.converse(
    modelId="gemini-4-live",
    messages=[{"role":"user","content":[{"text":"Return the single word connected."}]}],
)
print(result["output"]["message"]["content"][0]["text"])
''')

def notices():
    for base in [Path("node_modules"),Path(".venv/Lib/site-packages"),Path("lambda/runtime")]:
        for path in base.rglob("*"):
            if path.is_file() and path.name.lower().startswith(("license","copyright","copying","notice","authors")) and path.stat().st_size<=2000000 and path.suffix not in (".exe",".pyd",".py",".dll",".pyc"):
                yield path,base.name+"/"+path.relative_to(base).as_posix()
    import sys
    yield Path(sys.base_prefix)/"LICENSE.txt","python/LICENSE.txt"

with ZipFile(dist/"THIRD-PARTY-NOTICES.zip","w",ZIP_DEFLATED) as bundle:
    for path,name in notices():
        if path.is_file():
            bundle.write(path,name)
    bundle.writestr("node/LICENSE.txt",(dist/"node-license.txt").read_bytes())

with (dist/"SHA256SUMS.txt").open("w",encoding="ascii") as target:
    for name in ["Prism.exe","Prism-Lambda.zip","Prism-client.zip","THIRD-PARTY-NOTICES.zip"]:
        path=dist/name
        with path.open("rb") as stream:
            checksum=hashlib.file_digest(stream,"sha256").hexdigest()
        print(checksum,"",name,file=target)
        print(name,path.stat().st_size)
