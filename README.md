# Mutual Fund FAQ Assistant (Facts-Only RAG)

A lightweight Retrieval-Augmented Generation (RAG) assistant that answers **factual** questions about selected **HDFC Mutual Fund** schemes. It retrieves from a curated corpus, returns short source-backed answers, and **refuses** investment advice or comparisons.

**Facts-only. No investment advice.**

## Overview

| Item | Detail |
|------|--------|
| Product type | Facts-only mutual fund FAQ chatbot |
| AMC | HDFC Mutual Fund |
| Approach | Constrained RAG (retrieve → generate → validate) |
| Non-goals | Advice, rankings, return calculations, PII collection |

Typical factual questions: expense ratio, exit load, minimum SIP, ELSS lock-in (if applicable), riskometer, benchmark, and high-level process notes (e.g. statements).

## Selected AMC & schemes

**AMC:** HDFC Mutual Fund

| Scheme | Source URL |
|--------|------------|
| HDFC Mid Cap Fund - Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |
| HDFC Small Cap Fund - Direct Growth | https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth |
| HDFC Large Cap Fund - Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| HDFC Silver ETF FoF - Direct Growth | https://groww.in/mutual-funds/hdfc-silver-etf-fof-direct-growth |
| HDFC Multi Cap Fund - Direct Growth | https://groww.in/mutual-funds/hdfc-multi-cap-fund-direct-growth |

## Setup

1. Use **Python 3.11+** (on Windows this repo often uses `py -3`)
2. Create and activate a virtual environment
3. Install dependencies: `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and set `LLM_API_KEY` if using a hosted LLM (extractive fallback works without a key)
5. Rebuild the corpus index if needed (fetch → extract → chunk → FAISS):

```bash
py -3 scripts/rebuild_index.py
# offline rebuild from existing raw/processed:
# py -3 scripts/rebuild_index.py --skip-fetch
```

### Scheduled rebuild (GitHub Actions)

A workflow refreshes the corpus every day at **10:30 AM IST** (05:00 UTC):

- File: [`.github/workflows/scheduled-rebuild.yml`](.github/workflows/scheduled-rebuild.yml)
- Steps: fetch Groww pages → extract → chunk → embed → FAISS index
- Commits updated `data/processed/*.json` and `data/index/` (`faiss.index`, `chunks_meta.json`, `index_manifest.json`)
- Also runnable manually: Actions → **Scheduled corpus rebuild** → **Run workflow**

After the job pushes, pull (or redeploy) so the running API serves the new index. Answers include `last_updated_from_sources` from that rebuild.

**Requirements:** the project must be on GitHub with Actions enabled and write access for `GITHUB_TOKEN` on the default branch (allow the Actions bot to push if branch protection is on). No LLM API key is required for the rebuild.

Verify config loads:

```bash
py -3 -c "from src.config import load_config; c = load_config(); print(c['amc'], len(c['corpus']))"
```

**Note:** The local vector store is **FAISS** (architecture also allows Chroma). Chroma was skipped here because `chroma-hnswlib` needs Microsoft C++ Build Tools on Windows.

### Run the API + UI

The Stitch-designed chat UI is served by FastAPI at `/` (same process as the API):

```bash
uvicorn src.api.app:app --reload
# UI:    http://127.0.0.1:8000/
# API:   http://127.0.0.1:8000/health  |  /meta  |  POST /ask
# Docs:  http://127.0.0.1:8000/docs
```

Design source: `stitch_hdfc_mf_facts_ui/` (implemented in `src/ui/static/index.html`).

Optional Streamlit stub (points you to the HTML UI):

```bash
streamlit run src/ui/app.py
```

### CLI (debug)

```bash
python -m src.ask "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"
python -m src.ask --json "Should I invest in HDFC Mid Cap?"
```

## Architecture

See the detailed design in [`docs/architecture.md`](docs/architecture.md).

## Deployment

Production split deploy (Railway API + Vercel Stitch UI): [`docs/deployment-plan.md`](docs/deployment-plan.md).

**Wiring already in the repo**

| Piece | Location |
|-------|----------|
| Railway start + health | `railway.toml` |
| Vercel static UI | Root `vercel.json` (Framework = Other; not FastAPI). No root `package.json` (keeps Railway on Python). |
| API URL injection | `src/ui/static/build-config.js` writes `config.js` from `API_BASE_URL` |
| CORS | `CORS_ALLOW_ORIGINS` (comma-separated; see `.env.example`) |
| API-only mode | `SERVE_UI=false` on Railway once Vercel hosts the UI |

**Railway env (minimum):** `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, `CORS_ALLOW_ORIGINS`, `SERVE_UI=false`  
**Vercel env:** `API_BASE_URL=https://<your-railway-host>` (no trailing slash)

High level:

1. **Offline:** fetch allowlisted scheme pages → extract facts → field-aware chunks → embeddings → local vector index  
2. **Online:** PII/intent gate → retrieve → constrained LLM answer → format (≤3 sentences, one citation, last-updated footer)

Implementation sequence: [`docs/implementation-plan.md`](docs/implementation-plan.md)  
Problem context: [`docs/problemStatement.md`](docs/problemStatement.md)

## Project status

| Phase | Status |
|-------|--------|
| 0 — Foundations | Complete |
| 1 — Corpus & Index | Complete (fetch, extract, chunk, embed, FAISS index) |
| 2 — RAG Core | Complete (retrieve → generate → format → CLI) |
| 3 — Safety | Complete (PII, intent, performance redirect, tests) |
| 4 — API & UI | Complete (FastAPI + Streamlit over HTTP) |
| 5 — Harden & Deliver | Not started |

## Limitations

> To be expanded in Phase 5. Expected constraints:

- Corpus limited to the five HDFC Direct Growth schemes above
- No investment advice, comparisons, or return calculations
- Figures can drift between index rebuilds until the daily GitHub Actions job (10:30 AM IST) or a manual `scripts/rebuild_index.py` run; answers include a last-updated stamp
- Not a substitute for official SID / KIM / factsheet documents

## Disclaimer

**Facts-only. No investment advice.**

This tool provides source-backed factual information only. It does not recommend funds, assess suitability, or provide financial advice. Always verify details on official AMC / AMFI / SEBI materials before making decisions.
