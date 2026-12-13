# Deployment Plan: Railway (API) + Vercel (Frontend)

Plan to ship the **HDFC Mutual Fund FAQ Assistant** as a split deploy:

| Surface | Host | What ships |
|---------|------|------------|
| **Backend** | [Railway](https://railway.app) | FastAPI RAG API (`src.api.app`) + FAISS index + embeddings/LLM |
| **Frontend** | [Vercel](https://vercel.com) | Latest Stitch chat UI (`src/ui/static/index.html`) |

Locally the UI is still served by FastAPI at `/`. In production, **Vercel owns the UI** and calls the **Railway API** over HTTPS.

---

## 1. Target architecture

```text
Browser
   │
   │  https://<app>.vercel.app
   ▼
┌──────────────────────────────┐
│  Vercel (static)             │
│  index.html (Stitch UI)      │
│  window.API_BASE_URL → API   │
└──────────────┬───────────────┘
               │  GET /health, GET /meta, POST /ask
               │  HTTPS + CORS
               ▼
┌──────────────────────────────┐
│  Railway (Python service)    │
│  uvicorn src.api.app:app     │
│  FAISS index + MiniLM + LLM  │
│  data/processed + data/index │
└──────────────────────────────┘
               │
               ▼
        Groq / OpenAI (LLM)
```

**Out of production scope (for this plan):** Streamlit stub (`src/ui/app.py`), Ollama-only local LLM, serving the UI from Railway `/`.

---

## 2. Source of truth for the “latest frontend”

| Asset | Path | Role |
|-------|------|------|
| **Deploy this** | `src/ui/static/index.html` | Production chat UI (Stitch-implemented) |
| Design reference | `stitch_hdfc_mf_facts_ui/` | Design system / mockups — not the runtime host |
| Optional static mount | `src/ui/static/` via FastAPI `/static` | Keep for local same-origin demos only |

The UI already supports a remote API:

```js
var API_BASE = (window.API_BASE_URL || '').replace(/\/$/, '');
```

Empty `API_BASE` → same-origin (local FastAPI). On Vercel, set `API_BASE_URL` to the Railway public URL.

---

## 3. Prerequisites

1. Project on **GitHub** (required for Railway + Vercel + the daily rebuild Action).
2. Accounts: Railway, Vercel, and an LLM provider (default **Groq**).
3. Committed serve artifacts (or a Railway build step that creates them):
   - `data/processed/*.json`
   - `data/index/faiss.index`
   - `data/index/chunks_meta.json`
   - `data/index/index_manifest.json`
4. Secrets never committed: use platform env vars (not `.env` in git).

---

## 4. Pre-deploy code tasks

**Status: implemented in repo.** Platform wiring (accounts, env values, first deploy) remains manual.

### 4.1 Backend — CORS for Vercel ✅

`src/api/app.py` → `parse_cors_allow_origins()` merges localhost defaults with:

| Variable | Example |
|----------|---------|
| `CORS_ALLOW_ORIGINS` | `https://hdfc-mf-facts.vercel.app,https://hdfc-mf-facts-git-main.vercel.app` |

Documented in `.env.example`. Use `*` only for temporary smoke tests.

### 4.2 Frontend — inject Railway API URL on Vercel ✅

- `src/ui/static/config.js` — default empty `API_BASE_URL` (same-origin locally)
- `index.html` loads `./config.js` before the main script
- `src/ui/static/build-config.js` + `npm run build` overwrite `config.js` from `API_BASE_URL`
- FastAPI also serves `GET /config.js` for local demos

### 4.3 Backend — bind Railway `PORT` ✅

`railway.toml` start command:

```bash
uvicorn src.api.app:app --host 0.0.0.0 --port $PORT
```

### 4.4 Optional hardening ✅

- Health check: `GET /health` (`railway.toml` `healthcheckPath`)
- `SERVE_UI=false` on Railway → `/` returns API pointer JSON; no Stitch mount (Vercel owns UI)
- FAISS artifacts allowlisted in `.gitignore` for scheduler commits

---

## 5. Backend on Railway

### 5.1 Service setup

1. New Railway project → **Deploy from GitHub** → select this repo.
2. Root directory: repo root (needs `src/`, `config.yaml`, `data/`, `requirements.txt`).
3. Runtime: Python 3.11 or 3.12.

### 5.2 Start / build

**Recommended start command**

```bash
uvicorn src.api.app:app --host 0.0.0.0 --port $PORT
```

**Build**

- Default Nixpacks / Railpack install: `pip install -r requirements.txt`
- Expect a **large** image: `sentence-transformers` + PyTorch CPU wheels.
- Prefer committing the FAISS index so first boot does **not** need `rebuild_index.py` (avoids Groww fetch + embedding download on every deploy).

Repo includes `railway.toml` with this start/health config.

### 5.3 Environment variables (Railway)

| Name | Required | Notes |
|------|----------|-------|
| `LLM_PROVIDER` | yes | `groq` (default) or `openai` |
| `LLM_API_KEY` | yes | Hosted LLM key |
| `LLM_MODEL` | recommended | e.g. `openai/gpt-oss-120b` on Groq |
| `LLM_BASE_URL` | optional | Provider override |
| `EMBEDDING_MODEL` | recommended | `all-MiniLM-L6-v2` (must match index) |
| `CORS_ALLOW_ORIGINS` | yes | Full Vercel URL(s), no trailing slash issues |
| `PORT` | set by Railway | Do not hardcode |

Do **not** rely on committing `.env`.

### 5.4 Resources & cold start

| Concern | Guidance |
|---------|----------|
| Memory | Start at **≥1 GB RAM**; bump if MiniLM load OOMs |
| Disk | Index is small; model cache needs space on first boot |
| Cold start | First request after idle may load embedder + open FAISS — warm with `/health` then a cheap `/meta` |
| Timeouts | Vercel → Railway `/ask` can take several seconds (LLM). Keep client timeout ≥ 60s |

### 5.5 Public URL

1. Generate a Railway domain (or attach a custom domain).
2. Verify:
   - `GET https://<railway-host>/health` → `{"status":"ok"}`
   - `GET https://<railway-host>/meta` → schemes + examples
   - `POST https://<railway-host>/ask` with `{"question":"..."}` → answer/refusal envelope
3. Copy this base URL into Vercel as `API_BASE_URL`.

### 5.6 Index freshness on Railway

Daily GitHub Action rebuilds corpus and commits `data/processed` + `data/index`. Railway should **auto-redeploy on push** to the connected branch so the running API picks up new vectors and `last_updated_from_sources`.

If auto-deploy is off: after each successful scheduled rebuild, trigger a Railway redeploy manually or via Railway’s GitHub integration / deploy hook.

**Do not** run the full scheduled scrape *on* Railway by default (ephemeral FS, longer deploys, Groww rate risk). Keep rebuild in GitHub Actions; Railway only serves the committed index.

---

## 6. Frontend on Vercel

### 6.1 What to deploy

Static export of the Stitch UI:

```text
src/ui/static/
  index.html      # required
  config.js       # recommended (API_BASE_URL injection)
  (any future css/assets)
```

### 6.2 Project setup

1. Vercel → **Add New Project** → import the same GitHub repo.
2. Configure (important — do **not** let Vercel pick FastAPI/Python):
   - **Framework Preset:** Other / No framework
   - **Root Directory:** leave as repo root **or** set `src/ui/static`
   - Repo root `vercel.json` builds the static UI only (`outputDirectory: src/ui/static`). Do **not** add a root `package.json` (it can make Railway Nixpacks pick Node instead of Python).
   - Do **not** add a FastAPI `pyproject.toml` `[tool.vercel] entrypoint` — the API stays on Railway
   - Railway is pinned to Python via `nixpacks.toml` + `railway.toml`

If Vercel still errors with “No FastAPI entrypoint…”, open **Project Settings → General → Framework** and set **Other**, then redeploy.

### 6.3 Environment variables (Vercel)

| Name | Required | Notes |
|------|----------|-------|
| `API_BASE_URL` | yes | `https://<your-service>.up.railway.app` (no trailing slash) |

**Build step idea** (add as `build` script when implementing):

```bash
# run from src/ui/static
node -e "require('fs').writeFileSync('config.js', 'window.API_BASE_URL='+JSON.stringify(process.env.API_BASE_URL||'')+';')"
```

Ensure `index.html` includes:

```html
<script src="./config.js"></script>
```

before the main IIFE that reads `window.API_BASE_URL`.

### 6.4 Domains & HTTPS

- Use the default `*.vercel.app` URL first.
- Add a custom domain later; update Railway `CORS_ALLOW_ORIGINS` to match **every** browser origin that loads the UI.

### 6.5 Client behaviour checklist

- Welcome, 3 examples, persistent disclaimer render from `/meta` (or fallbacks).
- `POST /ask` shows answer card (text + one citation + last-updated) or refusal styling.
- Network errors show the error-container treatment (design system), not a raw stack.
- No PII collected in localStorage beyond ephemeral chat UX (architecture: no PII persistence).

---

## 7. End-to-end wiring order

Do this sequence once to avoid CORS/chicken-egg issues:

1. **Commit** index + processed JSON; push to GitHub.
2. **Deploy Railway** with LLM + embedding env; confirm `/health`, `/meta`, `/ask`.
3. **Set** `CORS_ALLOW_ORIGINS` to the *expected* Vercel URL (or `*` temporarily only for smoke tests — tighten before public launch).
4. **Deploy Vercel** with `API_BASE_URL` = Railway URL; confirm UI loads and asks work.
5. **Tighten CORS** to exact Vercel production (+ preview URLs if needed).
6. Confirm **GitHub Actions** scheduled rebuild + Railway auto-redeploy.

```text
GitHub (main)
   ├── push ──► Railway redeploy (API + index)
   ├── push ──► Vercel redeploy (static UI)
   └── cron 10:30 IST ──► rebuild commit ──► Railway redeploy
```

---

## 8. Environment matrix

| Variable | Railway | Vercel | Local |
|----------|---------|--------|-------|
| `LLM_PROVIDER` / `LLM_API_KEY` / `LLM_MODEL` | ✓ | — | `.env` |
| `EMBEDDING_MODEL` | ✓ | — | `.env` |
| `CORS_ALLOW_ORIGINS` | ✓ | — | optional |
| `API_BASE_URL` | — | ✓ | empty (same-origin) or `http://127.0.0.1:8000` |
| `PORT` | platform | — | `8000` |

---

## 9. Security & compliance (deploy-time)

- Store LLM keys only in Railway variables; never in Vercel or the static bundle.
- Public API is unauthenticated (by design for this MVP). Rate-limit at Railway / CDN if abused; app already has Groq-oriented client limits in `config.yaml`.
- Do not log raw questions when PII gate fires (existing safety policy).
- Disclaimer must remain visible in the Vercel UI (already in Stitch HTML).
- Facts-only: no change to refusal paths when deploying.

---

## 10. Cost / ops notes

| Item | Expectation |
|------|-------------|
| Railway | Always-on or sleep-on-idle; watch RAM for torch/MiniLM |
| Vercel | Static hosting — negligible cost at FAQ traffic |
| Groq / OpenAI | Billed per `/ask` that reaches the LLM (refusals may short-circuit) |
| GitHub Actions | Daily rebuild minutes + embedding download on the runner |

---

## 11. Acceptance checklist

### Backend (Railway)

- [ ] `GET /health` returns 200
- [ ] `GET /meta` lists five schemes + three examples + disclaimer
- [ ] Factual `POST /ask` returns ≤3 sentences, one citation, `last_updated_from_sources`
- [ ] Advice / comparison / PII / performance paths return `type: "refusal"` (or performance redirect shape)
- [ ] FAISS loads without rebuilding on boot
- [ ] CORS allows the Vercel origin only (plus local if needed)

### Frontend (Vercel)

- [ ] Latest Stitch UI loads over HTTPS
- [ ] `config.js` / `API_BASE_URL` points at Railway
- [ ] Example chips call `/ask` successfully
- [ ] Answer and refusal cards match design system treatments
- [ ] No mixed-content (HTTPS page → HTTPS API)

### Ops

- [ ] GitHub → Railway and GitHub → Vercel auto-deploy on `main`
- [ ] Scheduled rebuild Action green; Railway picks up new index after push
- [ ] README links to this plan

---

## 12. Rollback

| Layer | Action |
|-------|--------|
| Bad API deploy | Railway → previous successful deployment |
| Bad UI deploy | Vercel → previous deployment / instant rollback |
| Bad corpus | Revert the scheduler commit that updated `data/index` + `data/processed`, redeploy Railway |
| LLM outage | UI shows error state; optional later: extractive fallback already exists in generation path when key missing — keep documented |

---

## 13. Implementation order

**Done in code (1–4, 8):** CORS, `config.js` injection, `railway.toml`, `src/ui/static/vercel.json`, README link.

**Still manual on the platforms:**

5. Deploy Railway → smoke API (`/health`, `/meta`, `/ask`)
6. Deploy Vercel (Root Directory `src/ui/static`, env `API_BASE_URL`) → smoke UI → API
7. Lock CORS to real Vercel origin(s); enable auto-deploy; verify daily rebuild → Railway refresh

---

## 14. Summary

- **Railway** runs the FastAPI RAG backend with the committed FAISS index and LLM secrets.
- **Vercel** hosts the **latest Stitch frontend** (`src/ui/static`) and calls Railway via `API_BASE_URL`.
- **GitHub Actions** (10:30 AM IST) refreshes corpus/index in git; Railway redeploy serves updated facts.
- Before first production traffic: finish CORS + API URL injection (section 4), then follow the wiring order in section 7.
