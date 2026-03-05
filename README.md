## Ollama Credits API

A small FastAPI service that exposes a `/generate` endpoint backed by an Ollama model, with simple **per‑API‑key credit limits**.

---

### Requirements

- Python 3.9+
- An Ollama server running locally (or reachable from this service)
- `ollama` Python package (installed via `requirements.txt`)

---

### Installation

From the project root:

- **Create a virtualenv** (recommended):
  ```bash
  python -m venv .venv
  source .venv/bin/activate  # on Windows: .venv\Scripts\activate
  ```
- **Install runtime and dev dependencies**:
  ```bash
  pip install -r requirements.txt
  ```
- **Configure environment** in a `.env` file:
  ```bash
  API_KEY=your-test-api-key
  OLLAMA_MODEL=mistral  # or any other model available to your Ollama instance
  ```

> `API_KEY` is the key clients must send in the `x-api-key` header.
> `OLLAMA_MODEL` is optional and defaults to `mistral` if omitted.

---

### Running the API

From the project root:

```bash
uvicorn main:app --reload
```

By default the server listens on `http://127.0.0.1:8000`.
Interactive docs are available at:

- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

---

### API Overview

#### `POST /generate`

- **Description**: Generate a response from the configured Ollama model.
- **Auth**: Requires `x-api-key` header with a key that still has credits.
- **Credits**: Each successful or attempted generation consumes **1 credit**.
  If the upstream Ollama call fails, the credit is automatically **refunded**.

**Request**

- **Headers**
  - `x-api-key`: your API key (must match `API_KEY` from `.env`)
- **Body (JSON)**
  ```json
  {
    "prompt": "Tell me about Python"
  }
  ```

**Responses (examples)**

- `200 OK`
  ```json
  {
    "response": "Python is a high-level, interpreted programming language..."
  }
  ```
- `401 Unauthorized`
  ```json
  { "detail": "Missing API Key" }
  ```
  or
  ```json
  { "detail": "Invalid API Key, or no credits" }
  ```
- `422 Unprocessable Entity` – prompt is empty or invalid.
- `502 Bad Gateway` – error or unexpected response from Ollama:
  ```json
  { "detail": "Upstream LLM error: <ErrorType>" }
  ```

---

### Tests

Tests live under the `tests/` directory and use `pytest` and FastAPI’s `TestClient`.

Run them from the project root:

```bash
python -m pytest -q
```

The tests cover:

- Missing and invalid API key behavior
- Credit consumption and exhaustion
- Credit refund when the Ollama call fails
- Request validation for the `prompt` field

---

### Deployment notes

- This project uses an **in‑memory credit store**, so credits reset when the process restarts.
  For production use, you would likely want to back this with Redis or a database.
- The app is a standard ASGI application, so it can be deployed anywhere that supports FastAPI/Uvicorn (Docker, Kubernetes, serverless platforms with ASGI adapters, etc.).
