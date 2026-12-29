"""Inspect released Prism surfaces without reporting credential values or file contents."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urljoin
from zipfile import ZipFile
from concurrent.futures import ThreadPoolExecutor
import httpx


RULES = [
    rb"AQ\.[\w-]{35,}",
    rb"(?<![\w-])AIza[\w-]{35}(?![\w-])",
    rb"(?<![\w-])(?:gh[pousr]_|github_pat_)[\w-]{28,}",
    rb"(?<![A-Za-z0-9+/])AKIA(?![A-Z0-9]{9}EXAMPLE)[A-Z0-9]{16}(?![A-Za-z0-9+/])",
    rb"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----",
    rb"(?i:(?:GEMINI_API_KEY|GOOGLE_API_KEY)\s*[:=]\s*['\"][A-Za-z0-9._-]{25,})",
    rb"(?i:(?:\?key=|&key=)[a-z0-9._-]{32,})",
]
MATCH=re.compile(b"|".join(RULES))

# Match UTF-16LE runs in place. Removing NULs can join unrelated symbols in DLLs.
WIDE=re.compile(rb"(?:[\x21-\x7e]\x00){30,}")
def inspect(data):
    if MATCH.search(data):
        return 1
    return int(any(MATCH.search(run[0][::2]) for run in WIDE.finditer(data)))


def history():
    objects=subprocess.check_output(["git","rev-list","--objects","--all"]).splitlines()
    scanned=found=0
    for obj in objects:
        oid=obj.split()[0].decode()
        if subprocess.check_output(["git","cat-file","-t",oid]).strip()==b"tree":continue
        data=subprocess.check_output(["git","cat-file","-p",oid])
        if data.startswith(b"tree "):data=data.split(b"\n\n",1)[-1]
        found+=inspect(data)
        scanned+=1
    staged=subprocess.check_output(["git","ls-files","--stage","-z"]).split(b"\0")
    for line in staged:
        if not line:continue
        found+=inspect(subprocess.check_output(["git","cat-file","blob",line.split()[1]]))
        scanned+=1
    return {"history_and_index":scanned,"flagged":found}


def files(folder):
    paths=[f for f in folder.rglob("*") if f.is_file() and ".git" not in f.parts]
    return {"files":len(paths),"flagged":sum(inspect(p.read_bytes()) for p in paths)}


def archive(path):
    if path.suffix.lower()==".exe":
        from PyInstaller.archive.readers import CArchiveReader
        data=CArchiveReader(str(path))
        members=[n for n in data.toc if n!="PYZ.pyz"]
        pyz=data.open_embedded_archive("PYZ.pyz")
        flags=0
        for n in members:
            raw=data.extract(n) or b""
            if inspect(raw):
                print("Inspect member",n)
                flags+=1
        flags+=sum(inspect(pyz.extract(n,raw=True) or b"") for n in pyz.toc)
        return {"members":len(members)+len(pyz.toc),"flagged":flags}
    with ZipFile(path) as z:
        files=[f for f in z.namelist() if not f.endswith("/")]
        return {"members":len(files),"flagged":sum(inspect(z.read(p)) for p in files)}


def site(origin):
    def check(url):
        with httpx.Client(follow_redirects=True,timeout=35) as c:
            res=c.get(urljoin(origin,url))
            res.raise_for_status()
            path = url.lstrip("/") or "index.html"
            local = Path("public-site/dist") / path
            expected=local.read_bytes()
            served=res.content
            if path.endswith(".html") and served!=expected:
                # The hosting edge sometimes inserts its challenge script just before </body>.
                # Always scan the complete response, including that script, for secrets.
                original,sep,tail=expected.rpartition(b"</body>")
                if sep and served.startswith(original) and served.endswith(sep+tail):
                    addition=served[len(original):-len(sep+tail)]
                    if (addition.startswith(b"<script>") and addition.endswith(b"</script>")
                            and b"/cdn-cgi/challenge-platform" in addition
                            and addition.count(b"<script>")==1):
                        served=expected
            if expected != served:
                print("Remote content changed",path)
                return 1
            return inspect(res.content)
    paths=["/"]+["/"+p.relative_to("public-site/dist").as_posix() for p in Path("public-site/dist").rglob("*") if p.is_file() and p.name!="index.html"]
    with ThreadPoolExecutor(6) as pool:
        return {"urls":len(paths),"flagged":sum(pool.map(check,paths))}


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--origin")
    cli.add_argument("--release",type=Path)
    cli.add_argument("--output",type=Path)
    args=cli.parse_args()
    findings={"git":history(),"static":files(Path("public-site/dist"))}
    if args.release:
        manifest=args.release/"SHA256SUMS.txt"
        if inspect(manifest.read_bytes()):
            raise SystemExit("Review checksum file privately.")
        for line in manifest.read_text(encoding="ascii").splitlines():
            digest,name=line.split()
            if Path(name).name!=name:
                raise SystemExit("Invalid release name.")
            path=args.release/name
            with path.open("rb") as stream:
                if hashlib.file_digest(stream,"sha256").hexdigest()!=digest:
                    raise SystemExit("Checksum mismatch.")
            findings[name]=archive(path)
    if args.origin:
        findings["public"]=site(args.origin)
    if args.output:
        args.output.write_text(json.dumps(findings,indent=2)+"\n")
    print(json.dumps(findings))
    if any(part["flagged"] for part in findings.values()):
        raise SystemExit("Inspect matching files privately before publishing.")
