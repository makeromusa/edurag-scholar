import json
import re
from typing import Any, Dict, List


def _normalize_question(text: str) -> str:
    text = re.sub(
        r"\bquestion\s+(?:no\.?\s*)?(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\(?\s*\d+\s*marks?\s*\)?", " ", text, flags=re.IGNORECASE)
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def parse_answer_items(raw_response: str, extracted_text: str) -> List[Dict[str, Any]]:
    """Parse and validate generated answers against the uploaded paper text."""
    response = (raw_response or "").strip()
    if response.startswith("```"):
        response = response[3:].strip()
        if response.lower().startswith("json"):
            response = response[4:].strip()
        if response.endswith("```"):
            response = response[:-3].strip()

    try:
        parsed = json.loads(response)
    except (TypeError, ValueError) as exc:
        raise ValueError("The answer service returned invalid JSON.") from exc

    if isinstance(parsed, dict):
        if isinstance(parsed.get("answers"), list):
            parsed = parsed["answers"]
        elif isinstance(parsed.get("questions"), list):
            parsed = parsed["questions"]
        elif "question" in parsed or "detailed_answer" in parsed:
            parsed = [parsed]
        else:
            raise ValueError("The answer service returned no answer list.")
    if not isinstance(parsed, list) or not parsed:
        raise ValueError("The answer service returned no solved questions.")

    normalized_source = _normalize_question(extracted_text)
    items = []
    for index, item in enumerate(parsed, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"Answer {index} is not a question-and-answer object.")
        question = item.get("question")
        answer = item.get("detailed_answer")
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"Answer {index} is missing its original question.")
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError(f"Answer {index} is missing its detailed answer.")
        normalized_question = _normalize_question(question)
        if not normalized_question or normalized_question not in normalized_source:
            raise ValueError(f"Answer {index} does not match a question in the uploaded paper.")
        items.append({
            **item,
            "question": question.strip(),
            "detailed_answer": answer.strip(),
        })

    return items
