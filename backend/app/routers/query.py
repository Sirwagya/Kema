from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import QueryRequest, QueryResponse
from app.services.llm import LlmError, get_llm
from app.services.pipeline import run_pipeline

router = APIRouter(prefix="/api", tags=["query"])


@router.post("/query", response_model=QueryResponse)
def query(req: QueryRequest, db: Session = Depends(get_db)) -> QueryResponse:
    try:
        llm = get_llm()
    except LlmError:
        llm = None  # no provider configured: extractive local mode
    return run_pipeline(db, req, llm)
