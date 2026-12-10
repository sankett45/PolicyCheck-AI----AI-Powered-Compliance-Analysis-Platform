# PolicyCheck AI

An AI compliance and audit assistant that combines document retrieval, LangGraph multi-agent orchestration, deterministic confidence scoring, human-in-the-loop review, and evidence-backed audit reports.

**Live demo:** [(https://policycheck-ai-woad.vercel.app/)](https://policycheck-ai-woad.vercel.app/)
**API docs:** [https://policycheck-ai-ai-powered-compliance.onrender.com/docs](https://policycheck-ai-ai-powered-compliance.onrender.com/docs)

> The app runs on free-tier hosting. If nobody has used it recently, the backend sleeps, so the first request can take around a minute to wake up.

---

## Screenshots

### Dashboard
![PolicyCheck AI dashboard](docs/images/dashboard.png)

### Documents & Evidence
![PolicyCheck AI documents page](docs/images/documents.png)

---

## Overview

PolicyCheck AI automates compliance gap analysis. Users upload company policies and regulatory standards, which are parsed, chunked, embedded, and indexed. They then ask a compliance question, and a LangGraph workflow plans the audit, retrieves evidence, identifies control gaps, scores risk, recommends remediation, and produces a downloadable report.

Low-confidence or high-risk audits pause for a human reviewer, so compliance professionals stay the final decision makers.

---

## Problem

Traditional compliance audits are manual, slow, and error-prone. Analysts search through policies, compare controls against regulations, collect evidence, rate risk, write recommendations, and compile reports by hand. The process lacks traceability and version control.

## Solution

PolicyCheck AI runs a structured agent pipeline instead of a free-form chatbot:

- **Structured planning:** a planner agent interprets the question and scopes the audit.
- **RAG-backed ingestion:** documents are chunked, embedded, and stored with version metadata.
- **Deterministic scoring:** retrieval confidence and risk scores are computed with fixed formulas, not left to the LLM.
- **Specialized agents:** separate compliance, risk, and recommendation agents, each with validated structured output.
- **Evidence traceability:** every finding cites retrieved chunks, and fabricated citations are rejected.
- **Human-in-the-loop:** the graph interrupts when confidence is low or risk is critical.
- **Persistent reports:** versioned reports are stored in PostgreSQL and downloadable as Markdown.

The React frontend talks only to the FastAPI backend, so API keys, the database, and the LLM provider are never exposed to the browser.

---

## Key Features

- **Document ingestion** for TXT, PDF, and DOCX files.
- **Document versioning** with a Postgres metadata registry.
- **Version-aware retrieval** that searches only the latest uploaded version of each document.
- **Vector search with pgvector** (cosine similarity) running inside Neon PostgreSQL.
- **Deterministic confidence engine** that scores evidence by similarity, source coverage, diversity, and metadata completeness.
- **LangGraph orchestration** with Postgres-backed checkpoints, so state survives restarts.
- **Human-in-the-loop review** with approve, reject, or request-more-evidence actions.
- **Report persistence** with report versioning and evidence citations.
- **Markdown export** through a download endpoint.
- **React dashboard** with health indicator, audit workspace, review panel, and report viewer.

---

## System Architecture

```mermaid
flowchart TD

    User[User]
    Frontend[React Frontend - Vercel]
    API[FastAPI API - Render]

    PG[(Neon PostgreSQL + pgvector)]
    GROQ[Groq LLM]

    LG[LangGraph]
    INGEST[Document Ingestion]
    EMB[Embeddings - fastembed]
    RETRIEVE[Retrieval Service]
    CONF[Confidence Engine]
    HITL[Human Review]
    REPORT[Report Generator]

    User --> Frontend
    Frontend --> API

    API --> INGEST
    INGEST --> EMB
    INGEST --> PG

    API --> LG
    LG --> RETRIEVE
    RETRIEVE --> EMB
    RETRIEVE --> PG

    LG --> GROQ
    RETRIEVE --> CONF
    LG --> HITL
    LG --> REPORT

    REPORT --> PG
    LG -. checkpoints .-> PG
```

---

## End-to-End Workflow

```mermaid
flowchart TD

    A[Upload Documents]
    B[Parse and Chunk]
    C[Generate Embeddings]
    D[Store Metadata in PostgreSQL]
    E[Store Vectors in pgvector]
    F[Submit Audit Question]
    G[Planner]
    H[Retriever]
    I[Compliance Agent]
    J[Risk Agent]
    K[Recommendation Agent]
    L[Confidence Gate]
    M{Human Review Required?}
    N[Human Review]
    O[Report Generator]
    P[Persist Report]
    Q[Final Report]

    A --> B
    B --> C
    C --> D
    C --> E
    F --> G
    G --> H
    H --> I
    I --> J
    J --> K
    K --> L
    L --> M
    M -->|No| O
    M -->|Yes| N
    N -->|Approve| O
    N -->|Reject| Q
    N -->|More Evidence| Q
    O --> P
    P --> Q
```

---

## LangGraph Workflow

The orchestrator runs these nodes in order:

1. **Planner:** interprets the question and extracts audit type, subject, regulation, and intent.
2. **Retriever:** fetches matching company policy chunks and regulation chunks.
3. **Compliance:** compares policy evidence against regulation evidence and produces findings with validated citations.
4. **Risk:** the LLM proposes severity, likelihood, and impact (1 to 5). The application computes the final score (severity x likelihood x impact, max 125) and risk level.
5. **Recommendation:** proposes remediation steps. Priority is mapped deterministically from the risk level.
6. **Confidence Gate:** sets `review_required` when retrieval confidence or compliance confidence is below threshold, evidence is insufficient, overall risk is critical, or findings contain conflicts.
7. **Human Review:** the graph is interrupted before this node and resumes after a reviewer decision.
8. **Report:** generates an executive summary and writes the versioned report to PostgreSQL.

---

## Retrieval Architecture

- **PostgreSQL** stores document metadata (filename, version, type, chunk count, status).
- **pgvector** stores chunk embeddings in a `document_chunks` table and runs cosine-similarity search with metadata filters.
- **fastembed** (ONNX runtime) generates embeddings with `BAAI/bge-small-en-v1.5` (384 dimensions) without needing PyTorch.

Retrieval flow:

1. The user asks a question.
2. The system looks up the latest uploaded version of each document in PostgreSQL.
3. pgvector returns the nearest chunks, restricted to those document IDs.
4. Chunks become evidence objects and are reranked to the top results.
5. The confidence engine scores evidence reliability.

---

## Human-in-the-Loop Workflow

If the confidence gate sets `review_required`, execution pauses:

1. The graph state is checkpointed to PostgreSQL.
2. A review request appears on the Reviews page.
3. The reviewer inspects findings, risk scores, and recommendations.
4. The reviewer chooses **Approve**, **Reject**, or **Request more evidence**.
5. The decision, comment, and timestamp are stored in PostgreSQL, and approved audits continue to report generation.

---

## Tech Stack

| Layer | Technology |
|---|---|
| **Frontend** | React 19, Vite, React Router |
| **Backend** | FastAPI, Uvicorn |
| **Orchestration** | LangGraph, LangChain |
| **LLM** | Groq (via `langchain-groq`) |
| **Database** | Neon PostgreSQL, SQLAlchemy |
| **Vector search** | pgvector (in Neon PostgreSQL) |
| **Embeddings** | fastembed, `BAAI/bge-small-en-v1.5` |
| **Parsing** | PyMuPDF, python-docx |
| **Validation** | Pydantic v2 |
| **Styling** | Vanilla CSS (dark theme with gold accent) |
| **Hosting** | Vercel (frontend), Render (backend), Neon (database) |

---

## Project Structure

```
PolicyCheck-AI/
├── backend/
│   ├── app/
│   │   ├── agents/       # Planner, compliance, risk, recommendation, report agents
│   │   ├── api/          # FastAPI routers (health, upload, search, audit, review, reports)
│   │   ├── database/     # SQLAlchemy engine and schema models
│   │   ├── graph/        # LangGraph state, nodes, and workflow
│   │   ├── models/       # Pydantic schemas and scoring logic
│   │   ├── prompts/      # System prompts for each agent
│   │   ├── services/     # Ingestion, embeddings, vector store, retrieval, confidence, reports
│   │   ├── utils/        # Logger
│   │   ├── config.py     # Environment-based settings
│   │   └── main.py       # FastAPI app entry point
│   ├── tests/            # pytest suites
│   ├── .env.example      # Backend environment template
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── components/   # audit, dashboard, documents, layout, reports, review
│   │   ├── pages/        # Dashboard, Documents, Audits, Reviews, Reports
│   │   ├── services/     # API client modules
│   │   ├── App.jsx
│   │   ├── index.css
│   │   └── main.jsx
│   ├── .env.example      # Frontend environment template
│   ├── vercel.json       # SPA rewrite rules for Vercel
│   ├── package.json
│   └── vite.config.js
│
├── docs/images/          # README screenshots
├── test_policy.txt       # Sample policy for testing
└── README.md
```

---

## Prerequisites

- Python 3.11+
- Node.js 18+ and npm
- A free [Neon](https://neon.tech) PostgreSQL database
- A free [Groq](https://console.groq.com) API key

Docker is not required.

---

## Environment Variables

### Backend (`backend/.env`)

Copy `backend/.env.example` to `backend/.env` and fill in your values:

```env
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
DATABASE_URL=postgresql://user:password@host/neondb?sslmode=require
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
UPLOAD_DIR=data/uploads
REPORT_DIR=reports
CORS_ORIGINS=*
```

| Variable | Description |
|---|---|
| `GROQ_API_KEY` | Your Groq API key |
| `GROQ_MODEL` | A Groq chat model ID (check the Groq console for currently available models) |
| `DATABASE_URL` | Neon connection string. Use the direct (non-pooled) connection |
| `EMBEDDING_MODEL` | fastembed model name |
| `CORS_ORIGINS` | Comma-separated allowed origins. Use your frontend URL in production |

The `.env` file is ignored by git. Never commit real keys.

### Frontend (`frontend/.env`)

```env
VITE_API_BASE_URL=http://localhost:8000
```

---

## Local Setup

### Backend

```bash
cd backend
python -m venv venv
```

Activate the virtual environment:

```powershell
# PowerShell
.\venv\Scripts\Activate.ps1
```

```bash
# macOS / Linux
source venv/bin/activate
```

Install and run:

```bash
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

On startup the app creates its database tables, enables the `vector` extension on first use, and sets up the LangGraph checkpoint tables. The embedding model is downloaded the first time it is needed.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). The navbar badge turns green when the `/health` check succeeds.

---

## Deployment (free tier)

| Part | Service |
|---|---|
| Database and vectors | Neon PostgreSQL (with pgvector) |
| Backend | Render (free web service) |
| Frontend | Vercel (Hobby) |
| LLM | Groq free tier |

Free-tier limits change, so check each provider's current pricing page.

### Backend on Render

- **Root Directory:** `backend`
- **Build Command:**
  ```
  pip install -r requirements.txt && python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='model_cache')"
  ```
- **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Health Check Path:** `/`
- **Environment variables:** `PYTHON_VERSION=3.11.9`, `GROQ_API_KEY`, `GROQ_MODEL`, `DATABASE_URL`, `EMBEDDING_MODEL`, `CORS_ORIGINS`

### Frontend on Vercel

- **Root Directory:** `frontend` (Vite preset)
- **Environment variable:** `VITE_API_BASE_URL` set to your Render URL, with no trailing slash
- After the first deploy, set `CORS_ORIGINS` on Render to your exact Vercel URL.

`VITE_API_BASE_URL` is read at build time, so redeploy the frontend after changing it.

### Free-tier notes

- The Render free service sleeps after a period of inactivity, so the first request can take about a minute.
- Render's disk is ephemeral. Uploaded raw files do not survive a restart, but chunks and embeddings live in Neon and reports live in PostgreSQL, so the app keeps working.
- Neon's free compute pauses when idle and wakes on the next query.

---

## API Endpoints

| Tag | Method | Endpoint | Description |
|---|---|---|---|
| Health | GET | `/health` | Connectivity status for the LLM config, PostgreSQL, the vector store, and embeddings |
| Document Ingestion | POST | `/upload` | Parse, chunk, embed, and index a policy or regulation document |
| Document Ingestion | GET | `/documents` | List document metadata and versions |
| Document Ingestion | DELETE | `/documents/{document_id}` | Delete a document, its chunks, and its metadata |
| RAG Retrieval | POST | `/search` | Semantic search over indexed chunks |
| RAG Retrieval | POST | `/retrieve` | Version-filtered policy and regulation evidence with confidence |
| Audit Workflow | POST | `/audit` | Run the multi-agent compliance audit |
| Human Review | GET | `/review/{review_id}` | Fetch a pending review request |
| Human Review | POST | `/review/{review_id}/decision` | Submit approve, reject, or request-more-evidence |
| Reports | GET | `/reports/{report_id}` | Fetch a report |
| Reports | GET | `/reports/{report_id}/evidence` | List evidence references for a report |
| Reports | GET | `/reports/{report_id}/download` | Download the report as Markdown |

Interactive docs are available at `/docs` on the running backend.

---

## Example Workflow

1. **Ingestion:** upload `test_policy.txt` as a `company_policy`, and a regulation text file as a `regulation`.
2. **Indexing:** the files are chunked, embedded, and stored in Neon with document metadata.
3. **Audit:** ask, for example, *"Does our access control policy require MFA for administrators?"*
4. **Planning and retrieval:** the planner scopes the audit and the retriever fetches matching policy and regulation chunks.
5. **Evaluation:** gaps are identified, risk is scored, and remediation steps are generated.
6. **Confidence check:** high confidence goes straight to the report. Low confidence creates a review request.
7. **Review:** the reviewer approves, and the graph resumes to write the final report.
8. **Report:** open the report to see findings, risk, recommendations, and evidence, then download it as Markdown.

---

## Testing

```bash
cd backend
pytest tests/
```

The tests mock the LLM and vector services, so they run without external accounts.

```bash
cd frontend
npm run build
```

---

## Error Handling

- **Groq rate limits (HTTP 429):** the API returns an error and the UI shows a banner instead of crashing.
- **Dependency failures:** if PostgreSQL or the vector store is unreachable, `/health` reports it and the UI shows the API as unavailable.
- **Missing resources:** unknown review or report IDs return 404 responses, which the frontend shows as warning cards.

---

## Security Considerations

- API keys and the database URL live only in server-side environment variables.
- The frontend never talks to the database or LLM directly.
- CORS origins are configurable through `CORS_ORIGINS`.
- Retrieved document text is treated as untrusted. Agent prompts instruct the model to ignore instructions embedded in evidence, and cited evidence is checked against the retrieved chunks.
- Mock data used during UI testing is gated behind `import.meta.env.DEV`.

---

## Future Improvements

- Role-based access control and multi-tenant document isolation
- Audit history page for browsing past reports
- Stronger rerankers for denser retrieval relevance
- Prompt-injection screening of uploaded documents
- Streaming graph progress to the UI over WebSockets

---

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
