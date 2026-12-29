# Prism · First public beta

[Open the web app](https://prism-gemini-live-beta.softhaven8192.chatgpt.site/) · [Project guide](https://github.com/vaibhavkr2008/Prism#install-the-windows-beta) · [Lambda setup](https://github.com/vaibhavkr2008/Prism/blob/main/lambda/README.md)

## Choose your download

- **Prism.exe** — Windows x64 app. Enter your own Gemini key at launch. This beta is unsigned. Check its SHA-256 against **SHA256SUMS.txt** before running.
- **Prism-Lambda.zip** — Private Python 3.12 Linux x86-64 Lambda function with dependencies. Set the handler to `lambda_handler.handler` and `KEY_SECRET_ARN` to an existing Secrets Manager ARN. Give the function role permission to read the secret.
- **Prism-client.zip** — Python client, example, deployment instructions and SAM template.
- **THIRD-PARTY-NOTICES.zip** and **SHA256SUMS.txt** — dependency notices and hashes.

## Try a coding task

Open **Projects**, create a project and save a note such as “Use UTC.” Click **Build in chat**. Ask for a clock with index.html and main.js using the saved time zone. Review and approve the proposed files. Edit the sources, restore an earlier version, or download a ZIP for your IDE.

The web app connects directly to Google using the visitor's own key. Chats, project notes and attachments are saved in that browser. Gemini receives the selected context and files. The Windows build adds local dataset search, PDF reading and HTTP endpoints.

## Verification

- 37 automated tests passed locally. Six runtime contract tests use simulated Lambda and Gemini responses.
- The packaged Windows application passed the project editor test, rendered a Mermaid diagram, produced a 384-value embedding, indexed a CSV and found its record.
- A live Gemini request produced the two clock files using the saved UTC decision. An earlier attempt ended without an answer function call. Retry with a smaller change if this occurs.
- Browser tests checked review, editing, memory across reload, restore and ZIP contents using deterministic replies. The public site returned HTTP 200 and passed the editor workflow with a simulated WebSocket.

## Compatibility

The Python adapter supports a subset of Bedrock Runtime through the Prism client. That includes Converse, selected JSON InvokeModel bodies and buffered ConverseStream events. Model aliases route to Gemini. Tool calling, guardrails, Knowledge Bases, native embeddings and real-time token streaming need separate integrations. Lambda deployment to AWS is left to the operator.
