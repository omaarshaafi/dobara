import type { Answer, Case, Draft, Evaluation, Facts, Paragraph, Sample } from "./types";

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch {
    throw new ApiError("Could not reach the server. Check your connection and try again.", 0);
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const detail = typeof body?.detail === "string" ? body.detail : "Something went wrong. Try again.";
    throw new ApiError(detail, response.status);
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  health: () => call<{ ok: boolean; claude: boolean }>("/health"),
  samples: () => call<Sample[]>("/samples"),
  startSample: (key: string) => call<{ id: string }>(`/samples/${key}`, { method: "POST" }),
  create: (form: FormData) => call<{ id: string }>("/cases", { method: "POST", body: form }),
  get: (id: string) => call<Case>(`/cases/${id}`),
  remove: (id: string) => call<void>(`/cases/${id}`, { method: "DELETE" }),
  facts: (id: string, facts: Facts, grounds?: string[]) => call<Case>(`/cases/${id}/facts`, json("PUT", { facts, grounds })),
  addPolicy: (id: string, file: File) => {
    const form = new FormData();
    form.append("policy", file);
    return call<{ id: string }>(`/cases/${id}/policy`, { method: "POST", body: form });
  },
  draft: (id: string, subject: string, paragraphs: Paragraph[]) =>
    call<Draft>(`/cases/${id}/draft`, json("PUT", { subject, paragraphs })),
  ask: (id: string, question: string) => call<Answer>(`/cases/${id}/ask`, json("POST", { question })),
  evaluation: () => call<Evaluation>("/evaluation"),
  docxUrl: (id: string) => `/api/cases/${id}/appeal.docx`,
};

// Case ids are the only thing kept in the browser. The case itself stays on the server until it expires.
const KEY = "dobara.cases";

export const mine = {
  list(): string[] {
    try {
      const ids = JSON.parse(localStorage.getItem(KEY) ?? "[]");
      return Array.isArray(ids) ? ids.filter((x) => typeof x === "string") : [];
    } catch {
      return [];
    }
  },
  save(ids: string[]) {
    try {
      localStorage.setItem(KEY, JSON.stringify(ids.slice(0, 30)));
    } catch {
      /* Private browsing can refuse storage. The case link still works. */
    }
  },
  add(id: string) {
    this.save([id, ...this.list().filter((x) => x !== id)]);
  },
  drop(id: string) {
    this.save(this.list().filter((x) => x !== id));
  },
};
