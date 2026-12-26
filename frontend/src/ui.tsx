import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import type { Evidence, Source } from "./types";

const PATHS = {
  check: "m4 12.5 5 5L20 6.5",
  cross: "M6 6l12 12M18 6 6 18",
  question: "M9 9a3 3 0 1 1 4.2 2.8c-.8.4-1.2 1-1.2 2.2M12 18h.01",
  down: "m6 9 6 6 6-6",
  upload: "M12 16V4m0 0L7 9m5-5 5 5M4 17v3h16v-3",
  download: "M12 4v12m0 0 5-5m-5 5-5-5M4 20h16",
  trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13",
  alert: "M12 8v5m0 3.5h.01M12 3 2 20h20z",
  file: "M6 3h8l4 4v14H6zM14 3v4h4",
  copy: "M9 9h11v11H9zM5 15H4V4h11v1",
};

export function Icon({ name, className = "size-5" }: { name: keyof typeof PATHS; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={`shrink-0 ${className}`} fill="none" stroke="currentColor" strokeWidth="2.2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}

export const SOURCE_NAMES: Record<Source, string> = {
  letter: "Insurer's letter",
  policy: "Your policy",
  rule: "The rules",
  facts: "Your dates and details",
};

type Tone = "good" | "bad";
const ToastContext = createContext<(message: string, tone?: Tone) => void>(() => {});
export const useToast = () => useContext(ToastContext);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<{ message: string; tone: Tone } | null>(null);
  const timer = useRef<number>(undefined);
  const show = useCallback((message: string, tone: Tone = "good") => {
    clearTimeout(timer.current);
    setToast({ message, tone });
    timer.current = window.setTimeout(() => setToast(null), tone === "good" ? 3500 : 7000);
  }, []);
  return (
    <ToastContext value={show}>
      {children}
      <div role="status" aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-5 z-50 flex justify-center px-4">
        {toast && (
          <p className="pointer-events-auto flex max-w-md items-center gap-2.5 rounded-md bg-ink px-4 py-3 font-medium text-white">
            <Icon name={toast.tone === "good" ? "check" : "alert"} />
            {toast.message}
          </p>
        )}
      </div>
    </ToastContext>
  );
}

const short = (label: string) =>
  label.replace(/^IRDAI Master Circular on Health Insurance Business.*?(?=para)/, "IRDAI health circular, ").replace(/^Insurance Ombudsman Rules.*?\), Rule/, "Ombudsman Rules, rule");

/** A coloured slip that opens to show the exact words a statement relies on. */
export function EvidenceSlips({ ids, evidence }: { ids: string[]; evidence: Evidence[] }) {
  const [open, setOpen] = useState<string | null>(null);
  const items = ids.map((id) => evidence.find((e) => e.id === id)).filter((e): e is Evidence => Boolean(e));
  const shown = items.find((e) => e.id === open);
  if (!items.length) return null;
  return (
    <div>
      <ul className="flex flex-wrap gap-1.5">
        {items.map((e) => (
          <li key={e.id}>
            <button type="button" aria-expanded={open === e.id} onClick={() => setOpen(open === e.id ? null : e.id)}
              className={`slip-${e.source} inline-flex min-h-8 items-center gap-1 rounded-sm px-2.5 py-1 text-left text-[0.9375rem] leading-tight font-medium hover:underline`}>
              {e.source === "letter" ? "Their letter" : e.source === "facts" ? "Your dates" : short(e.label)}
              <Icon name="down" className={`size-3.5 transition-transform ${open === e.id ? "rotate-180" : ""}`} />
            </button>
          </li>
        ))}
      </ul>
      {shown && <EvidenceCard e={shown} className="mt-2" />}
    </div>
  );
}

export function EvidenceCard({ e, className = "" }: { e: Evidence; className?: string }) {
  return (
    <figure className={`slip-${e.source} rounded-sm p-4 ${className}`}>
      <figcaption className="mb-1.5 font-semibold">
        {e.label}
        {e.page ? <span className="font-normal">, page {e.page}</span> : null}
      </figcaption>
      <blockquote className="max-h-72 overflow-y-auto font-serif text-base leading-relaxed whitespace-pre-line">{e.text}</blockquote>
      {e.source === "rule" && (
        <p className="mt-2 text-[0.9375rem]">
          {e.checked === "official" ? "Our summary of the official text." : "Reported by news and advisory sites. We could not check the official text, so confirm it before relying on it."}
          {e.url && <> <a className="underline underline-offset-2" href={e.url} target="_blank" rel="noreferrer">Open the source</a></>}
        </p>
      )}
    </figure>
  );
}

export function Notice({ children, tone = "warn" }: { children: ReactNode; tone?: "warn" | "bad" }) {
  return (
    <div role={tone === "bad" ? "alert" : undefined}
      className={`flex gap-3 border-l-4 bg-paper p-4 ${tone === "bad" ? "border-letter-deep" : "border-rule-deep"}`}>
      <Icon name="alert" className={`mt-0.5 size-5 ${tone === "bad" ? "text-letter-deep" : "text-rule-deep"}`} />
      <div>{children}</div>
    </div>
  );
}

export function useTitle(title: string) {
  useEffect(() => {
    document.title = `${title} | Dobara`;
  }, [title]);
}

/** True once a request has been pending long enough that the free server is probably waking up. */
export function useSlow(pending: boolean, after = 5000) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!pending) return setSlow(false);
    const t = setTimeout(() => setSlow(true), after);
    return () => clearTimeout(t);
  }, [pending, after]);
  return slow;
}
