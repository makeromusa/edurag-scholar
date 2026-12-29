# EduRAG Scholar

[Asman Makero Musa | Second Year BSc. Computer Science Undergraduate • Low-Level Systems, Relational Databases & Applied AI](https://www.makeromusa.me/)

EduRAG Scholar is a course-aware study platform built around University of Nairobi Computer Science materials. Students can organize notes and assessments by unit, ask questions with source references, and use focused tools for practice and revision.

- **Live platform:** [www.edurag.tech](https://www.edurag.tech)
- **Frontend:** Next.js 14, React 18, TypeScript
- **Backend:** Python 3.11+, FastAPI

## What it does

- Organizes uploaded lecture materials, syllabi, and past assessments by course unit.
- Extracts content from PDF, PowerPoint, and Word documents, with vision-based OCR fallback for scanned pages.
- Retrieves unit-relevant material from Supabase pgvector and can include Tavily search when web search is enabled.
- Presents source and slide references with AI-assisted explanations; generated responses should be checked against the original course materials.
- Provides study chat, lecture explanations and audio, assignment and revision support, practice-paper generation, exam answer feedback, past-paper analysis, and SM-2 flashcards.
- Provides a scheduled study briefing and authenticated administration tools for course units, users, and service configuration.
- Stores authentication and protected course material with Supabase; chat, exam, and flashcard records are persisted through MongoDB Atlas.

Practice-paper structure is informed by the selected unit and available assessment examples; generated papers are not promised to match one fixed mark total or format.

## Technology stack

| Area | Technologies |
|---|---|
| Web application | Next.js 14, React 18, TypeScript, Tailwind CSS, Bootstrap |
| API and services | Python, FastAPI, Pydantic, OpenAI SDK, SlowAPI |
| Document processing and jobs | PyMuPDF, python-pptx, python-docx, Gemini vision OCR, APScheduler, SendGrid, ReportLab |
| Retrieval and data | PostgreSQL, Supabase pgvector, Supabase Auth and Storage, MongoDB Atlas |
| Models and search | Azure OpenAI, Google Gemini (`gemini-3.5-flash` with `gemini-flash-latest` fallback; `gemini-embedding-2` / `gemini-embedding-001` embeddings), optional xAI Grok, Tavily Search |
| Study output and monitoring | React Markdown, KaTeX, Mermaid, edge-tts, optional Sentry |
| Hosting and delivery | Vercel, Azure App Service, GitHub Actions |

## Architecture

```mermaid
flowchart LR
    WEB["Next.js application"] --> API["FastAPI API"]
    API --> AUTH["Supabase Auth"]
    API --> RETRIEVAL["Unit-scoped retrieval"]
    RETRIEVAL --> VECTOR["Supabase PostgreSQL + pgvector"]
    API --> FILES["Supabase Storage"]
    API --> RECORDS["MongoDB Atlas"]
    API --> MODELS["Azure OpenAI / Gemini / optional xAI"]
    API --> SEARCH["Tavily, when enabled"]
    API --> OCR["Document extraction and vision OCR"]
```

The application has seven pre-indexed UoN course units. Students can also request additional units:

| Unit | Course |
|---|---|
| SMA 2114 | Differential and Integral Calculus |
| SCS 3201 | Systems Analysis and Design |
| SCS 3203 | Computer Architecture |
| SCS 3205 | Knowledge-Based Systems and Programming |
| SCS 3207 | Operating Systems |
| SCS 3209 | Software Engineering |
| CSC 3211 | Computer Networks |

## Run locally

### Requirements

- Node.js 20 or later
- Python 3.11 or later
- Supabase project with Auth, Storage, PostgreSQL, and pgvector
- MongoDB Atlas database
- API credentials for the model and search providers you plan to use

### Frontend

```powershell
cd frontend
npm install
```

Create `frontend/.env.local`:

```env
NEXT_PUBLIC_SUPABASE_URL=https://your-project.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=your-supabase-anon-key
NEXT_PUBLIC_API_URL=http://localhost:8000
```

Start the development server:

```powershell
npm run dev
```

### Backend

```powershell
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Create `backend/.env` and configure the services you use:

```env
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-supabase-anon-key
SUPABASE_SERVICE_ROLE_KEY=your-service-role-key
MONGODB_URI=your-mongodb-connection-string
AZURE_OPENAI_API_KEY=your-azure-openai-key
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
GEMINI_API_KEY=your-gemini-key
GEMINI_MODEL=gemini-3.5-flash
TAVILY_API_KEY=your-tavily-key
XAI_API_KEY=optional-xai-key
```

Never commit real credentials. Provider keys that are not configured are unavailable to the application.

Run FastAPI:

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

The API documentation is available at `http://localhost:8000/docs`.

## Deployment

- The frontend is deployed on Vercel.
- The backend is deployed to Azure App Service through GitHub Actions.
- Configure production environment variables in the respective hosting services; do not put production secrets in this repository.

## Repository structure

```text
frontend/   Next.js application and study studios
backend/    FastAPI API, document ingestion, retrieval, and background tasks
docs/       Product and architecture notes
scripts/    Development and maintenance scripts
```

## Maintainer

**Asman Makero Musa**
[GitHub](https://github.com/makeromusa) · [EduRAG Scholar](https://www.edurag.tech)
