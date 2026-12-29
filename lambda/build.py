"""Build the private SAM function and a Linux x86-64 upload ZIP."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

folder=Path(__file__).resolve().parent
root=folder.parent
out=root/"dist"
out.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory() as tmp:
    stage=Path(tmp)
    subprocess.run([sys.executable,"-m","pip","install","--target",tmp,"--platform","manylinux2014_x86_64","--python-version","3.12","--implementation","cp","--only-binary=:all:","--no-compile","-r",str(folder/"requirements.txt")],check=True)
    (stage/"bin"/"websockets.exe").unlink(missing_ok=True)
    for f in ["bedrock_bridge.py","live.py","lambda_handler.py","sandbox_image.py"]:
        shutil.copy2(root/f,stage/f)
    shutil.copytree(stage,folder/"runtime",dirs_exist_ok=True)
    shutil.make_archive(str(out/"Prism-Lambda"),"zip",stage)
