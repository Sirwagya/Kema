from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.db.session import get_db, require_manager
from app.schemas import ViewerRole

router = APIRouter(prefix="/api/ingest", tags=["ingest"])


@router.post("/dataset")
async def ingest_dataset(
    file: UploadFile,
    _manager: ViewerRole = Depends(require_manager),
    db: Session = Depends(get_db),
) -> dict:
    if not file.filename or not file.filename.endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="upload the PS01 .xlsx file")
    payload = await file.read()

    # Runs as table owner since TRUNCATE requires table ownership; gated by Manager RBAC.
    from scripts.ingest_dataset import ingest_xlsx

    try:
        counts = ingest_xlsx(db, payload)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return {"status": "ingested", "row_counts": counts}
