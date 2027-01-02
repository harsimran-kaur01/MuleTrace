"""MuleTrace: HTTP API and the static frontend."""
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api import auth, cases, model, security, stress
from .security import guard
from .services import ROOT, services


def warm_up():
    with services.lock:
        services.feed  # noqa: B018  builds the month of payments and scores it


@asynccontextmanager
async def lifespan(_):
    password = os.environ.get("ADMIN_PASSWORD", "")
    if len(password) >= 10:
        services.accounts.set_admin(password)
    elif password:
        print("ADMIN_PASSWORD ignored: use at least 10 characters")
    threading.Thread(target=warm_up, daemon=True).start()
    yield


DEBUG = os.environ.get("DEBUG") == "1"  # the interactive API docs are off unless asked for
app = FastAPI(title="MuleTrace", lifespan=lifespan, docs_url="/docs" if DEBUG else None, redoc_url=None,
              openapi_url="/openapi.json" if DEBUG else None)
for module in (auth, cases, model, security, stress):
    app.include_router(module.router)

hosts = ["localhost", "127.0.0.1", "testserver", os.environ.get("RENDER_EXTERNAL_HOSTNAME", ""),
         *os.environ.get("ALLOWED_HOSTS", "").split(",")]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[h.strip() for h in hosts if h.strip()])
app.middleware("http")(guard.protect)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/")
def index():
    return FileResponse(ROOT / "frontend" / "index.html")


app.mount("/static", StaticFiles(directory=ROOT / "frontend"), name="static")
