# ContextFlow

An intelligent knowledge assistant that lets users upload and manage documents, ask questions in natural language, keep full chat history, and receive accurate, context-aware answers with verifiable source citations. Makes searching, understanding, and retrieving information from large collections of documents faster and easier.

> **Project Status:** Structure & roadmap complete — building step by step from a clean, moderate-level foundation toward a scalable, production-grade RAG platform.

---

## Features

### Current / v1 Scope (Building Now)
- **Authentication & Multi-Tenant Isolation** — User signup/login with hashed passwords and JWT tokens. Every user's documents, embeddings, vector searches, and chat history are strictly isolated by `user_id` (you only see and search your own data).
- **Document Upload & Management** — Upload, list, inspect, and delete documents in any format (PDF, DOCX, TXT, MD, CSV, JSON, HTML, and more), up to **20 MB** per file.
- **Smart Find (Semantic Search)** — Search across all uploaded documents by *meaning*, not just exact keywords, powered by `pgvector` similarity search.
- **Grounded Q&A with Source Citations** — Ask natural-language questions and get answers backed by exact source references (document name, page, and chunk).
- **User Chat History** — Save conversations and follow-up messages so users can revisit past chats and continue asking context-aware questions.
- **Configurable & Modular Pipeline** — Easily swap chunk sizes, `TOP_K`, embedding models, and LLM providers via `.env`.
- **Clean REST API + Health Check** — Interactive Swagger docs (`/docs`) and database health monitoring (`/health`).

### Future Scope (Next-Level RAG Features)
Once the core v1 is solid, here are the advanced features planned to take ContextFlow to a top-tier level:

- **Hybrid Search + Cross-Encoder Reranking** — Combine semantic vector search (`pgvector`) with keyword search (BM25 / Postgres full-text search) using Reciprocal Rank Fusion (RRF), then rerank top candidates for sharp precision.
- **Query Rewriting & HyDE** — Automatically rewrite vague follow-up questions and generate hypothetical answers to retrieve far better context.
- **Agentic / Multi-Step RAG** — Break complex questions into sub-questions, retrieve from multiple documents, synthesize across sources, and reason step by step.
- **Self-Correcting RAG & Hallucination Guardrails** — Verify whether retrieved chunks actually support the generated answer; re-query or clearly abstain when evidence is weak.
- **Multimodal RAG (Tables, Charts, Images & Audio)** — Parse complex PDFs with layout awareness, extract tables cleanly, understand diagrams/images via vision models, and transcribe audio/video meetings.
- **GraphRAG (Knowledge Graph Memory)** — Extract entities and relationships across documents so ContextFlow can answer big-picture questions (*"How does Project A relate to Decision B?"*).
- **Exact Passage Highlighting & Inline Citations** — Clickable citations linked straight to the exact highlighted sentence/page inside the source document.
- **Real-Time Streaming & Semantic Caching** — Token-by-token streaming responses plus semantic cache so repeated/similar questions answer instantly and cheaply.
- **Live Data Connectors & Auto-Sync** — Sync knowledge automatically from Google Drive, Notion, Confluence, Slack, GitHub, and web URLs with incremental re-indexing.
- **Async Background Ingestion** — Process huge files and bulk uploads asynchronously using a worker queue (Redis + Celery/ARQ) with live ingestion status updates.
- **Automated RAG Evaluation Dashboard** — Continuously score retrieval recall, faithfulness, answer relevance, latency, and token cost (RAGAS-style eval suite).
- **Team Workspaces & Role-Based Permissions (RBAC)** — Upgrade from per-user isolation to shared team workspaces with admin/editor/viewer roles and document-level sharing.

---

## What Makes ContextFlow Stand Out

1. **Verifiable, Honest Answers** — Every answer is tied to real retrieved passages with confidence signals. When the answer isn't in your documents, ContextFlow says so instead of hallucinating.
2. **One Database Simplicity (`PostgreSQL + pgvector`)** — Stores relational data (users, documents, chat history), full-text indexes, and vector embeddings together in one ACID-compliant database — fewer moving parts, easier scaling, and zero sync headaches.
3. **Retrieval "X-Ray" / Explainability Mode** *(planned)* — Inspect the exact chunks retrieved, similarity scores, and prompt context used for any answer so you can actually debug and trust your AI.
4. **Provider-Agnostic & Privacy-First** — Run 100% locally with **Docker + Ollama** for sensitive documents, or plug in cloud providers like OpenAI or Gemini by changing `.env` — no vendor lock-in.
5. **Built to Learn, Built to Scale** — Clean, readable architecture where every RAG concept lives in its own focused file, making it easy to understand now and straightforward to upgrade into a distributed system later.

---

## Tech Stack

| Layer | Technology | Purpose |
| --- | --- | --- |
| **Language** | Python 3.15 | Core backend and RAG pipeline |
| **API Framework** | FastAPI + Uvicorn | Fast, typed REST API with automatic docs (`/docs`) |
| **Vector Database** | PostgreSQL + `pgvector` | Stores documents, chunks, chat history, and embeddings together |
| **Containerization** | **Docker & Docker Compose** | Containerizes the API and orchestrates PostgreSQL + `pgvector` (and future workers/Redis) consistently across any machine |
| **Auth & Security** | JWT (`pyjwt`) + password hashing (`pwdlib[argon2]`) | Secure login and strict per-user (`user_id`) multi-tenant data isolation |
| **ORM & Migrations** | SQLAlchemy + Alembic | Database models and repeatable schema migrations |
| **Config & Validation** | Pydantic / Pydantic Settings | Request/response schemas and `.env` configuration |
| **Document Parsing** | `pypdf`, `python-docx`, extensible parsers *(planned)* | Extracts text and metadata from any document format (up to 20 MB per file) |
| **Embeddings & LLM** | Pluggable *(OpenAI / Gemini / Ollama)* | Generates vector embeddings and grounded answers |
| **Testing** | `pytest` + `httpx` | Unit and API integration tests |

---

## How It Works

ContextFlow has **two main flows**, managed by `ingestion.py` and `rag.py`:

### 1. Ingestion Flow (Saving Documents)
Runs when a user uploads a file.

```text
POST /documents/upload  (app/api/routes/documents.py)
  └── ingestion.py      (coordinates the upload pipeline)
        ├── parser.py      → extracts plain text + metadata (e.g., page numbers)
        ├── chunker.py     → splits text into smaller overlapping chunks
        ├── embeddings.py  → converts each chunk into a vector (numbers)
        └── db/models.py   → saves Document + DocumentChunks + vectors scoped to user_id
```

### 2. Query / RAG Flow (Answering Questions + Chat History)
Runs when a user asks a question.

```text
POST /chat              (app/api/routes/chat.py)
  └── rag.py            (coordinates the question-answering pipeline)
        ├── embeddings.py  → converts the question into a vector
        ├── retriever.py   → searches pgvector filtered strictly by user_id (top-K closest)
        ├── rag_prompt.py  → combines question + chat history + retrieved context
        └── llm.py         → sends prompt to the LLM and gets the answer
  └── saves message to chat history & returns answer + source citations
```

> `embeddings.py` is shared by both flows so questions and documents live in the same vector space.

---

## Project Structure

```text
ContextFlow/
├── app/
│   ├── main.py                  # FastAPI entrypoint (registers routers & lifespan)
│   ├── core/
│   │   ├── config.py            # Environment settings (DB URL, JWT secret, API keys, defaults)
│   │   ├── logging.py           # Logging setup
│   │   └── security.py          # Password hashing & JWT create/verify helpers
│   ├── db/
│   │   ├── base.py              # SQLAlchemy declarative Base
│   │   ├── session.py           # Postgres engine & DB session dependency
│   │   └── models.py            # User, Document, DocumentChunk (pgvector) & Chat History tables
│   ├── schemas/
│   │   ├── auth.py              # API JSON shapes for signup, login & tokens
│   │   ├── document.py          # API JSON shapes for document endpoints
│   │   └── chat.py              # API JSON shapes for chat requests, history & citations
│   ├── api/
│   │   ├── dependencies.py      # Shared dependencies (get_current_user from JWT)
│   │   └── routes/
│   │       ├── health.py        # GET /health (API + database check)
│   │       ├── auth.py          # Register, login & /me endpoints
│   │       ├── documents.py     # Upload, list, get, delete user's documents
│   │       └── chat.py          # Ask questions, view chat history & receive citations
│   ├── services/
│   │   ├── parser.py            # Extract text from PDF, TXT, MD, DOCX
│   │   ├── chunker.py           # Split text into overlapping chunks
│   │   ├── embeddings.py        # Convert text into vector embeddings
│   │   ├── ingestion.py         # Manager: parse → chunk → embed → store
│   │   ├── retriever.py         # pgvector similarity search (+ metadata filters)
│   │   ├── llm.py               # Calls the configured LLM provider
│   │   └── rag.py               # Manager: embed → retrieve → prompt → LLM → cite
│   └── prompts/
│       └── rag_prompt.py        # System & user prompt templates for grounded answers
├── migrations/versions/         # Alembic database migrations
├── data/uploads/                # Local storage for uploaded files (gitignored)
├── scripts/
│   └── init_db.sql              # Enables pgvector (CREATE EXTENSION vector)
├── tests/
│   ├── conftest.py              # Shared pytest fixtures
│   ├── test_health.py           # Tests /health endpoint
│   ├── test_chunker.py          # Unit tests for chunking logic
│   └── test_rag.py              # Integration tests for RAG flow
├── .env.example                 # Template for environment variables
├── .gitignore                   # Ignores venv, .env, caches, and uploaded files
├── alembic.ini                  # Alembic configuration
├── docker-compose.yml           # Local PostgreSQL + pgvector container (and future services)
├── requirements.txt             # Python dependencies (added step by step)
└── README.md
```

---

## Step-by-Step Build Roadmap

1. **Setup & Docker** — Virtual environment, `docker-compose.yml` (Postgres + `pgvector`), `config.py`, `main.py`, and `GET /health`.
2. **Database Models** — Build `base.py`, `session.py`, `models.py` (`User`, `Document`, `DocumentChunk` with `Vector` column, plus `Conversation`/`Message` tables for chat history), and Alembic migrations.
3. **Auth & Multi-Tenancy** — Build `security.py`, `schemas/auth.py`, `api/dependencies.py` (`get_current_user`), and `/auth` routes (register, login, `/me`).
4. **Parsing & Chunking** — Build `parser.py` and `chunker.py` with unit tests in `test_chunker.py`.
5. **Embeddings & Ingestion** — Connect an embedding provider in `embeddings.py`, wire up `ingestion.py`, and build user-scoped `/documents` endpoints (20 MB limit).
6. **Retrieval, RAG Chat & History** — Build `retriever.py` (always filtered by `user_id`), `rag_prompt.py`, `llm.py`, `rag.py`, and `/chat` endpoints with source citations and saved chat history.
7. **Scale & Next-Level Upgrades** — Containerize the FastAPI app with a `Dockerfile`, then roll out hybrid search, reranking, streaming, query rewriting, multimodal parsing, GraphRAG, async workers, connectors, team RBAC, and automated evals.

---

## Planned Environment Setup

Copy `.env.example` to `.env` and fill in your values as we build each step:

```bash
cp .env.example .env
```

Key settings include:
- `DATABASE_URL` — PostgreSQL connection string
- `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES` — auth token settings
- `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, `EMBEDDING_DIMENSION`
- `LLM_PROVIDER`, `LLM_MODEL`, and your provider API key
- `CHUNK_SIZE`, `CHUNK_OVERLAP`, `TOP_K`
- `UPLOAD_DIR` and `MAX_UPLOAD_SIZE_MB` (default: `20`)
