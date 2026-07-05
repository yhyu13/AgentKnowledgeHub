# AgentKnowledgeHub Implementation Guide

AgentKnowledgeHub is a learning-oriented multi-agent knowledge management system. It combines a FastAPI backend, LangGraph workflows, document parsing agents, vector retrieval, Neo4j graph retrieval, conversation memory, and a Vue frontend.

This README describes the current repository implementation, including known gaps and caveats. It is intentionally source-oriented so it can be used for code review, onboarding, and interview preparation.

## What This Repository Contains

- Backend package: `python/`
- FastAPI entrypoint: `python/api/main.py`
- LangGraph workflow wiring: `python/orchestrator/graph.py`
- Core agents: `python/agents/`
- Storage and service adapters: `python/services/`
- Frontend app: `fontend/vue-aapp/`
- Service dependencies: `docker-compose.yml`
- Python tests: `python/tests/`

The frontend directory is intentionally named `fontend/vue-aapp/` in the current tree. Commands and paths should use that spelling.

## Architecture At A Glance

```text
User / Vue UI / API client
        |
        v
FastAPI backend: python/api/main.py
        |
        v
LangGraph workflows: python/orchestrator/graph.py
        |
        +-- ingest: parse -> extract -> store_vectors -> store_graph
        +-- qa: answer
        +-- update: process -> retry failed changes -> done
        |
        v
Agents and services
        |
        +-- DocParserAgent: file parsing and chunking
        +-- KnowledgeExtractAgent: entity/relation extraction
        +-- QAAgent: query rewrite, vector retrieval, graph retrieval, answer generation
        +-- KnowledgeUpdateAgent: created/modified/deleted document handling
        +-- VectorStoreService: ChromaDB or PGVector adapter
        +-- KnowledgeGraphService: Neo4j adapter
        +-- MemoryService: SQLite-backed memory and conversation data
        +-- MongoDBSaver: LangGraph checkpoint persistence
```

## Core Runtime Flow

### 1. Document Ingest

Endpoint: `POST /api/ingest/upload`

Source: `python/api/main.py`

Flow:

1. The uploaded file is saved under `settings.upload_dir`.
2. The API gets the compiled `ingest` workflow.
3. It invokes LangGraph with a generated `request_id` and a `thread_id` based on the file name.
4. The workflow runs these nodes from `python/orchestrator/graph.py`:
   - `parse`: calls `DocParserAgent.parse_batch()`.
   - `extract`: calls `KnowledgeExtractAgent.extract()`.
   - `store_vectors`: calls `VectorStoreService.add_chunks()`.
   - `store_graph`: calls `KnowledgeGraphService.upsert_entity()` and `KnowledgeGraphService.add_relation()`.
5. The response reports chunk, entity, and relation counts.

Current parser support is defined in `DocParserAgent.SUPPORTED_EXTENSIONS`:

| Extension | Type |
| --- | --- |
| `.pdf` | PDF |
| `.png`, `.jpg`, `.jpeg` | image |
| `.csv`, `.xlsx`, `.xls` | table |
| `.txt` | text |
| `.md` | markdown |

Word files are not supported by the current parser implementation.

### 2. Question Answering

Endpoint: `POST /api/qa/ask`

Source: `python/api/main.py`, `python/agents/qa_agent.py`

Flow:

1. The API gets the compiled `qa` workflow.
2. It invokes the single `answer` node with `question`, optional `session_id`, optional `user_id`, and a generated `request_id`.
3. `QAAgent.answer()` performs:
   - intent classification with `QueryIntent`;
   - query rewriting into retrieval queries, entities, and keywords;
   - vector retrieval through `VectorStoreService.search()`;
   - graph retrieval by asking the LLM for Cypher and executing it through `KnowledgeGraphService.execute_cypher()`;
   - hybrid reranking with graph results weighted higher than vector results;
   - answer generation from retrieved contexts;
   - memory storage and profile update when `MemoryService` is configured.
4. The API returns answer text, confidence, intent, sources, and reasoning steps.

The repository also contains `python/services/graph_rag.py`, but the main `/api/qa/ask` endpoint currently uses `QAAgent` directly rather than that `GraphRAGPipeline`.

### 3. Incremental Update

Endpoint: `POST /api/admin/update`

Source: `python/api/main.py`, `python/agents/knowledge_update_agent.py`, `python/orchestrator/graph.py`

Flow:

1. The API converts `file_path` and `change_type` into a `DocumentChange`.
2. The `update` workflow runs `KnowledgeUpdateAgent.process_batch()`.
3. Failed update results are retried up to `MAX_UPDATE_RETRIES` in the LangGraph update graph.
4. The agent handles change types as follows:
   - `created`: parse the file, add chunks to vector store, extract and add graph entities/relations.
   - `modified`: delete existing vectors by `doc_id`, then reuse the create path.
   - `deleted`: delete vectors by `doc_id` and call `KnowledgeGraphService.delete_by_source()`.

The current modified-file strategy is delete-and-readd at document level. It is not true page-level or chunk-level delta parsing, even though the architecture is intended to demonstrate CDC-style updates.

## Important Source Files

| File | Role |
| --- | --- |
| `python/api/main.py` | FastAPI app, lifecycle setup, API routes, request/response models |
| `python/orchestrator/graph.py` | LangGraph workflow construction and `IdempotentNode` wrapper |
| `python/agents/doc_parser_agent.py` | File classification, parsing, OCR fallback, chunking |
| `python/agents/knowledge_extract_agent.py` | LLM-based entities, relations, and events extraction |
| `python/agents/qa_agent.py` | Hybrid RAG question answering and memory-aware response generation |
| `python/agents/knowledge_update_agent.py` | Document change detection and update handling |
| `python/services/vector_store.py` | ChromaDB/PGVector vector storage adapter |
| `python/services/knowledge_graph.py` | Neo4j graph storage and Cypher execution adapter |
| `python/services/memory_service.py` | SQLite memory, profiles, personalities, conversations, messages |
| `python/services/cdc_processor.py` | Normalized CDC event processing and text diff helpers |
| `fontend/vue-aapp/src/api/index.js` | Frontend Axios API wrapper |
| `fontend/vue-aapp/src/components/ConversationWorkbench.vue` | Chat and QA UI |
| `fontend/vue-aapp/src/components/KnowledgeBase.vue` | Upload and knowledge-base UI |

## Backend Setup

Run backend commands from `python/`. Several defaults are relative to the current working directory, including `.env`, `./uploads`, and `./memory.db`.

### 1. Create environment file

```powershell
cd python
Copy-Item .env.example .env
```

Set at least:

```env
OPENAI_API_KEY=your-key
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o
EMBEDDING_MODEL=text-embedding-3-small
```

Default service settings:

```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=password
CHROMA_HOST=localhost
CHROMA_PORT=8000
KAFKA_BOOTSTRAP_SERVERS=localhost:9092
MONGODB_URI=mongodb://localhost:27017
MONGODB_DATABASE=agenthub
```

### 2. Start dependency containers

From the repository root:

```powershell
docker compose up -d neo4j chromadb zookeeper kafka mongodb
```

Services exposed by `docker-compose.yml`:

| Service | Port(s) | Notes |
| --- | --- | --- |
| Neo4j | `7474`, `7687` | default user/password: `neo4j/password` |
| ChromaDB | `8000` | default vector backend |
| Zookeeper | `2181` | Kafka dependency |
| Kafka | `9092` | CDC/update event dependency |
| MongoDB | `27017` | LangGraph checkpoint persistence |
| API | `8080` | started only by full compose or manual backend run |

### 3. Install Python dependencies

From `python/`:

```powershell
python -m pip install -r requirements.txt
```

### 4. Start the API

From `python/`:

```powershell
python -m api.main
```

Equivalent explicit server command:

```powershell
uvicorn api.main:app --host 0.0.0.0 --port 8080 --reload
```

API docs are available at:

```text
http://localhost:8080/docs
```

## Frontend Setup

From `fontend/vue-aapp/`:

```powershell
npm install
npm run serve
```

The Vue development server runs on port `8081` and proxies `/api` to `http://localhost:8080` through `fontend/vue-aapp/vue.config.js`.

Build and lint commands:

```powershell
npm run build
npm run lint
```

Frontend auth is mock-only in `src/composables/useAuth.js`:

```text
username: admin
password: admin123
```

The backend does not enforce that mock frontend token.

## API Summary

### Health

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Basic service health check |

### Ingest

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/ingest/upload` | Upload and ingest one file |
| `POST` | `/api/ingest/batch` | Upload multiple files sequentially |
| `GET` | `/api/ingest/documents` | List files in the upload directory |
| `DELETE` | `/api/ingest/documents/{file_name}` | Delete an uploaded file from disk |

Example upload:

```powershell
curl.exe -X POST http://localhost:8080/api/ingest/upload -F "file=@sample.pdf"
```

### QA

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/qa/ask` | Ask a question using hybrid vector/graph retrieval |

Example:

```powershell
curl.exe -X POST http://localhost:8080/api/qa/ask `
  -H "Content-Type: application/json" `
  -d '{"question":"What does this document say about revenue?","session_id":"demo","user_id":"user-1"}'
```

### Admin

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/admin/stats` | Return vector-store and knowledge-graph stats |
| `POST` | `/api/admin/update` | Manually trigger created/modified/deleted update flow |

Example update:

```powershell
curl.exe -X POST http://localhost:8080/api/admin/update `
  -H "Content-Type: application/json" `
  -d '{"file_path":"./uploads/sample.pdf","change_type":"modified"}'
```

### Memory And Conversations

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/memory/profile/{user_id}` | Get user profile |
| `POST` | `/api/memory/profile` | Update user profile |
| `GET` | `/api/memory/personality/{user_id}` | Get personality settings |
| `POST` | `/api/memory/personality` | Update personality settings |
| `POST` | `/api/memory/retrieve` | Retrieve long-term memory events |
| `POST` | `/api/conversations` | Create conversation |
| `GET` | `/api/conversations` | List conversations |
| `POST` | `/api/conversations/search` | Search conversations |
| `GET` | `/api/conversations/{session_id}` | Get conversation detail |
| `POST` | `/api/conversations/{session_id}/messages` | Add message |
| `PUT` | `/api/conversations/{session_id}/title` | Update conversation title |
| `DELETE` | `/api/conversations/{session_id}` | Delete conversation |
| `DELETE` | `/api/conversations/{session_id}/messages/{message_id}` | Delete message |

## Testing

Run Python tests from `python/`:

```powershell
pytest tests/
```

Current test coverage focuses on update and CDC behavior:

| Test file | Coverage |
| --- | --- |
| `python/tests/test_cdc_processor.py` | Filesystem/Kafka event normalization, diff behavior, event history, stats |
| `python/tests/test_knowledge_update_agent.py` | Change detection, create/modify/delete handling, fake services, error capture, batch results |
| `python/tests/test_collaborative_gaps.py` | Strict `xfail` tests documenting missing collaboration features |
| `python/tests/fakes.py` | Fake parser/vector store/extractor/graph for update tests |
| `python/tests/conftest.py` | Shared pytest fixtures |

There are currently no dedicated tests for:

- FastAPI route behavior;
- LangGraph checkpoint serialization;
- parser OCR/PDF/Excel behavior;
- LLM extraction quality;
- QA Cypher generation safety;
- vector-store service integration;
- Neo4j service integration;
- frontend components.

## Configuration Notes

Configuration is loaded by `python/config/settings.py` through `pydantic-settings`.

Important defaults:

| Setting | Default | Notes |
| --- | --- | --- |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Also used for compatible providers |
| `OPENAI_MODEL` | `gpt-4o` | Used by agents through `ChatOpenAI` |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | Used by vector embeddings |
| `VECTOR_STORE_TYPE` | `chroma` | `pgvector` path exists but requires an external PostgreSQL/PGVector service |
| `UPLOAD_DIR` | `./uploads` | Relative to backend current working directory |
| `MEMORY_DB_PATH` | `./memory.db` | SQLite runtime state |
| `MONGODB_URI` | `mongodb://localhost:27017` | Required for normal API workflow initialization |

If `OPENAI_BASE_URL` contains `dashscope`, the vector service uses the DashScope-compatible embedding path. Otherwise it uses OpenAI-compatible embeddings directly.

## Known Caveats And Gaps

- The README originally described Word support, but the parser does not currently support `.doc` or `.docx`.
- Excel parsing imports `openpyxl`; verify dependency availability before relying on XLSX ingestion.
- The update agent's modified-file path deletes and re-adds all vectors for a document instead of performing precise chunk-level incremental updates.
- `VectorStoreService.delete_by_doc_id()` is implemented for ChromaDB; PGVector deletion by document id is not equivalent in the current code.
- `KnowledgeGraphService.delete_by_source()` depends on entities having a matching source value; ingest currently upserts entities without consistently passing source metadata.
- `QAAgent._graph_retrieve()` lets an LLM generate Cypher and then executes it; production use should add validation and read-only restrictions.
- MongoDB checkpointer creation is part of API startup; MongoDB must be reachable for normal startup.
- Vector store and Neo4j initialization failures are swallowed in lifespan setup, so later endpoint behavior may fail if services were unavailable.
- Docker full compose starts the API service too, but the sample localhost URLs are host-oriented; container-to-container deployments may need service-name URLs.
- The frontend retrieves memory in some UI flows but does not always attach `session_id` and `user_id` to QA requests, so backend QA memory may not match the selected frontend conversation.
- The frontend stats UI has fallbacks because backend stats shape and UI expectations are not fully aligned.
- Frontend authentication is mock-only and not enforced by backend routes.

## Interview-Relevant Design Points

Use these points when preparing Q&A cards or explaining the project in an interview:

1. The core design separates orchestration from agent behavior: LangGraph owns workflow order, while agents own domain actions.
2. The ingest pipeline stores both unstructured chunks and structured graph facts, enabling hybrid retrieval.
3. The QA pipeline combines semantic retrieval and graph retrieval, then reranks before answer generation.
4. `IdempotentNode` wraps workflow nodes with request-id deduplication, timeout, retry, and checkpoint-friendly state updates.
5. MongoDB checkpoints are intended to make long-running workflows recoverable by reusing the same `thread_id`.
6. The update flow demonstrates CDC concepts, but its current implementation is simpler than true fine-grained CDC.
7. Memory service adds personalization on top of RAG, but session/user propagation must be handled consistently by clients.
8. The project is suitable as an architecture and learning demo; production hardening would require auth, authorization, Cypher safety, observability, backups, integration tests, and stricter service failure handling.

## Quick Verification Checklist

From the repository root:

```powershell
docker compose up -d neo4j chromadb zookeeper kafka mongodb
```

From `python/`:

```powershell
python -m pip install -r requirements.txt
python -m api.main
pytest tests/
```

From `fontend/vue-aapp/`:

```powershell
npm install
npm run serve
npm run build
npm run lint
```
