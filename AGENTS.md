# Agent Notes

## Repo Shape
- Backend is the `python/` package; run backend commands from `python/` because `config/settings.py` loads `.env`, `./uploads`, and `./memory.db` relative to the current working directory.
- Frontend path is intentionally misspelled as `fontend/vue-aapp/`; do not "fix" it in commands or imports.
- FastAPI entrypoint is `python/api/main.py`; LangGraph wiring is in `python/orchestrator/graph.py`; core agents live in `python/agents/`; storage/service adapters live in `python/services/`.
- There is no `docs/`, `doc/`, or `LICENSE` directory/file in the current tree despite README references.

## Backend Commands
- First create `python/.env` from `python/.env.example` and set `OPENAI_API_KEY` before starting the API.
- Host-run backend with dependency containers: `docker compose up -d neo4j chromadb zookeeper kafka mongodb`, then `cd python`, `python -m pip install -r requirements.txt`, `python -m api.main`.
- Equivalent explicit server command from `python/`: `uvicorn api.main:app --host 0.0.0.0 --port 8080 --reload`.
- Full compose is `docker compose up -d --build`, but it also starts the `api` service; `python/.env` is required and the sample localhost service URLs are host-oriented, not container-to-container names.
- API startup creates a MongoDB LangGraph checkpointer during lifespan; MongoDB must be reachable or normal startup fails.

## Services And Env
- Root `docker-compose.yml` defines Neo4j `7474/7687` (`neo4j/password`), ChromaDB `8000`, Kafka `9092` plus Zookeeper, MongoDB `27017`, and API `8080`.
- Default vector backend is ChromaDB; `VECTOR_STORE_TYPE=pgvector` needs an external PostgreSQL/PGVector service because compose does not provide one.
- Local host parsing of images/PDF fallbacks needs Tesseract with `chi_sim+eng` and Poppler; the Dockerfile installs these, but a local Python run depends on host tools.
- DashScope-compatible embeddings are selected when `OPENAI_BASE_URL` contains `dashscope`; otherwise `OpenAIEmbeddings` uses `OPENAI_BASE_URL` directly.

## Frontend Commands
- From `fontend/vue-aapp/`: `npm install`, `npm run serve`, `npm run build`, `npm run lint`.
- Vue dev server runs on `8081` and proxies `/api` to `http://localhost:8080` via `vue.config.js`.
- Frontend auth is mock-only (`admin` / `admin123` in `src/composables/useAuth.js`); backend endpoints do not enforce that token.

## Verification
- Python tests: `cd python; pytest tests/`. Currently `python/tests/` only has `__init__.py`, so expect no meaningful tests unless new ones are added.
- No Python Ruff/Black/mypy/pytest config is present; avoid inventing repo-specific formatter or typecheck commands.
- Frontend ESLint config lives in `fontend/vue-aapp/package.json`; it disables `vue/multi-word-component-names` and `no-unused-vars`.

## Runtime Architecture Gotchas
- `api/main.py` constructs global `VectorStoreService`, `KnowledgeGraphService`, `MemoryService`, and compiles three checkpointed workflows: `ingest`, `qa`, and `update`.
- Ingest flow is `parse -> extract -> store_vectors -> store_graph`; QA is a single `QAAgent` node; update retries failed changes up to 3 times.
- Vector collection name is fixed as `knowledge_chunks`.
- Uploads default to `./uploads`; with the recommended backend cwd this is `python/uploads`, not root `uploads`.
- `memory.db` defaults to `./memory.db`; it is runtime state and ignored by `.gitignore`.
- Parser-supported extensions are `.pdf`, `.png`, `.jpg`, `.jpeg`, `.csv`, `.xlsx`, `.xls`, `.txt`, `.md`; Word files are not supported by code despite README prose.
- Excel parsing imports `openpyxl`, but `requirements.txt` does not list it directly; verify/install it before relying on XLSX ingestion.
