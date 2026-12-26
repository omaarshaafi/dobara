import { useEffect, useState } from "react";
import { Link } from "react-router";
import { api, ApiError, mine } from "../api";
import { rupees } from "../format";
import type { Case } from "../types";
import { Icon, useSlow, useTitle, useToast } from "../ui";

const VERDICT = { strong: ["Strong", "bg-policy"], arguable: ["Worth contesting", "bg-rule"], weak: ["Insurer looks right", "bg-letter"], incomplete: ["Needs a detail", "bg-wash"] } as const;

function left(iso: string): string {
  const hours = Math.floor((Date.parse(iso) - Date.now()) / 3_600_000);
  return hours < 1 ? "deleted within the hour" : `deleted in ${hours} ${hours === 1 ? "hour" : "hours"}`;
}

export function Cases() {
  useTitle("My cases");
  const [cases, setCases] = useState<Case[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const slow = useSlow(!cases && !error);
  const toast = useToast();

  useEffect(() => {
    let live = true;
    void Promise.all(mine.list().map(async (id) => {
      try {
        return await api.get(id);
      } catch (e) {
        if ((e as ApiError).status === 404) {
          mine.drop(id);
          return null;
        }
        throw e;
      }
    })).then((all) => live && setCases(all.filter((c): c is Case => c !== null)), (e: Error) => live && setError(e.message));
    return () => { live = false; };
  }, []);

  const remove = async (id: string) => {
    try {
      await api.remove(id);
      mine.drop(id);
      setCases((c) => c && c.filter((x) => x.id !== id));
      toast("Case deleted.");
    } catch (e) {
      toast((e as Error).message, "bad");
    }
  };

  return (
    <div className="mx-auto max-w-5xl px-4 pt-8 sm:px-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h1 className="text-5xl">My cases</h1>
        {cases && cases.length > 0 && <Link to="/check" className="btn btn-main">Check another claim</Link>}
      </div>
      {error && <p role="alert" className="mt-8">{error}</p>}
      {!cases && !error && <p className="mt-8 text-soft">{slow ? "The server is waking up. This can take about a minute." : "Loading your cases"}</p>}
      {cases?.length === 0 && (
        <div className="mt-8 max-w-prose">
          <p className="text-lg">No cases here yet. Cases you check on this device appear here until they are deleted after 24 hours.</p>
          <Link to="/check" className="btn btn-main mt-5">Check a claim</Link>
        </div>
      )}
      {cases && cases.length > 0 && (
        <ul className="mt-8 divide-y divide-line border-y border-line">
          {cases.map((c) => {
            const v = c.analysis ? VERDICT[c.analysis.verdict.level] : c.status === "failed" ? (["Could not be checked", "bg-track"] as const) : (["Being checked", "bg-track"] as const);
            return (
              <li key={c.id} className="flex items-center gap-4 py-4">
                <Link to={`/case/${c.id}`} className="group grid min-w-0 grow gap-x-6 gap-y-1 sm:grid-cols-[1fr_auto] sm:items-center">
                  <span className="min-w-0">
                    <span className="block truncate text-xl font-semibold group-hover:underline">{c.facts.diagnosis ?? c.title}{c.sample && <span className="font-normal text-soft"> (sample)</span>}</span>
                    <span className="block text-soft">{[c.facts.insurer, c.facts.claimed_amount != null ? rupees(c.facts.claimed_amount) : null, left(c.expires_at)].filter(Boolean).join(", ")}</span>
                  </span>
                  <span className={`w-fit rounded-sm px-2.5 py-1 font-medium ${v[1]}`}>{v[0]}</span>
                </Link>
                <button type="button" className="grid size-11 shrink-0 place-items-center rounded-md hover:bg-track" aria-label={`Delete ${c.facts.diagnosis ?? c.title}`} onClick={() => remove(c.id)}><Icon name="trash" /></button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
