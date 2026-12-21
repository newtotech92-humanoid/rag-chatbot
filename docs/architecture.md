# Architecture: Mutual Fund FAQ Assistant (Facts-Only RAG)

## 1. Purpose

This document defines the system architecture for a **lightweight, facts-only RAG assistant** for HDFC mutual fund schemes. The product context is Groww-style FAQ Q&A: short, source-backed answers only—never investment advice, comparisons, or recommendations.

**Primary goals**

- Retrieve factual scheme attributes from a curated corpus
- Generate ≤3-sentence answers with **exactly one** citation link
- Refuse advisory / opinion queries politely with an educational link
- Enforce privacy: no PII collection or storage
- Ship a minimal UI with disclaimer and example questions

---

## 2. Design Principles

| Principle | Implication |
|-----------|-------------|
| Accuracy over intelligence | Prefer retrieval + constrained generation; avoid speculative synthesis |
| Facts-only | Query gate + prompt rules + post-generation checks |
| Single citation | Response formatter always emits one URL + last-updated footer |
| Lightweight | Small corpus (5 schemes), local/simple vector store, thin API |
| Compliance-first | Hard refusals for advice, comparisons, returns math, PII |
| Transparency | Every answer is verifiable against a known source document |

---

## 3. High-Level Architecture

```text
┌─────────────────────────────────────────────────────────────────┐
│                         Client (Minimal UI)                      │
│  Welcome · 3 example Qs · Disclaimer · Chat input · Answer card  │
└───────────────────────────────┬─────────────────────────────────┘
                                │ HTTP (JSON)
                                ▼
┌─────────────────────────────────────────────────────────────────┐
│                      Application API Layer                       │
│              POST /ask  ·  GET /health  ·  GET /meta              │
└───────────────────────────────┬─────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────┐
│                     Query Orchestrator                           │
│  ┌──────────────┐   ┌──────────────┐   ┌──────────────────────┐ │
│  │ PII / Safety │→ │ Intent Gate  │→ │ RAG Pipeline         │ │
│  │ Scanner      │   │ (facts vs   │   │ retrieve → generate  │ │
│  │              │   │  refuse)    │   │ → format → validate  │ │
│  └──────────────┘   └──────────────┘   └──────────────────────┘ │
└─────────┬───────────────────────┬───────────────────────────────┘
          │                       │
          ▼                       ▼
┌──────────────────┐    ┌─────────────────────────────────────────┐
│ Refusal Templates│    │ Retrieval + Generation                  │
│ + AMFI/SEBI link │    │ Embeddings · Vector Store · LLM · Rules │
└──────────────────┘    └──────────────────┬──────────────────────┘
                                           │
                                           ▼
                        ┌─────────────────────────────────────────┐
                        │ Curated Corpus + Vector Index           │
                        │ Chunks · Metadata · Source URLs · Dates  │
                        └─────────────────────────────────────────┘
```

### Offline vs online paths

| Path | When | What runs |
|------|------|-----------|
| **Ingestion (offline)** | Build / refresh corpus | Fetch → clean → chunk → embed → index |
| **Serving (online)** | Each user question | Gate → retrieve → generate → validate → respond |

---

## 4. System Context

```text
                 ┌──────────────────────┐
                 │ Retail investor /    │
                 │ support agent        │
                 └──────────┬───────────┘
                            │ questions
                            ▼
                 ┌──────────────────────┐
                 │ FAQ Assistant        │
                 │ (this system)        │
                 └──────────┬───────────┘
                            │ cites
          ┌─────────────────┼─────────────────┐
          ▼                 ▼                 ▼
   ┌────────────┐   ┌────────────┐   ┌────────────┐
   │ Groww fund │   │ HDFC AMC   │   │ AMFI /     │
   │ pages      │   │ factsheets │   │ SEBI edu   │
   │ (corpus)   │   │ (optional  │   │ (refusals) │
   │            │   │  enrich)   │   │            │
   └────────────┘   └────────────┘   └────────────┘
```

**Selected AMC:** HDFC Mutual Fund  

**Seed corpus URLs (from problem statement):**

| Scheme | Source URL |
|--------|------------|
| HDFC Mid Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |
| HDFC Small Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth |
| HDFC Large Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| HDFC Silver ETF FoF – Direct Growth | https://groww.in/mutual-funds/hdfc-silver-etf-fof-direct-growth |
| HDFC Multi Cap Fund – Direct Growth | https://groww.in/mutual-funds/hdfc-multi-cap-fund-direct-growth |

> **Note:** Groww pages are the **project-defined corpus seed**. Citations should point to the URL used for that chunk. For performance/return questions, do **not** compute returns—redirect to the official factsheet link stored in metadata when available.

---

## 5. Recommended Tech Stack

Chosen for a **lightweight** student/product prototype that still demonstrates a real RAG pipeline.

| Layer | Choice | Rationale |
|-------|--------|-----------|
| Language | Python 3.11+ | Strong RAG/ecosystem support |
| API | FastAPI | Simple `/ask` endpoint, typed models |
| UI | Streamlit **or** plain HTML + JS | Minimal chat UI with disclaimer |
| Ingestion | `httpx` / `requests` + BeautifulSoup / Playwright if needed | Fetch and extract structured facts |
| Chunking | Custom field-aware chunks + optional recursive text splitter | Preserve attribute integrity (expense ratio ≠ exit load) |
| Retrieval | Lexical IDF-weighted term coverage over `chunks_meta.json` (implemented); dense `all-MiniLM-L6-v2` + FAISS was used earlier | Pure Python fits Vercel's 250 MB function limit; small templated corpus |
| Hosting | Vercel (one FastAPI function: UI + API) | Same origin, no CORS / API URL wiring |
| LLM | OpenAI / Groq / local (Ollama) via LangChain or direct SDK | Constrained generation only |
| Config | `.env` + `config.yaml` | Model names, paths, refusal links |
| Packaging | `requirements.txt` + README | Deliverable clarity |

**Optional later upgrades (out of MVP):** LangGraph orchestration, hybrid BM25 + dense retrieval, official AMC PDF parsers.

---

## 6. Repository Layout

```text
RAG Chatbot project/
├── docs/
│   ├── problemStatement.md
│   └── architecture.md          # this file
├── data/
│   ├── raw/                     # saved HTML/JSON per scheme
│   ├── processed/               # cleaned documents + metadata
│   └── index/                   # chunks_meta.json + index_manifest.json
├── src/
│   ├── ingestion/
│   │   ├── fetch.py             # download corpus URLs
│   │   ├── extract.py           # parse facts into structured records
│   │   ├── chunk.py             # create retrieval units
│   │   └── build_index.py       # persist chunk index
│   ├── retrieval/
│   │   └── retriever.py         # top-k lexical scoring + filters
│   ├── generation/
│   │   ├── prompts.py           # system + answer templates
│   │   ├── generator.py         # LLM call
│   │   └── formatter.py         # ≤3 sentences, 1 citation, footer
│   ├── safety/
│   │   ├── pii.py               # detect/block PAN, Aadhaar, etc.
│   │   ├── intent.py            # facts vs advice vs performance vs OOD
│   │   └── validate.py          # post-checks on model output
│   ├── api/
│   │   └── app.py               # FastAPI routes
│   ├── ui/
│   │   └── app.py               # Streamlit / static UI
│   └── config.py
├── scripts/
│   └── rebuild_index.py
├── tests/
│   ├── test_intent.py
│   ├── test_formatter.py
│   └── test_ask_flow.py
├── .env.example
├── requirements.txt
└── README.md
```

---

## 7. Component Design

### 7.1 Ingestion Pipeline (offline)

```text
URLs → Fetch HTML → Extract structured facts → Normalize → Chunk → Embed → Persist index
                              ↓
                     Write processed/*.json
                     Stamp last_updated_at
```

**Structured fact record (per scheme)**

```json
{
  "scheme_id": "hdfc-mid-cap-fund-direct-growth",
  "scheme_name": "HDFC Mid Cap Fund - Direct Growth",
  "amc": "HDFC Mutual Fund",
  "source_url": "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth",
  "factsheet_url": null,
  "last_updated_from_sources": "2026-05-12",
  "attributes": {
    "expense_ratio": "...",
    "exit_load": "...",
    "min_sip": "...",
    "lock_in": "...",
    "riskometer": "...",
    "benchmark": "...",
    "category": "Mid Cap",
    "nav": "...",
    "aum": "..."
  },
  "process_notes": {
    "download_statements": "Educational/process text only; no account actions"
  }
}
```

**Chunking strategy (field-aware)**

Do **not** dump whole pages into one blob. Create small, labeled chunks so retrieval stays precise:

| Chunk type | Example content | Metadata keys |
|------------|-----------------|---------------|
| `expense_ratio` | “Expense ratio (Direct): X%” | `scheme_id`, `source_url`, `last_updated`, `attr` |
| `exit_load` | Exit load schedule text | same |
| `min_sip` | Minimum SIP / lump sum | same |
| `lock_in` | ELSS lock-in if applicable | same |
| `riskometer` | Risk level label | same |
| `benchmark` | Benchmark index name | same |
| `process` | How to get statements / capital gains (generic steps) | same |
| `overview` | Short category/AMC identity facts | same |

Each chunk embedding is stored with metadata used later for **citation selection** and **scheme filtering**.

**Refresh policy**

- Re-run ingestion when source pages change or on a scheduled rebuild
- **GitHub Actions** runs `scripts/rebuild_index.py` daily at **10:30 AM IST** (`cron: 0 5 * * *` UTC) via `.github/workflows/scheduled-rebuild.yml`, then commits refreshed `data/processed/*.json` + index artifacts under `data/index/` (the push redeploys Vercel)
- Always rewrite `last_updated_from_sources` from fetch time or page “as of” date when available
- Version index under `data/index/` so serving can swap atomically (pull / redeploy after the scheduled commit)

---

### 7.2 Serving Pipeline (online)

```text
User question
    │
    ▼
[1] PII scanner ──hit──► refuse: “Do not share personal/account details”
    │ miss
    ▼
[2] Intent classifier
    ├── advice / comparison ──► refusal + AMFI/SEBI educational link
    ├── performance / returns ──► factsheet-only redirect (no calculations)
    ├── out_of_corpus ──► “I only answer facts for listed HDFC schemes…”
    └── factual ──► continue
    │
    ▼
[3] Query rewrite (optional, light)
    e.g. “ER of midcap” → “expense ratio HDFC Mid Cap Fund Direct Growth”
    │
    ▼
[4] Retrieve top-k chunks (k=3–5), optionally filter by detected scheme
    │
    ▼
[5] Build grounded prompt (system rules + chunks only)
    │
    ▼
[6] LLM generate short answer
    │
    ▼
[7] Formatter
    · ≤ 3 sentences
    · exactly one citation URL (highest-ranked / same-scheme chunk)
    · footer: Last updated from sources: <date>
    │
    ▼
[8] Validator
    · sentence count
    · citation present
    · advice-keyword blocklist
    · no fabricated numbers not in context → else fallback
    │
    ▼
JSON response to UI
```

---

### 7.3 Intent Gate (critical compliance component)

Intent labels:

| Intent | Examples | Action |
|--------|----------|--------|
| `factual` | “What is the expense ratio of HDFC Large Cap Direct Growth?” | RAG answer |
| `advisory` | “Should I invest in this fund?” | Refuse + edu link |
| `comparison` | “Which fund is better?” | Refuse + edu link |
| `performance` | “What returns did it give in 5 years?” | No calc; link official factsheet only |
| `pii_sensitive` | User pastes PAN / account / OTP | Hard refuse; do not log raw text |
| `out_of_scope` | Unrelated schemes, tax planning opinions | Refuse / clarify scope |

**Implementation options (MVP → better)**

1. **Rule-based** keyword / regex patterns (fast, auditable) — required baseline  
2. **Small LLM classifier** with fixed label set — optional boost  
3. Always run rules **after** LLM generation as a safety net

**Refusal response shape**

- Polite acknowledgment  
- Explicit facts-only limitation  
- Exactly one educational link (AMFI investor education or SEBI resource)  
- No scheme recommendation disguised as “education”

Example educational links (configure in `config.yaml`):

- AMFI: https://www.amfiindia.com/investor-corner  
- SEBI investor education materials (stable public URL chosen at implementation time)

---

### 7.4 Retrieval Module

**Algorithm (implemented):** IDF-weighted query-term coverage over chunk text (pure Python, so the API fits a Vercel function). The original MVP used dense cosine similarity over `all-MiniLM-L6-v2` embeddings in FAISS.

**Enhancements for accuracy**

- **Scheme resolver:** detect scheme name / alias in the query; filter metadata `scheme_id` before ranking  
- **Attribute hint:** map query terms (`sip`, `exit load`, `risk`) → preferred `attr` types; boost those chunks  
- **Top-k:** start with `k=4`; if scores below threshold, return “insufficient source evidence” instead of guessing  

**Citation rule**

Select the single source URL from the **best-matching chunk’s metadata**. Do not invent URLs. Do not list multiple citations in the user-facing answer.

---

### 7.5 Generation Module

**System prompt contract (must encode)**

1. Answer **only** using provided context chunks  
2. If context lacks the fact → say you don’t have it in sources; do not invent  
3. Maximum **3 sentences**  
4. No advice, rankings, “best”, “should”, return projections, or comparisons  
5. Do not ask for or acknowledge processing of PAN, Aadhaar, account numbers, OTPs, email, or phone  
6. Tone: clear, neutral, retail-friendly  

**User prompt template**

```text
Context:
{retrieved_chunks_with_metadata}

Question:
{user_question}

Write a facts-only answer. Do not include the citation or footer; the formatter will add them.
```

**Temperature:** low (e.g. `0`–`0.2`) to reduce creativity.

---

### 7.6 Response Formatter & Validator

**Canonical answer envelope**

```json
{
  "type": "answer" | "refusal",
  "text": "… ≤3 sentences …",
  "citation_url": "https://…",
  "last_updated_from_sources": "YYYY-MM-DD",
  "disclaimer": "Facts-only. No investment advice.",
  "scheme_id": "hdfc-large-cap-fund-direct-growth" | null
}
```

**UI rendering**

```text
<answer text>

Source: <citation_url>
Last updated from sources: <date>

Facts-only. No investment advice.
```

**Validation checks**

| Check | On failure |
|-------|------------|
| Sentence count > 3 | Truncate or regenerate once |
| Missing citation | Inject retriever’s top chunk URL |
| Advice keywords | Convert to refusal |
| Numbers not present in context | Fallback: “Not found in current sources” + source page link |
| Multiple URLs in text | Strip extras; keep formatter citation |

---

### 7.7 API Layer

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/health` | GET | Liveness |
| `/meta` | GET | Schemes list, disclaimer, example questions |
| `/ask` | POST | Main Q&A |

**`POST /ask` request**

```json
{ "question": "What is the minimum SIP for HDFC Mid Cap Direct Growth?" }
```

**`POST /ask` response** — same envelope as §7.6.

**Non-goals for API**

- No user accounts  
- No chat history persistence with PII  
- No file upload of KYC documents  

If ephemeral session history is added for UX continuity, store only questions/answers in memory and scrub anything matching PII patterns.

---

### 7.8 User Interface (Minimal)

**Must include**

1. Welcome message (role: facts-only HDFC MF FAQ helper)  
2. Three example questions, e.g.:
   - “What is the expense ratio of HDFC Large Cap Fund Direct Growth?”
   - “What is the exit load for HDFC Small Cap Fund Direct Growth?”
   - “What is the riskometer of HDFC Multi Cap Fund Direct Growth?”
3. Persistent visible disclaimer: **Facts-only. No investment advice.**  
4. Answer area showing text + single source link + last-updated footer  

**UX constraints**

- No “recommended for you” widgets  
- No portfolio import  
- No return calculators  
- Clear empty/error states when retrieval fails  

---

## 8. Data Flow Sequences

### 8.1 Index build

```text
rebuild_index.py
  → fetch each corpus URL
  → extract attributes + process notes
  → write data/processed/<scheme>.json
  → chunk by attribute
  → embed chunks
  → upsert into vector store (data/index)
  → write index_manifest.json (scheme list, build time)
```

### 8.2 Happy-path ask

```text
UI → POST /ask
  → PII clean
  → intent = factual
  → resolve scheme = hdfc-mid-cap…
  → retrieve expense_ratio chunk
  → LLM grounded answer
  → format + validate
  → UI shows answer + source + date
```

### 8.3 Advisory refusal

```text
UI → “Should I invest in HDFC Mid Cap?”
  → intent = advisory
  → refusal template + AMFI/SEBI link
  → skip retrieval/LLM (or use LLM only for polite phrasing under template)
```

---

## 9. Privacy & Security Architecture

| Requirement | Control |
|-------------|---------|
| No PAN / Aadhaar / account / OTP / email / phone | Pre-ask regex/pattern scan; refuse; do not write matches to logs |
| No third-party blogs in corpus | Ingestion allowlist = configured URLs only |
| Secrets | API keys in `.env` only; never commit |
| Logging | Log intent + scheme_id + latency; redact question body if PII flagged |
| Least data | Stateless ask preferred |

---

## 10. Prompting & Policy Layer (single source of truth)

Centralize compliance strings in `src/generation/prompts.py` + `config.yaml`:

- System prompt  
- Refusal templates  
- Performance redirect template  
- Disclaimer text  
- Educational URLs  
- Example questions for UI  

This keeps README, UI, and API behavior consistent.

---

## 11. Testing Strategy

| Layer | What to test |
|-------|--------------|
| Unit | Intent classification cases (advice, compare, factual, performance) |
| Unit | Formatter sentence limit + single citation |
| Unit | PII detector patterns |
| Integration | `/ask` factual path returns citation from known scheme |
| Integration | Advisory path never returns scheme “recommendation” |
| Regression | Golden Q&A set for all 5 schemes × key attributes |
| Negative | Empty retrieval → safe fallback, no hallucinated % |

**Golden attributes to cover:** expense ratio, exit load, min SIP, lock-in (where applicable), riskometer, benchmark, statement download process.

---

## 12. Deployment Topology (lightweight)

```text
Developer machine / single VM
├── Vector index on local disk
├── FastAPI backend (uvicorn)
└── Streamlit or static UI pointing at API
```

No mandatory cloud vector DB for MVP. Scale-out is out of scope unless corpus grows.

---

## 13. Configuration Sketch

```yaml
amc: HDFC Mutual Fund
disclaimer: "Facts-only. No investment advice."
retrieval:
  top_k: 4
  min_score: 0.25
generation:
  max_sentences: 3
  temperature: 0.1
refusal:
  educational_url: "https://www.amfiindia.com/investor-corner"
corpus:
  - scheme_id: hdfc-mid-cap-fund-direct-growth
    url: https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth
  # ... remaining schemes
```

---

## 14. Mapping Requirements → Components

| Requirement | Component |
|-------------|-----------|
| Facts-only answers | Intent gate + grounded prompt + validator |
| Curated official/project corpus | Ingestion allowlist + 5 scheme URLs |
| ≤3 sentences | Formatter |
| Exactly one citation | Formatter from chunk metadata |
| Last updated footer | Chunk/document `last_updated_from_sources` |
| Refuse advice | Intent `advisory` / `comparison` |
| Performance queries → factsheet only | Intent `performance` + `factsheet_url` |
| No PII | `safety/pii.py` + logging policy |
| Minimal UI + disclaimer + 3 examples | `ui/app.py` + `/meta` |
| README deliverable | Setup, AMC/schemes, RAG overview, limitations |

---

## 15. Implementation Phases

### Phase 0 — Foundations
- Repo layout, config, README skeleton  
- Disclaimer and refusal copy frozen  

### Phase 1 — Corpus & Index
- Fetch/extract 5 schemes  
- Field-aware chunks + embeddings + Chroma/FAISS  

### Phase 2 — RAG core
- Retriever + generator + formatter + validator  
- CLI `ask` for debugging without UI  

### Phase 3 — Safety
- Intent gate, PII scanner, performance redirect  
- Golden test suite  

### Phase 4 — API & UI
- FastAPI `/ask`  
- Minimal chat UI with welcome, examples, disclaimer  

### Phase 5 — Harden
- Thresholding, fallbacks, index rebuild script  
- Scheduled daily rebuild via GitHub Actions (10:30 AM IST)  
- Document known limitations  

---

## 16. Known Limitations (expected)

- Corpus limited to **five** HDFC Direct Growth schemes; other funds are out of scope  
- Groww HTML structure may change → scrapers need maintenance; prefer structured export if available  
- Live NAV/expense figures can drift between rebuilds; `last_updated_from_sources` must stay honest  
- Dense retrieval alone may miss poorly phrased queries; scheme aliases help but are imperfect  
- LLM may still attempt advice → validator/refusal layer is mandatory, not optional  
- No real-time market data streaming  
- Not a substitute for scheme information documents (SID) / key information memorandum (KIM) for legal completeness  

---

## 17. Success Criteria (architecture acceptance)

The architecture is successful when the implemented system can demonstrate:

1. Accurate retrieval of key facts for all five schemes  
2. Strict facts-only behavior on advisory/comparison prompts  
3. Every answer shows **one** valid source URL and last-updated date  
4. Performance questions never compute returns  
5. UI always shows the disclaimer and example questions  
6. No pathway stores PAN, Aadhaar, account numbers, OTPs, emails, or phones  

---

## 18. Summary

This project is a **constrained RAG system**: a small curated corpus, metadata-rich chunks, a hard compliance gate, and a formatter that forces short, single-source answers. Intelligence is bounded on purpose—trust comes from retrieval fidelity and refusal discipline, not open-ended financial chat.
