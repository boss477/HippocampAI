<h1 align="center">HippocampAI BrainVault</h1>

<p align="center"><strong>Memory that travels on a USB drive.</strong></p>

<p align="center">
The team's SanDisk Hackathon build: BrainVault, an encrypted memory vault on a USB drive, and an
agentic chat pipeline, built on Rex Divakar's open-source HippocampAI memory engine.
</p>

<p align="center">
  <a href="https://github.com/boss477/HippocampAI/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/boss477/HippocampAI/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="license: Apache 2.0" src="https://img.shields.io/badge/license-Apache%202.0-1b5e3b"></a>
  <img alt="python: 3.11" src="https://img.shields.io/badge/python-3.11-1b5e3b?logo=python&logoColor=white">
  <img alt="SanDisk Hackathon: 1st runner-up" src="https://img.shields.io/badge/SanDisk%20Hackathon-1st%20runner--up-b08900">
  <a href="https://boss477.github.io/HippocampAI/"><img alt="website: boss477.github.io" src="https://img.shields.io/badge/website-boss477.github.io-1b5e3b"></a>
</p>

<p align="center"><a href="https://boss477.github.io/HippocampAI/"><img src="docs/images/landing-page.webp" alt="The HippocampAI BrainVault project page" width="100%"></a></p>

<sub>The project page, with the vault round trip and the hackathon result.</sub>

> **Built on [HippocampAI](https://github.com/rexdivakar/HippocampAI) by Rex Divakar**, under the
> Apache 2.0 license. The memory engine, its API and the `hippocampai` package are his work. This
> repository adds the hackathon modules described under
> [Our Custom Features](#our-custom-features-sandisk--brainvault).

![BM25 retrieved labeled evidence for 397 of 470 questions, hybrid for 394 and the offline demo for 300.](docs/images/oracle-retrieval.png)

[Review a portable vault and reproduce the LongMemEval retrieval comparison](docs/brainvault-evaluation.md)

## About This Project

**HippocampAI** is an agentic memory system that gives AI assistants persistent, human-like recall across sessions — inspired by how the brain's hippocampus stores and retrieves experience.

We built and extended this platform for the **SanDisk Hackathon in Vellore**, designing an **agentic AI memory layer** with a **portable BrainVault** — encrypted memory that lives on USB storage, survives device changes, and restores into any running HippocampAI instance.

> **Research foundation:** Our hackathon solution was shaped by [*The AI Hippocampus: How Far are We From Human Memory?*](https://arxiv.org/abs/2601.09113) (Jia et al., 2026) — a survey on implicit, explicit, and **agentic memory** paradigms in LLMs and multimodal systems.

This repo is our customized implementation and demo codebase — the [HippocampAI](https://github.com/boss477/HippocampAI) agentic memory engine we built for the SanDisk Hackathon.

---

## Hackathon Highlights

| | |
|---|---|
| **Event** | SanDisk Hackathon — Vellore |
| **Result** | 1st Runner-Up (₹50k) |
| **Scale** | 1000+ teams → Top 50 → Final placement |
| **Theme** | Agentic AI + portable memory on external storage |
| **Approach** | Research paper → architecture design → full-stack demo under time pressure |

### Team

| Name |
|---|
| **Fawaz** |
| Vishvadharman Saminathan |
| Gokul R |
| Nadia Naureen |

**Thanks to:** Sandisk for hosting the event, and mentors/judges Venkatesh Duraisamy, Shreyas Budgur, Ramanathan Muthiah, Dinesh Khanna, and Lokesh Babu for their guidance.

---

## Our Custom Features (SanDisk / BrainVault)

These are the hackathon-specific modules we built on top of HippocampAI — the core differentiators for portable, agentic memory.

### BrainVault — Encrypted USB Memory Vault

![Export one session, encrypt the snapshot, inspect a copy locally and restore selected memories.](docs/images/vault-transfer.png)

| Feature | Description |
|---------|-------------|
| **USB memory export** | Pull user/session memories from the HippocampAI API (`export_to_usb.py`) and write atomic timestamped `.enc` exports to any USB mount or folder (`--vault-dir` / `BRAINVAULT_DIR`) |
| **Fernet + PBKDF2 encryption** | `BV1:` salted PBKDF2-HMAC-SHA256 (480,000 iterations) + Fernet authenticated encryption, with transparent read support for legacy SHA-256 hackathon exports |
| **USB memory restore** | Auto-detect the latest export in the vault, decrypt, and re-ingest memories via `memories:remember` |
| **Standalone decrypt & 30s demo** | Verify encrypted exports offline (`decrypt_usb_memory.py`) or run the full cycle without Docker/Qdrant via `demo_brainvault.py` |
| **BrainVault folder layout** | Portable `exports/` layout configurable via `BRAINVAULT_DIR` on Windows, macOS, and Linux |

```
HippocampAI API / Demo  ──export──▶  PBKDF2 + Fernet (BV1:)  ──atomic write──▶  USB (BrainVault/exports/*.enc)
USB (BrainVault)        ──decrypt──▶ JSON memories           ──restore──▶       HippocampAI API / Recall
```

### Agentic Chat Pipeline (`brain_flow`)

| Feature | Description |
|---------|-------------|
| **Dual-layer memory** | Redis for short-term chat context (last 20 turns) + HippocampAI for long-term vector memory |
| **Smart remember gate** | Agent decides what to store — skips questions, stores statements with project/AI/USB keywords |
| **Relevance-filtered recall** | Only injects memories above a similarity threshold; filters out question-shaped noise |
| **Context assembly** | Combines recent chat + recalled long-term memories into a structured LLM prompt |
| **Local LLM support** | Runs against LM Studio (`qwen3.5-9b`) for fully offline inference |
| **Importance scoring** | Long-term facts stored with importance=7, 365-day TTL, tagged `chat` + `memory` |

### Brain Chat UI (`chat_ui`)

| Feature | Description |
|---------|-------------|
| **Gradio web interface** | Live chat with memory panel showing which long-term memories were used |
| **One-click USB export** | Export encrypted memory vault directly from the chat UI |
| **USB health dashboard** | Live drive stats + write-speed graph inside the same interface |
| **Session persistence** | Redis-backed conversation history across turns |

### USB SmartMetrics (`usb_health` / `performance`)

| Feature | Description |
|---------|-------------|
| **Real-time write speed** | Windows PDH counters for live MB/s throughput during memory export |
| **Thermal throttling detection** | Flags when peak speed drops >60% — possible drive overheating |
| **SLC cache exhaustion alert** | Detects sustained write slowdown after burst speeds >80 MB/s |
| **Performance drop warnings** | Abnormal speed drops during active writes |
| **Drive capacity monitor** | Free/total GB and usage % for the USB volume |
| **Live matplotlib graph** | Write speed, average, and peak plotted over time in the Gradio UI |
| **CLI monitor mode** | Standalone terminal dashboard for debugging export performance |

### Knowledge Import (`import_books_to_hippocamp`)

| Feature | Description |
|---------|-------------|
| **Bulk book ingestion** | Pre-load structured book summaries (Think and Grow Rich, Rich Dad Poor Dad, etc.) as tagged long-term memories |
| **Rich tagging** | Per-book, per-chapter tags for precise recall filtering |
| **High importance + long TTL** | Book facts stored at importance=8 with 10-year retention |

---

## Platform Features (HippocampAI Engine)

### Core Memory Operations

| Feature | Description |
|---------|-------------|
| **remember()** | Store facts, preferences, goals, habits, events with tags, TTL, and importance |
| **recall()** | Hybrid semantic search — vector + BM25 + cross-encoder reranking |
| **get_memories()** | List/filter memories by type, tags, importance, date range |
| **update_memory()** | In-place text, tag, metadata, and importance updates |
| **delete_memory()** | Single or batch delete with user verification |
| **Batch add/delete** | High-throughput bulk operations for migration |
| **Memory TTL** | Auto-expire memories after configurable days |
| **Access tracking** | Track how often each memory is recalled and injected |

### Hybrid Retrieval & Search

| Feature | Description |
|---------|-------------|
| **Vector search** | Qdrant HNSW index with BGE-small embeddings (384-dim) |
| **BM25 keyword search** | Lexical matching for exact term recall |
| **Cross-encoder reranking** | ms-marco-MiniLM re-scores top candidates |
| **Reciprocal Rank Fusion (RRF)** | Combines vector + BM25 + graph scores |
| **Graph-aware retrieval** | 3-way fusion adds knowledge-graph entity matches |
| **Redis query cache** | 50–100× faster repeat queries (1–2 ms cached) |
| **Temporal queries** | Time-range filtering and recency-weighted scoring |
| **Advanced filters** | Metadata, custom fields, access count, importance thresholds |

### Knowledge Graph

| Feature | Description |
|---------|-------------|
| **Real-time extraction** | Entity/relationship extraction on every `remember()` call |
| **In-memory graph + JSON persistence** | Fast traversal with disk backup |
| **Relationship mapping** | Link memories by shared entities (people, places, projects) |
| **Graph traversal retrieval** | Multi-hop recall via related entities (depth 1–2) |
| **Memory clusters** | Detect densely connected memory groups |
| **Graph view UI** | Interactive visualization in the React dashboard |

### Intelligence & NLP

| Feature | Description |
|---------|-------------|
| **Fact extraction** | Pull structured facts from unstructured conversation text |
| **Entity recognition** | Identify people, orgs, locations, dates from memory text |
| **Semantic clustering** | Group related memories into topic clusters |
| **Conflict resolution** | Detect and merge contradictory memories |
| **Auto-summarization** | Generate session/conversation summaries |
| **Importance decay** | Memories fade over time unless re-accessed |
| **Smart updater** | Automatically refine memories as new info arrives |
| **Agentic classifier** | LLM-powered memory type and relevance classification |
| **Predictive analytics** | Forecast memory usage patterns and user behavior |
| **Cross-session insights** | Detect habits, behavior changes, and recurring themes |

### Agentic & Multi-Agent Memory

| Feature | Description |
|---------|-------------|
| **Procedural memory** | Self-optimizing prompt rules learned from user behavior |
| **Memory triggers** | Event-driven webhooks, WebSocket pushes, and log actions |
| **Multi-agent collaboration** | Shared, private, and public memory visibility per agent |
| **Memory namespaces** | Hierarchical organization with per-namespace permissions |
| **Context assembly** | Token-budgeted context packs for LLM injection |
| **Relevance feedback loop** | User rates recall quality; scores decay exponentially over 90 days |
| **Offline mode** | Queue remember/recall ops when backend is unreachable |
| **Plugin system** | Custom processors, scorers, retrievers, and filters |

### Memory Lifecycle & Quality

| Feature | Description |
|---------|-------------|
| **Sleep phase consolidation** | Nightly compaction — merge duplicates, prune low-value memories |
| **Auto-deduplication** | Scheduled duplicate detection and merging |
| **Auto-healing** | Detect and repair corrupted or orphaned memory records |
| **Memory health monitoring** | Quality scores, staleness alerts, coverage metrics |
| **Version control** | Full memory edit history with rollback |
| **Audit trail** | Who changed what, when — compliance-ready logging |
| **Bi-temporal facts** | Valid-from / valid-to time travel queries |
| **Custom schemas** | Define entity types and validate without code changes |
| **Retention policies** | Configurable per-type TTL and archival rules |
| **Tiered storage** | Hot / warm / cold tiers for cost-efficient scaling |

### Portability & Backup

| Feature | Description |
|---------|-------------|
| **JSON / JSONL export** | Standard portable backup formats |
| **Parquet / CSV export** | Analytics-friendly bulk export |
| **Import pipeline** | Restore from any supported export format |
| **Gzip compression** | Optional compressed archives |
| **Embedding migration** | Safe vector model upgrades via Celery background jobs |

### LLM & Framework Integrations

| Provider / Framework | Support |
|---------------------|---------|
| **Groq** | llama-3.1-8b-instant (default cloud) |
| **Ollama** | Local models (qwen2.5, etc.) |
| **OpenAI** | GPT-4 / GPT-3.5 |
| **Anthropic** | Claude |
| **LM Studio** | Local OpenAI-compatible API (our hackathon setup) |
| **LangChain** | Memory adapter |
| **LlamaIndex** | Memory adapter |

---

## React Dashboard

Full-featured web UI with 20+ pages:

| Page | What it does |
|------|-------------|
| **Dashboard** | Memory stats, recent activity, system health overview |
| **Memories** | Browse, search, filter, edit, and delete memories |
| **Graph View** | Interactive knowledge graph visualization |
| **Timeline** | Chronological memory history |
| **Bi-Temporal** | Time-travel fact queries with validity periods |
| **Cluster** | Semantic memory clusters |
| **Analytics** | Usage patterns, growth charts, heatmaps |
| **Heatmap** | Memory activity density over time |
| **Health** | Memory quality scores and issue detection |
| **Hygiene** | Duplicate detection and cleanup tools |
| **Sleep Phase** | Consolidation job control and dry-run preview |
| **Triggers** | Configure event-driven memory actions |
| **Procedural Memory** | View and edit learned behavioral rules |
| **Feedback** | Recall relevance ratings and score trends |
|
---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        User Interfaces                          │
│   Gradio Brain Chat  │  React Dashboard  │  REST / WebSocket API │
└──────────────┬──────────────────┬───────────────────────────────┘
               │                  │
               ▼                  ▼
┌──────────────────────┐  ┌──────────────────────────────────────┐
│  Agentic Pipeline    │  │         HippocampAI Engine           │
│  brain_flow          │  │                                      │
│  ├─ Redis (short)    │  │  FastAPI ──▶ Hybrid Retriever        │
│  ├─ Recall filter    │  │     │         ├─ Qdrant (vectors)   │
│  ├─ Remember gate    │  │     │         ├─ BM25 (keywords)     │
│  └─ LM Studio LLM    │  │     │         ├─ Reranker            │
└──────────┬───────────┘  │     │         └─ Knowledge Graph     │
           │              │     ├──▶ Celery (async tasks)         │
           │              │     ├──▶ Redis (cache)                │
           │              │     └──▶ PostgreSQL (auth)           │
           │              └──────────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────────────────────────┐
│                    BrainVault (SanDisk USB)                     │
│   export_to_usb ──▶ Fernet .enc ──▶ restore_from_usb           │
│   usb_health ──▶ write speed / thermal / capacity monitor      │
└─────────────────────────────────────────────────────────────────┘
```

Inspired by the **agentic memory** paradigm from the [AI Hippocampus survey](https://arxiv.org/abs/2601.09113): persistent, temporally extended memory structures that enable long-term planning, self-consistency, and personalized inference across devices.

[Full architecture docs →](docs/ARCHITECTURE.md)

---

## Quick Start

### 1. Run the 30-second BrainVault demo (zero Docker, Qdrant, or USB required)

```bash
git clone https://github.com/boss477/HippocampAI.git
cd HippocampAI
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install cryptography requests
python demo_brainvault.py
```

Or try the round-trip directly in your browser on the [interactive project page](https://boss477.github.io/HippocampAI/#demo).

To write the encrypted `.enc` export onto an actual USB drive:

```bash
python demo_brainvault.py --vault-dir /Volumes/SANDISK/BrainVault   # macOS/Linux
python demo_brainvault.py --vault-dir D:\BrainVault                 # Windows
```

`demo_brainvault.py` runs the `brain_flow` remember gate, writes a `BV1:` salted PBKDF2 + Fernet snapshot, verifies wrong-passphrase rejection (`InvalidToken`), restores the vault into a clean store, and scores a recall query.

### 2. Full HippocampAI Engine + BrainVault stack (local)

> **Note:** `pip install "hippocampai[saas]"` installs only Rex Divakar's upstream `hippocampai` library from PyPI. To run `BrainVault`, `brain_flow.py`, and `chat_ui.py`, install from this cloned repository:

```bash
docker run -d -p 6333:6333 qdrant/qdrant
docker run -d -p 6379:6379 redis:7
cp .env.example .env
pip install -e ".[saas]"
uvicorn hippocampai.api.app:socket_app --host 0.0.0.0 --port 8000
```

### 3. Brain Chat UI (Gradio) & USB Vault CLI

```bash
pip install gradio redis cryptography matplotlib psutil
# Optional on Windows for PDH drive throughput telemetry: pip install pywin32
export BRAINVAULT_DIR=/Volumes/SANDISK/BrainVault   # Windows: set BRAINVAULT_DIR=D:\BrainVault
export BRAINVAULT_PASSWORD="choose-a-strong-passphrase"
python chat_ui.py
```

Use any BrainVault CLI tool independently (all paths and credentials accept flags or env vars):

```bash
python export_to_usb.py --user-id alice --session-id work --vault-dir "$BRAINVAULT_DIR"
python restore_from_usb.py --vault-dir "$BRAINVAULT_DIR"
python decrypt_usb_memory.py "$BRAINVAULT_DIR/exports/memory_export_....enc"
python usb_health.py
```

### 4. React dashboard & upstream SDK snippet

```bash
cd frontend && npm install && npm run dev   # http://localhost:5173
```

If you only need the underlying memory engine SDK against a running Qdrant instance:

```python
from hippocampai import MemoryClient

client = MemoryClient(qdrant_url="http://localhost:6333")

client.remember(
    "I prefer working remotely on Tuesdays and drink oat milk coffee",
    user_id="alice",
    type="preference",
)

results = client.recall("work preferences", user_id="alice")
print(results[0].memory.text)
```

---

## Tech Stack

| Layer | Technologies |
|-------|-------------|
| **Backend** | Python 3.11, FastAPI, Celery, Pydantic, Uvicorn |
| **Memory store** | Qdrant (vectors), Redis (cache + chat), PostgreSQL (auth) |
| **Frontend** | React 18, TypeScript, Tailwind CSS, Vite |
| **Chat UI** | Gradio, LM Studio (local LLM) |
| **Encryption** | Fernet (cryptography), SHA-256 password-derived keys |
| **USB monitoring** | psutil, win32pdh, matplotlib |
| **LLM providers** | Groq, Ollama, OpenAI, Anthropic, LM Studio |
| **Embeddings** | BGE-small-en-v1.5, cross-encoder reranking |
| **Monitoring** | Prometheus, Grafana, Flower |

---

## Documentation

| Goal | Link |
|------|------|
| Get started in 5 min | [Getting Started](docs/GETTING_STARTED.md) |
| All 102+ API methods | [API Reference](docs/API_REFERENCE.md) |
| Full feature deep-dive | [Features Guide](docs/FEATURES.md) |
| Configuration options | [Configuration](docs/CONFIGURATION.md) |
| SaaS deployment | [SaaS Guide](docs/SAAS_GUIDE.md) |
| Full doc index (26 docs) | [Documentation Hub](docs/README.md) |

---

## Examples

25+ working demos in [`examples/`](examples/):

```bash
python examples/01_basic_usage.py
python examples/11_intelligence_features_demo.py
python examples/12_multiagent_demo.py
python examples/20_collaboration_demo.py
python examples/consolidation_demo.py
```

---

## Research Reference

> **Jia, Z., et al.** (2026). *The AI Hippocampus: How Far are We From Human Memory?*
> arXiv:2601.09113 — [https://arxiv.org/abs/2601.09113](https://arxiv.org/abs/2601.09113)

This paper surveys three memory frameworks in modern AI:

1. **Implicit memory** — knowledge embedded in model weights
2. **Explicit memory** — external vector/graph stores (what HippocampAI implements)
3. **Agentic memory** — persistent, temporally extended structures for autonomous agents

Our hackathon solution focused on bridging **explicit** and **agentic** memory — giving agents durable, encrypted, portable recall that survives across sessions, devices, and USB drives.

---

## Use Cases

- **Personal AI assistants** — remember preferences and context across conversations and devices
- **Portable edge AI** — export encrypted memory to USB, plug into any machine, restore instantly
- **Offline-first agents** — LM Studio + local HippocampAI + Redis with no cloud dependency
- **Multi-agent systems** — shared memory spaces for coordinated agent teams
- **Knowledge bases** — bulk-import structured content (books, docs) as searchable long-term memory
- **Customer support bots** — retain interaction history and user-specific details

---

## Where Engineering Feedback & PRs Help Most

- **Cross-platform USB throughput telemetry** — `usb_health.py` currently uses `win32pdh` on Windows; clean `/proc/diskstats` (Linux) and `iostat` (macOS) readers would make thermal/SLC throttling detection cross-platform.
- **KDF / hardware-key options** — `BV1:` uses salted PBKDF2-HMAC-SHA256 (`480k` iterations) + Fernet; adding Argon2id or age/hardware-key wrapping is welcome.
- **MCP memory bridge** — exposing restored BrainVault snapshots directly as an MCP server for Claude Desktop / Cursor / Codex workflows.
- Open an issue or architecture note on [GitHub Issues](https://github.com/boss477/HippocampAI/issues).

---

## License

**Apache 2.0** — built on the open-source HippocampAI project. Free for commercial and personal use.

---

**Built at the SanDisk Hackathon, Vellore**

*Sometimes you're just destined to win in a different place.*

## Search a private research journal

Pack a directory of paired research-note/v1 summaries and JSON reports in a
dedicated vault. Use a separate directory from chat backups. The pack command
prints the encrypted snapshot path. Substitute that path for SNAPSHOT.enc.

    python research_vault.py pack reports private-research
    python research_vault.py find SNAPSHOT.enc --symbol DEMO --exchange NSE --kind synthetic --as-of 2027-01-01T00:00:00Z

Use --rule to require a particular strategy in each matching report.
The command checks report hashes and summary fields when packing. It stores
only summaries. Original files remain plaintext. Search prints matching
summaries locally, newest first. It filters by report creation time, which
can be much later than the market dates. Use only trusted local reports.
The cutoff design draws on the dated knowledge tests in
[GBrain](https://github.com/garrytan/gbrain).

## Search versioned NexusRAG memories offline

Set BRAINVAULT_PASSWORD in a private shell. With both checkouts alongside each
other, run from NexusRAG and use a separate vault for evidence snapshots.

    python -m app.memory.evidence memory.sqlite --owner alice | python ../HippocampAI/vault_evidence.py pack evidence --owner alice
    python ../HippocampAI/vault_evidence.py find SNAPSHOT.enc --owner alice --query "vault location" --as-of 2026-12-20T00:00:00Z

Use the printed filename in place of SNAPSHOT.enc. Only use trusted exports.
The reader assumes the replacement record creation time is the revision time.
It hides revisions created after the cutoff, quotes the strongest matching
sentence, and flags distinct explicit values for the same topic. It requires
at least half the distinct query terms. This is a lexical filter, not a truth
check. Search output is plaintext. Keep source versions to preserve history.

Design references include the original [HippocampAI provenance example](https://github.com/rexdivakar/HippocampAI/blob/main/examples/conflict_and_provenance_demo.py)
and [NexusRAG sentence correction](https://github.com/boss477/NexusRAG/blob/main/app/agents/correction.py).
