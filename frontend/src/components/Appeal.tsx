import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { api } from "../api";
import type { Case, Draft, Paragraph } from "../types";
import { EvidenceSlips, Icon, useToast } from "../ui";

function AutoText({ value, onChange, label }: { value: string; onChange: (v: string) => void; label: string }) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const fit = () => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight}px`;
  };
  useLayoutEffect(fit, [value]);
  useEffect(() => {
    addEventListener("resize", fit);
    void document.fonts.ready.then(fit);
    return () => removeEventListener("resize", fit);
  }, []);
  return (
    <textarea ref={ref} aria-label={label} value={value} rows={2} maxLength={4000} onChange={(e) => onChange(e.target.value)}
      className="block w-full resize-none overflow-hidden rounded-sm bg-transparent px-2 py-1 font-serif text-[1.0625rem] leading-relaxed hover:bg-ground focus:bg-ground" />
  );
}

export function Appeal({ data, draft, setDraft, dirty, setDirty }: {
  data: Case; draft: Draft; setDraft: (d: Draft) => void; dirty: boolean; setDirty: (d: boolean) => void;
}) {
  const a = data.analysis!;
  const toast = useToast();
  const [saving, setSaving] = useState(false);
  const problems = draft.checks.filter((c) => !c.ok);
  const change = (paragraphs: Paragraph[]) => {
    setDraft({ ...draft, paragraphs });
    setDirty(true);
  };

  const save = async (): Promise<boolean> => {
    setSaving(true);
    try {
      const next = await api.draft(data.id, draft.subject, draft.paragraphs);
      setDraft(next);
      setDirty(false);
      const bad = next.checks.filter((c) => !c.ok).length;
      toast(bad ? `Letter saved. ${bad === 1 ? "One paragraph needs" : `${bad} paragraphs need`} a look.` : "Letter saved. Every paragraph checks out.");
      return true;
    } catch (e) {
      toast((e as Error).message, "bad");
      return false;
    } finally {
      setSaving(false);
    }
  };
  const copy = async () => {
    const text = [`Subject: ${draft.subject}`, "Dear Sir or Madam,", ...draft.paragraphs.map((p) => p.text), "Yours faithfully,"].join("\n\n");
    try {
      await navigator.clipboard.writeText(text);
      toast("Letter copied.");
    } catch {
      toast("Your browser blocked copying. Download the Word file instead.", "bad");
    }
  };
  const download = async () => {
    if (dirty && !(await save())) return;
    location.href = api.docxUrl(data.id);
  };

  return (
    <div className="grid items-start gap-x-12 gap-y-8 lg:grid-cols-[minmax(0,1.6fr)_minmax(17rem,1fr)]">
      <article className="sheet px-3 py-7 sm:px-8" aria-label="Your appeal letter">
        <div className="px-2 font-serif text-[1.0625rem] leading-relaxed">
          <p>To<br />The Grievance Redressal Officer<br />{data.facts.insurer ?? "[Name of the insurer]"}</p>
          <p className="mt-4 font-semibold">Subject: {draft.subject}</p>
          <p className="mt-4">Dear Sir or Madam,</p>
        </div>
        <ol className="mt-3 space-y-4">
          {draft.paragraphs.map((p, i) => {
            const check = dirty ? undefined : draft.checks.find((c) => c.paragraph === i);
            return (
              <li key={i} className={check && !check.ok ? "border-l-4 border-letter-deep pl-2" : ""}>
                <AutoText label={`Paragraph ${i + 1}`} value={p.text} onChange={(text) => change(draft.paragraphs.map((q, j) => (j === i ? { ...q, text } : q)))} />
                {check && !check.ok && (
                  <p className="mt-1 flex gap-2 px-2 font-medium text-letter-deep"><Icon name="alert" className="mt-0.5 size-5" />{check.problem}</p>
                )}
                {p.cites.length > 0 && <div className="mt-1.5 px-2"><EvidenceSlips ids={p.cites} evidence={a.evidence} /></div>}
              </li>
            );
          })}
        </ol>
        <button type="button" className="link mt-4 ml-2 min-h-8" onClick={() => change([...draft.paragraphs, { text: "", cites: [] }])}>Add a paragraph</button>
        <p className="mt-6 px-2 font-serif text-[1.0625rem] leading-relaxed">Yours faithfully,<br />[Your name and signature]</p>
      </article>

      <aside className="space-y-7 lg:sticky lg:top-6">
        <div>
          <div className="flex flex-wrap gap-3">
            <button type="button" className="btn btn-main" onClick={download} disabled={saving}><Icon name="download" />Download as Word</button>
            <button type="button" className="btn btn-line" onClick={copy}><Icon name="copy" />Copy</button>
            {dirty && <button type="button" className="btn btn-line" onClick={save} disabled={saving}>{saving ? "Checking" : "Save and check edits"}</button>}
          </div>
          <p className="mt-4" role="status">
            {dirty ? "You have changes that are not saved or checked yet."
              : problems.length ? `${problems.length === 1 ? "One paragraph says" : `${problems.length} paragraphs say`} something the evidence does not show. You can keep it if you know it is true.`
              : "Every figure, date and rule in this letter matches the evidence."}
          </p>
        </div>
        <div>
          <h3 className="text-xl">Before you send it</h3>
          <ul className="mt-2 list-disc space-y-1.5 pl-5">
            <li>Read it once and check that every fact is true.</li>
            <li>Add your name, phone number and signature.</li>
            {draft.attach.map((x) => <li key={x}>Attach: {x[0].toLowerCase() + x.slice(1)}</li>)}
          </ul>
        </div>
        <p className="text-soft">
          {draft.written_by === "claude" ? "Claude wrote this draft from the evidence, and our checker passed it."
            : draft.written_by === "user" ? "You edited this letter."
            : "Dobara wrote this draft from the findings, without a language model."}
        </p>
      </aside>
    </div>
  );
}
