import { CoverageNotice } from "./coverage";
import { useEffect, useRef, useState } from "react";
import {
  BookOpen,
  CheckCircle2,
  RefreshCw,
  Trash2,
  SlidersHorizontal,
} from "lucide-react";
import {
  api,
  params,
  read,
  useLoad,
  useWork,
  useRequestKey,
  type Model,
  type Org,
} from "./client";
import {
  Confirm,
  Feedback,
  Form,
  Loading,
  Modal,
  Submit,
  type Close,
} from "./shared";
import { useText, type Messages } from "./i18n";
import {
  Pager,
  Passage,
  Source,
  scopeKey,
  scopeOf,
  useRefresh,
  useScopes,
} from "./knowledge";
import { folderTrail, useFolders, type Focus } from "./folders";
import { DocumentScope } from "./document-scope";
import { sourceLabel } from "./formats";
import "./probes.css";

const endpoint = "/api/v1/organizations/{org_id}/search-checks";
type Check = Model["SearchCheck"];
const states = {
  pending: "pending",
  running: "probeRunning",
  hit: "probeHit",
  miss: "probeMiss",
  changed: "probeChanged",
  failed: "probeFailed",
} as const satisfies Record<Check["state"], keyof Messages>;

function waiting(item: Check) {
  return item.state === "pending" || item.state === "running";
}

export function CheckResult({ item }: { item: Check }) {
  const { t, number } = useText();
  return (
    <span className={"checkResult " + item.state}>
      {item.state === "hit" && <CheckCircle2 size={15} />}
      {waiting(item) && <RefreshCw className="spin" size={14} />}
      {t[states[item.state]]}
      {item.rank != null && " " + number(item.rank) + " / " + number(5)}
    </span>
  );
}

export function SearchChecks({
  org,
  doc,
  initial,
  initialPage,
  close,
}: {
  org: Org;
  doc: Model["Document"];
  initial: Focus;
  initialPage: number;
  close: Close;
}) {
  const copy = useText(),
    { t, number, date } = copy;
  const [page, move] = useState(initialPage);
  const [added, reveal] = useState<string>();
  const result = useRef<HTMLLIElement>(null);
  const [position, select] = useState(0);
  const [version] = useState(doc.published);
  const [question, type] = useState("");
  const [focus, choose] = useState(initial);
  const [picker, showPicker] = useState(false);
  const [source, inspect] = useState<Check>();
  const [remove, confirm] = useState<Check>();
  const { options } = useScopes(org);
  const folders = useFolders(org, focus.scope, true);
  const work = useWork();
  const submit = useRequestKey();
  const path = { org_id: org.id, document_id: doc.id };
  const passages = useLoad(
    () =>
      read(
        api.GET(
          "/api/v1/organizations/{org_id}/documents/{document_id}/passages",
          { params: { path, query: { offset: page * 20 } } },
        ),
      ),
    JSON.stringify([doc.id, doc.published, page]),
  );
  const history = useLoad(
    () =>
      read(
        api.GET(endpoint, {
          params: {
            ...params(org.id),
            query: { document_id: doc.id, limit: 50 },
          },
        }),
      ),
    doc.id,
  );
  const items = history.value?.items;
  const active = items?.some(waiting);
  useEffect(() => {
    if (added && result.current) {
      result.current.scrollIntoView({ block: "nearest" });
      reveal(undefined);
    }
  }, [added, items]);
  useRefresh(history.reload, active ? 1000 : 7000);
  useRefresh(passages.reload);
  const match = passages.value?.[position];
  const changed =
    version !== doc.published || (!!match && match.version !== version);
  const excluded =
    focus.selected.length > 0 && !focus.selected.includes(doc.id);
  const restriction = {
    ...scopeOf(focus.scope),
    folder_id: focus.folder || undefined,
    include_subfolders: !!focus.folder && focus.recursive,
    document_ids: focus.selected.length ? focus.selected : undefined,
  };
  function describe(
    value: Pick<
      Check,
      | "branch_id"
      | "team_id"
      | "folder_id"
      | "include_subfolders"
      | "document_ids"
    >,
  ) {
    const labels = [
      options.find((o) => o.key === scopeKey(value))?.label ?? t.not_found,
    ];
    if (value.folder_id) {
      const trail = folderTrail(folders.value ?? [], value.folder_id);
      labels.push(trail.map((f) => f.name).join(" / ") || t.folderLabel);
      if (value.include_subfolders) labels.push(t.withChildren);
    }
    if (value.document_ids)
      labels.push(t.selection + " (" + number(value.document_ids.length) + ")");
    return labels.join(" · ");
  }
  const invalid =
    !match || changed || excluded || !question.trim() || !!passages.error;
  return (
    <Modal title={t.testSearch} close={close} busy={work.busy}>
      <div className="searchChecks">
        <div className="checkBuilder">
          <div className="checkEvidence">
            <h3>
              {doc.title} · v{number(doc.published ?? 0)}
            </h3>
            <CoverageNotice
              parts={doc.published_logical_parts}
              pages={doc.published_excluded_pages}
            />
            {changed ? (
              <p role="alert" className="error">
                {t.probeChanged}. {t.probeChangeHint}
              </p>
            ) : !passages.value ? (
              <Loading state={passages} />
            ) : (
              <>
                <label>
                  {t.expectedSource}
                  <select
                    value={position}
                    onChange={(event) => {
                      select(Number(event.target.value));
                      work.clear();
                    }}
                    disabled={work.busy}
                  >
                    {passages.value.map((p, index) => (
                      <option value={index} key={p.id}>
                        {t.passage}{" "}
                        {number(p.position ?? page * 20 + index + 1)} ·{" "}
                        {sourceLabel(p, copy) ?? p.body.slice(0, 52)}
                      </option>
                    ))}
                  </select>
                </label>
                {match && (
                  <Passage key={match.id} orgId={org.id} value={match} />
                )}
                <Pager
                  page={page}
                  move={(n) => {
                    select(0);
                    move(n);
                  }}
                  more={passages.value.length === 20}
                />
              </>
            )}
          </div>
          <div className="checkForm">
            <div className="checkScope">
              <div>
                <strong>{t.probeScope}</strong>
                <p>{describe(restriction)}</p>
              </div>
              <button
                className="icon"
                aria-label={t.chooseDocuments}
                title={t.chooseDocuments}
                disabled={work.busy}
                onClick={() => showPicker(true)}
              >
                <SlidersHorizontal />
              </button>
            </div>
            {excluded && (
              <p role="alert" className="error">
                {t.probeInvalid}
              </p>
            )}
            <Form
              submit={() =>
                work.run(async () => {
                  if (invalid || !match) return;
                  const body = {
                    ...restriction,
                    passage_id: match.id,
                    question: question.trim(),
                  };
                  const saved = await submit(org.id, body, (header) =>
                    read(
                      api.POST(endpoint, {
                        params: { ...params(org.id), header },
                        body,
                      }),
                    ),
                  );
                  reveal(saved.id);
                  type("");
                  work.setNotice("probeStored");
                  history.reload();
                })
              }
            >
              <label>
                {t.probeQuestion}
                <textarea
                  value={question}
                  onChange={(event) => {
                    type(event.target.value);
                    work.clear();
                  }}
                  placeholder={t.probeHint}
                  maxLength={1500}
                  required
                  disabled={work.busy}
                  rows={3}
                />
              </label>
              <small>{t.probeConsent}</small>
              <Submit disabled={invalid} busy={work.busy}>
                {t.probeSave}
              </Submit>
            </Form>
            <Feedback work={work} />
          </div>
        </div>
        <section className="checkHistory">
          <h3>
            {t.probeList}
            {items?.length ? " (" + number(items.length) + ")" : ""}
          </h3>
          {!items?.length && <p>{t.probeHelp}</p>}
          {!items ? (
            <Loading state={history} />
          ) : !items.length ? (
            <p className="empty">{t.probeEmpty}</p>
          ) : (
            <ul aria-live="polite">
              {items.map((item) => (
                <li key={item.id} ref={item.id === added ? result : undefined}>
                  <div className="checkDetails">
                    <strong id={"check-" + item.id}>{item.question}</strong>
                    <small>
                      {describe(item)} · v{number(item.version)}
                      {item.checked && " · " + date(item.checked)}
                    </small>
                    {item.state === "changed" && <p>{t.probeChangeHint}</p>}
                  </div>
                  <CheckResult item={item} />
                  <div className="row checkTools">
                    {item.passage_id && (
                      <button
                        className="icon"
                        title={t.probeInspect}
                        aria-label={t.probeInspect}
                        aria-describedby={"check-" + item.id}
                        onClick={() => inspect(item)}
                      >
                        <BookOpen />
                      </button>
                    )}
                    <button
                      className="icon"
                      title={t.probeRetry}
                      aria-label={t.probeRetry}
                      aria-describedby={"check-" + item.id}
                      disabled={work.busy || waiting(item)}
                      onClick={() =>
                        void work.run(async () => {
                          const path = { org_id: org.id, check_id: item.id };
                          await submit(item.id, path, (header) =>
                            read(
                              api.POST(
                                "/api/v1/organizations/{org_id}/search-checks/{check_id}/runs",
                                {
                                  params: { path, header },
                                },
                              ),
                            ),
                          );
                          history.reload();
                          work.setNotice("probeRestarted");
                        })
                      }
                    >
                      <RefreshCw />
                    </button>
                    <button
                      className="icon textDanger"
                      title={t.probeDelete}
                      aria-label={t.probeDelete}
                      aria-describedby={"check-" + item.id}
                      disabled={work.busy}
                      onClick={() => confirm(item)}
                    >
                      <Trash2 />
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
      {picker && (
        <DocumentScope
          checking
          org={org}
          scope={focus.scope}
          options={options}
          folders={folders}
          selected={focus.selected}
          initialFolder={focus.folder}
          initialRecursive={focus.recursive}
          close={() => showPicker(false)}
          apply={(selected, folder, recursive) => {
            choose({ ...focus, selected, folder, recursive });
            showPicker(false);
            work.clear();
          }}
        />
      )}
      {source?.passage_id && (
        <Source
          org={org}
          id={source.passage_id}
          scope={{
            branch_id: source.branch_id,
            team_id: source.team_id,
            folder_id: source.folder_id,
            include_subfolders: source.include_subfolders,
            document_ids: source.document_ids,
          }}
          close={() => inspect(undefined)}
        />
      )}
      {remove && items?.some((item) => item.id === remove.id) && (
        <Confirm
          title={t.probeDelete}
          description={remove.question}
          close={() => confirm(undefined)}
          label={t.delete}
          submit={async () => {
            await read(
              api.DELETE(
                "/api/v1/organizations/{org_id}/search-checks/{check_id}",
                { params: { path: { org_id: org.id, check_id: remove.id } } },
              ),
            );
            confirm(undefined);
            history.reload();
            work.clear();
            work.setNotice("probeRemoved");
          }}
        />
      )}
    </Modal>
  );
}
