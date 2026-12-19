import { Failure, type Model } from "./client";

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
function reference(value: unknown): value is Model["EvaluationReference"] {
  return (
    record(value) &&
    typeof value.document_id === "string" &&
    (value.lines === undefined ||
      (Array.isArray(value.lines) && value.lines.every(Number.isInteger))) &&
    (value.position == null || Number.isInteger(value.position)) &&
    (value.quote == null || typeof value.quote === "string")
  );
}
function question(value: unknown): value is Model["EvaluationQuestion"] {
  return (
    record(value) &&
    typeof value.id === "string" &&
    typeof value.question === "string" &&
    (value.task === "retrieval" ||
      value.task === "retrieval_reasoning" ||
      value.task === "abstention") &&
    (value.difficulty === "easy" || value.difficulty === "complex") &&
    (value.document_scope === "single" || value.document_scope === "multi") &&
    typeof value.answerable === "boolean" &&
    record(value.expected_answer) &&
    typeof value.expected_answer.content === "string" &&
    typeof value.expected_answer.format === "string" &&
    Array.isArray(value.expected_document_ids) &&
    value.expected_document_ids.every(
      (id: unknown) => typeof id === "string",
    ) &&
    Array.isArray(value.references) &&
    value.references.every(reference)
  );
}
// Check the wire shape before handing an external file to the typed client.
// The server owns limits, consistency, source matching and authorization.
function portable(value: unknown): value is Model["EvaluationFile"] {
  return (
    record(value) &&
    typeof value.title === "string" &&
    (value.language === "fr" || value.language === "en") &&
    record(value.documents) &&
    Object.values(value.documents).every(
      (doc) =>
        record(doc) &&
        typeof doc.title === "string" &&
        typeof doc.sha256 === "string" &&
        (doc.version == null || Number.isInteger(doc.version)),
    ) &&
    Array.isArray(value.questions) &&
    value.questions.every(question)
  );
}
export function parseSet(raw: string): Model["EvaluationFile"] {
  try {
    const value: unknown = JSON.parse(raw);
    if (portable(value)) return value;
  } catch {
    throw new Failure("evBadFile");
  }
  throw new Failure("evBadFile");
}
