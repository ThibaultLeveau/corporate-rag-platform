import { useRef, useState, type ReactNode } from "react";
import { Download, FileText } from "lucide-react";
import { api, read, useWork, Failure, type Model, type Org } from "./client";
import { checksum, maximumSize } from "./import-files";
import { editorForm, useEditorLimit } from "./editor-form";
import { Actions, Feedback, Form, Loading, Modal, type Close } from "./shared";
import { useText } from "./i18n";

export function MarkdownImport({
  org,
  destination,
  address,
  open,
  close,
}: {
  org: Org;
  destination: Pick<
    Model["MarkdownUpload"],
    "team_id" | "branch_id" | "folder_id"
  >;
  address: ReactNode;
  open: (draft: Model["ArticleDraft"]) => void;
  close: Close;
}) {
  const { t, number } = useText();
  const [file, select] = useState<File>();
  const limit = useEditorLimit(org.id, 8, file);
  const [title, rename] = useState("");
  const key = useRef<string | undefined>(undefined);
  const work = useWork();
  function reset() {
    key.current = undefined;
    work.clear();
  }
  function choose(next?: File) {
    reset();
    select(next);
    rename(
      Array.from(next?.name.replace(/\.(md|markdown)$/i, "").trim() ?? "")
        .slice(0, 96)
        .join(""),
    );
    if (
      next &&
      (!/\.(md|markdown)$/i.test(next.name) ||
        !next.size ||
        next.size > maximumSize)
    ) {
      work.report(new Failure("markdownInvalid"));
      select(undefined);
    }
  }
  async function submit() {
    if (!file || !limit.allowed || !title.trim()) return;
    key.current ??= crypto.randomUUID();
    const sha256 = await checksum(await file.arrayBuffer());
    const result = await read(
      api.POST("/api/v1/organizations/{org_id}/article-drafts/markdown", {
        params: {
          path: { org_id: org.id },
          header: { "Idempotency-Key": key.current },
        },
        body: {
          ...destination,
          title: title.trim(),
          format: "md",
          content: file,
          sha256,
        },
        bodySerializer: editorForm,
      }),
    );
    open(result);
  }
  return (
    <Modal title={t.markdownImport} close={close} busy={work.busy}>
      {limit.error && <Loading state={limit} />}
      <Form submit={() => void work.run(submit)}>
        <p className="draftAddress">{address}</p>
        <label>
          <span className="articlePick">
            <FileText size={17} />
            <span>{file?.name ?? t.markdownFile}</span>
            <input
              type="file"
              accept=".md,.markdown,text/markdown"
              aria-label={t.markdownFile}
              aria-describedby="markdown-help"
              required
              disabled={work.busy}
              onChange={(event) => choose(event.target.files?.[0])}
            />
          </span>
          <small id="markdown-help">
            {limit.value
              ? t.markdownHelp.replace("{size}", number(limit.value))
              : !limit.error && t.loading}
          </small>
        </label>
        <label>
          {t.draftTitle}
          <input
            type="text"
            maxLength={96}
            required
            disabled={work.busy}
            value={title}
            onChange={(event) => {
              reset();
              rename(event.target.value);
            }}
          />
        </label>
        {limit.oversized && (
          <p className="error" role="alert">
            {t.file_limit}
          </p>
        )}
        <Feedback work={work} />
        <Actions
          close={close}
          busy={work.busy}
          disabled={!limit.allowed || !title.trim()}
        >
          {t.markdownStart}
        </Actions>
      </Form>
    </Modal>
  );
}

export function MarkdownExport({
  org,
  draft,
  disabled,
}: {
  org: Org;
  draft: Model["ArticleDraft"];
  disabled: boolean;
}) {
  const { t } = useText();
  const work = useWork();
  const button = useRef<HTMLButtonElement>(null);
  async function download() {
    const blob = await read(
      api.GET(
        "/api/v1/organizations/{org_id}/article-drafts/{draft_id}/markdown",
        {
          params: {
            path: { org_id: org.id, draft_id: draft.id },
            query: { revision: draft.revision },
          },
          parseAs: "blob",
        },
      ),
    );
    if (!button.current) return;
    if (!blob.type.startsWith("text/markdown"))
      throw new Failure("unavailable");
    const link = document.createElement("a");
    link.download = draft.title + ".md";
    link.href = URL.createObjectURL(blob);
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }
  return (
    <>
      <button
        className="markdownAction"
        type="button"
        ref={button}
        disabled={disabled || work.busy}
        onClick={() => void work.run(download)}
      >
        <Download />
        {t.markdownExport}
      </button>
      <Feedback work={work} />
    </>
  );
}
