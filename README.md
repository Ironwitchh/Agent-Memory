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

Every AI chat starts from zero. You explain your project, your clients, your decisions — again and again. And everything you *do* tell it lives on someone else's server.

**Agent Memory gives you one place to remember everything**, under your control. Drop in notes, meeting minutes, PDFs, and docs. Then just ask: *"What budget did we agree with the client?"* — and get an answer that cites exactly which memory it came from.

Even better: it has a simple API, so **your AI agents can share the same memory.**

> 🔒 Your memory is one SQLite file on your disk. Works fully offline with a free local model (Ollama).

## ✨ Features

| | |
|---|---|
| 🧠 **Ask** | Natural-language questions, answered from *your* memories with `[1]` source citations |
| ➕ **Remember** | Quick notes with tags, or drag-and-drop `.txt`, `.md`, `.pdf`, `.csv`, `.json` files |
| 🔍 **Instant search** | Full-text search (SQLite FTS5) — fast, no model needed |
| 🔌 **Agent API** | `GET /api/search?q=…` lets any agent or script pull relevant memories |
| 🤖 **Any model** | Ollama (default, free), OpenAI, OpenRouter, Groq, [FreAI](https://github.com/Ironwitchh/Fre.AI)… any OpenAI-compatible API |
| 🗑️ **Forget** | Delete a memory and it's gone — really gone |

## ⚡ Quick start

**With Docker**
```bash
git clone https://github.com/Ironwitchh/Agent-Memory.git
cd Agent-Memory
docker compose up -d
```

**Or with Python 3.10+**
```bash
pip install -r requirements.txt
uvicorn app:app --port 8001
```

Open **http://localhost:8001**.

For answers, install [Ollama](https://ollama.com) and run `ollama pull llama3.2` — or set any other provider in **⚙️ Settings**. Search works even without a model.

## 🔌 Use it from your agents

```bash
# Save a memory
curl -X POST localhost:8001/api/memories -H 'Content-Type: application/json' \
  -d '{"title":"Client X","content":"Budget agreed: $5,000 for 10 creators","tags":"client"}'

# Retrieve relevant memories
curl 'localhost:8001/api/search?q=client budget'

# Ask a question
curl -X POST localhost:8001/api/ask -H 'Content-Type: application/json' -d '{"question":"What is the Client X budget?"}'
```

Pairs perfectly with **[AgentHub](https://github.com/Ironwitchh/Agent.Hub)** — give your whole AI team a shared memory.

## 🧩 How it works

```
 notes / files ──▶ split into chunks ──▶ SQLite FTS5 index
                                              │
 question ──▶ search top matches ─────────────┘──▶ LLM answers with [citations]
```

Two files: `app.py` (~200 lines of Python) and `static/index.html` (vanilla JS, no build step).

## 🗺️ Roadmap & good first issues

Agent Memory is brand new — **come help shape it.**

**🟢 Good first issues**
- [ ] Edit an existing memory
- [ ] Export / import all memories (JSON, Markdown)
- [ ] Filter by tag; tag autocomplete
- [ ] `.docx` upload support
- [ ] Dark/light theme & UI translations

**🟡 Intermediate**
- [ ] Semantic search with embeddings (hybrid with FTS5)
- [ ] Chat with follow-up questions (conversation memory)
- [ ] Watch a folder (e.g. Obsidian vault) and auto-import changes
- [ ] Save web pages by URL
- [ ] Optional encryption at rest

**🔴 Big ideas**
- [ ] **MCP server** so Claude, Cursor and other AI apps can read/write your memory
- [ ] Auto-extract facts, people and decisions from chats
- [ ] Browser extension: "remember this page"
- [ ] Mobile capture (Telegram bot / PWA)

Have an idea? [Open an issue](https://github.com/Ironwitchh/Agent-Memory/issues/new).

## 🤝 Contributing

1. Fork & clone
2. `pip install -r requirements.txt && uvicorn app:app --reload --port 8001`
3. Edit, refresh, open a PR

See **[CONTRIBUTING.md](CONTRIBUTING.md)**.

## ⚠️ Security note

There's no login yet. Docker binds to `127.0.0.1` only — don't expose it to the internet until auth is added (want to build it?).

## 📄 License

MIT © 2026 Roni Setiyawan

<div align="center">

**If Agent Memory saved you from repeating yourself, give it a ⭐**

</div>
