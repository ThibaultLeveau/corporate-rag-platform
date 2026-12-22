import type { operations } from "./contract";
import type { Messages } from "./i18n";
import type { Operation } from "./guide-reference";

type Name<T> = T extends `${infer S}_api_v1_${string}` ? S : never;
type Label = keyof Messages | "CSV" | "JSON";

type Interaction =
  | { mode: "api" }
  | {
      mode: "action" | "automatic";
      area: keyof Messages;
      labels: Label[];
    };

function action(area: keyof Messages, ...labels: Label[]): Interaction {
  return { mode: "action", area, labels };
}
function automatic(area: keyof Messages, ...labels: Label[]): Interaction {
  return { mode: "automatic", area, labels };
}

// Every operation must be accounted for, including calls made by the
// browser itself (images) and the APIs with no corresponding control.
export const interactions: Record<string, Interaction> = {
  dispatch_servicenow: { mode: "api" },
  integrations: action("settings", "integrations"),
  install_servicenow: action("integrations", "snInstall"),
  update_servicenow: action("integrations", "snManage", "save"),
  manage_servicenow: action("integrations", "snCheck"),
  servicenow_accounts: automatic("account", "account"),
  link_servicenow: action("account", "snLink", "snUnlink"),
  health: automatic("status", "status"),
  login: action("login", "connect"),
  session: automatic("account", "account"),
  logout: action("account", "signOut"),
  password: action("account", "changePassword"),
  organizations: automatic("organizations", "organizations"),
  create_organization: action("organizations", "createOrg"),
  renew_owner_invitation: action("organizations", "renew"),
  preview_invitation: automatic("login", "accept"),
  accept: action("login", "join"),
  choose: action("account", "choose"),
  preference: action("account", "preference"),
  access: automatic("account", "access"),
  read_directory: automatic("structure", "structure", "members"),
  create_node: action("structure", "addBranch", "addTeam"),
  preview_move: action("structure", "preview"),
  update_node: action("structure", "save", "confirmMove"),
  delete_node: action("structure", "delete"),
  invite: action("members", "invite", "renew"),
  revoke: action("members", "revoke"),
  update_member: action("members", "editMember"),
  defaults: action("settings", "general", "save"),
  generation_settings: automatic("settings", "modelTitle"),
  configure: action("modelTitle", "save"),
  discover_models: action("modelTitle", "refreshModels"),
  test_connection: action("modelTitle", "test"),
  remove_key: action("modelTitle", "remove"),
  connect_provider: action("providers", "addKey", "replace"),
  provider_models: automatic("providers", "testModel"),
  test_provider: action("providers", "test"),
  disconnect_provider: action("providers", "remove"),
  organization_index: automatic("settings", "embeddingModel"),
  change_index: action("embeddingModel", "applyIndex"),
  cancel_index: action("embeddingModel", "cancelIndex"),
  embedding_options: automatic("organizations", "embeddings"),
  choose_embedding: action("embeddings", "save"),
  get_import_limits: automatic("settings", "limitTitle"),
  set_import_limits: action("limitTitle", "saveLimits"),
  ingestion_capabilities: automatic("documents", "formatCheck"),
  list_imports: action("documents", "importCenter"),
  create_import: action("importCenter", "prepareBatch"),
  create_archive_import: action("importCenter", "transferArchive"),
  expand_archive: action("importCenter", "openArchive"),
  import_zip: { mode: "api" },
  add_import_items: action("importCenter", "addToBatch"),
  remove_import_item: action("importCenter", "removeEntry"),
  list_import_items: action("importCenter", "reportOpen"),
  import_report_json: action("reportOpen", "JSON"),
  import_report_csv: action("reportOpen", "CSV"),
  get_import: action("importCenter", "batchRefresh"),
  start_upload: automatic("importCenter", "depositBatch"),
  read_upload: automatic("importCenter", "depositBytes"),
  upload_part: automatic("importCenter", "depositBatch"),
  complete_upload: automatic("importCenter", "depositVerified"),
  abandon_upload: action("importCenter", "depositDiscard"),
  preview_import: action("importCenter", "previewBatch"),
  commit_import: action("importCenter", "sendBatch"),
  submit_item: action("importCenter", "retry"),
  cancel_import: action("importCenter", "cancelBatch", "stopProcessingAction"),
  forget_import: action("importCenter", "forgetBatch"),
  get_capture: automatic("settings", "captureTitle"),
  set_capture: action("captureTitle", "captureSave"),
  read_review: action("documents", "reviewOpen"),
  submit_review: action(
    "reviewOpen",
    "reviewSave",
    "reviewApprove",
    "reviewReject",
  ),
  start_recognition: action("reviewOpen", "readStart"),
  compare_recognition: action("reviewOpen", "readCompare"),
  recognition_original: automatic("readCompare", "reviewOriginal"),
  decide_recognition: action("readCompare", "readApply", "readDiscard"),
  list_corrections: action("reviewOpen", "correctionHistory"),
  correction_region: automatic("correctionHistory", "reviewOriginal"),
  show_region: automatic("original", "reviewOriginal"),
  list_folders: action("documents", "browseFolders"),
  folder_path: automatic("folders", "folderLabel"),
  create_folder: action("folders", "newFolder"),
  rename_folder: action("folders", "renameFolder"),
  delete_folder: action("folders", "delete"),
  list_tags: { mode: "api" },
  update_tags: action("documents", "editTags"),
  preview_transfer: action("documents", "transfer", "changeAudience"),
  move_resources: action("documents", "confirmMove", "confirmAudience"),
  preview_purge: action("archives", "reviewDeletion"),
  purge_archive: action("archives", "purgeConfirm"),
  update_archive: action("documents", "archiveItems", "releaseItems"),
  list_documents: action("documents", "catalogueSearch"),
  upload_document: action("documents", "import"),
  list_facets: automatic("documents", "moreFilters"),
  document_access: action("documents", "catalogueAccess"),
  set_document_language: action("documents", "catalogueLang"),
  get_document: automatic("documents", "catalogueProcessing"),
  rename_document: action("documents", "rename"),
  delete_document: action("documents", "delete"),
  ingestion_queue: action("documents", "monitor"),
  version_pages: action("diagnostic", "pageReport", "partReport"),
  version_blocks: action("diagnostic", "inspectBlocks"),
  version_diagnostic: action("documents", "diagnostic"),
  list_maintenance: action("documents", "maintenance"),
  read_maintenance: action("maintenance", "policy"),
  list_contributors: action("policy", "policySteward"),
  schedule_maintenance: action("policy", "save", "policyRestore"),
  confirm_review: action("policy", "policyConfirm"),
  expire_document: action("policy", "policyNow"),
  list_versions: action("documents", "versions"),
  read_version_note: action("versions", "versionNote"),
  update_version_note: action("versionNote", "save", "noteClear"),
  compare_versions: action("versions", "compare"),
  open_review_copy: action("diagnostic", "startCopy"),
  restore_version: action("versions", "restore"),
  document_reference: action("article", "referenceInternal"),
  resolve_reference: action("article", "referenceOpen"),
  parse_article_paste: automatic("article", "articlePaste"),
  list_article_templates: automatic("article", "articleTemplate"),
  list_drafts: action("documents", "drafts"),
  create_draft: action("documents", "catalogueNew", "articleNew"),
  import_markdown: action("article", "markdownImport"),
  export_markdown: action("article", "markdownExport"),
  read_draft: action("drafts", "draftResume"),
  upload_illustration: action("article", "articlePicture"),
  draft_illustration: automatic("article", "articlePreview"),
  declare_attachment: action("attachmentsTitle", "attachmentAdd"),
  upload_attachment: automatic("attachmentsTitle", "attachmentAdd"),
  attachment_status: { mode: "api" },
  approve_attachment: action("attachmentsTitle", "attachmentApprove"),
  remove_attachment: action("attachmentsTitle", "attachmentRemove"),
  preview_attachment: action("article", "attachmentOpen"),
  download_attachment: action("attachmentsTitle", "download"),
  list_reviewers: action("reviews", "reviewRecipient"),
  request_review: action("drafts", "reviewInvite"),
  list_reviews: action("drafts", "reviews"),
  read_article_review: action("reviews", "reviewDiscussion"),
  review_illustration: automatic("reviews", "articlePreview"),
  comment_article: action("reviews", "reviewReply"),
  close_article_review: action("reviews", "reviewClose"),
  save_draft: automatic("article", "draftSaved"),
  compare_draft: action("article", "compare"),
  compare_publication: action("article", "comparePublication"),
  copy_draft: action("article", "draftCopy"),
  publish_article: action("article", "articlePublish"),
  read_article: action("documents", "articleOpen"),
  article_illustration: automatic("article", "articleOpen"),
  edit_article: action("documents", "articleEdit"),
  discard_draft: action("drafts", "draftDiscard"),
  replace_document: action("documents", "replaceFile"),
  retry_index: action("documents", "retry"),
  preview_document: action("documents", "openDocument"),
  download: action("documents", "download"),
  search: { mode: "api" },
  create_search_check: action("catalogueProcessing", "testSearch", "probeSave"),
  list_search_checks: action("documents", "probeList"),
  get_search_check: { mode: "api" },
  run_search_check: action("probeList", "probeRetry"),
  delete_search_check: action("probeList", "probeDelete"),
  list_evaluations: automatic("evaluations", "evSet"),
  generate_evaluation: action("evaluations", "evCreate", "evGenerate"),
  import_evaluation: action("evaluations", "evImport"),
  export_evaluation: action("evaluations", "evDownload"),
  delete_evaluation: action("evaluations", "delete"),
  start_evaluation: action("evaluations", "evReplay"),
  evaluation_report: action("evaluations", "evDetails"),
  stop_evaluation: action("evaluations", "evStop"),
  resume_evaluation: action("evaluations", "evResume"),
  review_evaluation: action("evaluations", "evReview", "evReset"),
  get_research: automatic("assistant", "researchPlan"),
  cancel_research: action("assistant", "researchStop"),
  ask: action("assistant", "send"),
  cited_section: action("original", "viewSection", "viewCode", "viewEvent"),
  cited_references: action("original", "ditaLinks"),
  cited_row: action("original", "viewRow"),
  get_citation: action("assistant", "seeSource"),
  list_conversations: action("assistant", "past"),
  get_conversation: automatic("past", "past"),
  delete_conversation: action("past", "delete"),
} satisfies Record<Name<keyof operations>, Interaction>;

export function interfaceLabel(op: Operation, messages: Messages) {
  const interaction = interactions[op.id];
  if (!interaction) throw Error("Missing UI mapping: " + op.id);
  if (interaction.mode === "api")
    return { mode: interaction.mode, area: "", labels: [] };
  const labels = interaction.labels.map((key) =>
    key === "CSV" || key === "JSON" ? key : messages[key],
  );
  return { mode: interaction.mode, area: messages[interaction.area], labels };
}

const reads = new Set([
  "preview_invitation",
  "search",
  "cited_references",
  "compare_draft",
  "parse_article_paste",
]);

export function replay(op: Operation) {
  const token = op.inputs.find(
    (field) => field.source === "header" && field.name === "Idempotency-Key",
  );
  if (
    token &&
    !token.required &&
    op.inputs.some((field) => field.name === "request_id")
  )
    return "either";
  if (token) return token.required ? "required" : "optional";
  if (op.id === "upload_part") return "part";
  if (op.id === "save_draft") return "revision";
  if (op.route.startsWith("GET ") || reads.has(op.id)) return "read";
  return "check";
}
