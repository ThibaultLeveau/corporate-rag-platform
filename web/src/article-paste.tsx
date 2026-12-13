import { useState, type ReactNode } from "react";
import type { Editor } from "@tiptap/core";
import type { EditorState } from "@tiptap/pm/state";
import { api, read, useLoad, Failure, reason } from "./client";
import { useText, message } from "./i18n";
import { Modal, Loading, type Close } from "./shared";
import { safeMarkdown } from "./article-content";

export type Paste = {
  state: EditorState;
  html: string;
  plain: string;
};

export function PasteReview({
  orgId,
  editor,
  paste,
  close,
  preview,
}: {
  orgId: string;
  editor: Editor;
  paste: Paste;
  close: Close;
  preview: (source: string) => ReactNode;
}) {
  const { t } = useText();
  const [error, warn] = useState("");
  const [plain, asText] = useState(false);
  const converted = useLoad(async () => {
    if (paste.html.length > 120000) throw new Failure("articleLong");
    return read(
      api.POST("/api/v1/organizations/{org_id}/article-paste", {
        params: { path: { org_id: orgId } },
        body: { html: paste.html },
      }),
    );
  }, orgId);
  const markdown = converted.value?.markdown;
  const source = plain ? paste.plain : markdown;
  const tooLong = !!source && Array.from(source).length > 120000;
  function insert() {
    if (!source || tooLong) return;
    if (
      editor.isDestroyed ||
      editor.state.doc !== paste.state.doc ||
      !editor.state.selection.eq(paste.state.selection)
    ) {
      warn("articlePasteMoved");
      return;
    }
    try {
      const inserted = plain
        ? editor.view.pasteText(source)
        : editor.commands.insertContent(safeMarkdown(source), {
            contentType: "markdown",
          });
      if (!inserted) throw new Failure("unsafe_article");
      close();
    } catch (e) {
      warn(reason(e));
    }
  }
  return (
    <Modal title={t.articlePaste} close={close}>
      <section className="pasteReview">
        <div
          className="articleModes"
          role="group"
          aria-label={t.articlePasteMode}
        >
          <button
            type="button"
            aria-pressed={!plain}
            onClick={() => {
              asText(false);
              warn("");
            }}
          >
            {t.articlePasteRich}
          </button>
          <button
            type="button"
            aria-pressed={plain}
            disabled={!paste.plain}
            onClick={() => {
              asText(true);
              warn("");
            }}
          >
            {t.articlePastePlain}
          </button>
        </div>
        {!plain && converted.value?.filtered && (
          <small role="status">{t.articlePasteRemoved}</small>
        )}
        {tooLong ? (
          <p role="alert" className="error">
            {t.articleLong}
          </p>
        ) : plain ? (
          <pre>{paste.plain}</pre>
        ) : markdown ? (
          preview(markdown)
        ) : (
          <Loading state={converted} />
        )}
        {error && (
          <p role="alert" className="error">
            {message(t, error)}
          </p>
        )}
        <div className="actions">
          <button type="button" onClick={close}>
            {t.cancel}
          </button>
          <button
            className="primary"
            type="button"
            disabled={!source || tooLong}
            onClick={insert}
          >
            {t.articleInsert}
          </button>
        </div>
      </section>
    </Modal>
  );
}
