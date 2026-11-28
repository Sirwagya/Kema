"""SQLAlchemy models mirroring the PS01 dataset tables (TRD section 3)."""

from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import BigInteger, Boolean, Date, DateTime, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


class Person(Base):
    __tablename__ = "people"
    person_id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str | None]
    team: Mapped[str | None]
    role: Mapped[str | None]  # Manager | Contributor


class Project(Base):
    __tablename__ = "projects"
    project_id: Mapped[str] = mapped_column(String, primary_key=True)
    project: Mapped[str | None]


class Document(Base):
    __tablename__ = "documents"
    doc_id: Mapped[str] = mapped_column(String, primary_key=True)
    project_id: Mapped[str | None] = mapped_column(String)
    title: Mapped[str | None]
    status: Mapped[str | None]  # Draft | Approved | Unapproved | Reference
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    author_id: Mapped[str | None] = mapped_column(String)
    visibility: Mapped[str | None]  # Internal | Restricted
    supersedes_doc: Mapped[str | None] = mapped_column(String)
    body: Mapped[str | None] = mapped_column(Text)


class Message(Base):
    __tablename__ = "messages"
    message_id: Mapped[str] = mapped_column(String, primary_key=True)
    project_id: Mapped[str | None] = mapped_column(String)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    author_id: Mapped[str | None] = mapped_column(String)
    channel: Mapped[str | None]  # chat | email | ticket comment
    visibility: Mapped[str | None]
    body: Mapped[str | None] = mapped_column(Text)


class Task(Base):
    __tablename__ = "tasks"
    task_id: Mapped[str] = mapped_column(String, primary_key=True)
    project_id: Mapped[str | None] = mapped_column(String)
    owner_id: Mapped[str | None] = mapped_column(String)
    title: Mapped[str | None]
    status: Mapped[str | None]
    due_date: Mapped[date | None] = mapped_column(Date)
    source_doc: Mapped[str | None] = mapped_column(String)
    visibility: Mapped[str | None]


class Meeting(Base):
    __tablename__ = "meetings"
    meeting_id: Mapped[str] = mapped_column(String, primary_key=True)
    project_id: Mapped[str | None] = mapped_column(String)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    chair_id: Mapped[str | None] = mapped_column(String)
    visibility: Mapped[str | None]
    transcript_excerpt: Mapped[str | None] = mapped_column(Text)


class PracticeQuery(Base):
    __tablename__ = "practice_queries"
    query_id: Mapped[str] = mapped_column(String, primary_key=True)
    project_id: Mapped[str | None] = mapped_column(String)
    viewer_role: Mapped[str | None]
    question: Mapped[str | None] = mapped_column(Text)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AccessRule(Base):
    __tablename__ = "access_rules"
    viewer_role: Mapped[str] = mapped_column(String, primary_key=True)
    allowed_visibility: Mapped[list[str]] = mapped_column(ARRAY(String))


class Chunk(Base):
    __tablename__ = "chunks"
    chunk_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source_table: Mapped[str | None]
    source_id: Mapped[str | None] = mapped_column(String)
    project_id: Mapped[str | None] = mapped_column(String)
    visibility: Mapped[str | None]
    ts: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    body: Mapped[str | None] = mapped_column(Text)
    # Dimension comes from settings; default matches the TRD (1536).
    embedding: Mapped[list[float] | None] = mapped_column(
        Vector(get_settings().embedding_dim)
    )
    # tsv is a generated column; never written directly.


class LoggedQuery(Base):
    __tablename__ = "queries"
    query_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    question: Mapped[str] = mapped_column(Text)
    viewer_role: Mapped[str]
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    answer: Mapped[str | None] = mapped_column(Text)
    cited_ids: Mapped[list[str] | None] = mapped_column(ARRAY(String))
    refused: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    flagged_input: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    flagged_context: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
