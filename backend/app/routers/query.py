from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas import QueryRequest, QueryResponse, ViewerRole
from app.services.llm import LlmError, get_llm
from app.services.pipeline import run_pipeline

router = APIRouter(prefix="/api", tags=["query"])


@router.post("/query", response_model=QueryResponse)
def query(req: QueryRequest, db: Session = Depends(get_db)) -> QueryResponse:
    try:
        llm = get_llm()
    except LlmError as e:
        # Scaffold behavior: no provider configured yet -> deterministic refusal
        # rather than a 500, so the RBAC/refusal demo paths stay testable.
        if not req.viewer_role or req.viewer_role == "External":
            return QueryResponse(
                refused=True, answer="I don't have access to approved records on that.", citations=[], latency_ms=0
            )
        raise HTTPException(status_code=503, detail=str(e)) from e
    return run_pipeline(db, req, llm)


# Re-exported for OpenAPI typing of the role literal.
_ = ViewerRole
