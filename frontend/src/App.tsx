import { FormEvent, useEffect, useRef, useState } from "react";
import {
  analyze,
  analyzeRtsp,
  askFollowUp,
  formatTokens,
  formatWait,
  getHealth,
  getSamples,
  saveKey,
  stampToSeconds,
  storedKey,
} from "./api";
import type { Analysis, FollowUp, Health, Preset, Sample } from "./types";

const PRESETS: { id: Preset; label: string; hint: string; detail: string }[] = [
  {
    id: "general",
    label: "General",
    hint: "Place, people, and what they do.",
    detail:
      "Describes the place, who is in it, and what they do. Flags appear only for something unusual or unsafe.",
  },
  {
    id: "safety",
    label: "Workplace safety",
    hint: "Protection, machinery, and paths.",
    detail:
      "Reads the clip as a workplace. Looks for protective equipment, machinery, vehicles, and walking paths. Flags missing protection, someone near moving equipment, a blocked path, or a slip or fall risk.",
  },
  {
    id: "retail",
    label: "Retail floor",
    hint: "Staff, customers, and merchandise.",
    detail:
      "Reads the clip as a shop floor. Looks for staff, customers, merchandise, counters, and handoffs. Flags unattended goods, a crowded queue, or a handoff that looks incomplete.",
  },
];

function isUsageLimit(message: string): boolean {
  return /quota|hourly limit|usage limit/i.test(message);
}

function formatClock(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  return `${String(Math.floor(whole / 60)).padStart(2, "0")}:${String(whole % 60).padStart(2, "0")}`;
}

export function App() {
  const videoRef = useRef<HTMLVideoElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [samples, setSamples] = useState<Sample[]>([]);
  const [preset, setPreset] = useState<Preset>("general");
  const [sampleId, setSampleId] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [followUps, setFollowUps] = useState<FollowUp[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState<"read" | "ask" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [now, setNow] = useState(0);
  const [keyOpen, setKeyOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [apiKey, setApiKey] = useState(() => storedKey());
  const keyInputRef = useRef<HTMLInputElement>(null);
  const [rtspUrl, setRtspUrl] = useState("");
  const [rtspSeconds, setRtspSeconds] = useState(10);
  const [lensHover, setLensHover] = useState<Preset | null>(null);

  useEffect(() => {
    getHealth().then(setHealth).catch(() => setError("The local server is not responding."));
    getSamples().then(setSamples).catch(() => undefined);
  }, []);

  const selected = PRESETS.find((item) => item.id === preset) ?? PRESETS[0];
  const videoSrc = analysis?.clip_url ?? preview;
  const credit = samples.find((item) => item.id === sampleId)?.credit;
  const hasClip = Boolean(sampleId || file);
  const serverReady = Boolean(health?.gemini_configured || storedKey());

  function showPreview(next: string | null) {
    setPreview((current) => {
      if (current?.startsWith("blob:")) URL.revokeObjectURL(current);
      return next;
    });
  }

  function chooseSample(sample: Sample) {
    setSampleId(sample.id);
    setFile(null);
    setAnalysis(null);
    setFollowUps([]);
    setError(null);
    showPreview(sample.media_url);
    if (fileRef.current) fileRef.current.value = "";
  }

  function chooseFile(next: File | null) {
    setFile(next);
    setSampleId(null);
    setAnalysis(null);
    setFollowUps([]);
    setError(null);
    if (!next) {
      showPreview(null);
      return;
    }
    showPreview(URL.createObjectURL(next));
  }

  async function readScene() {
    setBusy("read");
    setError(null);
    setCopied(false);
    try {
      const result = sampleId
        ? await analyze({ preset, sampleId })
        : file
          ? await analyze({ preset, file })
          : null;
      if (!result) return;
      setAnalysis(result);
      setFollowUps([]);
      showPreview(result.clip_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "The read failed.");
    } finally {
      setBusy(null);
    }
  }

  async function readStream(event: FormEvent) {
    event.preventDefault();
    setBusy("read");
    setError(null);
    try {
      const result = await analyzeRtsp({ url: rtspUrl.trim(), preset, seconds: rtspSeconds });
      setSampleId(null);
      setFile(null);
      setAnalysis(result);
      setFollowUps([]);
      showPreview(result.clip_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "The stream could not be read.");
    } finally {
      setBusy(null);
    }
  }

  async function submitQuestion(event: FormEvent) {
    event.preventDefault();
    if (!analysis || !question.trim()) return;
    setBusy("ask");
    setError(null);
    try {
      const answer = await askFollowUp(analysis.analysis_id, question.trim());
      setFollowUps((current) => [...current, answer]);
      setQuestion("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "The question failed.");
    } finally {
      setBusy(null);
    }
  }

  function seek(stamp: string) {
    const video = videoRef.current;
    if (!video) return;
    video.currentTime = stampToSeconds(stamp);
    void video.play().catch(() => undefined);
  }

  function openKeyField() {
    setKeyOpen(true);
    setHelpOpen(true);
    requestAnimationFrame(() => {
      keyInputRef.current?.focus();
      keyInputRef.current?.scrollIntoView({ block: "center" });
    });
  }

  async function copyReport() {
    if (!analysis) return;
    await navigator.clipboard.writeText(JSON.stringify(analysis.report, null, 2));
    setCopied(true);
  }

  return (
    <div className="page">
      <header className="top">
        <div className="brand">
          <p className="eyebrow">Scene understanding</p>
          <h1 className="word">Scene</h1>
          <p className="dek">A short clip in. A scene report out.</p>
        </div>
        <div
          className="preset"
          role="radiogroup"
          aria-label="Reading lens"
          onMouseLeave={() => setLensHover(null)}
        >
          {PRESETS.map((item, index) => (
            <div className="lens" key={item.id}>
              <button
                type="button"
                role="radio"
                aria-checked={preset === item.id}
                aria-describedby={`lens-${item.id}`}
                className={preset === item.id ? "on" : ""}
                onClick={() => setPreset(item.id)}
                onMouseEnter={() => setLensHover(item.id)}
              >
                <span className="lens-index">0{index + 1}</span>
                <span className="lens-copy">
                  <span className="lens-label">{item.label}</span>
                  <span className="lens-hint">{item.hint}</span>
                </span>
                <span className="sr-only" id={`lens-${item.id}`}>
                  {item.detail}
                </span>
              </button>
            </div>
          ))}
          {lensHover ? (
            <p className="lens-detail">{PRESETS.find((item) => item.id === lensHover)?.detail}</p>
          ) : null}
        </div>
      </header>

      <main className="layout">
        <section className="stage">
          <div className={busy === "read" ? "frame busy" : "frame"}>
            <span className="corners" aria-hidden="true" />
            <span className="timecode">{formatClock(videoSrc ? now : 0)}</span>
            {videoSrc ? (
              <video
                ref={videoRef}
                key={videoSrc}
                src={videoSrc}
                controls
                playsInline
                onTimeUpdate={(event) => setNow(event.currentTarget.currentTime)}
              />
            ) : (
              <div className="frame-empty">
                <p>Drop a clip, or start from a sample.</p>
              </div>
            )}
          </div>

          <div className="samples">
            {samples.map((sample) => (
              <button
                key={sample.id}
                type="button"
                className={sampleId === sample.id ? "sample on" : "sample"}
                onClick={() => chooseSample(sample)}
              >
                <strong>{sample.title}</strong>
                <span>{sample.blurb}</span>
              </button>
            ))}
          </div>

          <label className="drop">
            <input
              ref={fileRef}
              type="file"
              accept="video/mp4,video/webm,video/quicktime"
              onChange={(event) => chooseFile(event.target.files?.[0] ?? null)}
            />
            <span>{file ? file.name : "Upload an MP4, WebM, or MOV"}</span>
            <small>Longer clips are cut to the first {health?.max_clip_seconds ?? 20} seconds.</small>
          </label>

          <button
            type="button"
            className="read"
            disabled={busy !== null || (!sampleId && !file)}
            onClick={() => void readScene()}
          >
            {busy === "read" ? "Watching the clip…" : "Read the scene"}
          </button>
          <p className="hint">{selected.hint}</p>
          {credit ? <p className="credit">{credit}</p> : null}

          <details className="rtsp">
            <summary>Local camera (RTSP)</summary>
            <p>
              A browser cannot open an RTSP address. On this machine the server records a few seconds, then reads that clip.
            </p>
            {health && !health.rtsp_enabled ? (
              <p>RTSP capture is turned off. Set LOCAL_RTSP=1 and restart.</p>
            ) : (
              <form onSubmit={(event) => void readStream(event)}>
                <input
                  value={rtspUrl}
                  onChange={(event) => setRtspUrl(event.target.value)}
                  placeholder="rtsp://user:pass@192.168.1.20:554/stream"
                  autoComplete="off"
                  spellCheck={false}
                />
                <label className="seconds">
                  Seconds
                  <input
                    type="number"
                    min={4}
                    max={15}
                    value={rtspSeconds}
                    onChange={(event) => setRtspSeconds(Number(event.target.value))}
                  />
                </label>
                <button type="submit" disabled={busy !== null || !rtspUrl.trim()}>
                  Record and read
                </button>
              </form>
            )}
          </details>

          <div className="key">
            <div className="key-row">
              <button type="button" className="texty" onClick={() => setKeyOpen((open) => !open)}>
                {apiKey ? "Using a key from this tab" : health?.gemini_configured ? "Using the server key" : "Add a Gemini key"}
              </button>
              <button
                type="button"
                className="mark-help"
                aria-expanded={helpOpen}
                aria-label="How to get a Gemini API key"
                onClick={() => setHelpOpen((open) => !open)}
              >
                ?
              </button>
            </div>
            {helpOpen ? (
              <div className="help-card">
                <p>A free key is enough for this demo.</p>
                <ol>
                  <li>
                    Open{" "}
                    <a href="https://aistudio.google.com/apikey" target="_blank" rel="noreferrer">
                      Google AI Studio
                    </a>
                    .
                  </li>
                  <li>Sign in with a Google account.</li>
                  <li>Choose Create API key, then copy it.</li>
                  <li>Paste it below. It stays in this browser tab and is sent only to this server, which forwards it to Gemini.</li>
                </ol>
                <p>The free tier has a daily cap. When a read says the key is out of quota, create a key on another Google account and paste that instead.</p>
              </div>
            ) : null}
            {keyOpen ? (
              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  saveKey(apiKey);
                  setKeyOpen(false);
                }}
              >
                <input
                  ref={keyInputRef}
                  type="password"
                  value={apiKey}
                  onChange={(event) => {
                    setApiKey(event.target.value);
                    saveKey(event.target.value);
                  }}
                  placeholder="Paste a Gemini API key"
                  autoComplete="off"
                />
                <button type="submit">Save in this tab</button>
              </form>
            ) : null}
          </div>
        </section>

        <section className="sheet" aria-live="polite">
          {error ? (
            <div className="error">
              <p>{error}</p>
              {isUsageLimit(error) ? (
                <button type="button" className="error-action" onClick={openKeyField}>
                  Paste another key
                </button>
              ) : null}
            </div>
          ) : null}
          {!serverReady ? (
            <p className="note">Add a Gemini key to run a read. Free-tier Flash-Lite is enough to develop against.</p>
          ) : null}
          {analysis ? (
            <Report
              analysis={analysis}
              followUps={followUps}
              now={now}
              question={question}
              asking={busy === "ask"}
              copied={copied}
              onSeek={seek}
              onQuestion={setQuestion}
              onAsk={submitQuestion}
              onCopy={() => void copyReport()}
            />
          ) : (
            <Empty busy={busy === "read"} ready={hasClip} />
          )}
        </section>
      </main>
    </div>
  );
}

function Empty({ busy, ready }: { busy: boolean; ready: boolean }) {
  return (
    <div className="empty">
      <p className="kicker">{busy ? "Watching" : "The report"}</p>
      <h2>{busy ? "The model is reading the clip." : "A read of the clip, with moments you can jump to."}</h2>
      <ol>
        <li>A headline and a short narrative</li>
        <li>A timeline that seeks the player</li>
        <li>People, objects, and anything worth a flag</li>
      </ol>
      <p className="quiet">
        {ready
          ? "Press Read the scene. A follow-up question can use the same clip for half an hour."
          : "Choose a sample or a file to begin."}
      </p>
    </div>
  );
}

function Report({
  analysis,
  followUps,
  now,
  question,
  asking,
  copied,
  onSeek,
  onQuestion,
  onAsk,
  onCopy,
}: {
  analysis: Analysis;
  followUps: FollowUp[];
  now: number;
  question: string;
  asking: boolean;
  copied: boolean;
  onSeek: (stamp: string) => void;
  onQuestion: (value: string) => void;
  onAsk: (event: FormEvent) => void;
  onCopy: () => void;
}) {
  const { report } = analysis;
  const tokens = formatTokens(analysis.usage.total_tokens);
  return (
    <article>
      <div className="sheet-top">
        <p className="kicker">{analysis.preset_label}</p>
        <button type="button" className="texty" onClick={onCopy}>
          {copied ? "Copied" : "Copy JSON"}
        </button>
      </div>
      {report.setting ? <p className="setting">{report.setting}</p> : null}
      <h2>{report.headline}</h2>
      <p className="narrative">{report.narrative}</p>
      {analysis.trimmed ? (
        <p className="note">Only the first {Math.round(analysis.duration_sec)} seconds were sent.</p>
      ) : null}

      {report.events.length > 0 ? (
        <div className="block">
          <h3>Timeline</h3>
          <ul className="events">
            {report.events.map((event) => {
              const start = stampToSeconds(event.start);
              const end = Math.max(stampToSeconds(event.end), start + 0.4);
              const active = now >= start && now < end;
              return (
                <li key={`${event.start}-${event.label}`}>
                  <button type="button" className={active ? "event on" : "event"} onClick={() => onSeek(event.start)}>
                    <span className="time">
                      {event.start}
                      {event.end !== event.start ? `–${event.end}` : ""}
                    </span>
                    <span>
                      <strong>{event.label}</strong>
                      {event.detail ? <em>{event.detail}</em> : null}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}

      {report.entities.length > 0 ? (
        <div className="block">
          <h3>In the frame</h3>
          <ul className="entities">
            {report.entities.map((entity) => (
              <li key={`${entity.kind}-${entity.name}`}>
                <span>{entity.kind}</span>
                <strong>{entity.name}</strong>
                {entity.detail ? <em>{entity.detail}</em> : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {report.flags.length > 0 ? (
        <div className="block">
          <h3>Flags</h3>
          <ul className="flags">
            {report.flags.map((flag) => (
              <li key={`${flag.severity}-${flag.label}`} className={flag.severity}>
                <span>{flag.severity}</span>
                <strong>{flag.label}</strong>
                {flag.detail ? <em>{flag.detail}</em> : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="block">
        <h3>Ask about this clip</h3>
        {followUps.map((item, index) => (
          <div className="answer" key={`${index}-${item.answer.slice(0, 24)}`}>
            <p>{item.answer}</p>
            {item.moments.length > 0 ? (
              <div className="moments">
                {item.moments.map((moment) => (
                  <button type="button" key={`${moment.time}-${moment.note}`} onClick={() => onSeek(moment.time)}>
                    {moment.time}
                    <span>{moment.note}</span>
                  </button>
                ))}
              </div>
            ) : null}
          </div>
        ))}
        <form className="ask" onSubmit={onAsk}>
          <input
            value={question}
            onChange={(event) => onQuestion(event.target.value)}
            placeholder="What changed after the person entered?"
            maxLength={500}
          />
          <button type="submit" disabled={asking || !question.trim()}>
            {asking ? "Looking…" : "Ask"}
          </button>
        </form>
      </div>

      <p className="meta">
        {analysis.model}
        {" · "}
        {formatWait(analysis.latency_ms)}
        {tokens ? ` · ${tokens}` : ""}
        {" · kept on this machine for 30 minutes"}
      </p>
    </article>
  );
}
