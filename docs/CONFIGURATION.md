# Configuration guide

Agent Memory has exactly **four** settings: where the database lives (`MEMORY_DB`) and three LLM settings (`MEMORY_LLM_URL`, `MEMORY_LLM_KEY`, `MEMORY_LLM_MODEL`). There is no config file.

## Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `MEMORY_DB` | `memory.db` (relative to the process working directory) | Path of the SQLite database file. In the Docker image it is set to `/data/memory.db` |
| `MEMORY_LLM_URL` | `http://localhost:11434/v1` | Base URL of an OpenAI-compatible API (the default is Ollama). The app appends `/chat/completions`; a trailing slash is stripped |
| `MEMORY_LLM_KEY` | empty | API key. If non-empty it is sent as `Authorization: Bearer <key>`. Leave empty for Ollama |
| `MEMORY_LLM_MODEL` | `llama3.2` | Model name sent in the request |

The environment variables are read once at start-up and are only **defaults**.

## Precedence: Settings screen beats environment

The three LLM settings can also be changed at runtime in the **Settings** tab of the UI (or with `PUT /api/settings`). Those values are stored in the `settings` table of the SQLite database. For each setting the app looks in the database first and falls back to the environment default only if the database has no value. So:

1. Value saved in Settings / `PUT /api/settings` (database), else
2. `MEMORY_LLM_*` environment variable, else
3. Built-in default from the table above.

Consequence: once you save settings in the UI, changing `MEMORY_LLM_URL` in your environment or compose file no longer has any effect for the saved keys. To go back to the environment values, delete the rows from the `settings` table (for example `sqlite3 memory.db "DELETE FROM settings;"`) or save the desired values in the UI.

The API key is never returned in full: the UI and `GET /api/settings` show `••••` plus the last 4 characters. Saving the masked value back leaves the stored key unchanged. The key is stored in plain text in the database file, so protect the file (and do not commit it; `*.db` and `data/` are in `.gitignore`).

## Provider recipes

Any server that implements `POST {base_url}/chat/completions` in the OpenAI format and returns `choices[0].message.content` works. Enter these in **Settings** or use the environment variables.

| Provider | Base URL | Model example | API key |
|---|---|---|---|
| Ollama (default, local, free) | `http://localhost:11434/v1` | `llama3.2` | leave empty |
| OpenAI | `https://api.openai.com/v1` | a chat model you have access to | your key |
| OpenRouter | `https://openrouter.ai/api/v1` | a model id from their catalogue | your key |
| Groq | `https://api.groq.com/openai/v1` | a model id from their catalogue | your key |
| FreAI (local) | the OpenAI-compatible URL your FreAI instance exposes | the model it serves | as required by your setup |

The URLs and model names for hosted providers come from those providers' own documentation, not from this repository; check them if a request fails. Use the exact model name your provider expects.

### Ollama setup

```bash
# install from https://ollama.com, then
ollama pull llama3.2
ollama serve        # usually already running as a service
```

No settings changes needed for a plain Python run. Search works even if no model is installed; only **Ask** needs one.

### Ollama with Docker

The provided `docker-compose.yml` already sets `MEMORY_LLM_URL=http://host.docker.internal:11434/v1` and maps `host.docker.internal` to the host gateway (`extra_hosts`), so the container can reach Ollama running on your host. Ollama must listen on an address reachable from the container (if it only listens on `127.0.0.1`, set `OLLAMA_HOST=0.0.0.0` for it).

## Docker configuration

`Dockerfile`:

- Base image `python:3.12-slim`, working directory `/app`
- Installs `requirements.txt`, copies the repo
- `ENV MEMORY_DB=/data/memory.db`, `VOLUME /data`, `EXPOSE 8001`
- Runs `uvicorn app:app --host 0.0.0.0 --port 8001`

`docker-compose.yml`:

- Service `memory`, built from the local Dockerfile
- Publishes `127.0.0.1:8001:8001` (reachable only from your own machine)
- Mounts `./data` on the host to `/data` in the container, so the database persists at `./data/memory.db`
- Sets `MEMORY_LLM_URL` to the host's Ollama; add `MEMORY_LLM_KEY` / `MEMORY_LLM_MODEL` under `environment:` to change them
- `restart: unless-stopped`

To use another provider via compose, edit `environment:`:

```yaml
    environment:
      - MEMORY_LLM_URL=https://api.openai.com/v1
      - MEMORY_LLM_KEY=sk-...
      - MEMORY_LLM_MODEL=gpt-4o-mini
```

To change the host port, edit the left side of the port mapping, e.g. `"127.0.0.1:9000:8001"`.

## Plain Python configuration

```bash
MEMORY_DB=/path/to/memory.db \
MEMORY_LLM_URL=http://localhost:11434/v1 \
MEMORY_LLM_MODEL=llama3.2 \
uvicorn app:app --host 127.0.0.1 --port 8001
```

`--host`, `--port` and `--reload` are standard uvicorn options; they are not Agent Memory settings. The database file and its tables are created automatically at import time if they do not exist.

## Built-in constants (code changes required)

These are not configurable without editing `app.py`:

| Constant | Value | Where it matters |
|---|---|---|
| `CHUNK` | 900 characters | Target size of each searchable chunk |
| Search `k` default | 8 | Chunks retrieved for `GET /api/search` (overridable with `?k=`) and for `/api/ask` (fixed at 8) |
| Memory list limit | 200 newest; 50 chunk hits when searching | `GET /api/memories` |
| List preview | 300 characters | Content shown in list responses |
| Model request timeout | 300 seconds | `/api/ask` |
| System prompt | see README | Instructs the model to answer only from memories and cite `[n]` |
