# OpsLens — AI-Powered Incident Investigation Platform

OpsLens is an AI-powered backend incident investigation platform designed to help engineering and SRE teams investigate service disruptions, identify potential root causes, and recommend corrective actions using operational telemetry and engineering knowledge.

The project combines LLM-powered reasoning, Retrieval-Augmented Generation (RAG), historical metrics analysis, and bounded tool execution to produce structured, evidence-backed incident investigations.

**Project status:** Active development

---

## The Problem

When backend services experience incidents, engineers often need to investigate information scattered across application logs, monitoring systems, metrics, deployment history, and internal documentation.

This process can be time-consuming, particularly when engineers must manually correlate events, identify potential causes, and determine appropriate corrective actions.

OpsLens aims to streamline this process by bringing operational evidence and AI-assisted investigation into a single workflow.

## How It Works

The current investigation workflow combines:

1. **Incident ingestion:** Engineers submit incidents through the REST API.
2. **Background investigation:** The system processes submitted incidents asynchronously.
3. **Metrics investigation:** OpsLens queries Prometheus for operational metrics around the incident's occurrence time.
4. **Knowledge retrieval:** Relevant engineering documentation and historical knowledge are retrieved using RAG.
5. **Bounded agent execution:** An LLM-directed agent selects from approved investigation tools to gather relevant evidence.
6. **Investigation synthesis:** An LLM analyses the collected evidence and produces a structured investigation.
7. **Persistence:** The investigation results are stored alongside the incident.

The system also includes a rule-based fallback when AI investigation fails.

## Architecture

```mermaid
flowchart TD
    A[Engineer / API Client] --> B[FastAPI Backend]
    B --> C[Authentication]
    C --> D[Incident Management]
    D --> E[(PostgreSQL)]
    D --> F[Background Investigation]
    F --> G[Bounded Investigation Agent]
    G --> H[Prometheus Metrics Tool]
    G --> I[Knowledge Retrieval Tool]
    H --> J[Prometheus]
    I --> K[ChromaDB Vector Store]
    G --> L[LLM Investigation Service]
    L --> M[Structured Investigation Result]
    M --> E
```

## Technology Stack

| Area | Technologies |
|---|---|
| Backend | Python, FastAPI |
| Database | PostgreSQL, SQLAlchemy 2.0 |
| Validation | Pydantic |
| Authentication | JWT, password hashing |
| AI / LLM | OpenAI-compatible API, Groq |
| RAG | ChromaDB, embedding-based retrieval |
| AI agents | Custom bounded tool-using agent |
| Observability | Prometheus, OpenTelemetry |
| Background processing | FastAPI BackgroundTasks |
| Database migrations | Alembic |
| Testing | Pytest |

## Implemented Features

### 1. Incident Management API

- REST endpoints for creating, listing, and retrieving incidents.
- PostgreSQL-backed incident persistence.
- Incident severity and lifecycle status tracking.
- Incident occurrence timestamps for historical investigation.
- User-scoped incident access.

### 2. Authentication and Access Control

- User registration and login.
- Password hashing.
- JWT-based authentication.
- User-specific incident access controls.

### 3. AI-Powered Investigation

- LLM integration through an OpenAI-compatible API.
- Structured JSON investigation responses.
- Root-cause assessments and confidence scores.
- Evidence, observations, hypotheses, and recommendations.
- Identification of missing information and investigation limitations.
- Rule-based fallback when AI investigation fails.

### 4. Retrieval-Augmented Generation

- Embedding-based knowledge retrieval.
- ChromaDB vector storage.
- Retrieval of relevant engineering documentation.
- Source references in investigation results.

### 5. Bounded Investigation Agent

A custom tool-using agent allows an LLM to select approved investigation capabilities based on incident context.

Available tools include:

- **Metrics inspection:** Query historical Prometheus metrics.
- **Knowledge search:** Retrieve relevant engineering documentation.

Agent guardrails include:

- Approved tool allowlisting.
- Pydantic input validation.
- Maximum tool-call limits.
- Duplicate tool-call prevention.
- Structured evidence collection.

### 6. Historical Metrics Investigation

OpsLens integrates with Prometheus to investigate operational metrics around an incident's occurrence timestamp.

Currently supported metrics include:

- Request rate.
- P95 request latency.
- HTTP 5xx error rate.
- Database connection usage.

Historical range queries allow the investigation workflow to examine metric behaviour before, during, and after an incident.

### 7. Automated Testing

The project includes automated tests covering:

- API endpoints.
- Authentication.
- Database repositories.
- Incident investigation.
- Knowledge retrieval.
- LLM investigation.
- Investigation tools and agent behaviour.

A separate PostgreSQL test database is used for database-related tests.

## Getting Started

### Prerequisites

- Python 3.13+
- Docker
- Docker Compose
- Git

### 1. Clone the repository

```bash
git clone https://github.com/franklinetush1/OpsLens-Project
cd OpsLens
```


### 2. Configure environment variables

Create a local `.env` file using `.env.example` as a template.

Configure the following variables:

```dotenv
DATABASE_URL=
TEST_DATABASE_URL=
JWT_SECRET_KEY=

LLM_PROVIDER=groq
LLM_API_KEY=
LLM_MODEL=openai/gpt-oss-120b
LLM_BASE_URL=https://api.groq.com/openai/v1
```

Use valid local database credentials and your own LLM API credentials.

Never commit `.env` or expose API keys in the repository.

### 3. Start the infrastructure

Use the repository's Docker Compose configuration to start the required services:

```bash
docker compose up -d
```

### 4. Apply database migrations

```bash
alembic upgrade head
```

### 5. Start the API

If running the application directly:

```bash
uvicorn app.main:app --reload
```

### 6. Access the API documentation

Open:

```text
http://localhost:8000/docs
```

The Swagger interface provides access to the available API endpoints.

*Note: The setup instructions assume the Docker Compose configuration and environment variables have been populated for the local environment.*

## Running Tests

Run the automated test suite:

```bash
pytest -q
```

Ensure the PostgreSQL test database is configured and accessible before running database integration tests.

## Current Development Roadmap

The long-term goal is to extend OpsLens from AI-assisted investigation into a controlled incident-response workflow.

| Capability | Status |
|---|---|
| Incident management API | Implemented |
| Authentication and access control | Implemented |
| PostgreSQL persistence and migrations | Implemented |
| LLM-powered investigation | Implemented |
| RAG-based knowledge retrieval | Implemented |
| Bounded investigation agent | Implemented |
| Historical Prometheus metrics analysis | Implemented |
| Grafana alert webhook integration | In progress |
| Alert correlation and lifecycle handling | Planned |
| Evidence-backed remediation proposals | Planned |
| Human-approved remediation | Planned |
| Automated recovery verification | Planned |

## Design Principles

OpsLens is being developed around several engineering principles:

- **Evidence over assumptions:** Investigation conclusions should be grounded in operational data and retrieved knowledge.
- **Bounded autonomy:** AI agents should only access explicitly approved tools and capabilities.
- **Human oversight:** Consequential operational changes should require human approval.
- **Traceability:** Investigation findings should reference the evidence supporting them.
- **Graceful degradation:** Rule-based investigation provides a fallback when AI services are unavailable.

## Future Vision

The long-term objective is to build an incident-response platform supporting the complete operational lifecycle:

**Detection → Investigation → Diagnosis → Remediation → Recovery Verification**

Future integrations will allow OpsLens to receive monitoring alerts, correlate operational evidence, propose corrective actions, execute approved remediation, and verify service recovery.

OpsLens is intended to complement existing observability platforms by providing an AI-powered investigation and response layer rather than replacing monitoring infrastructure.

---

**Author:** Frankline Mburugu  
**Project:** Personal AI Engineering / Backend Engineering Portfolio Project  
**Status:** Active development