# PrivacyLens

PrivacyLens is an AI agent that reads a privacy policy or a form, checks it against the 10 fair information
principles of Canada's private-sector privacy law (PIPEDA), and flags gaps. Every flag cites the exact law
section it is based on and quotes the document. A person approves, edits or rejects every finding before the
final report is produced.

> **Not legal advice.** PrivacyLens gives guidance to help small teams find gaps before a lawyer or auditor
> sees the document. Check important decisions with a qualified lawyer.

![Review screen: the document on the left with the quote highlighted, the finding on the right](docs/screenshots/4-review.png)

## What it does

1. Upload a PDF, Word file or pasted text, pick the document type and the principles to check.
2. IBM Docling splits the document into sections. The retriever pulls the matching PIPEDA text and document
   passages for each of 32 checkable requirements.
3. The checker agent (IBM Granite) writes a finding per requirement: status, quote, citation, explanation,
   suggested fix and confidence. Output is validated, quotes are verified against the document, and citations
   are checked against the retrieved law.
4. A reviewer approves, edits or rejects each finding, with an audit trail.
5. The report (on screen, Markdown and PDF) contains only approved findings and a severity-weighted score.

## Architecture

```mermaid
flowchart LR
    U[Upload<br/>PDF / DOCX / text] --> P[IBM Docling<br/>parse + section]
    P --> R[Retriever<br/>ChromaDB, vector + BM25]
    K[(PIPEDA law chunks<br/>+ 32 requirements)] --> R
    R --> C[Checker agent<br/>IBM Granite]
    C --> V{Validate JSON<br/>verify quote<br/>verify citation}
    V --> H[Human review<br/>approve / edit / reject]
    H --> REP[Report<br/>Markdown + PDF]
    H -. audit trail .-> DB[(SQLite)]
    E[Evaluation harness<br/>labeled test set] -. same checker, offline .-> C
```

| Layer | Tool |
|---|---|
| Front end | React 19, Vite, Tailwind CSS (design tokens in `frontend/src/styles/tokens.css`) |
| Backend | Python, FastAPI, Pydantic |
| Document parsing | IBM Docling (falls back to pypdf / python-docx) |
| LLM | IBM Granite via Ollama, watsonx.ai or any OpenAI-compatible endpoint; built-in rules baseline |
| Embeddings | IBM Granite embedding model (`ibm-granite/granite-embedding-30m-english`) |
| Vector store | ChromaDB (persistent law index, temporary collection per upload) |
| Database | SQLite: documents, analyses, findings, review_actions, review_feedback |
| Evaluation | pandas, scikit-learn, matplotlib |
| Testing and CI | pytest, Playwright, GitHub Actions |
| Packaging | Docker, Docker Compose |
| Agent access | MCP server (`check_document`, `get_findings`, `explain_requirement`) |

## Run it

### With Docker (one command)

```bash
git clone https://github.com/<you>/privacylens.git && cd privacylens
docker compose up --build
```

Open http://localhost:8080 and click **Try a sample document**. This starts with the built-in rules baseline,
so it works with no model or API key.

To use **IBM Granite** locally through Ollama:

```bash
LLM_BACKEND=ollama docker compose --profile granite up --build -d
docker compose exec ollama ollama pull granite3.3:8b
```

To use **watsonx.ai**, copy `.env.example` to `.env` and set `LLM_BACKEND=watsonx`, `WATSONX_API_KEY` and
`WATSONX_PROJECT_ID`. Set `INSTALL_ML=false` to build a small image without Docling and sentence-transformers.

### Local development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-dev.txt -r backend/requirements-ml.txt
cp .env.example .env                       # pick LLM_BACKEND / EMBED_BACKEND
cd backend && python -m app.rag.build_index # one-time, skipped when nothing changed
uvicorn app.main:app --reload               # API on :8000, docs at /docs

cd ../frontend && npm install && npm run dev   # UI on :5173 (proxies /api to :8000)
```

## API

| Method | Path | What it does |
|---|---|---|
| POST | `/documents` | Upload a file (`file`) or text (`text`) with `document_type`; returns a document id |
| POST | `/documents/sample` | Load the built-in sample policy |
| POST | `/documents/{id}/analyze` | Start an analysis (`{"principles": ["P1", ...]}`); returns an analysis id |
| GET | `/analyses/{id}` | Status, progress, findings and score |
| PATCH | `/findings/{id}` | `approve`, `reject` (reason required), `edit` or `reset`, with an optional note |
| POST | `/analyses/{id}/bulk-approve` | Approve pending high-confidence "met" findings |
| GET | `/analyses/{id}/audit` | Every review action with timestamps |
| GET | `/analyses/{id}/report?format=json\|markdown\|pdf` | Final report from approved findings |
| GET | `/evaluation` | Latest evaluation summary (for the Evaluation page) |
| GET | `/health` | Health check |

Interactive OpenAPI docs are at `/docs`.

## How the agent avoids made-up evidence

- **Retrieval first.** The model only sees the law chunks and document passages retrieved for that requirement,
  and must cite one of the retrieved section labels.
- **Strict output.** Every response is validated with Pydantic. Invalid output is retried once with the error
  message; if it fails again the finding is marked "needs review".
- **Quote check.** Every `evidence_quote` must appear in the document (case and whitespace insensitive). If it
  doesn't, the quote is removed and the finding is flagged for review.
- **Citation check.** A citation that wasn't in the retrieved law is replaced and flagged.
- **People decide.** Nothing reaches the report until a reviewer approves it.

## Evaluation

`eval/` holds the harness. A "missing" or "partially met" finding counts as a flagged gap; precision is the
share of flagged gaps that are real, recall the share of real gaps that were flagged.

```bash
python eval/build_testset.py                 # builds the starter set
python eval/run_eval.py --split test         # held-out numbers -> eval/results, eval/charts
python eval/retrieval_eval.py --split dev    # retrieval recall@k, vector vs hybrid
```

**Current results are a baseline on a constructed starter set, not real-world accuracy.** The 16 starter
documents were built from labeled paragraphs by deleting sections or using vaguer wording (see
`eval/LABELING.md`). Measured on the 6 held-out documents with the rules baseline (no LLM):

| Run | Precision | Recall | F1 |
|---|---|---|---|
| Rules baseline, hybrid retrieval, held-out starter set | 0.56 | 0.91 | 0.69 |

Hybrid retrieval raised document recall@1 from 0.64 to 0.73 over vector-only (hash embeddings, dev split).
See `eval/EXPERIMENTS.md`. Granite runs and hand-labeled real policies are next.

![F1 by principle, rules baseline, held-out starter set](eval/charts/f1_by_principle_test.png)

## MCP server

```bash
cd backend && python -m app.mcp.server     # stdio
```

Claude Desktop / Claude Code config:

```json
{"mcpServers": {"privacylens": {"command": "python", "args": ["-m", "app.mcp.server"], "cwd": "/path/to/privacylens/backend"}}}
```

Tools: `check_document`, `get_findings`, `explain_requirement`, `list_requirements`. `tests/test_mcp.py`
starts the server over stdio and calls the tools end to end.

## Tests

```bash
cd backend && pytest -q                      # unit, API (mocked model) and MCP tests
cd frontend && npx playwright test           # end-to-end: sample upload, review, report download
```

GitHub Actions (`.github/workflows/ci.yml`) runs lint, all tests, an evaluation smoke run and a Docker build on
every push and pull request.

## Privacy of the tool itself

Uploaded files are parsed in memory and never written to disk. Extracted text, findings and cached model
results are deleted after 24 hours (`RETENTION_HOURS`). Reviewer verdicts are kept without document text as
labeled feedback for evaluation.

## Project layout

```
backend/app/        main.py (API), config.py, db.py, ingest/, rag/, agent/, report/, mcp/
backend/prompts/    checker_v1.txt, checker_v2.txt, checker_v3.txt
backend/tests/      pytest
frontend/src/       pages/ (Upload, Progress, Results, Review, Report, Evaluation), components/, styles/tokens.css
frontend/tests/e2e/ Playwright
data/               pipeda_law.json, requirements.json, sources.md, samples/
eval/               build_testset.py, run_eval.py, analyze.py, retrieval_eval.py, LABELING.md, EXPERIMENTS.md
docs/               backlog.json, retros.md, screenshots/
```

## Planning

Work is tracked as issues with user stories and acceptance criteria, grouped into four sprints
(`docs/backlog.json`). `python scripts/create_github_board.py <owner>/privacylens` creates the milestones and
issues; retros live in `docs/retros.md`.

## Known limitations

- Guidance, not legal advice. PIPEDA compliance depends on practices, not only on what a policy says.
- The law text in `data/pipeda_law.json` shortens some clauses and summarizes OPC guidance; verify against
  the official sources in `data/sources.md`.
- Only federal PIPEDA. Quebec's Law 25, Alberta and BC PIPA, and sector laws (for example health) are not checked.
- Scanned PDFs without a text layer are rejected (no OCR).
- Evaluation numbers so far come from a constructed starter set and a rules baseline.

## Licence

MIT
