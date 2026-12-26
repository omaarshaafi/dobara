export type Source = "letter" | "policy" | "rule" | "facts";

export interface Span { start: number; end: number }
export interface Clause { ref: string; title: string; text: string; page: number }

export interface Facts {
  insurer: string | null;
  claim_number: string | null;
  policy_number: string | null;
  patient: string | null;
  diagnosis: string | null;
  hospital: string | null;
  cover_start: string | null;
  admission_date: string | null;
  letter_date: string | null;
  claimed_amount: number | null;
  approved_amount: number | null;
  accident: boolean | null;
  premium_due_date: string | null;
  premium_paid_date: string | null;
  complaint_date: string | null;
  complaint_reply_date: string | null;
}

export interface FactSource { quote: string; span: Span | null; method: "pattern" | "claude" | "user" }

export interface Reason {
  ground: string;
  label: string;
  sentence: string;
  span: Span | null;
  confidence: number;
  needs_review: boolean;
}

export interface Citation {
  raw: string;
  ref: string;
  span: Span | null;
  verdict: "supports" | "mismatch" | "not_found" | "unclear" | "no_policy";
  explanation: string;
  clause: Clause | null;
  better_clause: Clause | null;
}

export interface Evidence {
  id: string;
  source: Source;
  label: string;
  text: string;
  url: string | null;
  checked: "official" | "reported" | null;
  clause_ref: string | null;
  page: number | null;
}

export interface Finding {
  id: string;
  title: string;
  detail: string;
  stance: "you" | "insurer" | "ask";
  kind: "substance" | "process";
  strength: "strong" | "moderate";
  evidence: string[];
  needs: (keyof Facts)[];
}

export interface RouteStep {
  title: string;
  detail: string;
  state: "done" | "now" | "later" | "closed";
  opens: string | null;
  due: string | null;
  evidence: string[];
  link: string | null;
}

export interface Timeline {
  start: string;
  event: string;
  months: number;
  markers: { label: string; months: number; passed: boolean; source: "policy" | "rule" }[];
}

export interface Paragraph { text: string; cites: string[] }
export interface Check { paragraph: number; ok: boolean; problem: string | null }

export interface Draft {
  subject: string;
  paragraphs: Paragraph[];
  checks: Check[];
  attach: string[];
  written_by: "rules" | "claude" | "user";
}

export interface Analysis {
  reasons: Reason[];
  citations: Citation[];
  findings: Finding[];
  evidence: Evidence[];
  verdict: { level: "strong" | "arguable" | "weak" | "incomplete"; headline: string; summary: string };
  route: RouteStep[];
  timeline: Timeline | null;
  draft: Draft;
}

export interface Case {
  id: string;
  title: string;
  status: "processing" | "ready" | "failed";
  stage: string;
  error: string | null;
  created_at: string;
  expires_at: string;
  sample: string | null;
  letter_text: string;
  letter_name: string;
  policy_name: string | null;
  clauses: Clause[];
  facts: Facts;
  fact_sources: Record<string, FactSource>;
  used_claude: boolean;
  warnings: string[];
  analysis: Analysis | null;
}

export interface Answer {
  answered: boolean;
  text: string;
  evidence: Evidence[];
  method: "extract" | "claude" | "abstain";
  confidence: number;
}

export interface Sample { key: string; title: string; summary: string }

export interface Evaluation {
  date: string;
  classifier: {
    train: number; test: number; classes: number; accuracy: number; interval: [number, number]; macro_f1: number;
    baseline_accuracy: number; confident_share: number; confident_accuracy: number;
    per_class: { label: string; f1: number; n: number }[];
    errors: { text: string; expected: string; got: string; confidence: number }[];
  };
  search: { queries: number; clauses: number; interval: [number, number]; bm25: number; dense: number; hybrid: number; ours: number };
  audit: { right_citations: number; wrong_citations: number; false_accusations: number; caught: number; wrong_unclear: number; missed: number };
  questions: { answerable: number; found_in_top3: number; off_topic: number; refused: number };
  verifier: { clean: number; false_alarms: number; tampered: number; caught: number; by_kind: { label: string; n: number; caught: number }[] };
}

export const GROUNDS: Record<string, string> = {
  ped_nondisclosure: "Illness not disclosed when buying",
  ped_waiting: "Pre-existing disease waiting period",
  specific_waiting: "Waiting period for a listed disease",
  initial_waiting: "First 30 days of the policy",
  not_necessary: "Hospital stay not medically necessary",
  excluded_treatment: "Treatment excluded by the policy",
  unproven_treatment: "Unproven or experimental treatment",
  documents_missing: "Documents not submitted",
  late_intimation: "Insurer told too late",
  policy_lapsed: "Policy lapsed or not in force",
  deduction: "Amount cut by a limit or deduction",
  facility: "Hospital or length of stay does not qualify",
};
