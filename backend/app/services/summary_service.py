import asyncio
import json
import os
from typing import Dict, Any, List, Optional

import edge_tts

from app.config import settings
from app.core.llm_client import chat_completion, parse_json_with_retry
from app.schemas.summary import SummaryResult, SummaryResponse
from app.services.vector_store import get_document_chunks

SUMMARY_DIR = os.path.join(settings.STORAGE_DIR, "summaries")
AUDIO_DIR = os.path.join(settings.STORAGE_DIR, "audio")

_LENGTH_GUIDANCE = {
    "short": "3-4 concise key points and a 2-sentence overview.",
    "medium": "5-7 clear key points and a 1-paragraph overview.",
    "detailed": "8-12 thorough key points with rich page references and a comprehensive overview.",
}


def _batch_chunks(chunks: List[Dict[str, Any]], max_chars: int = 6000) -> List[str]:
    batches: List[str] = []
    current: List[str] = []
    current_len = 0
    for c in chunks:
        entry = f"[Page {c['page']}] {c['text']}"
        if current and current_len + len(entry) > max_chars:
            batches.append("\n\n".join(current))
            current = [entry]
            current_len = len(entry)
        else:
            current.append(entry)
            current_len += len(entry)
    if current:
        batches.append("\n\n".join(current))
    return batches


async def _generate_tts_mp3(text: str, out_path: str, language: str) -> None:
    voice = "ar-EG-SalmaNeural" if language == "ar" else "en-US-AriaNeural"
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(out_path)


def _ensure_narration(summary: SummaryResult, audio_filename: str, language: str) -> str:
    os.makedirs(AUDIO_DIR, exist_ok=True)
    out_path = os.path.join(AUDIO_DIR, audio_filename)
    if not os.path.exists(out_path):
        script_parts = [summary.overview] + summary.key_points
        narration_text = "\n".join(script_parts)
        asyncio.run(_generate_tts_mp3(narration_text, out_path, language))
    return f"/summarize/audio/{audio_filename}"


def summarize_document(
    tenant_id: str,
    doc_id: str,
    filename: str,
    length: str = "medium",
    language: str = "en",
    narrate: bool = False,
) -> SummaryResponse:
    os.makedirs(SUMMARY_DIR, exist_ok=True)
    cache_key = f"{tenant_id}_{doc_id}_{length}_{language}"
    cache_path = os.path.join(SUMMARY_DIR, f"{cache_key}.json")
    audio_filename = f"{cache_key}.mp3"

    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            cached_data = json.load(f)
        summary = SummaryResult.model_validate(cached_data)
        audio_url = _ensure_narration(summary, audio_filename, language) if narrate else None
        return SummaryResponse(
            doc_id=doc_id,
            filename=filename,
            language=language,
            length=length,
            summary=summary,
            audio_url=audio_url,
            cached=True,
        )

    chunks = get_document_chunks(tenant_id=tenant_id, doc_id=doc_id, limit=250)
    if not chunks:
        raise ValueError("No indexed content found for this document.")

    batches = _batch_chunks(chunks)
    lang_label = "Arabic" if language == "ar" else "English"
    total_metrics: Dict[str, Any] = {"latency_ms": 0.0, "est_cost_usd": 0.0}

    # Map phase (if document spans multiple batches)
    if len(batches) > 1:
        map_notes: List[str] = []
        for idx, batch in enumerate(batches, start=1):
            note, m = chat_completion(
                [
                    {
                        "role": "system",
                        "content": f"Extract key points with page numbers [p.X] in {lang_label}. Be faithful to the source.",
                    },
                    {"role": "user", "content": f"Section {idx}:\n{batch}"},
                ],
                temperature=0.2,
                max_tokens=900,
            )
            map_notes.append(note)
            total_metrics["latency_ms"] += m["latency_ms"]
            total_metrics["est_cost_usd"] += m["est_cost_usd"]
        combined_source = "\n\n---\n\n".join(map_notes)
    else:
        combined_source = batches[0]

    # Reduce phase -> strictly typed Pydantic JSON
    guidance = _LENGTH_GUIDANCE.get(length, _LENGTH_GUIDANCE["medium"])
    reduce_messages = [
        {
            "role": "system",
            "content": (
                f"You are an academic summarizer. Output ONLY valid JSON in {lang_label} matching:\n"
                '{"overview": "string", "key_points": ["string", ...], "page_references": ["Topic (p. X)", ...]}\n'
                f"Target length: {guidance}"
            ),
        },
        {
            "role": "user",
            "content": f"Summarize the following document content:\n\n{combined_source}",
        },
    ]

    summary, reduce_metrics = parse_json_with_retry(reduce_messages, SummaryResult, temperature=0.2)
    total_metrics["latency_ms"] = round(total_metrics["latency_ms"] + reduce_metrics["latency_ms"], 1)
    total_metrics["est_cost_usd"] = round(total_metrics["est_cost_usd"] + reduce_metrics["est_cost_usd"], 6)

    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(summary.model_dump(), f, ensure_ascii=False, indent=2)

    audio_url: Optional[str] = _ensure_narration(summary, audio_filename, language) if narrate else None

    return SummaryResponse(
        doc_id=doc_id,
        filename=filename,
        language=language,
        length=length,
        summary=summary,
        audio_url=audio_url,
        cached=False,
        metrics=total_metrics,
    )
