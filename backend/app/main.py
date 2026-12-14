"""FastAPI application factory."""
from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.router import api_router
from app.core.config import get_settings
from app.core.logging import configure_logging, log_event, request_id_var

MAX_BODY_BYTES = 64 * 1024
logger = logging.getLogger("app")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    problems = settings.production_problems()
    if problems:
        # Fail closed: refuse to serve with an unsafe production configuration.
        raise RuntimeError("Unsafe production configuration: " + "; ".join(problems))
    if settings.is_production and not settings.smtp_configured:
        logger.warning("SMTP is not configured: e-mail alerts and transactional e-mails are disabled")
    docs = settings.expose_api_docs or settings.environment == "development"
    app = FastAPI(
        title="CyberGuard API",
        version="1.0.0",
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if docs else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,  # bearer tokens, no cookies
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        max_age=600,
    )

    @app.middleware("http")
    async def security_middleware(request: Request, call_next):
        rid = request.headers.get("x-request-id", "")
        rid = rid if (rid and len(rid) <= 64 and rid.replace("-", "").isalnum()) else uuid.uuid4().hex
        token = request_id_var.set(rid)
        try:
            length = request.headers.get("content-length")
            if length and length.isdigit() and int(length) > MAX_BODY_BYTES:
                response = JSONResponse({"detail": "Request body too large"}, status_code=413)
            else:
                response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cross-Origin-Resource-Policy"] = "same-site"
        if not request.url.path.startswith("/api/docs"):
            response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        response.headers.setdefault("Cache-Control", "no-store")
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        if response.status_code in (401, 403, 429):
            log_event(logger, "security.http_denied", status=response.status_code, path=request.url.path,
                      method=request.method)
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        errors = [{"loc": [str(p) for p in e.get("loc", [])][-2:], "msg": str(e.get("msg", "Invalid value"))[:300]}
                  for e in exc.errors()]
        return JSONResponse({"detail": errors}, status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(request: Request, exc: StarletteHTTPException):
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        logger.exception("unhandled error", extra={"fields": {"path": request.url.path}})
        headers = {}
        origin = request.headers.get("origin")
        # This handler runs outside the CORS middleware: repeat its header so browsers can read the error.
        if origin and origin in settings.cors_origin_list:
            headers = {"Access-Control-Allow-Origin": origin, "Vary": "Origin"}
        return JSONResponse({"detail": "An internal error occurred.", "request_id": request_id_var.get()}, status_code=500,
                            headers=headers)

    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
