import type { Comparison } from "./compare";
import type { Overview } from "./overview";

export interface Claim {
  text: string;
  sources: number[];
  warning: string | null;
}

export interface Passage {
  section: string;
  page: number | null;
  text: string;
}

/** The T5 backend sends plain text instead of statements with sources. */
export type Claims = Claim[] | string | null | undefined;

export interface Summary {
  title: string | null;
  authors?: string[];
  tldr?: Claims;
  /** From the T5 backend, instead of `tldr`. */
  abstract_summary?: Claims;
  problem?: Claims;
  contributions?: Claims;
  method?: Claims;
  results?: Claims;
  limitations?: Claims;
  sections?: { section_name: string; section_summary: Claims }[];
  important_equations?: {
    latex: string;
    explanation?: Claims;
    symbols?: { symbol: string; meaning: string }[];
    /** Where a PDF prints it, when a language model copied it from the page. */
    place?: { page: number; number: string };
  }[];
  passages?: Record<string, Passage>;
  truncated?: boolean;
  source_type?: string;
  source_url?: string | null;
  ocr_pages?: number[];
  /** How the equations of a PDF were read. */
  page_equations?: "read" | "failed" | "unsupported";
}

/** An error with a message that is meant for the reader. */
export class ApiError extends Error {}

// The same rule as in src/arxiv_client.py. Numbers in other links can look like an arXiv ID.
const ARXIV_ID = new RegExp(
  String.raw`(?:^|arxiv\.org/(?:abs|pdf|html|e-print|src)/|arxiv:\s*|10\.48550/arxiv\.)` +
    String.raw`(\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})(v\d+)?` +
    String.raw`(?:\.pdf)?/?(?:[?#].*|\s*\[[\w.-]+\])?$`,
  "i",
);

export function arxivId(text: string) {
  const found = text.trim().match(ARXIV_ID);
  return found ? found[1]! + (found[2] ?? "").toLowerCase() : null;
}

/** The website of a link that is not from arXiv, "a DOI", or null for other text. */
export function otherSource(text: string) {
  const link = text.trim();
  if (/^(doi:\s*|(https?:\/\/)?(dx\.)?doi\.org\/)?10\.\d{4,9}\/\S+$/i.test(link)) return "a DOI";
  const host = link.match(/^(?:https?:\/\/)?(?:www\.)?((?:[\w-]+\.)+[a-z]{2,})(?:[/?#:]|$)/i)?.[1]?.toLowerCase();
  return host && !/(^|\.)arxiv\.org$/.test(host) ? host : null;
}

export function fileProblem(file: File, maxMb: number) {
  if (!/\.(pdf|tex)$/i.test(file.name)) return "Choose a PDF or a .tex file.";
  if (file.size > maxMb * 1024 * 1024) return `Choose a file of at most ${maxMb} MB.`;
  return null;
}

async function send<T>(path: string, init: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, { method: "POST", ...init });
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError("SummarIQ cannot be reached. Check your connection and try again.");
  }
  const body = await response.json().catch(() => null);
  if (response.ok && body) return body as T;
  throw new ApiError(
    typeof body?.detail === "string"
      ? body.detail
      : "Something went wrong on our side. Please try again in a few minutes.",
  );
}

export function summarize(source: string | File, signal: AbortSignal) {
  if (source instanceof File) {
    const body = new FormData();
    body.append("file", source);
    return send<Summary>("/summarize", { body, signal });
  }
  return sendJson<Summary>("/summarize-arxiv", { paper: source }, signal);
}

function sendJson<T>(path: string, body: unknown, signal?: AbortSignal) {
  return send<T>(path, {
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
    signal,
  });
}

/** Each side is an arXiv link or ID, or an uploaded file. */
export function compare(first: string | File, second: string | File, signal: AbortSignal) {
  if (typeof first === "string" && typeof second === "string") {
    return sendJson<Comparison | Overview>("/compare-arxiv", { first, second }, signal);
  }
  const body = new FormData();
  for (const [name, side] of [["first", first], ["second", second]] as const) {
    body.append(typeof side === "string" ? name : `${name}_file`, side);
  }
  return send<Comparison | Overview>("/compare-files", { body, signal });
}

export function sendFeedback(feedback: { rating: number; name: string; comments: string; paper: string | null }) {
  return sendJson<unknown>("/feedback", feedback);
}

export interface Settings {
  /** False when no language model is connected. */
  summarizer: boolean;
  /** Where feedback goes instead of the form, or empty. */
  feedback_url: string;
  max_upload_mb: number;
  /** The text of a paper goes to Google Gemini. */
  uses_google: boolean;
  /** The language model is not offered in the visitor's country, so `summarizer` is false. */
  country_blocked: boolean;
  /** The country is looked up in a list that asks for a credit. */
  checks_country: boolean;
}

const DEFAULTS: Settings = {
  summarizer: true, feedback_url: "", max_upload_mb: 20, uses_google: false,
  country_blocked: false, checks_country: false,
};

export async function loadSettings(): Promise<Settings> {
  try {
    const response = await fetch("/api/settings", { signal: AbortSignal.timeout(5000) });
    if (response.ok) return { ...DEFAULTS, ...(await response.json()) };
  } catch {
    // The page still opens, and says what is wrong when it is used.
  }
  return DEFAULTS;
}

export function toClaims(value: Claims): Claim[] {
  if (!value) return [];
  return typeof value === "string" ? [{ text: value, sources: [], warning: null }] : value;
}
