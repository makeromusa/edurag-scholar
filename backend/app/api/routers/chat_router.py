import asyncio
import base64
import io
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional

import fitz
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.agents.rag_router import rag_router
from app.core.auth import require_user
from app.core.database import get_supabase_admin_client
from app.core.limiter import limiter
from app.core.mongodb import get_chat_transcripts_collection

logger = logging.getLogger(__name__)
router = APIRouter()


class ChatRequest(BaseModel):
    unit_code: str
    query: str
    session_id: Optional[str] = None
    deep_search: bool = False
    similarity_threshold: float = 0.58
    image_base64: Optional[str] = None
    attached_file_base64: Optional[str] = None
    attached_file_name: Optional[str] = None


class LogWeaknessRequest(BaseModel):
    user_id: Optional[str] = None
    unit_code: str
    topic_name: str
    error_pattern: Optional[str] = None
    difficulty_score: int = 3


def _extract_attachment_context(
    attached_file_base64: Optional[str],
    attached_file_name: Optional[str],
    existing_image_b64: Optional[str],
) -> tuple[Optional[str], Optional[str]]:
    """Decode and extract text or image data from an optional chat attachment."""
    if not attached_file_base64:
        return None, existing_image_b64

    try:
        raw_b64 = attached_file_base64.split(",", 1)[1] if "," in attached_file_base64 else attached_file_base64
        file_bytes = base64.b64decode(raw_b64, validate=True)
        if len(file_bytes) > 20 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Attached file exceeds 20 MB size limit.")

        file_name = (attached_file_name or "").lower()
        if any(file_name.endswith(ext) for ext in [".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"]):
            return None, existing_image_b64 or raw_b64

        if file_name.endswith(".pdf"):
            if b"%PDF-" not in file_bytes[:1024]:
                raise HTTPException(status_code=400, detail="Invalid PDF attachment: missing %PDF- header.")
            doc = fitz.open(stream=file_bytes, filetype="pdf")
            pages_text = []
            for idx, page in enumerate(doc):
                if idx >= 20:
                    pages_text.append("... [Remaining pages omitted for context limits]")
                    break
                txt = page.get_text()
                if txt.strip():
                    pages_text.append(f"--- Page {idx + 1} ---\n{txt.strip()}")
            return "\n\n".join(pages_text), existing_image_b64

        if file_name.endswith(".docx"):
            try:
                import docx
                doc = docx.Document(io.BytesIO(file_bytes))
                return "\n".join(p.text for p in doc.paragraphs if p.text), existing_image_b64
            except Exception:
                return file_bytes.decode("utf-8", errors="ignore"), existing_image_b64

        return file_bytes.decode("utf-8", errors="replace"), existing_image_b64
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning(f"Failed to process attached document in chat: {exc}")
        raise HTTPException(
            status_code=400,
            detail="The attached file could not be processed. Check its format and try again.",
        ) from exc


@router.post("/chat")
@limiter.limit("30/minute")
async def chat_with_unit(
    request: Request,
    payload: ChatRequest,
    user: dict = Depends(require_user),
):
    """Unit-isolated RAG study chat supporting optional file/image attachments and web search."""
    attached_document_text, image_b64 = _extract_attachment_context(
        payload.attached_file_base64,
        payload.attached_file_name,
        payload.image_base64,
    )

    conversation_history = []
    if payload.session_id:
        try:
            col = get_chat_transcripts_collection()
            cursor = (
                col.find(
                    {
                        "session_id": payload.session_id,
                        "user_id": user["id"],
                        "unit_code": payload.unit_code,
                    },
                    {"query": 1, "answer": 1, "_id": 0},
                )
                .sort("created_at", -1)
                .limit(6)
            )
            recent_turns = await asyncio.wait_for(cursor.to_list(length=6), timeout=2.0)
            conversation_history = list(reversed(recent_turns))
        except Exception as hist_exc:
            logger.debug("Skipping chat history lookup for session %s: %s", payload.session_id, hist_exc)

    try:
        result = await rag_router.execute_query(
            unit_code=payload.unit_code,
            query=payload.query,
            deep_search=payload.deep_search,
            similarity_threshold=payload.similarity_threshold,
            image_base64=image_b64,
            attached_document_text=attached_document_text,
            attached_file_name=payload.attached_file_name,
            conversation_history=conversation_history,
        )
    except Exception as exc:
        logger.exception("Academic chat request failed for unit %s: %s", payload.unit_code, exc)
        raise HTTPException(
            status_code=502,
            detail="The academic response service is temporarily unavailable. Please retry shortly.",
        ) from exc

    answer = result.get("answer")
    if not isinstance(answer, str) or not answer.strip() or answer.startswith("⚠️"):
        logger.error("Academic chat provider returned no usable answer for unit %s", payload.unit_code)
        raise HTTPException(
            status_code=503,
            detail="No academic response provider is available right now. Please retry shortly.",
        )

    session_id = payload.session_id or str(uuid.uuid4())
    transcript_persisted = False
    try:
        col = get_chat_transcripts_collection()
        await col.insert_one({
            "session_id": session_id,
            "user_id": user["id"],
            "user_email": user.get("email"),
            "unit_code": payload.unit_code,
            "query": payload.query,
            "answer": result["answer"],
            "citations": result["citations"],
            "external_sources": result["external_sources"],
            "web_search_used": result["web_search_used"],
            "max_similarity": result["max_similarity"],
            "has_image": bool(image_b64),
            "attached_file_name": payload.attached_file_name,
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        transcript_persisted = True
    except Exception as exc:
        logger.exception("Failed to persist chat transcript for session %s: %s", session_id, exc)

    return {
        **result,
        "session_id": session_id,
        "transcript_persisted": transcript_persisted,
    }


@router.post("/weakness/log")
def log_student_weakness(payload: LogWeaknessRequest):
    """Record a weak topic for targeted revision in daily study briefings."""
    client = get_supabase_admin_client()
    res = client.table("weakness_logs").insert({
        "unit_code": payload.unit_code,
        "topic_name": payload.topic_name,
        "error_pattern": payload.error_pattern,
        "difficulty_score": payload.difficulty_score,
        "is_resolved": False,
    }).execute()
    return {"status": "logged", "record": res.data}


@router.delete("/account")
@limiter.limit("5/minute")
async def delete_user_account(request: Request, user: dict = Depends(require_user)):
    """Permanently delete a user's account, uploaded documents, and study logs."""
    user_id = user["id"]
    client = get_supabase_admin_client()

    try:
        user_docs = client.table("documents").select("id").eq("uploaded_by", user_id).execute()
        if user_docs.data:
            for d in user_docs.data:
                client.table("document_chunks").delete().eq("document_id", d["id"]).execute()
            client.table("documents").delete().eq("uploaded_by", user_id).execute()

        for table, col in [("weakness_logs", "user_id"), ("profiles", "id")]:
            try:
                client.table(table).delete().eq(col, user_id).execute()
            except Exception:
                pass

        try:
            client.auth.admin.delete_user(user_id)
        except Exception as auth_err:
            logger.warning(f"Could not delete user from Supabase Auth admin API: {auth_err}")

        logger.info(f"Purged account and personal data for user {user_id}")
        return {
            "status": "success",
            "message": "Account and all associated personal documents permanently deleted.",
        }
    except Exception as exc:
        logger.error(f"Error deleting user account: {exc}")
        raise HTTPException(status_code=500, detail=f"Failed to delete account: {exc}")


@router.get("/admin/backup")
@limiter.limit("5/minute")
async def export_database_backup(request: Request):
    """Export a JSON snapshot of core tables and MongoDB transcript counts."""
    client = get_supabase_admin_client()
    try:
        units_res = client.table("units").select("*").execute()
        docs_res = (
            client.table("documents")
            .select("id, unit_code, title, page_count, is_processed, storage_url, created_at")
            .execute()
        )
        slots_res = client.table("timetable_slots").select("*").execute()
        profiles_res = client.table("profiles").select("id, email, full_name, role, created_at").execute()

        transcripts_count = 0
        try:
            col = get_chat_transcripts_collection()
            transcripts_count = await col.count_documents({})
        except Exception:
            pass

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "metadata": {
                "system": "EduRAG Scholar",
                "environment": "production",
                "units_count": len(units_res.data or []),
                "documents_count": len(docs_res.data or []),
                "timetable_slots_count": len(slots_res.data or []),
                "profiles_count": len(profiles_res.data or []),
                "mongo_transcripts_count": transcripts_count,
            },
            "tables": {
                "units": units_res.data or [],
                "documents": docs_res.data or [],
                "timetable_slots": slots_res.data or [],
                "profiles": profiles_res.data or [],
            },
        }
    except Exception as exc:
        logger.error(f"Error generating database backup snapshot: {exc}")
        raise HTTPException(status_code=500, detail=str(exc))
