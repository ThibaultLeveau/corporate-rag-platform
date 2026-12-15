import { useEffect, useRef, useState } from "react";
import { Editor } from "@tiptap/core";
import { StarterKit } from "@tiptap/starter-kit";
import { TableKit } from "@tiptap/extension-table";
import { Image } from "@tiptap/extension-image";
import { Markdown } from "@tiptap/markdown";
import { PasteReview, type Paste } from "./article-paste";
import {
  LinkedDocument,
  ReferencePicker,
  referenceNode,
} from "./article-links";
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
import { useEditorLimit } from "./editor-form";
import { Actions, Modal, Feedback, Loading } from "./shared";
import { useWork, useRequestKey, Failure, type Model } from "./client";
import { ArticleTarget } from "./article-target";
import {
  imageFormat,
  insertImage,
  type ImageTarget,
  type PastedImage,
} from "./article-image";
import { safeHref, mediaURL, safeMarkdown } from "./article-content";

type Props = {
  orgId: string;
  source: string;
  layout?: Layout;
  citation?: Model["Passage"];
  focusStart?: boolean;
  media: string;
  change?: (text: string) => void;
  imageTarget?: ImageTarget;
  saving?: boolean;
};

export default function RichArticle({
  orgId,
  source,
  layout,
  citation,
  media,
  change,
  imageTarget,
  saving,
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
  const [reference, openLink] = useState<string>();
  const [picture, receive] = useState<PastedImage>();
  const [imageError, rejectFile] = useState("");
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
          referenceNode(t.referenceOpen, editable),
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
            click(_, event) {
              const button =
                event.target instanceof Element
                  ? event.target.closest("button[data-reference]")
                  : null;
              if (
                !editable &&
                button instanceof HTMLButtonElement &&
                button.dataset.reference
              ) {
                event.preventDefault();
                openLink(button.dataset.reference);
                return true;
              }
              return false;
            },
            paste(view, event) {
              event.preventDefault();
              if (!editable) return true;
              const html = event.clipboardData?.getData("text/html") ?? "";
              const plain = event.clipboardData?.getData("text/plain") ?? "";
              tooLong(false);
              rejectFile("");
              const files = event.clipboardData?.files;
              const code = view.state.selection.$from.parent.type.spec.code;
              // A word processor can include a thumbnail alongside the full text.
              // Never upload that thumbnail instead of reviewing the pasted text.
              if (files?.length && !(html && plain.trim())) {
                const file = files.item(0);
                if (files.length !== 1 || !file) rejectFile(t.paste_image);
                else if (code || !file.type || !imageFormat(file))
                  rejectFile(t.articleImageInvalid);
                else receive({ file, state: view.state });
              } else if (html && !code) {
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
          rejectFile("");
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
      {editor && editable && imageTarget && (
        <Tools
          orgId={orgId}
          editor={editor}
          imageTarget={imageTarget}
          saved={!!media}
          picture={picture}
          saving={saving}
          clear={() => receive(undefined)}
        />
      )}
      {reference && !editable && (
        <LinkedDocument
          orgId={orgId}
          reference={reference}
          close={() => openLink(undefined)}
        />
      )}
      {imageError && (
        <p className="error" role="alert">
          {imageError}
        </p>
      )}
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
  orgId,
  editor: e,
  imageTarget,
  saved,
  picture,
  clear,
  saving,
}: {
  orgId: string;
  editor: Editor;
  imageTarget: ImageTarget;
  saved: boolean;
  picture?: PastedImage;
  clear: () => void;
  saving?: boolean;
}) {
  const { t, fileSize, number } = useText();
  const [description, describe] = useState("");
  const altField = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    if (picture) altField.current?.focus();
  }, [picture]);
  const [selected, chooseFile] = useState<File>();
  const [picked, show] = useState<"image" | "link" | "internal">();
  const tool = picture ? "image" : picked;
  const limit = useEditorLimit(
    orgId,
    2,
    picture?.file ?? selected,
    tool === "image",
  );
  const work = useWork();
  const recover = useRequestKey();
  const close = () => {
    show(undefined);
    chooseFile(undefined);
    clear();
    describe("");
    work.clear();
    // The dialog synchronously restores focus to the paste origin. A queued
    // editor focus would steal it back from the next keyboard action.
    if (!picture) e.commands.focus();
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
        {saved && command(ImagePlus, t.articlePicture, () => show("image"))}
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
          focusSearch={tool === "internal"}
        >
          {tool !== "image" &&
            !e.isActive("link") &&
            !e.isActive("codeBlock") && (
              <div
                className="articleModes referenceTabs"
                role="group"
                aria-label={t.referenceKind}
              >
                {(["link", "internal"] as const).map((mode) => (
                  <button
                    type="button"
                    key={mode}
                    disabled={work.busy}
                    aria-pressed={tool === mode}
                    onClick={() => {
                      work.clear();
                      show(mode);
                    }}
                  >
                    {mode === "link" ? t.referenceWeb : t.referenceInternal}
                  </button>
                ))}
              </div>
            )}
          {tool === "image" && limit.error && <Loading state={limit} />}
          {tool === "internal" ? (
            <ReferencePicker
              orgId={orgId}
              editor={e}
              work={work}
              close={close}
            />
          ) : (
            <form
              onSubmit={(event) => {
                event.preventDefault();
                const data = new FormData(event.currentTarget);
                void work.run(async () => {
                  if (tool === "link") {
                    const href = String(data.get("link")).trim();
                    if (!safeHref(href))
                      throw new Failure("articleLinkInvalid");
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
                    if (!limit.allowed || saving) return;
                    await insertImage(e, imageTarget, data, recover, picture);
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
                  {picture ? (
                    <div className="articlePick pasted">
                      <ImagePlus size={16} />
                      <span>{t.articlePastedImage}</span>
                      <small>
                        {imageFormat(picture.file)?.toUpperCase()} ·{" "}
                        {fileSize(picture.file.size)}
                      </small>
                    </div>
                  ) : (
                    <label>
                      <span className="articlePick">
                        <ImagePlus size={16} />{" "}
                        {selected?.name || t.articlePicture}
                        <input
                          type="file"
                          onChange={(event) =>
                            chooseFile(event.target.files?.[0])
                          }
                          name="image"
                          aria-label={t.articlePicture}
                          aria-describedby="article-image-limit"
                          required
                          accept=".png,.jpeg,.jpg,.webp"
                        />
                      </span>
                    </label>
                  )}
                  <small id="article-image-limit">
                    {limit.value
                      ? t.articleImageHelp.replace(
                          "{size}",
                          number(limit.value),
                        )
                      : !limit.error && t.loading}
                  </small>
                  {limit.oversized && (
                    <p className="error" role="alert">
                      {t.file_limit}
                    </p>
                  )}
                  <label>
                    {t.articleAlt}
                    <textarea
                      className="imageDescription"
                      ref={altField}
                      rows={2}
                      name="alt"
                      value={description}
                      onChange={(event) =>
                        describe(event.target.value.replace(/[\r\n]+/g, " "))
                      }
                      onKeyDown={(event) => {
                        if (
                          event.key === "Enter" &&
                          !event.nativeEvent.isComposing
                        ) {
                          event.preventDefault();
                          event.currentTarget.form?.requestSubmit();
                        }
                      }}
                      aria-label={t.articleAlt}
                      aria-describedby={
                        picture
                          ? "article-image-limit article-alt-help"
                          : "article-alt-help"
                      }
                      required
                      maxLength={160}
                    />
                    <small id="article-alt-help">{t.articleAltHelp}</small>
                  </label>
                </>
              )}
              <Feedback work={work} />
              <Actions
                busy={work.busy}
                close={close}
                disabled={
                  tool === "image" &&
                  (!description.trim() || !limit.allowed || saving)
                }
              >
                {t.articleInsert}
              </Actions>
            </form>
          )}
        </Modal>
      )}
    </>
  );
}
