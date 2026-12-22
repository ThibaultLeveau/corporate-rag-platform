from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from service import http
from service.db import database
from service.servicenow import api as servicenow_api

app = FastAPI(
    title="Corporate RAG",
    version="1.3",
    openapi_url="/api/v1/openapi.json",
    docs_url=None,
    redoc_url=None,
)
web = Path("web/dist")
http.install(app)
app.include_router(servicenow_api.router)


class Health(BaseModel):
    status: Literal["ok", "unavailable"]


@app.get("/api/v1/health", responses={503: {"model": Health}})
def health(response: Response, db: Annotated[Session, Depends(database)]) -> Health:
    response.headers["Cache-Control"] = "no-store"
    try:
        if db.scalar(
            text(
                "SELECT EXISTS (SELECT FROM pg_extension WHERE extname='vector') AND EXISTS (SELECT FROM alembic_version WHERE version_num='0095')"
            )
        ):
            return Health(status="ok")
    except SQLAlchemyError:
        pass
    response.status_code = 503
    return Health(status="unavailable")


@app.get("/servicenow/callback", include_in_schema=False)
@app.get("/", include_in_schema=False)
@app.get("/invitation", include_in_schema=False)
@app.get("/status", include_in_schema=False)
@app.get("/aide", include_in_schema=False)
@app.get("/docs/api", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(web / "index.html", headers={"Cache-Control": "no-store"})


app.mount("/assets", StaticFiles(directory=web / "assets", check_dir=False))
app.mount("/guide", StaticFiles(directory=web / "guide", check_dir=False))
