import asyncio
import json
import logging
import uuid
import base64
import io
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, UploadFile, File, Form, HTTPException, BackgroundTasks, Header, Request, Query
from pydantic import BaseModel
from bson import ObjectId
import fitz  # PyMuPDF

from app.core.limiter import limiter
from app.ingestion.security_validator import validate_file_security

from app.core.database import get_supabase_admin_client
from app.core.mongodb import (
    get_chat_transcripts_collection,
    get_mock_exams_collection,
    get_flashcards_collection,
    get_briefing_archives_collection
)
from app.services.spaced_repetition import calculate_sm2_review
from app.services.professor_service import professor_service, PEDAGOGICAL_STAGES
from app.services.professor_course_service import professor_course_service
from app.services.professor_voice_service import professor_voice_service
from app.services.exam_generation_quality import (
    classify_assessment_document,
    extract_exam_question_texts,
    find_duplicate_question_pairs,
    is_cat_assessment,
    select_assessment_documents,
    validate_exam_data,
)
from app.ingestion.extractor import extract_document_pages
from app.ingestion.chunker import chunk_extracted_pages
from app.ingestion.embedder import embedding_service
from app.agents.rag_router import rag_router
from app.workers.abstractor import run_nightly_abstraction_job, send_briefing_to_email
from app.core.exam_pdf_builder import build_simulated_exam_pdf
from app.core.qa_pdf_builder import build_revision_qa_pdf
from fastapi.responses import Response, StreamingResponse

logger = logging.getLogger(__name__)
router = APIRouter()


# --- Pydantic Schemas ---
class ChatRequest(BaseModel):
    unit_code: str
    query: str
    session_id: Optional[str] = None
    deep_search: bool = False
    similarity_threshold: float = 0.68
    image_base64: Optional[str] = None
    attached_file_base64: Optional[str] = None
    attached_file_name: Optional[str] = None


class PastPaperAnalyzeRequest(BaseModel):
    unit_code: str


class PastPaperSolveRequest(BaseModel):
    unit_code: str
    question: str
    marks: Optional[int] = 15


class FlashcardGenerateRequest(BaseModel):
    unit_code: str
    topic: str
    card_count: Optional[int] = 5


class FlashcardReviewRequest(BaseModel):
    card_id: str
    quality: int  # 0 to 5 on SM-2 scale


class MockExamGenerateRequest(BaseModel):
    unit_code: str
    difficulty: Optional[str] = "University Standard Exam"
    exam_type: Optional[str] = "Final Examination" # Final Examination | CAT I | CAT II | Special Revision
    include_answers: bool = True


class RevisionQAGenerateRequest(BaseModel):
    unit_code: str
    question: str
    topic: Optional[str] = None
    target_marks: Optional[int] = 15


class MockExamEvaluateRequest(BaseModel):
    exam_id: str
    student_submission: str


class LogWeaknessRequest(BaseModel):
    user_id: Optional[str] = None
    unit_code: str
    topic_name: str
    error_pattern: Optional[str] = None
    difficulty_score: int = 3


class ProfessorTeachRequest(BaseModel):
    unit_code: str
    topic: Optional[str] = None
    document_id: Optional[str] = None
    chunk_index: int = 0
    student_response: Optional[str] = None
    explain_deeper: bool = False


class ProfessorLessonRequest(BaseModel):
    document_id: str
    unit_code: str
    start_page: int
    end_page: int
    custom_focus: Optional[str] = None


class ProfessorAskRequest(BaseModel):
    document_id: str
    unit_code: str
    start_page: int
    end_page: int
    question: str


class ProfessorSearchCurriculumRequest(BaseModel):
    unit_code: str
    query: str


class ProfessorVoiceSynthesizeRequest(BaseModel):
    text: str
    voice: Optional[str] = None
    unit_code: Optional[str] = None
    conversational_mode: bool = False
    start_page: Optional[int] = None
    end_page: Optional[int] = None


class ProfessorVoiceAskRequest(BaseModel):
    document_id: str
    unit_code: str
    start_page: int
    end_page: int
    question: str
    voice: Optional[str] = None


# --- Endpoints ---

@router.get("/health")
def health_check():
    return {"status": "healthy", "service": "EduRAG Scholar Backend"}


@router.get("/units")
def get_units(authorization: Optional[str] = Header(None)):
    """
    Returns active system units, plus any private units created by and approved for the authenticated user.
    Private units created by other users are excluded.
    """
    user = get_user_from_header(authorization)
    client = get_supabase_admin_client()
    res = client.table("units").select("*").eq("status", "active").order("code").execute()
    all_units = res.data or []

    user_id = user.get("id") if user else None
    filtered = []
    for u in all_units:
        # System unit: visible to all scholars
        if u.get("is_system_unit", True):
            filtered.append(u)
        # Custom/private unit: visible ONLY to the user who requested it
        elif user_id and u.get("created_by") == user_id:
            filtered.append(u)

    return {"units": filtered}


@router.post("/units")
async def create_unit(body: dict, authorization: Optional[str] = Header(None)):
    """Allow creating a new unit (from admin or user request)."""
    user = get_user_from_header(authorization)
    code = (body.get("code") or "").strip().upper()
    name = (body.get("name") or "").strip()
    if not code or not name:
        raise HTTPException(status_code=400, detail="Unit code and name are required.")
    supabase = get_supabase_admin_client()
    try:
        # Check if already exists
        existing = supabase.table("units").select("code,name,lecturer,venue").eq("code", code).execute()
        if existing.data:
            return {"unit": existing.data[0], "created": False}

        is_admin_user = False
        if user:
            SUPER_ADMIN = "makeromusa17@gmail.com"
            if user.get("email") == SUPER_ADMIN:
                is_admin_user = True
            else:
                p_check = supabase.table("profiles").select("is_admin").eq("id", user["id"]).maybe_single().execute()
                is_admin_user = (p_check.data or {}).get("is_admin", False)

        row = {
            "code": code,
            "name": name,
            "lecturer": body.get("lecturer") or "Faculty Lecturer",
            "venue": body.get("venue") or "Main Campus",
            "is_system_unit": body.get("is_system_unit", is_admin_user),
            "status": "active" if is_admin_user else "pending_approval",
            "created_by": user["id"] if user else None,
        }
        resp = supabase.table("units").insert(row).execute()
        return {"unit": resp.data[0] if resp.data else row, "created": True}
    except Exception as e:
        logger.error(f"Create unit error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/units/request")
async def request_custom_unit(body: dict, authorization: Optional[str] = Header(None)):
    """Allow a student during sign up or study to request a custom unit pending admin approval."""
    user = get_user_from_header(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Sign in required to request custom units.")
    code = (body.get("code") or "").strip().upper()
    name = (body.get("name") or "").strip()
    if not code or not name:
        raise HTTPException(status_code=400, detail="Unit code and name are required.")
    supabase = get_supabase_admin_client()
    try:
        existing = supabase.table("units").select("code,name,status,created_by").eq("code", code).execute()
        if existing.data:
            return {"unit": existing.data[0], "created": False, "message": "Unit code already exists."}
        row = {
            "code": code,
            "name": name,
            "lecturer": body.get("lecturer") or "Faculty Lecturer",
            "venue": body.get("venue") or "Main Campus",
            "is_system_unit": False,
            "status": "pending_approval",
            "created_by": user["id"],
        }
        resp = supabase.table("units").insert(row).execute()
        return {
            "unit": resp.data[0] if resp.data else row,
            "created": True,
            "message": "Unit request submitted! It will appear in your workspace once approved by Admin."
        }
    except Exception as e:
        logger.error(f"Request custom unit error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/profiles/me")
async def get_my_profile(authorization: Optional[str] = Header(None)):
    """Return the authenticated user's profile including is_admin and enrolled_units."""
    user = get_user_from_header(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required.")
    supabase = get_supabase_admin_client()
    try:
        result = supabase.table("profiles").select("*").eq("id", user["id"]).maybe_single().execute()
        profile = result.data or {}
        SUPER_ADMIN_EMAIL = "makeromusa17@gmail.com"
        if user["email"] == SUPER_ADMIN_EMAIL:
            profile["is_admin"] = True
        return {
            "id": user["id"],
            "email": user["email"],
            "full_name": profile.get("full_name") or user.get("metadata", {}).get("full_name") or "",
            "is_admin": profile.get("is_admin", False),
            "enrolled_units": profile.get("enrolled_units") or [],
        }
    except Exception as e:
        logger.error(f"Get profile error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/profiles/enroll")
async def enroll_units(body: dict, authorization: Optional[str] = Header(None)):
    """Save the student's enrolled unit codes."""
    user = get_user_from_header(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required.")
    unit_codes = body.get("unit_codes") or []
    if not isinstance(unit_codes, list):
        raise HTTPException(status_code=400, detail="unit_codes must be a list.")
    supabase = get_supabase_admin_client()
    try:
        # Normalize and deduplicate
        codes = list(set(c.strip().upper() for c in unit_codes if c.strip()))[:8]
        supabase.table("profiles").update({"enrolled_units": codes}).eq("id", user["id"]).execute()
        return {"success": True, "enrolled_units": codes}
    except Exception as e:
        logger.error(f"Enroll units error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/timetable")
def get_timetable():
    """Returns weekly teaching timetable slots."""
    client = get_supabase_admin_client()
    res = client.table("timetable_slots").select("*, units(name, lecturer)").order("day_of_week").order("start_time").execute()
    return {"timetable": res.data or []}


def get_user_from_header(authorization: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Extracts verified user info from Supabase JWT and ensures profile exists in profiles table."""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    token = authorization.split("Bearer ", 1)[1].strip()
    try:
        client = get_supabase_admin_client()
        user_res = client.auth.get_user(token)
        if user_res and user_res.user:
            user_id = str(user_res.user.id)
            user_email = user_res.user.email or "student@uon.ac.ke"
            full_name = (user_res.user.user_metadata or {}).get("full_name") or user_email.split("@")[0]

            # Ensure profile exists in profiles table so foreign key constraint never fails!
            try:
                prof = client.table("profiles").select("id").eq("id", user_id).execute()
                if not prof.data:
                    client.table("profiles").insert({
                        "id": user_id,
                        "email": user_email,
                        "full_name": full_name
                    }).execute()
                    logger.info(f"Created profile record for authenticated student: {user_email} ({user_id})")
            except Exception as pe:
                logger.warning(f"Could not auto-create profile for {user_email}: {pe}")

            return {
                "id": user_id,
                "email": user_email,
                "metadata": user_res.user.user_metadata or {}
            }
    except Exception as e:
        logger.debug(f"Auth token verification skipped or failed: {e}")
    return None


@router.get("/documents")
@router.get("/documents/list")
def list_documents(unit_code: Optional[str] = None, authorization: Optional[str] = Header(None)):
    """
    Returns ingested documents for authenticated students.
    Guests must register/sign-in. All registered students have access to all course materials.
    """
    import urllib.parse
    try:
        user = get_user_from_header(authorization)
        if not user:
            raise HTTPException(status_code=401, detail="Authentication required to view course materials. Please sign up or log in.")
        client = get_supabase_admin_client()
        query = client.table("documents").select(
            "id, unit_code, title, file_type, page_count, is_processed, file_size_bytes, uploaded_at, uploaded_by, storage_url"
        )
        if unit_code:
            query = query.eq("unit_code", unit_code)
        
        try:
            res = query.order("uploaded_at", desc=True).limit(100).execute()
        except Exception as oe:
            logger.warning(f"Order query fallback: {oe}")
            res = query.limit(100).execute()
        
        docs = res.data or []
        SUPABASE_STORAGE_BASE = "https://xccrkalsujefsghtuirp.supabase.co/storage/v1/object/public/course-documents"
        enriched = []
        for d in docs:
            title_str = str(d.get("title") or "Course Document")
            storage_url = d.get("storage_url")
            if not storage_url or not str(storage_url).startswith("http"):
                storage_url = f"{SUPABASE_STORAGE_BASE}/{urllib.parse.quote(title_str)}"
            enriched.append({
                **d,
                "title": title_str,
                "storage_url": storage_url,
                "chunks_indexed": d.get("page_count", 0)
            })
        return {"documents": enriched}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing documents: {e}", exc_info=True)
        return {"documents": []}


@router.get("/documents/{doc_id}/raw")
@router.get("/documents/{doc_id}/download")
def download_document(doc_id: str):
    """Directly redirects to or serves the authentic original binary PDF."""
    import urllib.parse
    from fastapi.responses import RedirectResponse
    client = get_supabase_admin_client()
    doc = client.table("documents").select("id, title, storage_url").eq("id", doc_id).execute()
    if not doc.data:
        raise HTTPException(status_code=404, detail="Document not found")
    storage_url = doc.data[0].get("storage_url")
    if storage_url and storage_url.startswith("http"):
        return RedirectResponse(url=storage_url)
    
    SUPABASE_STORAGE_BASE = "https://xccrkalsujefsghtuirp.supabase.co/storage/v1/object/public/course-documents"
    fallback_url = f"{SUPABASE_STORAGE_BASE}/{urllib.parse.quote(doc.data[0].get('title', ''))}"
    return RedirectResponse(url=fallback_url)


@router.get("/documents/{doc_id}/status")
def get_document_status(doc_id: str):
    """Checks the real-time processing and indexing status of an ingested document."""
    client = get_supabase_admin_client()
    doc = client.table("documents").select("id, unit_code, title, page_count, is_processed, uploaded_at").eq("id", doc_id).execute()
    if not doc.data:
        raise HTTPException(status_code=404, detail="Document not found")
    chunks = client.table("document_chunks").select("id", count="exact").eq("document_id", doc_id).execute()
    return {
        "id": doc_id,
        "title": doc.data[0].get("title"),
        "unit_code": doc.data[0].get("unit_code"),
        "page_count": doc.data[0].get("page_count", 0),
        "is_processed": doc.data[0].get("is_processed", False),
        "uploaded_at": doc.data[0].get("uploaded_at"),
        "chunks_indexed": chunks.count or 0
    }


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str, authorization: Optional[str] = Header(None)):
    """
    Deletes an ingested PDF/document and purges all of its vector chunks from Supabase.
    Enforces multi-tenant data isolation: students can delete their own documents.
    """
    client = get_supabase_admin_client()
    user = get_user_from_header(authorization)
    if not user:
        raise HTTPException(
            status_code=401,
            detail="Authentication required to delete documents. Please sign in."
        )
    user_id = user["id"]

    # Fetch document to verify ownership
    doc_res = client.table("documents").select("id, title, unit_code, uploaded_by").eq("id", doc_id).execute()
    if not doc_res.data:
        raise HTTPException(status_code=404, detail="Document not found")

    doc = doc_res.data[0]
    doc_owner = doc.get("uploaded_by")

    # If document has an owner, ensure requester is the owner
    if doc_owner and user_id and doc_owner != user_id:
        raise HTTPException(status_code=403, detail="Permission denied. You can only delete documents you uploaded.")

    # 1. Purge all chunks from vector index
    client.table("document_chunks").delete().eq("document_id", doc_id).execute()

    # 2. Delete the document record
    client.table("documents").delete().eq("id", doc_id).execute()

    logger.info(f"Purged document '{doc.get('title')}' ({doc_id}) and all vector chunks.")
    return {
        "status": "success",
        "message": f"Successfully deleted '{doc.get('title')}' and purged all vector embeddings.",
        "document_id": doc_id
    }


@router.post("/documents/upload")
@limiter.limit("10/minute")
async def upload_document(
    request: Request,
    unit_code: str = Form(...),
    file: UploadFile = File(...),
    authorization: Optional[str] = Header(None)
):
    """
    Ingests and processes a course document (PDF slides, PPTX, DOCX, past paper, textbook).
    ALL documents are processed synchronously with Gemini batch embeddings.
    Gunicorn timeout is 600s — even a 500-page textbook finishes in ~75s.
    Assigns uploaded_by to authenticated user for strict multi-tenant isolation.
    """
    client = get_supabase_admin_client()
    user = get_user_from_header(authorization)
    if not user:
        raise HTTPException(
            status_code=401,
            detail="Authentication required to delete documents. Please sign in."
        )
    user_id = user["id"]

    file_bytes = await file.read()
    
    # Area 2: Security Validation (magic bytes, file size, filename sanitization)
    _, safe_file_name = validate_file_security(file_bytes, file.filename or "unknown_doc")
    file_name = safe_file_name
    file_type = "pdf" if file_name.endswith(".pdf") else "pptx" if file_name.endswith(".pptx") else "docx"

    try:
        # 1. Extract pages/slides
        extracted_pages = extract_document_pages(file_bytes, file_name)
        if not extracted_pages:
            raise HTTPException(status_code=400, detail="No extractable text found in file.")

        # 2. Register document in Supabase with uploaded_by user_id (with resilient foreign-key safety)
        doc_payload = {
            "unit_code": unit_code,
            "title": file_name,
            "file_type": file_type,
            "storage_url": f"local://{file_name}",
            "file_size_bytes": len(file_bytes),
            "page_count": len(extracted_pages),
            "uploaded_by": user_id,
            "is_processed": False
        }
        try:
            doc_res = client.table("documents").insert(doc_payload).execute()
        except Exception as insert_err:
            logger.warning(f"Initial document insert failed ({insert_err}), checking profiles table for foreign key...")
            if user_id:
                try:
                    prof = client.table("profiles").select("id").eq("id", user_id).execute()
                    if not prof.data:
                        client.table("profiles").insert({
                            "id": user_id,
                            "email": (user or {}).get("email") or "student@uon.ac.ke",
                            "full_name": ((user or {}).get("metadata") or {}).get("full_name") or "Student"
                        }).execute()
                    doc_res = client.table("documents").insert(doc_payload).execute()
                except Exception as retry_err:
                    logger.warning(f"Retry with profile failed ({retry_err}), inserting as shared course doc...")
                    doc_payload["uploaded_by"] = None
                    doc_res = client.table("documents").insert(doc_payload).execute()
            else:
                raise insert_err
        
        doc_record = doc_res.data[0]
        document_id = doc_record["id"]

        # 3. Chunk, embed, and store — ALL synchronous, no background tasks
        logger.info(f"Processing {file_name}: {len(extracted_pages)} pages for unit {unit_code} (User: {user_id or 'Public'})...")
        raw_chunks = chunk_extracted_pages(extracted_pages, unit_code=unit_code, document_id=document_id)
        chunks = [c for c in raw_chunks if c.content and c.content.strip()]
        if not chunks:
            raise HTTPException(status_code=400, detail="Could not extract readable text blocks from document.")

        chunk_texts = [c.content for c in chunks]
        
        logger.info(f"Embedding {len(chunk_texts)} chunks via Gemini batchEmbedContents...")
        embeddings = embedding_service.get_embeddings_batch(chunk_texts, batch_size=80)

        records_to_insert = []
        for i, chunk in enumerate(chunks):
            emb = embeddings[i] if i < len(embeddings) else [0.0] * 1536
            if not emb or len(emb) != 1536:
                emb = [0.0] * 1536
            clean_content = (chunk.content or "").replace("\x00", "").replace("\u0000", "")
            clean_title = (chunk.slide_title or "").replace("\x00", "").replace("\u0000", "") if chunk.slide_title else None
            records_to_insert.append({
                "document_id": document_id,
                "unit_code": unit_code,
                "page_number": chunk.page_number,
                "slide_title": clean_title,
                "content": clean_content,
                "embedding": emb,
                "metadata": chunk.metadata
            })

        # Insert chunks in clean, safe batches of 50 to avoid request body limits
        logger.info(f"Inserting {len(records_to_insert)} vector chunks into Supabase...")
        batch_size = 50
        for i in range(0, len(records_to_insert), batch_size):
            batch = records_to_insert[i:i+batch_size]
            client.table("document_chunks").insert(batch).execute()

        # Mark document as processed
        client.table("documents").update({"is_processed": True}).eq("id", document_id).execute()
        logger.info(f"Successfully indexed {file_name}: {len(chunks)} chunks in Supabase.")

        return {
            "status": "success",
            "document_id": document_id,
            "file_name": file_name,
            "slides_extracted": len(extracted_pages),
            "chunks_indexed": len(chunks)
        }

    except Exception as e:
        logger.error(f"Error processing upload: {e}")
        # Clean up partially-created document record on failure
        try:
            if 'document_id' in dir():
                client.table("document_chunks").delete().eq("document_id", document_id).execute()
                client.table("documents").delete().eq("id", document_id).execute()
                logger.info(f"Cleaned up failed document {document_id}")
        except Exception:
            pass
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/chat")
@limiter.limit("30/minute")
async def chat_with_unit(request: Request, payload: ChatRequest, authorization: Optional[str] = Header(None)):
    """
    RAG Chat endpoint strictly isolated to payload.unit_code.
    Supports multimodal queries (attached past papers, diagrams, screenshots, formulas).
    Falls back to Tavily web search if notes have knowledge gaps or deep_search is enabled.
    Persists the full interaction into MongoDB chat_transcripts associated with student account.
    """
    user = get_user_from_header(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required to use AI Copilot. Please sign up or log in.")
    user_id = user["id"]
    user_email = user.get("email")
    attached_document_text = None
    image_b64 = payload.image_base64

    # Process attached document or file if supplied
    if payload.attached_file_base64:
        try:
            raw_b64 = payload.attached_file_base64
            if "," in raw_b64:
                raw_b64 = raw_b64.split(",", 1)[1]
            file_bytes = base64.b64decode(raw_b64, validate=True)
            if len(file_bytes) > 20 * 1024 * 1024:
                raise HTTPException(status_code=413, detail="Security rejection: Attached file exceeds 20 MB size limit.")
            file_name = (payload.attached_file_name or "").lower()

            # Image attachment
            if any(file_name.endswith(ext) for ext in [".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"]):
                if not image_b64:
                    image_b64 = raw_b64
            # PDF attachment (past papers, lecture slides, assignments)
            elif file_name.endswith(".pdf"):
                if b"%PDF-" not in file_bytes[:1024]:
                    raise HTTPException(status_code=400, detail="Security rejection: Invalid PDF attachment. Missing %PDF- signature.")
                doc = fitz.open(stream=file_bytes, filetype="pdf")
                pages_text = []
                for idx, page in enumerate(doc):
                    if idx >= 20:  # Cap at 20 pages for chat prompt context
                        pages_text.append("... [Remaining pages omitted for context limits]")
                        break
                    txt = page.get_text()
                    if txt.strip():
                        pages_text.append(f"--- Page {idx + 1} ---\n{txt.strip()}")
                attached_document_text = "\n\n".join(pages_text)
            # Word / Docx
            elif file_name.endswith((".docx",)):
                try:
                    import docx
                    doc = docx.Document(io.BytesIO(file_bytes))
                    attached_document_text = "\n".join([p.text for p in doc.paragraphs if p.text])
                except Exception as de:
                    attached_document_text = file_bytes.decode("utf-8", errors="ignore")
            # Plain text, code, markdown
            else:
                attached_document_text = file_bytes.decode("utf-8", errors="replace")
        except HTTPException:
            raise
        except Exception as e:
            logger.warning(f"Failed to process attached document in chat: {e}")
            raise HTTPException(
                status_code=400,
                detail="The attached file could not be processed. Check its format and try again.",
            ) from e

    try:
        result = await rag_router.execute_query(
            unit_code=payload.unit_code,
            query=payload.query,
            deep_search=payload.deep_search,
            similarity_threshold=payload.similarity_threshold,
            image_base64=image_b64,
            attached_document_text=attached_document_text,
            attached_file_name=payload.attached_file_name
        )
    except Exception as e:
        logger.exception("Academic chat request failed for unit %s: %s", payload.unit_code, e)
        raise HTTPException(
            status_code=502,
            detail="The academic response service is temporarily unavailable. Please retry shortly.",
        ) from e
    answer = result.get("answer")
    if not isinstance(answer, str) or not answer.strip() or answer.startswith("⚠️ No LLM brain returned"):
        logger.error("Academic chat provider returned no usable answer for unit %s", payload.unit_code)
        raise HTTPException(
            status_code=503,
            detail="No academic response provider is available right now. Please retry shortly.",
        )

    # Persist transcript asynchronously to MongoDB
    session_id = payload.session_id or str(uuid.uuid4())
    transcript_persisted = False
    try:
        col = get_chat_transcripts_collection()
        await col.insert_one({
            "session_id": session_id,
            "user_id": user_id,
            "user_email": user_email,
            "unit_code": payload.unit_code,
            "query": payload.query,
            "answer": result["answer"],
            "citations": result["citations"],
            "external_sources": result["external_sources"],
            "web_search_used": result["web_search_used"],
            "max_similarity": result["max_similarity"],
            "has_image": bool(image_b64),
            "attached_file_name": payload.attached_file_name,
            "created_at": datetime.now(timezone.utc).isoformat()
        })
        transcript_persisted = True
    except Exception as e:
        logger.exception("Failed to persist chat transcript for session %s: %s", session_id, e)

    return {
        **result,
        "session_id": session_id,
        "transcript_persisted": transcript_persisted,
    }


# --- Spaced Repetition (SM-2) Flashcard Subsystem ---

# In-memory session cache for flashcards during current request lifecycle
_memory_flashcards: dict = {}


@router.post("/flashcards/generate")
@limiter.limit("15/minute")
async def generate_flashcards(request: Request, payload: FlashcardGenerateRequest):
    """
    Generates high-yield exam flashcards for a unit and saves to MongoDB.
    """
    sys_inst = f"You are a university professor preparing flashcards for unit [{payload.unit_code}]."
    user_p = f"""Generate {payload.card_count} high-yield revision flashcards on the topic: '{payload.topic}'.
For each card, provide:
1. Question (clear, conceptual, or algorithmic)
2. Answer (concise, precise)
3. Lecturer Exam Trap / Pitfall

Format output strictly as a JSON array of objects:
[
  {{
    "question": "...",
    "answer": "...",
    "exam_trap": "..."
  }}
]
"""
    raw_response = await rag_router.generate_text(sys_inst, user_p)
    cards_data = []
    try:
        clean_json = raw_response.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        cards_data = json.loads(clean_json)
    except Exception:
        cards_data = [
            {"question": f"Key concept in {payload.topic}", "answer": str(raw_response)[:200], "exam_trap": "Review syllabus notes"}
        ]

    if isinstance(cards_data, dict):
        for k in ("cards", "flashcards", "data", "items"):
            if k in cards_data and isinstance(cards_data[k], list):
                cards_data = cards_data[k]
                break
        else:
            cards_data = [cards_data]
    if not isinstance(cards_data, list):
        cards_data = [
            {"question": f"Key concept in {payload.topic}", "answer": str(raw_response)[:200], "exam_trap": "Review syllabus notes"}
        ]

    inserted_cards = []
    col = None
    try:
        col = get_flashcards_collection()
    except Exception as me:
        logger.warning(f"Could not connect to MongoDB flashcards collection: {me}")
    now_iso = datetime.now(timezone.utc).isoformat()

    for idx, item in enumerate(cards_data):
        if not isinstance(item, dict):
            item = {"question": f"Question {idx+1}", "answer": str(item), "exam_trap": "Review course notes"}
        card_id = str(uuid.uuid4())
        doc = {
            "_id": card_id,
            "unit_code": payload.unit_code,
            "topic": payload.topic,
            "question": item.get("question", f"Question {idx+1}"),
            "answer": item.get("answer", "Refer to course notes."),
            "exam_trap": item.get("exam_trap", "Watch for key exam subtleties"),
            "repetitions": 0,
            "ease_factor": 2.5,
            "interval_days": 1,
            "next_review_at": now_iso,
            "created_at": now_iso
        }
        # Save to in-memory fallback store
        _memory_flashcards[card_id] = doc

        if col is not None:
            try:
                res = await asyncio.wait_for(col.insert_one(dict(doc)), timeout=2.0)
                if res and res.inserted_id:
                    doc["_id"] = str(res.inserted_id)
                    _memory_flashcards[doc["_id"]] = doc
            except Exception as mongo_err:
                logger.warning(f"MongoDB flashcard insert warning: {mongo_err}")
        inserted_cards.append(doc)

    return {"status": "success", "cards": inserted_cards}


@router.get("/flashcards/due/{unit_code}")
async def get_due_flashcards(unit_code: str):
    """
    Retrieves flashcards for a unit using SM-2 spaced repetition with in-memory fallback.
    """
    cards = []
    # 1. Try MongoDB
    try:
        col = get_flashcards_collection()
        now_iso = datetime.now(timezone.utc).isoformat()
        # Query cards due for review with quick timeout
        docs = await asyncio.wait_for(
            col.find({"unit_code": unit_code, "next_review_at": {"$lte": now_iso}}).limit(10).to_list(length=10),
            timeout=1.5
        )
        for doc in docs:
            doc["_id"] = str(doc["_id"])
            cards.append(doc)
            _memory_flashcards[doc["_id"]] = doc

        # If no cards currently due, fetch recent cards for this unit
        if len(cards) == 0:
            docs_all = await asyncio.wait_for(
                col.find({"unit_code": unit_code}).limit(10).to_list(length=10),
                timeout=1.5
            )
            for doc in docs_all:
                doc["_id"] = str(doc["_id"])
                cards.append(doc)
                _memory_flashcards[doc["_id"]] = doc
    except Exception as e:
        logger.warning(f"MongoDB read failed for flashcards ({e}), checking fallback store")

    # 2. Check session memory store
    if len(cards) == 0:
        mem_cards = [c for c in _memory_flashcards.values() if c.get("unit_code", "").upper() == unit_code.upper()]
        cards.extend(mem_cards[:10])

    return {"unit_code": unit_code, "due_cards": cards, "count": len(cards)}


@router.post("/flashcards/review")
async def review_flashcard(payload: FlashcardReviewRequest):
    """
    Processes student recall quality (0-5) using SuperMemo-2 (SM-2).
    Updates next_review_at and handles both UUID strings and Mongo ObjectIds.
    """
    col = None
    try:
        col = get_flashcards_collection()
    except Exception:
        pass

    card = None
    if col is not None:
        try:
            # Check string _id first
            card = await asyncio.wait_for(col.find_one({"_id": payload.card_id}), timeout=2.0)
            if not card and ObjectId.is_valid(payload.card_id):
                card = await asyncio.wait_for(col.find_one({"_id": ObjectId(payload.card_id)}), timeout=2.0)
        except Exception as e:
            logger.warning(f"MongoDB find flashcard error: {e}")

    # Fallback to in-memory store
    if not card:
        card = _memory_flashcards.get(payload.card_id)

    if not card:
        # Create resilient card state to prevent 404 blocking student
        card = {
            "_id": payload.card_id,
            "repetitions": 0,
            "ease_factor": 2.5,
            "interval_days": 1,
            "topic": "Flashcard Study"
        }

    sm2_result = calculate_sm2_review(
        quality=payload.quality,
        repetitions=card.get("repetitions", 0),
        ease_factor=card.get("ease_factor", 2.5),
        previous_interval_days=card.get("interval_days", 1)
    )

    # Update in memory
    card.update({
        "repetitions": sm2_result["repetitions"],
        "ease_factor": sm2_result["ease_factor"],
        "interval_days": sm2_result["interval_days"],
        "next_review_at": sm2_result["next_review_at"],
        "last_reviewed_at": datetime.now(timezone.utc).isoformat()
    })
    _memory_flashcards[payload.card_id] = card

    # Update in MongoDB if available
    if col is not None:
        try:
            update_query = {"_id": payload.card_id}
            if ObjectId.is_valid(payload.card_id):
                update_query = {"$or": [{"_id": payload.card_id}, {"_id": ObjectId(payload.card_id)}]}
            await asyncio.wait_for(
                col.update_one(
                    update_query,
                    {"$set": {
                        "repetitions": sm2_result["repetitions"],
                        "ease_factor": sm2_result["ease_factor"],
                        "interval_days": sm2_result["interval_days"],
                        "next_review_at": sm2_result["next_review_at"],
                        "last_reviewed_at": datetime.now(timezone.utc).isoformat()
                    }}
                ),
                timeout=2.0
            )
        except Exception as e:
            logger.warning(f"Could not update flashcard in MongoDB: {e}")

    # If student struggled, automatically register as a weakness for nightly remediation
    if payload.quality < 3:
        try:
            client = get_supabase_admin_client()
            client.table("weakness_logs").insert({
                "unit_code": card.get("unit_code"),
                "topic_name": card.get("topic", "Flashcard concept"),
                "question_context": card.get("question"),
                "error_pattern": f"Struggled with recall (Score {payload.quality}/5)",
                "difficulty_score": 4,
                "is_resolved": False
            }).execute()
        except Exception as e:
            logger.warning(f"Could not log weakness to Supabase: {e}")

    return {"status": "updated", "sm2": sm2_result}


# In-memory resilient exam registry for zero-latency retrieval and fallback
LIVE_EXAM_REGISTRY: Dict[str, Any] = {}

# --- Mock Exam Simulator Subsystem ---

@router.post("/mock-exams/generate")
async def generate_mock_exam(payload: MockExamGenerateRequest, authorization: Optional[str] = Header(None)):
    """
    Generates a unit-grounded paper using matching assessment samples and indexed course notes.
    """
    user = get_user_from_header(authorization)
    if not user:
        raise HTTPException(
            status_code=401,
            detail="Authentication required to generate mock exams. Please sign in."
        )

    exam_type = payload.exam_type or "Final Examination"
    difficulty = payload.difficulty or "University Standard Exam"
    client = get_supabase_admin_client()
    try:
        unit_res = client.table("units").select("name, lecturer").eq("code", payload.unit_code).execute()
        unit = unit_res.data[0] if unit_res.data else {}
        unit_name = unit.get("name") or payload.unit_code
        lecturer = unit.get("lecturer") or "Course Lecturer"

        docs_res = client.table("documents").select("id, title, file_type").eq("unit_code", payload.unit_code).execute()
        all_docs = docs_res.data or []
        is_cat = is_cat_assessment(exam_type)
        selected_assessment_docs = select_assessment_documents(all_docs, requested_cat=is_cat)
        selected_assessment_ids = [document["id"] for document, _ in selected_assessment_docs if document.get("id")]
        all_assessment_ids = {
            document["id"]
            for document in all_docs
            if document.get("id")
            and (
                str(document.get("category") or "").lower() == "exam"
                or classify_assessment_document(document)
            )
        }
        documents_by_id = {str(document.get("id")): document for document in all_docs if document.get("id")}

        sample_exam_context = ""
        assessment_samples_used = 0
        matching_samples_used = 0
        if selected_assessment_ids:
            exam_chunks_res = (
                client.table("document_chunks")
                .select("content, page_number, document_id")
                .eq("unit_code", payload.unit_code)
                .in_("document_id", selected_assessment_ids)
                .order("document_id")
                .order("page_number")
                .limit(80)
                .execute()
            )
            chunks_by_document: Dict[str, List[Dict[str, Any]]] = {}
            for chunk in exam_chunks_res.data or []:
                chunks_by_document.setdefault(str(chunk.get("document_id")), []).append(chunk)

            for document, kind in selected_assessment_docs:
                document_id = str(document.get("id"))
                paper_chunks = chunks_by_document.get(document_id, [])
                if not paper_chunks:
                    continue
                title = document.get("title") or "Uploaded assessment paper"
                paper_text = []
                paper_budget = 5200
                for chunk in paper_chunks[:8]:
                    content = str(chunk.get("content") or "").strip()
                    if not content or paper_budget <= 0:
                        continue
                    excerpt = content[:min(900, paper_budget)]
                    paper_text.append(
                        f"[Page {chunk.get('page_number') or 1}]\n{excerpt}"
                    )
                    paper_budget -= len(excerpt)
                if paper_text:
                    sample_exam_context += (
                        f"\n[UNIT {kind.upper()} SAMPLE: {title}]\n"
                        + "\n\n".join(paper_text)
                        + "\n"
                    )
                    assessment_samples_used += 1
                    if kind == ("cat" if is_cat else "exam"):
                        matching_samples_used += 1

        notes_doc_ids = [
            document["id"]
            for document in all_docs
            if document.get("id") and document["id"] not in all_assessment_ids
        ]
        syllabus_context = ""
        notes_chunks_used = 0
        if notes_doc_ids:
            notes_res = (
                client.table("document_chunks")
                .select("content, page_number, document_id")
                .eq("unit_code", payload.unit_code)
                .in_("document_id", notes_doc_ids)
                .order("document_id")
                .order("page_number")
                .limit(80)
                .execute()
            )
            available_note_chunks = [
                chunk for chunk in (notes_res.data or [])
                if str(chunk.get("content") or "").strip()
            ]
            if len(available_note_chunks) > 12:
                note_indexes = [
                    round(index * (len(available_note_chunks) - 1) / 11)
                    for index in range(12)
                ]
                available_note_chunks = [available_note_chunks[index] for index in note_indexes]
            notes_budget = 7600
            for chunk in available_note_chunks:
                content = str(chunk.get("content") or "").strip()
                if not content or notes_budget <= 0:
                    continue
                excerpt = content[:min(850, notes_budget)]
                document = documents_by_id.get(str(chunk.get("document_id")), {})
                title = document.get("title") or "Course notes"
                syllabus_context += (
                    f"\n[COURSE NOTES: {title}, page {chunk.get('page_number') or 1}]\n"
                    f"{excerpt}\n"
                )
                notes_budget -= len(excerpt)
                notes_chunks_used += 1
                if notes_chunks_used >= 12:
                    break

        if not syllabus_context.strip():
            raise HTTPException(
                status_code=422,
                detail=f"No indexed course notes were found for {payload.unit_code}. Upload or index this unit's notes before generating a grounded paper."
            )
    except HTTPException:
        raise
    except Exception as context_error:
        logger.exception("Could not load unit materials for exam simulation")
        raise HTTPException(
            status_code=503,
            detail="Course materials could not be loaded right now. Please try again shortly."
        ) from context_error

    target_total_marks = 50 if is_cat else 100
    target_time = "1 HOUR 30 MINUTES" if is_cat else "2 HOURS"
    requested_sample_kind = "CAT" if is_cat else "final examination"
    matching_sample_instruction = (
        f"Matching {requested_sample_kind} samples are available. Follow their actual marks, duration, question count, "
        "section arrangement, compulsory/elective rules, and mark distribution. If multiple papers disagree, follow "
        "the most consistent recent pattern."
        if matching_samples_used else
        f"No matching {requested_sample_kind} paper was found. Use the other assessment samples only for course phrasing "
        "and depth, not for marks or structure. Use the fallback total of {target_total_marks} marks and {target_time}."
        if assessment_samples_used else
        f"No past assessment sample was found. Use the fallback total of {target_total_marks} marks and {target_time}."
    )

    previous_questions: List[str] = []
    previous_papers_considered = 0
    recent_papers: List[Dict[str, Any]] = []
    try:
        exam_collection = get_mock_exams_collection()
        recent_papers = await exam_collection.find(
            {"unit_code": payload.unit_code, "created_by": user.get("id")}
        ).sort("created_at", -1).limit(4).to_list(length=4)
    except Exception as history_error:
        logger.warning("Could not load recent generated-paper history for novelty checks: %s", history_error)
    known_paper_ids = {str(paper.get("_id")) for paper in recent_papers if paper.get("_id")}
    recent_papers.extend(
        paper
        for paper in LIVE_EXAM_REGISTRY.values()
        if paper.get("unit_code") == payload.unit_code
        and paper.get("created_by") == user.get("id")
        and (not paper.get("_id") or str(paper.get("_id")) not in known_paper_ids)
    )
    for paper in recent_papers:
        prior_questions = extract_exam_question_texts(paper.get("exam_data") or {})
        if prior_questions:
            previous_papers_considered += 1
            previous_questions.extend(prior_questions)
    previous_questions = previous_questions[-40:]

    previous_question_context = "\n".join(
        f"- {question[:320]}" for question in previous_questions[-24:]
    ) or "No prior generated questions are available."
    sample_context = sample_exam_context.strip() or "No relevant uploaded assessment papers were found."

    sys_inst = f"""You are an experienced university examiner for [{payload.unit_code}: {unit_name}].
Course lecturer: {lecturer}. Assessment type: {exam_type}.

ASSESSMENT DESIGN:
- {matching_sample_instruction}
- Use the indexed course notes as the authoritative source of examinable content. Do not invent topics outside those notes.
- Use the uploaded papers to learn this unit's local phrasing, depth, notation, section conventions, and marks. Do not copy any question verbatim.
- Cover distinct syllabus outcomes across the paper. Questions may be related, but each main question must test a different concept, application, or cognitive task.
- Avoid repeated prompts, paraphrases, and repeated answer patterns within this paper and against the recent-question list. Mix suitable recall, explanation, application, analysis, comparison, evaluation, and quantitative work according to the discipline and actual notes; do not force question types that do not fit.
- Each question's sub-question marks must add up exactly to that question's total_marks. Marks across selectable questions may exceed the paper total only when the instructions clearly describe optional questions.
- When answers are requested, provide accurate, mark-proportionate marking points. Show complete intermediate work for calculations and evidence/reasoning for essays or applied questions. Do not invent citations; refer only to the supplied note or paper titles/pages.
- Format equations in KaTeX-compatible LaTeX where useful. Do not add code unless the course notes make programming or implementation directly relevant.
- Return only a valid JSON object: no markdown fences or commentary."""

    user_prompt_base = f"""Create a fresh, realistic {exam_type} for {payload.unit_code}: {unit_name}.
Difficulty: {difficulty}
Include model answers: {str(payload.include_answers).lower()}

UNIT-SPECIFIC ASSESSMENT SAMPLES:
{sample_context}

INDEXED COURSE NOTES (prioritize these topics and terminology):
{syllabus_context}

RECENT PAPERS GENERATED FOR THIS STUDENT — DO NOT REPEAT OR PARAPHRASE THESE QUESTIONS:
{previous_question_context}

Return JSON with these fields and types:
- unit_code, unit_name, academic_year, semester, time_allowed, instructions: strings
- total_marks: positive number matching the selected paper format
- questions: non-empty array of objects with question_number (string), is_compulsory (boolean),
  total_marks (positive number), stem (string), and sub_questions (non-empty array)
- each sub-question must have label (string), text (string), marks (positive number), and citation (string)
- include model_answer (string) only when requested; otherwise omit model_answer

The paper must be complete, internally consistent, grounded in the notes, and materially different from every listed recent question.
"""

    exam_data: Optional[Dict[str, Any]] = None
    final_errors: List[str] = []
    for attempt in range(2):
        feedback = ""
        if final_errors:
            feedback = (
                "\n\nCORRECTION REQUIRED: Your previous draft did not pass quality checks:\n- "
                + "\n- ".join(final_errors)
                + "\nGenerate a fully corrected, distinct paper. Do not explain the correction."
            )
        try:
            raw_response = await rag_router.generate_text(
                sys_inst,
                user_prompt_base + feedback,
                max_tokens=7000
            )
        except Exception as ai_error:
            logger.warning("RAG exam generation failed; trying native Gemini fallback: %s", ai_error)
            try:
                from app.core.native_client import generate_gemini_content
                raw_response = generate_gemini_content(sys_inst, user_prompt_base + feedback)
            except Exception as fallback_error:
                logger.exception("All exam generation providers failed")
                raise HTTPException(
                    status_code=502,
                    detail="The exam generation service is temporarily unavailable. Please try again."
                ) from fallback_error

        clean_json = str(raw_response or "").strip()
        if clean_json.startswith("```"):
            clean_json = clean_json[3:].strip()
            if clean_json.lower().startswith("json"):
                clean_json = clean_json[4:].strip()
            if clean_json.endswith("```"):
                clean_json = clean_json[:-3].strip()
        try:
            candidate = json.loads(clean_json.strip())
        except (TypeError, ValueError) as parse_error:
            final_errors = ["The response was not valid JSON."]
            logger.warning("Exam generator returned invalid JSON: %s", parse_error)
            continue

        final_errors = validate_exam_data(
            candidate,
            payload.unit_code,
            payload.include_answers,
            expected_total_marks=None if matching_samples_used else target_total_marks,
        )
        if not final_errors:
            duplicate_errors = find_duplicate_question_pairs(candidate, previous_questions)
            final_errors.extend(duplicate_errors)
        if not final_errors:
            exam_data = candidate
            break

    if exam_data is None:
        logger.warning("Exam generation failed structural or novelty validation: %s", final_errors)
        raise HTTPException(
            status_code=502,
            detail="A complete, distinct paper could not be generated. Please retry; no partial paper was saved."
        )

    exam_data["unit_name"] = unit_name
    exam_data["unit_code"] = payload.unit_code
    if not payload.include_answers:
        for question in exam_data.get("questions", []):
            for sub_question in question.get("sub_questions", []):
                sub_question.pop("model_answer", None)
    generation_meta = {
        "assessment_samples_used": assessment_samples_used,
        "matching_assessment_samples_used": matching_samples_used,
        "course_note_chunks_used": notes_chunks_used,
        "previous_papers_considered": previous_papers_considered,
    }

    # Store exam in in-memory registry and MongoDB
    exam_id_str = str(uuid.uuid4())
    doc = {
        "_id": exam_id_str,
        "unit_code": payload.unit_code,
        "difficulty": difficulty,
        "exam_type": exam_type,
        "exam_data": exam_data,
        "generation_meta": generation_meta,
        "created_by": user.get("id"),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "is_completed": False
    }
    LIVE_EXAM_REGISTRY[exam_id_str] = doc
    try:
        col = get_mock_exams_collection()
        if col is not None:
            res = await asyncio.wait_for(col.insert_one(dict(doc)), timeout=3.0)
            if res and res.inserted_id:
                doc["_id"] = str(res.inserted_id)
                LIVE_EXAM_REGISTRY[str(res.inserted_id)] = doc
    except Exception as mongo_err:
        logger.warning(f"MongoDB storage fallback: {mongo_err}")
    return {"status": "success", "exam": doc}


@router.get("/mock-exams/{exam_id}/pdf")
async def download_mock_exam_pdf(exam_id: str, include_answers: bool = True):
    """
    Renders and streams a complete, high-resolution, color-coded PDF of the simulated examination paper.
    """
    exam = LIVE_EXAM_REGISTRY.get(exam_id)
    if not exam:
        col = get_mock_exams_collection()
        try:
            exam = await col.find_one({"_id": ObjectId(exam_id)})
        except Exception:
            pass
        if not exam:
            try:
                exam = await col.find_one({"_id": exam_id})
            except Exception:
                pass
    if not exam:
        raise HTTPException(status_code=404, detail="Mock exam not found.")

    exam_data = exam.get("exam_data")
    if not exam_data:
        raise HTTPException(status_code=400, detail="Exam does not contain structured question data.")

    pdf_bytes = build_simulated_exam_pdf(exam_data, include_answers=include_answers)
    unit_code = exam_data.get("unit_code", "UON").replace(" ", "_")
    ans_flag = "With_Answers" if include_answers else "Questions_Only"
    filename = f"UoN_{unit_code}_Exam_Simulation_{ans_flag}.pdf"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )


# --- Revision Question & Answer Companion Subsystem ---

@router.post("/revision-qa/generate")
async def generate_revision_qa(payload: RevisionQAGenerateRequest):
    """
    Takes any revision question fed by the student, grounds it strictly in notes/prescribed texts,
    and returns a structured model answer, marking scheme, lecturer traps, and generates a downloadable PDF.
    Guaranteed zero-downtime execution.
    """
    client = get_supabase_admin_client()
    try:
        unit_res = client.table("units").select("name, lecturer").eq("code", payload.unit_code).execute()
        unit_name = unit_res.data[0]["name"] if unit_res.data else "Academic Unit"
    except Exception:
        unit_name = "Academic Unit"

    # RAG vector retrieval for this question
    emb_res = embedding_service.embed_query(payload.question)
    query_vector = emb_res.get("embedding", [])
    
    context_chunks = []
    citations = []
    if query_vector:
        try:
            match_res = client.rpc("match_document_chunks", {
                "query_embedding": query_vector,
                "match_count": 5,
                "filter_unit_code": payload.unit_code
            }).execute()
            if match_res.data:
                for c in match_res.data:
                    context_chunks.append(f"[{c.get('document_title', 'Notes')} | p.{c.get('page_number', 1)}]: {c.get('chunk_text', '')}")
                    citations.append({
                        "document_title": c.get("document_title", "Notes"),
                        "page_number": c.get("page_number", 1)
                    })
        except Exception as e:
            logger.warning(f"Vector search failed: {e}")

    notes_context_block = "\n\n".join(context_chunks) if context_chunks else f"Use standard University of Nairobi curriculum for {payload.unit_code}: {unit_name}."

    sys_inst = (
        f"You are the top subject-matter professor for University of Nairobi [{payload.unit_code}: {unit_name}]. "
        "A student has fed a revision question. You must provide an authoritative, step-by-step model solution, "
        "a point-by-point marking rubric, and warn them about common exam traps. "
        "Strict rule: Return pure JSON only."
    )

    user_p = f"""REVISION QUESTION FED BY STUDENT:
"{payload.question}"

TARGET MARKS: {payload.target_marks} Marks
UNIT: {payload.unit_code} - {unit_name}

GROUNDING LECTURE NOTES & TEXTBOOK CHUNKS:
{notes_context_block}

Return a valid JSON object matching this schema:
{{
  "unit_code": "{payload.unit_code}",
  "unit_name": "{unit_name}",
  "topic": "{payload.topic or 'Exam Revision Problem'}",
  "question": "{payload.question.replace('\"', '')}",
  "model_answer": "Complete step-by-step academic proof, definitions, architectural trade-offs, and clear solutions meeting full {payload.target_marks}-mark expectations.",
  "marking_rubric": [
    {{"marks": "3 Marks", "criterion": "Precise academic definition and foundational formula."}},
    {{"marks": "6 Marks", "criterion": "Step-by-step mathematical derivation or architectural mechanism."}},
    {{"marks": "3 Marks", "criterion": "Critical analysis of edge cases or trade-offs."}},
    {{"marks": "3 Marks", "criterion": "Correct final conclusions and real-world application."}}
  ],
  "common_pitfalls": "Key traps: 1. Confusing X with Y. 2. Forgetting boundary conditions. 3. Omitting state transition diagrams.",
  "citations": [
    {{"document_title": "{unit_name} Lecture Slides", "page_number": 1}}
  ]
}}
"""
    try:
        raw_response = await rag_router.generate_text(sys_inst, user_p)
    except Exception as ai_err:
        logger.warning(f"RAG router generate_text failed: {ai_err}, using native Gemini fallback")
        from app.core.native_client import generate_gemini_content
        raw_response = generate_gemini_content(sys_inst, user_p)
    clean_json = raw_response.strip()
    if clean_json.startswith("```json"):
        clean_json = clean_json[7:]
    if clean_json.startswith("```"):
        clean_json = clean_json[3:]
    if clean_json.endswith("```"):
        clean_json = clean_json[:-3]
    clean_json = clean_json.strip()

    try:
        qa_data = json.loads(clean_json)
        if citations:
            qa_data["citations"] = citations
    except Exception as e:
        logger.warning(f"Could not parse QA JSON: {e}")
        qa_data = {
            "unit_code": payload.unit_code,
            "unit_name": unit_name,
            "topic": payload.topic or "Revision Problem",
            "question": payload.question,
            "model_answer": raw_response,
            "marking_rubric": [{"marks": f"{payload.target_marks} Marks", "criterion": "Comprehensive technical coverage."}],
            "common_pitfalls": "Avoid vague answers; quote exact definitions and proofs.",
            "citations": citations
        }

    # Generate PDF in memory immediately
    pdf_bytes = build_revision_qa_pdf(qa_data)
    pdf_b64 = base64.b64encode(pdf_bytes).decode("utf-8")

    return {
        "status": "success",
        "qa_data": qa_data,
        "pdf_base64": pdf_b64
    }


@router.post("/mock-exams/evaluate")
@limiter.limit("15/minute")
async def evaluate_mock_exam(request: Request, payload: MockExamEvaluateRequest):
    """
    Evaluates student's submitted answers against the UoN marking rubric and saves evaluation to MongoDB.
    """
    col = None
    try:
        col = get_mock_exams_collection()
    except Exception:
        pass

    exam = LIVE_EXAM_REGISTRY.get(payload.exam_id)
    if not exam and col is not None:
        try:
            exam = await col.find_one({"_id": payload.exam_id})
        except Exception:
            exam = None
    if not exam and col is not None and len(payload.exam_id) == 24:
        try:
            exam = await col.find_one({"_id": ObjectId(payload.exam_id)})
        except Exception:
            exam = None

    if exam:
        paper_content = exam.get('paper_markdown')
        if not paper_content and exam.get('exam_data'):
            paper_content = json.dumps(exam.get('exam_data'), indent=2)
        unit_code = exam.get('unit_code', 'SCS Unit')
    else:
        paper_content = "Comprehensive University Examination Assessment"
        unit_code = "SCS Unit"

    sys_inst = f"You are a rigorous UoN Computer Science Lecturer grading a student's final exam script for [{unit_code}]."
    user_p = f"""EXAM PAPER:
{paper_content}

STUDENT'S SUBMITTED ANSWERS:
{payload.student_submission}

EVALUATION RUBRIC:
1. Academic Definitions (Correct technical vocabulary)
2. Diagrammatic / Structural Accuracy (Architecture & UML)
3. Step-by-Step Proofs & Calculations
4. Trade-Off Analysis & Critical Insight

OUTPUT:
- Total Score: (e.g. 58/70)
- Grade: (First Class / Upper Second / Lower Second / Fail)
- Question-by-Question Marking Breakdown
- Actionable Corrections to secure an A in the real exam
"""
    evaluation_text = await rag_router.generate_text(sys_inst, user_p)
    try:
        await col.update_one(
            {"_id": payload.exam_id},
            {"$set": {
                "student_submission": payload.student_submission,
                "evaluation_markdown": evaluation_text,
                "evaluated_at": datetime.now(timezone.utc).isoformat(),
                "is_completed": True
            }},
            upsert=True
        )
    except Exception as me:
        logger.warning(f"Could not update exam evaluation in MongoDB: {me}")
    return {"status": "evaluated", "evaluation": evaluation_text}


@router.get("/briefings/today")
def get_today_briefing(authorization: Optional[str] = Header(None)):
    """Fetches today's morning briefing for authenticated scholars."""
    user = get_user_from_header(authorization)
    if not user:
        raise HTTPException(
            status_code=401,
            detail="Authentication required to view daily briefing notes. Please sign in."
        )
    client = get_supabase_admin_client()
    res = client.table("daily_briefings").select("*").order("created_at", desc=True).limit(1).execute()
    if res.data:
        return {"briefing": res.data[0]}
    return {"briefing": None, "message": "No briefing generated yet today."}


@router.post("/briefings/trigger-now")
async def trigger_briefing_now(background_tasks: BackgroundTasks, authorization: Optional[str] = Header(None)):
    """Manual test trigger for the 3 AM Abstractor."""
    user = get_user_from_header(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required.")
    background_tasks.add_task(run_nightly_abstraction_job)
    return {"status": "accepted", "message": "3 AM Abstractor job initiated in background."}


@router.post("/briefings/dispatch-to-me")
@limiter.limit("5/minute")
async def dispatch_briefing_to_scholar(
    request: Request,
    authorization: Optional[str] = Header(None)
):
    """
    Sends today's in-depth academic study notes directly to the authenticated scholar's email.
    """
    user = get_user_from_header(authorization)
    if not user or not user.get("email"):
        raise HTTPException(status_code=401, detail="Authentication required to receive personal email notes.")

    client = get_supabase_admin_client()
    try:
        prof_res = client.table("profiles").select("enrolled_units").eq("id", user["id"]).execute()
        enrolled_units = (prof_res.data[0].get("enrolled_units") if prof_res.data else []) or []
    except Exception:
        enrolled_units = []

    res = await send_briefing_to_email(target_email=user["email"], unit_codes=enrolled_units)
    return res


@router.post("/past-papers/analyze")
@limiter.limit("15/minute")
async def analyze_past_paper_trends(request: Request, payload: PastPaperAnalyzeRequest):
    """
    Predict & Trend Engine: Analyzes recurring exam themes and question frequency,
    strictly grounded in the unit's indexed documents, lecture slides, and past papers.
    """
    client = get_supabase_admin_client()
    syllabus_context = ""
    unit_name = payload.unit_code
    try:
        u_info = client.table("units").select("name,lecturer").eq("code", payload.unit_code.upper()).maybe_single().execute()
        if u_info and u_info.data:
            unit_name = u_info.data.get("name", payload.unit_code)

        chunks_res = client.table("document_chunks").select("content, page_number, slide_title, metadata").eq("unit_code", payload.unit_code.upper()).limit(12).execute()
        if chunks_res and chunks_res.data:
            for idx, c in enumerate(chunks_res.data[:8]):
                doc_name = (c.get("metadata") or {}).get("file_name", f"{payload.unit_code} Course Notes")
                syllabus_context += f"\n[SOURCE {idx+1}: {doc_name} (Page {c.get('page_number', 1)})]\n{c.get('content', '')[:400]}\n"
    except Exception as ce:
        logger.warning(f"Error fetching syllabus context for past papers analysis: {ce}")

    is_math = any(term in payload.unit_code.lower() for term in ["sma", "calculus", "math", "algebra"])

    system_inst = f"""You are the senior university chief examiner for course unit [{payload.unit_code}: {unit_name}].
STRICT GROUNDING & ZERO-HALLUCINATION DIRECTIVE:
1. Base all topic frequencies, exam predictions, and revision checklists STRICTLY on the actual syllabus and past examination excerpts provided below for [{payload.unit_code}].
2. NEVER mention or mix topics from other unrelated university courses. Focus 100% on {unit_name}.
3. Format ALL mathematical formulas, hardware equations, and performance laws in clean KaTeX-compatible LaTeX: wrap display formulas in '$$ ... $$' on their own lines and inline variables in '$ ... $'. NEVER output raw unwrapped LaTeX or wrap formulas in backticks. {"Use rigorous mathematical notation and full derivations." if is_math else "Provide Mermaid diagrams ('```mermaid ... ```') where applicable."}
"""

    user_p = f"""Analyze examination trends and recurring themes for [{payload.unit_code}: {unit_name}].

Grounding Course Materials & Past Exam Excerpts:
{syllabus_context if syllabus_context.strip() else f"Prescribed University syllabus for {payload.unit_code}: {unit_name}."}

Provide a structured, highly actionable examination breakdown:
# 📈 Examination Trend Predictor — {payload.unit_code}: {unit_name}

## 🎯 1. High-Probability Examination Themes (Ranked by Frequency)
(Provide a table with Columns: Rank | Core Topic | Typical Marks | Recurrence Likelihood)

## 📝 2. Compulsory Section A Question Forecast
(Predict the exact 3 to 4 fundamental questions likely to appear in the 30-mark compulsory Section A)

## ⚠️ 3. Common Student Pitfalls & Examiner Marking Gotchas
(Highlight exact conceptual mistakes that cause students to lose marks on this unit)

## 📐 4. High-Yield Formula & Theorem Revision Checklist
(Provide the critical formulas, theorems, or architectural laws students must master before sitting this paper)
"""
    analysis = await rag_router.generate_text(system_inst, user_p)
    return {"unit_code": payload.unit_code, "analysis": analysis}


@router.post("/past-papers/solve")
@limiter.limit("15/minute")
async def solve_past_paper_question(request: Request, payload: PastPaperSolveRequest):
    """
    Model Marking Scheme Solver: drafts answers formatted as university lecturers award marks,
    grounded in the course syllabus with zero hallucinations.
    """
    client = get_supabase_admin_client()
    retrieved_context = ""
    unit_name = payload.unit_code
    try:
        u_info = client.table("units").select("name,lecturer").eq("code", payload.unit_code.upper()).maybe_single().execute()
        if u_info and u_info.data:
            unit_name = u_info.data.get("name", payload.unit_code)

        terms = [w.strip() for w in payload.question.replace("?", "").replace(",", "").replace(".", "").split() if len(w) > 3][:3]
        for term in terms:
            kw_res = client.table("document_chunks").select("content, page_number, metadata").eq("unit_code", payload.unit_code.upper()).ilike("content", f"%{term}%").limit(4).execute()
            if kw_res and kw_res.data:
                for idx, c in enumerate(kw_res.data):
                    doc_name = (c.get("metadata") or {}).get("file_name", "Course Document")
                    retrieved_context += f"\n[SOURCE: {doc_name} p.{c.get('page_number', 1)}]\n{c.get('content', '')[:350]}\n"
                break
    except Exception as ce:
        logger.warning(f"Error retrieving context for past paper solve: {ce}")

    is_math = any(term in payload.unit_code.lower() for term in ["sma", "calculus", "math", "algebra"])

    system_inst = f"""You are an elite University Lecturer and Chief Examiner evaluating an examination question for [{payload.unit_code}: {unit_name}].
STRICT ZERO-HALLUCINATION & RIGOROUS MARKING DIRECTIVE:
1. Ground the solution strictly in the university syllabus for [{payload.unit_code}].
2. For mathematics, calculus, and algorithms:
   - State the governing rule, theorem, or formula explicitly at the start.
   - For integration by parts or substitution: state variables clearly (e.g. Let u = ..., dv = ... => du = ..., v = ...).
   - Show EVERY intermediate algebraic and simplification step line-by-line without skipping steps.
   - For definite integrals, show limit substitution explicitly before giving the final value.
   - Indefinite integrals must include '+ C'.
   - Format ALL formulas in standard LaTeX math: wrap display equations in '$$ ... $$' and inline expressions in '$ ... $'.
   - NEVER output raw backslashes without dollar delimiters.
3. For software and systems questions, include a clean Mermaid architecture or flow diagram (```mermaid ... ```).
"""

    user_p = f"""Total Marks: {payload.marks}

QUESTION:
{payload.question}

Syllabus Context from Course Documents:
{retrieved_context if retrieved_context.strip() else f"Course materials for {payload.unit_code}: {unit_name}."}

Provide the Model Answer formatted strictly matching university lecturer marking schemes:

# 📋 Model Marking Scheme & Complete Solution ({payload.marks} Marks)

## 📌 1. Academic Definition & Core Principles (2-3 Marks)
(Precise academic definition, syllabus scope, and foundational laws)

## {"📐 2. Formula, Theorem & Variable Setup" if is_math else "🏗️ 2. Architectural Diagram / Schema"} (3-4 Marks)
({"State explicit formulas, substitutions, and boundary conditions" if is_math else "Provide a clean Mermaid diagram illustrating the underlying system or flow"})

## ⚡ 3. Step-by-Step Technical Working / Proof / Derivation (6-8 Marks)
(Show all working line-by-line with complete algebraic or procedural details)

## ⚖️ 4. Critical Evaluation, Edge Cases & Verification (2-3 Marks)
(Discuss boundary conditions, common exam traps, and mark-allocation tips)
"""
    model_answer = await rag_router.generate_text(system_inst, user_p, max_tokens=4500)
    return {"unit_code": payload.unit_code, "model_answer": model_answer}


@router.post("/weakness/log")
def log_student_weakness(payload: LogWeaknessRequest):
    """Records a weak topic to feed into the 3 AM Abstractor's morning drill."""
    client = get_supabase_admin_client()
    res = client.table("weakness_logs").insert({
        "unit_code": payload.unit_code,
        "topic_name": payload.topic_name,
        "error_pattern": payload.error_pattern,
        "difficulty_score": payload.difficulty_score,
        "is_resolved": False
    }).execute()
    return {"status": "logged", "record": res.data}


# --- Professor Deep Teaching & Abstraction Subsystem ---

@router.get("/professor/stages")
def get_professor_stages():
    """Returns the pedagogical stage definitions for the 5-chunk Socratic journey."""
    return {"stages": PEDAGOGICAL_STAGES}


@router.post("/professor/teach")
async def teach_professor_chunk(payload: ProfessorTeachRequest):
    """
    Delivers a deep, first-principles academic lecture chunk for any hard topic or ingested document.
    Refuses superficial summaries: provides mechanical traces, ASCII memory diagrams, exam gotchas,
    and Socratic checkpoints.
    """
    try:
        result = await professor_service.teach_chunk(
            unit_code=payload.unit_code,
            topic=payload.topic or "",
            document_id=payload.document_id,
            chunk_index=payload.chunk_index,
            student_response=payload.student_response,
            explain_deeper=payload.explain_deeper
        )
        return {"status": "success", "data": result}
    except Exception as e:
        logger.error(f"Error in professor teach endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/professor/document/{document_id}/syllabus")
async def get_document_syllabus(document_id: str):
    """
    Parses an entire uploaded book, slide deck, or past paper from page 1 to the end,
    organizing all slides into coherent, sequential Lesson Batches.
    """
    try:
        syllabus = await professor_course_service.get_document_syllabus(document_id)
        return {"status": "success", "data": syllabus}
    except Exception as e:
        logger.error(f"Error generating document syllabus: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/professor/document/{document_id}/slide/{page_number}")
async def get_individual_slide(document_id: str, page_number: int):
    """
    Returns the exact raw extracted text and metadata of a single slide in < 50ms.
    """
    try:
        slide = await professor_course_service.get_slide_raw_content(document_id, page_number)
        return {"status": "success", "data": slide}
    except Exception as e:
        logger.error(f"Error fetching individual slide {page_number}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/professor/document/{document_id}/batch-raw")
async def get_batch_raw_content(
    document_id: str,
    start_page: int = Query(..., ge=1),
    end_page: int = Query(..., ge=1)
):
    """
    Returns the compiled raw extracted text of a range/batch of slides in < 50ms.
    """
    try:
        batch_raw = await professor_course_service.get_batch_raw_content(document_id, start_page, end_page)
        return {"status": "success", "data": batch_raw}
    except Exception as e:
        logger.error(f"Error fetching batch raw content {start_page}–{end_page}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/professor/document/{document_id}/slide-raw")
async def get_slide_raw_compat(
    document_id: str,
    page_number: int = Query(..., ge=1)
):
    """
    Compatibility alias: frontend calls /slide-raw?page_number=N.
    Delegates to get_slide_raw_content (same as /slide/{page_number}).
    """
    try:
        slide = await professor_course_service.get_slide_raw_content(document_id, page_number)
        return {"status": "success", "data": slide}
    except Exception as e:
        logger.error(f"Error fetching slide-raw for page {page_number}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/professor/document/lesson")
async def teach_document_lesson(payload: ProfessorLessonRequest):
    """
    Delivers a full Professor Masterclass covering Slides start_page to end_page.
    Teaches in MORE DETAIL than the slides themselves, unpacking mechanics, memory maps,
    C code, and University Section B exam problems.
    """
    try:
        lesson = await professor_course_service.teach_lesson_batch(
            document_id=payload.document_id,
            unit_code=payload.unit_code,
            start_page=payload.start_page,
            end_page=payload.end_page,
            custom_focus=payload.custom_focus
        )
        return {"status": "success", "data": lesson}
    except Exception as e:
        logger.error(f"Error teaching document lesson: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/professor/document/ask")
async def ask_professor_about_lesson(payload: ProfessorAskRequest):
    """
    Interactive Professor Office Hours: Answers student doubts specifically grounded
    in the active lesson slide batch.
    """
    try:
        answer = await professor_course_service.ask_lesson_question(
            document_id=payload.document_id,
            unit_code=payload.unit_code,
            start_page=payload.start_page,
            end_page=payload.end_page,
            question=payload.question
        )
        return {"status": "success", "answer": answer}
    except Exception as e:
        logger.error(f"Error answering lesson question: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/professor/curriculum/search")
async def search_and_create_curriculum(payload: ProfessorSearchCurriculumRequest):
    """
    Retrieves matching textbook or slides across the unit for a concept query
    and constructs a lesson-by-lesson syllabus.
    """
    try:
        result = await professor_course_service.search_and_create_curriculum(
            unit_code=payload.unit_code,
            query=payload.query
        )
        return {"status": "success", "data": result}
    except Exception as e:
        logger.error(f"Error searching curriculum: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# --- Professor Voice Subsystem (Phase 1) ---

@router.get("/professor/voice/voices")
def get_professor_voices():
    """Returns available high-fidelity neural voices for professor lectures."""
    return {
        "status": "success",
        "default": professor_voice_service.default_voice,
        "voices": professor_voice_service.get_available_voices()
    }


@router.post("/professor/voice/synthesize")
async def synthesize_lecture_audio(payload: ProfessorVoiceSynthesizeRequest):
    """
    Synthesizes lecture text or generates an oral conversational script
    and returns high-fidelity neural MP3 audio.
    """
    try:
        content_to_speak = payload.text
        if payload.conversational_mode:
            content_to_speak = await professor_voice_service.generate_conversational_script(
                lecture_content=payload.text,
                unit_code=payload.unit_code or "Computer Science",
                start_page=payload.start_page or 1,
                end_page=payload.end_page or 1
            )

        audio_bytes = await professor_voice_service.synthesize_speech_bytes(
            text=content_to_speak,
            voice=payload.voice
        )
        return Response(
            content=audio_bytes,
            media_type="audio/mpeg",
            headers={"Content-Disposition": "inline; filename=professor_lecture.mp3"}
        )
    except Exception as e:
        logger.error(f"Error synthesizing lecture audio: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/professor/voice/stream-lecture")
async def stream_document_lecture_audio(
    document_id: str,
    start_page: int = Query(..., ge=1),
    end_page: int = Query(..., ge=1),
    voice: Optional[str] = None,
    conversational: bool = True
):
    """
    Direct GET streaming endpoint for HTML5 <audio src="..."> tag.
    Allows instant playback, scrub bar control, and lockscreen integration.
    """
    try:
        if start_page == end_page:
            slide_data = await professor_course_service.get_slide_raw_content(document_id, start_page)
            raw_text = slide_data.get("content", "")
        else:
            batch_data = await professor_course_service.get_batch_raw_content(document_id, start_page, end_page)
            raw_text = batch_data.get("content", "")

        client = get_supabase_admin_client()
        doc_res = client.table("documents").select("unit_code, title").eq("id", document_id).execute()
        unit_code = doc_res.data[0].get("unit_code", "Course") if doc_res.data else "Course"

        if conversational:
            spoken_script = await professor_voice_service.generate_conversational_script(
                lecture_content=raw_text,
                unit_code=unit_code,
                start_page=start_page,
                end_page=end_page
            )
        else:
            spoken_script = raw_text

        audio_bytes = await professor_voice_service.synthesize_speech_bytes(
            text=spoken_script,
            voice=voice
        )
        return Response(
            content=audio_bytes,
            media_type="audio/mpeg",
            headers={
                "Content-Disposition": "inline; filename=lecture.mp3",
                "Cache-Control": "public, max-age=3600"
            }
        )
    except Exception as e:
        logger.error(f"Error streaming lecture audio: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/professor/voice/ask")
async def ask_professor_voice(payload: ProfessorVoiceAskRequest):
    """
    Interactive Voice Office Hours: Student speaks a doubt,
    Professor answers conversationally and returns both spoken answer audio & text.
    """
    try:
        answer_text = await professor_course_service.ask_lesson_question(
            document_id=payload.document_id,
            unit_code=payload.unit_code,
            start_page=payload.start_page,
            end_page=payload.end_page,
            question=payload.question
        )

        audio_bytes = await professor_voice_service.synthesize_speech_bytes(
            text=answer_text,
            voice=payload.voice
        )
        audio_base64 = base64.b64encode(audio_bytes).decode("utf-8")

        return {
            "status": "success",
            "question": payload.question,
            "answer_text": answer_text,
            "audio_base64": f"data:audio/mpeg;base64,{audio_base64}"
        }
    except Exception as e:
        logger.error(f"Error in voice office hours: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/account")
@limiter.limit("5/minute")
async def delete_user_account(request: Request, authorization: Optional[str] = Header(None)):
    """
    Permanently deletes a student user account, all their uploaded notes/documents,
    and associated revision history from Supabase in accordance with GDPR/DPA right to be forgotten.
    """
    user = get_user_from_header(authorization)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required to delete account.")
    
    user_id = user["id"]
    client = get_supabase_admin_client()

    try:
        # 1. Purge all user uploaded documents & chunks
        user_docs = client.table("documents").select("id").eq("uploaded_by", user_id).execute()
        if user_docs.data:
            doc_ids = [d["id"] for d in user_docs.data]
            for d_id in doc_ids:
                client.table("document_chunks").delete().eq("document_id", d_id).execute()
            client.table("documents").delete().eq("uploaded_by", user_id).execute()

        # 2. Purge user weakness logs
        try:
            client.table("weakness_logs").delete().eq("user_id", user_id).execute()
        except Exception:
            pass

        # 3. Purge user profile record
        try:
            client.table("profiles").delete().eq("id", user_id).execute()
        except Exception:
            pass

        # 4. Delete user authentication identity from Supabase Auth
        try:
            client.auth.admin.delete_user(user_id)
        except Exception as auth_err:
            logger.warning(f"Could not delete user from Supabase Auth admin API: {auth_err}")

        logger.info(f"Successfully purged account and all personal data for user {user_id}")
        return {
            "status": "success",
            "message": "Account and all associated personal documents permanently deleted."
        }
    except Exception as e:
        logger.error(f"Error deleting user account: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to delete account: {str(e)}")


@router.get("/admin/backup")
@limiter.limit("5/minute")
async def export_database_backup(request: Request):
    """
    Generates a full JSON snapshot of units, documents, timetable slots, profiles,
    and MongoDB chat transcripts for disaster recovery auditing.
    """
    client = get_supabase_admin_client()
    try:
        units_res = client.table("units").select("*").execute()
        docs_res = client.table("documents").select("id, unit_code, title, page_count, is_processed, storage_url, uploaded_at").execute()
        slots_res = client.table("timetable_slots").select("*").execute()
        profiles_res = client.table("profiles").select("id, email, full_name, role, created_at").execute()

        # MongoDB Transcripts count / sample
        transcripts_count = 0
        try:
            col = get_chat_transcripts_collection()
            transcripts_count = await col.count_documents({})
        except Exception:
            pass

        backup_payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "metadata": {
                "system": "EduRAG Scholar",
                "environment": "production",
                "units_count": len(units_res.data or []),
                "documents_count": len(docs_res.data or []),
                "timetable_slots_count": len(slots_res.data or []),
                "profiles_count": len(profiles_res.data or []),
                "mongo_transcripts_count": transcripts_count
            },
            "tables": {
                "units": units_res.data or [],
                "documents": docs_res.data or [],
                "timetable_slots": slots_res.data or [],
                "profiles": profiles_res.data or []
            }
        }
        return backup_payload
    except Exception as e:
        logger.error(f"Error generating database backup snapshot: {e}")
        raise HTTPException(status_code=500, detail=str(e))
