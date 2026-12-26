import type { Span } from "./types";

export const rupees = (n: number) => `Rs ${n.toLocaleString("en-IN")}`;

export const day = (iso: string) =>
  new Date(`${iso.slice(0, 10)}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" });

export const percent = (x: number) => `${(x * 100).toFixed(1).replace(/\.0$/, "")}%`;

export function addMonths(iso: string, months: number): string {
  const [y, m, d] = iso.split("-").map(Number);
  const last = new Date(y, m - 1 + months + 1, 0).getDate();
  const at = new Date(y, m - 1 + months, Math.min(d, last));
  return `${at.getFullYear()}-${String(at.getMonth() + 1).padStart(2, "0")}-${String(at.getDate()).padStart(2, "0")}`;
}

/** Find a quoted sentence in the letter, ignoring differences in spacing. */
export function locate(quote: string, text: string): Span | null {
  const at: number[] = [];
  let squashed = "";
  for (let i = 0; i < text.length; i++) {
    if (!/\s/.test(text[i])) {
      squashed += text[i];
      at.push(i);
    }
  }
  const needle = quote.replace(/\s+/g, "");
  const found = needle ? squashed.indexOf(needle) : -1;
  return found < 0 ? null : { start: at[found], end: at[found + needle.length - 1] + 1 };
}
