<div align="center">

<img src="assets/banner.svg" alt="Agent Memory" width="100%">

# 🧠 Agent Memory

### A private second brain for you — and your AI agents.

**Save notes and files. Ask questions in plain language. Get answers with sources. Nothing leaves your machine.**

[![License: MIT](https://img.shields.io/badge/License-MIT-10b981.svg)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-22d3ee.svg)](CONTRIBUTING.md)
[![Good first issues](https://img.shields.io/badge/good%20first%20issues-ready-f59e0b.svg)](#-roadmap--good-first-issues)

</div>

---

Every AI chat starts from zero. You explain your project, your clients, your decisions, again and again. And everything you *do* tell it lives on someone else's server.

**Agent Memory gives you one place to remember everything**, under your control. Drop in notes, meeting minutes, PDFs and text documents. Then just ask: *"What budget did we agree with the client?"* and get an answer that cites exactly which memory it came from.

It also has a simple HTTP API, so **your AI agents can share the same memory.**

> Your memory is one SQLite file on your disk. Search works fully offline, and so does asking if you use a local model such as Ollama. Note: when you use a hosted model provider, the retrieved memory excerpts and your question are sent to that provider.

## Contents

- [Overview](#overview)
- [Features in detail](#features-in-detail)
- [How it works](#how-it-works)
- [Requirements](#requirements)
- [Install and run](#install-and-run)
- [Configuration](#configuration)
- [Usage walkthrough](#usage-walkthrough)
- [Agent API](#agent-api)
- [Using it with AgentHub](#using-it-with-agenthub)
- [Data storage and backup](#data-storage-and-backup)
- [Project structure](#project-structure)
- [Troubleshooting and FAQ](#troubleshooting-and-faq)
- [Security note](#security-note)
- [Roadmap and good first issues](#-roadmap--good-first-issues)
- [Contributing](#contributing)
- [License](#license)

## Overview

Agent Memory is a small self-hosted web app and API:

- **Backend:** a single Python file, `app.py` (FastAPI + SQLite, about 200 lines).
- **Frontend:** a single HTML file, `static/index.html` (vanilla JavaScript, no build step, no frameworks).
- **Storage and search:** one SQLite database file with an FTS5 full-text index.
- **AI answers:** any OpenAI-compatible chat API (Ollama by default). The model is optional; without it you still get saving, browsing and search.

It runs on port 8001, serves the UI at `/` and the JSON API under `/api`.

## Features in detail

### Notes ("Remember")
Type a note with an optional title and optional tags and save it. If you leave the title empty, the first line of the note (cut to 60 characters) becomes the title. Tags are a free-form string (for example `work, client-x`); they are stored with the note and are also part of the searchable text, so searching for a tag finds the notes carrying it. Notes are stored with source `note`.

### File upload
Drag and drop files onto the drop zone (or click it to pick files; multiple files at once are supported). Each file becomes one memory titled with the file name and stored with source `file`.
- **PDF** (`.pdf`): text is extracted page by page with `pypdf`.
- **Everything else** is read as UTF-8 text with invalid bytes ignored. The file picker offers `.txt`, `.md`, `.pdf`, `.csv`, `.json`; the API itself will also accept other text-based files.
- Files that produce no text (for example scanned PDFs without a text layer, which are not OCR'd) are silently skipped, so the "remembered N file(s)" message counts only files that were actually saved.
- `.docx` and other binary formats are not supported (see the roadmap).

### Full-text search
Every memory is split into chunks and indexed with SQLite FTS5 (unicode tokenizer, diacritics removed). Search is instant, needs no model and no network. Matching is by word prefix (typing `budg` matches "budget"), terms are OR-combined, and results are ranked with BM25 so chunks matching more or rarer terms come first. Words shorter than 2 characters are ignored. The **Memories** tab uses the same engine for its filter box.

### Memory browser
The **Memories** tab lists the 200 newest memories (title, tags, a 300-character preview, timestamp). With text in the filter box it shows the memories that match the search instead. Click a memory to open the full text in a dialog.

### Ask, with citations
Type a question in plain language. Agent Memory retrieves the 8 best matching chunks, sends them with your question to your configured model, and returns the answer together with a numbered source list. The model is instructed to use only your memories, to cite like `[1]`, to say so if the answer is not in them, and to reply in your language. Each source in the UI is a link that opens the memory it came from. If nothing matches, you get a fixed "couldn't find anything" message and no model call is made. Details in [How "ask" works](#how-ask-with-citations-works).

### Forget
Open a memory and click **Forget** (with a confirmation prompt) to delete the memory and all of its search chunks. See [Data storage and backup](#data-storage-and-backup) for what "deleted" means at the file level.

### Settings (any OpenAI-compatible model)
The **Settings** tab sets the base URL, model name and API key used for asking. Works with Ollama (default), OpenAI, OpenRouter, Groq, [FreAI](https://github.com/Ironwitchh/Fre.AI) or any server that exposes `/chat/completions` in the OpenAI format. Settings are saved in the database and apply immediately. The API key is masked in the UI after saving.

### Agent API
A small JSON API (`/api/search`, `/api/memories`, `/api/ask`, ...) lets scripts and other agents save, retrieve and ask. See [Agent API](#agent-api) and [docs/API.md](docs/API.md).

### Stats
The header of the UI shows the number of memories. `GET /api/stats` returns the number of memories and indexed chunks.

## How it works

```
 notes / files ──▶ split into ~900-char chunks ──▶ SQLite FTS5 index
                                                         │
 question ──▶ keyword search (BM25) top 8 ───────────────┘──▶ LLM answers with [citations]
```

### Storage
Everything lives in one SQLite file (`memory.db` by default, see `MEMORY_DB`). Three tables are created automatically on start-up:

| Table | Columns | Purpose |
|---|---|---|
| `memories` | `id`, `title`, `source` (`note` or `file`), `tags`, `content`, `created` (Unix time) | The full original text of every note/file |
| `chunks` | FTS5 virtual table: `text` (indexed), `memory_id` (not indexed) | The searchable pieces. Tokenizer: `unicode61 remove_diacritics 2` |
| `settings` | `k`, `v` | LLM settings saved from the UI (`base_url`, `api_key`, `model`) |

### Indexing (chunking)
When a memory is saved, its text is split on blank lines into paragraphs, and paragraphs are packed together into chunks of about 900 characters. A single paragraph longer than 900 characters is cut into 900-character slices. Each chunk is indexed as `title + newline + tags + newline + chunk text`, so the title and tags are searchable and are also visible to the model as part of each excerpt. The full text is kept in `memories.content` and is what you see when you open a memory.

### Search
The query is lowercased and split into words of two or more word characters. Each word becomes an FTS5 prefix term and the terms are joined with OR (`"client"* OR "budget"*`). Chunks are ordered by `bm25()` (lower score is better) and the top `k` are returned (default 8). This is keyword search, not semantic search: it finds the words you type (and words that start with them), not synonyms. Embedding-based search is on the roadmap.

### How "ask with citations" works
1. Run the search above for your question (top 8 chunks). If there are no hits, return the fixed message `I couldn't find anything about that in your memory yet.` with an empty source list.
2. Build a context block, numbering the chunks: `[1] (Title)` followed by the chunk text, then `[2] ...`.
3. Send a non-streaming `POST {base_url}/chat/completions` request with two messages: a system message ("answer using ONLY the user's saved memories below; cite sources like [1]; if the memories don't contain the answer, say so; reply in the user's language") and a user message containing the memories and your question. The `Authorization: Bearer` header is added if an API key is set. Timeout is 300 seconds.
4. Return the model's reply as `answer` plus `sources`: for each numbered chunk, its number, memory id and title.

Because citations are produced by the model following the instruction, they are only as reliable as the model: the `sources` list always shows what was *provided* to the model, while the `[n]` markers in the text show what the model *claims* to have used. Sources are per chunk, so one memory can appear under several numbers. If the model call fails, the API returns HTTP 502 with a hint; search keeps working.

## Requirements

- **Python 3.10+** (for running without Docker), or **Docker with Compose** (the image uses Python 3.12).
- Python packages (from `requirements.txt`): `fastapi>=0.110`, `uvicorn>=0.29`, `httpx>=0.27`, `pypdf>=4.0`, `python-multipart>=0.0.9`. SQLite with FTS5 support is needed; it is included in standard Python builds.
- **Optional, for Ask:** an OpenAI-compatible chat model, such as [Ollama](https://ollama.com) running locally (free) or a hosted provider with an API key.
- A modern browser for the UI.

## Install and run

### With Docker

```bash
git clone https://github.com/Ironwitchh/Agent-Memory.git
cd Agent-Memory
docker compose up -d
```

Open **http://localhost:8001**. The container:
- publishes the port on `127.0.0.1` only,
- stores the database on your host in `./data/memory.db` (mounted at `/data`),
- is preconfigured to reach Ollama on the host via `http://host.docker.internal:11434/v1`,
- restarts automatically unless you stop it.

Useful commands: `docker compose logs -f`, `docker compose down`, `docker compose up -d --build` (after pulling updates).

### With plain Python

```bash
git clone https://github.com/Ironwitchh/Agent-Memory.git
cd Agent-Memory
python -m venv .venv && source .venv/bin/activate   # optional but recommended
pip install -r requirements.txt
uvicorn app:app --port 8001
```

Open **http://localhost:8001**. The database `memory.db` is created in the directory you start the command from. Add `--reload` while developing. uvicorn binds to `127.0.0.1` by default.

### Set up a model for Ask

```bash
# install Ollama from https://ollama.com, then
ollama pull llama3.2
```

Or open **Settings** in the UI and enter another provider's base URL, model and key. Search, notes and uploads work without any model. See the [configuration guide](docs/CONFIGURATION.md) for provider recipes.

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `MEMORY_DB` | `memory.db` (Docker: `/data/memory.db`) | Path of the SQLite database file |
| `MEMORY_LLM_URL` | `http://localhost:11434/v1` | OpenAI-compatible base URL (`/chat/completions` is appended) |
| `MEMORY_LLM_KEY` | empty | API key, sent as a Bearer token if set |
| `MEMORY_LLM_MODEL` | `llama3.2` | Model name |

The three `MEMORY_LLM_*` values are only defaults: anything you save in the **Settings** tab is stored in the database and takes precedence. The full guide, with provider examples, Docker options and the list of constants, is in **[docs/CONFIGURATION.md](docs/CONFIGURATION.md)**.

## Usage walkthrough

1. **Open the UI** at http://localhost:8001. The tabs are Ask, Remember, Memories and Settings.
2. **Configure a model** (optional, only for Ask): Settings tab, enter Base URL, Model and API key if needed, click Save.
3. **Add a note:** Remember tab, write the note, optionally a title and tags, click Remember. A short "saved" confirmation appears and the memory counter in the header updates.
4. **Upload files:** in the Remember tab, drop `.txt`, `.md`, `.pdf`, `.csv` or `.json` files on the drop zone, or click it to choose files. A message lists the files that were remembered.
5. **Find things:** Memories tab, type in the filter box (it searches as you type, after a short pause). Click a result to read the whole memory.
6. **Ask a question:** Ask tab, type a question and press Enter or click Ask. The answer appears with a "Sources" line; click a source to open the memory it came from. If you see an error instead, check Settings and that your model server is running.
7. **Forget:** open a memory and click Forget, then confirm.

Tips: put concrete names and keywords in notes and questions (the search is keyword-based), and ask in the same wording you used when saving.

## Agent API

All endpoints are under `/api`, return JSON, and need no authentication. The full reference with every field, response and error is in **[docs/API.md](docs/API.md)**. The essentials:

```bash
# Save a memory
curl -X POST localhost:8001/api/memories -H 'Content-Type: application/json' \
  -d '{"title":"Client X","content":"Budget agreed: $5,000 for 10 creators","tags":"client"}'
# -> {"id": 1}

# Retrieve relevant memory chunks (no LLM needed)
curl 'localhost:8001/api/search?q=client budget&k=5'
# -> [{"text":"Client X\nclient\nBudget agreed: $5,000 for 10 creators","memory_id":1,"title":"Client X","source":"note","score":-1.2}]

# Ask a question
curl -X POST localhost:8001/api/ask -H 'Content-Type: application/json' -d '{"question":"What is the Client X budget?"}'
# -> {"answer":"... [1]","sources":[{"n":1,"id":1,"title":"Client X"}]}
```

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/memories` | Save a note (`content`, optional `title`, `tags`) |
| POST | `/api/upload` | Upload files (multipart field `files`) |
| GET | `/api/memories?q=` | List newest 200, or search |
| GET | `/api/memories/{id}` | Full memory |
| DELETE | `/api/memories/{id}` | Forget a memory |
| GET | `/api/search?q=&k=` | Raw retrieval for agents |
| POST | `/api/ask` | Answer with sources |
| GET / PUT | `/api/settings` | Read / save LLM settings |
| GET | `/api/stats` | Memory and chunk counts |

Since the app is FastAPI, interactive OpenAPI docs are available at http://localhost:8001/docs while it runs.

## Using it with AgentHub

[AgentHub](https://github.com/Ironwitchh/Agent.Hub) uses Agent Memory as its shared memory. The integration surface on the Agent Memory side is the HTTP API above: an agent (or AgentHub itself) calls `GET /api/search?q=...` to pull relevant memories before acting, `POST /api/memories` to store what it learned, or `POST /api/ask` to get a cited answer. The retrieval endpoint is documented in the code as the one "other agents (e.g. AgentHub) can call".

To connect them, run Agent Memory (port 8001 by default) and point the agent or AgentHub at its base URL, for example `http://localhost:8001`. If AgentHub runs in another container, `localhost` will not reach the host: use a URL that is reachable from that container, and note that the provided compose file publishes the port on `127.0.0.1` only. Refer to the AgentHub repository for how it is configured on its side; that part is not defined in this repository.

## Data storage and backup

- All data (memories, search index, saved settings including the API key) is in the single SQLite file `MEMORY_DB`. With Docker it is `./data/memory.db` on the host.
- **Backup:** stop the app (or make sure nothing is writing) and copy the `.db` file. To copy while running, use SQLite's online backup, e.g. `sqlite3 memory.db ".backup backup.db"`. If you see `memory.db-wal` or `-journal` files next to it, copy them together or use the `.backup` command.
- **Restore / move machines:** put the file at the `MEMORY_DB` path before starting the app.
- **Delete everything:** stop the app and remove the database file.
- **What Forget does:** it deletes the rows from `memories` and `chunks`. Like any SQLite delete, the file is not rewritten or vacuumed by the app, so freed space may still hold the old bytes until SQLite reuses it. If you need the data physically gone, run `sqlite3 memory.db "VACUUM;"` afterwards.
- The database is not encrypted, and the API key is stored in plain text in it. `*.db` and `data/` are git-ignored; never commit them.
- There is no export/import feature yet (roadmap).

## Project structure

```
Agent-Memory/
├── app.py               # FastAPI backend: SQLite schema, chunking, search, upload, ask, settings
├── static/
│   └── index.html       # Whole web UI: HTML + CSS + vanilla JS
├── assets/
│   ├── banner.svg       # README banner
│   └── social-preview.png
├── docs/
│   ├── API.md           # Full API reference
│   └── CONFIGURATION.md # Settings, providers, Docker
├── Dockerfile           # python:3.12-slim image, runs uvicorn on 8001
├── docker-compose.yml   # Localhost-only port, ./data volume, Ollama on host
├── requirements.txt     # Python dependencies
├── CONTRIBUTING.md
├── LICENSE              # MIT
└── .gitignore
```

## Troubleshooting and FAQ

**Ask shows "AI model error: ... Check Settings".**
The call to your model failed. Check that the model server is running, that Base URL ends with the API root (for Ollama `http://localhost:11434/v1`), that the model name exists (`ollama list`), and that the API key is right. The error text after "AI model error:" contains the underlying reason. Search still works meanwhile.

**It works with Python but not in Docker (cannot reach Ollama).**
Inside a container `localhost` is the container itself. The compose file uses `host.docker.internal`; make sure Ollama listens on an interface the container can reach (for example set `OLLAMA_HOST=0.0.0.0` for Ollama). If you changed the URL in Settings, that value overrides the compose environment variable.

**I changed `MEMORY_LLM_URL` but nothing changes.**
Values saved in the Settings tab are stored in the database and take precedence over environment variables. Save the new value in Settings, or clear the `settings` table.

**"I couldn't find anything about that in your memory yet."**
The keyword search returned nothing. Search is word-prefix matching, not semantic, so use words that appear in your memories. One-character words are ignored.

**A PDF uploaded but nothing was saved.**
It probably has no text layer (a scan or images). There is no OCR. Corrupt PDFs can make the upload request fail with an error.

**Can I upload .docx?**
Not yet. The file would be read as plain text and give unusable content. Convert to PDF, text or Markdown first.

**Are my notes sent to the cloud?**
Saving, browsing and search are entirely local. Only the **Ask** feature sends data, and only to the model URL you configured: your question plus the top 8 retrieved excerpts. With Ollama on your own machine nothing leaves it.

**The page loads but the counter or list is empty.**
You may be pointing at a new database. Check `MEMORY_DB` (a relative path depends on the directory where you started uvicorn).

**Port 8001 is taken.**
Run `uvicorn app:app --port 8002`, or change the port mapping in `docker-compose.yml`.

**Do the same note and file get de-duplicated?**
No. Every save or upload creates a new memory.

**Can I edit a memory?**
Not yet; delete and re-add it (editing is on the roadmap).

## Security note

There is no login yet and the API is open to anyone who can reach the port. Docker publishes the port on `127.0.0.1` only. Do not expose it to the internet (for example through port forwarding, `--host 0.0.0.0` on a public machine, or by changing the compose mapping) until authentication is added. Do not save secrets you would not want in a plain SQLite file. Want to build auth? See the roadmap.

## 🗺️ Roadmap & good first issues

Agent Memory is brand new, **come help shape it.**

**Good first issues**
- [ ] Edit an existing memory
- [ ] Export / import all memories (JSON, Markdown)
- [ ] Filter by tag; tag autocomplete
- [ ] `.docx` upload support
- [ ] Dark/light theme & UI translations

**Intermediate**
- [ ] Semantic search with embeddings (hybrid with FTS5)
- [ ] Chat with follow-up questions (conversation memory)
- [ ] Watch a folder (e.g. Obsidian vault) and auto-import changes
- [ ] Save web pages by URL
- [ ] Optional encryption at rest

**Big ideas**
- [ ] **MCP server** so Claude, Cursor and other AI apps can read/write your memory
- [ ] Auto-extract facts, people and decisions from chats
- [ ] Browser extension: "remember this page"
- [ ] Mobile capture (Telegram bot / PWA)

Have an idea? [Open an issue](https://github.com/Ironwitchh/Agent-Memory/issues/new).

## Contributing

1. Fork & clone
2. `pip install -r requirements.txt && uvicorn app:app --reload --port 8001`
3. Edit, refresh, open a PR

Guidelines: one feature or fix per PR, no frontend frameworks or build tools (keep it hackable), test locally (a free Ollama model is fine), include a screenshot for UI changes, and never commit API keys, `.db` files or personal notes. Open an issue first for anything big. Full details in **[CONTRIBUTING.md](CONTRIBUTING.md)**.

## License

MIT, copyright 2026 Roni Setiyawan. See [LICENSE](LICENSE).

<div align="center">

**If Agent Memory saved you from repeating yourself, give it a star**

</div>
