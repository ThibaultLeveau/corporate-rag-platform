import type { Model } from "./client";
import { useText } from "./i18n";

export function ValueAlerts({
  parts,
  alerts,
  position,
  locked,
  choose,
}: {
  parts?: boolean;
  alerts: Model["ValueAlert"][];
  position: number;
  locked: boolean;
  choose: (position: number) => void;
}) {
  const { t, number } = useText();
  const current = alerts.find((item) => item.position === position);
  return (
    <div className="reviewFocus">
      <div>
        <strong>{t.valueAlerts}</strong>
        <span>{t.valueCompare}</span>
      </div>
      {(alerts.length > 1 || !current) && (
        <select
          aria-label={t.valueJump}
          value={current?.position ?? ""}
          disabled={locked}
          onChange={(e) => choose(Number(e.target.value))}
        >
          <option value="" disabled>
            {t.valueJump} ({number(alerts.length)})
          </option>
          {alerts.map((item) => (
            <option key={item.position} value={item.position}>
              {parts ? t.logicalPart : t.page} {number(item.page)} · {t.passage}{" "}
              {number(item.position)} · {number(item.confidence)} / 100
            </option>
          ))}
        </select>
      )}
    </div>
  );
}

export function ValueLinks({
  values,
  body,
  select,
}: {
  values: Model["UncertainValue"][];
  body: string;
  select: (from: number, to: number) => void;
}) {
  const { t, number } = useText();
  const labels = {
    amount: t.valueAmount,
    date: t.valueDate,
    reference: t.valueReference,
    number: t.valueNumber,
  };
  // The API addresses Unicode code points. Textarea selections use UTF-16 offsets.
  const text = Array.from(body);
  return (
    <div className="valueLinks" role="group" aria-label={t.valueAlerts}>
      {values.map((item) => {
        const word = text.slice(item.start, item.end).join("");
        return (
          <button
            type="button"
            key={item.start}
            onClick={() => {
              const start = text.slice(0, item.start).join("").length;
              select(start, start + word.length);
            }}
          >
            {labels[item.kind]} <strong dir="auto">{word}</strong> ·{" "}
            {number(item.confidence)} / 100
          </button>
        );
      })}
    </div>
  );
}
