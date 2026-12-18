import asyncio
import base64
import io
import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import fitz
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel

from app.agents.rag_router import rag_router
from app.core.auth import require_user
from app.core.database import get_supabase_admin_client, match_unit_chunks_rpc
from app.core.exam_pdf_builder import build_simulated_exam_pdf
from app.core.limiter import limiter
from app.core.mongodb import get_mock_exams_collection
from app.core.qa_pdf_builder import build_revision_qa_pdf
from app.ingestion.embedder import embedding_service
from app.services.exam_generation_quality import (
    classify_assessment_document,
    extract_exam_question_texts,
    find_duplicate_question_pairs,
    is_cat_assessment,
    select_assessment_documents,
    validate_exam_data,
)

logger = logging.getLogger(__name__)
router = APIRouter()

LIVE_EXAM_REGISTRY: Dict[str, Any] = {}


class PastPaperAnalyzeRequest(BaseModel):
    unit_code: str


class PastPaperSolveRequest(BaseModel):
    unit_code: str
    question: str
    marks: Optional[int] = 15


class MockExamGenerateRequest(BaseModel):
    unit_code: str
    difficulty: Optional[str] = "University Standard Exam"
    exam_type: Optional[str] = "Final Examination"
    include_answers: bool = True


class RevisionQAGenerateRequest(BaseModel):
    unit_code: str
    question: str = ""
    topic: Optional[str] = None
    target_marks: Optional[int] = 15
    file_base64: Optional[str] = None
    file_name: Optional[str] = None
    file_type: Optional[str] = None


class MockExamEvaluateRequest(BaseModel):
    exam_id: str
    student_submission: str


def _strip_json_fences(raw: str) -> str:
    clean = str(raw or "").strip()
    if clean.startswith("```"):
        clean = clean[3:].strip()
        if clean.lower().startswith("json"):
            clean = clean[4:].strip()
        if clean.endswith("```"):
            clean = clean[:-3].strip()
    return clean.strip()


@router.post("/mock-exams/generate")
async def generate_mock_exam(
    payload: MockExamGenerateRequest,
    user: dict = Depends(require_user),
):
    """Generate a unit-grounded paper using matching assessment samples and indexed course notes."""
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
        selected_assessment_ids = [doc["id"] for doc, _ in selected_assessment_docs if doc.get("id")]
        all_assessment_ids = {
            doc["id"]
            for doc in all_docs
            if doc.get("id") and classify_assessment_document(doc)
        }
        documents_by_id = {str(doc.get("id")): doc for doc in all_docs if doc.get("id")}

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
                    excerpt = content[: min(900, paper_budget)]
                    paper_text.append(f"[Page {chunk.get('page_number') or 1}]\n{excerpt}")
                    paper_budget -= len(excerpt)
                if paper_text:
                    sample_exam_context += (
                        f"\n[UNIT {kind.upper()} SAMPLE: {title}]\n" + "\n\n".join(paper_text) + "\n"
                    )
                    assessment_samples_used += 1
                    if kind == ("cat" if is_cat else "exam"):
                        matching_samples_used += 1

        notes_doc_ids = [
            doc["id"] for doc in all_docs if doc.get("id") and doc["id"] not in all_assessment_ids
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
                c for c in (notes_res.data or []) if str(c.get("content") or "").strip()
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
                excerpt = content[: min(850, notes_budget)]
                document = documents_by_id.get(str(chunk.get("document_id")), {})
                title = document.get("title") or "Course notes"
                syllabus_context += (
                    f"\n[COURSE NOTES: {title}, page {chunk.get('page_number') or 1}]\n{excerpt}\n"
                )
                notes_budget -= len(excerpt)
                notes_chunks_used += 1
                if notes_chunks_used >= 12:
                    break

        if not syllabus_context.strip():
            raise HTTPException(
                status_code=422,
                detail=f"No indexed course notes were found for {payload.unit_code}. Upload or index this unit's notes before generating a grounded paper.",
            )
    except HTTPException:
        raise
    except Exception as context_error:
        logger.exception("Could not load unit materials for exam simulation")
        raise HTTPException(
            status_code=503,
            detail="Course materials could not be loaded right now. Please try again shortly.",
        ) from context_error

    target_total_marks = 50 if is_cat else 100
    target_time = "1 HOUR 30 MINUTES" if is_cat else "2 HOURS"
    requested_sample_kind = "CAT" if is_cat else "final examination"
    matching_sample_instruction = (
        f"Matching {requested_sample_kind} samples are available. Follow their actual marks, duration, question count, "
        "section arrangement, compulsory/elective rules, and mark distribution. If multiple papers disagree, follow "
        "the most consistent recent pattern."
        if matching_samples_used
        else (
            f"No matching {requested_sample_kind} paper was found. Use the other assessment samples only for course phrasing "
            f"and depth, not for marks or structure. Use the fallback total of {target_total_marks} marks and {target_time}."
            if assessment_samples_used
            else f"No past assessment sample was found. Use the fallback total of {target_total_marks} marks and {target_time}."
        )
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

    known_paper_ids = {str(p.get("_id")) for p in recent_papers if p.get("_id")}
    recent_papers.extend(
        p
        for p in LIVE_EXAM_REGISTRY.values()
        if p.get("unit_code") == payload.unit_code
        and p.get("created_by") == user.get("id")
        and (not p.get("_id") or str(p.get("_id")) not in known_paper_ids)
    )
    for paper in recent_papers:
        prior_questions = extract_exam_question_texts(paper.get("exam_data") or {})
        if prior_questions:
            previous_papers_considered += 1
            previous_questions.extend(prior_questions)
    previous_questions = previous_questions[-40:]

    previous_question_context = "\n".join(
        f"- {q[:320]}" for q in previous_questions[-24:]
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
    for _ in range(2):
        feedback = ""
        if final_errors:
            feedback = (
                "\n\nCORRECTION REQUIRED: Your previous draft did not pass quality checks:\n- "
                + "\n- ".join(final_errors)
                + "\nGenerate a fully corrected, distinct paper. Do not explain the correction."
            )
        try:
            raw_response = await rag_router.generate_text(sys_inst, user_prompt_base + feedback, max_tokens=7000)
        except Exception as ai_error:
            logger.warning("RAG exam generation failed; trying native Gemini fallback: %s", ai_error)
            try:
                from app.core.native_client import generate_gemini_content
                raw_response = generate_gemini_content(sys_inst, user_prompt_base + feedback)
            except Exception as fallback_error:
                logger.exception("All exam generation providers failed")
                raise HTTPException(
                    status_code=502,
                    detail="The exam generation service is temporarily unavailable. Please try again.",
                ) from fallback_error

        try:
            candidate = json.loads(_strip_json_fences(raw_response))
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
            final_errors.extend(find_duplicate_question_pairs(candidate, previous_questions))
        if not final_errors:
            exam_data = candidate
            break

    if exam_data is None:
        logger.warning("Exam generation failed structural or novelty validation: %s", final_errors)
        raise HTTPException(
            status_code=502,
            detail="A complete, distinct paper could not be generated. Please retry; no partial paper was saved.",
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
        "is_completed": False,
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
    """Render and stream a PDF of the simulated examination paper."""
    exam = LIVE_EXAM_REGISTRY.get(exam_id)
    if not exam:
        col = get_mock_exams_collection()
        for query in ({"_id": ObjectId(exam_id)} if ObjectId.is_valid(exam_id) else None, {"_id": exam_id}):
            if query is None:
                continue
            try:
                exam = await col.find_one(query)
                if exam:
                    break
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
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _extract_past_paper_input(
    file_base64: Optional[str],
    file_name: Optional[str],
) -> tuple[str, Optional[str]]:
    """Extract text or image bytes from an uploaded past paper file."""
    if not file_base64:
        return "", None
    raw_b64 = file_base64.split(",", 1)[1] if "," in file_base64 else file_base64
    file_bytes = base64.b64decode(raw_b64, validate=True)
    if len(file_bytes) > 20 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Uploaded past paper exceeds 20 MB limit.")

    fname = (file_name or "").lower()
    if any(fname.endswith(ext) for ext in [".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"]):
        return "", raw_b64
    if fname.endswith(".pdf"):
        if b"%PDF-" not in file_bytes[:1024]:
            raise HTTPException(status_code=400, detail="Invalid PDF file.")
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        pages_text = []
        for idx, page in enumerate(doc):
            if idx >= 15:
                pages_text.append("... [Remaining pages omitted]")
                break
            txt = page.get_text()
            if txt.strip():
                pages_text.append(f"--- Page {idx + 1} ---\n{txt.strip()}")
        return "\n\n".join(pages_text), None
    if fname.endswith(".docx"):
        try:
            import docx
            doc = docx.Document(io.BytesIO(file_bytes))
            return "\n".join(p.text for p in doc.paragraphs if p.text), None
        except Exception:
            return file_bytes.decode("utf-8", errors="ignore"), None
    return file_bytes.decode("utf-8", errors="replace"), None


@router.post("/revision-qa/generate")
async def generate_revision_qa(payload: RevisionQAGenerateRequest):
    """Generate a grounded model answer, marking rubric, and downloadable PDF for a question or uploaded past paper."""
    extracted_paper_text, image_b64 = _extract_past_paper_input(payload.file_base64, payload.file_name)
    combined_question = (payload.question or "").strip()
    if extracted_paper_text:
        combined_question = (
            f"{combined_question}\n\nUPLOADED PAST PAPER ({payload.file_name or 'Past Paper'}):\n{extracted_paper_text[:10000]}"
            if combined_question
            else f"Solve and explain all questions from the uploaded past paper ({payload.file_name or 'Past Paper'}):\n\n{extracted_paper_text[:10000]}"
        )
    elif not combined_question and not image_b64:
        raise HTTPException(status_code=400, detail="Please enter a question or upload a past paper file.")
    elif not combined_question and image_b64:
        combined_question = f"Transcribe and solve all questions shown in the uploaded past paper image ({payload.file_name or 'Past Paper'})."

    client = get_supabase_admin_client()
    try:
        unit_res = client.table("units").select("name, lecturer").eq("code", payload.unit_code).execute()
        unit_name = unit_res.data[0]["name"] if unit_res.data else "Academic Unit"
    except Exception:
        unit_name = "Academic Unit"

    search_seed = (payload.question or extracted_paper_text or payload.topic or unit_name)[:1000]
    query_vector = embedding_service.get_embedding(search_seed)

    context_chunks = []
    citations = []
    if query_vector and any(v != 0.0 for v in query_vector):
        try:
            matched = await match_unit_chunks_rpc(
                unit_code=payload.unit_code,
                query_embedding=query_vector,
                match_threshold=0.55,
                match_count=6,
            )
            for c in matched:
                meta = c.get("metadata") or {}
                doc_title = meta.get("file_name") or c.get("slide_title") or "Course Notes"
                context_chunks.append(f"[{doc_title} | p.{c.get('page_number', 1)}]: {c.get('content', '')[:600]}")
                citations.append({
                    "document_title": doc_title,
                    "page_number": c.get("page_number", 1),
                })
        except Exception as exc:
            logger.warning(f"Vector search failed: {exc}")

    if not context_chunks:
        try:
            terms = [w.strip() for w in search_seed.replace("?", "").replace(",", "").replace(".", "").split() if len(w) > 3][:3]
            for term in terms:
                kw_res = (
                    client.table("document_chunks")
                    .select("content, page_number, slide_title, metadata")
                    .eq("unit_code", payload.unit_code)
                    .ilike("content", f"%{term}%")
                    .limit(5)
                    .execute()
                )
                if kw_res.data:
                    for c in kw_res.data:
                        meta = c.get("metadata") or {}
                        doc_title = meta.get("file_name") or c.get("slide_title") or "Course Notes"
                        context_chunks.append(f"[{doc_title} | p.{c.get('page_number', 1)}]: {c.get('content', '')[:600]}")
                        citations.append({
                            "document_title": doc_title,
                            "page_number": c.get("page_number", 1),
                        })
                    break
        except Exception as exc:
            logger.warning(f"Keyword fallback failed in revision QA: {exc}")

    notes_context_block = "\n\n".join(context_chunks) if context_chunks else f"Use standard University of Nairobi curriculum for {payload.unit_code}: {unit_name}."

    sys_inst = (
        f"You are the subject-matter professor for University of Nairobi [{payload.unit_code}: {unit_name}]. "
        "Provide a thorough, step-by-step model solution grounded in the course materials, a point-by-point marking scheme, "
        "and common exam traps. Return pure JSON only."
    )
    safe_question_label = (payload.question or payload.file_name or "Past Paper Questions").replace('"', "'")[:240]
    user_p = f"""REVISION QUESTION / PAST PAPER:
"{combined_question}"

TARGET MARKS: {payload.target_marks} Marks
UNIT: {payload.unit_code} - {unit_name}

GROUNDING LECTURE NOTES & TEXTBOOK CHUNKS:
{notes_context_block}

Return a valid JSON object matching this schema:
{{
  "unit_code": "{payload.unit_code}",
  "unit_name": "{unit_name}",
  "topic": "{payload.topic or 'Past Paper & Revision Solution'}",
  "question": "{safe_question_label}",
  "model_answer": "Complete step-by-step solution meeting full {payload.target_marks}-mark expectations, referencing the course materials.",
  "marking_rubric": [
    {{"marks": "3 Marks", "criterion": "Precise academic definition and foundational formula."}},
    {{"marks": "6 Marks", "criterion": "Step-by-step derivation or architectural mechanism."}},
    {{"marks": "3 Marks", "criterion": "Critical analysis of edge cases or trade-offs."}},
    {{"marks": "3 Marks", "criterion": "Correct final conclusions and application."}}
  ],
  "common_pitfalls": "Key traps and boundary conditions to watch for.",
  "citations": [
    {{"document_title": "{unit_name} Lecture Slides", "page_number": 1}}
  ]
}}
"""
    try:
        raw_response = await rag_router.generate_text(sys_inst, user_p, image_base64=image_b64, max_tokens=5000)
    except Exception as ai_err:
        logger.warning(f"RAG router generate_text failed: {ai_err}, using native Gemini fallback")
        from app.core.native_client import generate_gemini_content
        raw_response = generate_gemini_content(sys_inst, user_p, image_base64=image_b64)

    try:
        qa_data = json.loads(_strip_json_fences(raw_response))
    except (TypeError, ValueError) as exc:
        logger.warning("Could not parse revision QA JSON: %s", exc)
        raise HTTPException(
            status_code=502,
            detail="The answer service could not return a validated marking scheme. Please retry.",
        ) from exc

    if not isinstance(qa_data, dict) or not str(qa_data.get("model_answer") or "").strip():
        raise HTTPException(
            status_code=502,
            detail="The answer service returned an incomplete marking scheme. Please retry.",
        )
    qa_data["unit_code"] = payload.unit_code
    qa_data["unit_name"] = unit_name
    qa_data["question"] = safe_question_label
    if citations:
        qa_data["citations"] = citations

    pdf_bytes = build_revision_qa_pdf(qa_data)
    pdf_b64 = base64.b64encode(pdf_bytes).decode("utf-8")
    return {"status": "success", "qa_data": qa_data, "pdf_base64": pdf_b64}


@router.post("/mock-exams/evaluate")
@limiter.limit("15/minute")
async def evaluate_mock_exam(request: Request, payload: MockExamEvaluateRequest):
    """Evaluate student's submitted exam answers and persist the feedback to MongoDB."""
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
        paper_content = exam.get("paper_markdown") or json.dumps(exam.get("exam_data"), indent=2)
        unit_code = exam.get("unit_code", "SCS Unit")
    else:
        paper_content = "Comprehensive University Examination Assessment"
        unit_code = "SCS Unit"

    sys_inst = f"You are a UoN Computer Science Lecturer grading a student's final exam script for [{unit_code}]."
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
- Actionable Corrections to improve the score
"""
    evaluation_text = await rag_router.generate_text(sys_inst, user_p)
    if col is not None:
        try:
            await col.update_one(
                {"_id": payload.exam_id},
                {"$set": {
                    "student_submission": payload.student_submission,
                    "evaluation_markdown": evaluation_text,
                    "evaluated_at": datetime.now(timezone.utc).isoformat(),
                    "is_completed": True,
                }},
                upsert=True,
            )
        except Exception as me:
            logger.warning(f"Could not update exam evaluation in MongoDB: {me}")
    return {"status": "evaluated", "evaluation": evaluation_text}


@router.post("/past-papers/analyze")
@limiter.limit("15/minute")
async def analyze_past_paper_trends(request: Request, payload: PastPaperAnalyzeRequest):
    """Analyze recurring exam themes and question frequency grounded in unit materials."""
    client = get_supabase_admin_client()
    syllabus_context = ""
    unit_name = payload.unit_code
    try:
        u_info = client.table("units").select("name,lecturer").eq("code", payload.unit_code.upper()).maybe_single().execute()
        if u_info and u_info.data:
            unit_name = u_info.data.get("name", payload.unit_code)

        chunks_res = (
            client.table("document_chunks")
            .select("content, page_number, slide_title, metadata")
            .eq("unit_code", payload.unit_code.upper())
            .limit(12)
            .execute()
        )
        for idx, c in enumerate((chunks_res.data or [])[:8]):
            doc_name = (c.get("metadata") or {}).get("file_name", f"{payload.unit_code} Course Notes")
            syllabus_context += f"\n[SOURCE {idx + 1}: {doc_name} (Page {c.get('page_number', 1)})]\n{c.get('content', '')[:400]}\n"
    except Exception as ce:
        logger.warning(f"Error fetching syllabus context for past papers analysis: {ce}")

    is_math = any(term in payload.unit_code.lower() for term in ["sma", "calculus", "math", "algebra"])
    system_inst = f"""You are the senior university examiner for course unit [{payload.unit_code}: {unit_name}].
1. Base all topic frequencies, exam predictions, and revision checklists strictly on the syllabus and past examination excerpts provided for [{payload.unit_code}].
2. Focus 100% on {unit_name}.
3. Format mathematical formulas in KaTeX-compatible LaTeX ('$$ ... $$' for display, '$ ... $' for inline). {"Use rigorous mathematical notation and full derivations." if is_math else "Provide Mermaid diagrams ('```mermaid ... ```') where applicable."}"""

    user_p = f"""Analyze examination trends and recurring themes for [{payload.unit_code}: {unit_name}].

Grounding Course Materials & Past Exam Excerpts:
{syllabus_context if syllabus_context.strip() else f"Prescribed University syllabus for {payload.unit_code}: {unit_name}."}

Provide a structured examination breakdown:
# Examination Trend Predictor — {payload.unit_code}: {unit_name}

## 1. High-Probability Examination Themes (Ranked by Frequency)
(Table: Rank | Core Topic | Typical Marks | Recurrence Likelihood)

## 2. Compulsory Section A Question Forecast
(3 to 4 fundamental questions likely to appear in Section A)

## 3. Common Student Pitfalls & Examiner Marking Gotchas

## 4. High-Yield Formula & Theorem Revision Checklist
"""
    analysis = await rag_router.generate_text(system_inst, user_p)
    return {"unit_code": payload.unit_code, "analysis": analysis}


@router.post("/past-papers/solve")
@limiter.limit("15/minute")
async def solve_past_paper_question(request: Request, payload: PastPaperSolveRequest):
    """Draft a model marking-scheme answer grounded in the unit's course syllabus."""
    client = get_supabase_admin_client()
    retrieved_context = ""
    unit_name = payload.unit_code
    try:
        u_info = client.table("units").select("name,lecturer").eq("code", payload.unit_code.upper()).maybe_single().execute()
        if u_info and u_info.data:
            unit_name = u_info.data.get("name", payload.unit_code)

        terms = [w.strip() for w in payload.question.replace("?", "").replace(",", "").replace(".", "").split() if len(w) > 3][:3]
        for term in terms:
            kw_res = (
                client.table("document_chunks")
                .select("content, page_number, metadata")
                .eq("unit_code", payload.unit_code.upper())
                .ilike("content", f"%{term}%")
                .limit(4)
                .execute()
            )
            if kw_res and kw_res.data:
                for c in kw_res.data:
                    doc_name = (c.get("metadata") or {}).get("file_name", "Course Document")
                    retrieved_context += f"\n[SOURCE: {doc_name} p.{c.get('page_number', 1)}]\n{c.get('content', '')[:350]}\n"
                break
    except Exception as ce:
        logger.warning(f"Error retrieving context for past paper solve: {ce}")

    is_math = any(term in payload.unit_code.lower() for term in ["sma", "calculus", "math", "algebra"])
    system_inst = f"""You are a University Lecturer and Chief Examiner evaluating an examination question for [{payload.unit_code}: {unit_name}].
1. Ground the solution strictly in the university syllabus for [{payload.unit_code}].
2. For mathematics, calculus, and algorithms: state the governing rule/formula first, show every intermediate algebraic step, show limit substitutions for definite integrals, include '+ C' for indefinite integrals, and format all math in KaTeX ('$$ ... $$' / '$ ... $').
3. For software and systems questions, include a clean Mermaid diagram (```mermaid ... ```) where helpful."""

    user_p = f"""Total Marks: {payload.marks}

QUESTION:
{payload.question}

Syllabus Context from Course Documents:
{retrieved_context if retrieved_context.strip() else f"Course materials for {payload.unit_code}: {unit_name}."}

Provide the Model Answer formatted to match university marking schemes:
# Model Marking Scheme & Complete Solution ({payload.marks} Marks)

## 1. Academic Definition & Core Principles (2-3 Marks)
## {"2. Formula, Theorem & Variable Setup" if is_math else "2. Architectural Diagram / Schema"} (3-4 Marks)
## 3. Step-by-Step Working / Proof / Derivation (6-8 Marks)
## 4. Critical Evaluation, Edge Cases & Verification (2-3 Marks)
"""
    model_answer = await rag_router.generate_text(system_inst, user_p, max_tokens=4500)
    return {"unit_code": payload.unit_code, "model_answer": model_answer}
