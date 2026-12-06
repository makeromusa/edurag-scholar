<div align="center">

# 🎓 EduRAG Scholar
### *Course-Isolated Autonomous Academic AI Copilot & Studio Suite for University Scholars*

[![Production Live](https://img.shields.io/badge/Production-edurag.tech-0284c7?style=for-the-badge&logo=vercel)](https://www.edurag.tech)
[![Backend Status](https://img.shields.io/badge/Backend-Azure%20App%20Service-0078d4?style=for-the-badge&logo=microsoftazure)](https://edurag-openai-musa-cpewa9epdmagg8b4.uaenorth-01.azurewebsites.net/api/health)
[![Next.js](https://img.shields.io/badge/Frontend-Next.js%2014-black?style=for-the-badge&logo=next.js)](https://nextjs.org/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI%20Python-009688?style=for-the-badge&logo=fastapi)](https://fastapi.tiangolo.com/)
[![Supabase pgvector](https://img.shields.io/badge/Vector%20DB-Supabase%20pgvector-3ecf8e?style=for-the-badge&logo=supabase)](https://supabase.com/)
[![MongoDB Atlas](https://img.shields.io/badge/NoSQL-MongoDB%20Atlas-47a248?style=for-the-badge&logo=mongodb)](https://www.mongodb.com/atlas)

<p align="center">
  <b>EduRAG Scholar</b> is an authenticated, course-isolated academic AI workstation engineered for university STEM and Computer Science scholars. It pairs grounded lecture retrieval, slide-by-slide GPT masterclasses, timed 70-mark exam simulation, SM-2 flashcards, and native KaTeX mathematical typesetting into one unified platform.
</p>

[🌐 Live Platform](https://www.edurag.tech)

</div>

---

## 🏛️ System Architecture

```mermaid
flowchart TD
    subgraph Clients ["💻 Next.js 14 Client (Vercel)"]
        HOME["Campus Home & AI Copilot\n(/ • /copilot)"]
        STUDIOS["Dedicated Academic Studios\n(Lecture • Exam Simulator • Trends • Assignment • Revision QA • Flashcards)"]
        ADMIN["Executive Admin Portal\n(/admin/*)"]
    end

    subgraph API_Gateway ["🛡️ FastAPI Backend (Azure App Service)"]
        ROUTER["FastAPI Application & Pipeline Routers"]
        AUTH["Supabase JWT Bearer Auth Guard (401 Enforced)"]
        LIMIT["SlowAPI Rate Limiter & Prompt Sanitizer"]
    end

    subgraph Intelligence ["🧠 Tri-Engine LLM & Search Routing"]
        GPT["Azure OpenAI GPT-4.1-mini\n(Primary & Lecture Studio Engine + Direct OpenAI Fallback)"]
        GEMINI["Google Gemini 3.5 Flash\n(Multimodal OCR & Fast Fallback)"]
        GROK["xAI Grok + Tavily Search\n(Symbolic Math & Academic Web Fallback)"]
    end

    subgraph Data_Layer ["💾 Persistence & Vector Memory"]
        PG["Supabase PostgreSQL + pgvector\n(Units • Slide Chunks • Timetables • Profiles)"]
        MONGO["MongoDB Atlas\n(Transcripts • Mock Exams • Flashcards • Audit Logs)"]
        STORAGE["Supabase Storage\n(Protected Course Materials)"]
    end

    HOME & STUDIOS & ADMIN --> ROUTER
    ROUTER --> AUTH --> LIMIT
    LIMIT --> PG & MONGO & STORAGE
    LIMIT --> GPT & GEMINI & GROK
```

---

## ✨ Core Features & Studios

### 1. 💬 Course-Isolated AI Copilot (`/copilot` & `/`)
- **Strict Unit Isolation:** Queries are scoped strictly to the active unit code (`SCS 3203`, `SMA 2114`, etc.) via `pgvector` similarity search with keyword fallback and Tavily academic web augmentation when `deep_search` is enabled.
- **Multimodal Attachments:** Upload images, screenshots, past paper PDFs, or `.docx` files directly in chat for grounded analysis.
- **On-Demand Slide Citation Modal:** Clean, de-congested chat workspace with clickable `[Slide X]` citations that open a focused inspection overlay without cluttering the viewport.

### 2. 🎓 Professor Lecture Studio (`/studios/lecture`)
- **GPT-Powered Slide-by-Slide Masterclasses:** Routed explicitly to **GPT (`gpt-4.1-mini`)** to unpack dense lecture slides into low-level mechanical explanations, memory/register diagrams, working code, and university examiner traps.
- **Interactive Office Hours:** Ask follow-up doubts grounded in the active slide range.
- **Audio Masterclass Synthesis:** Transforms written lecture breakdowns into spoken professor-style walkthroughs.

### 3. 📝 Timed Exam Simulator & Trends (`/studios/exam-simulator` & `/studios/exam-trends`)
- **70-Mark University Exam Generator:** Synthesizes authentic Section A (30-mark compulsory) and Section B (20-mark elective) papers with realistic mark distributions and downloadable PDFs (questions-only or with model answers).
- **Automated Rubric Grading:** Submit written exam answers for lecturer-style evaluation and score breakdowns.
- **Exam Trend Predictor & Marking Scheme Solver:** Analyzes recurring past-paper themes and drafts mark-allocated model solutions.

### 4. 🧭 Assignment & Revision Q&A Studios (`/studios/assignment` & `/studios/revision-qa`)
- **Assignment Studio:** Multi-turn homework solver supporting PDF/image uploads, Mermaid architectural diagrams, and **PDF / DOCX export**.
- **Revision Q&A Companion:** Generates structured model answers, point-by-point marking rubrics, and common lecturer pitfalls with downloadable PDF compendiums.

### 5. 🧠 Active Recall Flashcards (`/flashcards`)
- **SuperMemo-2 (SM-2) Spaced Repetition:** Generates unit-specific exam cards with dedicated **Examiner's Trap** callouts and schedules reviews based on recall quality (`1/5` to `5/5`).

### 6. 📐 Universal KaTeX Math & Diagram Engine
- **Math Normalizer (`mathFormatter.ts`):** Automatically normalizes `\[...\]`, `\(...\)`, backtick-wrapped formulas, bare exponents (`2^14`), `log2(...)`, and unescaped architecture equations (`[ i = j \mod m ]`) while protecting fenced code blocks.
- **Unified `AcademicMarkdown` Renderer:** Renders crisp light-mode and dark-mode KaTeX equation cards, GFM tables, syntax-highlighted code blocks, and **Mermaid** flow/sequence diagrams across **every** studio and chat view.

### 7. 🌅 3 AM Autonomous Academic Abstractor & Secure Dossier Vault (`/vault`)
- **Daily Study Briefing:** Authenticated dashboard card surfacing today's timetable mission, a 5-minute active recall drill, and unit-specific examiner traps.
- **Secure Curriculum Dossier (`/vault`):** Organizes indexed syllabi, textbooks, and past-paper metadata cleanly without exposing raw downloadable PDF iframes publicly.

### 8. 🛡️ Security, Authentication & Executive Admin Portal (`/admin/*`)
- **End-to-End Auth Gates:** `AuthGuard`, `GlobalAuthModal`, and backend `401 Unauthorized` JWT verification protect uploads, AI copilot queries, abstractor briefings, exam generation, and assignment solving.
- **Admin Operations Portal:** Real-time telemetry, unit approvals, user management, API key management, AI routing controls, and campus broadcasts (`/admin/overview`, `/admin/units`, `/admin/users`, `/admin/ai`, `/admin/api-keys`, `/admin/broadcasts`, `/admin/health`).

---

## 🗂️ Pre-Indexed Curriculum Units

| Unit Code | Course Title | Lecturer |
|---|---|---|
| `SMA 2114` | Differential and Integral Calculus | Dr. Okeyo |
| `SCS 3201` | Systems Analysis and Design | Mr. Shonyela Ochukut |
| `SCS 3203` | Computer Architecture | Dr. Yohanna |
| `SCS 3205` | Knowledge-Based Systems & Programming | Dr. Mutemi |
| `SCS 3207` | Operating Systems | Dr. Miriti |
| `SCS 3209` | Software Engineering | Mr. Gordon |
| `CSC 3211` | Computer Networks | Ms. Ronge |

*Students can also request and enroll in custom university units via `RequestUnitModal`.*

---

## 🚀 Local Development Setup

### Prerequisites
- **Node.js** 20+
- **Python** 3.11+
- **Supabase** project (Auth, Storage, PostgreSQL with `pgvector`)
- **MongoDB Atlas** cluster

### 1. Clone Repository
```bash
git clone https://github.com/makeromusa/edurag-scholar.git
cd edurag-scholar
```

### 2. Frontend (`frontend/`)
```bash
cd frontend
npm install
```

Create `frontend/.env.local`:
```env
NEXT_PUBLIC_SUPABASE_URL=https://your-project.supabase.co
NEXT_PUBLIC_SUPABASE_ANON_KEY=your-supabase-anon-key
NEXT_PUBLIC_API_URL=https://edurag-openai-musa-cpewa9epdmagg8b4.uaenorth-01.azurewebsites.net
```
*(Set `NEXT_PUBLIC_API_URL=http://localhost:8000` if running the FastAPI backend locally.)*

```bash
npm run dev
# http://localhost:3000
```

### 3. Backend (`backend/`)
```bash
cd ../backend
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate

pip install -r requirements.txt
```

Configure `backend/.env`:
```env
AZURE_OPENAI_API_KEY=your-azure-key
AZURE_OPENAI_ENDPOINT=https://your-resource.services.ai.azure.com/api/projects/.../openai/v1
AZURE_OPENAI_CHAT_DEPLOYMENT=gpt-4.1-mini
OPENAI_API_KEY=optional-direct-openai-fallback-key
GEMINI_API_KEY=your-gemini-key
GEMINI_MODEL=gemini-3.5-flash
TAVILY_API_KEY=your-tavily-key
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-supabase-anon-key
SUPABASE_SERVICE_ROLE_KEY=your-service-role-key
MONGODB_URI=mongodb+srv://...
```

Run FastAPI locally:
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
# Swagger UI: http://localhost:8000/docs
```

---

## 🔄 CI/CD & Deployment
- **Frontend:** Deployed on **Vercel** (`https://www.edurag.tech`) automatically on push to `main`.
- **Backend:** Deployed on **Azure App Service** via GitHub Actions (`Deploy Backend to Azure App Service`) on push to `main`.

---

## 👨‍💻 Author & Maintainer

**Asman Makero Musa**  
*Lead Architect & Software Engineer*  
- **GitHub:** [@makeromusa](https://github.com/makeromusa)  
- **Platform:** [edurag.tech](https://www.edurag.tech)

---

## 📄 License
This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.
