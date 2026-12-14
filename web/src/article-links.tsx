import { useState, useRef, useEffect } from "react";
import { Node, type Editor } from "@tiptap/core";
import { Check, FileText } from "lucide-react";
import { api, read, useLoad, useWork, Failure } from "./client";
import { FileLink, Pager, Passage, useRefresh } from "./knowledge";
import { CoverageNotice } from "./coverage";
import { ArticleLink } from "./articles";
import { useText } from "./i18n";
import {
  Actions,
  Feedback,
  Loading,
  Modal,
  SearchBox,
  type Close,
} from "./shared";

const pattern =
  /^\[↗\]\(internal\/([0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12})\)/;
function markdown(token: string) {
  return "[↗](internal/" + token + ")";
}

// Keep the target opaque in the document and in undo history. Opening the
// reference is the only way to load the reader's authorized copy.
export function referenceNode(label: string, editable: boolean) {
  return Node.create({
    name: "articleReference",
    group: "inline",
    inline: true,
    atom: true,
    draggable: false,
    addAttributes() {
      return { reference: { default: null, rendered: false } };
    },
    markdownTokenizer: {
      name: "articleReference",
      level: "inline",
      start: "[↗](internal/",
      tokenize(source) {
        const match = pattern.exec(source);
        if (!match) return;
        return { type: "articleReference", raw: match[0], text: match[1] };
      },
    },
    parseMarkdown(token) {
      return { type: "articleReference", attrs: { reference: token.text } };
    },
    renderMarkdown(node) {
      const id = node.attrs?.reference;
      return typeof id === "string" ? markdown(id) : "";
    },
    renderHTML({ node }) {
      return editable
        ? [
            "span",
            { class: "documentReference", contenteditable: "false" },
            "↗ " + label,
          ]
        : [
            "button",
            {
              type: "button",
              class: "documentReference",
              "data-reference": node.attrs.reference,
              "aria-label": label,
            },
            "↗ " + label,
          ];
    },
  });
}

const pageSize = 5;
export function ReferencePicker({
  orgId,
  editor,
  close,
  work,
}: {
  orgId: string;
  editor: Editor;
  close: Close;
  work: ReturnType<typeof useWork>;
}) {
  const { t, number } = useText();
  const [query, search] = useState("");
  const [title, filter] = useState("");
  const [page, move] = useState(0);
  const [selected, select] = useState("");
  const state = useRef(editor.state);
  useEffect(() => {
    if (query.trim() === title) return;
    const timer = setTimeout(() => {
      filter(query.trim());
      move(0);
    }, 200);
    return () => clearTimeout(timer);
  }, [query, title]);
  const params = {
    path: { org_id: orgId },
    query: {
      title,
      published_only: true,
      offset: page * pageSize,
      limit: pageSize,
    },
  };
  const list = useLoad(
    () => read(api.GET("/api/v1/organizations/{org_id}/documents", { params })),
    JSON.stringify(params),
  );
  useRefresh(list.reload);
  const matches = title === query.trim() ? list.value : undefined;
  const valid = matches?.items.some((d) => d.id === selected);
  function insert() {
    if (!valid || work.busy) return;
    void work.run(async () => {
      const result = await read(
        api.GET(
          "/api/v1/organizations/{org_id}/documents/{document_id}/article-link",
          { params: { path: { org_id: orgId, document_id: selected } } },
        ),
      );
      if (
        editor.isDestroyed ||
        editor.state.doc !== state.current.doc ||
        !editor.state.selection.eq(state.current.selection)
      )
        throw new Failure("articlePasteMoved");
      if (
        result.markdown !== markdown(result.reference) ||
        !editor.commands.insertContent({
          type: "articleReference",
          attrs: { reference: result.reference },
        })
      )
        throw new Failure("unsafe_article");
      close();
    });
  }
  return (
    <div className="referencePicker">
      <SearchBox
        label={t.searchDocs}
        maxLength={96}
        value={query}
        change={(value) => {
          search(value);
          select("");
          work.clear();
        }}
      />
      <p>{t.referenceRights}</p>
      {matches ? (
        <>
          {!matches.items.length && <p role="status">{t.noMatch}</p>}
          <div className="referenceOptions">
            {matches.items.map((doc) => (
              <button
                type="button"
                disabled={work.busy}
                key={doc.id}
                aria-pressed={selected === doc.id}
                onClick={() => {
                  select(doc.id);
                  work.clear();
                }}
              >
                <FileText />
                <span>
                  {doc.title}
                  <small>
                    {[
                      doc.folder_name,
                      doc.article
                        ? t.article
                        : matches.published_editions?.[
                            doc.id
                          ]?.format.toUpperCase(),
                      doc.published
                        ? t.version + " " + number(doc.published)
                        : "",
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </small>
                </span>
                {selected === doc.id && <Check />}
              </button>
            ))}
          </div>
          <Pager
            page={page}
            more={(page + 1) * pageSize < matches.total}
            move={(n) => {
              select("");
              move(n);
              work.clear();
            }}
          />
        </>
      ) : (
        <Loading state={list} />
      )}
      <Feedback work={work} />
      <form
        onSubmit={(event) => {
          event.preventDefault();
          insert();
        }}
      >
        <Actions busy={work.busy} close={close} disabled={!valid}>
          {t.articleInsert}
        </Actions>
      </form>
    </div>
  );
}

export function LinkedDocument({
  orgId,
  reference,
  close,
}: {
  orgId: string;
  reference: string;
  close: Close;
}) {
  const { t, number } = useText();
  const [page, move] = useState(0);
  const params = {
    path: { org_id: orgId, reference },
    query: { offset: page * pageSize, limit: pageSize },
  };
  const result = useLoad(
    () =>
      read(
        api.GET("/api/v1/organizations/{org_id}/article-links/{reference}", {
          params,
        }),
      ),
    JSON.stringify(params),
  );
  useRefresh(result.reload);
  const first = result.value?.items[0];
  return (
    <Modal title={first?.title ?? t.referenceOpen} close={close}>
      <div className="referenceReader">
        {result.value ? (
          <>
            {first && (
              <>
                <div className="row split">
                  <strong>
                    {t.version} {number(first.version)}
                  </strong>
                  <FileLink
                    restricted={first.preview_only}
                    org={{ id: orgId }}
                    id={first.document_id}
                    version={first.version}
                  />
                </div>
                <CoverageNotice
                  parts={first.logical_parts}
                  pages={first.excluded_pages}
                />
                {first.article && (
                  <ArticleLink
                    org={{ id: orgId }}
                    id={first.document_id}
                    version={first.version}
                  />
                )}
              </>
            )}
            {result.value.items.map((value) => (
              <Passage key={value.id} value={value} orgId={orgId} />
            ))}
            <Pager
              page={page}
              move={move}
              more={(page + 1) * pageSize < result.value.total}
            />
          </>
        ) : (
          <Loading state={result} />
        )}
      </div>
    </Modal>
  );
}
