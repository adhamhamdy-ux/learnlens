import uuid
from typing import Dict, List, Optional
from sqlalchemy.orm import Session

from app.core.llm_client import parse_json_with_retry
from app.db.models import Quiz
from app.schemas.quiz import (
    QuizOut,
    QuizPayload,
    QuizSubmitResponse,
    QuestionFeedback,
)
from app.services.vector_store import get_document_chunks


def generate_quiz(
    db: Session,
    tenant_id: str,
    doc_id: str,
    num_questions: int = 5,
    difficulty: str = "medium",
    language: str = "en",
    page_start: Optional[int] = None,
    page_end: Optional[int] = None,
) -> QuizOut:
    chunks = get_document_chunks(
        tenant_id=tenant_id,
        doc_id=doc_id,
        page_start=page_start,
        page_end=page_end,
        limit=120,
    )
    if not chunks:
        raise ValueError("No chunks found for the selected document / page range.")

    # Cap context length to stay well within token budgets
    source_parts: List[str] = []
    total_chars = 0
    for c in chunks:
        part = f"[Page {c['page']}] {c['text']}"
        if total_chars + len(part) > 12000:
            break
        source_parts.append(part)
        total_chars += len(part)
    source_text = "\n\n".join(source_parts)

    lang_label = "Arabic" if language == "ar" else "English"
    messages = [
        {
            "role": "system",
            "content": (
                f"You are an educational quiz generator. Create {num_questions} multiple-choice questions "
                f"at {difficulty} difficulty in {lang_label} strictly from the provided source text.\n"
                "Return ONLY valid JSON matching this exact schema:\n"
                '{"questions": [{"question": "...", "options": ["opt1", "opt2", "opt3", "opt4"], '
                '"answer": "exact text of correct option", "explanation": "...", "source_page": 1}]}\n'
                "Every question MUST have exactly 4 options and an integer source_page from [Page X]."
            ),
        },
        {"role": "user", "content": source_text},
    ]

    payload, _ = parse_json_with_retry(messages, QuizPayload, temperature=0.3, max_tokens=3000)

    quiz_id = str(uuid.uuid4())
    quiz_row = Quiz(
        id=quiz_id,
        tenant_id=tenant_id,
        doc_id=doc_id,
        questions_json=[q.model_dump() for q in payload.questions],
    )
    db.add(quiz_row)
    db.commit()

    return QuizOut(quiz_id=quiz_id, doc_id=doc_id, questions=payload.questions)


def grade_quiz(
    db: Session,
    tenant_id: str,
    quiz_id: str,
    answers: Dict[int, str],
) -> QuizSubmitResponse:
    quiz_row = (
        db.query(Quiz)
        .filter(Quiz.id == quiz_id, Quiz.tenant_id == tenant_id)
        .first()
    )
    if not quiz_row:
        raise ValueError("Quiz not found for this tenant.")

    questions = quiz_row.questions_json
    feedback: List[QuestionFeedback] = []
    correct_count = 0

    for idx, q in enumerate(questions):
        selected = answers.get(idx, "")
        correct_answer = q["answer"]
        is_correct = selected.strip() == correct_answer.strip()
        if is_correct:
            correct_count += 1
        feedback.append(
            QuestionFeedback(
                question_index=idx,
                question=q["question"],
                selected=selected,
                correct_answer=correct_answer,
                is_correct=is_correct,
                explanation=q["explanation"],
                source_page=int(q["source_page"]),
            )
        )

    total = len(questions)
    score_percent = round((correct_count / total) * 100, 1) if total else 0.0
    quiz_row.score = score_percent
    db.commit()

    return QuizSubmitResponse(
        quiz_id=quiz_id,
        score_percent=score_percent,
        correct_count=correct_count,
        total_questions=total,
        feedback=feedback,
    )
