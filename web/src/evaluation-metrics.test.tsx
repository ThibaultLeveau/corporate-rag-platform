import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import type { Model } from "./client";
import { EvaluationMetrics, EvaluationVerdict } from "./evaluations";
import { en, fr, Language } from "./i18n";

type Result = Model["EvaluationResult"];

function result(id: string, values: Partial<Result> = {}): Result {
  return {
    question_id: id,
    reason: "judged",
    mode: "fast",
    answer: "Answer",
    feedback: "",
    correct: true,
    abstained: false,
    cited_document_ids: [],
    ...values,
  };
}

const direct = { id: "A", answerable: true, expected_document_ids: ["x"] };
const pair = { id: "B", answerable: true, expected_document_ids: ["x", "y"] };
const negative = { id: "C", answerable: false, expected_document_ids: [] };
const failure = { ...direct, id: "D" };
const found = {
  documents_found: 1,
  documents_expected: 1,
  passages_found: 1,
  passages_expected: 1,
};

function view(questions: (typeof direct)[], rows: Result[]) {
  return renderToStaticMarkup(
    <Language.Provider value="en">
      <EvaluationMetrics
        questions={questions}
        results={new Map(rows.map((r) => [r.question_id, r]))}
      />
    </Language.Provider>,
  );
}

test("Evidence totals count distinct expected documents per question, excluding errors and negative cases", () => {
  const rows = [
    result("A", { retrieval: found, cited_document_ids: ["x"] }),
    result("B", {
      retrieval: {
        documents_found: 1,
        documents_expected: 2,
        passages_found: 0,
        passages_expected: 2,
      },
      override: false,
      cited_document_ids: ["z", "x", "x"],
    }),
    result("C", { reason: "abstained", abstained: true }),
    result("D", {
      reason: "error",
      error_stage: "judge",
      correct: false,
      retrieval: found,
      cited_document_ids: ["x"],
    }),
  ];
  const html = view([direct, pair, negative, failure], rows);
  expect(html).toContain(en.evAnswerScore);
  expect(html.match(/2 \/ 3/g)).toHaveLength(3);
  expect(html.match(/66\.67%/g)).toHaveLength(3);
  expect(html).toContain("1 / 2");
  expect(html).toContain("1 / 3");
  const filtered = view([pair], rows);
  expect(filtered.match(/>0%/g)).toHaveLength(3);
  expect(filtered.match(/50%/g)).toHaveLength(2);
});

test("Old reports preserve answer and citation scores without inferring ranks from citations", () => {
  const html = renderToStaticMarkup(
    <EvaluationMetrics
      questions={[direct]}
      results={new Map([["A", result("A", { cited_document_ids: ["x"] })]])}
    />,
  );
  expect(html).toContain(fr.evAnswerScore);
  expect(html.split(fr.evNotMeasured)).toHaveLength(4);
  expect(html.match(/100\s%/g)).toHaveLength(2);
  expect(html).not.toContain("NaN");
});

test("Only errors, no matches or rows still pending produce no percentages", () => {
  const rows = [result("D", { reason: "error", correct: false })];
  for (const questions of [[], [direct], [failure]]) {
    const html = view(questions, rows);
    expect(html).not.toContain("%");
    expect(html).not.toContain("NaN");
    expect(html).toContain(en.evNotMeasured);
  }
});

test("An expected abstention can pass without supplying retrieval or citation evidence", () => {
  const html = view(
    [negative],
    [result("C", { reason: "abstained", abstained: true })],
  );
  expect(html).toContain("100%");
  expect(html.split(en.evNotMeasured)).toHaveLength(5);
});

test("A missed reference scores zero, a line-only passage has no measurable position", () => {
  const html = view(
    [direct],
    [
      result("A", {
        reason: "missing_answer",
        abstained: true,
        correct: false,
        retrieval: {
          ...found,
          documents_found: 0,
          passages_found: null,
          passages_expected: null,
        },
      }),
    ],
  );
  expect(html.match(/0 \/ 1/g)).toHaveLength(4);
  expect(html.split(en.evNotMeasured)).toHaveLength(2);
});

test("A question reports document and exact passage counts independently of the verdict", () => {
  const html = renderToStaticMarkup(
    <EvaluationVerdict
      question={direct}
      result={result("A", {
        retrieval: { ...found, passages_found: 0 },
        reason: "missing_answer",
        correct: false,
        abstained: true,
      })}
    />,
  );
  expect(html).toContain(fr.evMissing);
  expect(html).toContain(fr.evTopFive);
  expect(html).toContain("1 / 1");
  expect(html).toContain("0 / 1");
  expect(html).not.toContain(fr.evEquivalentSource);
  const lines = renderToStaticMarkup(
    <EvaluationVerdict
      question={direct}
      result={result("A", {
        retrieval: { ...found, passages_found: null, passages_expected: null },
      })}
    />,
  );
  expect(lines).toContain("1 / 1");
  expect(lines).not.toContain(fr.evLocated);
});

test("Only a missing reference with alternative evidence prompts review, even in a legacy report", () => {
  function verdict(cited: string[], override?: boolean) {
    return renderToStaticMarkup(
      <Language.Provider value="en">
        <EvaluationVerdict
          question={pair}
          result={result("B", {
            reason: "missing_source",
            correct: false,
            cited_document_ids: cited,
            override,
          })}
        />
      </Language.Provider>,
    );
  }
  const alternative = verdict(["x", "z"]);
  expect(alternative).toContain(en.evSource);
  expect(alternative).toContain(en.evEquivalentSource);
  expect(alternative).not.toContain(en.evTopFive);
  expect(verdict(["x", "x"])).not.toContain(en.evEquivalentSource);
  expect(verdict(["x", "y", "z"])).not.toContain(en.evEquivalentSource);
  expect(verdict(["x", "z"], true)).not.toContain(en.evEquivalentSource);
});
