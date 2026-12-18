import { ChevronRight, ExternalLink } from "lucide-react";
import { useState } from "react";
import { type Model } from "./client";
import { useText, message } from "./i18n";

export function ongoing(phase: Model["ResearchJournal"]["phase"]) {
  return ["queued", "planning", "searching", "checking", "retrying"].includes(
    phase,
  );
}

export function ResearchLine({
  journal,
  open,
  cancel,
  offline,
}: {
  journal: Model["ResearchJournal"];
  open: (id: string) => void;
  cancel: () => void;
  offline: boolean;
}) {
  const { t, number, lang } = useText();
  const [expanded, toggle] = useState(false);
  const phase = {
    queued: t.researchQueued,
    planning: t.researchPlanning,
    searching: t.researchSearching,
    checking: t.researchChecking,
    retrying: t.researchRetrying,
    completed: t.researchCompleted,
    partial: t.researchPartial,
    clarification: t.researchClarification,
    cancelled: t.researchCancelled,
    failed: t.failed,
  }[journal.phase];
  const state = {
    searching: t.researchSearching,
    reading: t.researchReading,
    done: t.done,
    error: t.failed,
    stopped: t.researchStopped,
  };
  const summary = offline
    ? t.researchLost
    : journal.active
      ? number(journal.active) +
        " " +
        (journal.active === 1 ? t.researchSingle : t.researchMany)
      : phase;
  const formatDay = (v: string) =>
    new Intl.DateTimeFormat(lang, {
      dateStyle: "medium",
      timeZone: "UTC",
    }).format(new Date(v));
  const issue = (code: string) =>
    code === "interrupted" ? t.researchStopped : message(t, code);
  return (
    <div className="research" data-run={journal.id}>
      <button
        className="researchLine"
        type="button"
        aria-expanded={expanded}
        aria-controls={"run-" + journal.id}
        onClick={() => toggle(!expanded)}
      >
        <ChevronRight size={16} aria-hidden="true" />
        <span>
          Deep Think · <span role="status">{summary}</span>
        </span>
      </button>
      <div className="researchLog" id={"run-" + journal.id} hidden={!expanded}>
        <div className="row">
          <strong>{t.researchPlan}</strong>
          {journal.passes > 0 && (
            <small>
              {t.researchPass} {number(journal.passes)}
            </small>
          )}
          {ongoing(journal.phase) && (
            <button type="button" onClick={cancel}>
              {t.researchStop}
            </button>
          )}
        </div>
        {journal.assumption && (
          <p>
            {t.researchAssumption} · {journal.assumption}
          </p>
        )}
        {journal.actions?.map(({ mission, attempts, covered }, i) => (
          <section key={i}>
            <strong>
              {t.researchAgent} {number(i + 1)} · {mission.question}
            </strong>
            <div>
              {mission.priority === "essential"
                ? t.researchEssential
                : t.researchSecondary}
              {mission.depends_on.length > 0 &&
                " · " +
                  t.researchAfter +
                  " " +
                  mission.depends_on.map(number).join(", ")}
              {" · "}
              {covered ? t.researchCovered : t.researchOpen}
            </div>
            <div>
              {mission.sources} · {t.researchExpected} · {mission.expected}
            </div>
            {attempts?.map((attempt, j) => (
              <div className="attempt" key={j}>
                <div>
                  {t.researchTry} {number(j + 1)} · {state[attempt.state]} ·{" "}
                  {attempt.query}
                </div>
                {attempt.error && <p>{issue(attempt.error)}</p>}
                {attempt.sources?.map((s, k) =>
                  s.public ? (
                    <div key={k}>
                      <a
                        href={s.public.url}
                        target="_blank"
                        rel="noopener noreferrer"
                      >
                        {s.title} <ExternalLink size={13} />
                      </a>
                      {" · "}
                      {t.researchChecked} {formatDay(s.public.checked)} ·{" "}
                      {s.public.modified
                        ? t.researchModified +
                          " " +
                          formatDay(s.public.modified)
                        : t.researchUndated}{" "}
                      · {s.public.edition}
                    </div>
                  ) : (
                    s.passage_id && (
                      <button
                        className="researchSource"
                        type="button"
                        key={s.passage_id}
                        onClick={() => s.passage_id && open(s.passage_id)}
                      >
                        {s.title} · v{number(s.version ?? 1)}
                        {s.page ? " · " + t.page + " " + number(s.page) : ""}
                        {s.section ? " · " + s.section : ""}
                        {!s.section && !s.page && s.position
                          ? " · #" + number(s.position)
                          : ""}
                      </button>
                    )
                  ),
                )}
              </div>
            ))}
          </section>
        ))}
        {!!journal.conflicts?.length && <p>{t.researchConflict}</p>}
        {journal.issues?.map((code) => (
          <p key={code}>{issue(code)}</p>
        ))}
      </div>
    </div>
  );
}
