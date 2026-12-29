# Prism test evidence

[Home](../README.md) · [Screenshots](screens/) · [Captured data](live.json) · [How to verify](#reproduce-the-checks)

These examples use a fresh browser profile and synthetic inputs. The model tests ran through the desktop service using Gemini Live. The public site uses each visitor's own credential. The public UI and Windows packaging tests use separate fixtures.

## GitHub Pages

[Launch Prism](https://vaibhavkr2008.github.io/Prism/) · [Deployment source](https://github.com/vaibhavkr2008/Prism/tree/dfe5fe9dcd46e6fff69af923fe825baa2c75a326/.github/workflows) · [Published file audit](pages-audit.json)

The GitHub Pages build served the app under `/Prism/`. All 134 published paths matched the local static files byte for byte and passed the credential pattern checks. Desktop and mobile browser checks loaded the brand assets, fonts, icons and both report pages. The [privacy test](privacy.mjs) rendered Mermaid offline and tested a random credential marker. The [project test](../test_studio.mjs) used a simulated reply to exercise file review, reload, restore and ZIP export.

## From a sentence to a diagram

> Roadmap to become a data analyst at MongoDB

The tester typed the sentence into a new chat with **Auto** selected and pressed Send. Prism recognized the roadmap request, set the diagram type to flowchart and supplied the default left-to-right direction. Gemini wrote the Mermaid. Prism parsed the source locally, rendered the SVG, and switched between preview and source. The user supplied no node IDs, links, or Mermaid syntax.

[Original input](roadmap/prompt.txt) · [Auto source](roadmap/auto.mmd) · [Auto SVG](roadmap/auto.svg) · [Full-size PNG](roadmap/auto.png)

![Live roadmap reply inside Prism](screens/roadmap.png)

| Run | Layout | Nodes | Connections | Elapsed | Files |
| --- | --- | ---: | ---: | ---: | --- |
| Chat in Auto | Left to right | 15 | 14 | 5.036 s | [Source](roadmap/auto.mmd) · [Image](roadmap/auto.png) |
| Direct diagram API | Top down | 22 | 21 | 4.97 s | [Source](roadmap/mongodb.mmd) · [Image](roadmap/mongodb.png) |

Both outputs address the same career question. The generated advice is an example learning plan. The check covers routing, rendering, subject, and structure. It does not verify a company's hiring criteria. The PNGs show the saved SVGs rendered at higher resolution. The .mmd downloads trim trailing spaces. Run lengths come from the original responses.

## How big can Gemini make a Mermaid diagram?

The [generation test](../bench_generation.py) asks for a numbered tree with four children per parent. A correct graph contains the IDs N0 through N(n−1). Each target Ni must have one incoming edge from Nfloor((i−1)/4). The benchmark compares all rendered IDs and directed connections with these sets. A successful render alone can miss a wrong parent.

| Requested nodes | Edges | Source length | Seconds | Result |
| ---: | ---: | ---: | ---: | --- |
| 1,000 | 999 | 11,452 | 22.73 | [Exact](../tree-1000.mmd) |
| 1,501 | — | — | 46.50 | [Validation failed twice](mermaid/mermaid-live.json) |
| 1,200 | 1,199 | 14,052 | 21.09 | [Exact](mermaid/tree-1200.mmd) |
| 1,350 | 1,349 | 16,002 | 23.81 | [Exact](mermaid/tree-1350.mmd) |
| 1,501 | 1,500 | 17,965 | 27.85 | [Rendered, wrong parent](mermaid/limits.json) |
| 1,500 | 1,499 | 17,952 | 27.66 | [Exact](mermaid/tree-1500.mmd) |
| 1,501 | 1,500 | 17,965 | 29.17 | [Exact on repeat](mermaid/tree-1501-second.mmd) |

The largest exact generation in this sample has **1,501 nodes and 1,500 edges**. At that size, one of three recorded requests passed the full check. In the incorrect run, the final node was attached to N375. The correct parent is N374. Only the comparison result was retained for that attempt. The saved successful source can be checked independently. Model generations vary, and long labels, crossing edges, and deep layouts change how much fits. For a large career plan, generate an overview first and expand each phase separately.

**Local renderer boundaries.** The [separate offline test](mermaid/boundaries.json) rendered a synthetic 1,501-node tree and rejected 1,502 nodes because that tree requires 1,501 edges. A two-node source padded with a comment passed at 50,000 UTF-16 units and failed at 50,001. The local subprocess timeout is 25 seconds. The full live request also includes model time. [Raw live measurements](mermaid/limits.json) · [Tree and chain measurements](mermaid/mermaid-expanded.json)

## Search and context

The local adapter indexed 19,000 artificial tickets. Search first checks the record key, then combines text search with local embeddings for natural-language questions. Group counts run over the entire local dataset. The chat adapter sends selected excerpts to Gemini. The public static beta offers file attachments. The full dataset index runs in the Windows or Python adapter.

| Evidence | Result |
| --- | --- |
| [Warm exact IDs](search-after.json) | 40/40 first, 0.23 ms median |
| [Warm field combinations](search-after.json) | 40/40 first, 13.28 ms median |
| [Warm paraphrases](search-after.json) | 40/40 first, 15.53 ms median |
| [Ambiguity checks](context-results.json) | 0/20 unique results on vague prompts, 2/20 with the owner omitted |
| [Context packing](context-results.json) | The earliest fact survived in 40/40 packets with a 1,800-character budget, up from 0/40. This measures inclusion in the assembled prompt. |
| [Live retrieval examples](retrieval-live.json) | Two questions returned the expected synthetic ticket details. |

Local retrieval timings exclude Gemini. The cold semantic query took 1.24 seconds. In the browser, search selected row 7,342 and the count returned 19,000. Two attempts at a broad follow-up returned HTTP 502 because the model skipped the required answer call. A revised prompt explicitly asking for the source fields through the answer function returned the correct city, issue and 29 days. [Live checks](live.json) · [Search](screens/search.png) · [Counts](screens/count.png) · [Answer](screens/grounded.png)

## Image and project runs

| Image reading | Project review |
| --- | --- |
| ![Uploaded test card and extracted ID and quantity](screens/scan.png) | ![Review of the proposed clock JavaScript](screens/project.png) |
| The model read the crate ID and quantity from this [synthetic inventory card](screens/inventory.png) in 3.077 seconds. | The live request proposed a two-file clock using the saved UTC decision. The ZIP file names and the JavaScript after reload were checked. Generated scripts stayed in the editor. |

## Test environments

| Environment | Scope and evidence |
| --- | --- |
| Python | [37 automated tests](unit-tests.txt) covering context, adapter formats, project isolation, validation, indexing, image handling and queue logic. AWS compatibility is covered by local contract tests. |
| Desktop browser | [17 checks](browser-results.json), including a simulated chat response, sanitized markup, attachments, reports and [mobile layout](screens/mobile.png). [Scale UI](scale-ui.txt) checked zoom and local index controls. |
| Windows EXE | [Packaged build](projects-exe.txt) launched with a placeholder key. An intercepted model response tested creation, review, edits, reload, restore and ZIP contents. [Source launcher](projects-local.txt) |
| Static web | [Local build](projects-web.txt) and [published site](projects-public.txt) received simulated model replies for the project tests. [Credential handling](privacy-web.txt) used a random marker with no model request. |
| Release files | [Credential scan](credential-scan.json) checks recognizable patterns across Git history, the staged index, the static build, the live site, and unpacked release members. It cannot establish whether a key was ever shared through another channel. |

## Reproduce the checks

From the project root with the [dependencies installed](../GUIDE.md#build-and-verify-the-release), run these offline checks.

```powershell
python proof/verify.py
python -m unittest discover -v
python -m proof.boundaries
```

The verifier reads the saved graph sources and SVGs. It checks the parent of each node and duplicate edges. The boundary script launches the local renderer and prints fresh measurements. The synthetic search dataset can be rebuilt with the [dataset instructions](../GUIDE.md#large-mermaid-diagrams).

To repeat the browser tests, start the desktop service on its default port, then use a second shell. **The capture script sends live requests and consumes Gemini quota.** It writes new results under the ignored local memory directory. The individual modes are `home`, `roadmap`, `scan`, `project`, and `data`. The data case needs the synthetic index.

```powershell
node test_ui.mjs
node test_scale_ui.mjs
node proof/capture.mjs roadmap
```

To rerun the exact tree prompt, start the adapter with your own key and use a scratch directory for generated sources. The benchmark sends a separate live request per call.

```python
import os
from pathlib import Path
from bench_generation import measure

work = Path(".memory/tree-retest")
work.mkdir(parents=True, exist_ok=True)
os.chdir(work)
print(measure(1501))
```

For public browser checks, set `PRISM_WEB=1` and `PRISM_URL` to the published site, then run `node test_studio.mjs` and `node proof/privacy.mjs`. The first uses a simulated provider. The second checks the key dialog, reload, storage, blocked prompts and local rendering with a synthetic marker. To check locally built downloads, use `python audit_public.py --release dist` after building the static beta and the release packages.
