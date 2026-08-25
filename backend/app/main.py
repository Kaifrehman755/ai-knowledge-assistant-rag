import logging
import time
import uuid
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from contextlib import asynccontextmanager
from backend.app.core.config import settings
from backend.app.core.logging_config import setup_logging, request_id_ctx
from backend.app.api.v1.router import api_router
from backend.app.services.embeddings import EmbeddingService

# Setup logger
setup_logging()
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting up FastAPI application...")
    try:
        # Pre-load embedding model on startup
        EmbeddingService.load_model()
    except Exception as e:
        logger.exception(f"Failed to pre-load Sentence Transformer model on startup: {str(e)}")
    yield
    logger.info("Shutting down FastAPI application...")

# Initialize FastAPI application
app = FastAPI(
    title=settings.PROJECT_NAME,
    description="FastAPI Backend for AI-Powered Knowledge Assistant using RAG",
    version="1.0.0",
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url=f"{settings.API_V1_STR}/redoc",
    lifespan=lifespan
)

# CORS configurations
if settings.BACKEND_CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[str(origin) for origin in settings.BACKEND_CORS_ORIGINS],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# Middleware for request logging, correlation ID tracking, and timing
@app.middleware("http")
async def log_requests(request: Request, call_next):
    # Extract request ID from header or generate a new one
    req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    token = request_id_ctx.set(req_id)
    
    start_time = time.time()
    try:
        response = await call_next(request)
        duration = time.time() - start_time
        # Attach request ID to response header
        response.headers["X-Request-ID"] = req_id
        logger.info(
            f"Method: {request.method} Path: {request.url.path} "
            f"Status: {response.status_code} Duration: {duration:.4f}s"
        )
        return response
    except Exception as e:
        duration = time.time() - start_time
        logger.error(
            f"Method: {request.method} Path: {request.url.path} "
            f"Failed with exception: {str(e)}. Duration: {duration:.4f}s"
        )
        raise e
    finally:
        request_id_ctx.reset(token)

# Direct root-level health endpoint
@app.get("/health", tags=["Health"], summary="Root Health Check")
async def root_health():
    return {"status": "ok"}

# Include V1 Router
app.include_router(api_router, prefix=settings.API_V1_STR)

# --- Centralized Consistent Error Mappers ---

def get_error_code(status_code: int, detail: str) -> str:
    detail_lower = str(detail).lower()
    if "not found" in detail_lower:
        return "DOCUMENT_NOT_FOUND" if "document" in detail_lower else "NOT_FOUND"
    if "too large" in detail_lower or "exceeds" in detail_lower:
        return "FILE_TOO_LARGE"
    if "unsupported" in detail_lower or "media type" in detail_lower or "extension" in detail_lower:
        return "INVALID_FILE_TYPE"
    if "empty" in detail_lower:
        return "EMPTY_FILE"
    if status_code == 404:
        return "NOT_FOUND"
    if status_code == 400:
        return "BAD_REQUEST"
    if status_code == 403:
        return "FORBIDDEN"
    if status_code == 401:
        return "UNAUTHORIZED"
    if status_code == 422:
        return "VALIDATION_ERROR"
    return "INTERNAL_SERVER_ERROR"

@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    logger.error(f"HTTP error: {exc.detail} (Status: {exc.status_code})")
    code = get_error_code(exc.status_code, exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "error": {
                "code": code,
                "message": exc.detail
            }
        }
    )

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    logger.error(f"Validation error: {exc.errors()}")
    errors_summary = "; ".join([f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors()])
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "success": False,
            "error": {
                "code": "VALIDATION_ERROR",
                "message": f"Input validation failed: {errors_summary}"
            }
        }
    )

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("An unexpected error occurred.")
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "success": False,
            "error": {
                "code": "INTERNAL_SERVER_ERROR",
                "message": "An internal server error occurred."
            }
        }
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.app.main:app", host="0.0.0.0", port=8000, reload=True)
