import { useEffect, useState } from "react";
import { api } from "../api";
import { day, percent } from "../format";
import type { Evaluation } from "../types";
import { useTitle } from "../ui";

const STEPS = [
  ["Read both documents", "Text is pulled out of your files and the policy is split into its numbered clauses."],
  ["Name each reason", "A small language model turns every sentence into numbers, and a classifier we trained sorts it into one of 12 reasons insurers give, or none."],
  ["Check the clause they cite", "The reason is compared with every clause in your policy. If another clause fits it much better than the one cited, we flag it."],
  ["Apply the rules", "Dates and limits are worked out by ordinary code, not by a model, so the same facts always give the same result."],
  ["Write, then check", "The appeal is built from the findings. A separate checker rejects any figure, date or rule the evidence does not show."],
] as const;

function Bars({ title, note, rows }: { title: string; note: string; rows: { label: string; value: number; ours?: boolean }[] }) {
  return (
    <figure>
      <figcaption>
        <h3 className="text-2xl">{title}</h3>
        <p className="mt-1 text-soft">{note}</p>
      </figcaption>
      <dl className="mt-4 space-y-3">
        {rows.map((r) => (
          <div key={r.label} className="group" title={`${r.label}: ${percent(r.value)}`}>
            <dt className={r.ours ? "font-semibold" : ""}>{r.label}</dt>
            <dd className="mt-1 flex items-center gap-3">
              <span className="h-4 grow bg-track"><span className={`block h-full rounded-r ${r.ours ? "bg-action group-hover:bg-action-deep" : "bg-context group-hover:bg-soft"}`} style={{ width: percent(r.value) }} /></span>
              <span className={`w-14 text-right tabular-nums ${r.ours ? "font-semibold" : ""}`}>{percent(r.value)}</span>
            </dd>
          </div>
        ))}
      </dl>
    </figure>
  );
}

export function Method() {
  useTitle("How it works");
  const [e, setE] = useState<Evaluation | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    api.evaluation().then(setE, () => setFailed(true));
  }, []);
  return (
    <div className="mx-auto max-w-7xl px-4 pt-8 sm:px-8">
      <h1 className="max-w-4xl text-5xl sm:text-6xl">How Dobara reaches an answer, and how often it is wrong</h1>
      <ol className="mt-10 grid gap-x-10 gap-y-7 md:grid-cols-2 lg:grid-cols-3">
        {STEPS.map(([title, text], i) => (
          <li key={title}>
            <h2 className="text-2xl">{i + 1}. {title}</h2>
            <p className="mt-1">{text}</p>
          </li>
        ))}
      </ol>

      <section className="mt-20">
        <h2 className="text-4xl sm:text-5xl">What we measured</h2>
        {failed && <p className="mt-4">The results did not load. Refresh the page to try again.</p>}
        {!e && !failed && <p className="mt-4 text-soft">Loading results</p>}
        {e && (
          <>
            <p className="mt-3 max-w-3xl text-lg">
              Run on {day(e.date)}, on sentences kept apart from training. The test sentences are invented, written with AI help to sound like real letters.
              We had no access to real rejection letters, so expect real ones to be harder.
            </p>
            <div className="sheet mt-8 grid gap-x-14 gap-y-12 p-5 sm:p-9 lg:grid-cols-2">
              <Bars title="Naming the reason correctly"
                note={`${e.classifier.test} test sentences, 13 possible answers. The true figure is likely between ${percent(e.classifier.interval[0])} and ${percent(e.classifier.interval[1])}.`}
                rows={[{ label: "Dobara", value: e.classifier.accuracy, ours: true }, { label: "Word-matching baseline", value: e.classifier.baseline_accuracy }]} />
              <Bars title="Finding the right clause first time"
                note={`${e.search.queries} reasons searched against the ${e.search.clauses} clauses of our sample policy.`}
                rows={[{ label: "Dobara", value: e.search.ours, ours: true }, { label: "Keywords and meaning", value: e.search.hybrid }, { label: "Meaning only", value: e.search.dense }, { label: "Keywords only", value: e.search.bm25 }]} />
            </div>

            <div className="mt-12 overflow-x-auto">
              <table className="w-full min-w-[40rem] text-left">
                <caption className="mb-3 text-left text-2xl font-bold" style={{ fontStretch: "84%" }}>Can you rely on what it tells you?</caption>
                <thead><tr className="border-b-2 border-ink"><th className="py-2 pr-6 font-semibold">Test</th><th className="py-2 pr-6 font-semibold">Result</th><th className="py-2 font-semibold">What it means</th></tr></thead>
                <tbody className="align-top [&_td]:border-b [&_td]:border-line [&_td]:py-3 [&_td]:pr-6">
                  <tr><td>Correct citations wrongly flagged</td><td className="font-semibold whitespace-nowrap">{e.audit.false_accusations} of {e.audit.right_citations}</td><td>How often it would accuse an insurer that cited the right clause.</td></tr>
                  <tr><td>Wrong citations caught</td><td className="font-semibold">{percent(e.audit.caught)}</td><td>It says "unclear" for another {percent(e.audit.wrong_unclear)} and misses {percent(e.audit.missed)}.</td></tr>
                  <tr><td>Altered letters caught</td><td className="font-semibold whitespace-nowrap">{e.verifier.caught} of {e.verifier.tampered}</td><td>We planted wrong figures, dates and sources in good letters. These are the kinds of error the checker is built for. It cannot catch a wrong claim made without any figure, date or rule.</td></tr>
                  <tr><td>Good letters wrongly flagged</td><td className="font-semibold whitespace-nowrap">{e.verifier.false_alarms} of {e.verifier.clean}</td><td>Paragraphs with nothing wrong in them.</td></tr>
                  <tr><td>Answer found in the top three</td><td className="font-semibold whitespace-nowrap">{e.questions.found_in_top3} of {e.questions.answerable}</td><td>For questions the policy or rules do answer.</td></tr>
                  <tr><td>Off-topic questions refused</td><td className="font-semibold whitespace-nowrap">{e.questions.refused} of {e.questions.off_topic}</td><td>The weakest result here. It sometimes offers a clause when it should say nothing fits, so read the clause it shows.</td></tr>
                </tbody>
              </table>
            </div>

            <details className="mt-10 border-y border-line py-4">
              <summary className="min-h-8 text-xl font-semibold">The {e.classifier.errors.length} sentences it got wrong</summary>
              <ul className="mt-3 divide-y divide-line">
                {e.classifier.errors.map((x) => (
                  <li key={x.text} className="py-3">
                    <p className="font-serif">“{x.text}”</p>
                    <p className="mt-1 text-soft">Should be: {x.expected}. It said: {x.got}, {percent(x.confidence)} sure.</p>
                  </li>
                ))}
              </ul>
            </details>
            <details className="border-b border-line py-4">
              <summary className="min-h-8 text-xl font-semibold">Score for each reason</summary>
              <table className="mt-3 w-full max-w-2xl text-left">
                <thead><tr className="border-b border-ink"><th className="py-1.5 font-semibold">Reason</th><th className="py-1.5 text-right font-semibold">Test sentences</th><th className="py-1.5 text-right font-semibold">F1</th></tr></thead>
                <tbody>{e.classifier.per_class.map((c) => <tr key={c.label}><td className="py-1.5">{c.label}</td><td className="py-1.5 text-right tabular-nums">{c.n}</td><td className="py-1.5 text-right tabular-nums">{c.f1.toFixed(2)}</td></tr>)}</tbody>
              </table>
            </details>
          </>
        )}
      </section>

      <section className="mt-20 grid gap-x-16 gap-y-6 lg:grid-cols-[1fr_1.4fr]">
        <h2 className="text-4xl sm:text-5xl">What it cannot do</h2>
        <ul className="list-disc space-y-3 pl-5 text-lg">
          <li>It does not judge medical questions. If the insurer says you did not need to be in hospital, only your doctor can answer that.</li>
          <li>It knows the health insurance rules we read up to 26 December 2026. Points taken from news reports instead of the official text are marked.</li>
          <li>It reads English. Letters in other Indian languages are not supported yet.</li>
          <li>It cannot tell whether what a letter says is true. It only checks what follows from it.</li>
        </ul>
      </section>
    </div>
  );
}
