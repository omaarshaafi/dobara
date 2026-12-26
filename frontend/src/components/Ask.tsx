import { useState, type FormEvent } from "react";
import { api } from "../api";
import type { Answer, Case } from "../types";
import { EvidenceCard, Icon, useToast } from "../ui";

const WITH_POLICY = ["How much is paid for cataract surgery?", "Do senior citizens pay a share of the claim?", "How soon must I report an emergency?"];
const RULES_ONLY = ["What is the time limit for going to the Ombudsman?", "How much can the Ombudsman award?"];

export function Ask({ data }: { data: Case }) {
  const [question, setQuestion] = useState("");
  const [log, setLog] = useState<{ q: string; a: Answer }[]>([]);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const ask = async (q: string) => {
    if (q.trim().length < 3) return;
    setBusy(true);
    try {
      const a = await api.ask(data.id, q.trim());
      setLog((l) => [{ q: q.trim(), a }, ...l]);
      setQuestion("");
    } catch (e) {
      toast((e as Error).message, "bad");
    } finally {
      setBusy(false);
    }
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    void ask(question);
  };
  return (
    <div className="max-w-3xl">
      <form onSubmit={submit}>
        <label htmlFor="q" className="text-2xl font-bold" style={{ fontStretch: "84%" }}>
          {data.clauses.length ? "Ask about your policy or the rules" : "Ask about the rules"}
        </label>
        <p className="mt-1 text-soft">
          {data.clauses.length ? "Answers come only from your policy and the rules we hold. If neither covers it, we say so."
            : "You have not added a policy, so answers come only from the rules we hold."}
        </p>
        <div className="mt-3 flex flex-col gap-3 sm:flex-row">
          <input id="q" className="field grow" value={question} maxLength={500} onChange={(e) => setQuestion(e.target.value)} autoComplete="off" />
          <button className="btn btn-main" disabled={busy || question.trim().length < 3}>{busy ? "Looking" : "Ask"}</button>
        </div>
      </form>
      {!log.length && (
        <ul className="mt-4 flex flex-col items-start gap-1">
          {(data.clauses.length ? WITH_POLICY : RULES_ONLY).map((q) => (
            <li key={q}><button type="button" className="link min-h-9 text-left" disabled={busy} onClick={() => ask(q)}>{q}</button></li>
          ))}
        </ul>
      )}
      <div aria-live="polite" className="mt-8 space-y-10">
        {log.map(({ q, a }, i) => (
          <article key={log.length - i}>
            <h3 className="text-2xl">{q}</h3>
            {a.answered ? <p className="mt-2 text-lg">{a.text}</p>
              : <p className="mt-2 flex gap-2.5 text-lg"><Icon name="question" className="mt-1 size-5" />{a.text}</p>}
            {a.answered && <div className="mt-3 space-y-2">{a.evidence.slice(0, 2).map((e) => <EvidenceCard key={e.id} e={e} />)}</div>}
          </article>
        ))}
      </div>
    </div>
  );
}
