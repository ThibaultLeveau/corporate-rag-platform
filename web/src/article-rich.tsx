import { useEffect, useRef, useState } from "react";
import { Editor } from "@tiptap/core";
import { StarterKit } from "@tiptap/starter-kit";
import { TableKit } from "@tiptap/extension-table";
import { Image } from "@tiptap/extension-image";
import { Markdown } from "@tiptap/markdown";
import { PasteReview, type Paste } from "./article-paste";
import {
  Bold,
  CodeXml,
  TextQuote,
  Italic,
  Heading2,
  Heading3,
  List,
  ListOrdered,
  Table2,
  Link2,
  Unlink,
  ImagePlus,
  Undo2,
  Redo2,
  Columns3,
  Rows3,
  Trash2,
  BetweenHorizontalStart,
  BetweenVerticalStart,
  type LucideIcon,
} from "lucide-react";
import { useText } from "./i18n";
import { ArticleContents, type Layout } from "./article-contents";
import { Actions, Modal, Feedback } from "./shared";
import { api, read, useWork, Failure, type Model } from "./client";
import { ArticleTarget } from "./article-target";
import { payload } from "./import-files";
import { safeHref, mediaURL, safeMarkdown } from "./article-content";

type Props = {
  orgId: string;
  source: string;
  layout?: Layout;
  citation?: Model["Passage"];
  focusStart?: boolean;
  media: string;
  change?: (text: string) => void;
  draft?: { org_id: string; draft_id: string };
};

export default function RichArticle({
  orgId,
  source,
  layout,
  citation,
  media,
  change,
  draft,
  focusStart,
}: Props) {
  const root = useRef<HTMLDivElement>(null);
  const props = useRef({ source, change, media });
  props.current = { source, change, media };
  const { t } = useText();
  const [editor, set] = useState<Editor>();
  const [, refresh] = useState(0);
  const [failed, fail] = useState(false);
  const [paste, setPaste] = useState<Paste>();
  const [limit, tooLong] = useState(false);
  const editable = !!change;
  useEffect(() => {
    if (!root.current) return;
    const element = root.current;
    try {
      const engine = new Editor({
        element,
        editable,
        autofocus: focusStart ? "start" : false,
        injectCSS: false,
        content: safeMarkdown(props.current.source),
        contentType: "markdown",
        extensions: [
          StarterKit.configure({
            underline: false,
            link: {
              openOnClick: false,
              autolink: false,
              linkOnPaste: false,
              isAllowedUri: safeHref,
              HTMLAttributes: {
                rel: "noopener noreferrer nofollow",
                target: "_blank",
              },
            },
          }),
          TableKit.configure({ table: { renderWrapper: true } }),
          Image.extend({
            draggable: false,
            addInputRules: () => [],
            renderHTML({ HTMLAttributes }) {
              const base = props.current.media;
              const url = base && mediaURL(base, HTMLAttributes.src);
              const alt =
                typeof HTMLAttributes.alt === "string"
                  ? HTMLAttributes.alt
                  : "";
              return url
                ? ["img", { src: url, alt, loading: "lazy" }]
                : ["span", { class: "error" }, t.unsafe_article];
            },
          }).configure({ inline: true }),
          Markdown,
        ],
        editorProps: {
          attributes: editable
            ? {
                role: "textbox",
                "aria-label": t.draftBody,
                "aria-multiline": "true",
              }
            : { role: "article", "aria-label": t.article },
          handleDOMEvents: {
            paste(view, event) {
              event.preventDefault();
              if (!editable) return true;
              const html = event.clipboardData?.getData("text/html") ?? "";
              const plain = event.clipboardData?.getData("text/plain") ?? "";
              tooLong(false);
              if (html && !view.state.selection.$from.parent.type.spec.code) {
                setPaste({ state: view.state, html, plain });
              } else if (plain) {
                if (plain.length > 240000 || Array.from(plain).length > 120000)
                  tooLong(true);
                else view.pasteText(plain, event);
              }
              return true;
            },
            drop: (_, event) => {
              event.preventDefault();
              return true;
            },
          },
          handleDrop: () => true,
          transformPastedHTML: () => "",
        },
        onUpdate({ editor }) {
          tooLong(false);
          props.current.change?.(editor.getMarkdown());
        },
        onTransaction: () => refresh((n) => n + 1),
      });
      set(engine);
      return () => engine.destroy();
    } catch {
      element.replaceChildren();
      fail(true);
    }
  }, [editable, focusStart, t]);
  if (failed)
    return (
      <p className="error" role="alert">
        {t.unsafe_article}
      </p>
    );
  return (
    <div className="articleSurface">
      {editor && !editable && citation?.origin?.article_block_id && (
        <ArticleTarget
          editor={editor}
          markdown={source}
          layout={layout}
          source={citation}
        />
      )}
      {editor && !editable && (
        <ArticleContents editor={editor} layout={layout} />
      )}
      {editor && editable && <Tools editor={editor} draft={draft} />}
      {limit && (
        <p role="alert" className="error">
          {t.articleLong}
        </p>
      )}
      <div className="articleProse" ref={root} />
      {editor && editable && paste && (
        <PasteReview
          orgId={orgId}
          editor={editor}
          paste={paste}
          close={() => {
            setPaste(undefined);
            editor.commands.focus();
          }}
          preview={(markdown) => (
            <RichArticle orgId={orgId} source={markdown} media="" />
          )}
        />
      )}
    </div>
  );
}

function Tools({
  editor: e,
  draft,
}: {
  editor: Editor;
  draft: Props["draft"];
}) {
  const { t } = useText();
  const [fileName, chooseFile] = useState("");
  const [tool, show] = useState<"image" | "link">();
  const work = useWork();
  const close = () => {
    show(undefined);
    chooseFile("");
    work.clear();
    e.commands.focus();
  };
  const activeLink = e.getAttributes("link").href;
  function command(
    Icon: LucideIcon,
    label: string,
    action: () => void,
    mark?: boolean,
    disabled = false,
  ) {
    return (
      <button
        type="button"
        aria-label={label}
        title={label}
        onMouseDown={(ev) => ev.preventDefault()}
        aria-pressed={mark}
        onClick={action}
        disabled={disabled}
      >
        <Icon />
      </button>
    );
  }
  const table = e.isActive("table");
  return (
    <>
      <div className="articleTools" role="group" aria-label={t.articleTools}>
        {command(
          Undo2,
          t.articleUndo,
          () => e.chain().focus().undo().run(),
          undefined,
          !e.can().undo(),
        )}
        {command(
          Redo2,
          t.articleRedo,
          () => e.chain().focus().redo().run(),
          undefined,
          !e.can().redo(),
        )}
        <i />
        {command(
          Heading2,
          t.articleHeading,
          () => e.chain().focus().toggleHeading({ level: 2 }).run(),
          e.isActive("heading", { level: 2 }),
        )}
        {command(
          Heading3,
          t.articleSubheading,
          () => e.chain().focus().toggleHeading({ level: 3 }).run(),
          e.isActive("heading", { level: 3 }),
        )}
        {command(
          Bold,
          t.articleBold,
          () => e.chain().focus().toggleBold().run(),
          e.isActive("bold"),
        )}
        {command(
          Italic,
          t.articleItalic,
          () => e.chain().focus().toggleItalic().run(),
          e.isActive("italic"),
        )}
        {command(
          List,
          t.articleList,
          () => e.chain().focus().toggleBulletList().run(),
          e.isActive("bulletList"),
        )}
        {command(
          ListOrdered,
          t.articleNumbered,
          () => e.chain().focus().toggleOrderedList().run(),
          e.isActive("orderedList"),
        )}
        <i />
        {command(
          TextQuote,
          t.articleCallout,
          () => e.chain().focus().toggleBlockquote().run(),
          e.isActive("blockquote"),
          !e.can().toggleBlockquote(),
        )}
        {command(
          CodeXml,
          t.articleCodeBlock,
          () => e.chain().focus().toggleCodeBlock().run(),
          e.isActive("codeBlock"),
          !e.can().toggleCodeBlock(),
        )}
        {command(Link2, t.articleLink, () => show("link"), e.isActive("link"))}
        {e.isActive("link") &&
          command(Unlink, t.articleRemoveLink, () =>
            e.chain().focus().extendMarkRange("link").unsetLink().run(),
          )}
        {draft && command(ImagePlus, t.articlePicture, () => show("image"))}
        {command(
          Table2,
          t.articleTable,
          () =>
            e
              .chain()
              .focus()
              .insertTable({ rows: 3, cols: 2, withHeaderRow: true })
              .run(),
          table,
          table,
        )}
        {table && (
          <>
            <i />
            {command(BetweenHorizontalStart, t.articleAddRow, () =>
              e.chain().focus().addRowAfter().run(),
            )}
            {command(BetweenVerticalStart, t.articleAddCol, () =>
              e.chain().focus().addColumnAfter().run(),
            )}
            {command(Rows3, t.articleRemoveRow, () =>
              e.chain().focus().deleteRow().run(),
            )}
            {command(Columns3, t.articleRemoveCol, () =>
              e.chain().focus().deleteColumn().run(),
            )}
            {command(Trash2, t.articleRemoveTable, () =>
              e.chain().focus().deleteTable().run(),
            )}
          </>
        )}
      </div>
      {tool && (
        <Modal
          close={close}
          title={tool === "image" ? t.articlePicture : t.articleLink}
          busy={work.busy}
        >
          <form
            onSubmit={(event) => {
              event.preventDefault();
              const data = new FormData(event.currentTarget);
              void work.run(async () => {
                if (tool === "link") {
                  const href = String(data.get("link")).trim();
                  if (!safeHref(href)) throw new Failure("articleLinkInvalid");
                  if (e.state.selection.empty && !e.isActive("link")) {
                    e.chain()
                      .focus()
                      .insertContent({
                        type: "text",
                        text: href,
                        marks: [{ type: "link", attrs: { href } }],
                      })
                      .run();
                  } else {
                    e.chain()
                      .focus()
                      .extendMarkRange("link")
                      .setLink({ href })
                      .run();
                  }
                } else {
                  if (!draft) throw new Failure("not_found");
                  const file = data.get("image"),
                    alt = String(data.get("alt")).trim();
                  const format =
                    file instanceof File
                      ? file.name.split(".").pop()?.toLowerCase()
                      : undefined;
                  if (
                    !(file instanceof File) ||
                    file.size > 2097152 ||
                    !alt ||
                    /[\[\]\\]/.test(alt) ||
                    !(
                      format === "jpg" ||
                      format === "jpeg" ||
                      format === "png" ||
                      format === "webp"
                    )
                  )
                    throw new Failure("articleImageInvalid");
                  const result = await read(
                    api.POST(
                      "/api/v1/organizations/{org_id}/article-drafts/{draft_id}/images",
                      {
                        params: { path: draft },
                        body: { format, ...(await payload(file)) },
                      },
                    ),
                  );
                  e.chain()
                    .focus()
                    .setImage({ src: "media/" + result.sha256, alt })
                    .run();
                }
                close();
              });
            }}
          >
            {tool === "link" ? (
              <label>
                {t.articleUrl}
                <input
                  type="url"
                  name="link"
                  defaultValue={
                    typeof activeLink === "string" ? activeLink : ""
                  }
                  maxLength={2048}
                  required
                />
              </label>
            ) : (
              <>
                <label>
                  <span className="articlePick">
                    <ImagePlus size={16} /> {fileName || t.articlePicture}
                    <input
                      type="file"
                      onChange={(event) =>
                        chooseFile(event.target.files?.[0]?.name ?? "")
                      }
                      name="image"
                      aria-label={t.articlePicture}
                      aria-describedby="article-image-limit"
                      required
                      accept=".png,.jpeg,.jpg,.webp"
                    />
                  </span>
                  <small id="article-image-limit">{t.articleImageHelp}</small>
                </label>
                <label>
                  {t.articleAlt}
                  <input
                    type="text"
                    name="alt"
                    aria-label={t.articleAlt}
                    aria-describedby="article-alt-help"
                    required
                    maxLength={160}
                  />
                  <small id="article-alt-help">{t.articleAltHelp}</small>
                </label>
              </>
            )}
            <Feedback work={work} />
            <Actions busy={work.busy} close={close}>
              {t.articleInsert}
            </Actions>
          </form>
        </Modal>
      )}
    </>
  );
}
