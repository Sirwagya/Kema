from io import BytesIO
from uuid import uuid4

import openpyxl
import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.db.session import engine
from app.models import Chunk, Document, Project
from app.services import llm
from scripts.ingest_dataset import SHEETS, ingest_xlsx


def _workbook(project_id: str, doc_id: str, body: str, *, extra_project: str | None = None) -> bytes:
    book = openpyxl.Workbook()
    book.remove(book.active)
    for name, (_, columns) in SHEETS.items():
        book.create_sheet(name).append(columns)
    book['Projects'].append([project_id, 'Demo project'])
    if extra_project is not None:
        book['Projects'].append([extra_project, 'Second project'])
    book['Documents'].append([
        doc_id, project_id, 'Demo document', 'Approved', '2026-08-08 09:00',
        None, 'Internal', None, body,
    ])
    payload = BytesIO()
    book.save(payload)
    book.close()
    return payload.getvalue()


def test_ingest_appends_records_and_rolls_back_conflicting_uploads(monkeypatch):
    monkeypatch.setattr(llm, 'get_embedder', llm.LocalHashEmbedder)
    try:
        connection = engine.connect()
    except OperationalError:
        pytest.skip('database not reachable')

    suffix = uuid4().hex
    base_project, base_doc = f'P-base-{suffix}', f'D-base-{suffix}'
    new_project, new_doc = f'P-new-{suffix}', f'D-new-{suffix}'
    rejected_project = f'P-rejected-{suffix}'

    with connection, connection.begin() as transaction:
        with Session(bind=connection, join_transaction_mode='create_savepoint') as db:
            original = _workbook(base_project, base_doc, 'Original approval')
            ingest_xlsx(db, original, add_fixtures=False)
            chunk_query = select(Chunk.chunk_id).where(Chunk.source_id == base_doc)
            original_chunk = db.scalars(chunk_query).one()

            supplement = _workbook(new_project, new_doc, 'New approval')
            counts = ingest_xlsx(db, supplement, add_fixtures=False)
            assert counts['documents'] == counts['chunks'] == 1
            assert db.get(Document, base_doc).body == 'Original approval'
            assert db.scalars(chunk_query).one() == original_chunk
            assert not any(ingest_xlsx(db, supplement, add_fixtures=False).values())

            conflicting = _workbook(base_project, base_doc, 'Changed approval', extra_project=rejected_project)
            with pytest.raises(ValueError, match='already exists with different data'):
                ingest_xlsx(db, conflicting, add_fixtures=False)
            assert db.get(Project, rejected_project) is None
            assert db.get(Document, base_doc).body == 'Original approval'
            assert db.scalars(chunk_query).one() == original_chunk
        transaction.rollback()
