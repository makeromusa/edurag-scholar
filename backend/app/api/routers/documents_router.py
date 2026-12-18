import logging
import urllib.parse
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import RedirectResponse

from app.core.auth import require_user
from app.core.database import get_supabase_admin_client
from app.core.limiter import limiter
from app.ingestion.chunker import chunk_extracted_pages
from app.ingestion.embedder import embedding_service
from app.ingestion.extractor import extract_document_pages
from app.ingestion.security_validator import validate_file_security

logger = logging.getLogger(__name__)
router = APIRouter()

SUPABASE_STORAGE_BASE = "https://xccrkalsujefsghtuirp.supabase.co/storage/v1/object/public/course-documents"


@router.get("/documents")
@router.get("/documents/list")
def list_documents(unit_code: Optional[str] = None, user: dict = Depends(require_user)):
    """Return ingested documents for authenticated students."""
    try:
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
                "chunks_indexed": d.get("page_count", 0),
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
    """Redirect to the stored original course document."""
    client = get_supabase_admin_client()
    doc = client.table("documents").select("id, title, storage_url").eq("id", doc_id).execute()
    if not doc.data:
        raise HTTPException(status_code=404, detail="Document not found")
    storage_url = doc.data[0].get("storage_url")
    if storage_url and storage_url.startswith("http"):
        return RedirectResponse(url=storage_url)

    fallback_url = f"{SUPABASE_STORAGE_BASE}/{urllib.parse.quote(doc.data[0].get('title', ''))}"
    return RedirectResponse(url=fallback_url)


@router.get("/documents/{doc_id}/status")
def get_document_status(doc_id: str):
    """Check the processing and indexing status of an ingested document."""
    client = get_supabase_admin_client()
    doc = (
        client.table("documents")
        .select("id, unit_code, title, page_count, is_processed, uploaded_at")
        .eq("id", doc_id)
        .execute()
    )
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
        "chunks_indexed": chunks.count or 0,
    }


@router.delete("/documents/{doc_id}")
def delete_document(doc_id: str, user: dict = Depends(require_user)):
    """Delete an ingested document and purge its vector chunks from Supabase."""
    client = get_supabase_admin_client()
    user_id = user["id"]

    doc_res = client.table("documents").select("id, title, unit_code, uploaded_by").eq("id", doc_id).execute()
    if not doc_res.data:
        raise HTTPException(status_code=404, detail="Document not found")

    doc = doc_res.data[0]
    doc_owner = doc.get("uploaded_by")
    if doc_owner and user_id and doc_owner != user_id:
        raise HTTPException(status_code=403, detail="Permission denied. You can only delete documents you uploaded.")

    client.table("document_chunks").delete().eq("document_id", doc_id).execute()
    client.table("documents").delete().eq("id", doc_id).execute()

    logger.info(f"Purged document '{doc.get('title')}' ({doc_id}) and all vector chunks.")
    return {
        "status": "success",
        "message": f"Successfully deleted '{doc.get('title')}' and purged all vector embeddings.",
        "document_id": doc_id,
    }


@router.post("/documents/upload")
@limiter.limit("10/minute")
async def upload_document(
    request: Request,
    unit_code: str = Form(...),
    file: UploadFile = File(...),
    user: dict = Depends(require_user),
):
    """Ingest, chunk, embed, and index a course document (PDF, PPTX, or DOCX)."""
    client = get_supabase_admin_client()
    user_id = user["id"]
    file_bytes = await file.read()

    _, safe_file_name = validate_file_security(file_bytes, file.filename or "unknown_doc")
    file_name = safe_file_name
    file_type = "pdf" if file_name.endswith(".pdf") else "pptx" if file_name.endswith(".pptx") else "docx"
    document_id = None

    try:
        extracted_pages = extract_document_pages(file_bytes, file_name)
        if not extracted_pages:
            raise HTTPException(status_code=400, detail="No extractable text found in file.")

        doc_payload = {
            "unit_code": unit_code,
            "title": file_name,
            "file_type": file_type,
            "storage_url": f"local://{file_name}",
            "file_size_bytes": len(file_bytes),
            "page_count": len(extracted_pages),
            "uploaded_by": user_id,
            "is_processed": False,
        }
        try:
            doc_res = client.table("documents").insert(doc_payload).execute()
        except Exception as insert_err:
            logger.warning(f"Initial document insert failed ({insert_err}), checking profiles table...")
            if user_id:
                try:
                    prof = client.table("profiles").select("id").eq("id", user_id).execute()
                    if not prof.data:
                        client.table("profiles").insert({
                            "id": user_id,
                            "email": user.get("email") or "student@uon.ac.ke",
                            "full_name": (user.get("metadata") or {}).get("full_name") or "Student",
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

        raw_chunks = chunk_extracted_pages(extracted_pages, unit_code=unit_code, document_id=document_id)
        chunks = [c for c in raw_chunks if c.content and c.content.strip()]
        if not chunks:
            raise HTTPException(status_code=400, detail="Could not extract readable text blocks from document.")

        chunk_texts = [c.content for c in chunks]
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
                "metadata": chunk.metadata,
            })

        batch_size = 50
        for i in range(0, len(records_to_insert), batch_size):
            client.table("document_chunks").insert(records_to_insert[i : i + batch_size]).execute()

        client.table("documents").update({"is_processed": True}).eq("id", document_id).execute()
        logger.info(f"Indexed {file_name}: {len(chunks)} chunks in Supabase.")

        return {
            "status": "success",
            "document_id": document_id,
            "file_name": file_name,
            "slides_extracted": len(extracted_pages),
            "chunks_indexed": len(chunks),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing upload: {e}")
        if document_id:
            try:
                client.table("document_chunks").delete().eq("document_id", document_id).execute()
                client.table("documents").delete().eq("id", document_id).execute()
            except Exception:
                pass
        raise HTTPException(status_code=500, detail=str(e))
