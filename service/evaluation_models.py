"""Portable evaluation files. Never trust a file's document identifiers as permissions."""

from collections import Counter
from collections.abc import Iterable
from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, StrictBool, StringConstraints, model_validator

from service import schemas as s

Count = Annotated[int, Field(strict=True, ge=0, le=500)]
Code = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,64}$")]
Text = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=2000, pattern=r"^[^\x00]+$"
    ),
]
Task = Literal["retrieval", "retrieval_reasoning", "abstention"]
Difficulty = Literal["easy", "complex"]
Scope = Literal["single", "multi"]
Line = Annotated[int, Field(strict=True, ge=1, le=10000000)]


Category = Literal["direct", "multi", "reasoning", "abstention"]


def category(task: Task, scope: Scope) -> Category:
    # Historical files can combine reasoning or abstention with multiple sources.
    if task == "abstention":
        return "abstention"
    if scope == "multi":
        return "multi"
    return "reasoning" if task == "retrieval_reasoning" else "direct"


class EvaluationCounts(s.Payload):
    total: Annotated[int, Field(strict=True, ge=1, le=500)]
    direct: Count
    multi: Count
    reasoning: Count
    abstention: Count

    @model_validator(mode="after")
    def check_counts(self) -> Self:
        if self.direct + self.multi + self.reasoning + self.abstention != self.total:
            raise ValueError("Invalid distribution")
        return self


class EvaluationPlan(EvaluationCounts):
    title: s.Name
    language: s.Language

    @classmethod
    def from_categories(
        cls, title: str, language: s.Language, categories: Iterable[Category]
    ) -> Self:
        counts = Counter(categories)
        return cls(
            title=title,
            language=language,
            total=counts.total(),
            direct=counts["direct"],
            multi=counts["multi"],
            reasoning=counts["reasoning"],
            abstention=counts["abstention"],
        )


class ExpectedAnswer(s.Payload):
    content: Text
    format: Text


class EvaluationReference(s.Payload):
    document_id: Code
    lines: list[Line] = Field(default_factory=list, max_length=100)
    position: Line | None = None
    quote: Text | None = None

    @model_validator(mode="after")
    def location(self) -> Self:
        if not self.lines and self.position is None:
            raise ValueError("Missing position")
        return self


class EvaluationQuestion(s.Payload):
    id: Code
    question: s.Question
    difficulty: Difficulty
    document_scope: Scope
    task: Task
    answerable: StrictBool
    expected_answer: ExpectedAnswer
    expected_document_ids: list[Code] = Field(max_length=8)
    references: list[EvaluationReference] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def consistency(self) -> Self:
        ids = {ref.document_id for ref in self.references}
        if (
            (len(ids) == 1) != (self.document_scope == "single")
            or self.answerable != (self.task != "abstention")
            or sorted(self.expected_document_ids)
            != sorted(ids if self.answerable else [])
        ):
            raise ValueError("Inconsistent evidence")
        return self


class EvaluationDocument(BaseModel):
    title: Text
    sha256: str = Field(pattern="^[0-9a-f]{64}$")
    version: Line | None = None


def normalized(question: str) -> str:
    return " ".join(question.casefold().split()).strip(" ?.！!")


class EvaluationFile(BaseModel):
    title: s.Name
    language: s.Language
    documents: dict[Code, EvaluationDocument] = Field(min_length=1, max_length=2000)
    questions: list[EvaluationQuestion] = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def unique(self) -> Self:
        if (
            any(not normalized(q.question) for q in self.questions)
            or len({q.id for q in self.questions}) != len(self.questions)
            or len({normalized(q.question) for q in self.questions})
            != len(self.questions)
            or any(
                r.document_id not in self.documents
                for q in self.questions
                for r in q.references
            )
        ):
            raise ValueError("Duplicate or unknown reference")
        return self

    def plan(self) -> EvaluationPlan:
        return EvaluationPlan.from_categories(
            self.title,
            self.language,
            (category(q.task, q.document_scope) for q in self.questions),
        )


class EvaluationExport(EvaluationFile):
    corpus: dict[str, int]
    evaluation: dict[str, str]
    summary: EvaluationCounts


class EvaluationStart(s.Payload):
    mode: s.AnswerMode
    label: s.Name


class EvaluationConfig(BaseModel):
    label: str
    build: str
    provider: str
    model: str
    embedding: str


class EvaluationJob(BaseModel):
    id: UUID
    set_id: UUID
    created: datetime
    config: EvaluationConfig
    mode: s.AnswerMode | None
    status: Literal["running", "completed", "stopped", "failed"]
    processed: int
    correct: int
    errors: int
    error: str | None


class EvaluationSet(BaseModel):
    id: UUID
    created: datetime
    plan: EvaluationPlan
    size: int
    compatible: bool
    jobs: list[EvaluationJob]


class EvaluationOutput(BaseModel):
    answer: str
    citations: list[UUID]
    mode: Literal["fast", "deep_think"]
    ranked: list[UUID] | None = Field(default=None, max_length=5)
    phase: str = "completed"
    issues: list[str] = Field(default_factory=list)


class EvaluationRetrieval(BaseModel):
    """Evidence covered by the first five ranked passages, before generation."""

    documents_found: int
    documents_expected: int
    passages_found: int | None
    passages_expected: int | None

    @classmethod
    def measure(
        cls, question: EvaluationQuestion, ranked: list[tuple[str, int | None]]
    ) -> Self | None:
        if not question.answerable:
            return None
        top = ranked[:5]
        documents = set(question.expected_document_ids)
        positions = {(r.document_id, r.position) for r in question.references}
        # Older imports can identify only lines. Don't silently score the
        # subset with known passage positions as if it were the entire key.
        located = all(position is not None for _, position in positions)
        return cls(
            documents_found=len(documents.intersection(doc for doc, _ in top)),
            documents_expected=len(documents),
            passages_found=len(positions.intersection(top)) if located else None,
            passages_expected=len(positions) if located else None,
        )


class EvaluationResult(BaseModel):
    question_id: Code
    mode: s.AnswerMode
    answer: str
    cited_document_ids: list[str]
    abstained: bool
    correct: bool
    reason: Literal[
        "judged",
        "abstained",
        "missing_answer",
        "unexpected_answer",
        "missing_source",
        "error",
    ]
    feedback: str = ""
    format_ok: bool | None = None
    override: bool | None = None
    retrieval: EvaluationRetrieval | None = None
    error_stage: Literal["answer", "judge"] | None = None

    def passed(self) -> bool:
        return self.correct if self.override is None else self.override


class EvaluationReview(s.Payload):
    question_id: Code
    correct: StrictBool | None


class EvaluationReport(BaseModel):
    job: EvaluationJob
    results: list[EvaluationResult]
