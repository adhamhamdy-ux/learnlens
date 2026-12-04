from typing import List, Optional, Dict
from pydantic import BaseModel, Field, field_validator


class QuizGenerateRequest(BaseModel):
    doc_id: str
    tenant_id: str = "demo-tenant-a"
    num_questions: int = Field(default=5, ge=1, le=15)
    difficulty: str = "medium"  # easy | medium | hard
    language: str = "en"  # en | ar
    page_start: Optional[int] = None
    page_end: Optional[int] = None


class QuizQuestion(BaseModel):
    question: str
    options: List[str]
    answer: str
    explanation: str
    source_page: int

    @field_validator("options")
    @classmethod
    def check_four_options(cls, v: List[str]) -> List[str]:
        if len(v) != 4:
            raise ValueError("Each question must have exactly 4 options.")
        return v


class QuizPayload(BaseModel):
    questions: List[QuizQuestion]


class QuizOut(BaseModel):
    quiz_id: str
    doc_id: str
    questions: List[QuizQuestion]


class QuizSubmitRequest(BaseModel):
    quiz_id: str
    tenant_id: str = "demo-tenant-a"
    answers: Dict[int, str]  # question_index -> selected option text


class QuestionFeedback(BaseModel):
    question_index: int
    question: str
    selected: str
    correct_answer: str
    is_correct: bool
    explanation: str
    source_page: int


class QuizSubmitResponse(BaseModel):
    quiz_id: str
    score_percent: float
    correct_count: int
    total_questions: int
    feedback: List[QuestionFeedback]
