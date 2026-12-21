# Deployment Plan — Vercel (UI + API in one project)

The whole chatbot runs as **one Vercel project**. A single FastAPI serverless function serves:

| Path | What |
|------|------|
| `/` | Stitch chat UI (`src/ui/static/index.html`) |
| `/config.js`, `/static/*` | UI assets (`API_BASE_URL` stays empty = same origin) |
| `/health`, `/meta`, `POST /ask` | API |

Because the UI and API share one origin, there is **no `API_BASE_URL` and no CORS configuration** to manage.

---

## 1. Why the stack changed (Railway → Vercel only)

| Before | Now | Reason |
|--------|-----|--------|
| Railway (API) + Vercel (static UI) | Vercel only | Railway trial ended |
| `sentence-transformers` + PyTorch + FAISS | Pure-Python lexical retrieval | Vercel caps a Python function at **250 MB** unzipped; PyTorch alone exceeds it |
| `faiss.index` + `chunks_meta.json` | `chunks_meta.json` only | Retriever scores text directly |

Retrieval keeps the scheme resolver, attribute hints, hard filters, boosts, and `min_score` threshold. The regression tests in `tests/test_retriever.py` still pass.

---

## 2. Repo wiring

| File | Purpose |
|------|---------|
| `index.py` (root) | Vercel's FastAPI entrypoint: `from src.api.app import app` |
| `requirements.txt` | Runtime deps only (fastapi, pydantic, pyyaml, python-dotenv, httpx, openai) |
| `requirements-dev.txt` | Local dev, tests, ingestion (`-r requirements.txt` + uvicorn, bs4, lxml, pytest, streamlit) |
| `.python-version` | `3.12` |
| `.vercelignore` | Excludes `tests/`, `docs/`, `scripts/`, `data/raw/`, `.venv/`, design exports |
| `data/index/chunks_meta.json` | Retrieval index (bundled with the function) |
| `data/processed/*.json` | Scheme facts used for performance-redirect links |

---

## 3. Vercel setup (dashboard)

1. **Project → Settings → General**
   - **Framework Preset:** `FastAPI` (or leave auto-detect).
   - **Root Directory:** empty (repo root).
   - **Build Command / Output Directory / Install Command:** turn all overrides **off**.
2. **Settings → Environment Variables** (Production + Preview):

   | Key | Value |
   |-----|-------|
   | `LLM_PROVIDER` | `groq` |
   | `LLM_API_KEY` | your Groq key (keep this secret; never commit it) |
   | `LLM_MODEL` | `openai/gpt-oss-120b` |

   **Delete** `API_BASE_URL` if it is still set from the old split deploy.
3. **Settings → Deployment Protection:** set Vercel Authentication to **disabled** (or "Only Preview Deployments") so the public Production URL does not show a Vercel login.
4. **Deployments → latest → Redeploy** (untick "Use existing Build Cache"), or push to `main`.

---

## 4. Verify

```bash
curl https://<your-app>.vercel.app/health        # {"status":"ok"}
curl https://<your-app>.vercel.app/meta
curl -X POST https://<your-app>.vercel.app/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"What is the expense ratio of HDFC Large Cap Fund Direct Growth?"}'
```

Then open `https://<your-app>.vercel.app/` and ask a question in the UI.

Notes:
- The first request after idle time is a cold start (a couple of seconds).
- The in-memory rate limiter is per function instance, so limits are approximate on serverless.
- Without `LLM_API_KEY`, answers use the extractive fallback (still sourced and cited).

---

## 5. Daily data refresh

`.github/workflows/scheduled-rebuild.yml` runs at **10:30 AM IST** (05:00 UTC):

1. Installs `requirements-dev.txt` and runs `scripts/rebuild_index.py`.
2. Commits `data/processed/*.json`, `data/index/chunks_meta.json`, and `data/index/index_manifest.json` to `main`.
3. Vercel's Git integration sees the push and **redeploys automatically**, so the live chatbot serves the refreshed index.

No LLM key is needed for the rebuild.

---

## 6. Local run (unchanged)

```bash
pip install -r requirements-dev.txt
uvicorn src.api.app:app --reload   # UI at http://127.0.0.1:8000/
```

---

## 7. Cleanup

- Delete the Railway project/service (it is no longer used).
- Railway-specific files (`railway.toml`, `nixpacks.toml`) and the static-only Vercel config (`vercel.json`, `src/ui/static/package.json`, `build-config.js`) were removed from the repo.
