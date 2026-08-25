from fastapi import APIRouter

router = APIRouter()

@router.get("/health", summary="Health Check")
async def health_check():
    """
    Health check endpoint to verify backend service status.
    Returns:
        JSON with status: ok
    """
    return {"status": "ok"}
