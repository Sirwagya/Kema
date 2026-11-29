from fastapi import APIRouter, Depends, HTTPException, UploadFile

from app.db.session import require_manager
from app.schemas import ViewerRole
from app.services.jobs import get_job, is_ingest_running, start_ingest_job

router = APIRouter(prefix="/api/ingest", tags=["ingest"])

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
_READ_CHUNK_BYTES = 65536


@router.post("/dataset", status_code=202)
async def ingest_dataset(
    file: UploadFile,
    _manager: ViewerRole = Depends(require_manager),
) -> dict:
    if not file.filename or not file.filename.endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="upload the PS01 .xlsx file")
    if is_ingest_running():
        raise HTTPException(status_code=409, detail="an ingest job is already running")

    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_READ_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="dataset file exceeds 10 MiB limit")
        chunks.append(chunk)
    payload = b"".join(chunks)
    if not payload:
        raise HTTPException(status_code=400, detail="uploaded file is empty")

    try:
        job_id = start_ingest_job(payload)
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return {"job_id": job_id, "status": "running"}


@router.get("/jobs/{job_id}")
def ingest_job_status(
    job_id: str,
    _manager: ViewerRole = Depends(require_manager),
) -> dict:
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job not found")
    job.pop("started_at", None)
    return {"job_id": job_id, **job}
