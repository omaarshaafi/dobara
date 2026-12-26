import { addMonths, day } from "../format";
import type { Timeline as Data } from "../types";

/** How long you were covered, against each limit that matters. All bars share one scale in months. */
export function Timeline({ data }: { data: Data }) {
  const max = Math.max(data.months, ...data.markers.map((m) => m.months)) * 1.12;
  const width = (m: number) => `${(m / max) * 100}%`;
  return (
    <figure className="sheet p-5 sm:p-6">
      <figcaption>
        <h3 className="text-xl">How long you had been covered</h3>
        <p className="text-soft">Months from {day(data.start)} to your admission on {day(data.event)}</p>
      </figcaption>
      <div className="relative mt-5">
        <Row label="Your continuous cover" value={`${data.months} months`} width={width(data.months)} own />
        {data.markers.map((m) => {
          const date = day(addMonths(data.start, m.months));
          return (
            <Row key={m.label} label={m.label} width={width(m.months)}
              value={`${m.months} months`} note={m.passed ? `Reached on ${date}, before you were admitted` : `Not reached until ${date}`} />
          );
        })}
        <div className="pointer-events-none absolute inset-y-0 border-l-[1.5px] border-dashed border-soft" style={{ left: width(data.months) }} aria-hidden="true" />
      </div>
    </figure>
  );
}

function Row({ label, value, width, note, own }: { label: string; value: string; width: string; note?: string; own?: boolean }) {
  return (
    <div className="group mt-4 first:mt-0">
      <p className="relative z-10 w-fit bg-paper pr-2 leading-snug">
        <span className="font-semibold">{label}</span>, {value}
      </p>
      <div className="mt-1.5 h-3 bg-track">
        <div className={`h-full rounded-r ${own ? "bg-action" : "bg-context group-hover:bg-soft"}`} style={{ width }} />
      </div>
      {note && <p className="relative z-10 mt-1 w-fit bg-paper pr-2 text-[0.9375rem] text-soft">{note}</p>}
    </div>
  );
}
