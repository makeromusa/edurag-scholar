import re
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Sequence, Tuple


_CAT_PATTERN = re.compile(r"\bcat(?:\s*(?:i{1,3}|[1-3]))?\b|\bcontinuous assessment\b|\bmid[- ]?term\b|\bmid[- ]?semester\b", re.I)
_EXAM_PATTERN = re.compile(r"\bexam(?:ination)?\b|\bpast paper\b|\bsupplementary\b|\bfinal paper\b", re.I)
_NON_EXAM_PATTERN = re.compile(r"\bassignment\b|\bhomework\b|\bquiz\b", re.I)
_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")


def is_cat_assessment(exam_type: str) -> bool:
    return bool(_CAT_PATTERN.search(exam_type or ""))


def classify_assessment_document(document: Dict[str, Any]) -> Optional[str]:
    title = str(document.get("title") or "")
    category = str(document.get("category") or "").lower()
    file_type = str(document.get("file_type") or "").lower()

    if _CAT_PATTERN.search(title):
        return "cat"
    if _NON_EXAM_PATTERN.search(title):
        return None
    if category == "exam" or file_type == "past_paper" or _EXAM_PATTERN.search(title):
        return "exam"
    return None


def select_assessment_documents(
    documents: Sequence[Dict[str, Any]],
    requested_cat: bool,
    limit: int = 2,
) -> List[Tuple[Dict[str, Any], str]]:
    classified = []
    for document in documents:
        kind = classify_assessment_document(document)
        if kind is not None:
            classified.append((document, kind))
    preferred_kind = "cat" if requested_cat else "exam"
    preferred = [item for item in classified if item[1] == preferred_kind]
    fallback = [item for item in classified if item[1] != preferred_kind]
    return (preferred or fallback)[:limit]


def extract_exam_question_texts(exam_data: Dict[str, Any]) -> List[str]:
    if not isinstance(exam_data, dict):
        return []
    questions: List[str] = []
    for question in exam_data.get("questions") or []:
        if not isinstance(question, dict):
            continue
        parts = [str(question.get("stem") or "")]
        parts.extend(
            str(sub_question.get("text") or "")
            for sub_question in question.get("sub_questions") or []
            if isinstance(sub_question, dict)
        )
        text = " ".join(part for part in parts if part).strip()
        if text:
            questions.append(text)
    return questions


def _normalized_question(text: str) -> str:
    return " ".join(_TOKEN_PATTERN.findall(text.lower()))


def _normalized_unit_code(unit_code: str) -> str:
    return "".join(unit_code.split()).lower()


def question_similarity(left: str, right: str) -> float:
    left_normalized = _normalized_question(left)
    right_normalized = _normalized_question(right)
    if not left_normalized or not right_normalized:
        return 0.0
    sequence_score = SequenceMatcher(None, left_normalized, right_normalized).ratio()
    left_words = set(left_normalized.split())
    right_words = set(right_normalized.split())
    union = left_words | right_words
    word_score = len(left_words & right_words) / len(union) if union else 0.0
    return max(sequence_score, word_score)


def find_duplicate_question_pairs(
    exam_data: Dict[str, Any],
    previous_questions: Sequence[str],
    threshold: float = 0.88,
) -> List[str]:
    current: List[Tuple[str, str]] = []
    for index, question in enumerate(exam_data.get("questions") or []):
        if not isinstance(question, dict):
            continue
        text = " ".join(extract_exam_question_texts({"questions": [question]}))
        if text:
            current.append((str(question.get("question_number") or f"Question {index + 1}"), text))

    duplicates: List[str] = []
    for index, (label, text) in enumerate(current):
        for previous_label, previous_text in current[:index]:
            if question_similarity(text, previous_text) >= threshold:
                duplicates.append(f"{label} substantially repeats {previous_label}")
                break
        if any(question_similarity(text, previous) >= threshold for previous in previous_questions):
            duplicates.append(f"{label} substantially repeats a recently generated question")
        if len(duplicates) >= 8:
            break
    return duplicates


def validate_exam_data(
    exam_data: Any,
    expected_unit_code: str,
    include_answers: bool,
    expected_total_marks: Optional[float] = None,
) -> List[str]:
    if not isinstance(exam_data, dict):
        return ["The response must be a JSON object."]

    errors: List[str] = []
    if _normalized_unit_code(str(exam_data.get("unit_code") or "")) != _normalized_unit_code(expected_unit_code):
        errors.append("The paper must use the requested unit code.")

    total_marks = exam_data.get("total_marks")
    if not isinstance(total_marks, (int, float)) or isinstance(total_marks, bool) or total_marks <= 0:
        errors.append("The paper must provide a positive total_marks value.")
    elif expected_total_marks is not None and abs(float(total_marks) - expected_total_marks) > 0.01:
        errors.append(f"The paper total_marks must match the expected {expected_total_marks:g}-mark format.")
    for field in ("time_allowed", "instructions"):
        if not str(exam_data.get(field) or "").strip():
            errors.append(f"The paper must include {field}.")

    questions = exam_data.get("questions")
    if not isinstance(questions, list) or not questions:
        return errors + ["The paper must contain at least one question."]

    question_numbers = []
    question_mark_totals: List[float] = []
    compulsory_mark_total = 0.0
    for question_index, question in enumerate(questions, start=1):
        label = str(question.get("question_number") or f"Question {question_index}") if isinstance(question, dict) else f"Question {question_index}"
        if not isinstance(question, dict):
            errors.append(f"{label} must be an object.")
            continue

        question_number = str(question.get("question_number") or "").strip().lower()
        if question_number:
            if question_number in question_numbers:
                errors.append(f"Question number {question.get('question_number')} is repeated.")
            question_numbers.append(question_number)

        question_marks = question.get("total_marks")
        sub_questions = question.get("sub_questions")
        if not isinstance(question_marks, (int, float)) or isinstance(question_marks, bool) or question_marks <= 0:
            errors.append(f"{label} must have a positive total_marks value.")
        else:
            question_mark_totals.append(float(question_marks))
            if question.get("is_compulsory") is True:
                compulsory_mark_total += float(question_marks)
        if not isinstance(question.get("is_compulsory"), bool):
            errors.append(f"{label} must specify whether it is compulsory.")
        if not isinstance(sub_questions, list) or not sub_questions:
            errors.append(f"{label} must contain at least one sub-question.")
            continue

        sub_marks: List[float] = []
        for sub_index, sub_question in enumerate(sub_questions, start=1):
            sub_label = f"{label} part {sub_index}"
            if not isinstance(sub_question, dict):
                errors.append(f"{sub_label} must be an object.")
                continue
            if not str(sub_question.get("text") or "").strip():
                errors.append(f"{sub_label} must contain question text.")
            marks = sub_question.get("marks")
            if not isinstance(marks, (int, float)) or isinstance(marks, bool) or marks <= 0:
                errors.append(f"{sub_label} must have a positive marks value.")
            else:
                sub_marks.append(float(marks))
            if include_answers and not str(sub_question.get("model_answer") or "").strip():
                errors.append(f"{sub_label} must include a model answer.")

        if (
            isinstance(question_marks, (int, float))
            and not isinstance(question_marks, bool)
            and len(sub_marks) == len(sub_questions)
            and abs(sum(sub_marks) - float(question_marks)) > 0.01
        ):
            errors.append(f"{label} sub-question marks must add up to its total_marks.")

    if isinstance(total_marks, (int, float)) and not isinstance(total_marks, bool) and question_mark_totals:
        if compulsory_mark_total > float(total_marks):
            errors.append("Compulsory question marks cannot exceed the paper total_marks.")
        if all(
            isinstance(question, dict) and question.get("is_compulsory") is True
            for question in questions
        ) and abs(sum(question_mark_totals) - float(total_marks)) > 0.01:
            errors.append("All-compulsory question marks must add up to the paper total_marks.")

    return errors
