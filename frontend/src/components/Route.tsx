import { useState, type FormEvent } from "react";
import { day } from "../format";
import type { Case, Facts, RouteStep } from "../types";
import { EvidenceSlips, Icon } from "../ui";

const STATE: Record<RouteStep["state"], string> = { done: "Done", now: "Do this now", later: "Later", closed: "Deadline passed" };

export function RouteSteps({ data, onSave, saving }: { data: Case; onSave: (f: Facts) => Promise<boolean>; saving: boolean }) {
  const a = data.analysis!;
  const [sent, setSent] = useState(data.facts.complaint_date ?? "");
  const [reply, setReply] = useState(data.facts.complaint_reply_date ?? "");
  const today = new Date().toISOString().slice(0, 10);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    void onSave({ ...data.facts, complaint_date: sent || null, complaint_reply_date: reply || null });
  };
  return (
    <div className="grid items-start gap-x-12 gap-y-8 lg:grid-cols-[minmax(0,1.6fr)_minmax(17rem,1fr)]">
      <ol>
        {a.route.map((s, i) => (
          <li key={s.title} className="relative flex gap-4 pb-9 last:pb-0 sm:gap-5">
            {i < a.route.length - 1 && <span className="absolute top-10 bottom-0 left-5 w-0.5 -translate-x-1/2 bg-line" aria-hidden="true" />}
            <span className={`grid size-10 shrink-0 place-items-center rounded-full text-lg font-bold ${s.state === "now" ? "bg-action text-white" : s.state === "done" ? "bg-policy" : s.state === "closed" ? "bg-letter" : "bg-track"}`}>
              {s.state === "done" ? <Icon name="check" /> : i + 1}
            </span>
            <div className="min-w-0 pt-1">
              <h3 className="text-2xl">{s.title}</h3>
              <p className="mt-0.5 font-semibold">
                {STATE[s.state]}
                {s.opens && s.state !== "done" && s.state !== "closed" && <span className="font-normal">. Opens {day(s.opens)}</span>}
                {s.due && s.state !== "done" && <span className="font-normal">. Last date {day(s.due)}</span>}
              </p>
              <p className="mt-1.5 max-w-prose">{s.detail}</p>
              {s.link && <a className="link mt-1.5 inline-block" href={s.link} target="_blank" rel="noreferrer">{s.link.includes("bima") ? "Open Bima Bharosa" : "Open the Ombudsman's website"}</a>}
              <div className="mt-3"><EvidenceSlips ids={s.evidence} evidence={a.evidence} /></div>
            </div>
          </li>
        ))}
      </ol>
      <form onSubmit={submit} className="sheet p-5 sm:p-6 lg:sticky lg:top-6">
        <h3 className="text-xl">Have you written to the insurer?</h3>
        <p className="mt-1 text-soft">Add the dates and we will work out your deadlines.</p>
        <label htmlFor="sent" className="mt-4 block font-medium">Date you sent your complaint</label>
        <input id="sent" type="date" max={today} className="field mt-1" value={sent} onChange={(e) => setSent(e.target.value)} />
        <label htmlFor="reply" className="mt-4 block font-medium">Date they replied, if they did</label>
        <input id="reply" type="date" max={today} className="field mt-1" value={reply} onChange={(e) => setReply(e.target.value)} />
        <button className="btn btn-main mt-5 w-full" disabled={saving}>{saving ? "Working out dates" : "Update deadlines"}</button>
      </form>
    </div>
  );
}
