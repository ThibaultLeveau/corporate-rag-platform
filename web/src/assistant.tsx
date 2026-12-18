import { CoverageNotice } from "./coverage";
import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  BookOpenText,
  Files,
  History,
  LoaderCircle,
  MessageSquare,
  PenLine,
  SlidersHorizontal,
  Trash2,
} from "lucide-react";
import {
  api,
  reason,
  read,
  useLoad,
  useWork,
  useRequestKey,
  type Model,
  type Org,
} from "./client";
import { Feedback, Loading, Modal, Confirm, type Close } from "./shared";
import {
  Pager,
  ScopeSelect,
  Source,
  scopeKey,
  scopeOf,
  useRefresh,
  useScopes,
} from "./knowledge";
import { ResearchLine, ongoing } from "./research";
import { useText } from "./i18n";
import { useFolders, type Focus } from "./folders";
import { DocumentScope } from "./document-scope";

export function Assistant({
  org,
  settings,
  initial,
}: {
  org: Org;
  settings: Close;
  initial?: Focus;
}) {
  const { t, number } = useText();
  const { access, options } = useScopes(org);
  const [scope, choose] = useState(initial?.scope ?? "");
  const [selected, setSelected] = useState<string[]>(initial?.selected ?? []);
  const [folder, chooseFolder] = useState(initial?.folder ?? "");
  const [recursive, include] = useState(initial?.recursive ?? false);
  const folders = useFolders(org, scope, true);
  const currentFolder = folders.value?.find((n) => n.id === folder);
  const restricted = !!(selected.length || folder);
  const [selecting, select] = useState(false);
  const [chat, setChat] = useState<Model["Transcript"]>();
  const [mode, setMode] = useState<Model["Ask"]["mode"]>("auto");
  const storageKey = "research:" + org.id;
  const [tracking, track] = useState(() =>
    initial ? "" : (sessionStorage.getItem(storageKey) ?? ""),
  );
  const [run, setRun] = useState<Model["ResearchRun"]>();
  const [offline, disconnect] = useState(false);
  const [draft, write] = useState("");
  const [history, show] = useState(false);
  const [source, open] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const work = useWork();
  const id = chat?.id;
  const allowed =
    options.some((o) => o.key === scope) && (!folder || !!currentFolder);
  const current = useRef("");
  const revision = useRef(0);
  const trackingRevision = useRef(0);
  const conversation = useRef(0);
  const recover = useRequestKey();

  function forgetRun() {
    trackingRevision.current++;
    sessionStorage.removeItem(storageKey);
    track("");
    setRun(undefined);
    disconnect(false);
  }
  function reset(key: string) {
    forgetRun();
    conversation.current++;
    current.current = "";
    revision.current++;
    setChat(undefined);
    choose(key);
    write("");
    open("");
    work.clear();
    input.current?.focus();
  }
  function display(data: Model["Transcript"]) {
    current.current = data.id;
    setChat(data);
    choose(scopeKey(data));
    setSelected(data.document_ids ?? []);
    chooseFolder(data.folder_id ?? "");
    include(data.include_subfolders ?? false);
  }
  function receive(data: Model["ResearchRun"]) {
    if (data.result) {
      display(data.result);
      setRun(undefined);
    } else {
      setRun(data);
      choose(scopeKey(data.request));
      setSelected(data.request.document_ids ?? []);
      chooseFolder(data.request.folder_id ?? "");
      include(data.request.include_subfolders ?? false);
      if (!ongoing(data.journal.phase)) write(data.request.question);
    }
    if (!ongoing(data.journal.phase)) track("");
  }
  useEffect(() => {
    if (!tracking) return;
    let active = true;
    const generation = trackingRevision.current;
    let timer: number | undefined;
    const poll = async () => {
      try {
        const data = await read(
          api.GET("/api/v1/organizations/{org_id}/research/{run_id}", {
            params: { path: { org_id: org.id, run_id: tracking } },
          }),
        );
        if (!active || generation !== trackingRevision.current) return;
        disconnect(false);
        receive(data);
        if (ongoing(data.journal.phase)) timer = window.setTimeout(poll, 450);
      } catch (error) {
        if (!active || generation !== trackingRevision.current) return;
        if (
          ["not_found", "forbidden", "unauthorized"].includes(reason(error))
        ) {
          reset("");
          work.report(error);
        } else {
          disconnect(true);
          timer = window.setTimeout(poll, 1500);
        }
      }
    };
    void poll();
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [tracking, org.id]);
  function cancel() {
    const version = revision.current;
    void read(
      api.POST("/api/v1/organizations/{org_id}/research/{run_id}/cancel", {
        params: { path: { org_id: org.id, run_id: tracking } },
      }),
    )
      .then((data) => {
        if (version === revision.current) {
          trackingRevision.current++;
          receive(data);
        }
      })
      .catch(work.report);
  }
  const busy = work.busy || !!tracking;
  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [id, chat?.turns.length, work.busy, run?.journal.id]);
  useEffect(() => {
    if (
      (!allowed && (!folder || folders.value || folders.error)) ||
      access.error
    ) {
      revision.current++;
      current.current = "";
      setChat(undefined);
      setRun(undefined);
      open("");
    }
  }, [allowed, access.error, folder, folders.value, folders.error]);
  useRefresh(() => {
    if (busy) return;
    if (run) {
      const generation = trackingRevision.current;
      void read(
        api.GET("/api/v1/organizations/{org_id}/research/{run_id}", {
          params: { path: { org_id: org.id, run_id: run.journal.id } },
        }),
      ).catch(() => {
        if (generation === trackingRevision.current) {
          forgetRun();
          open("");
        }
      });
    }
    if (!id) return;
    const version = revision.current;
    void read(
      api.GET(
        "/api/v1/organizations/{org_id}/conversations/{conversation_id}",
        { params: { path: { org_id: org.id, conversation_id: id } } },
      ),
    )
      .then((result) => {
        if (current.current === id && revision.current === version)
          setChat(result);
      })
      .catch(() => {
        if (current.current === id && revision.current === version) {
          setChat(undefined);
          open("");
          current.current = "";
        }
      });
  }, 5000);
  const selection: Model["Selection"] = {
    ...scopeOf(scope),
    folder_id: folder || undefined,
    include_subfolders: !!folder && recursive,
    document_ids: selected.length ? selected : undefined,
  };
  function ask() {
    if (!allowed || !org.ready || !draft.trim() || busy) return;
    // Keep focus while waiting, without pulling it back from a new citation.
    input.current?.focus();
    const version = ++revision.current;
    void work.run(async () => {
      const path = { org_id: org.id };
      const body = {
        ...selection,
        conversation_id: id,
        question: draft.trim(),
        mode,
      };
      const result = await recover(
        "answer",
        { path, body, conversation: conversation.current },
        (header) =>
          read(
            api.POST("/api/v1/organizations/{org_id}/answers", {
              params: { path, header },
              body,
            }),
          ),
      );
      if (version !== revision.current) return;
      write("");
      forgetRun();
      if ("journal" in result) {
        sessionStorage.setItem(storageKey, result.journal.id);
        track(result.journal.id);
        receive(result);
      } else display(result);
    });
  }
  const exchanges: {
    question: string;
    turn?: Model["Turn"];
    journal?: Model["ResearchJournal"] | null;
    key: string;
  }[] =
    chat?.turns.map((turn) => ({
      question: turn.question,
      turn,
      journal: turn.research,
      key: turn.research?.id ?? turn.id,
    })) ?? [];
  if (run && !exchanges.some((item) => item.key === run.journal.id))
    exchanges.push({
      question: run.request.question,
      journal: run.journal,
      key: run.journal.id,
    });
  if (!access.value) return <Loading state={access} />;
  return (
    <section
      className={"chat" + (!exchanges.length && !busy ? " startChat" : "")}
    >
      <header className="chatHeader">
        <h1>{t.assistant}</h1>
        <div className="row">
          <select
            className="answerMode"
            aria-label={t.answerMode}
            value={mode}
            disabled={busy}
            onChange={(e) => {
              const choice = e.target.value;
              if (
                choice === "auto" ||
                choice === "fast" ||
                choice === "deep_think"
              )
                setMode(choice);
            }}
          >
            <option value="auto">Auto</option>
            <option value="fast">Fast</option>
            <option value="deep_think">Deep Think</option>
          </select>
          <button
            disabled={busy}
            onClick={() => show(true)}
            aria-label={t.past}
            title={t.past}
          >
            <History />
            <span>{t.past}</span>
          </button>
          {!!(chat || draft || run) && (
            <button
              disabled={busy}
              aria-label={t.newChat}
              title={t.newChat}
              onClick={() => reset(scope)}
            >
              <PenLine />
              <span>{t.newChat}</span>
            </button>
          )}
        </div>
      </header>
      <div className="chatLog" role="log" ref={log}>
        {!exchanges.length && !busy ? (
          <div className="askTitle">
            <BookOpenText />
            <h2>{t.askTitle}</h2>
          </div>
        ) : null}
        {exchanges.map(({ turn, question, journal, key }) => (
          <div className="exchange" key={key}>
            <div className="question" aria-label={t.you}>
              {question}
            </div>
            <div className="reply">
              {journal ? (
                <ResearchLine
                  journal={journal}
                  open={open}
                  cancel={cancel}
                  offline={offline && journal.id === tracking}
                />
              ) : (
                <h3>
                  <BookOpenText size={18} />
                  {t.assistant}
                  <small>Fast</small>
                </h3>
              )}
              {turn && <Answer turn={turn} open={open} />}
              {turn?.partial_sources?.map((source) => (
                <CoverageNotice
                  key={source.document_id}
                  title={source.title + " · v" + number(source.version)}
                  parts={source.logical_parts}
                  pages={source.excluded_pages}
                />
              ))}
            </div>
          </div>
        ))}
        {tracking && !run && (
          <p role="status">{offline ? t.researchLost : t.loading}</p>
        )}
        {work.busy && (
          <div className="exchange">
            <div className="question">{draft}</div>
            <p className="row" role="status">
              <LoaderCircle className="spin" />
              {t.asking}
            </p>
          </div>
        )}
      </div>
      <div className="composerArea">
        {!org.ready &&
          (org.role === "owner" ? (
            <button className="setup" onClick={settings}>
              <SlidersHorizontal />
              {t.setup}
            </button>
          ) : (
            <p className="info">{t.missingMember}</p>
          ))}
        {restricted &&
        (work.error === "not_found" || (!allowed && !!folders.value)) ? (
          <p className="error" role="alert">
            {t.invalidSelection}
          </p>
        ) : (
          <Feedback work={work} />
        )}
        <form
          className="composer"
          onSubmit={(e) => {
            e.preventDefault();
            ask();
          }}
        >
          {folder && (
            <button
              type="button"
              className="folderSummary"
              disabled={busy}
              onClick={() => select(true)}
            >
              <Files />
              <span>
                {currentFolder?.root && !scopeKey(currentFolder)
                  ? t.commonOnly
                  : (currentFolder?.name ??
                    (folders.value ? t.not_found : t.loading))}
              </span>
              <small>{recursive ? t.withChildren : t.directOnly}</small>
            </button>
          )}
          <textarea
            aria-label={t.question}
            placeholder={chat ? t.followup : t.prompt}
            rows={2}
            maxLength={1500}
            value={draft}
            ref={input}
            disabled={!org.ready}
            readOnly={busy}
            onChange={(e) => write(e.target.value)}
            onKeyDown={(e) => {
              if (
                e.key === "Enter" &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing
              ) {
                e.preventDefault();
                ask();
              }
            }}
          />
          <div className="scopeControls">
            <ScopeSelect
              items={options}
              value={scope}
              disabled={busy || restricted}
              change={(key) => {
                const text = draft;
                reset(key);
                write(text);
              }}
            />
            <button
              type="button"
              className="docPicker"
              aria-label={
                t.chooseDocuments +
                (selected.length ? " (" + number(selected.length) + ")" : "")
              }
              title={t.chooseDocuments}
              aria-haspopup="dialog"
              data-active={restricted}
              disabled={busy || (!allowed && !restricted)}
              onClick={() => select(true)}
            >
              <Files />
              <span>{t.documents}</span>
              {!!selected.length && <strong>{number(selected.length)}</strong>}
            </button>

            <button
              type="submit"
              className="primary"
              aria-label={t.send}
              title={t.send}
              disabled={!org.ready || !allowed || !draft.trim() || busy}
            >
              <ArrowUp />
            </button>
          </div>
        </form>
      </div>
      {selecting && (
        <DocumentScope
          org={org}
          scope={scope}
          options={options}
          selected={selected}
          folders={folders}
          initialFolder={folder}
          initialRecursive={recursive}
          close={() => select(false)}
          apply={(ids, next, descendants) => {
            select(false);
            if (
              folder !== next ||
              recursive !== descendants ||
              ids.length !== selected.length ||
              ids.some((id, i) => id !== selected[i])
            ) {
              reset(scope);
              write(draft);
              setSelected(ids);
              chooseFolder(next);
              include(descendants);
            }
          }}
        />
      )}
      {history && (
        <ChatHistory
          org={org}
          close={() => show(false)}
          load={(result) => {
            reset(scopeKey(result));
            display(result);
            show(false);
          }}
          removed={(key) => {
            if (id === key) reset(scope);
          }}
        />
      )}
      {source && (
        <Source
          org={org}
          id={source}
          scope={selection}
          close={() => open("")}
        />
      )}
    </section>
  );
}

export function Answer({
  turn,
  open,
}: {
  turn: Model["Turn"];
  open: (id: string) => void;
}) {
  const { t } = useText();
  return (
    <div className="answer">
      {turn.answer.split(/(\[\d+\])/g).map((text, index) => {
        const n = Number(text.slice(1, -1));
        const id = turn.citations[n - 1];
        const external = turn.public_sources?.[n - 1 - turn.citations.length];
        if (index % 2 && external)
          return (
            <a
              key={index}
              href={external.url}
              target="_blank"
              rel="noopener noreferrer"
              aria-label={t.researchLink + " " + n + " · " + external.title}
            >
              {text}
            </a>
          );
        return index % 2 && id ? (
          <button
            key={index}
            className="cite"
            aria-label={t.seeSource + " " + n}
            onClick={() => open(id)}
          >
            {text}
          </button>
        ) : (
          text
        );
      })}
    </div>
  );
}

function ChatHistory({
  org,
  close,
  load,
  removed,
}: {
  org: Org;
  close: Close;
  load: (v: Model["Transcript"]) => void;
  removed: (id: string) => void;
}) {
  const { t, date, number } = useText();
  const [page, move] = useState(0);
  const [deleting, confirm] = useState<Model["Conversation"]>();
  const work = useWork();
  const state = useLoad(
    () =>
      read(
        api.GET("/api/v1/organizations/{org_id}/conversations", {
          params: {
            path: { org_id: org.id },
            query: { offset: page * 15, limit: 16 },
          },
        }),
      ),
    String(page),
  );
  useRefresh(state.reload, 5000);
  return (
    <Modal title={t.private} close={close} panel>
      <Feedback work={work} />
      {!state.value ? (
        <Loading state={state} />
      ) : (
        <>
          {!state.value.length && <p>{t.emptyHistory}</p>}
          <div>
            {state.value.slice(0, 15).map((chat) => (
              <div className="historyItem" key={chat.id}>
                <button
                  disabled={work.busy}
                  onClick={() =>
                    work.run(async () =>
                      load(
                        await read(
                          api.GET(
                            "/api/v1/organizations/{org_id}/conversations/{conversation_id}",
                            {
                              params: {
                                path: {
                                  org_id: org.id,
                                  conversation_id: chat.id,
                                },
                              },
                            },
                          ),
                        ),
                      ),
                    )
                  }
                >
                  <MessageSquare />
                  <span>
                    {chat.preview}
                    <small>
                      {date(chat.updated)}
                      {chat.folder_id && " · " + t.folderLabel}
                      {chat.document_ids &&
                        " · " +
                          t.selection +
                          " (" +
                          number(chat.document_ids.length) +
                          ")"}
                    </small>
                  </span>
                </button>
                <button
                  className="icon"
                  aria-label={t.delete + " · " + chat.preview}
                  onClick={() => confirm(chat)}
                >
                  <Trash2 />
                </button>
              </div>
            ))}
          </div>
          <Pager page={page} move={move} more={state.value.length > 15} />
        </>
      )}
      {deleting && (
        <Confirm
          title={t.removeChat}
          description={deleting.preview}
          label={t.delete}
          close={() => confirm(undefined)}
          submit={async () => {
            await read(
              api.DELETE(
                "/api/v1/organizations/{org_id}/conversations/{conversation_id}",
                {
                  params: {
                    path: { org_id: org.id, conversation_id: deleting.id },
                  },
                },
              ),
            );
            removed(deleting.id);
            confirm(undefined);
            state.reload();
          }}
        />
      )}
    </Modal>
  );
}
