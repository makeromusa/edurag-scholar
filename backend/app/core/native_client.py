import json
import logging
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from typing import List, Dict, Any, Optional
import requests
from app.core.config import settings

logger = logging.getLogger(__name__)


def generate_gemini_content(
    system_instruction: str,
    user_prompt: str,
    image_base64: Optional[str] = None,
    mime_type: str = "image/jpeg",
    temperature: float = 0.2,
) -> str:
    """
    Executes a Gemini generation call with optional multimodal image support.
    Uses native HTTP requests across all platforms. Falls back to PowerShell
    WinHTTP bridge on Windows only if the requests library call fails (text-only).
    """
    api_key = settings.GEMINI_API_KEY
    preferred_model = settings.GEMINI_MODEL or "gemini-3.5-flash"
    models_to_try = [preferred_model, "gemini-3.5-flash", "gemini-flash-latest"]
    # Deduplicate while preserving priority
    ordered_models = []
    for m in models_to_try:
        if m not in ordered_models:
            ordered_models.append(m)

    # Direct HTTPS call across all platforms (Linux/Azure and Windows) with multi-model resilience
    for model in ordered_models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        try:
            parts: List[Dict[str, Any]] = [{"text": user_prompt}]
            if image_base64:
                parts.append({
                    "inline_data": {
                        "mime_type": mime_type,
                        "data": image_base64
                    }
                })

            payload = {
                "system_instruction": {"parts": [{"text": system_instruction}]},
                "contents": [{"parts": parts}],
                "generationConfig": {"temperature": temperature},
            }
            r = requests.post(url, json=payload, timeout=40)
            data = r.json()
            if "candidates" in data and data["candidates"]:
                return data["candidates"][0]["content"]["parts"][0]["text"]
            logger.warning(f"Gemini model {model} returned non-candidate response: {data}")
        except Exception as e:
            logger.warning(f"Direct Gemini call with {model} failed: {e}")

    # Windows fallback via WinHTTP if requests failed on Windows (text-only, no image)
    if sys.platform == "win32" and not image_base64:
        combined_prompt = f"{system_instruction}\n\n{user_prompt}".replace('"', '\\"').replace("'", "''")
        ps_script = f"""
$headers = @{{
    'Content-Type' = 'application/json'
    'X-goog-api-key' = '{api_key}'
}}
$body = '{{"contents":[{{"parts":[{{"text":"{combined_prompt}"}}]}}]}}'
$res = Invoke-RestMethod -Uri 'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent' -Method Post -Headers $headers -Body $body -ContentType 'application/json'
$res.candidates[0].content.parts[0].text
"""
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                capture_output=True,
                text=True,
                timeout=40
            )
            if proc.returncode != 0:
                logger.error(f"PowerShell WinHTTP call failed: {proc.stderr}")
                return "⚠️ Error contacting Gemini via native bridge."
            return proc.stdout.strip()
        except Exception as e:
            logger.error(f"Exception during native Gemini generation: {e}")
            return f"⚠️ Generation error: {e}"

    return "⚠️ No LLM generation engine available."


def get_gemini_embeddings_batch(texts: List[str], batch_size: int = 80) -> List[List[float]]:
    """
    High-performance concurrent batch embedding via Gemini batchEmbedContents API.
    Processes multiple batches simultaneously using ThreadPoolExecutor with automatic fallback
    from gemini-embedding-2 to gemini-embedding-001 for sub-5s processing on 500+ pages.
    """
    if not texts:
        return []

    api_key = settings.GEMINI_API_KEY

    def process_single_batch(batch: List[str]) -> List[List[float]]:
        # Fast automatic fallback: Try gemini-embedding-2, if 429 or error, fallback to gemini-embedding-001
        for model_name in ["gemini-embedding-2", "gemini-embedding-001"]:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:batchEmbedContents?key={api_key}"
            requests_payload = []
            for t in batch:
                clean_t = (t or "").replace("\n", " ").strip()[:6000]
                if not clean_t:
                    clean_t = "Academic study material content"
                requests_payload.append({
                    "model": f"models/{model_name}",
                    "content": {"parts": [{"text": clean_t}]},
                    "output_dimensionality": 1536
                })
            try:
                r = requests.post(url, json={"requests": requests_payload}, timeout=35)
                if r.status_code == 200:
                    data = r.json()
                    embs = []
                    for emb in data.get("embeddings", []):
                        vals = emb.get("values", [])
                        embs.append(vals if len(vals) == 1536 else [0.0] * 1536)
                    if len(embs) == len(batch):
                        return embs
                elif r.status_code == 429:
                    logger.warning(f"Gemini {model_name} 429 rate limit hit, immediately switching to alternate model...")
                    continue
                else:
                    logger.warning(f"batchEmbedContents with {model_name} returned status {r.status_code}: {r.text[:120]}")
                    continue
            except Exception as e:
                logger.warning(f"Batch embedding HTTP call failed for {model_name}: {e}")
                continue

        return [[0.0] * 1536] * len(batch)

    batches = [texts[i:i + batch_size] for i in range(0, len(texts), batch_size)]
    if len(batches) <= 1:
        return process_single_batch(batches[0]) if batches else []

    # Process batches concurrently (max 2 parallel workers to avoid connection spikes)
    with ThreadPoolExecutor(max_workers=min(len(batches), 2)) as executor:
        results = list(executor.map(process_single_batch, batches))

    all_embeddings: List[List[float]] = []
    for res in results:
        all_embeddings.extend(res)

    return all_embeddings


def get_gemini_embedding_native(text: str) -> List[float]:
    """
    Generates 1536-dimensional embeddings via Gemini with automatic fallback from
    gemini-embedding-2 to gemini-embedding-001.
    Gracefully returns zero vector fallback if API fails or quota exceeded.
    """
    api_key = settings.GEMINI_API_KEY
    clean_text = (text or "").replace("\n", " ").strip()[:6000]
    if not clean_text:
        clean_text = "Academic study material content"

    payload = {
        "content": {"parts": [{"text": clean_text}]},
        "output_dimensionality": 1536
    }
    for model_name in ["gemini-embedding-2", "gemini-embedding-001"]:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:embedContent?key={api_key}"
            r = requests.post(url, json=payload, timeout=10)
            if r.status_code == 200:
                data = r.json()
                if "embedding" in data and "values" in data["embedding"]:
                    return data["embedding"]["values"]
        except Exception as e:
            logger.warning(f"Gemini single embedding with {model_name} failed: {e}")
            continue

    return [0.0] * 1536
