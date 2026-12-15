import type { Editor } from "@tiptap/core";
import type { EditorState } from "@tiptap/pm/state";
import { api, read, Failure, type useRequestKey } from "./client";
import { checksum } from "./import-files";
import { editorForm } from "./editor-form";

export type PastedImage = { file: File; state: EditorState };
export type ImageTarget = () => Promise<{
  path: { org_id: string; draft_id: string };
  revision: number;
}>;

function checkPosition(editor: Editor, state: EditorState) {
  if (
    editor.isDestroyed ||
    editor.state.doc !== state.doc ||
    !editor.state.selection.eq(state.selection)
  )
    throw new Failure("articlePasteMoved");
}
export function imageFormat(file: File) {
  const type = file.type.toLowerCase();
  const format = type
    ? type.startsWith("image/")
      ? type.slice(6)
      : undefined
    : file.name.split(".").pop()?.toLowerCase();
  if (
    file.size &&
    file.size <= 2097152 &&
    (format === "png" ||
      format === "webp" ||
      format === "jpeg" ||
      format === "jpg")
  )
    return format;
}

export async function insertImage(
  editor: Editor,
  target: ImageTarget,
  data: FormData,
  recover: ReturnType<typeof useRequestKey>,
  pasted?: PastedImage,
) {
  const state = pasted?.state ?? editor.state;
  const file = pasted?.file ?? data.get("image");
  const alt = String(data.get("alt") ?? "").trim();
  if (
    !(file instanceof File) ||
    !alt ||
    /[\[\]<>\\\p{Cc}\u2028-\u202e\u2066-\u2069]|data\s*:\s*image/iu.test(alt)
  )
    throw new Failure("articleImageInvalid");
  const format = imageFormat(file);
  if (!format || state.selection.$from.parent.type.spec.code)
    throw new Failure("articleImageInvalid");
  checkPosition(editor, state);
  const { path, revision } = await target();
  const sha256 = await checksum(await file.arrayBuffer());
  checkPosition(editor, state);
  const result = await recover(
    "image",
    { path, revision, format, alt, sha256 },
    (header) =>
      read(
        api.POST(
          "/api/v1/organizations/{org_id}/article-drafts/{draft_id}/images",
          {
            params: { path, header },
            body: { format, content: file, sha256, revision, alternative: alt },
            bodySerializer: editorForm,
          },
        ),
      ),
  );
  checkPosition(editor, state);
  const src = "media/" + result.sha256;
  if (
    result.markdown !== "![" + alt + "](" + src + ")" ||
    !editor.commands.setImage({ src, alt })
  )
    throw new Failure("articleImageInvalid");
}
