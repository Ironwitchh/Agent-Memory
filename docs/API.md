# Agent Memory API reference

Every endpoint below is implemented in [`app.py`](../app.py). The server is a FastAPI app, so interactive OpenAPI docs are also generated automatically by FastAPI at `/docs` (Swagger UI) and `/openapi.json` when the server is running.

- Base URL: `http://localhost:8001` (default port used by the Dockerfile, docker-compose and the README commands)
- Format: JSON in, JSON out (except `POST /api/upload`, which is `multipart/form-data`, and `GET /`, which returns the HTML UI)
- Authentication: **none**. There is no login or API token. See the security note in the [README](../README.md#security-note).
- CORS: not configured, so browsers on other origins cannot call the API directly. Scripts and server-side agents (curl, Python, Node) are unaffected.

## Quick reference

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/memories` | Save a note |
| POST | `/api/upload` | Upload one or more files (txt/md/csv/json/other text, or PDF) |
| GET | `/api/memories` | List the 200 newest memories, or search with `?q=` |
| GET | `/api/memories/{mid}` | Get one memory with its full content |
| DELETE | `/api/memories/{mid}` | Delete a memory and its search chunks |
| GET | `/api/search` | Raw retrieval of the best matching chunks (for agents) |
| POST | `/api/ask` | Ask a question; answered by your LLM from retrieved chunks, with sources |
| GET | `/api/settings` | Read the LLM settings (API key masked) |
| PUT | `/api/settings` | Save the LLM settings |
| GET | `/api/stats` | Count of memories and chunks |
| GET | `/` | Serves the web UI (`static/index.html`) |

---

## POST /api/memories

Save a note.

Request body:

| Field | Type | Required | Notes |
|---|---|---|---|
| `content` | string | yes | The note text |
| `title` | string | no | If empty, the first line of `content` truncated to 60 characters is used |
| `tags` | string | no | Free-form string (the UI suggests comma-separated, but the server stores whatever you send). Tags are included in the searchable text |

```bash
curl -X POST localhost:8001/api/memories \
  -H 'Content-Type: application/json' \
  -d '{"title":"Client X","content":"Budget agreed: $5,000 for 10 creators","tags":"client"}'
```

Response:

```json
{"id": 1}
```

Notes: the memory is stored with `source = "note"`. A missing `content` field returns HTTP 422 (FastAPI validation error).

---

## POST /api/upload

Upload files as `multipart/form-data`. The form field name must be `files` and can be repeated.

```bash
curl -X POST localhost:8001/api/upload \
  -F 'files=@meeting-notes.md' \
  -F 'files=@contract.pdf'
```

Response: a list with one entry per file that was actually saved.

```json
[
  {"id": 2, "name": "meeting-notes.md"},
  {"id": 3, "name": "contract.pdf"}
]
```

Behaviour, exactly as implemented:

- A filename ending in `.pdf` (case-insensitive) is parsed with `pypdf`; the text of every page is extracted and joined with blank lines.
- Any other file is decoded as UTF-8 with undecodable bytes silently dropped (`errors="ignore"`). So `.txt`, `.md`, `.csv`, `.json`, source code and similar text files work. Binary formats such as `.docx` are not parsed and would only yield garbage or nothing.
- If the resulting text is empty or whitespace-only (for example a scanned PDF with no text layer), the file is skipped and does not appear in the response. There is no OCR.
- The memory title is the file name; `source` is `"file"`; tags are empty.
- A corrupt PDF makes `pypdf` raise, which surfaces as HTTP 500 for the whole request.
- There is no size limit in the code; the whole file is read into memory.

---

## GET /api/memories

List memories.

| Query param | Type | Default | Notes |
|---|---|---|---|
| `q` | string | empty | If empty, returns the 200 newest memories (highest id first). If set, runs a search over up to 50 chunk hits and returns each matching memory once, in relevance order |

```bash
curl 'localhost:8001/api/memories'
curl 'localhost:8001/api/memories?q=budget'
```

Response: a list of memory rows. `content` is truncated to the first 300 characters in list responses (use `GET /api/memories/{mid}` for the full text).

```json
[
  {
    "id": 1,
    "title": "Client X",
    "source": "note",
    "tags": "client",
    "content": "Budget agreed: $5,000 for 10 creators",
    "created": 1766073600.123
  }
]
```

`created` is a Unix timestamp in seconds (float). `source` is `"note"` or `"file"`.

---

## GET /api/memories/{mid}

Return one memory with its full `content`.

```bash
curl localhost:8001/api/memories/1
```

Response: same shape as above, with the complete `content`. HTTP 404 if the id does not exist.

---

## DELETE /api/memories/{mid}

Delete the memory row and all of its chunks from the search index.

```bash
curl -X DELETE localhost:8001/api/memories/1
```

Response:

```json
{"ok": true}
```

The call also returns `{"ok": true}` for an id that does not exist (it is not an error).

---

## GET /api/search

The plain retrieval endpoint intended for other agents and scripts. No LLM is involved, so it works even when no model is configured.

| Query param | Type | Default | Notes |
|---|---|---|---|
| `q` | string | required | The query text |
| `k` | integer | 8 | Maximum number of chunks returned. The code does not cap it |

```bash
curl 'localhost:8001/api/search?q=client%20budget&k=5'
```

Response: a list of chunk hits, best first.

```json
[
  {
    "text": "Client X\nclient\nBudget agreed: $5,000 for 10 creators",
    "memory_id": 1,
    "title": "Client X",
    "source": "note",
    "score": -1.23
  }
]
```

Field notes:

- `text` is the indexed chunk text, which is `title + "\n" + tags + "\n" + chunk body`. So the title and tags are part of the text you get back.
- `memory_id` can be passed to `GET /api/memories/{mid}` to fetch the whole document.
- `score` is the raw SQLite FTS5 `bm25()` value. In SQLite, **lower (more negative) means a better match**, and results are already sorted that way.
- Several hits can come from the same memory (one per matching chunk).
- Query handling: the query is lowercased and split into words of 2 or more word characters (`\w{2,}`); each word is matched as a prefix and words are combined with OR. A query with no such words returns `[]`.

---

## POST /api/ask

Retrieve relevant chunks, then ask the configured LLM to answer using only those chunks.

Request body:

```json
{"question": "What is the Client X budget?"}
```

```bash
curl -X POST localhost:8001/api/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"What is the Client X budget?"}'
```

Successful response:

```json
{
  "answer": "The agreed budget is $5,000 for 10 creators [1].",
  "sources": [
    {"n": 1, "id": 1, "title": "Client X"}
  ]
}
```

- `sources[].n` is the citation number the model was told to use (`[1]`, `[2]`, ...), `id` is the memory id and `title` its title.
- `sources` lists one entry per retrieved chunk (up to 8), not per memory, so the same memory id can appear more than once under different numbers.

When the search finds nothing, no model call is made and the response is:

```json
{"answer": "I couldn't find anything about that in your memory yet.", "sources": []}
```

If the model call fails for any reason (server unreachable, bad key, wrong model name, non-2xx status, unexpected response shape), the endpoint returns **HTTP 502** with a body like:

```json
{"detail": "AI model error: <details>. Check Settings — search still works without a model."}
```

The HTTP timeout for the model call is 300 seconds. The request is non-streaming. See [How "ask" works](../README.md#how-ask-with-citations-works) for the prompt that is sent.

---

## GET /api/settings

Returns the effective LLM settings (database value if saved, otherwise the environment default). The API key is masked.

```bash
curl localhost:8001/api/settings
```

```json
{"base_url": "http://localhost:11434/v1", "model": "llama3.2", "api_key": ""}
```

With a key set, `api_key` is `"••••"` followed by its last 4 characters, for example `"••••abcd"`.

---

## PUT /api/settings

Save LLM settings. They are written to the `settings` table of the SQLite database and take effect immediately (no restart), overriding the environment variables.

| Field | Type | Required | Notes |
|---|---|---|---|
| `base_url` | string | yes | OpenAI-compatible base URL, e.g. `http://localhost:11434/v1`. `/chat/completions` is appended |
| `model` | string | yes | Model name sent to the provider |
| `api_key` | string | no (default `""`) | If the value starts with `••••` it is treated as "unchanged" and ignored. An empty string overwrites the stored key with an empty value |

```bash
curl -X PUT localhost:8001/api/settings \
  -H 'Content-Type: application/json' \
  -d '{"base_url":"https://api.openai.com/v1","model":"gpt-4o-mini","api_key":"sk-..."}'
```

Response:

```json
{"ok": true}
```

Because `api_key` is optional in the schema but the UI always sends the masked value back unchanged, sending a request **without** `api_key` also stores an empty key (the field defaults to `""`). Include the key, or the masked `••••` placeholder, whenever you only want to change the URL or model.

---

## GET /api/stats

```bash
curl localhost:8001/api/stats
```

```json
{"memories": 12, "chunks": 47}
```

`chunks` is the number of rows in the FTS5 index.

---

## GET /

Returns `static/index.html`, the single-page web UI.

---

## Errors

| Status | When |
|---|---|
| 404 | `GET /api/memories/{mid}` for a missing id |
| 422 | Request body or query parameters fail validation (for example missing `content`, missing `q`, non-integer `mid`) |
| 502 | `POST /api/ask` could not get an answer from the model |
| 500 | Unhandled errors, such as a corrupt PDF in `POST /api/upload` |

## Python example

```python
import httpx

BASE = "http://localhost:8001"

# remember
mid = httpx.post(f"{BASE}/api/memories", json={
    "title": "Deploy decision", "content": "We deploy on Fridays only for hotfixes.", "tags": "ops"
}).json()["id"]

# retrieve context for a prompt
hits = httpx.get(f"{BASE}/api/search", params={"q": "deploy friday", "k": 5}).json()
context = "\n\n".join(h["text"] for h in hits)

# or let Agent Memory answer
print(httpx.post(f"{BASE}/api/ask", json={"question": "When do we deploy?"}, timeout=300).json())
```
