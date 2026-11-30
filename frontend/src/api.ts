import type { Analysis, FollowUp, Health, Preset, Sample } from "./types";

const KEY = "scene.geminiKey";

export function storedKey(): string {
  return sessionStorage.getItem(KEY) ?? "";
}

export function saveKey(value: string): void {
  const trimmed = value.trim();
  if (trimmed) sessionStorage.setItem(KEY, trimmed);
  else sessionStorage.removeItem(KEY);
}

async function fail(response: Response): Promise<never> {
  let detail = `Request failed (${response.status}).`;
  try {
    const payload = await response.json();
    if (typeof payload.detail === "string") detail = payload.detail;
  } catch {
    /* The body was not JSON. */
  }
  throw new Error(detail);
}

function headers(): Record<string, string> {
  const key = storedKey();
  return key ? { "X-Gemini-Key": key } : {};
}

export async function getHealth(): Promise<Health> {
  const response = await fetch("/api/health");
  if (!response.ok) await fail(response);
  return response.json();
}

export async function getSamples(): Promise<Sample[]> {
  const response = await fetch("/api/samples");
  if (!response.ok) await fail(response);
  return response.json();
}

export async function analyze(options: {
  preset: Preset;
  sampleId?: string;
  file?: File;
}): Promise<Analysis> {
  const body = new FormData();
  body.set("preset", options.preset);
  if (options.sampleId) body.set("sample_id", options.sampleId);
  if (options.file) body.set("video", options.file);
  const response = await fetch("/api/analyze", { method: "POST", body, headers: headers() });
  if (!response.ok) await fail(response);
  return response.json();
}

export async function analyzeRtsp(options: {
  url: string;
  preset: Preset;
  seconds: number;
}): Promise<Analysis> {
  const response = await fetch("/api/rtsp", {
    method: "POST",
    headers: { "Content-Type": "application/json", ...headers() },
    body: JSON.stringify(options),
  });
  if (!response.ok) await fail(response);
  return response.json();
}

export async function askFollowUp(analysisId: string, question: string): Promise<FollowUp> {
  const response = await fetch("/api/followup", {
    method: "POST",
    headers: { "Content-Type": "application/json", ...headers() },
    body: JSON.stringify({ analysis_id: analysisId, question }),
  });
  if (!response.ok) await fail(response);
  return response.json();
}

export function stampToSeconds(value: string): number {
  const parts = value.split(":").map(Number);
  if (parts.length === 2 && parts.every((part) => Number.isFinite(part))) {
    return parts[0] * 60 + parts[1];
  }
  return 0;
}

export function formatWait(ms: number): string {
  return `${(ms / 1000).toFixed(1)}s`;
}

export function formatTokens(total: number | null): string | null {
  if (total == null) return null;
  if (total >= 1000) return `${(total / 1000).toFixed(1)}k tokens`;
  return `${total} tokens`;
}
