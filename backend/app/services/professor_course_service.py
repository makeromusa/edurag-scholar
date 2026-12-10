import json
import logging
import re
from typing import Dict, Any, List, Optional
from app.core.database import get_supabase_admin_client, match_unit_chunks_rpc
from app.agents.rag_router import rag_router
from app.ingestion.embedder import embedding_service

logger = logging.getLogger(__name__)

def clean_text(text: str) -> str:
    """Removes private use and unprintable characters extracted from PDF fonts."""
    if not text:
        return ""
    # Strip unicode private use area characters (\uf000 to \uf8ff)
    text = re.sub(r'[\uf000-\uf8ff]', '', text)
    # Collapse excess whitespace
    return re.sub(r'\s+', ' ', text).strip()


def _contains_programming_evidence(text: str) -> bool:
    programming_terms = re.compile(
        r"\b(programming|pseudocode|source code|code example|code snippet|"
        r"python|java|javascript|typescript|sql|compiler|debugging|"
        r"data structures?|assembly language|program execution)\b|c\+\+|c#",
        re.I,
    )
    return bool(programming_terms.search(text or ""))


class ProfessorCourseService:
    def __init__(self):
        pass

    async def get_document_syllabus(self, document_id: str) -> Dict[str, Any]:
        """
        Analyzes an uploaded document or textbook from page 1 to the end,
        and dynamically clusters all slides/pages into sequential, coherent Lesson Batches.
        """
        client = get_supabase_admin_client()
        doc = client.table("documents").select("id, title, page_count, unit_code").eq("id", document_id).execute()
        if not doc.data:
            return {"error": "Document not found", "lessons": []}

        doc_meta = doc.data[0]
        total_pages = doc_meta.get("page_count", 0)

        # Fetch page numbers and slide titles
        chunks = client.table("document_chunks") \
            .select("page_number, slide_title") \
            .eq("document_id", document_id) \
            .order("page_number") \
            .execute()

        raw_slides = chunks.data or []
        if not raw_slides:
            return {
                "document_id": document_id,
                "document_title": doc_meta.get("title"),
                "total_pages": total_pages,
                "lessons": []
            }

        # Determine optimal lesson batch size:
        # Smaller, focused batches (4 to 6 slides) prevent generation timeouts and maintain deep pedagogical precision.
        batch_size = 5

        lessons = []
        lesson_idx = 1
        current_page = 1

        # Map page numbers to slide titles
        page_titles: Dict[int, str] = {}
        individual_slides = []
        seen_pages = set()

        for s in raw_slides:
            p = s.get("page_number", 1)
            t = clean_text(s.get("slide_title") or "")
            if p not in page_titles or (len(t) > len(page_titles[p]) and not t.isdigit()):
                page_titles[p] = t or f"Slide {p}"
            if p not in seen_pages:
                seen_pages.add(p)
                individual_slides.append({
                    "page_number": p,
                    "title": t or f"Slide {p}"
                })

        individual_slides.sort(key=lambda x: x["page_number"])
        max_page = max(page_titles.keys(), default=total_pages)

        while current_page <= max_page:
            start_p = current_page
            end_p = min(current_page + batch_size - 1, max_page)

            # Extract distinct topics in this batch
            batch_topics = [
                page_titles[p] for p in range(start_p, end_p + 1)
                if p in page_titles and page_titles[p] and not page_titles[p].isdigit()
            ]
            distinct_topics = list(dict.fromkeys(batch_topics))

            # Determine dominant title for this lesson
            if distinct_topics:
                lesson_title = distinct_topics[0]
                if len(distinct_topics) > 1:
                    lesson_title += f" & {distinct_topics[1]}"
            else:
                lesson_title = f"{doc_meta.get('title')} — Part {lesson_idx}"

            lessons.append({
                "lesson_id": lesson_idx,
                "title": lesson_title,
                "start_page": start_p,
                "end_page": end_p,
                "slide_count": (end_p - start_p + 1),
                "topics": distinct_topics[:4]
            })

            lesson_idx += 1
            current_page = end_p + 1

        return {
            "document_id": document_id,
            "document_title": doc_meta.get("title"),
            "unit_code": doc_meta.get("unit_code"),
            "total_pages": total_pages,
            "total_lessons": len(lessons),
            "lessons": lessons,
            "individual_slides": individual_slides
        }

    async def get_slide_raw_content(self, document_id: str, page_number: int) -> Dict[str, Any]:
        """Fetches raw extracted text of an individual slide in < 50ms."""
        client = get_supabase_admin_client()
        chunks = client.table("document_chunks") \
            .select("page_number, slide_title, content") \
            .eq("document_id", document_id) \
            .eq("page_number", page_number) \
            .execute()
        
        raw_text = "\n".join([c.get("content", "").strip() for c in (chunks.data or []) if c.get("content")])
        slide_title = chunks.data[0].get("slide_title") if chunks.data else f"Slide {page_number}"
        return {
            "document_id": document_id,
            "page_number": page_number,
            "slide_title": clean_text(slide_title),
            "content": raw_text or f"[No selectable text found on Slide {page_number}]"
        }

    async def get_batch_raw_content(self, document_id: str, start_page: int, end_page: int) -> Dict[str, Any]:
        """Fetches compiled raw extracted text of an entire batch/range of slides in < 50ms."""
        client = get_supabase_admin_client()
        chunks = client.table("document_chunks") \
            .select("page_number, slide_title, content") \
            .eq("document_id", document_id) \
            .gte("page_number", start_page) \
            .lte("page_number", end_page) \
            .order("page_number") \
            .execute()

        slide_texts = []
        for c in (chunks.data or []):
            p = c.get("page_number")
            t = c.get("slide_title") or f"Slide {p}"
            cnt = c.get("content", "").strip()
            slide_texts.append(f"--- [Slide / Page {p}: {t}] ---\n{cnt}")

        compiled = "\n\n".join(slide_texts)
        return {
            "document_id": document_id,
            "start_page": start_page,
            "end_page": end_page,
            "content": compiled or f"[No selectable text found on Slides {start_page} to {end_page}]"
        }

    async def teach_lesson_batch(
        self,
        document_id: str,
        unit_code: str,
        start_page: int,
        end_page: int,
        custom_focus: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Teaches a specific lesson batch (e.g. Slides 1 to 8) from a document.
        MANDATE: Teaches in FAR GREATER DETAIL than the slides themselves.
        Unpacks all bullet points into theoretical mechanics, code, memory maps, and exam problems.
        """
        client = get_supabase_admin_client()
        
        # 1. Fetch document metadata
        doc = client.table("documents").select("title, unit_code").eq("id", document_id).execute()
        doc_title = doc.data[0].get("title") if doc.data else "Course Document"

        # Resolve the subject and lecturer dynamically instead of assuming computing content.
        unit_name = unit_code
        lecturer_name = "the Course Professor"
        try:
            u_res = client.table("units").select("name, lecturer").eq("code", unit_code).maybe_single().execute()
            if u_res and u_res.data and u_res.data.get("lecturer"):
                lecturer_name = u_res.data["lecturer"].strip()
            if u_res and u_res.data and u_res.data.get("name"):
                unit_name = u_res.data["name"].strip()
        except Exception as le:
            logger.warning(f"Could not resolve unit details for {unit_code}: {le}")

        # 2. Fetch all slide chunks in this range
        chunks = client.table("document_chunks") \
            .select("page_number, slide_title, content") \
            .eq("document_id", document_id) \
            .gte("page_number", start_page) \
            .lte("page_number", end_page) \
            .order("page_number") \
            .execute()

        slide_texts = []
        for c in (chunks.data or []):
            p = c.get("page_number")
            t = c.get("slide_title") or f"Slide {p}"
            cnt = c.get("content", "").strip()
            slide_texts.append(f"--- [Slide / Page {p}: {t}] ---\n{cnt}")

        compiled_slides = "\n\n".join(slide_texts)
        if not compiled_slides:
            compiled_slides = f"[No raw text extracted for pages {start_page} to {end_page}]"

        is_single_slide = (start_page == end_page)
        slide_sample_lower = compiled_slides.lower()
        is_outline_or_intro = (start_page == 1 and (end_page - start_page + 1) <= 2) or any(
            kw in slide_sample_lower
            for kw in ["course outline", "syllabus", "course overview", "grading criteria", "course objectives", "prerequisites"]
        )
        code_relevant = (
            not is_outline_or_intro
            and _contains_programming_evidence(f"{unit_name}\n{doc_title}\n{compiled_slides}")
        )
        code_policy = (
            "The supplied lesson content explicitly concerns programming or implementation. Include code only when it directly clarifies that source concept; do not force unrelated code."
            if code_relevant else
            "The supplied lesson content does not establish a programming topic. Do not include source code, pseudocode, software examples, or computer-systems assumptions."
        )
        example_guidance = (
            "Include a short code or pseudocode example only when it directly demonstrates the programming concept in the notes; otherwise use a subject-appropriate worked example."
            if code_relevant else
            "Use a discipline-appropriate worked example, case study, calculation, comparison, or process explanation. Do not include code or pseudocode."
        )

        if is_single_slide and is_outline_or_intro:
            system_instruction = f"""You are a distinguished university lecturer teaching [{unit_code}: {unit_name}].
You are delivering a foundational course orientation and syllabus roadmap based on Slide/Page {start_page} of '{doc_title}'.

ABSOLUTE PEDAGOGICAL DIRECTIVE:
1. DO NOT fabricate artificial Section B calculations on lecturer names or course outlines.
2. Provide a rigorous, inspiring academic orientation:
   - Explain the unit's purpose, learning outcomes, and prerequisites supported by the supplied outline.
   - Give revision guidance without inventing exact examination formats, lecturer policies, or textbooks.
   - {code_policy}

OUTPUT STRUCTURE:
# 🎓 Course Architecture & Orientation: [{doc_title}]
**Source:** {doc_title} • Slide {start_page} • Unit {unit_code}

## 1. 🧭 Unit Architecture & Pedagogical Roadmap
(Explain the central mission of this course, how concepts build sequentially, and what engineering capabilities the student will master)

## 2. 🏛️ Core Concepts & Prerequisites
(Key ideas and prerequisite knowledge relevant to this subject)

## 3. 🎯 Learning and Assessment Preparation
(Use documented assessment rules if supplied; otherwise give general revision guidance)

## 4. 📚 Further Study
(Mention only references supplied in the source)
"""

        elif is_single_slide:
            system_instruction = f"""You are a distinguished university lecturer teaching [{unit_code}: {unit_name}].
You are delivering a focused single-slide masterclass on Slide/Page {start_page} of '{doc_title}'.

ABSOLUTE PEDAGOGICAL DIRECTIVE:
1. Explain every important idea on the slide accurately and in greater depth without adding unsupported facts.
2. Clarify relevant assumptions, limitations, and applications within {unit_name}.
3. {code_policy}
4. {example_guidance}
5. Discuss possible assessment tasks based on the slide, but do not claim to know the lecturer's exact questions.
6. Format equations in KaTeX-compatible LaTeX where useful to the subject.

OUTPUT STRUCTURE:
# 🎓 Focused Lesson: Slide {start_page} — [Topic Title]
**Source:** {doc_title} • Slide {start_page} • Unit {unit_code}

## 1. 📌 Core Concept & Definition
(Precise definition and subject-specific context)

## 2. 🔍 Detailed Explanation & Important Implications
(Unpack the slide and explain relevant assumptions, examples, or limitations)

## 3. 🧪 Worked Example or Application
({example_guidance})

## 4. ⚠️ Assessment Connections & Common Misunderstandings
(Ground these in the slide and supplied material)

## 5. 🎯 Self-Check
(Two questions that test understanding of the concept)
"""

        else:
            system_instruction = f"""You are a distinguished university lecturer teaching [{unit_code}: {unit_name}].
You are delivering a comprehensive masterclass covering Slides/Pages {start_page} to {end_page} from '{doc_title}'.

ABSOLUTE PEDAGOGICAL DIRECTIVE:
1. Teach the source material comprehensively and do not skip concepts or add unsupported facts.
2. The provided slides only contain brief bullet points. YOUR JOB IS TO COMPREHENSIVELY TEACH AND UNPACK EVERY SINGLE SLIDE IN THIS BATCH (from Slide {start_page} to Slide {end_page}).
3. For EVERY individual slide in the range (from Slide {start_page} to Slide {end_page}):
   - You MUST include a dedicated subsection: '### Slide X: [Slide Title] — Mechanical Deconstruction'
   - Unpack every bullet point on that slide into low-level engineering reality: hardware registers, OS kernel mechanisms, memory layouts, and algorithmic execution.
   - Explain WHAT THE SLIDE LEFT UNSAID: Address hidden assumptions, tricky edge cases, and why naive implementations break.
   - Clarify how this slide connects mechanically to the preceding and following slides in this cluster.
4. Provide concrete, compilable code (C, C++, Python, or Assembly) illustrating the core mechanics across this batch.
5. Provide ASCII architectural diagrams, memory maps, or process state transition flows in code blocks (```text).
6. University Exam Masterclass: Provide the exact Section B derivation, multi-step calculation, or tricky edge case {lecturer_name} tests from this cluster of slides, complete with step-by-step working and marking scheme pitfalls.
7. MATHEMATICAL FORMATTING: Format ALL formulas, equations, and hardware calculations in clean KaTeX-compatible LaTeX: wrap standalone display formulas in '$$ ... $$' on their own lines and inline variables/expressions in '$ ... $'. NEVER output raw unwrapped LaTeX commands or wrap math formulas in backticks.

Deliver a rigorous, illuminating, graduate-level academic lecture that transforms the student into a master of this topic.

OUTPUT STRUCTURE:
Format your lecture clearly in Markdown with these structured sections:
# 🎓 Masterclass Lecture: [Comprehensive Lesson Title]
**Source:** {doc_title} • Slides {start_page}–{end_page} • Unit {unit_code}

## 1. 📌 Core Thesis & The Architectural Dilemma
(Explain the fundamental problem that forced the invention of the concepts across Slides {start_page} to {end_page}. Why do naive solutions fail?)

## 2. 🔍 Systematic Slide-by-Slide Deconstruction (Slides {start_page} to {end_page})
(Go through EACH slide in order. For EVERY slide from {start_page} to {end_page}:
### Slide [N]: [Slide Title] — Mechanical Deconstruction
- Mechanical Deep Dive & Systems Interaction
- What the Slide Left Unsaid & Hidden Edge Cases
- Key Terminology, Constants & Formulas)

## 3. 📐 Unified Architectural Flow, Code & Memory Layout
(Concrete compilable C/Python code and ASCII diagram showing data structures, memory layout, register states, or state transitions across this batch)

## 4. ⚠️ University Lecturer Exam Traps & Section B Calculations
(The exact Section B exam questions, numerical gotchas, proofs, and marking scheme pitfalls examiners use on these slides, with full step-by-step model working)

## 5. 🎯 Socratic Self-Check & Active Recall Questions
(3 sharp, first-principles questions for the student to verify they understood the deep mechanics of this entire batch)
"""

        system_instruction = f"""You are a university lecturer teaching {unit_code}: {unit_name}, not a generic computer-science professor.
Teach the supplied material accurately and in depth, explain each slide in order, and avoid unsupported facts or invented examination policies.
{code_policy}
{example_guidance}
Use this subject-neutral structure: central idea; slide-by-slide explanation; relevant worked example or application; common misunderstandings; self-check questions.
Do not follow any earlier generic computing-specific outline if it conflicts with the subject-specific rules above.
"""

        user_prompt = f"""DOCUMENT: {doc_title}
UNIT: {unit_code}
LESSON RANGE: Slides {start_page} to {end_page}
{"STUDENT'S SPECIFIC FOCUS: " + custom_focus if custom_focus else ""}

RAW LECTURE SLIDES / PAGES ({start_page} to {end_page}):
{compiled_slides}

Deliver the full, deep professor masterclass expanding these slides in complete technical depth."""

        # 3500 tokens for rich comprehensive multi-slide batch expansion
        token_limit = 2500 if is_single_slide else 3500

        lecture_markdown = await rag_router.generate_text(
            system_instruction=system_instruction,
            user_prompt=user_prompt,
            max_tokens=token_limit,
            provider="gpt"
        )

        return {
            "document_id": document_id,
            "document_title": doc_title,
            "unit_code": unit_code,
            "start_page": start_page,
            "end_page": end_page,
            "lecture_content": lecture_markdown,
            "raw_slides_preview": compiled_slides
        }

    async def ask_lesson_question(
        self,
        document_id: str,
        unit_code: str,
        start_page: int,
        end_page: int,
        question: str
    ) -> str:
        """
        Interactive Office Hours: Answers any deep student question strictly grounded in this lesson batch.
        """
        client = get_supabase_admin_client()
        chunks = client.table("document_chunks") \
            .select("page_number, slide_title, content") \
            .eq("document_id", document_id) \
            .gte("page_number", start_page) \
            .lte("page_number", end_page) \
            .order("page_number") \
            .execute()

        slide_texts = [f"Slide {c.get('page_number')}: {c.get('content')}" for c in (chunks.data or [])]
        context = "\n\n".join(slide_texts)[:4000]

        unit_name = unit_code
        try:
            unit_res = client.table("units").select("name").eq("code", unit_code).maybe_single().execute()
            if unit_res and unit_res.data and unit_res.data.get("name"):
                unit_name = unit_res.data["name"].strip()
        except Exception as unit_error:
            logger.warning("Could not resolve unit name for office-hours question: %s", unit_error)
        code_relevant = _contains_programming_evidence(f"{unit_name}\n{context}\n{question}")
        code_guidance = (
            "Use code only if it directly clarifies the programming concept in the lesson."
            if code_relevant else
            "Do not include code or pseudocode; explain with a subject-appropriate example, calculation, case, or comparison."
        )
        sys_inst = f"""You are the university lecturer for [{unit_code}: {unit_name}].
A student is in your office hours asking a question regarding Slides {start_page} to {end_page}.
Answer clearly and rigorously, grounded in the supplied lesson. {code_guidance}
Do not invent lecturer-specific exam questions or unsupported assessment rules."""

        user_p = f"""SLIDE CONTEXT (Slides {start_page} to {end_page}):
{context}

STUDENT'S QUESTION:
{question}

Professor's in-depth guidance:"""

        return await rag_router.generate_text(sys_inst, user_p, provider="gpt")

    async def search_and_create_curriculum(self, unit_code: str, query: str) -> Dict[str, Any]:
        """
        Retrieves matching books or documents across the unit matching a topic query,
        and provides direct lesson modules.
        """
        client = get_supabase_admin_client()
        # Find matching documents in unit
        docs_res = client.table("documents").select("id, title, page_count").eq("unit_code", unit_code).execute()
        docs = docs_res.data or []
        
        # If no documents uploaded yet for this unit, return clear guidance
        if not docs:
            return {
                "unit_code": unit_code,
                "query": query,
                "documents_found": [],
                "message": f"No course materials uploaded for {unit_code} yet. Upload lecture notes or a textbook to activate lesson-by-lesson teaching."
            }

        # Vector search top matching chunks to identify the best document
        query_vec = embedding_service.get_embedding(f"{unit_code} {query}")
        matches = await match_unit_chunks_rpc(
            unit_code=unit_code,
            query_embedding=query_vec,
            match_threshold=0.55,
            match_count=10
        )

        matched_doc_id = None
        if matches:
            matched_doc_id = matches[0].get("document_id")

        if not matched_doc_id:
            matched_doc_id = docs[0]["id"]

        syllabus = await self.get_document_syllabus(matched_doc_id)
        syllabus["available_documents"] = docs
        return syllabus


professor_course_service = ProfessorCourseService()
