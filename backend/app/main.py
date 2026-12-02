import logging
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from .api import assistant, auth, datasets, decisions, discovery, governance, intelligence, molecular, projects, virtual, workspace
from .config import get_settings
from .database import initialize_database
from .jobs import worker_loop
from .seed import seed


logging.basicConfig(level=logging.INFO)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.validate_production()
    initialize_database()
    seed()
    stop = threading.Event()
    worker = None
    if settings.embedded_worker:
        worker = threading.Thread(target=worker_loop, args=(stop,), daemon=True, name="nexus-scientific-worker")
        worker.start()
    yield
    stop.set()
    if worker:
        worker.join(timeout=3)


app = FastAPI(title="MolecuLens Nexus", version="1.0.0", description="Human-guided molecular design, versioned scientific evidence and experimental feedback. Unavailable scientific integrations return explicit states.", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url="/api/redoc")
app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_credentials=True, allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"], allow_headers=["Content-Type", "X-Nexus-CSRF", "Idempotency-Key"])

request_windows = defaultdict(deque)
rate_lock = threading.Lock()
redis_client = None
if settings.redis_url:
    try:
        import redis
        redis_client = redis.Redis.from_url(settings.redis_url, decode_responses=True)
    except ImportError:
        if settings.production:
            raise RuntimeError("Install Redis client dependencies before production startup.")


@app.middleware("http")
async def request_controls(request: Request, call_next):
    login_request = request.url.path.endswith("/auth/login")
    identity = request.client.host if login_request or not request.cookies.get("nexus_session") else __import__("hashlib").sha256(request.cookies["nexus_session"].encode()).hexdigest()
    key = ("login:" if login_request else "api:") + str(identity)
    limit = 12 if login_request else 600
    current = time.monotonic()
    if request.url.path.startswith("/api/v1"):
        if redis_client:
            try:
                redis_key = f"nexus:rate:{key}:{int(time.time() // 60)}"
                count = redis_client.incr(redis_key)
                if count == 1:
                    redis_client.expire(redis_key, 65)
                allowed = count <= limit
            except Exception:
                if settings.production:
                    return JSONResponse({"detail": "Distributed rate limiting is temporarily unavailable."}, status_code=503)
                allowed = True
        else:
            with rate_lock:
                window = request_windows[key]
                while window and current - window[0] > 60:
                    window.popleft()
                allowed = len(window) < limit
                window.append(current)
        if not allowed:
            return JSONResponse({"detail": "Request limit reached. Retry in one minute."}, status_code=429, headers={"Retry-After": "60"})
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > settings.max_upload_bytes + 1024 * 1024:
                return JSONResponse({"detail": "The request exceeds the upload limit."}, status_code=413)
        except ValueError:
            return JSONResponse({"detail": "Invalid content length."}, status_code=400)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/v1") else "no-cache"
    return response


@app.exception_handler(IntegrityError)
async def integrity_error(request: Request, exception: IntegrityError):
    return JSONResponse({"detail": "This change conflicts with an existing record or a version constraint. Refresh the data and retry."}, status_code=409)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exception: RequestValidationError):
    errors = [{"field": ".".join(str(part) for part in error["loc"]), "message": error["msg"]} for error in exception.errors()]
    return JSONResponse({"detail": "The request did not pass validation.", "errors": errors}, status_code=422)


@app.get("/api/health", tags=["Health"])
def health():
    from sqlalchemy import text
    from .database import engine
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "healthy", "version": "1.0.0", "environment": settings.environment, "database": "connected"}
    except Exception:
        return JSONResponse({"status": "unhealthy", "database": "unavailable"}, status_code=503)


for api_router in (auth.router, projects.router, molecular.router, discovery.router, datasets.router, workspace.router,
                   intelligence.router, virtual.router, assistant.router, decisions.router, governance.router):
    app.include_router(api_router, prefix="/api/v1")
