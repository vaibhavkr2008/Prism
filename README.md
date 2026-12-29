<p align="center">
  <img src="web/logo.svg" width="86" height="86" alt="Prism logo">
</p>
<h1 align="center">Prism</h1>
<p align="center"><strong>Turn a prompt into a diagram, a searchable answer, or a project you can download.</strong></p>
<p align="center">
  <a href="https://prism-gemini-live-beta.softhaven8192.chatgpt.site/"><strong>Open the web beta</strong></a> &nbsp; · &nbsp;
  <a href="https://github.com/vaibhavkr2008/Prism/releases/download/v0.1.0-beta.2/Prism.exe">Windows x64</a> &nbsp; · &nbsp;
  <a href="lambda/README.md">AWS Lambda</a> &nbsp; · &nbsp;
  <a href="proof/README.md">Test evidence</a> &nbsp; · &nbsp;
  <a href="GUIDE.md">Developer guide</a>
</p>

[![Prism beta home with the roadmap shortcut, image scanning, code, diagrams and JSON](proof/screens/public.png)](https://prism-gemini-live-beta.softhaven8192.chatgpt.site/)

Prism connects to **Gemini 4 Live**. It asks the model to deliver a complete answer through a function call. You can use the result as text, JSON, source files, or a rendered diagram. The Windows adapter also exposes a local API and searches your own records.

## Try a roadmap

Choose **Try a roadmap**, or type this directly into a new chat in **Auto** and press Send.

> Roadmap to become a data analyst at MongoDB

Prism selected Mermaid and produced the diagram below in **5.04 seconds**. Select **View source** to inspect its connections, click the diagram to zoom, or download the editable source and SVG.

<p align="center"><a href="proof/roadmap/auto.png"><img src="proof/roadmap/auto.png" width="465" alt="Generated MongoDB analyst roadmap branching into foundations, MongoDB, analytics, and application prep"></a></p>
<p align="center"><a href="proof/roadmap/auto.mmd">Mermaid source</a> &nbsp; · &nbsp; <a href="proof/roadmap/auto.svg">SVG</a> &nbsp; · &nbsp; <a href="proof/screens/roadmap.png">Chat screenshot</a> &nbsp; · &nbsp; <a href="proof/roadmap/mongodb.png">Second run with 22 nodes</a></p>

## See what ran

| Read an image | Review generated code |
| --- | --- |
| [![Prism extracting an inventory ID and count](proof/screens/scan.png)](proof/screens/scan.png) | [![Reviewing a generated project in Prism](proof/screens/project.png)](proof/screens/project.png) |
| Gemini read the ID and quantity from a synthetic inventory card. | The clock project used the saved time zone. The test checked both ZIP entries and the JavaScript after reload. |

| Search a local index | Ask Gemini about a match |
| --- | --- |
| [![Search result in the 19,000-row synthetic dataset](proof/screens/search.png)](proof/screens/search.png) | [![Prism using the matching ticket to answer the question](proof/screens/grounded.png)](proof/screens/grounded.png) |
| Search and full-table counts run locally on the desktop adapter. | The adapter sends selected excerpts to Gemini and returns the source rows with the reply. |

### Measured results

| Test | Result | Evidence |
| --- | --- | --- |
| Largest exact live Mermaid tree | **1,501 nodes** · 1,500 edges · 17,965 characters · 29.17 seconds | [Saved source](proof/mermaid/tree-1501-second.mmd) |
| Local rendering | 1,500-edge ceiling and 50,000 UTF-16 units tested separately | [Boundary runs](proof/mermaid/boundaries.json) |
| 19,000 synthetic tickets | Correct first result on 120/120 targeted warm searches, 0.23 ms median for IDs | [Search results](proof/search-after.json) |
| Long conversation | Earlier fact retained in 40/40 assembled context packets within a 1,800-character budget | [Context checks](proof/context-results.json) |
| Regression checks | 37 Python tests and 17 browser checks passed | [Test log](proof/unit-tests.txt) · [Browser results](proof/browser-results.json) |

At 1,501 nodes, an earlier request failed validation and another produced a valid chart with the last node connected to the wrong parent. The successful run matched every edge. Real roadmaps often need more space for labels. The [full report](proof/README.md) includes the failures, offline verifier, and instructions for repeating the live tests.

## Pick a runtime

| Where | What you can do | Start here |
| --- | --- | --- |
| **Browser** | Chat, attach images, generate diagrams, review project changes, keep local notes and download ZIPs | [Open Prism](https://prism-gemini-live-beta.softhaven8192.chatgpt.site/) and choose **Connect Gemini** |
| **Windows** | Add local retrieval, selectable PDF text, code and JSON checks, and local API endpoints | [Download the unsigned beta](https://github.com/vaibhavkr2008/Prism/releases/tag/v0.1.0-beta.2) and compare the [SHA-256 sums](https://github.com/vaibhavkr2008/Prism/releases/download/v0.1.0-beta.2/SHA256SUMS.txt) |
| **Python** | Call the adapter from an existing application and set project, memory and context budgets | [Installation and examples](GUIDE.md#prism-sandbox) |
| **AWS Lambda** | Integrate the supported Converse, InvokeModel and streaming operations through a private function | [Function ZIP](https://github.com/vaibhavkr2008/Prism/releases/download/v0.1.0-beta.2/Prism-Lambda.zip) · [Client ZIP](https://github.com/vaibhavkr2008/Prism/releases/download/v0.1.0-beta.2/Prism-client.zip) · [Compatibility matrix](lambda/README.md) |

## API

Run the Windows launcher or the Python service. A diagram request takes a sentence and returns Mermaid, SVG, and request metadata.

```python
import json
from pathlib import Path
from urllib.request import Request, urlopen

payload = {"prompt": "Roadmap to become a data analyst at MongoDB", "direction": "LR"}
request = Request("http://127.0.0.1:8765/diagrams",
                  data=json.dumps(payload).encode(),
                  headers={"Content-Type": "application/json"})
with urlopen(request, timeout=120) as response:
    diagram = json.load(response)

Path("roadmap.mmd").write_text(diagram["mermaid"], encoding="utf-8")
Path("roadmap.svg").write_text(diagram["svg"], encoding="utf-8")
```

The adapter also accepts chat completions and selected Bedrock-style requests. Gemini handles generation and image interpretation. Prism handles local retrieval, context packing, caching, scheduling, diagram layout and file export. Workloads still share the project's real Gemini quota. [API reference](GUIDE.md#api) · [Search setup](GUIDE.md#search-a-large-dataset-in-prism) · [Build instructions](GUIDE.md#build-and-verify-the-release)

## Keys and data

The web beta asks each visitor for a key and connects directly to Google. The credential stays in the active tab until you clear it or reload. Use the masked key field. Chats, project files and attachments persist in browser storage. Active project notes and selected content accompany requests. Review proposed edits before applying them or running code from a downloaded ZIP.

Windows accepts a key at launch. Lambda reads its own secret at runtime. The [release checks](proof/credential-scan.json) and [browser privacy test](proof/privacy-web.txt) use synthetic inputs in their published evidence. [Audit script](audit_public.py) · [Release files](https://github.com/vaibhavkr2008/Prism/releases/tag/v0.1.0-beta.2)
