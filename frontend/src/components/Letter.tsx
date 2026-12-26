import { useEffect, useMemo, useRef } from "react";
import { locate } from "../format";
import type { Case, Span } from "../types";

/** The insurer's letter, with every passage Dobara relied on highlighted. */
export function Letter({ data, active, onPick }: { data: Case; active: string | null; onPick: (finding: string) => void }) {
  const a = data.analysis!;
  const box = useRef<HTMLDivElement>(null);

  const spans = useMemo(() => {
    const found: { span: Span; finding: string | null }[] = [];
    for (const f of a.findings)
      for (const id of f.evidence) {
        const e = a.evidence.find((x) => x.id === id);
        const span = e?.source === "letter" ? locate(e.text, data.letter_text) : null;
        if (span) found.push({ span, finding: f.id });
      }
    for (const c of a.citations) if (c.span) found.push({ span: c.span, finding: a.findings.find((f) => f.id.endsWith(`-${c.ref}`))?.id ?? null });
    for (const r of a.reasons) if (r.span) found.push({ span: r.span, finding: null });
    return found;
  }, [a, data.letter_text]);

  const pieces = useMemo(() => {
    const cuts = [...new Set([0, data.letter_text.length, ...spans.flatMap((s) => [s.span.start, s.span.end])])].sort((x, y) => x - y);
    return cuts.slice(0, -1).map((start, i) => {
      const end = cuts[i + 1];
      const over = spans.filter((s) => s.span.start <= start && s.span.end >= end);
      return { text: data.letter_text.slice(start, end), start, marked: over.length > 0, findings: over.flatMap((s) => s.finding ?? []) };
    });
  }, [spans, data.letter_text]);

  // Open the letter at the first passage that matters, not at the address block.
  useEffect(() => {
    const first = box.current?.querySelector<HTMLElement>("mark");
    if (first && box.current) box.current.scrollTop = first.offsetTop - 72;
  }, [data.id]);

  useEffect(() => {
    const el = active && box.current?.querySelector<HTMLElement>("[data-on]");
    if (!el || !box.current) return;
    const top = el.offsetTop - box.current.clientHeight / 3;
    box.current.scrollTo({ top, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  }, [active]);

  return (
    <div ref={box} tabIndex={0} role="region" aria-label="The insurer's letter"
      className="sheet relative max-h-[70vh] overflow-y-auto px-5 py-6 font-serif text-base leading-relaxed break-words whitespace-pre-wrap sm:px-8 lg:max-h-[calc(100vh-9rem)]">
      {pieces.map((p) => {
        if (!p.marked) return <span key={p.start}>{p.text}</span>;
        const on = active !== null && p.findings.includes(active);
        const cls = `mark ${on ? "mark-on" : ""}`;
        if (!p.findings.length) return <mark key={p.start} className={`${cls} text-ink`}>{p.text}</mark>;
        return (
          <mark key={p.start} data-on={on || undefined} className={`${cls} cursor-pointer text-ink hover:bg-[#f39fb0]`} onClick={() => onPick(p.findings[0])}>
            {p.text}
          </mark>
        );
      })}
    </div>
  );
}
