import { lazy, Suspense, useMemo, useRef, useState } from "react";
import {
  Check,
  ChevronRight,
  LockKeyhole,
  MessageSquare,
  Send,
  UserRound,
} from "lucide-react";
import { api, read, useLoad, useWork, type Model, type Org } from "./client";
import { useText } from "./i18n";
import { Pager, useRefresh } from "./knowledge";
import {
  Modal,
  Confirm,
  SearchBox,
  Feedback,
  Loading,
  type Close,
} from "./shared";
import "./article-reviews.css";
import { Attachments } from "./article-attachments";

const RichArticle = lazy(() => import("./article-rich"));
const path = "/api/v1/organizations/{org_id}/article-reviews/{review_id}";
type Props = { org: Org; close: Close };
type View = "sent" | "received";

export function ReviewInvite({
  org,
  draft,
  close,
}: Props & { draft: Model["DraftSummary"] }) {
  const { t, number } = useText();
  const work = useWork();
  const [name, find] = useState("");
  const [page, move] = useState(0);
  const [choice, choose] = useState<string>();
  const [sent, show] = useState<string>();
  const request = useRef<{ peer: string; key: string } | undefined>(undefined);
  const params = { path: { org_id: org.id, draft_id: draft.id } };
  const people = useLoad(
    () =>
      read(
        api.GET(
          "/api/v1/organizations/{org_id}/article-drafts/{draft_id}/reviewers",
          {
            params: {
              ...params,
              query: {
                revision: draft.revision,
                name,
                offset: page * 6,
                limit: 6,
              },
            },
          },
        ),
      ),
    [org.id, draft.id, draft.revision, page, name].join("/"),
  );
  useRefresh(() => {
    if (!sent && !work.busy) people.reload();
  });
  const list = people.value;
  const peer = list?.items.find((person) => person.id === choice);
  function invite() {
    if (!peer) return;
    const pending =
      request.current?.peer === peer.id
        ? request.current
        : { peer: peer.id, key: crypto.randomUUID() };
    request.current = pending;
    void work.run(async () => {
      const review = await read(
        api.POST(
          "/api/v1/organizations/{org_id}/article-drafts/{draft_id}/reviews",
          {
            params: { ...params, header: { "Idempotency-Key": pending.key } },
            body: { reviewer_id: peer.id, revision: draft.revision },
          },
        ),
      );
      show(review.id);
    });
  }
  if (sent) return <Discussion org={org} id={sent} author close={close} />;
  return (
    <Modal title={t.reviewInvite} busy={work.busy} close={close} focusSearch>
      <div className="peerList">
        {list && (
          <div className="reviewSubject">
            <strong>{draft.title}</strong>
            <small>
              {t.reviewRevisionLabel} {number(draft.revision)}
            </small>
          </div>
        )}
        <p>{t.reviewDisclaimer}</p>
        <SearchBox
          value={name}
          change={(v) => {
            find(v);
            move(0);
            choose(undefined);
            work.clear();
          }}
          label={t.reviewRecipient}
          maxLength={96}
        />
        {list ? (
          <>
            {!list.items.length && <p className="empty">{t.reviewNoPeer}</p>}
            {list.items.map((person) => (
              <button
                type="button"
                className="peerChoice"
                key={person.id}
                aria-pressed={person.id === choice}
                disabled={work.busy}
                onClick={() => {
                  choose(person.id);
                  work.clear();
                }}
              >
                <UserRound />
                <span>
                  {person.name}{" "}
                  {(list.total > list.items.length ||
                    list.items.some(
                      (other) =>
                        other.id !== person.id && other.name === person.name,
                    )) && <small>#{person.id.slice(0, 8)}</small>}
                </span>
                {person.id === choice && <Check />}
              </button>
            ))}
            <Pager
              page={page}
              move={(p) => {
                move(p);
                choose(undefined);
              }}
              more={(page + 1) * 6 < list.total}
            />
          </>
        ) : (
          <Loading state={people} />
        )}
        <Feedback work={work} />
        <div className="row split">
          <button onClick={close} disabled={work.busy}>
            {t.cancel}
          </button>
          <button
            className="primary"
            onClick={invite}
            disabled={!peer || work.busy}
          >
            <Send />
            {t.reviewInvite}
          </button>
        </div>
      </div>
    </Modal>
  );
}

export function ReviewInbox({ org, close }: Props) {
  const { t, date, number } = useText();
  const [page, move] = useState(0);
  const [view, change] = useState<View>("received");
  const [current, open] = useState<string>();
  const listing = useLoad(
    () =>
      read(
        api.GET("/api/v1/organizations/{org_id}/article-reviews", {
          params: {
            path: { org_id: org.id },
            query: { view, offset: page * 10, limit: 10 },
          },
        }),
      ),
    [org.id, view, page].join("/"),
  );
  useRefresh(listing.reload);
  const inbox = listing.value;
  return (
    <Modal title={t.reviews} close={close}>
      <div className="peerList">
        <div className="articleModes" role="group" aria-label={t.reviews}>
          {(["received", "sent"] as const).map((v) => (
            <button
              key={v}
              aria-pressed={view === v}
              onClick={() => {
                change(v);
                move(0);
              }}
            >
              {v === "received" ? t.reviewReceived : t.reviewSent}
            </button>
          ))}
        </div>
        {inbox ? (
          <>
            {!inbox.items.length && (
              <p className="empty">
                {view === "received" ? t.reviewInboxEmpty : t.reviewOutboxEmpty}
              </p>
            )}
            {inbox.items.map((item) => (
              <button
                className="peerChoice"
                key={item.id}
                onClick={() => open(item.id)}
              >
                <MessageSquare />
                <span>
                  <strong>{item.title}</strong>
                  <small>
                    {view === "received"
                      ? item.author.name
                      : item.reviewer.name}{" "}
                    · {t.reviewRevisionLabel} {number(item.revision)} ·{" "}
                    {date(item.created)}
                  </small>
                </span>
                <ChevronRight />
              </button>
            ))}
            <Pager
              page={page}
              move={move}
              more={(page + 1) * 10 < inbox.total}
            />
          </>
        ) : (
          <Loading state={listing} />
        )}
        {current && (
          <Discussion
            org={org}
            id={current}
            author={view === "sent"}
            close={() => {
              open(undefined);
              listing.setValue(undefined);
              listing.reload();
            }}
          />
        )}
      </div>
    </Modal>
  );
}

function useExcerpts(data: Model["ReviewThread"] | undefined) {
  const { t, lang } = useText();
  const source = data?.markdown;
  const structure = data?.structure;
  return useMemo(() => {
    const labels = new Map<string, string>();
    const number = new Intl.NumberFormat(lang).format;
    if (!source || !structure) return labels;
    const points = Array.from(source);
    for (const [index, block] of structure.blocks.entries()) {
      // Avoid exposing internal/media paths as passage labels.
      const phrase = points
        .slice(block.start, Math.min(block.end, block.start + 100))
        .join("")
        .replace(/!?\[([^\]]*)\]\([^)]*(?:\)|$)/g, "$1")
        .replace(/^#+\s*/, "")
        .replace(/\*\*([^*]+)\*\*/g, "$1")
        .replace(/`([^`]+)`/g, "$1")
        .replace(/\s+/g, " ")
        .trim();
      labels.set(
        block.id,
        t.passage +
          " " +
          number(index + 1) +
          (phrase ? " · " + Array.from(phrase).slice(0, 58).join("") : ""),
      );
    }
    return labels;
  }, [source, structure, lang, t]);
}

function Discussion({
  org,
  id,
  author,
  close,
}: Props & { id: string; author: boolean }) {
  const { t, number } = useText();
  const [page, move] = useState(0);
  const [closing, confirm] = useState(false);
  const [body, edit] = useState("");
  const [anchor, select] = useState("");
  const work = useWork();
  const pending = useRef<
    { text: string; anchor: string; key: string } | undefined
  >(undefined);
  const params = { path: { org_id: org.id, review_id: id } };
  const detail = useLoad(
    () =>
      read(
        api.GET(path, {
          params: { ...params, query: { offset: page * 10, limit: 10 } },
        }),
      ),
    [org.id, id, page].join("/"),
  );
  useRefresh(detail.reload);
  const thread = detail.value;
  const excerpts = useExcerpts(thread);
  function comment() {
    if (!thread || !body.trim()) return;
    const request =
      pending.current?.text === body && pending.current.anchor === anchor
        ? pending.current
        : { text: body, anchor, key: crypto.randomUUID() };
    pending.current = request;
    void work.run(async () => {
      const result = await read(
        api.POST(
          "/api/v1/organizations/{org_id}/article-reviews/{review_id}/comments",
          {
            params: { ...params, header: { "Idempotency-Key": request.key } },
            body: {
              revision: thread.revision,
              text: body,
              block_id: anchor || null,
            },
          },
        ),
      );
      pending.current = undefined;
      edit("");
      select("");
      move(Math.floor((result.position - 1) / 10));
      detail.reload();
    });
  }
  return (
    <Modal title={t.reviewDiscussion} close={close} busy={work.busy}>
      {!thread ? (
        <Loading state={detail} />
      ) : (
        <div className="reviewWorkspace">
          <div className="reviewTop">
            <div className="reviewSubject">
              <strong>{thread.title}</strong>
              <small>
                {t.reviewRevisionLabel} {number(thread.revision)} ·{" "}
                {thread.author.name} / {thread.reviewer.name}
              </small>
            </div>
            {author && (
              <button
                className="textDanger"
                onClick={() => confirm(true)}
                disabled={work.busy}
              >
                {t.reviewClose}
              </button>
            )}
          </div>
          <div className="reviewPreview">
            <Suspense fallback={<p role="status">{t.loading}</p>}>
              <RichArticle
                orgId={org.id}
                source={thread.markdown}
                layout={thread.structure}
                media={
                  "/api/v1/organizations/" + org.id + "/article-reviews/" + id
                }
              />
              <Attachments
                org={org.id}
                target={{ review_id: id }}
                items={thread.attachments}
              />
            </Suspense>
          </div>
          <section className="reviewNotes" aria-label={t.reviewDiscussion}>
            <p className="reviewPrivacy">
              <LockKeyhole />
              {t.reviewNote}
            </p>
            <div className="reviewComments" aria-live="polite">
              {!thread.total && <p>{t.reviewFirst}</p>}
              {thread.comments.map((note) => (
                <div key={note.position} className="reviewComment">
                  <strong>
                    {note.by_author ? thread.author.name : thread.reviewer.name}
                  </strong>
                  {note.block_id && (
                    <small>{excerpts.get(note.block_id)}</small>
                  )}
                  <p dir="auto">{note.text}</p>
                </div>
              ))}
            </div>
            <Pager
              page={page}
              move={move}
              more={(page + 1) * 10 < thread.total}
            />
            {!!excerpts.size && (
              <label>
                {t.reviewAnchor}
                <select
                  value={anchor}
                  onChange={(e) => select(e.target.value)}
                  disabled={work.busy}
                >
                  <option value="">{t.reviewWhole}</option>
                  {Array.from(excerpts, ([key, label]) => (
                    <option key={key} value={key}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label>
              {t.reviewComment}
              <textarea
                value={body}
                rows={3}
                maxLength={1600}
                disabled={work.busy}
                onChange={(e) => {
                  edit(e.target.value);
                  work.clear();
                }}
              />
            </label>
            <Feedback work={work} />
            <button
              className="primary"
              disabled={!body.trim() || work.busy}
              onClick={comment}
            >
              <Send />
              {t.reviewReply}
            </button>
          </section>
          {closing && (
            <Confirm
              title={t.reviewClose}
              label={t.reviewClose}
              description={t.reviewPurge}
              close={() => confirm(false)}
              submit={async () => {
                await read(
                  api.DELETE(path, {
                    params: { ...params, query: { revision: thread.revision } },
                  }),
                );
                close();
              }}
            />
          )}
        </div>
      )}
    </Modal>
  );
}
