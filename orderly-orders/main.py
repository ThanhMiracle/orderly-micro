import os
import threading
from contextlib import asynccontextmanager

import orders as module
import uvicorn
from common import SERVICE, db
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from httpx import HTTPError


def build():
    prefix = "/api/" + SERVICE

    @asynccontextmanager
    async def lifespan(app):
        module.init()
        if hasattr(module, "consume"):
            threading.Thread(target=module.consume, daemon=True).start()
        yield

    app = FastAPI(
        title="Orderly • " + SERVICE,
        lifespan=lifespan,
        docs_url=prefix + "/docs",
        openapi_url=prefix + "/openapi.json",
        redoc_url=None,
    )
    app.include_router(module.router)
    app.include_router(module.internal, include_in_schema=False)

    @app.get("/health")
    @app.get(prefix + "/health")
    def health():
        with db() as conn:
            conn.execute("SELECT 1")
        if hasattr(module, "ready") and not module.ready.is_set():
            raise HTTPException(503, "Chưa kết nối hàng đợi")
        return {"service": SERVICE, "ok": True}

    @app.exception_handler(HTTPError)
    async def unavailable(request, exc):
        return JSONResponse(
            status_code=503, content={"detail": "Dịch vụ phụ thuộc chưa sẵn sàng"}
        )

    return app


if __name__ == "__main__":
    uvicorn.run(build(), host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
