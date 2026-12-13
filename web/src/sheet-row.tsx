import { useEffect, useRef, useState } from "react";
import { TableRowsSplit } from "lucide-react";
import { api, read, useLoad, type Model } from "./client";
import { CellEvidence } from "./formats";
import { useText } from "./i18n";
import { Pager, useRefresh } from "./knowledge";
import { Loading } from "./shared";

const size = 5;
type Source = { org: string; id: string; value: Model["Cell"] };

export function RowContext(props: Source) {
  const { t } = useText();
  const [expanded, toggle] = useState(false);
  return (
    <>
      {expanded ? <Details {...props} /> : <CellEvidence value={props.value} />}
      <button
        className="link rowControl"
        aria-expanded={expanded}
        type="button"
        onClick={() => toggle(!expanded)}
      >
        <TableRowsSplit size={16} />
        {expanded ? t.closeRow : t.viewRow}
      </button>
    </>
  );
}

function Details({ org, id, value }: Source) {
  const { t, number } = useText();
  const [offset, go] = useState<number>();
  const focus = useRef<HTMLTableRowElement>(null);
  const state = useLoad(
    () =>
      read(
        api.GET("/api/v1/organizations/{org_id}/citations/{passage_id}/row", {
          params: {
            path: { org_id: org, passage_id: id },
            query: { limit: size, ...(offset === undefined ? {} : { offset }) },
          },
        }),
      ),
    [org, id, offset].join("/"),
  );
  useRefresh(state.reload);
  const row = state.value;
  const placed = useRef<number | undefined>(undefined);
  useEffect(() => {
    if (!row || placed.current === row.offset) return;
    placed.current = row.offset;
    const node = focus.current;
    if (node) {
      node.focus({ preventScroll: true });
      node.scrollIntoView({ block: "nearest" });
    }
  }, [row]);
  if (!row) return <Loading state={state} />;
  const current = Math.floor(row.offset / size);
  const target = row.items.some((entry) => entry.passage_id === id);
  return (
    <div className="sheetRow">
      <table className="cellEvidence">
        <caption>
          {t.rowNumber} {number(row.row)} · {row.range}
        </caption>
        <thead>
          <tr>
            <th scope="col">{t.cell}</th>
            <th scope="col">{t.tableColumn}</th>
            <th scope="col">{t.cellValue}</th>
          </tr>
        </thead>
        <tbody>
          {row.items.map(({ passage_id, cell, segment, segments }, index) => {
            const marked = passage_id === id;
            const choose = marked || (!target && index === 0);
            return (
              <tr
                key={passage_id}
                tabIndex={choose ? -1 : undefined}
                ref={choose ? focus : undefined}
                aria-current={marked || undefined}
              >
                <th scope="row">{cell.address}</th>
                <td>{cell.heading ?? "—"}</td>
                <td>
                  {cell.value}
                  {segments > 1 && (
                    <small>
                      {t.cellPart} {number(segment)}/{number(segments)}
                    </small>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <Pager
        page={current}
        more={row.offset + row.items.length < row.total}
        move={(n) => go(n * size)}
      />
      {!target && (
        <button type="button" className="link" onClick={() => go(undefined)}>
          {t.focusCell} · {value.address}
        </button>
      )}
    </div>
  );
}
