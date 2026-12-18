"""The network boundary accepts an exact public topic, never a search string or URL."""

import asyncio
import hashlib
import re
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urlsplit

import httpx2

from service.errors import Problem
from service.schemas import PublicSource

PAGES = {
    "OpenAI prompt engineering": "https://developers.openai.com/api/docs/guides/prompt-engineering.md",
    "OpenAI safety best practices": "https://developers.openai.com/api/docs/guides/safety-best-practices.md",
    "OpenAI RAG retrieval": "https://developers.openai.com/api/docs/guides/retrieval.md",
    "OpenAI agents": "https://developers.openai.com/api/docs/guides/agents.md",
    "OpenAI evaluation best practices": "https://developers.openai.com/api/docs/guides/evaluation-best-practices.md",
    "Docker build best practices": "https://docs.docker.com/build/building/best-practices/",
    "Claude prompt engineering": "https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices.md",
    "PostgreSQL 17 backup": "https://www.postgresql.org/docs/17/backup.html",
}
HOSTS = {
    "docs.docker.com",
    "developers.openai.com",
    "platform.claude.com",
    "www.postgresql.org",
}


def destination(topic: str) -> str:
    url = PAGES.get(topic)
    if not url or not re.fullmatch(r"[A-Za-z0-9 ]+", topic):
        raise Problem("web_unavailable", 503)
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.netloc not in HOSTS
        or parts.query
        or parts.fragment
    ):
        raise Problem("web_unavailable", 503)
    return url


class Paragraphs(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []
        self.inside = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "p":
            self.inside = True
            self.lines.append("")

    def handle_endtag(self, tag: str) -> None:
        if tag == "p":
            self.inside = False

    def handle_data(self, data: str) -> None:
        if self.inside:
            self.lines[-1] += data


async def fetch(topic: str, timeout: float) -> tuple[PublicSource, str]:
    url = destination(topic)
    try:
        async with (
            asyncio.timeout(min(timeout, 6)),
            httpx2.AsyncClient(
                trust_env=False, follow_redirects=False, timeout=4
            ) as client,
            client.stream(
                "GET", url, headers={"Accept-Encoding": "identity"}
            ) as response,
        ):
            if (
                response.status_code != 200
                or response.headers.get("content-encoding", "identity") != "identity"
            ):
                raise ValueError
            kind = response.headers.get("content-type", "").split(";")[0]
            if kind not in (
                ("text/markdown", "text/plain")
                if url.endswith(".md")
                else ("text/html",)
            ):
                raise ValueError
            raw = bytearray()
            async for chunk in response.aiter_bytes():
                raw.extend(chunk)
                if len(raw) > 512_000:
                    raise ValueError
            now = datetime.now(UTC)
            modified = None
            if date := response.headers.get("last-modified"):
                stamp = parsedate_to_datetime(date)
                if stamp > now:
                    raise ValueError
                modified = stamp.date().isoformat()
            body = raw.decode()
            if kind == "text/html":
                parser = Paragraphs()
                parser.feed(body)
                body = "\n".join(parser.lines)
            else:
                body = re.sub(r"```.*?```", "", body, flags=re.DOTALL)
            if not body.strip() or "\0" in body:
                raise ValueError
            return PublicSource(
                title=topic,
                url=url,
                checked=now.date().isoformat(),
                modified=modified,
                edition=hashlib.sha256(raw).hexdigest()[:16],
            ), body
    except (TimeoutError, httpx2.HTTPError, ValueError, TypeError, OverflowError):
        raise Problem("web_unavailable", 503) from None
