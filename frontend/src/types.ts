export type Preset = "general" | "safety" | "retail";

export interface Sample {
  id: string;
  title: string;
  blurb: string;
  credit: string;
  media_url: string;
}

export interface Health {
  ok: boolean;
  model: string;
  gemini_configured: boolean;
  rtsp_enabled: boolean;
  max_clip_seconds: number;
  session_ttl_seconds: number;
}

export interface Entity {
  name: string;
  kind: string;
  detail: string;
}

export interface SceneEvent {
  start: string;
  end: string;
  label: string;
  detail: string;
}

export interface Flag {
  severity: "info" | "watch" | "alert";
  label: string;
  detail: string;
}

export interface SceneReport {
  headline: string;
  narrative: string;
  setting: string;
  entities: Entity[];
  events: SceneEvent[];
  flags: Flag[];
}

export interface Usage {
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
}

export interface Analysis {
  analysis_id: string;
  clip_url: string;
  model: string;
  preset: Preset;
  preset_label: string;
  latency_ms: number;
  trimmed: boolean;
  duration_sec: number;
  usage: Usage;
  report: SceneReport;
}

export interface Moment {
  time: string;
  note: string;
}

export interface FollowUp {
  answer: string;
  moments: Moment[];
  latency_ms: number;
  usage: Usage;
}
