import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { api, mine } from "../api";
import type { Sample } from "../types";
import { useSlow, useToast } from "../ui";

export function useStartSample() {
  const [busy, setBusy] = useState<string | null>(null);
  const navigate = useNavigate();
  const toast = useToast();
  const start = async (key: string) => {
    setBusy(key);
    try {
      const { id } = await api.startSample(key);
      mine.add(id);
      navigate(`/case/${id}`);
    } catch (e) {
      toast((e as Error).message, "bad");
      setBusy(null);
    }
  };
  return { busy, start };
}

export function Samples() {
  const [samples, setSamples] = useState<Sample[] | null>(null);
  const [failed, setFailed] = useState(false);
  const { busy, start } = useStartSample();
  const slow = useSlow(!samples && !failed);

  useEffect(() => {
    api.samples().then(setSamples, () => setFailed(true));
  }, []);

  if (failed) return <p>The samples did not load. Refresh the page to try again.</p>;
  if (!samples)
    return <p className="text-soft">{slow ? "The server is waking up. This can take about a minute." : "Loading samples"}</p>;
  return (
    <ul className="divide-y divide-line border-y border-line">
      {samples.map((s) => (
        <li key={s.key} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 py-4">
          <div className="min-w-0 basis-64 grow">
            <h3 className="text-xl">{s.title}</h3>
            <p className="text-soft">{s.summary}</p>
          </div>
          <button type="button" className="btn btn-line" disabled={busy !== null} onClick={() => start(s.key)}>
            {busy === s.key ? "Opening" : "Try this letter"}
          </button>
        </li>
      ))}
    </ul>
  );
}
