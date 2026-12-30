import { useRef, useEffect, type ReactNode } from "react";
import { LoaderCircle, X, AlertCircle, Inbox } from "lucide-react";
import { label } from "./domain";
export function Brand() {
  return (
    <div className="brand">
      <svg width="34" height="34" viewBox="0 0 36 36" fill="none" aria-hidden>
        <rect width="36" height="36" rx="11" fill="#6646ed" />
        <path
          d="M9 12h13a4 4 0 0 1 0 8H11m0 0 5-5m-5 5 5 5m5-5 5 6"
          stroke="white"
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      ResolveFlow<span>AI</span>
    </div>
  );
}
export function Status({ value }: { value?: string | null }) {
  return <span className={"pill " + value}>{label(value)}</span>;
}
export function Feedback({ error, empty }: { error?: string; empty?: string }) {
  return (
    <div role="status" className={"feedback " + (error ? "error" : "")}>
      {error ? (
        <AlertCircle />
      ) : empty ? (
        <Inbox />
      ) : (
        <LoaderCircle className="animate-spin" />
      )}
      {error || empty || "Loading…"}
    </div>
  );
}
export function Dialog({
  title,
  close,
  children,
  busy = false,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
  busy?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close();
      }}
      onClick={(e) => {
        if (e.target === ref.current && !busy) close();
      }}
    >
      <div>
        <header className="flex items-center justify-between">
          <h2>{title}</h2>
          <button
            disabled={busy}
            className="icon"
            aria-label="Close"
            onClick={close}
          >
            <X />
          </button>
        </header>
        <div className="dialogBody">{children}</div>
      </div>
    </dialog>
  );
}
export function Pair({
  name,
  children,
}: {
  name: string;
  children: ReactNode;
}) {
  return (
    <div className="pair">
      <span>{name}</span>
      <strong>{children}</strong>
    </div>
  );
}
