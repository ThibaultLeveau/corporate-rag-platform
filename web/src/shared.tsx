import {
  useRef,
  useEffect,
  useId,
  useLayoutEffect,
  useState,
  type ReactNode,
} from "react";
import {
  X,
  Search,
  CheckCircle2,
  AlertCircle,
  LoaderCircle,
  Copy,
} from "lucide-react";
import { useText, message } from "./i18n";
import { type Model, useWork } from "./client";
export type Close = () => void;

// Restore focus when the parent view is mounted again. A deferred callback
// could otherwise steal the user's next keystroke from another control.
export function useReturnFocus(
  open: boolean,
  target: () => HTMLElement | null,
) {
  const previous = useRef(open);
  useLayoutEffect(() => {
    if (previous.current && !open) target()?.focus();
    previous.current = open;
  }, [open, target]);
}

export function Modal({
  title,
  close,
  children,
  busy = false,
  drawer = false,
  panel = false,
  focusSearch = false,
}: {
  title: string;
  close: Close;
  children: ReactNode;
  busy?: boolean;
  drawer?: boolean;
  panel?: boolean;
  focusSearch?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null),
    id = useId();
  useEffect(() => {
    const dialog = ref.current;
    const previous = document.activeElement;
    dialog?.showModal();
    const first = dialog?.querySelector(
      focusSearch
        ? "input[type=search]:not([disabled])"
        : "input:not([type=hidden]):not([disabled]),select:not([disabled])",
    );
    if (first instanceof HTMLElement && !drawer) first.focus();
    return () => {
      dialog?.close();
      if (previous instanceof HTMLElement) previous.focus();
    };
  }, [focusSearch]);
  return (
    <dialog
      aria-labelledby={id}
      className={drawer ? "drawer" : panel ? "sidePanel" : ""}
      ref={ref}
      onCancel={(e) => {
        // Escape dismisses only the topmost dialog, including nested evidence.
        e.stopPropagation();
        e.preventDefault();
        if (!busy) close();
      }}
      onClick={(e) => {
        if (e.target === ref.current && !busy) close();
      }}
    >
      <div className="dialogBody">
        <div className="row split">
          <h2 id={id}>{title}</h2>
          <CloseButton disabled={busy} close={close} />
        </div>
        {children}
      </div>
    </dialog>
  );
}
function CloseButton({ close, disabled }: { close: Close; disabled: boolean }) {
  const { t } = useText();
  return (
    <button
      type="button"
      className="icon"
      aria-label={t.close}
      onClick={close}
      disabled={disabled}
    >
      <X />
    </button>
  );
}
export function Submit({
  busy,
  children,
  disabled = false,
  danger = false,
}: {
  busy: boolean;
  children: ReactNode;
  disabled?: boolean;
  danger?: boolean;
}) {
  return (
    <button
      disabled={busy || disabled}
      type="submit"
      className={danger ? "danger" : "primary"}
    >
      {busy && <LoaderCircle className="spin" />}
      {children}
    </button>
  );
}
export function Actions({
  close,
  busy,
  children,
  danger,
  disabled,
}: {
  disabled?: boolean;
  close: Close;
  busy: boolean;
  children: ReactNode;
  danger?: boolean;
}) {
  const { t } = useText();
  return (
    <div className="actions">
      <button type="button" onClick={close} disabled={busy}>
        {t.cancel}
      </button>
      <Submit busy={busy} danger={danger} disabled={disabled}>
        {children}
      </Submit>
    </div>
  );
}
export function Feedback({ work }: { work: ReturnType<typeof useWork> }) {
  const { t } = useText();
  return work.error ? (
    <p className="error" role="alert">
      <AlertCircle />
      {message(t, work.error)}
    </p>
  ) : work.notice ? (
    <p className="ok" role="status">
      <CheckCircle2 />
      {message(t, work.notice)}
    </p>
  ) : null;
}
export function Loading({
  state,
}: {
  state: { error: string; reload: Close };
}) {
  const { t } = useText();
  return state.error ? (
    <div className="empty">
      <p role="alert">{message(t, state.error)}</p>
      <button onClick={state.reload}>{t.retry}</button>
    </div>
  ) : (
    <p className="row" role="status">
      <LoaderCircle className="spin" />
      {t.loading}
    </p>
  );
}
export function field(form: FormData, name: string) {
  return String(form.get(name) ?? "");
}
export function Form({
  children,
  submit,
}: {
  children: ReactNode;
  submit: (data: FormData) => void;
}) {
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        submit(new FormData(e.currentTarget));
      }}
    >
      {children}
    </form>
  );
}
export function SearchBox({
  value,
  label,
  change,
  maxLength,
}: {
  value: string;
  label: string;
  change: (v: string) => void;
  maxLength?: number;
}) {
  return (
    <label className="search">
      <Search />
      <input
        type="search"
        maxLength={maxLength}
        aria-label={label}
        placeholder={label}
        value={value}
        onChange={(e) => change(e.target.value)}
      />
    </label>
  );
}
export function Header({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <header className="pageTitle">
      <h1>{title}</h1>
      {children}
    </header>
  );
}
export function Avatar({ name }: { name: string }) {
  return (
    <span className="avatar" aria-hidden>
      {name
        .split(/\s+/)
        .slice(0, 2)
        .map((p) => p.charAt(0).toUpperCase())
        .join("")}
    </span>
  );
}
export function InvitationLink({
  link,
  close,
}: {
  link: Model["Link"];
  close: Close;
}) {
  const { t, date } = useText(),
    work = useWork(),
    ref = useRef<HTMLInputElement>(null);
  const url = location.origin + "/invitation#" + link.token;
  return (
    <Modal title={t.invited} close={close}>
      <p>{t.copyHelp}</p>
      <label>
        {t.link}
        <input
          ref={ref}
          readOnly
          value={url}
          onFocus={(e) => e.target.select()}
        />
      </label>
      <p>
        {t.expires} {date(link.expires)}
      </p>
      <Feedback work={work} />
      <div className="actions">
        <button onClick={close}>{t.done}</button>
        <button
          className="primary"
          onClick={() =>
            work.run(async () => {
              try {
                await navigator.clipboard.writeText(url);
                work.setNotice("copied");
              } catch {
                ref.current?.select();
                work.setNotice("copyManual");
              }
            })
          }
        >
          <Copy />
          {t.copy}
        </button>
      </div>
    </Modal>
  );
}
export function Confirm({
  title,
  description,
  close,
  submit,
  label,
  danger = true,
  acknowledgement,
}: {
  acknowledgement?: string;
  title: string;
  description: ReactNode;
  close: Close;
  submit: () => Promise<void>;
  label: string;
  danger?: boolean;
}) {
  const work = useWork();
  const [accepted, setAccepted] = useState(false);
  const blocked = !!acknowledgement && !accepted;
  return (
    <Modal title={title} close={close} busy={work.busy}>
      <Form
        submit={() => {
          if (!blocked) void work.run(submit);
        }}
      >
        <p>{description}</p>
        {acknowledgement && (
          <label className="check">
            <input
              type="checkbox"
              required
              disabled={work.busy}
              checked={accepted}
              onChange={(event) => setAccepted(event.target.checked)}
            />
            {acknowledgement}
          </label>
        )}
        <Feedback work={work} />
        <Actions
          busy={work.busy}
          close={close}
          danger={danger}
          disabled={blocked}
        >
          {label}
        </Actions>
      </Form>
    </Modal>
  );
}
