import { useState, type FormEvent } from "react";
import { day, rupees } from "../format";
import { GROUNDS, type Case, type Facts } from "../types";
import { Icon } from "../ui";

type Key = keyof Facts;
export const FIELDS: { key: Key; label: string; kind: "text" | "date" | "money" }[] = [
  { key: "cover_start", label: "Cover first started", kind: "date" },
  { key: "admission_date", label: "Admitted to hospital", kind: "date" },
  { key: "letter_date", label: "Date of the letter", kind: "date" },
  { key: "diagnosis", label: "Diagnosis", kind: "text" },
  { key: "claimed_amount", label: "Amount claimed", kind: "money" },
  { key: "approved_amount", label: "Amount paid so far", kind: "money" },
  { key: "insurer", label: "Insurer", kind: "text" },
  { key: "claim_number", label: "Claim number", kind: "text" },
  { key: "policy_number", label: "Policy number", kind: "text" },
  { key: "patient", label: "Patient", kind: "text" },
  { key: "hospital", label: "Hospital", kind: "text" },
];
const PREMIUM: typeof FIELDS = [
  { key: "premium_due_date", label: "Renewal premium was due", kind: "date" },
  { key: "premium_paid_date", label: "Renewal premium was paid", kind: "date" },
];

export function parseMoney(raw: string): number | null | undefined {
  const digits = raw.replace(/rs\.?|₹|[,\s]/gi, "");
  if (!digits) return null;
  return /^\d{1,10}$/.test(digits) ? Number(digits) : undefined;
}

const show = (kind: string, v: unknown) => (v == null ? null : kind === "date" ? day(String(v)) : kind === "money" ? rupees(Number(v)) : String(v));

export function Details({ data, onSave, saving }: { data: Case; onSave: (f: Facts, grounds?: string[]) => Promise<boolean>; saving: boolean }) {
  const a = data.analysis!;
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [grounds, setGrounds] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const lapse = a.reasons.some((r) => r.ground === "policy_lapsed");
  const fields = lapse ? [...FIELDS.slice(0, 3), ...PREMIUM, ...FIELDS.slice(3)] : FIELDS;
  const now = [...new Set(a.reasons.map((r) => r.ground))];

  const open = () => {
    setDraft(Object.fromEntries(fields.map((f) => [f.key, data.facts[f.key] == null ? "" : String(data.facts[f.key])])));
    setGrounds(now);
    setError(null);
    setEditing(true);
  };
  const save = async (e: FormEvent) => {
    e.preventDefault();
    const facts = { ...data.facts } as Record<string, unknown>;
    for (const f of fields) {
      const raw = (draft[f.key] ?? "").trim();
      if (f.kind === "money") {
        const n = parseMoney(raw);
        if (n === undefined) return setError(`${f.label} should be a number, like 38,000.`);
        facts[f.key] = n;
      } else facts[f.key] = raw || null;
    }
    const changed = grounds.length !== now.length || grounds.some((g) => !now.includes(g));
    if (await onSave(facts as unknown as Facts, changed ? grounds : undefined)) setEditing(false);
  };

  if (!editing)
    return (
      <section aria-labelledby="details" className="sheet p-5 sm:p-6">
        <div className="flex items-center justify-between gap-4">
          <h3 id="details" className="text-xl">What we read from the letter</h3>
          <button type="button" className="link min-h-8 shrink-0" onClick={open}>Correct this</button>
        </div>
        <dl className="mt-4 grid gap-x-8 gap-y-3 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <dt className="text-soft">Reasons for refusing</dt>
            <dd className="font-medium">
              {a.reasons.length === 0 && "None found"}
              {now.map((g) => (
                <span key={g} className="block">
                  {GROUNDS[g]}
                  {a.reasons.some((r) => r.ground === g && r.needs_review) && <span className="font-normal text-soft">. We are not sure of this one, so check it.</span>}
                </span>
              ))}
            </dd>
          </div>
          {fields.filter((f) => data.facts[f.key] != null || f.key === "cover_start" || f.key === "admission_date").map((f) => (
            <div key={f.key}>
              <dt className="text-soft">{f.label}</dt>
              <dd className="font-medium break-words">
                {show(f.kind, data.facts[f.key]) ?? "Not in the letter"}
                {data.fact_sources[f.key]?.method === "user" && <span className="font-normal text-soft"> (entered by you)</span>}
              </dd>
            </div>
          ))}
        </dl>
      </section>
    );

  return (
    <form onSubmit={save} className="sheet p-5 sm:p-6" noValidate>
      <h3 className="text-xl">Correct what we read</h3>
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        {fields.map((f) => (
          <div key={f.key}>
            <label htmlFor={f.key} className="block font-medium">{f.label}</label>
            <input id={f.key} className="field mt-1" type={f.kind === "date" ? "date" : "text"} inputMode={f.kind === "money" ? "numeric" : undefined}
              value={draft[f.key] ?? ""} onChange={(e) => setDraft({ ...draft, [f.key]: e.target.value })} />
          </div>
        ))}
      </div>
      <fieldset className="mt-6">
        <legend className="font-medium">Reasons the insurer gave</legend>
        <div className="mt-2 grid gap-x-6 sm:grid-cols-2">
          {Object.entries(GROUNDS).map(([g, label]) => (
            <label key={g} htmlFor={`g-${g}`} className="flex min-h-10 items-center gap-2.5">
              <input id={`g-${g}`} type="checkbox" className="size-5 accent-action" checked={grounds.includes(g)}
                onChange={(e) => setGrounds(e.target.checked ? [...grounds, g] : grounds.filter((x) => x !== g))} />
              {label}
            </label>
          ))}
        </div>
      </fieldset>
      {data.analysis!.draft.written_by === "user" && (
        <p className="mt-5 flex gap-2 font-medium"><Icon name="alert" className="mt-0.5 size-5" />Checking again rewrites the appeal and replaces your edits to it.</p>
      )}
      {error && <p role="alert" className="mt-4 font-semibold text-letter-deep">{error}</p>}
      <div className="mt-5 flex gap-3">
        <button className="btn btn-main" disabled={saving}>{saving ? "Checking again" : "Save and check again"}</button>
        <button type="button" className="btn btn-line" onClick={() => setEditing(false)} disabled={saving}>Cancel</button>
      </div>
    </form>
  );
}
