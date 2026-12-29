# Prism developer guide

[Back to Prism](README.md) | [Test evidence](proof/README.md) | [Lambda deployment](lambda/README.md)

Prism uses Gemini 4 Live for chat, image reading, source code, structured data and diagrams. The browser beta connects directly to Google using your own key. There is no shared API key or shared inference balance. Use **Connect Gemini** to add a dedicated Gemini key for this tab. Chats, projects and attachments are saved locally. Clearing browser storage clears those local copies. Download your project ZIP before clearing storage.

## Install the Windows beta

1. Download **Prism.exe** from the release. Check the SHA-256 against SHA256SUMS.txt. This is an unsigned Windows x64 one-file beta.
2. Open the executable, enter a Gemini key at the masked prompt and click **Start Prism**. Keep the launcher open and close it when you are finished. It serves on 127.0.0.1:8765, uses Microsoft Edge in app mode and falls back to the default browser. Select a different port using `PRISM_PORT` if you already run the adapter.
3. Select **Projects → Create**. Give the project a name and add notes such as “Python 3.12, SQLite, UTC, no external services.” Save memory. Click **Build in chat** and ask “Create a small expenses tracker with index.html, main.js and styles.css.”
4. Choose **Review files**, compare against the original sources, then apply the changes. You can edit, save, restore recent versions and download a ZIP. Open the ZIP in your chosen IDE to build and test. The editor keeps generated code as text until you choose to use it.

Projects retain their files, five restore points and notes in browser storage across launches. The active project's notes accompany requests. Build project also includes the saved sources in the request sent to Gemini. Disconnect a project in Projects when switching clients. Saved chats are a separate history. Large projects need incremental edits that fit your context budget. The app does not run model-written scripts on your computer. The Windows version adds local search, selectable-text PDFs, Python/JSON validation, and local model endpoints. Embeddings need an initial model download. Local diagram rendering uses Microsoft Edge.

## AWS add-on

[Deployment guide and compatibility matrix](lambda/README.md). Download **Prism-Lambda.zip** for the private Linux Python 3.12 function and **Prism-client.zip** for the Python wrapper and SAM template. Store your Gemini key in AWS Secrets Manager. Only the Lambda runtime needs the secret.

```python
from prism_runtime import PrismRuntime

# Use a separate instance per conversation. Omit memory_turns for stateless operation.
client = PrismRuntime("your-function-arn", region_name="us-east-1", memory_turns=4)
reply = client.converse(
    modelId="existing-model-id",
    messages=[{"role":"user","content":[{"text":"Write a small CSV parser."}]}],
)
print(reply["output"]["message"]["content"][0]["text"])
client.reset()
```

## API

The provider is Gemini regardless of the model alias. The beta supports a subset of Bedrock Runtime. It does not implement arbitrary provider-specific models, AWS Guardrails, tool use, or managed knowledge bases. The private Lambda client can emit Converse-shaped events after receiving a full response. It does not generate realtime token streams.


## Prism sandbox

Run `./.venv/Scripts/python.exe app.py` in PowerShell and open [Prism](http://127.0.0.1:8765/). A key is read from the environment or the hidden terminal prompt. Use Enter to send and Shift+Enter for a new line. Choose a mode with the Auto menu or select a task card. Paste, drag, or attach one file per message.

- Attach a still PNG, JPEG, or WebP under 8 MiB and 20 megapixels. Images are resized to at most 2048 pixels per side and sent to Gemini as an inline JPEG on that turn. Reattach the original for another visual inspection. Other turns use the text history.
- Attach text, CSV, code, or a PDF with selectable text, up to 20,000 characters. PDFs must be unlocked and at most 20 pages. For a scanned PDF, attach a page screenshot. The adapter sends the prompt and selected content to Google on submission. Browser storage keeps your chat and attachments. Open Settings from an existing chat to delete it.
- Use JSON for object validation, Python for syntax validation, and Mermaid for diagrams. Settings controls the project index, context budget, diagram type, theme, direction, caching and system instructions. Run details shows quota and references. Test reports tracks status and latency. Export JSON saves timing and status metadata. Chat replies can be copied or downloaded individually.
- For a clean installation use Node.js, Python 3.12, and the setup commands below. To repeat browser tests with the server running, run `node test_ui.mjs`. The live scripts `sandbox_checks.py`, `extra_checks.py`, and `node live_ui.mjs` use synthetic inputs and consume Gemini quota. Start the two Python scripts with the project virtual environment. See the [verification report](web/verification.html).

Run from this folder in PowerShell. Dependencies are installed in this workspace.

```powershell
.\.venv\Scripts\python.exe app.py
```

Enter a Gemini API key at the hidden prompt or supply `GEMINI_API_KEY` through the process environment. Open [interactive API docs](http://127.0.0.1:8765/docs) while the service runs. Ctrl+C stops it. The unauthenticated API binds to loopback for use by trusted local clients. All clients on the machine share the upstream key and project storage.

For a clean install use Python 3.12, Node.js 22+ and Microsoft Edge. Set `BROWSER_CHANNEL=chrome` to use Chrome. The first embedding request downloads BAAI/bge-small-en-v1.5 through FastEmbed.

```powershell
uv venv --python 3.12
uv pip install -r requirements.txt
npm.cmd ci --ignore-scripts
```

## Use an existing Boto3 application

Use an unsigned local client. No AWS credentials are needed. Set the model ID and keep your text blocks and response handling. Set `LIVE_PROJECT` before starting the server for a default index, or pass an X-Project HTTP header.

```python
import boto3
from botocore import UNSIGNED
from botocore.config import Config

client = boto3.client(
    "bedrock-runtime", region_name="us-east-1",
    endpoint_url="http://127.0.0.1:8765",
    config=Config(signature_version=UNSIGNED, read_timeout=200,
                  retries={"max_attempts": 0}),
)
reply = client.converse(
    modelId="gemini-4-live",
    system=[{"text": "Write Python 3.12 code."}],
    messages=[{"role": "user", "content": [{"text": "Write a retry decorator."}]}],
)
print(reply["output"]["message"]["content"][0]["text"])
```

The local runtime supports text Converse with optional system text, one image on the latest user turn, and a JSON InvokeModel subset for Claude Messages, Nova text messages and Titan Text. Extra inference settings require opt-in best-effort hints. Check [compatibility](lambda/README.md) before switching.

## Use Chat Completions

Direct an OpenAI SDK client at the local service. The placeholder key is for the client SDK. Leave out extra_body for a stateless chat.

```python
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8765/v1", api_key="local")
reply = client.chat.completions.create(
    model="gemini-4-live",
    messages=[{"role": "user", "content": "Describe checkout retries as JSON."}],
    response_format={"type": "json_object"},
    extra_body={"project": "shop", "session": "design", "budget": 12000,
                "pins": "Use the current payment service names."},
)
print(reply.choices[0].message.content)
```

For strict JSON, supply `response_format` with `type: json_schema` and an inline `json_schema.schema` object without references. The adapter validates locally and retries once on invalid JSON or failed diagram validation. Chat supports non-streaming text messages. The upstream model delivers text through a blocking function call. It may skip the call or produce an incomplete file. Check code with your project's tests.

## Local project search and memory

Index selected UTF-8 files from the adapter directory. Repeating the command replaces the matching file's chunks. Use the same relative paths with `--remove` to unindex deleted files.

```powershell
.\.venv\Scripts\python.exe memory.py shop ..\shop\checkout.py ..\shop\README.md
Invoke-RestMethod http://127.0.0.1:8765/search -Method Post -ContentType application/json -Body '{"project":"shop","query":"retry rules","limit":3}'
```

- `POST /v1/embeddings` accepts `{"input":["first","second"]}` and returns 384-dimensional local embeddings. Re-embed existing Titan data to search with this model.
- `/search` ranks project files using vector similarity and SQLite FTS5. The exact vector scan suits smaller projects. File indexing and search run locally.
- Including `project` in chat or diagram requests sends selected excerpts to Gemini. The response lists the selected sources. A `session` saves the latest question and answer in that project's SQLite database. Send only the new question on subsequent calls in that session. Use different session IDs for distinct conversations. Project files are shared across sessions in the same project.
- Pinned text and the latest request get priority. Recent messages, retrieved chunks and excerpts from older turns fill the remaining budget. The default is 24,000 content characters excluding JSON overhead. The model's native context limit still applies. History is stored as plaintext under `.memory`. Stop the service and remove the corresponding project database to forget a whole project.


## Create a diagram

```powershell
$diagram = Invoke-RestMethod http://127.0.0.1:8765/diagrams -Method Post -ContentType application/json -Body '{
  "project":"shop", "kind":"flowchart", "direction":"LR", "theme":"light",
  "colors":{"primaryColor":"#c9efef","lineColor":"#13605a"},
  "prompt":"Show checkout retries. Group external services together."
}'
Set-Content -Path checkout.mmd -Value $diagram.mermaid -Encoding utf8
Set-Content -Path checkout.svg -Value $diagram.svg -Encoding utf8
```

Supported types are flowchart, sequenceDiagram, classDiagram, stateDiagram-v2 and erDiagram. Direction applies to flowcharts. Choose light or dark and optionally override background, primaryColor, primaryTextColor, primaryBorderColor, lineColor and textColor with hex colors. Mermaid parses and renders locally. Check the relationships against the source files.

## Verification

```powershell
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe smoke.py
```

The second command uses the Gemini API with synthetic data, a temporary project, a JSON recall task, a rendered diagram and a Python file edit. It checks Python syntax trees without executing generated code.

## Throughput and latency

Run one process per Google project. The process manages one rolling 60-second ledger for direct requests, background jobs and retries. It reserves an estimated cost before dispatch, then charges Gemini's reported total or a fallback estimate for a minute after completion. The estimate includes a setup and expected answer allowance, plus 8,000 tokens for opted-in session reuse. This local guard is approximate. Google enforces the actual quota across all clients.

- `LIVE_TPM` defaults to 65000. Match the value to your [active project limits](https://aistudio.google.com/rate-limit). Increasing this setting only changes local admission.
- `LIVE_CONCURRENCY` defaults to 3. Choose a value within your project's concurrent session cap, allowing for up to two parked connections when using Live reuse.
- `GET /stats` shows recent token charges, reservations, upstream calls, queue depth, cache hits and connection reuse. The counters reset at restart.
- `wait_seconds` controls admission wait. Synchronous requests default to 65 seconds and queued jobs to 600. Use zero for immediate admission or rejection. Provider throttling starts a 60-second cooldown. A background job with at least 60 seconds configured can retry once after a provider throttle.
- `cache_ttl` enables in-process exact reply caching and combines identical in-flight requests. The default is off. Set 1–3600 seconds on stateless chat or diagrams, or use the X-Cache-Ttl header on Converse. The cache holds at most 128 entries. The response reports off, miss, joined or hit. A hit still runs any project context retrieval. Chat responses include latency_ms. Cached results bypass Gemini.
- `reuse_live: true` requires project and session. The service can reuse a completed, idle WebSocket for the same named session, key and system instructions for up to 40 idle seconds and three turns total. History in a reused socket can include prior references beyond the latest retrieval budget. Use fresh connections for strict per-request context isolation. Closed connections are replaced on the next call. Named sessions always skip caching.
- `validate_as: "python"` checks Python syntax locally and retries once with feedback. Generated code is never executed. JSON validation and Mermaid rendering remain available separately. A missing function result triggers a retry and an explicit failure if repeated.

### Submit a job from PowerShell

```powershell
$payload = @{
  messages = @(@{role="user";content="Write a Python function that counts words"})
  cache_ttl = 120
  validate_as = "python"
} | ConvertTo-Json -Depth 5
$job = Invoke-RestMethod http://127.0.0.1:8765/jobs -Method Post -ContentType application/json -Body $payload
do {
  Start-Sleep -Milliseconds 300
  $state = Invoke-RestMethod "http://127.0.0.1:8765/jobs/$($job.id)"
} while ($state.status -in "queued", "running")
if ($state.status -eq "failed") { throw $state.error }
$state.result.choices[0].message.content
Invoke-RestMethod http://127.0.0.1:8765/stats
```

POST /jobs accepts the chat body and returns HTTP 202 with a job ID. Poll GET /jobs/{id} for the result. Acknowledgement time measures enqueueing. New generations still incur network and inference latency. The queue accepts 128 waiting jobs. Job data and results expire after about an hour.

By default pending jobs live in memory. To use Redis, set `LIVE_REDIS_URL` before starting the service, e.g. `$env:LIVE_REDIS_URL="redis://127.0.0.1:6379/0"`. Redis receives the full queued request and completed result. Run one adapter process per Redis queue. On startup the service reloads queued jobs and marks interrupted running jobs failed. Redis persistence depends on the server's configuration. The scheduler, session pool and response cache remain process-local. The optional Redis test uses `fakeredis`.

## Search a large dataset in Prism

Open **Search data** and choose project `prism19k` for the synthetic ticket demo on this machine. Search for `INC-07342` or `Soren Miami monitor display flashes`. Try **Count all records** with field `city`. Choose **Use this index in chat** and ask for resolution time by ID. Run details shows the selected rows and the size of the packed context. Clear Project index in Settings to disconnect.

To import your own file from PowerShell, replace the path and identifier column with the ones in your data.

```powershell
.\.venv\Scripts\python.exe records.py mydata "C:\data\tickets.csv" --key id
```

CSV requires a header, JSONL one object per line. Both use UTF-8. The importer embeds locally in batches of 256 fragments. It publishes the replacement for a given project/source after all rows have been staged. Use a stable `--source` for renamed files. The default source name is the filename. Choose a distinct project for unrelated data. For a file without stable keys, lexical and vector search still work. IDs with punctuation and digits work best for direct lookup. Keep large datasets out of ordinary chat attachments.

- `POST /search` accepts `{"project":"prism19k","query":"INC-07342","limit":6}` and returns matching text with source, part, row and ID. Row numbers count logical records starting at one. An ID can correspond to multiple fragments. Search runs on the local machine. The local embedding model may download on its first use.
- `POST /records/count` accepts `{"project":"prism19k","field":"city"}`. Omit field for a total or pass source to restrict the count. Counts cover all imported rows. Grouped responses show the 100 largest groups and flag truncation. Missing columns are excluded from the grouping.
- `POST /v1/chat/completions` with a project performs retrieval and sends the chosen packet to Gemini. It includes your question, pins, recent turns and optional older excerpts. Source citations and the context breakdown are included in the response. Selected data becomes available to the upstream API. Search by itself stays local.
- The adapter packs a default 24,000 characters for pins and the serialized request packet. The final request must fit. Recent exchanges are kept together, and earlier passages are ranked by shared words and IDs. The browser retains past text locally. Named server sessions load 32 recent exchanges and retrieve earlier indexed passages by similarity. The local budget excludes model setup, image input, validation retries and history already on reused Live sockets. Reattach images for fresh visual analysis.

## Large Mermaid diagrams

Choose **Mermaid** in the task menu and describe a diagram for Gemini or paste raw source beginning with a supported Mermaid header for local rendering. Click the preview to zoom. Local rendering is also available at `POST /diagrams/render` with `{"source":"flowchart TD\nA --> B"}`. The renderer allows up to 1,500 edges, 50,000 UTF-16 units and 25 seconds. For exact dataset graphs, construct the edges from the records locally and render them directly. Use smaller subgraphs for dense or deep structures.

[Scale benchmark](web/scale.html) · [1,501-node source](proof/mermaid/tree-1501-second.mmd). To regenerate the synthetic dataset in a fresh checkout run `bench_data.py` and then `records.py prism19k .memory/benchmark19k.csv --source tickets.csv` with the virtual environment. Run `bench_search.py after` and `bench_context.py` for local checks. The before comparison requires the original snapshot in .memory/before.py. Run `bench_mermaid.py results.json` for local rendering. `bench_generation.py` requests live Gemini generations, consumes quota and rewrites the captured generation results. `node test_scale_ui.mjs` uses a temporary browser profile against the running server.

## Build and verify the release

From a Windows checkout with Python 3.12, Edge, Node 22+ and npm:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt pyinstaller boto3
npm.cmd ci --ignore-scripts
.\.venv\Scripts\python -m unittest -q
.\.venv\Scripts\python build_windows.py
.\.venv\Scripts\python lambda/build.py
.\.venv\Scripts\python build_public.py
```

The Windows build uses PyInstaller, the installed Node executable and the static frontend dependencies. The GitHub Pages workflow deploys only the static files in `dist/pages/`. For a local preview, run `python -m http.server 8788 --bind 127.0.0.1 --directory dist/pages`. The same build works under a repository subpath. No provider credentials are required to build. For desktop browser checks set PRISM_URL to the running adapter and run `node test_studio.mjs`. For the public browser test set PRISM_WEB=1 and PRISM_URL to the site. The test simulates the model reply, edits the project, reloads, restores and checks both files in the exported ZIP.

The live model sometimes omits the required function response. Retry with a smaller change or a more explicit request for the files and desired output. Monitor provider usage in Google AI Studio. No app-side setting increases a provider quota.

## Verify GitHub Pages

From a clean checkout run `npm ci --ignore-scripts` and `python build_public.py`. The workflow publishes the browser files in `dist/pages`. The app uses the visitor's key in the browser. Each website origin has its own browser storage.

Run these checks with the project dependencies and Microsoft Edge installed.

```powershell
$env:PRISM_URL = 'https://vaibhavkr2008.github.io/Prism/'
$env:PRISM_WEB = '1'
node test_studio.mjs
node proof/privacy.mjs
python audit_public.py --origin $env:PRISM_URL
```

The last command compares the deployed files to the local build and checks common credential patterns. Wait for the latest [Pages deployment](https://github.com/vaibhavkr2008/Prism/actions/workflows/pages.yml) to finish before comparing revisions.
