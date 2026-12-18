import base64
import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from app.core.database import get_supabase_admin_client
from app.services.professor_course_service import professor_course_service
from app.services.professor_service import PEDAGOGICAL_STAGES, professor_service
from app.services.professor_voice_service import professor_voice_service

logger = logging.getLogger(__name__)
router = APIRouter()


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


@router.get("/professor/stages")
def get_professor_stages():
    """Return the pedagogical stage definitions for guided lessons."""
    return {"stages": PEDAGOGICAL_STAGES}


@router.post("/professor/teach")
async def teach_professor_chunk(payload: ProfessorTeachRequest):
    """Deliver a guided lecture segment for a topic or ingested document."""
    try:
        result = await professor_service.teach_chunk(
            unit_code=payload.unit_code,
            topic=payload.topic or "",
            document_id=payload.document_id,
            chunk_index=payload.chunk_index,
            student_response=payload.student_response,
            explain_deeper=payload.explain_deeper,
        )
        return {"status": "success", "data": result}
    except Exception as e:
        logger.error(f"Error in professor teach endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/professor/document/{document_id}/syllabus")
async def get_document_syllabus(document_id: str):
    """Organize an uploaded document into sequential lesson batches."""
    try:
        syllabus = await professor_course_service.get_document_syllabus(document_id)
        return {"status": "success", "data": syllabus}
    except Exception as e:
        logger.error(f"Error generating document syllabus: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/professor/document/{document_id}/slide/{page_number}")
async def get_individual_slide(document_id: str, page_number: int):
    """Return the raw extracted text and metadata for a single slide or page."""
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
    end_page: int = Query(..., ge=1),
):
    """Return compiled raw text for a page range."""
    try:
        batch_raw = await professor_course_service.get_batch_raw_content(document_id, start_page, end_page)
        return {"status": "success", "data": batch_raw}
    except Exception as e:
        logger.error(f"Error fetching batch raw content {start_page}-{end_page}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/professor/document/{document_id}/slide-raw")
async def get_slide_raw_compat(document_id: str, page_number: int = Query(..., ge=1)):
    """Compatibility alias for /slide-raw?page_number=N."""
    try:
        slide = await professor_course_service.get_slide_raw_content(document_id, page_number)
        return {"status": "success", "data": slide}
    except Exception as e:
        logger.error(f"Error fetching slide-raw for page {page_number}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/professor/document/lesson")
async def teach_document_lesson(payload: ProfessorLessonRequest):
    """Deliver a detailed lecture covering pages start_page through end_page."""
    try:
        lesson = await professor_course_service.teach_lesson_batch(
            document_id=payload.document_id,
            unit_code=payload.unit_code,
            start_page=payload.start_page,
            end_page=payload.end_page,
            custom_focus=payload.custom_focus,
        )
        return {"status": "success", "data": lesson}
    except Exception as e:
        logger.error(f"Error teaching document lesson: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/professor/document/ask")
async def ask_professor_about_lesson(payload: ProfessorAskRequest):
    """Answer student questions grounded in the active lesson page range."""
    try:
        answer = await professor_course_service.ask_lesson_question(
            document_id=payload.document_id,
            unit_code=payload.unit_code,
            start_page=payload.start_page,
            end_page=payload.end_page,
            question=payload.question,
        )
        return {"status": "success", "answer": answer}
    except Exception as e:
        logger.error(f"Error answering lesson question: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/professor/curriculum/search")
async def search_and_create_curriculum(payload: ProfessorSearchCurriculumRequest):
    """Search unit materials for a concept and build a lesson-by-lesson syllabus."""
    try:
        result = await professor_course_service.search_and_create_curriculum(
            unit_code=payload.unit_code,
            query=payload.query,
        )
        return {"status": "success", "data": result}
    except Exception as e:
        logger.error(f"Error searching curriculum: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/professor/voice/voices")
def get_professor_voices():
    """Return available TTS voices for lecture audio."""
    return {
        "status": "success",
        "default": professor_voice_service.default_voice,
        "voices": professor_voice_service.get_available_voices(),
    }


@router.post("/professor/voice/synthesize")
async def synthesize_lecture_audio(payload: ProfessorVoiceSynthesizeRequest):
    """Synthesize lecture text or a spoken script and return MP3 audio."""
    try:
        content_to_speak = payload.text
        if payload.conversational_mode:
            content_to_speak = await professor_voice_service.generate_conversational_script(
                lecture_content=payload.text,
                unit_code=payload.unit_code or "Computer Science",
                start_page=payload.start_page or 1,
                end_page=payload.end_page or 1,
            )

        audio_bytes = await professor_voice_service.synthesize_speech_bytes(
            text=content_to_speak,
            voice=payload.voice,
        )
        return Response(
            content=audio_bytes,
            media_type="audio/mpeg",
            headers={"Content-Disposition": "inline; filename=professor_lecture.mp3"},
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
    conversational: bool = True,
):
    """Stream lecture MP3 audio for HTML5 audio playback."""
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
                end_page=end_page,
            )
        else:
            spoken_script = raw_text

        audio_bytes = await professor_voice_service.synthesize_speech_bytes(
            text=spoken_script,
            voice=voice,
        )
        return Response(
            content=audio_bytes,
            media_type="audio/mpeg",
            headers={
                "Content-Disposition": "inline; filename=lecture.mp3",
                "Cache-Control": "public, max-age=3600",
            },
        )
    except Exception as e:
        logger.error(f"Error streaming lecture audio: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/professor/voice/ask")
async def ask_professor_voice(payload: ProfessorVoiceAskRequest):
    """Answer a student question with both text and synthesized MP3 audio."""
    try:
        answer_text = await professor_course_service.ask_lesson_question(
            document_id=payload.document_id,
            unit_code=payload.unit_code,
            start_page=payload.start_page,
            end_page=payload.end_page,
            question=payload.question,
        )

        audio_bytes = await professor_voice_service.synthesize_speech_bytes(
            text=answer_text,
            voice=payload.voice,
        )
        audio_base64 = base64.b64encode(audio_bytes).decode("utf-8")

        return {
            "status": "success",
            "question": payload.question,
            "answer_text": answer_text,
            "audio_base64": f"data:audio/mpeg;base64,{audio_base64}",
        }
    except Exception as e:
        logger.error(f"Error in voice office hours: {e}")
        raise HTTPException(status_code=500, detail=str(e))
