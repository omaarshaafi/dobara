import { useState, type FormEvent } from "react";
import type { Case, Facts, Finding } from "../types";
import { EvidenceSlips, Icon } from "../ui";
import { FIELDS } from "./Details";

const GROUPS: { stance: Finding["stance"]; title: string; icon: "check" | "cross" | "question"; tone: string }[] = [
  { stance: "ask", title: "What we need to know", icon: "question", tone: "bg-rule" },
  { stance: "insurer", title: "Where the insurer looks right", icon: "cross", tone: "bg-letter" },
  { stance: "you", title: "Points in your favour", icon: "check", tone: "bg-policy" },
];

export function Findings({ data, active, onPick, onSave, onPolicy, saving }: {
  data: Case; active: string | null; onPick: (id: string | null) => void;
  onSave: (f: Facts) => Promise<boolean>; onPolicy: (f: File) => void; saving: boolean;
}) {
  const a = data.analysis!;
  return (
    <div className="space-y-9">
      {(a.verdict.level === "weak" ? [GROUPS[1], GROUPS[0], GROUPS[2]] : GROUPS).map((g) => {
        const items = a.findings.filter((f) => f.stance === g.stance);
        if (!items.length) return null;
        return (
          <section key={g.stance} aria-labelledby={`g-${g.stance}`}>
            <h2 id={`g-${g.stance}`} className="text-3xl">{g.title}</h2>
            <ul className="mt-3 divide-y divide-line border-t border-line">
              {items.map((f) => (
                <li key={f.id} id={`finding-${f.id}`} className={`scroll-mt-4 py-5 ${active === f.id ? "-mx-3 bg-paper px-3" : ""}`}>
                  <div className="flex gap-3.5">
                    <span className={`mt-0.5 grid size-7 shrink-0 place-items-center rounded-full ${g.tone}`}><Icon name={g.icon} className="size-4" /></span>
                    <div className="min-w-0 grow">
                      <h3 className="text-[1.375rem]">{f.title}</h3>
                      <p className="mt-1 max-w-prose">{f.detail}</p>
                      {f.needs.length > 0 && <Needs finding={f} data={data} onSave={onSave} onPolicy={onPolicy} saving={saving} />}
                      <div className="mt-3" onFocusCapture={() => onPick(f.id)} onClick={() => onPick(f.id)}>
                        <EvidenceSlips ids={f.evidence} evidence={a.evidence} />
                      </div>
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}

function Needs({ finding, data, onSave, onPolicy, saving }: {
  finding: Finding; data: Case; onSave: (f: Facts) => Promise<boolean>; onPolicy: (f: File) => void; saving: boolean;
}) {
  const [values, setValues] = useState<Record<string, string>>({});
  if ((finding.needs as string[]).includes("policy"))
    return (
      <label className="btn btn-main mt-3 focus-within:outline-3 focus-within:outline-offset-2 focus-within:outline-action">
        <Icon name="upload" />Add your policy
        <input type="file" accept=".pdf,.txt" className="sr-only" onChange={(e) => e.target.files?.[0] && onPolicy(e.target.files[0])} />
      </label>
    );
  const missing = finding.needs.filter((n) => data.facts[n] == null);
  const labels: Partial<Record<keyof Facts, string>> = { premium_due_date: "Renewal premium was due", premium_paid_date: "Renewal premium was paid" };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const given = Object.fromEntries(Object.entries(values).filter(([, v]) => v));
    void onSave({ ...data.facts, ...given } as Facts);
  };
  if (!missing.length) return null;
  return (
    <form onSubmit={submit} className="mt-3 flex flex-wrap items-end gap-3">
      {missing.map((n) => (
        <div key={n}>
          <label htmlFor={`need-${finding.id}-${n}`} className="block font-medium">{labels[n] ?? FIELDS.find((f) => f.key === n)?.label ?? n}</label>
          <input id={`need-${finding.id}-${n}`} type="date" className="field mt-1 w-48" value={values[n] ?? ""} onChange={(e) => setValues({ ...values, [n]: e.target.value })} />
        </div>
      ))}
      <button className="btn btn-main" disabled={saving || !missing.some((n) => values[n])}>{saving ? "Checking" : "Update result"}</button>
    </form>
  );
}
