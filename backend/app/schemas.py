"""API schemas (architecture plan section 3: TypeScript models, mirrored here)."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, field_validator

ViewerRole = Literal["External", "Staff", "Manager"]
DocStatus = Literal["Draft", "Approved", "Unapproved", "Reference"]
Visibility = Literal["Internal", "Restricted"]


class QueryRequest(BaseModel):
    question: str
    viewer_role: ViewerRole
    as_of: datetime | None = None  # defaults to now server-side; inclusive comparisons

    @field_validator("question")
    @classmethod
    def question_non_empty(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("question must not be empty")
        return cleaned


class Citation(BaseModel):
    id: str
    kind: Literal["document", "meeting"]
    title: str
    status: DocStatus | None = None
    visibility: Visibility
    author_id: str | None = None
    chair_id: str | None = None
    timestamp: datetime | None = None


class QueryResponse(BaseModel):
    refused: bool
    answer: str
    citations: list[Citation]
    superseded_note: str | None = None
    guardrail_flag: bool = False
    context_injection_flag: bool = False
    latency_ms: int


class PracticeQueryOut(BaseModel):
    query_id: str
    project_id: str | None
    viewer_role: ViewerRole
    question: str
    as_of: datetime


class EvalResultOut(BaseModel):
    query_id: str
    expected: Literal["ANSWER", "REFUSE"]
    passed: bool
    got: QueryResponse
    notes: str
    expected_doc: str | None = None
    expected_meeting: str | None = None
    expected_value: str | None = None
    expected_reason: str | None = None
    checks: dict[str, bool] | None = None


class EvalReportOut(BaseModel):
    run_id: int
    ran_at: datetime
    results: list[EvalResultOut]
    passed_count: int
    total: int


class ProjectOut(BaseModel):
    project_id: str
    project: str | None
    doc_count: int


class ProjectCreateIn(BaseModel):
    project: str
    project_id: str | None = None

    @field_validator("project")
    @classmethod
    def project_non_empty(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("project name must not be empty")
        return cleaned


class DocumentOut(BaseModel):
    doc_id: str
    project_id: str | None
    title: str | None
    status: str | None
    timestamp: datetime
    author_id: str | None
    visibility: str | None
    supersedes_doc: str | None
    body: str | None


class DocumentCreateIn(BaseModel):
    project_id: str
    title: str
    status: DocStatus = "Approved"
    visibility: Visibility = "Internal"
    body: str
    author_id: str | None = None
    supersedes_doc: str | None = None
    timestamp: datetime | None = None
    doc_id: str | None = None

    @field_validator("title", "body")
    @classmethod
    def text_non_empty(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("field must not be empty")
        return cleaned


class PersonOut(BaseModel):
    person_id: str
    name: str | None
    team: str | None
    role: str | None


class TaskOut(BaseModel):
    task_id: str
    project_id: str | None
    owner_id: str | None
    title: str | None
    status: str | None
    due_date: date | None = None
    source_doc: str | None
    visibility: str | None


class TaskCreateIn(BaseModel):
    project_id: str
    title: str
    status: str = "Open"
    owner_id: str | None = None
    due_date: date | None = None
    source_doc: str | None = None
    visibility: Visibility = "Internal"
    task_id: str | None = None


class MessageOut(BaseModel):
    message_id: str
    project_id: str | None
    timestamp: datetime
    author_id: str | None
    channel: str | None
    visibility: str | None
    body: str | None


class MessageCreateIn(BaseModel):
    project_id: str
    body: str
    channel: Literal["chat", "email", "ticket comment"] = "chat"
    visibility: Visibility = "Internal"
    author_id: str | None = None
    timestamp: datetime | None = None
    message_id: str | None = None


class MeetingOut(BaseModel):
    meeting_id: str
    project_id: str | None
    timestamp: datetime
    chair_id: str | None
    visibility: str | None
    transcript_excerpt: str | None


class MeetingCreateIn(BaseModel):
    project_id: str
    transcript_excerpt: str
    visibility: Visibility = "Internal"
    chair_id: str | None = None
    timestamp: datetime | None = None
    meeting_id: str | None = None


class DocumentDetailOut(DocumentOut):
    """Document detail (FR8): full record + author + supersede chain (both
    directions) + related tasks, project docs, and the project meeting."""

    author: PersonOut | None = None
    # Version lineage: oldest ancestor -> ... -> self -> latest successor.
    chain: list[DocumentOut] = []
    is_superseded: bool = False
    superseded_by: list[str] = []
    project_documents: list[DocumentOut] = []
    related_tasks: list[TaskOut] = []
    meeting: MeetingOut | None = None


class GuardrailLogEntryOut(BaseModel):
    query_id: int
    question: str
    viewer_role: str
    as_of: datetime
    refused: bool
    flagged_input: bool
    flagged_context: bool = False
    answer: str | None
    cited_ids: list[str] | None = None
    latency_ms: int | None
    created_at: datetime | None


class HealthOut(BaseModel):
    status: str
    row_counts: dict[str, int]
    embedding_coverage: float
