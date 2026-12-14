import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  CalendarCheck2,
  CalendarClock,
  ChevronRight,
  FileText,
  FilePenLine,
  Trash2,
  Check,
  Archive,
} from "lucide-react";
import {
  api,
  read,
  useLoad,
  useWork,
  useRequestKey,
  Failure,
  params,
  type Model,
  type Org,
} from "./client";
import {
  Confirm,
  Header,
  Modal,
  Loading,
  Feedback,
  SearchBox,
  Form,
  type Close,
} from "./shared";
import { useTerm, scopeKey, useRefresh, Pager, FileLink } from "./knowledge";
import { ArticleLink } from "./articles";
import type { Option } from "./folders";
import { useText } from "./i18n";
import { asInput, instant } from "./deadlines";
import "./maintenance.css";

const policies = "/api/v1/organizations/{org_id}/maintenance";
const policy =
  "/api/v1/organizations/{org_id}/documents/{document_id}/maintenance";
const contributors =
  "/api/v1/organizations/{org_id}/documents/{document_id}/maintenance/contributors";
const views = ["all", "mine", "due", "expired", "unassigned"] as const;
type View = (typeof views)[number];
type Entry = Model["Policy"];
type Person = Model["Contributor"];
type Props = { org: Org; editors: Option[]; close: Close };
type Result =
  | "policySaved"
  | "policyReviewed"
  | "policyRetired"
  | "policyRestored"
  | "policyDeleted";

function Status({ item }: { item: Entry }) {
  const { t } = useText();
  if (item.expired) return <span className="pill red">{t.policyOver}</span>;
  if (item.due) return <span className="pill due">{t.policyDue}</span>;
  if (item.reviewed_version && item.reviewed_version === item.published)
    return <span className="pill green">{t.policyCurrent}</span>;
  return (
    <span className="pill">
      {item.review_at || item.expires_at ? t.policyScheduled : t.policyUnset}
    </span>
  );
}

export function Maintenance({ org, editors, close }: Props) {
  const { t, number, utc } = useText();
  const [view, choose] = useState<View>("all");
  const [selected, open] = useState("");
  const work = useWork();
  const { filter, type, title, page, move } = useTerm();
  const back = useRef<HTMLButtonElement>(null);
  useEffect(() => back.current?.focus(), []);
  const labels = {
    all: t.policyAll,
    mine: t.policyMine,
    due: t.policyDue,
    expired: t.policyExpired,
    unassigned: t.policyUnassigned,
  };
  const query = { view, title, offset: page * 20, limit: 20 };
  const listing = useLoad(
    () => read(api.GET(policies, { params: { ...params(org.id), query } })),
    JSON.stringify([org.id, query]),
  );
  useRefresh(listing.reload);
  const rows = listing.value;
  return (
    <section className="reviewQueue">
      <button className="batchBack" ref={back} onClick={close}>
        <ArrowLeft />
        {t.documents}
      </button>
      <Header title={t.maintenance} />
      <div className="reviewFilters">
        <SearchBox
          value={filter}
          change={type}
          label={t.searchDocs}
          maxLength={96}
        />
        <select
          aria-label={t.policyFilter}
          value={view}
          onChange={(e) => {
            const selected = views.find((v) => v === e.target.value);
            if (selected) {
              choose(selected);
              move(0);
              work.clear();
            }
          }}
        >
          {views.map((v) => (
            <option key={v} value={v}>
              {labels[v]}
            </option>
          ))}
        </select>
      </div>
      <Feedback work={work} />
      {!rows ? (
        <Loading state={listing} />
      ) : (
        <>
          {!rows.items.length ? (
            <div className="box empty">
              <p>{t.policyEmpty}</p>
            </div>
          ) : (
            <div className="box reviewList">
              <div aria-hidden className="reviewLine reviewLabels">
                <span>
                  {t.policyTitle} · {number(rows.total)}
                </span>
                <span>{t.policySteward}</span>
                <span>{t.policyReview}</span>
                <span>{t.policyEnd}</span>
                <span>{t.status}</span>
              </div>
              {rows.items.map((item) => {
                const Icon = item.archived
                  ? Archive
                  : item.article
                    ? FilePenLine
                    : FileText;
                return (
                  <button
                    key={item.id}
                    className="reviewLine"
                    onClick={() => open(item.id)}
                  >
                    <span className="reviewName">
                      <Icon />
                      <span>
                        <strong>{item.title}</strong>
                        <small>
                          {editors.find((e) => e.key === scopeKey(item))?.label}
                          {item.published
                            ? " · v" + number(item.published)
                            : ""}
                        </small>
                      </span>
                    </span>
                    <span
                      className={item.reassignment_needed ? "reviewFlag" : ""}
                    >
                      <small>{t.policySteward}</small>
                      {item.reassignment_needed
                        ? t.policyReassign
                        : (item.steward?.name ?? t.policyAnyone)}
                    </span>
                    <span className={item.due ? "reviewFlag" : ""}>
                      <small>{t.policyReview}</small>
                      {item.review_at ? utc(item.review_at) : "—"}
                    </span>
                    <span className={item.expired ? "reviewPast" : ""}>
                      <small>{t.policyEnd}</small>
                      {item.expires_at ? utc(item.expires_at) : "—"}
                    </span>
                    <Status item={item} />
                    <ChevronRight />
                  </button>
                );
              })}
            </div>
          )}
          <Pager page={page} move={move} more={(page + 1) * 20 < rows.total} />
        </>
      )}
      {selected && (
        <PolicyDialog
          org={org}
          editors={editors}
          id={selected}
          close={() => open("")}
          done={(result) => {
            work.setNotice(result);
            open("");
            listing.reload();
          }}
        />
      )}
    </section>
  );
}

type Target = { org_id: string; document_id: string };
function Picker({
  target,
  selected,
  close,
  choose,
}: {
  target: Target;
  selected: Person | null;
  close: Close;
  choose: (person: Person | null) => void;
}) {
  const { t } = useText();
  const { filter, type, title, page, move } = useTerm();
  const query = { name: title, offset: page * 8, limit: 8 };
  const listing = useLoad(
    () => read(api.GET(contributors, { params: { path: target, query } })),
    JSON.stringify([target, query]),
  );
  useRefresh(listing.reload);
  const list = listing.value;
  return (
    <Modal title={t.policySteward} close={close}>
      <SearchBox
        value={filter}
        change={type}
        label={t.policySearch}
        maxLength={96}
      />
      {!list ? (
        <Loading state={listing} />
      ) : (
        <>
          <div className="peoplePicker">
            {!page && !title && (
              <button aria-pressed={!selected} onClick={() => choose(null)}>
                {t.policyAnyone}
                {!selected && <Check />}
              </button>
            )}
            {list.items.map((p) => (
              <button
                aria-pressed={p.id === selected?.id}
                key={p.id}
                onClick={() => choose(p)}
              >
                {p.name}
                {selected?.id === p.id && <Check />}
              </button>
            ))}
            {!list.items.length && <p>{t.policyEmpty}</p>}
          </div>
          <Pager page={page} move={move} more={(page + 1) * 8 < list.total} />
        </>
      )}
    </Modal>
  );
}

type Details = Props & { id: string; done: (result: Result) => void };

export function PolicyDialog(props: Details) {
  const { t } = useText();
  const target = { org_id: props.org.id, document_id: props.id };
  const state = useLoad(
    () => read(api.GET(policy, { params: { path: target } })),
    JSON.stringify(target),
  );
  useRefresh(state.reload);
  const [copy, reset] = useState(0);
  if (!state.value)
    return (
      <Modal title={t.policy} close={props.close}>
        <Loading state={state} />
      </Modal>
    );
  return (
    <Settings
      key={copy}
      {...props}
      target={target}
      current={state.value}
      reload={() => {
        state.reload();
        reset((c) => c + 1);
      }}
    />
  );
}

function DateField({
  label,
  value,
  update,
  disabled = false,
}: {
  label: string;
  value: string;
  update: (value: string) => void;
  disabled?: boolean;
}) {
  const { t, utc } = useText();
  const stamp = instant(value, null);
  const display = stamp && stamp.endsWith("Z") ? utc(stamp) : t.policyUnset;
  return (
    <label>
      {label}
      <span className="deadlineInput">
        <input
          aria-label={label}
          type="datetime-local"
          step="1"
          min="0001-01-01T00:00"
          max="9999-12-31T23:59:59"
          value={value}
          disabled={disabled}
          onChange={(e) => update(e.target.value)}
        />
        <span aria-hidden>{display}</span>
      </span>
    </label>
  );
}

function Settings({
  org,
  editors,
  close,
  done,
  current,
  target,
  reload,
}: Details & { current: Entry; target: Target; reload: Close }) {
  const { t, number, utc } = useText();
  const [item] = useState(current);
  const [owner, choose] = useState(item.steward);
  const [review, setReview] = useState(asInput(item.review_at));
  const [until, setEnd] = useState(
    item.expired ? "" : asInput(item.expires_at),
  );
  const [action, show] = useState<
    "assign" | "expire" | "delete" | "confirm" | "renew"
  >();
  const [next, setNext] = useState(item.due ? "" : asInput(item.review_at));
  const work = useWork();
  const request = useRequestKey();
  type Decision = "save" | "renew" | "expire" | "confirm";
  const [pending, hold] = useState<Decision>();
  const revision = item.revision;
  const params = { path: target };
  const stale =
    revision !== current.revision ||
    item.expired !== current.expired ||
    item.steward?.id !== current.steward?.id ||
    item.can_confirm !== current.can_confirm;
  const dirty =
    item.steward?.id !== owner?.id ||
    instant(review, item.review_at) !== item.review_at ||
    instant(until, item.expires_at) !== item.expires_at;
  const dismiss = () => {
    hold(undefined);
    show(undefined);
  };
  // A refresh may observe the first write before its response arrives.
  // Keep the accepted form frozen until the same decision can be recovered.
  const decide = async (
    decision: Decision,
    body: object,
    send: (header: { "Idempotency-Key": string }) => Promise<unknown>,
    success: Result,
  ) => {
    hold(decision);
    try {
      await request(decision, { target, body }, send);
    } catch (error) {
      if (!(error instanceof Failure && error.message === "deliveryUnknown"))
        hold(undefined);
      throw error;
    }
    done(success);
  };
  const save = async () => {
    const body = {
      revision,
      steward_id: owner?.id ?? null,
      review_at: instant(review, item.review_at),
      expires_at: instant(until, item.expires_at),
      renew: item.expired,
    };
    await decide(
      item.expired ? "renew" : "save",
      body,
      (header) =>
        read(api.PUT(policy, { params: { ...params, header }, body })),
      item.expired ? "policyRestored" : "policySaved",
    );
  };
  const locked = work.busy || stale || !!pending;
  const conflict = (stale && !pending) || work.error === "policy_conflict";
  return (
    <Modal title={t.policy} close={close} busy={work.busy}>
      <div className="reviewInfo">
        <div className="row split">
          <h3>{current.title}</h3>
          <Status item={current} />
        </div>
        <p>
          {editors.find((e) => e.key === scopeKey(current))?.label}
          {current.published ? " · v" + number(current.published) : ""}
          {current.archived ? " · " + t.archives : ""}
        </p>
        {!current.expired && current.published && (
          <div className="row">
            <FileLink
              org={org}
              id={current.id}
              version={current.published}
              restricted={current.published_preview_only}
            />
            {current.article && (
              <ArticleLink
                org={org}
                id={current.id}
                version={current.published}
              />
            )}
          </div>
        )}
        {current.reviewed_at && current.reviewed_version && (
          <p>
            {t.policyLast} · v{number(current.reviewed_version)} ·{" "}
            {utc(current.reviewed_at)}
            {current.reviewed_by ? " · " + current.reviewed_by.name : ""}
          </p>
        )}
        {current.expired && (
          <p>{current.archived ? t.policyArchiveInfo : t.policyExpiredInfo}</p>
        )}
      </div>
      <Form
        submit={() => {
          if (!dirty || (locked && pending !== "save")) return;
          if (item.expired) show("renew");
          else void work.run(save);
        }}
      >
        <label>
          {t.policySteward}
          <button
            type="button"
            className="steward"
            aria-label={t.policySteward}
            disabled={locked}
            onClick={() => show("assign")}
          >
            {stale
              ? (current.steward?.name ?? t.policyAnyone)
              : (owner?.name ?? t.policyAnyone)}
            <ChevronRight />
          </button>
        </label>
        {current.reassignment_needed && !owner && (
          <p className="reviewFlag">{t.policyReassign}</p>
        )}
        <div className="reviewDates">
          <DateField
            label={t.policyReview}
            value={review}
            disabled={locked}
            update={setReview}
          />
          <DateField
            label={t.policyEnd}
            value={until}
            disabled={locked}
            update={setEnd}
          />
        </div>
        <p className="policyHint">{t.policyTime}</p>
        {conflict ? (
          <p role="alert" className="error">
            {t.policy_conflict}
          </p>
        ) : (
          <Feedback work={work} />
        )}
        {conflict ? (
          <button type="button" onClick={reload}>
            {t.policyReload}
          </button>
        ) : (
          <div className="reviewActions">
            {pending === "save" ? (
              <button type="button" disabled={work.busy} onClick={reload}>
                {t.policyReload}
              </button>
            ) : (
              <button
                type="button"
                disabled={locked}
                className="textDanger"
                onClick={() => show(item.expired ? "delete" : "expire")}
              >
                {item.expired ? <Trash2 /> : <CalendarClock />}
                {item.expired ? t.delete : t.policyNow}
              </button>
            )}
            {current.can_confirm && !dirty ? (
              <button
                type="button"
                className="primary"
                disabled={locked}
                onClick={() => show("confirm")}
              >
                <CalendarCheck2 />
                {t.policyConfirm}
              </button>
            ) : (
              <button
                className="primary"
                disabled={!dirty || work.busy || (locked && pending !== "save")}
              >
                {item.expired ? t.policyRestore : t.save}
              </button>
            )}
          </div>
        )}
      </Form>
      {action === "assign" && !stale && (
        <Picker
          target={target}
          selected={owner}
          close={dismiss}
          choose={(p) => {
            choose(p);
            dismiss();
          }}
        />
      )}
      {action === "confirm" &&
        (!stale ||
          (pending === "confirm" &&
            item.published === current.published &&
            item.steward?.id === current.steward?.id)) &&
        current.can_confirm &&
        item.published && (
          <Confirm
            title={t.policyConfirmAsk}
            close={dismiss}
            label={t.policyConfirm}
            danger={false}
            description={
              <>
                <strong>
                  {item.title} · v{number(item.published)}
                </strong>
                <br />
                {t.policyConfirmInfo}
                <span className="nextDate">
                  <DateField
                    label={t.policyReview}
                    value={next}
                    update={setNext}
                    disabled={!!pending}
                  />
                </span>
              </>
            }
            submit={async () => {
              if (!item.published) return;
              const body = {
                revision,
                expected_version: item.published,
                review_at: instant(next, item.review_at),
              };
              await decide(
                "confirm",
                body,
                (header) =>
                  read(
                    api.POST(
                      "/api/v1/organizations/{org_id}/documents/{document_id}/maintenance/confirm",
                      { params: { ...params, header }, body },
                    ),
                  ),
                "policyReviewed",
              );
            }}
          />
        )}
      {action === "renew" && (!stale || pending === "renew") && (
        <Confirm
          title={t.policyRestoreAsk}
          description={
            <>
              <strong>{item.title}</strong>
              <br />
              {item.archived ? t.policyArchiveInfo : t.policyRestoreInfo}
            </>
          }
          close={dismiss}
          label={t.policyRestore}
          danger={false}
          submit={save}
        />
      )}
      {action === "expire" && (!stale || pending === "expire") && (
        <Confirm
          title={t.policyNowAsk}
          description={
            <>
              <strong>{item.title}</strong>
              <br />
              {t.policyNowInfo}
            </>
          }
          close={dismiss}
          label={t.policyNow}
          submit={async () => {
            const body = { revision };
            await decide(
              "expire",
              body,
              (header) =>
                read(
                  api.POST(
                    "/api/v1/organizations/{org_id}/documents/{document_id}/maintenance/expire",
                    { params: { ...params, header }, body },
                  ),
                ),
              "policyRetired",
            );
          }}
        />
      )}
      {action === "delete" && !stale && (
        <Confirm
          title={t.confirmFile}
          description={
            <>
              <strong>{item.title}</strong>
              <br />
              {t.deleteSelectionWarning}
            </>
          }
          close={dismiss}
          label={t.delete}
          submit={async () => {
            await read(
              api.DELETE(
                "/api/v1/organizations/{org_id}/documents/{document_id}",
                {
                  params: { ...params, query: { expired_revision: revision } },
                },
              ),
            );
            done("policyDeleted");
          }}
        />
      )}
    </Modal>
  );
}
