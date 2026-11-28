from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db

router = APIRouter(prefix="/api/ingest", tags=["ingest"])


@router.post("/dataset")
async def ingest_dataset(file: UploadFile, db: Session = Depends(get_db)) -> dict:
    if not file.filename or not file.filename.endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="upload the PS01 .xlsx file")
    payload = await file.read()

    # The heavy lifting lives in scripts/ingest_dataset.py so CLI and API share
    # one idempotent implementation.
    from scripts.ingest_dataset import ingest_xlsx

    try:
        counts = ingest_xlsx(db, payload)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return {"status": "ingested", "row_counts": counts}
