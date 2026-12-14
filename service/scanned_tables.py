"""Build search context from the final approved values of a scanned PDF grid."""

from uuid import UUID

from service.blocks import AttachmentChunk, Cell, Chunk, Region
from service.errors import Problem
from service.segments import MAX_CHARS, cell_prefix


def editable(chunk: Chunk) -> Chunk:
    cell = chunk.location
    if isinstance(cell, Cell) and cell.region and cell.region.grid:
        return chunk.model_copy(
            update={"body": cell.value, "location": cell.region, "fragment": None}
        )
    return chunk


def project(values: dict[tuple[int, int], Chunk]) -> list[Chunk] | None:
    output = []
    for (row, column), chunk in values.items():
        loc = chunk.location
        if (
            not isinstance(loc, Region)
            or loc.grid is None
            or (row, 1) not in values
            or (1, column) not in values
        ):
            raise Problem("integrity_failed", 503)
        label = values[row, 1].body if row > 1 and column > 1 else None
        heading = values[1, column].body if row > 1 else None
        table = str(loc.grid.table)
        prefix = cell_prefix(None, table, label, heading)
        if (
            len(label or "") > 96
            or len(heading or "") > 96
            or len(prefix) + len(chunk.body) > 550
        ):
            # One correction must never create a new passage or shift
            # the evidence for later cells. Keep this grid as plain OCR.
            return None
        cell = Cell(
            region=loc,
            mail=loc.mail,
            table=table,
            address=loc.grid.address,
            label=label,
            heading=heading,
            value=chunk.body,
        )
        output.append(
            chunk.model_copy(
                update={
                    "body": prefix + chunk.body,
                    "location": cell,
                    "uncertain_values": [],
                }
            )
        )
    return output


def contextualize(chunks: list[Chunk]) -> list[Chunk]:
    groups: dict[
        tuple[UUID | None, int, int, int, int], dict[tuple[int, int], int]
    ] = {}
    for i, chunk in enumerate(chunks):
        loc = chunk.location
        if isinstance(loc, Region) and loc.grid and chunk.page:
            asset = chunk.attachment_id if isinstance(chunk, AttachmentChunk) else None
            message = loc.mail.message if loc.mail else 0
            enclosure = (
                loc.mail.attachment.number if loc.mail and loc.mail.attachment else 0
            )
            positions = groups.setdefault(
                (asset, message, enclosure, chunk.page, loc.grid.table), {}
            )
            address = loc.grid.row, loc.grid.column
            if address in positions:
                raise Problem("integrity_failed", 503)
            positions[address] = i
    if not groups:
        return chunks
    result = chunks.copy()
    for indexes in groups.values():
        converted = project({key: chunks[i] for key, i in indexes.items()})
        if converted is None:
            for i in indexes.values():
                region = chunks[i].region
                if region:
                    result[i] = chunks[i].model_copy(
                        update={"location": region.model_copy(update={"grid": None})}
                    )
        else:
            for i, value in zip(indexes.values(), converted, strict=True):
                result[i] = value
    if sum(len(c.body) for c in result) > MAX_CHARS:
        raise Problem("parser_limit", 422)
    return result
