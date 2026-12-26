import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { api, ApiError, mine } from "../api";
import { Appeal } from "../components/Appeal";
import { Ask } from "../components/Ask";
import { Details } from "../components/Details";
import { Findings } from "../components/Findings";
import { Letter } from "../components/Letter";
import { RouteSteps } from "../components/Route";
import { Timeline } from "../components/Timeline";
import { rupees } from "../format";
import type { Case, Draft, Facts } from "../types";
import { Icon, Notice, useSlow, useTitle, useToast } from "../ui";

const STAGES = [
  "Reading the letter",
  "Reading your policy, clause by clause",
  "Finding the reasons for rejection",
  "Checking the clauses the insurer cites",
  "Testing the reasons against IRDAI's rules",
  "Writing your appeal",
];
const TABS = [["result", "Result"], ["appeal", "Appeal letter"], ["send", "Where to send it"], ["ask", "Ask a question"]] as const;

export function CasePage() {
  const { id = "" } = useParams();
  const [data, setData] = useState<Case | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [dirty, setDirty] = useState(false);
  const accept = useCallback((c: Case) => {
    setData(c);
    setDraft(c.analysis?.draft ?? null);
    setDirty(false);
  }, []);
  useTitle(data?.status === "ready" ? data.title : "Checking your claim");

  const processing = !data || data.status === "processing";
  useEffect(() => {
    if (!processing) return;
    let live = true;
    let timer: ReturnType<typeof setTimeout>;
    let misses = 0;
    let wait = 500;
    const poll = async () => {
      try {
        const next = await api.get(id);
        if (!live) return;
        misses = 0;
        accept(next);
        if (next.status === "processing") timer = setTimeout(poll, (wait = Math.min(wait * 1.2, 2500)));
      } catch (e) {
        if (!live) return;
        const err = e as ApiError;
        if (err.status === 404 || ++misses > 5) {
          if (err.status === 404) mine.drop(id);
          setError(err);
        } else timer = setTimeout(poll, 2000);
      }
    };
    void poll();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [id, processing, accept]);

  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    addEventListener("beforeunload", warn);
    return () => removeEventListener("beforeunload", warn);
  }, [dirty]);

  if (error)
    return (
      <Message title={error.status === 404 ? "This case is gone" : "We could not load this case"}>
        <p className="mt-3">{error.status === 404 ? "Cases are deleted after 24 hours, or when someone with the link deletes them." : error.message}</p>
        <Link to="/check" className="btn btn-main mt-6">Check a claim</Link>
      </Message>
    );
  if (processing) return <Progress data={data} />;
  if (data.status === "failed" || !data.analysis || !draft)
    return (
      <Message title="We could not check this claim">
        <p className="mt-3 max-w-prose">{data.error ?? "Something went wrong. Try again."}</p>
        <Link to="/check" className="btn btn-main mt-6">Try again</Link>
      </Message>
    );
  return <Ready data={data} accept={accept} draft={draft} setDraft={setDraft} dirty={dirty} setDirty={setDirty} />;
}

function Message({ title, children }: { title: string; children: React.ReactNode }) {
  return <div className="mx-auto max-w-7xl px-4 py-16 sm:px-8"><h1 className="text-4xl sm:text-5xl">{title}</h1>{children}</div>;
}

function Progress({ data }: { data: Case | null }) {
  const slow = useSlow(!data);
  const stages = data && !data.policy_name ? STAGES.filter((s) => !s.includes("policy")) : STAGES;
  const at = data ? Math.max(0, stages.indexOf(data.stage)) : -1;
  return (
    <Message title="Checking your claim">
      <ol className="mt-8 max-w-xl space-y-3 text-xl" aria-live="polite">
        {stages.map((s, i) => (
          <li key={s} className={`flex items-center gap-3 ${i > at ? "text-soft" : i === at ? "font-semibold" : ""}`} aria-current={i === at ? "step" : undefined}>
            <span className={`grid size-7 place-items-center rounded-full ${i < at ? "bg-policy" : i === at ? "animate-pulse bg-action" : "bg-track"}`}>
              {i < at && <Icon name="check" className="size-4" />}
            </span>
            {s}
          </li>
        ))}
      </ol>
      {slow ? <p className="mt-8 font-medium">The server is waking up. This can take about a minute.</p>
        : <p className="mt-8 text-soft">A long policy can take a minute or two. You can leave this page and come back from My cases.</p>}
    </Message>
  );
}

function Ready({ data, accept, draft, setDraft, dirty, setDirty }: {
  data: Case; accept: (c: Case) => void; draft: Draft; setDraft: (d: Draft) => void; dirty: boolean; setDirty: (d: boolean) => void;
}) {
  const a = data.analysis!;
  const [params, setParams] = useSearchParams();
  const tab = TABS.find(([k]) => k === params.get("view"))?.[0] ?? "result";
  const [active, setActive] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [showLetter, setShowLetter] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const toast = useToast();
  const navigate = useNavigate();

  const save = async (facts: Facts, grounds?: string[]): Promise<boolean> => {
    if (dirty) {
      toast("Save your changes to the letter first.", "bad");
      return false;
    }
    setSaving(true);
    try {
      accept(await api.facts(data.id, facts, grounds));
      setActive(null);
      toast("Result updated.");
      return true;
    } catch (e) {
      toast((e as Error).message, "bad");
      return false;
    } finally {
      setSaving(false);
    }
  };
  const addPolicy = async (file: File) => {
    try {
      await api.addPolicy(data.id, file);
      accept({ ...data, status: "processing", stage: "Reading your policy, clause by clause", policy_name: file.name });
    } catch (e) {
      toast((e as Error).message, "bad");
    }
  };
  const remove = async () => {
    try {
      await api.remove(data.id);
      mine.drop(data.id);
      setDirty(false);
      toast("Case deleted.");
      navigate("/cases");
    } catch (e) {
      toast((e as Error).message, "bad");
    }
  };
  const pick = (finding: string) => {
    setActive(finding);
    document.getElementById(`finding-${finding}`)?.scrollIntoView({ block: "nearest" });
  };
  const line = [data.facts.diagnosis, data.facts.claimed_amount != null ? rupees(data.facts.claimed_amount) : null].filter(Boolean).join(", ");
  const tone = { strong: "slip-policy", arguable: "slip-rule", weak: "slip-letter", incomplete: "slip-facts" }[a.verdict.level];

  return (
    <div className="mx-auto max-w-7xl px-4 pt-4 sm:px-8">
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1">
        <p className="text-lg"><span className="font-semibold">{line || data.title}</span>{data.sample && <span className="text-soft"> (sample)</span>}</p>
        {confirming ? (
          <p className="flex items-center gap-4">
            <span>Delete this case for good?</span>
            <button type="button" className="link min-h-9" onClick={remove}>Delete</button>
            <button type="button" className="link min-h-9" onClick={() => setConfirming(false)}>Keep</button>
          </p>
        ) : (
          <button type="button" className="inline-flex min-h-9 items-center gap-1.5 font-medium hover:underline" onClick={() => setConfirming(true)}><Icon name="trash" className="size-4.5" />Delete case</button>
        )}
      </div>

      <div className={`${tone} mt-2 px-5 py-6 sm:px-8 sm:py-7`}>
        <h1 className="text-4xl sm:text-5xl">{a.verdict.headline}</h1>
        <p className="mt-2 max-w-3xl text-lg sm:text-xl">{a.verdict.summary}</p>
      </div>

      <nav aria-label="Case" className="mt-5 flex gap-x-7 overflow-x-auto border-b border-line">
        {TABS.map(([key, label]) => (
          <button key={key} type="button" aria-current={tab === key ? "page" : undefined}
            onClick={() => setParams(key === "result" ? {} : { view: key }, { replace: true, preventScrollReset: true })}
            className={`min-h-12 shrink-0 border-b-4 text-lg font-semibold ${tab === key ? "border-action" : "border-transparent text-soft hover:text-ink"}`}>
            {label}
          </button>
        ))}
      </nav>

      <div className="mt-8">
        {data.warnings.map((w) => <div key={w} className="mb-6"><Notice>{w}</Notice></div>)}
        {tab === "result" && (
          <div className="grid items-start gap-x-12 gap-y-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
            <div className="lg:sticky lg:top-6">
              <button type="button" className="btn btn-line w-full lg:hidden" aria-expanded={showLetter} onClick={() => setShowLetter(!showLetter)}>
                {showLetter ? "Hide the letter" : "Show the letter with our marks"}
              </button>
              <div className={`mt-3 lg:mt-0 lg:block ${showLetter ? "" : "hidden"}`}><Letter data={data} active={active} onPick={pick} /></div>
            </div>
            <div className="space-y-9">
              <Findings data={data} active={active} onPick={setActive} onSave={save} onPolicy={addPolicy} saving={saving} />
              {a.timeline && <Timeline data={a.timeline} />}
              <Details data={data} onSave={save} saving={saving} />
              <button type="button" className="btn btn-main min-h-13 px-6 text-xl" onClick={() => { setParams({ view: "appeal" }); window.scrollTo(0, 0); }}>
                {a.verdict.level === "weak" ? "See what you can still ask for" : "Read your appeal letter"}
              </button>
            </div>
          </div>
        )}
        {tab === "appeal" && (
          <>
            {a.verdict.level === "weak" && <div className="mb-6"><Notice>This letter does not claim the insurer is wrong, because the evidence does not show that. It asks for a review and the full reasons.</Notice></div>}
            <Appeal data={data} draft={draft} setDraft={setDraft} dirty={dirty} setDirty={setDirty} />
          </>
        )}
        {tab === "send" && <RouteSteps data={data} onSave={save} saving={saving} />}
        {tab === "ask" && <Ask data={data} />}
      </div>
    </div>
  );
}
