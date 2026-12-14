import { versionDetails } from "./client";
import { CoverageNotice } from "./coverage";
import { useState } from "react";
import { ArrowLeft, ArrowRight, RotateCcw } from "lucide-react";
import { api, read, useLoad, type Org, type Model } from "./client";
import { sourceLabel } from "./formats";
import { useText } from "./i18n";
import { Pager, useRefresh } from "./knowledge";
import { Modal, Confirm, Loading, type Close } from "./shared";
import "./versions.css";

type Passage = Model["VersionPassage"];
const pageSize = 8;
const heading = {
  changed: "passageChanged",
  unchanged: "passageUnchanged",
  added: "passageAdded",
  removed: "passageRemoved",
} as const;

function ChangeText({ body, other }: { body: string; other?: string }) {
  if (!other || other === body) return body;
  const tokens = body.split(/(\s+)/);
  const target = other.split(/(\s+)/);
  const shorter = Math.min(tokens.length, target.length);
  let start = 0,
    tail = 0;
  while (start < shorter && tokens[start] === target[start]) start++;
  while (
    tail < shorter - start &&
    tokens[tokens.length - 1 - tail] === target[target.length - 1 - tail]
  )
    tail++;
  return (
    <>
      {tokens.slice(0, start).join("")}
      <mark>{tokens.slice(start, tokens.length - tail).join("")}</mark>
      {tokens.slice(tokens.length - tail).join("")}
    </>
  );
}

function Side({
  value,
  version,
  other,
}: {
  value: Passage;
  version: number;
  other: Passage | null;
}) {
  const copy = useText();
  const { t, number } = copy;
  const labels = [
    "v" + number(version),
    t.passage + " " + number(value.position),
  ];
  if (value.attachment)
    labels.push(
      value.attachment.filename + " · § " + number(value.attachment.position),
    );
  const label = sourceLabel(value, copy);
  if (label) labels.push(label);
  if (
    value.section &&
    value.location?.kind !== "cell" &&
    value.location?.kind !== "section"
  )
    labels.push(value.section);
  return (
    <div className="versionSide">
      <strong>{labels.join(" · ")}</strong>
      <p>
        <ChangeText body={value.body} other={other?.body} />
      </p>
    </div>
  );
}

export function Comparison({
  org,
  doc,
  version,
  against,
  back,
  finish,
  chooseTarget,
}: {
  org: Org;
  doc: Model["Document"];
  version: number;
  against: number;
  back: Close;
  finish: Close;
  chooseTarget: Close;
}) {
  const { t, number } = useText();
  const [changesOnly, filter] = useState(true);
  const [page, move] = useState(0);
  const [restoration, confirm] = useState<{ expected: number; key: string }>();
  const expected = restoration?.expected;
  const path = { org_id: org.id, document_id: doc.id, version };
  const query = {
    against,
    changes_only: changesOnly,
    offset: page * pageSize,
    limit: pageSize,
  };
  const state = useLoad(
    () =>
      read(
        api.GET(
          "/api/v1/organizations/{org_id}/documents/{document_id}/versions/{version}/compare",
          { params: { path, query } },
        ),
      ),
    JSON.stringify([path, query]),
  );
  useRefresh(state.reload, 5000);
  const result = state.value;
  const canRestore =
    version !== doc.published &&
    !["pending", "indexing", "review"].includes(
      versionDetails(doc.latest).state,
    );
  const source = "v" + number(version);
  const target = "v" + number(against);
  const restore = t.restore + " " + source;
  if (restoration && expected != null && result)
    return (
      <Confirm
        title={restore}
        danger={false}
        description={
          <>
            <strong>{doc.title}</strong>
            <br />
            <CoverageNotice
              parts={result?.logical_parts}
              pages={result?.excluded_pages}
            />
            {t.restoreHint} v{number(expected + 1)}. {t.keepPublished}
          </>
        }
        close={() => confirm(undefined)}
        submit={async () => {
          await read(
            api.POST(
              "/api/v1/organizations/{org_id}/documents/{document_id}/versions/{version}/restore",
              {
                params: {
                  path,
                  header: { "Idempotency-Key": restoration.key },
                },
                body: { expected_latest: expected },
              },
            ),
          );
          finish();
        }}
        label={t.confirmRestore}
      />
    );
  return (
    <Modal title={t.compareVersions} close={back}>
      <div className="versionComparison">
        <div className="row split">
          <h3>{doc.title}</h3>
          <div className="row">
            <strong>{source}</strong>
            <ArrowRight size={16} />
            <button
              type="button"
              aria-label={t.chooseTarget}
              onClick={chooseTarget}
            >
              {target}
              {against === doc.published && " · " + t.activeVersion}
            </button>
          </div>
        </div>
        {result ? (
          <>
            <CoverageNotice
              title={source}
              parts={result.logical_parts}
              pages={result.excluded_pages}
            />
            <CoverageNotice
              title={target}
              parts={result.against_logical_parts}
              pages={result.against_excluded_pages}
            />
            <div className="diffSummary">
              {(["added", "removed", "changed", "unchanged"] as const).map(
                (kind) => (
                  <div key={kind}>
                    <span>{t[kind]}</span>{" "}
                    <strong>{number(result[kind])}</strong>
                  </div>
                ),
              )}
            </div>
            <label className="check">
              <input
                type="checkbox"
                checked={changesOnly}
                onChange={(event) => {
                  filter(event.target.checked);
                  move(0);
                }}
              />
              {t.onlyChanges}
            </label>
            <div
              className="diffRows"
              key={page + "-" + changesOnly}
              tabIndex={0}
              role="region"
              aria-label={t.compareVersions}
            >
              {!result.items.length && (
                <p className="empty">{t.noDifferences}</p>
              )}
              {result.items.map((row, i) => (
                <div className={"diffRow " + row.kind} key={i}>
                  <h4>{t[heading[row.kind]]}</h4>
                  <div className="diffSides">
                    {row.before && (
                      <Side
                        version={version}
                        value={row.before}
                        other={row.after}
                      />
                    )}
                    {row.after && (
                      <Side
                        version={against}
                        value={row.after}
                        other={row.before}
                      />
                    )}
                  </div>
                </div>
              ))}
            </div>
            <Pager
              page={page}
              move={move}
              more={(page + 1) * pageSize < result.total}
            />
          </>
        ) : (
          <Loading state={state} />
        )}
      </div>
      <div className="row split">
        <button type="button" onClick={back}>
          <ArrowLeft />
          {t.versions}
        </button>
        {result && canRestore && (
          <button
            type="button"
            className="primary"
            onClick={() =>
              confirm({ expected: doc.latest.number, key: crypto.randomUUID() })
            }
          >
            <RotateCcw />
            {restore}
          </button>
        )}
      </div>
    </Modal>
  );
}
