# Implementation Plan: Mutual Fund FAQ Assistant (Facts-Only RAG)

This plan turns [`architecture.md`](./architecture.md) into a phase-wise build sequence. Each phase has goals, concrete tasks, files to create, exit criteria, and dependencies. Complete phases in order unless a task is explicitly marked parallelizable.

**Product:** Facts-only FAQ assistant for five HDFC Direct Growth schemes  
**Stack (locked for MVP):** Python 3.11+, FastAPI, Streamlit, ChromaDB, sentence-transformers, LLM via API or Ollama  
**Compliance non-negotiables:** ≤3 sentences, exactly one citation, last-updated footer, advice refusal, no PII storage

---

## Timeline Overview

| Phase | Name | Focus | Suggested duration |
|-------|------|-------|--------------------|
| 0 | Foundations | Repo, config, policy copy, README skeleton | 0.5–1 day |
| 1 | Corpus & Index | Fetch, extract, chunk, embed, persist | 1–2 days |
| 2 | RAG Core | Retrieve → generate → format → validate + CLI | 1–2 days |
| 3 | Safety | Intent gate, PII, performance redirect, tests | 1 day |
| 4 | API & UI | FastAPI + minimal chat UI | 1 day |
| 5 | Harden & Deliver | Fallbacks, rebuild script, README polish | 0.5–1 day |

**MVP target:** ~5–8 working days end-to-end.

```text
Phase 0 ──► Phase 1 ──► Phase 2 ──► Phase 3 ──► Phase 4 ──► Phase 5
  setup      corpus      RAG ask      safety      ship UX     polish
```

---

## Phase 0 — Foundations

### Goal

Create a runnable project skeleton with frozen compliance copy and configuration so later phases do not invent policy ad hoc.

### Tasks

1. **Create directory tree** matching architecture §6:
   - `data/raw/`, `data/processed/`, `data/index/`
   - `src/ingestion/`, `src/retrieval/`, `src/generation/`, `src/safety/`, `src/api/`, `src/ui/`
   - `scripts/`, `tests/`, `docs/` (already present)
2. **Add packaging files**
   - `requirements.txt` with pinned starter deps (fastapi, uvicorn, streamlit, chromadb, sentence-transformers, httpx, beautifulsoup4, pyyaml, python-dotenv, pydantic, pytest, openai or groq client)
   - `.env.example` (`LLM_API_KEY`, `LLM_MODEL`, `EMBEDDING_MODEL`)
   - `.gitignore` (`data/raw/`, `data/index/`, `.env`, `__pycache__/`, `.venv/`)
3. **Implement config loader**
   - `config.yaml` with AMC name, disclaimer, retrieval `top_k` / `min_score`, generation limits, refusal educational URL, and the five corpus scheme URLs
   - `src/config.py` to load YAML + env
4. **Freeze policy strings** in `src/generation/prompts.py` (stubs OK):
   - System prompt contract (facts-only, grounded, no advice)
   - Refusal template
   - Performance redirect template
   - Disclaimer: `Facts-only. No investment advice.`
   - Three example questions for UI
5. **README skeleton** with sections: Overview, Selected AMC & schemes, Setup (placeholder), Architecture (link to docs), Limitations (placeholder), Disclaimer

### Files to create

| Path | Purpose |
|------|---------|
| `requirements.txt` | Dependencies |
| `.env.example` | Secrets template |
| `.gitignore` | Ignore env, index, caches |
| `config.yaml` | Corpus + runtime settings |
| `src/config.py` | Config loader |
| `src/generation/prompts.py` | Policy / prompt strings |
| `src/__init__.py` (+ package inits) | Importable packages |
| `README.md` | Deliverable shell |

### Exit criteria

- [ ] `python -c "from src.config import load_config; load_config()"` succeeds
- [ ] All five scheme URLs present in `config.yaml`
- [ ] Disclaimer and refusal educational URL committed
- [ ] README lists AMC + scheme names

### Dependencies

None (start here).

---

## Phase 1 — Corpus & Index

### Goal

Build an offline pipeline that turns the five Groww fund pages into structured records, field-aware chunks, embeddings, and a persisted Chroma index.

### Tasks

1. **`src/ingestion/fetch.py`**
   - Fetch each allowlisted URL from config
   - Save raw HTML under `data/raw/<scheme_id>.html`
   - Record fetch timestamp
   - Fail clearly on HTTP errors; do not silently skip without logging
2. **`src/ingestion/extract.py`**
   - Parse HTML into the structured fact record (architecture §7.1)
   - Extract attributes where available: expense ratio, exit load, min SIP, lock-in, riskometer, benchmark, category, NAV/AUM if present
   - Capture `source_url`, optional `factsheet_url`, `last_updated_from_sources`
   - Write `data/processed/<scheme_id>.json`
   - **Fallback path:** if scraping is brittle, maintain a hand-curated `data/processed/*.json` seeded from the live page and document that rebuild may need selector updates
3. **`src/ingestion/chunk.py`** — field-aware, scheme-grounded chunking  
   *(Strategy below is based on research of `data/processed/*.json` after Phase 1 Task 2.)*

   #### Data research findings (processed corpus)

   | Observation | Implication for chunking |
   |-------------|--------------------------|
   | 5 schemes × 9 attributes, **100% filled** (no nulls today) | Stable inventory; skip only if a future extract leaves `null` |
   | Values are tiny (expense ratio 2–5 chars; SIP 4 chars; risk 9 chars) | **Do not** use recursive/character text splitters — each field is already one atomic fact |
   | `min_sip`, `lock_in`, `riskometer` are **identical on all 5 schemes** | Bare-value embeddings collide; chunk **text must include scheme name** + use `scheme_id` metadata for filters |
   | `exit_load` nearly identical (same wording; trailing `.` differs on some) | Normalize punctuation in chunk text; still keep one chunk per scheme |
   | `expense_ratio`, `benchmark`, `category`, `nav`, `aum` are unique per scheme | Strong discriminators — good standalone attribute chunks |
   | `process_notes.download_statements` is **byte-identical** across all schemes | Emit **one shared process chunk** (not 5 duplicates) |
   | `factsheet_url` present only for Multi Cap | Put in metadata when available; do not invent for others |
   | No ELSS in corpus; lock-in always “No lock-in period” | Still emit `lock_in` chunks so FAQ lock-in questions retrieve a grounded answer |
   | Expected FAQ attrs map 1:1 to JSON keys | Prefer labeled attribute chunks over page dumps |

   Uniqueness snapshot (5 schemes):

   | Attribute | Unique values | Collision risk |
   |-----------|---------------|----------------|
   | `expense_ratio` | 5/5 | Low |
   | `benchmark` | 5/5 | Low |
   | `category` | 5/5 | Low |
   | `nav` | 5/5 | Low |
   | `aum` | 5/5 | Low |
   | `exit_load` | 3/5 (near-dupes) | Medium |
   | `min_sip` | 1/5 (`₹100`) | **High** |
   | `lock_in` | 1/5 | **High** |
   | `riskometer` | 1/5 (`Very High`) | **High** |

   #### Chunking rules (implement in `chunk.py`)

   1. **Input:** `data/processed/<scheme_id>.json` only (never raw HTML at this step).
   2. **No free-text splitting.** One fact → one chunk. No overlapping windows.
   3. **Self-describing chunk text** (mandatory scheme grounding):

      ```text
      {scheme_name} ({amc}). {Attribute label}: {value}. Source page: {source_url}.
      ```

      Example: `HDFC Mid Cap Fund Direct Growth (HDFC Mutual Fund). Expense ratio: 0.73%. Source page: https://groww.in/...`

      Never embed a bare token like `₹100` or `Very High` alone.
   4. **Per-scheme attribute chunks** — emit only when value is non-null/non-empty:

      | `attr` | Label in text | Notes |
      |--------|---------------|-------|
      | `expense_ratio` | Expense ratio | Direct-plan figure from extract |
      | `exit_load` | Exit load | Strip trailing `.` for consistency |
      | `min_sip` | Minimum SIP amount | High collision → scheme name critical |
      | `lock_in` | Lock-in period | Keep even when “No lock-in period” |
      | `riskometer` | Riskometer / risk level | High collision → scheme name critical |
      | `benchmark` | Benchmark index | Strong scheme discriminator |
      | `category` | Scheme category | Strong discriminator |
      | `nav` | Latest NAV | Include as-of date already in value |
      | `aum` | AUM / fund size | Scheme-specific |

   5. **Per-scheme `overview` chunk** (identity + routing aid):

      ```text
      {scheme_name} is an {category} scheme from {amc}.
      Key facts snapshot: expense ratio {expense_ratio}; minimum SIP {min_sip};
      riskometer {riskometer}; benchmark {benchmark}.
      ```

      Purpose: help vague queries (“tell me about HDFC mid cap”) and support scheme resolution.

   6. **Shared `process` chunk** (once for the corpus, not per scheme):

      - `attr`: `process`
      - `scheme_id`: `corpus-shared` (or omit / `null` — pick one and keep consistent in retriever filters)
      - Text: process_notes + explicit “applies to all listed HDFC schemes in this assistant”
      - Same `source_url` policy: cite AMFI investor corner **or** state that process guidance is generic (prefer config `refusal.educational_url` / documented generic note — do **not** falsely cite a single Groww fund page for shared process text)

   7. **Metadata on every chunk** (Chroma-compatible scalars/strings):

      | Key | Required | Purpose |
      |-----|----------|---------|
      | `chunk_id` | yes | e.g. `{scheme_id}__{attr}` or `corpus-shared__process` |
      | `scheme_id` | yes* | Filter at retrieve time (*`corpus-shared` for process) |
      | `scheme_name` | yes* | Display / debug |
      | `attr` | yes | Attribute boost / filters |
      | `source_url` | yes | Single citation source |
      | `last_updated_from_sources` | yes | Answer footer |
      | `factsheet_url` | if present | Performance redirect later |
      | `amc` | yes | Consistency |

   8. **Stable IDs & inventory**

      - Expected count ≈ `5 schemes × (9 attrs + 1 overview) + 1 process = 51` chunks  
      - Deterministic `chunk_id` so rebuilds upsert cleanly  
      - Optional: write `data/processed/chunks.jsonl` for inspection before embedding  

   9. **Out of scope for Task 3**

      - Do not chunk peer comparisons, returns, or holdings from raw HTML  
      - Do not create performance/return chunks (compliance)  
      - Do not duplicate shared process notes five times  

   #### Acceptance for Task 3 alone

   - [ ] `chunk_records(processed_dir) -> list[chunk]` returns ~51 chunks for current corpus  
   - [ ] Every attribute chunk text contains the scheme name  
   - [ ] High-collision attrs (`min_sip`, `riskometer`, `lock_in`) still produce 5 distinct chunk_ids  
   - [ ] Exactly one `process` chunk  
   - [ ] Every chunk has `source_url` + `last_updated_from_sources` (+ valid `factsheet_url` only when present on the record)

4. **`src/retrieval/embedder.py`** — embedding strategy (updated from `chunks.jsonl` research)

   #### Chunk profile (current corpus)

   | Metric | Value |
   |--------|-------|
   | Chunk count | 51 |
   | Text length | ~149–389 chars (mean ~176) |
   | Word count | ~15–53 words (mean ~20); **0 chunks > 256 words** |
   | Shape | Short, labeled facts — not long passages or multi-paragraph docs |
   | High-collision attrs | `min_sip` / `riskometer` / `lock_in` — values collide, but **scheme-grounded text makes all 5 texts unique** |

   #### Model decision

   | Model | Use? | Why |
   |-------|------|-----|
   | **`all-MiniLM-L6-v2` (default — keep)** | **Yes (MVP)** | Fits short FAQ chunks; 384-d; fast on CPU; already indexed |
   | **`BAAI/bge-small-en-v1.5`** | Optional later | Slightly stronger English retrieval; still small (~33M). Try only if MiniLM misses paraphrased FAQ questions after scheme/attr filters exist |
   | **`BAAI/bge-large-en-v1.5`** | **No for this project** | Overkill for 51 tiny chunks; slower CPU; larger RAM/disk; won’t fix scheme collisions better than metadata filters |

   **Verdict:** You do **not** need `bge-large`. Prefer staying on **MiniLM**. Consider **bge-small** only as a Phase 5 tuning option if golden-question recall is weak—not as a Phase 1 requirement.

   #### Implementation rules

   - Wrap sentence-transformers; default `EMBEDDING_MODEL=all-MiniLM-L6-v2` (`.env` / config)
   - L2-normalize embeddings; FAISS `IndexFlatIP` ≈ cosine
   - Same model must embed documents (index build) and queries (Phase 2 retrieve)
   - If switching models later: **full re-run** of `scripts/rebuild_index.py --skip-fetch` (or full rebuild)
   - Embedding quality does **not** replace Phase 2 `scheme_id` + `attr` filters — those matter more than MiniLM vs BGE for this corpus

5. **`src/ingestion/build_index.py`**
   - Embed all chunks with the configured embedder
   - Persist vector store under `data/index/` (**FAISS** `IndexFlatIP` on this project; Chroma remains an architecture option where MSVC wheels work)
   - Write `data/index/index_manifest.json` (scheme list, build time, chunk count, `embedding_model`)
   - Manifest should record expected chunk inventory (~51) and note that retrieval **must** support `scheme_id` metadata filtering because of value collisions
6. **`scripts/rebuild_index.py`**
   - CLI entry: fetch → extract → chunk → build_index end-to-end
   - Flags: `--skip-fetch`, `--skip-extract`, `--continue-on-error`, `--no-jsonl`, `-v`

### Suggested order of work

```text
fetch → extract (verify JSON for 1 scheme) → chunk (verify ~51 grounded chunks) → embedder → build_index → rebuild script for all 5
```

### Exit criteria

- [x] Five processed JSON files exist with non-empty core attributes (at least expense ratio / exit load / riskometer where page provides them)
- [x] Chunker emits scheme-grounded attribute + overview chunks and one shared process chunk (~51 total for current data)
- [x] Vector index loads and reports chunk count > 0 (target ≈ 51) — **FAISS** used (Chroma needs MSVC on this Windows host)
- [x] `python scripts/rebuild_index.py` completes without manual steps
- [x] Every chunk has `source_url` + `last_updated_from_sources`

### Risks & mitigations

| Risk | Mitigation |
|------|------------|
| Groww HTML / JS-heavy pages | Use Playwright if static fetch fails; or curate processed JSON once and cite source URL |
| Attribute missing on page | Leave null; skip null attrs in chunker; retrieval should later say “not found in sources” |
| Stale figures | Stamp `last_updated_from_sources` on every rebuild |
| Identical SIP/risk/lock-in values across schemes | Scheme name inside chunk text + `scheme_id` metadata filter at retrieve time |
| Duplicate process notes | Single shared `process` chunk only |

### Dependencies

Phase 0 complete.

---

## Phase 2 — RAG Core

### Goal

Given a factual question, retrieve relevant chunks, generate a grounded answer, and enforce response shape via formatter + validator. Expose a CLI for debugging before API/UI exist.

### Index reality check (from `data/index/` + `scripts/verify_embeddings.py`)

Use these facts when implementing retrieval — do **not** assume plain top-k dense search is enough.

| Fact | Evidence |
|------|----------|
| Store | FAISS `IndexFlatIP` on L2-normalized vectors (= cosine); files: `faiss.index`, `chunks_meta.json`, `index_manifest.json` |
| Model | `all-MiniLM-L6-v2`, **384-d**, 51 chunks aligned row-for-row with meta `ids` / `documents` / `metadatas` |
| Same-attr collisions | Equity schemes’ same-`attr` vectors are near-duplicates (e.g. expense_ratio pairwise cosine ≈ **0.97–0.98**). For attr families, ~4 of top-5 nearest neighbors are **other schemes’ same attr** |
| Probe results | `verify_embeddings.py`: **7/7** expected chunks in `top_k=4`, but several only at rank 2–3 (Large Cap expense ratio ranked #2 behind Multi Cap; Large Cap benchmark ranked #3) |
| Silver vs equity | Silver ETF FoF vectors are more separable from equity caps (≈0.88–0.91 vs expense_ratio peers) |
| Shared process | `corpus-shared__process` retrieves cleanly for process/statements questions (rank #1 in probe) |
| Manifest note | Index already records: retrieval **must** support `scheme_id` metadata filtering because `min_sip` / `riskometer` / `lock_in` values collide |

**Implication:** MiniLM correctly groups *attribute type*; it does **not** reliably rank the *named scheme* first among near-identical templates. Phase 2 retrieval must **resolve scheme + attr, then filter/boost**, not rely on raw cosine alone.

### Retrieval strategy (locked for Phase 2)

```text
User question
    │
    ▼
[A] Scheme resolver  → scheme_id | None
[B] Attribute hint   → attr | None   (expense_ratio, exit_load, min_sip, …)
    │
    ▼
[C] Embed query with same Embedder as index build (MiniLM, L2-normalized)
    │
    ▼
[D] Candidate pool (prefer filtered search over global search)
    ├── if scheme_id known: restrict to that scheme_id (+ always allow corpus-shared for process)
    ├── if attr known: prefer / require matching metadata.attr inside the pool
    └── if neither known: global FAISS search, then post-rank with soft boosts
    │
    ▼
[E] Score = cosine (IndexFlatIP) + small deterministic boosts
    · +boost if metadata.scheme_id == resolved scheme
    · +boost if metadata.attr == hinted attr
    · never invent scores; boosts only reorder / break ties
    │
    ▼
[F] Take top_k (config default 4); drop hits with score < min_score (0.25)
    │
    ▼
[G] If empty after threshold → “insufficient source evidence” path (no LLM guess)
```

#### Rules (non-negotiable)

1. **Same model for query and docs** — `src.retrieval.embedder.Embedder` / `EMBEDDING_MODEL`; never mix models with an existing FAISS index.
2. **Load via `load_index(index_dir)`** — FAISS + `chunks_meta.json`; treat row index `i` as aligned to `ids[i]`, `documents[i]`, `metadatas[i]`.
3. **Scheme filter is hard when resolvable** — if the user named a scheme (or alias), do not return another scheme’s attribute chunk as the citation source. Soft boost alone is insufficient given ~0.98 same-attr cosine.
4. **Attr filter/boost when resolvable** — map query terms → `attr` (`sip`→`min_sip`, `exit load`→`exit_load`, `expense`/`ER`→`expense_ratio`, `risk`→`riskometer`, `NAV`→`nav`, `AUM`/`fund size`→`aum`, `benchmark`→`benchmark`, `lock`→`lock_in`, statements/capital gains→`process`). Prefer exact `attr` match inside the scheme pool; if that attr chunk is missing (null on page), fall back to scheme `overview` or empty → not-found.
5. **`corpus-shared`** — include only for process/generic ops questions; do not use it as citation for scheme fee/NAV facts.
6. **Citation** — single URL from the **best post-boost chunk**’s `source_url` (architecture §7.4).
7. **Keep `scripts/verify_embeddings.py`** as the embedding smoke test; Phase 2 adds scheme/attr-filtered retrieval tests on top.

#### FAISS mechanics (implementation detail)

- Query vector: `embed_query` → `float32` → `faiss.normalize_L2` → `index.search(q, k_search)`.
- When filtering by metadata: either (a) search a larger `k_search` (e.g. `min(ntotal, max(32, top_k*8))`) then filter in Python, or (b) maintain per-scheme row id lists and search only those reconstructed / subset scores. For 51 vectors, **(a) global search + filter** is fine and simpler.
- Return list of `{id, text, metadata, score}` sorted by final score descending.

### Tasks

1. **`src/retrieval/scheme_resolver.py`** (or helper inside retriever)
   - Map aliases from `config.yaml` corpus entries (“midcap”, “HDFC Mid Cap Direct”, “silver etf”) → `scheme_id`
   - Prefer longest / most specific match; return `None` if ambiguous or absent
   - Unit-test aliases for all five schemes
2. **`src/retrieval/attr_hints.py`**
   - Keyword / phrase → `attr` mapping (table above)
   - Return `None` when no clear attribute (overview-style questions OK)
3. **`src/retrieval/retriever.py`**
   - Implement the pipeline [A]–[G] against the existing FAISS index
   - Config: `retrieval.top_k`, `retrieval.min_score`
   - API sketch: `retrieve(question: str) -> list[ScoredChunk]` (empty list = no evidence)
   - Log resolved `scheme_id`, `attr`, hit ids, and raw vs boosted scores at DEBUG
4. **`src/generation/generator.py`**
   - Build messages from `prompts.py` + retrieved context
   - Call LLM at low temperature
   - Return raw text only (no citation yet)
5. **`src/generation/formatter.py`**
   - Cap at 3 sentences
   - Attach exactly one `citation_url` from best chunk metadata
   - Attach `last_updated_from_sources`
   - Produce canonical response envelope (architecture §7.6)
6. **`src/safety/validate.py` (formatter-adjacent checks)**
   - Sentence count, citation present, strip extra URLs
   - Advice-keyword blocklist → flag for refusal handoff (full intent gate in Phase 3)
   - If answer introduces numbers absent from context → safe fallback text
7. **Orchestrator stub** — e.g. `src/ask.py`
   - `ask(question) -> response_dict` wiring retrieve → generate → format → validate
   - Skip LLM when retrieval returns empty / all below `min_score`
8. **CLI** — `python -m src.ask "What is the expense ratio of …?"`
9. **Smoke / regression tests**
   - Re-run mental golden set from `verify_embeddings` probes **with** scheme filter: Large Cap expense ratio and Large Cap benchmark must be **rank #1** after filter (not merely in top_4)
   - One factual question per scheme for a known attribute; citation `scheme_id` must match resolver
   - Process question → `corpus-shared__process`
   - Empty / low-score retrieval returns non-hallucinated fallback

### Response envelope (implement now)

```json
{
  "type": "answer",
  "text": "...",
  "citation_url": "https://...",
  "last_updated_from_sources": "YYYY-MM-DD",
  "disclaimer": "Facts-only. No investment advice.",
  "scheme_id": "hdfc-mid-cap-fund-direct-growth"
}
```

### Exit criteria

- [ ] CLI returns ≤3 sentences + one real corpus URL + last-updated footer fields
- [ ] When scheme is named in the question, top citation chunk’s `scheme_id` matches (no Multi Cap / Mid Cap leakage on Large Cap queries)
- [ ] Attribute questions return the matching `attr` chunk when present (not a random same-scheme sibling), unless only overview exists
- [ ] Low-score / empty retrieval does not invent expense ratios
- [ ] Unit tests for scheme resolver, attr hints, and formatter pass

### Dependencies

Phase 1 index available locally (`data/index/faiss.index` + `chunks_meta.json`).

---

## Phase 3 — Safety & Compliance

### Goal

Hard-gate non-factual traffic before RAG runs. Block PII. Redirect performance queries. Prove behavior with tests.

### Tasks

1. **`src/safety/pii.py`**
   - Detect PAN-like, Aadhaar-like, account-number-like, OTP-like, email, phone patterns
   - On hit: return refusal; **do not** persist raw question to logs
2. **`src/safety/intent.py`**
   - Labels: `factual` | `advisory` | `comparison` | `performance` | `pii_sensitive` | `out_of_scope`
   - Start rule-based (keywords/phrases); optionally add LLM classifier later
   - Examples from problem statement: “Should I invest…?”, “Which fund is better?”
3. **Wire gates into `src/ask.py` order**
   ```text
   PII → Intent → (refusal | performance redirect | RAG)
   ```
4. **Refusal path**
   - Polite facts-only message
   - Single educational link from config (AMFI/SEBI)
   - `type: "refusal"`
5. **Performance path**
   - No return calculations
   - Point to `factsheet_url` if present, else scheme `source_url` with explicit “see official factsheet” wording
6. **Expand `validate.py`**
   - Post-LLM advice keyword scan still converts to refusal
7. **Tests**
   - `tests/test_intent.py` — advisory, comparison, factual, performance, OOD
   - `tests/test_pii.py` — synthetic fake identifiers (never real PII)
   - `tests/test_formatter.py` — sentence/citation rules
   - `tests/test_ask_flow.py` — factual vs refusal integration (mock LLM if needed)
8. **Golden set (start)**
   - Spreadsheet or `tests/fixtures/golden_questions.json`: 5 schemes × key attributes + 5 refusal cases

### Exit criteria

- [x] Advisory/comparison questions never return investment recommendations
- [x] Performance questions never compute or quote DIY return math from the model
- [x] PII-shaped input refused without writing secrets to disk logs
- [x] `pytest` passes for intent, PII, formatter, ask-flow smoke tests

### Dependencies

Phase 2 orchestrator exists.

---

## Phase 4 — API & UI

### Goal

Expose the assistant over HTTP and ship the minimal user interface required by the problem statement.

### Tasks

1. **`src/api/app.py` (FastAPI)**
   - `GET /health` → `{ "status": "ok" }`
   - `GET /meta` → schemes, disclaimer, example questions, AMC name
   - `POST /ask` → `{ "question": "..." }` → response envelope
   - CORS only as needed for local UI
2. **Run script / docs**
   - `uvicorn src.api.app:app --reload`
3. **`src/ui/app.py` (Streamlit recommended for speed)**
   - Welcome message
   - Visible disclaimer always on screen
   - Three clickable/prefilled example questions from `/meta` or config
   - Text input + submit
   - Render answer text, single source link, last-updated line, disclaimer
   - Distinct styling/copy for `type: "refusal"`
4. **Wire UI → API** (prefer HTTP so UI and API stay decoupled) **or** call `ask()` in-process for simplest demo—document the chosen approach in README
5. **Manual UX checklist** against problem statement § UI requirements

### Exit criteria

- [x] `/health` and `/meta` work
- [x] `/ask` factual + refusal paths match CLI behavior
- [x] UI shows welcome, 3 examples, persistent disclaimer
- [x] End-to-end: type a question in UI → compliant answer card

### Dependencies

Phase 3 gates active (do not ship UI without refusals).

---

## Phase 5 — Harden & Deliver

### Goal

Make the demo reliable, document limitations honestly, and satisfy README deliverables.

### Tasks

1. **Retrieval hardening** (scheme/attr filter already required in Phase 2)
   - Tune `top_k` / `min_score` and boost weights using golden questions
   - Improve scheme aliases from failed queries
   - Only if filtered MiniLM still misses paraphrases: trial `BAAI/bge-small-en-v1.5` + full re-index (not a substitute for filters)
2. **Fallbacks**
   - No chunks / low score → “I don’t have that fact in the current sources” + corpus source link when scheme known
   - LLM failure → graceful error message (no stack traces in UI)
3. **Rebuild ergonomics**
   - Confirm `scripts/rebuild_index.py` is one-command
   - Document when to rebuild (stale dates, selector breakage)
   - **Scheduler:** GitHub Actions daily at 10:30 AM IST (`.github/workflows/scheduled-rebuild.yml`) commits refreshed processed JSON + FAISS index
4. **Logging policy**
   - Log intent, scheme_id, latency, success/fail
   - Redact or skip question body when PII flagged
5. **README completion**
   - Setup instructions (venv, `.env`, rebuild index, run API, run UI)
   - Selected AMC and schemes (table)
   - Architecture overview (short + link to `docs/architecture.md`)
   - Known limitations (from architecture §16)
   - Disclaimer snippet
6. **Final acceptance pass** against architecture §17 success criteria
7. **Optional polish**
   - Dockerfile (not required for MVP)
   - CI running `pytest` on push

### Exit criteria

- [ ] Golden factual set mostly correct (target: high pass rate on expense ratio, exit load, SIP, riskometer, benchmark)
- [ ] All success criteria in architecture §17 demonstrable in a walkthrough
- [ ] README alone is enough for a newcomer to run the demo
- [ ] No secrets committed; `.env.example` only

### Dependencies

Phases 0–4 complete.

---

## Cross-Phase Checklist (always true)

Apply from Phase 2 onward on every answer path:

| Rule | Enforcement |
|------|-------------|
| Max 3 sentences | `formatter.py` |
| Exactly one citation URL | `formatter.py` |
| Footer date present | response envelope + UI |
| No investment advice | `intent.py` + `validate.py` |
| No PII storage | `pii.py` + logging rules |
| Disclaimer available | config + UI + envelope |

---

## Parallelization Notes

Safe to overlap **only** when noted:

| Work | Parallel with |
|------|----------------|
| README prose / disclaimer copy | Phase 0–1 |
| Golden question drafting | Phase 1–2 |
| Streamlit UI mock (static layout) | Phase 2 (wire to API in Phase 4) |
| Intent keyword lists | Late Phase 2 / early Phase 3 |

Do **not** parallelize: index build before retrieval; shipping UI before safety gates.

---

## Definition of Done (project-level)

The project is done when all of the following are true:

1. Index built for all five HDFC schemes from the configured corpus  
2. Factual questions return short, source-backed answers with one link + last-updated date  
3. Advisory/comparison questions are refused with an educational link  
4. Performance questions do not calculate returns  
5. Minimal UI includes welcome, three examples, and visible disclaimer  
6. README covers setup, AMC/schemes, RAG overview, limitations, disclaimer  
7. Tests cover intent, formatter, and core ask flows  

---

## Suggested First Commands (after Phase 0)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env   # then set LLM key if using hosted LLM
python scripts/rebuild_index.py
python -m src.ask "What is the expense ratio of HDFC Large Cap Fund Direct Growth?"
uvicorn src.api.app:app --reload
streamlit run src/ui/app.py
pytest
```

---

## Traceability

| Plan phase | Architecture reference |
|------------|------------------------|
| Phase 0 | §§5–6, 10, 13 |
| Phase 1 | §§7.1, 8.1 |
| Phase 2 | §§7.4–7.6, 8.2 |
| Phase 3 | §§7.3, 9, 11 |
| Phase 4 | §§7.7–7.8 |
| Phase 5 | §§15–17 |

---

## Summary

Build in six phases: **skeleton → corpus/index → RAG CLI → safety → API/UI → harden/README**. Keep compliance rules centralized and test refusal paths as seriously as factual answers—accuracy and restraint are the product.
