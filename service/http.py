import asyncio
import logging
import re
from html import escape
from pathlib import Path
from time import monotonic
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from markdown_it import MarkdownIt
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.middleware.base import RequestResponseEndpoint

from service import api, edition, identity, uploads
from service.blocks import INLINE_SIZE
from service.errors import Problem
from service.formats import refusal

audit = logging.getLogger("uvicorn.error")


def render_manual(lang: str) -> HTMLResponse:
    source = Path(f"manual/{lang}.md").read_text()
    md = MarkdownIt("commonmark", {"html": False})
    # Keep raw HTML disabled. Only the fixed chapter ID syntax becomes markup.
    parts = re.split(r"^<!-- ([a-z-]+) -->\n## (.+)\n", source, flags=re.MULTILINE)
    links = []
    chapters = []
    for anchor, title, content in zip(
        parts[1::3], parts[2::3], parts[3::3], strict=True
    ):
        links.append(f'<li><a href="#{anchor}">{escape(title)}</a></li>')
        chapters.append(f'<h2 id="{anchor}">{escape(title)}</h2>{md.render(content)}')
    label = "Sommaire" if lang == "fr" else "Contents"
    return HTMLResponse(f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <meta name="robots" content="noindex,nofollow"><title>Corporate RAG</title>
      <style>
      body{{font:16px/1.65 system-ui;color:#172734;max-width:1160px;margin:2rem auto;padding:0 20px;overflow-wrap:anywhere}}
      header{{display:flex;flex-wrap:wrap;justify-content:space-between;border-bottom:1px solid #d5e0e0;padding-bottom:1rem}}
      a{{color:#03675d;text-underline-offset:3px}}a:focus-visible{{outline:3px solid #156bc4}}
      h1,h2{{line-height:1.25}}h2{{scroll-margin-top:1rem;margin-top:2rem}}
      nav,code,pre{{background:#edf5f5;border-radius:6px;white-space:pre-wrap}}
      nav,pre{{padding:16px}}ol{{margin:0;padding-left:1.5rem}}li+li{{margin-top:.4rem}}
      .layout{{display:grid;grid-template-columns: minmax(260px,1fr) minmax(0,780px);gap:36px;margin-top:1rem}}
      nav{{position:sticky;top:1rem;max-height:calc(100dvh - 4rem);overflow:auto;font-size:15px}}
      nav a{{display:block;text-decoration:none}}nav a:hover{{text-decoration:underline}}
      h2:target{{color:#03675d}}.jump{{display:none}}
      @media(max-width:850px){{
        .layout{{display:block}}nav{{position:static;max-height:none;scroll-margin-top:4rem}}
        .jump{{display:block;position:sticky;top:0;background:white;padding:10px 0;font-weight:bold}}
        h2{{scroll-margin-top:4rem}}
      }}
      </style></head><body>
      <header><strong>Corporate RAG</strong><span><a lang="fr" href="?lang=fr">Français</a> · <a lang="en" href="?lang=en">English</a></span></header>
      <a class="jump" href="#contents">{label} ↑</a>
      <div class="layout"><nav id="contents" tabindex="-1" aria-label="{label}"><strong>{label}</strong><ol>{"".join(links)}</ol></nav>
      <main>{md.render(parts[0])}{"".join(chapters)}</main></div></body></html>""")


def failure(code: str, status: int) -> JSONResponse:
    return JSONResponse({"code": code}, status_code=status)


def reject(request: Request) -> Response | None:
    if request.method not in {"GET", "HEAD"}:
        if (
            request.headers.get("origin", api.origin) != api.origin
            or request.headers.get("sec-fetch-site", "same-origin") == "cross-site"
        ):
            return failure("csrf", 403)
        if (
            "transfer-encoding" in request.headers
            or not request.headers.get("content-length", "0").isdigit()
        ):
            return failure("too_large", 413)
        length = int(request.headers.get("content-length", "0"))
        prefix = r"/api/v1/organizations/[0-9a-fA-F-]{36}/"
        maximum = 32768
        content_type = "application/json"
        if request.method == "POST":
            media = request.headers.get("content-type", "").split(";")[0]
            if media == "multipart/form-data" and re.fullmatch(
                prefix + r"article-drafts/(?:markdown|[0-9a-fA-F-]{36}/images)",
                request.url.path,
            ):
                if not length or request.headers.get("content-encoding"):
                    return failure("invalid", 422)
                maximum = (
                    INLINE_SIZE
                    if request.url.path.endswith("/markdown")
                    else edition.IMAGE_BYTES
                ) + 16384
                content_type = media
                request.state.binary_part = True
            elif re.fullmatch(prefix + r"evaluations/import", request.url.path):
                maximum = 8388608
            elif re.fullmatch(
                prefix
                + r"(?:documents(?:/[0-9a-fA-F-]{36}/versions)?|imports/zip|article-drafts/markdown|article-drafts/[0-9a-fA-F-]{36}/images)",
                request.url.path,
            ):
                maximum = 11188000
            elif re.fullmatch(
                prefix + r"imports/[0-9a-fA-F-]{36}/(?:preview|commit)",
                request.url.path,
            ):
                maximum = 131072
            elif re.fullmatch(
                prefix
                + r"(?:article-paste|article-drafts(?:/[0-9a-fA-F-]{36}/(?:copies|comparison))?|imports(?:/[0-9a-fA-F-]{36}/items)?)",
                request.url.path,
            ):
                maximum = 1048576
        elif request.method == "PUT" and re.fullmatch(
            prefix
            + r"article-drafts/[0-9a-fA-F-]{36}/attachments/[0-9a-fA-F-]{36}/file",
            request.url.path,
        ):
            maximum = 8388608
            content_type = "application/octet-stream"
            if not length or request.headers.get("content-encoding"):
                return failure("invalid", 422)
            request.state.binary_part = True
        elif request.method == "PUT" and re.fullmatch(
            prefix + r"uploads/[0-9a-fA-F-]{36}/parts/[0-9]{1,4}", request.url.path
        ):
            maximum = uploads.PART_SIZE
            content_type = "application/octet-stream"
            if not length or request.headers.get("content-encoding"):
                return failure("invalid", 422)
            request.state.binary_part = True
        elif request.method == "PUT" and re.fullmatch(
            prefix + r"imports/[0-9a-fA-F-]{36}/items/[0-9]{1,3}", request.url.path
        ):
            maximum = 11188000
        elif request.method == "PUT" and re.fullmatch(
            prefix + r"article-drafts/[0-9a-fA-F-]{36}", request.url.path
        ):
            maximum = 1048576
        if length > maximum:
            return failure("too_large", 413)
        if (
            length
            and request.headers.get("content-type", "").split(";")[0] != content_type
        ):
            return failure("invalid", 422)
    return None


async def protect(request: Request, call_next: RequestResponseEndpoint) -> Response:
    start = monotonic()
    correlation = uuid4()
    try:
        response = reject(request)
        if response is None:
            if getattr(request.state, "binary_part", False):
                # Apply the deadline to reading the body only. Do not time out
                # a transaction that has already started acknowledging a write.
                async with asyncio.timeout(25):
                    data = await request.body()
                if len(data) != int(request.headers["content-length"]):
                    response = failure("invalid", 422)
            if response is None:
                response = await call_next(request)
    except TimeoutError:
        response = failure("unavailable", 503)
    except Exception as exc:  # noqa: BLE001 - final HTTP redaction boundary
        # Never pass exception messages or request payloads to the log.
        audit.error("request=%s failure=%s", correlation, type(exc).__name__)
        response = failure("unavailable", 503)
    endpoint = request.scope.get("endpoint")
    if (
        request.url.path.startswith(("/api/", "/docs/"))
        and request.url.path != "/api/v1/health"
    ):
        refs = [
            str(value)
            for value in request.path_params.values()
            if re.fullmatch(r"[a-fA-F0-9-]{36}", str(value))
        ]
        audit.info(
            "request=%s actor=%s action=%s resources=%s status=%s reason=%s ms=%.1f",
            correlation,
            getattr(request.state, "actor", None),
            getattr(endpoint, "__name__", "unknown"),
            refs,
            response.status_code,
            getattr(request.state, "reason", None),
            (monotonic() - start) * 1000,
        )
    response.headers.update(
        {
            "X-Request-ID": str(correlation),
            "Cache-Control": "private, no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Content-Security-Policy": "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'; object-src 'none'; style-src 'self' 'unsafe-inline'",
        }
    )
    if api.secure:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


def install(app: FastAPI) -> None:
    app.middleware("http")(protect)

    @app.exception_handler(Problem)
    async def problem(request: Request, exc: Problem) -> Response:
        request.state.reason = exc.code
        return failure(exc.code, exc.status)

    @app.exception_handler(RequestValidationError)
    async def validation(request: Request, exc: RequestValidationError) -> Response:
        if request.scope.get("endpoint") and request.scope["endpoint"].__name__ in (
            "upload_document",
            "replace_document",
        ):
            for error in exc.errors():
                if tuple(error["loc"]) == ("body", "format") and isinstance(
                    error.get("input"), str
                ):
                    return failure(refusal(error["input"]), 422)
        return failure("invalid", 422)

    @app.exception_handler(IntegrityError)
    async def integrity(request: Request, exc: IntegrityError) -> Response:
        return failure("in_use" if request.method == "DELETE" else "conflict", 409)

    @app.exception_handler(SQLAlchemyError)
    async def database(request: Request, exc: SQLAlchemyError) -> Response:
        return failure("unavailable", 503)

    @app.get("/docs/technique", include_in_schema=False)
    def manual(request: Request, db: api.Db, lang: str = "fr") -> HTMLResponse:
        try:
            actor = identity.identify(db, request.cookies.get(api.cookie_name, ""))
            request.state.actor = actor.id
            identity.operator(actor)
        except Problem:
            raise Problem() from None
        if lang not in {"fr", "en"}:
            raise Problem()
        return render_manual(lang)
