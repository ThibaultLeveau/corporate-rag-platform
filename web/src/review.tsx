import { versionDetails } from "./client";
import { ComparePages, SelectPages } from "./recognition";
import { CoverageNotice } from "./coverage";
import { useRef, useState } from "react";
import { ValueAlerts, ValueLinks } from "./value-alerts";
import {
  Check,
  ChevronLeft,
  ChevronRight,
  ScanText,
  FileText,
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
import { Feedback, Loading, Modal, Confirm, type Close } from "./shared";
import { useText } from "./i18n";
import { useRefresh } from "./knowledge";
import {
  wordParts,
  CellEvidence,
  FieldEvidence,
  RegionImage,
  sourceRegion,
  MessageSource,
  sourceLabel,
} from "./formats";
import { CorrectionHistory, reasons, type Reason } from "./corrections";
import "./review.css";

const endpoint = "/api/v1/organizations/{org_id}/capture";
const reviews =
  "/api/v1/organizations/{org_id}/documents/{document_id}/versions/{version}/review";
type Policy = Model["CaptureSettings"];
const locales = ["fr", "en", "fr+en"] as const;
const modes = ["uncertain", "scans", "all"] as const;

export function CapturePolicy({ org }: { org: Org }) {
  const { t } = useText();
  const state = useLoad(
    () => read(api.GET(endpoint, { params: params(org.id) })),
    org.id,
  );
  const work = useWork();
  const [draft, edit] = useState<Policy>();
  const policy = draft ?? state.value;
  if (!policy) return <Loading state={state} />;
  function change(update: Partial<Policy>) {
    if (policy) {
      const updated = { ...policy, ...update };
      if (!updated.enabled && (!updated.page_limit || updated.page_limit > 100))
        updated.page_limit = state.value?.page_limit ?? 30;
      if (
        (!updated.enabled || updated.validation !== "uncertain") &&
        (!updated.threshold || updated.threshold > 100)
      )
        updated.threshold = state.value?.threshold ?? 80;
      edit(updated);
    }
    work.clear();
  }
  return (
    <section className="box padded capturePolicy">
      <h2>
        <ScanText />
        {t.captureTitle}
      </h2>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void work.run(async () => {
            state.setValue(
              await read(
                api.PUT(endpoint, { params: params(org.id), body: policy }),
              ),
            );
            edit(undefined);
            work.setNotice("captureSaved");
          });
        }}
      >
        <p>{t.captureHelp}</p>
        <label className="check">
          <input
            type="checkbox"
            checked={policy.enabled}
            onChange={(e) => change({ enabled: e.target.checked })}
          />
          {t.captureEnable}
        </label>
        {policy.enabled && (
          <div className="two">
            <label>
              {t.captureLanguage}
              <select
                value={policy.automatic_language ? "auto" : policy.languages}
                onChange={(e) => {
                  if (e.target.value === "auto") {
                    change({ languages: "fr+en", automatic_language: true });
                    return;
                  }
                  const languages = locales.find(
                    (value) => value === e.target.value,
                  );
                  if (languages)
                    change({ languages, automatic_language: false });
                }}
              >
                <option value="auto">{t.automaticLanguage}</option>
                <option value="fr">Français</option>
                <option value="en">English</option>
                <option value="fr+en">Français + English</option>
              </select>
            </label>
            <label>
              {t.captureLimit}
              <input
                type="number"
                min={1}
                max={100}
                required
                value={policy.page_limit || ""}
                onChange={(e) => change({ page_limit: Number(e.target.value) })}
              />
            </label>
          </div>
        )}
        {policy.enabled && policy.automatic_language && (
          <p className="monitorHint">{t.automaticRule}</p>
        )}
        <div className="two">
          <label>
            {t.captureValidation}
            <select
              value={policy.validation}
              onChange={(e) => {
                const validation = modes.find(
                  (value) => value === e.target.value,
                );
                if (validation) change({ validation });
              }}
            >
              <option value="uncertain">{t.captureLow}</option>
              <option value="scans">{t.captureScans}</option>
              <option value="all">{t.captureAll}</option>
            </select>
          </label>
          {policy.validation === "uncertain" && policy.enabled && (
            <label>
              {t.captureThreshold}
              <input
                type="number"
                min={1}
                max={100}
                required
                value={policy.threshold || ""}
                onChange={(e) => change({ threshold: Number(e.target.value) })}
              />
            </label>
          )}
        </div>
        <div className="row split">
          <Feedback work={work} />
          <button
            className="end"
            disabled={
              work.busy ||
              !draft ||
              policy.page_limit < 1 ||
              policy.threshold < 1
            }
          >
            {t.captureSave}
          </button>
        </div>
      </form>
    </section>
  );
}

type Decision = {
  action: "approve" | "reject";
  revision: number;
  excluded_pages?: number[];
};
type Edit = { text: string; revision: number; reason?: Reason };
const reasonOptions = ["number", "reference", "wording", "spacing"] as const;
export function Review({
  doc,
  org,
  close,
  finish,
  queued,
}: {
  queued: Close;
  doc: Model["Document"];
  org: Org;
  close: Close;
  finish: (approved: boolean) => void;
}) {
  const copy = useText();
  const { t, number } = copy;
  const parts = wordParts(versionDetails(doc.latest).format);
  const rereadLabel = parts ? t.readPictures : t.readAgain;
  const work = useWork();
  const [position, choose] = useState(1);
  const field = useRef<HTMLTextAreaElement>(null);
  const [draft, edit] = useState<Edit>();
  const [original, showOriginal] = useState(false);
  const [decision, decide] = useState<Decision>();
  const submitReview = useRequestKey();
  const [reread, openReread] = useState<number>();
  const [discard, askDiscard] = useState(false);
  const path = {
    org_id: org.id,
    document_id: doc.id,
    version: doc.latest.number,
  };
  const state = useLoad(
    () =>
      read(
        api.GET(reviews, {
          params: { path, query: { offset: position - 1, limit: 1 } },
        }),
      ),
    [doc.id, doc.latest.number, position].join("-"),
  );
  useRefresh(state.reload);
  const result = state.value;
  const passage = result?.items[0]?.chunk;
  const priority = result?.priorities.find(
    (item) => item.position === position,
  );
  const region = sourceRegion(passage?.location);
  const scanned = region?.confidence != null;
  const origin =
    passage &&
    sourceLabel(
      {
        location: passage.location,
        page: passage.page ?? null,
        section: passage.section ?? null,
      },
      copy,
    );
  const dirty = draft !== undefined && draft.text !== passage?.body;
  const conflict = draft && result?.revision !== draft.revision;
  const locked = work.busy || dirty || !!conflict;
  const comparing = !!result?.recognition_id;
  function select(index: number) {
    work.clear();
    edit(undefined);
    showOriginal(false);
    choose(index);
  }
  async function save() {
    if (!draft?.reason) return;
    const body: Model["ReviewAction"] = {
      action: "correct",
      revision: draft.revision,
      position,
      body: draft.text,
      reason: draft.reason,
    };
    await submitReview("correction", { path, body }, (header) =>
      read(api.POST(reviews, { params: { path, header }, body })),
    );
    edit(undefined);
    state.reload();
    work.setNotice("reviewSaved");
  }
  if (discard)
    return (
      <Confirm
        title={t.reviewDiscard}
        label={t.reviewDiscard}
        description={doc.title}
        close={() => askDiscard(false)}
        submit={async () => close()}
      />
    );
  if (decision) {
    const approve = decision.action === "approve";
    const partial = !!decision.excluded_pages?.length;
    return (
      <Confirm
        title={
          partial
            ? t.partialApproval
            : approve
              ? t.reviewQuestion
              : t.reviewRejectQuestion
        }
        acknowledgement={partial ? t.partialConsent : undefined}
        danger={!approve}
        close={() => decide(undefined)}
        label={
          partial ? t.partialSubmit : approve ? t.reviewApprove : t.reviewReject
        }
        description={
          <>
            <strong>
              {doc.title} · v{number(doc.latest.number)}
            </strong>
            <br />
            {partial ? (
              <CoverageNotice parts={parts} pages={decision.excluded_pages} />
            ) : approve ? (
              t.reviewInfo
            ) : (
              t.reviewRejectInfo
            )}
          </>
        }
        submit={async () => {
          await submitReview("decision", { path, decision }, (header) =>
            read(
              api.POST(reviews, { params: { path, header }, body: decision }),
            ),
          );
          finish(approve);
        }}
      />
    );
  }
  return (
    <Modal
      title={t.reviewOpen}
      busy={work.busy}
      close={() => (dirty ? askDiscard(true) : close())}
    >
      <section className="textReview">
        <div className="reviewMeta">
          <div>
            <h3>
              <FileText size={17} />
              {doc.title}
            </h3>
            <small>
              v{number(doc.latest.number)} ·{" "}
              {versionDetails(doc.latest).format.toUpperCase()}
              {doc.published
                ? " · " + t.activeVersion + " v" + number(doc.published)
                : ""}
            </small>
          </div>
          {result?.total !== 0 && (
            <div className="reviewNav">
              <button
                className="icon"
                aria-label={t.previous}
                disabled={locked || position <= 1}
                onClick={() => select(position - 1)}
              >
                <ChevronLeft />
              </button>
              <select
                aria-label={t.reviewJump}
                disabled={!result || locked}
                value={position}
                onChange={(e) => select(Number(e.target.value))}
              >
                {Array.from({ length: result?.total ?? 1 }, (_, i) => (
                  <option key={i} value={i + 1}>
                    {t.passage} {number(i + 1)} / {number(result?.total ?? 1)}
                  </option>
                ))}
              </select>
              <button
                className="icon"
                aria-label={t.next}
                disabled={locked || !result || position >= result.total}
                onClick={() => select(position + 1)}
              >
                <ChevronRight />
              </button>
            </div>
          )}
        </div>
        {result && passage && (
          <>
            <CoverageNotice parts={parts} pages={result.excluded_pages} />
            {passage.location?.mail?.skipped?.length ? (
              <MessageSource mail={passage.location.mail} />
            ) : null}
            {result.value_alerts?.length ? (
              <ValueAlerts
                parts={parts}
                alerts={result.value_alerts}
                position={position}
                locked={locked}
                choose={select}
              />
            ) : null}
            {result.priorities.length > 0 && (
              <div className="reviewFocus">
                <div>
                  <strong>
                    {priority
                      ? priority.reason === "hidden"
                        ? t.layerHidden
                        : t.layerIncoherent
                      : t.pageNeedsReview}
                  </strong>
                  <span>{t.layerCheck}</span>
                </div>
                <select
                  aria-label={t.layerJump}
                  value={priority?.position ?? ""}
                  disabled={locked}
                  onChange={(event) => select(Number(event.target.value))}
                >
                  <option value="" disabled>
                    {t.layerJump} ({number(result.priorities.length)})
                  </option>
                  {result.priorities.map((item) => (
                    <option key={item.position} value={item.position}>
                      {parts ? t.logicalPart : t.page} {number(item.page)} ·{" "}
                      {t.passage} {number(item.position)}
                    </option>
                  ))}
                </select>
              </div>
            )}
            {region && (
              <div
                role="group"
                className="reviewSwitch"
                aria-label={t.reviewView}
              >
                <button
                  type="button"
                  aria-pressed={!original}
                  onClick={() => showOriginal(false)}
                >
                  {t.reviewTranscript}
                </button>
                <button
                  type="button"
                  aria-pressed={original}
                  onClick={() => showOriginal(true)}
                >
                  {t.reviewOriginal}
                </button>
              </div>
            )}
            <div
              className={
                "reviewBody" +
                (region ? " hasOriginal" : "") +
                (original ? " showOriginal" : "")
              }
            >
              {region && (
                <div>
                  <div className="reviewLabel">
                    <strong>{t.reviewOriginal}</strong>
                    <span>{origin}</span>
                  </div>
                  <RegionImage
                    key={position}
                    region={region}
                    adjustment={region.adjustment}
                    orgId={org.id}
                    doc={doc.id}
                    version={doc.latest.number}
                    position={position}
                  />
                </div>
              )}
              {scanned && region ? (
                <div>
                  <div className="reviewLabel">
                    <strong>
                      {region.corrected ? t.reviewCorrected : t.reviewText}
                    </strong>
                    {region.confidence != null && (
                      <span>
                        {t.reviewScore} · {number(region.confidence)} / 100
                      </span>
                    )}
                  </div>
                  {!dirty &&
                  !conflict &&
                  !comparing &&
                  passage.uncertain_values?.length ? (
                    <ValueLinks
                      values={passage.uncertain_values}
                      body={passage.body}
                      select={(from, to) => {
                        field.current?.focus();
                        field.current?.setSelectionRange(from, to);
                      }}
                    />
                  ) : null}
                  <textarea
                    ref={field}
                    aria-label={t.reviewText}
                    disabled={work.busy || comparing}
                    maxLength={550}
                    value={draft?.text ?? passage.body}
                    onChange={(e) => {
                      work.clear();
                      edit({
                        ...draft,
                        text: e.target.value,
                        revision: draft?.revision ?? result.revision,
                      });
                    }}
                  />
                  {(dirty || conflict) && (
                    <div className="reviewEdit">
                      {draft && (
                        <label className="reviewReason">
                          {t.correctionReason}
                          <select
                            required
                            disabled={work.busy || !!conflict}
                            value={draft.reason ?? ""}
                            onChange={(e) => {
                              const reason = reasonOptions.find(
                                (key) => key === e.target.value,
                              );
                              if (reason) edit({ ...draft, reason });
                            }}
                          >
                            <option value="" disabled>
                              {t.reasonPrompt}
                            </option>
                            {reasonOptions.map((key) => (
                              <option key={key} value={key}>
                                {t[reasons[key]]}
                              </option>
                            ))}
                          </select>
                        </label>
                      )}
                      <button
                        type="button"
                        className="link"
                        disabled={work.busy}
                        onClick={() => {
                          edit(undefined);
                          work.clear();
                          state.reload();
                        }}
                      >
                        {t.reviewDiscard}
                      </button>
                      <button
                        type="button"
                        className="primary"
                        disabled={
                          !draft?.text.trim() ||
                          !draft.reason ||
                          work.busy ||
                          (conflict && work.error !== "deliveryUnknown") ||
                          comparing
                        }
                        onClick={() => work.run(save)}
                      >
                        {t.reviewSave}
                      </button>
                    </div>
                  )}
                  {conflict && !work.error && (
                    <p role="alert" className="error">
                      {t.review_conflict}
                    </p>
                  )}
                </div>
              ) : (
                <div>
                  <div className="reviewLabel">
                    <strong>{t.reviewNative}</strong>
                    <span>{origin ?? passage.section}</span>
                  </div>
                  {region?.field ? (
                    <FieldEvidence value={region.field} />
                  ) : passage.location?.kind === "cell" ? (
                    <CellEvidence value={passage.location} />
                  ) : (
                    <p className="reviewExcerpt">{passage.body}</p>
                  )}
                </div>
              )}
            </div>
          </>
        )}
        {result ? (
          <>
            {result.total === 0 && (
              <p>{parts ? t.emptyPicture : t.emptyScan}</p>
            )}
            <Feedback work={work} />
            {!!result.physical_pages &&
              result.image_pages?.length !== 0 &&
              !dirty &&
              (result.total > 0 || result.recovery || comparing) && (
                <div className="rereadPrompt">
                  {comparing && <span>{t.readPending}</span>}
                  <button
                    disabled={locked}
                    className={
                      comparing || result.total === 0 ? "primary" : "link"
                    }
                    onClick={() => openReread(result.revision)}
                  >
                    <ScanText />
                    {comparing ? t.readCompare : rereadLabel}
                  </button>
                  {reread !== undefined &&
                    (reread !== result.revision ? (
                      <Modal
                        title={rereadLabel}
                        close={() => openReread(undefined)}
                      >
                        <p role="alert">{t.review_conflict}</p>
                      </Modal>
                    ) : result.recognition_id ? (
                      <ComparePages
                        parts={parts}
                        path={path}
                        id={result.recognition_id}
                        empty={result.total === 0}
                        revision={result.revision}
                        title={doc.title}
                        close={() => openReread(undefined)}
                        done={(action) => {
                          openReread(undefined);
                          select(1);
                          state.reload();
                          work.setNotice(
                            action === "apply"
                              ? "readApplied"
                              : result.total === 0
                                ? parts
                                  ? "pictureDropped"
                                  : "readDropped"
                                : "readKept",
                          );
                        }}
                      />
                    ) : (
                      <SelectPages
                        parts={parts}
                        path={path}
                        title={doc.title}
                        review={result}
                        queued={queued}
                        close={() => openReread(undefined)}
                      />
                    ))}
                </div>
              )}
            <div className="reviewDecision">
              {result.has_corrections ? (
                <CorrectionHistory
                  path={path}
                  title={doc.title}
                  disabled={work.busy}
                />
              ) : result.total > 0 ? (
                <p>{t.captureControl}</p>
              ) : null}
              {!comparing && (
                <>
                  <button
                    className="textDanger"
                    disabled={locked}
                    onClick={() =>
                      decide({ action: "reject", revision: result.revision })
                    }
                  >
                    {t.reviewReject}
                  </button>
                  {result.total > 0 && (
                    <button
                      className={dirty ? "" : "primary"}
                      disabled={locked}
                      onClick={() =>
                        decide({
                          action: "approve",
                          revision: result.revision,
                          excluded_pages: result.excluded_pages,
                        })
                      }
                    >
                      <Check />
                      {t.reviewApprove}
                    </button>
                  )}
                </>
              )}
            </div>
          </>
        ) : (
          <Loading state={state} />
        )}
      </section>
    </Modal>
  );
}
