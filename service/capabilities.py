"""Intersect the shared parser registry with the active import policy."""

import importlib.util
import subprocess
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel
from sqlalchemy.orm import Session

from service import formats, quotas, review, scans
from service.blocks import INLINE_SIZE, LARGE_FORMATS, MAX_BINARY_SIZE
from service.formats import ArchiveRule
from service.segments import MAX_CHARS, MAX_PASSAGES
from service.visibility import Visibility


class EffectiveFormat(BaseModel):
    rule: formats.FormatRule
    direct_mib: int
    file_mib: int
    available: bool
    ocr: bool
    reason: Literal["dependency_missing", "ocr_missing", "ocr_disabled"] | None


class IngestionCapabilities(BaseModel):
    limits: quotas.BatchLimits
    max_characters: int
    max_passages: int
    formats: list[EffectiveFormat]
    refused: list[str]
    archives: list[str]
    archive_rules: list[ArchiveRule]
    archive_mib: int
    native: list[str]
    ocr_languages: list[str]
    ocr_page_limit: int


@lru_cache(maxsize=1)
def languages() -> frozenset[str]:
    # API and worker run the same immutable image. Probe only the packaged
    # engine, never an executable or a path supplied by a document.
    try:
        job = subprocess.run(
            [scans.BINARY, "--list-langs"],
            timeout=2,
            check=True,
            env={"LC_ALL": "C"},
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return frozenset()
    codes = job.stdout.decode("ascii", errors="replace").splitlines()
    return frozenset(lang for lang in ("fr", "en") if scans.LANGUAGES[lang] in codes)


def installed(name: str) -> bool:
    return importlib.util.find_spec("PIL" if name == "pillow" else name) is not None


def read(db: Session, rights: Visibility) -> IngestionCapabilities:
    rights.require_contributor()
    policy = review.settings(db, rights.org)
    limits = quotas.limits(db, rights.org)
    packs = languages() if policy.enabled else frozenset()
    requested = policy.languages.split("+")
    enabled = policy.enabled and all(code in packs for code in requested)
    direct = min(limits.file_mib, INLINE_SIZE // quotas.MIB)
    responses = []
    for rule in formats.RULES:
        reason: Literal["dependency_missing", "ocr_missing", "ocr_disabled"] | None = (
            None
        )
        if not all(installed(name) for name in rule.dependencies):
            reason = "dependency_missing"
        elif rule.supports_ocr and not enabled:
            reason = "ocr_missing" if policy.enabled else "ocr_disabled"
        # Mixed formats can still carry native text when OCR is unavailable.
        available = (
            reason is None or rule.adapter != "image" and reason != "dependency_missing"
        )
        max_size = (
            MAX_BINARY_SIZE if rule.extensions[0] in LARGE_FORMATS else INLINE_SIZE
        )
        responses.append(
            EffectiveFormat(
                rule=rule,
                direct_mib=direct,
                file_mib=min(limits.file_mib, limits.batch_mib, max_size // quotas.MIB),
                available=available,
                ocr=rule.supports_ocr and enabled and available,
                reason=reason,
            )
        )
    return IngestionCapabilities(
        limits=quotas.BatchLimits(
            file_mib=limits.file_mib,
            batch_files=limits.batch_files,
            batch_mib=limits.batch_mib,
        ),
        max_characters=MAX_CHARS,
        max_passages=MAX_PASSAGES,
        formats=responses,
        refused=list(formats.REFUSED),
        archives=formats.available_archives(),
        archive_rules=list(formats.ARCHIVE_RULES),
        archive_mib=min(limits.file_mib, limits.batch_mib),
        native=["article"],
        ocr_languages=requested if enabled else [],
        ocr_page_limit=policy.page_limit,
    )
