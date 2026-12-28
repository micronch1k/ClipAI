import { useState, useRef, useEffect } from "react";
import {
  type Recovery,
  clearDraft,
  hasDraft,
  initialParent,
  readDraft,
  remember,
  warnOnExit,
  writeDraft,
} from "./drafts";
import { createRoot } from "react-dom/client";
import { CampaignPanel, Outcomes, Usage } from "./Business";
import {
  captionDefaults,
  captionName,
  captionStyles,
  parseSRT,
  reviewReason,
} from "./subtitles";
import "./style.css";
import { Templates, corner, Rectangle, type Camera } from "./Presets";
import { AnalysisPanel } from "./Analysis";
import { I18nProvider, reviewMessage, useI18n, type MessageKey } from "./i18n";

export const base = "/api/v1";
export type Cue = {
  start: number;
  end: number;
  text: string;
  word?: boolean;
  confidence?: number | null;
  disputed?: boolean;
  alternative?: string | null;
  reviewed?: boolean;
};
export type Plan = {
  smart_captions?: boolean;
  question_boundaries?: boolean;
  camera?: Camera | null;
  events?: {
    at: number;
    scale: number;
    ramp: number;
    hold: number;
    reason: string;
  }[];
  level?: boolean;
  warmth?: number;
  fade_ms?: number;
  preset?: string | null;
  suggestions?: string[];
  primary?: string;
  shadow?: number;
  box?: boolean;
  lines?: number;
  intensity?: number;
  start: number;
  end: number;
  width: number;
  right?: number;
  layout: string;
  speaker_auto?: boolean;
  anchor: number;
  y: number;
  cues: Cue[];
  style: string;
  margin: number;
  size: number;
  color: string;
  font?: string;
  outline?: number;
  words_per_cue?: number;
  hook: string;
  accept_hook: boolean;
  burn: boolean;
  cuts: number[][];
  track: number;
  metadata: Record<string, string>;
  candidate?: string | null;
  zoom?: number | null;
  crf?: number;
};
type Row = { id: string; name: string; created?: number };
type Revision = { id: string; parent?: string | null; approved: number | null };
export type Project = Row & {
  media: { width: number; height: number; duration: number; audio: string[] };
  revisions: Revision[];
  analysis: string | null;
  campaign: string | null;
};
export type Job = {
  id: string;
  project: string;
  updated: number;
  state: string;
  kind: string;
  stage: string;
  done: number;
  total: number;
  error: string;
  payload: { revision: string };
  result?: {
    duration: number;
    width: number;
    layout?: string;
    fallback?: boolean;
    warnings?: string[];
    caption_frames?: number;
    zoom_events?: number;
    cut_count?: number;
  };
};
export async function api(path: string, body?: unknown, method?: string) {
  const response = await fetch(base + path, {
    method: method || (body === undefined ? "GET" : "POST"),
    headers: { "X-ClipAI": "1", "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok)
    throw Error(
      Array.isArray(data.detail)
        ? data.detail.map((e: { msg: string }) => e.msg).join(" · ")
        : data.detail || "Request failed",
    );
  return data;
}
export const secs = (n: number) => (n / 1000).toFixed(3);
const fresh = (end: number): Plan => ({
  start: 0,
  end: Math.min(end, 60000),
  width: 720,
  layout: "fit",
  anchor: 0.5,
  y: 0.5,
  cues: [],
  style: "Clean",
  size: 48,
  margin: 250,
  color: "#FFE34F",
  hook: "",
  accept_hook: false,
  burn: true,
  cuts: [],
  track: 0,
  metadata: {},
});
const styleDefaults = (style: string) =>
  captionDefaults[style] ?? {
    size: 48,
    margin: 250,
    font: "Arial",
    outline: 3,
    color: "#FFE34F",
  };
function App() {
  const { lang, setLang, t } = useI18n();
  const [projects, list] = useState<Row[]>([]),
    [p, project] = useState<Project>(),
    [jobs, setJobs] = useState<Job[]>([]),
    [doc, doctor] = useState<Record<string, unknown>>({}),
    [err, error] = useState(""),
    [rights, confirm] = useState(false),
    [upload, progress] = useState(""),
    [view, show] = useState("Studio");
  const [advanced, mode] = useState(false);
  function studio(value: boolean) {
    mode(value);
    try {
      sessionStorage.setItem("clipai.studio", String(value));
    } catch {}
    show("Studio");
    window.scrollTo(0, 0);
  }
  const [link, url] = useState("");
  const downloads = jobs.filter(
    (j) => j.kind === "download" && j.state === "COMPLETED",
  ).length;
  useEffect(() => {
    if (downloads) reload();
  }, [downloads]);
  const reload = async () => list(await api("/projects"));
  useEffect(() => {
    const fail = (e: PromiseRejectionEvent) => {
      error(e.reason.message);
      e.preventDefault();
    };
    window.addEventListener("beforeunload", warnOnExit);
    window.addEventListener("unhandledrejection", fail);
    reload();
    api("/doctor").then(doctor);
    let closed = false;
    async function poll() {
      try {
        setJobs(await api("/jobs"));
      } catch {
        error(t("connectionLost"));
      } finally {
        if (!closed) setTimeout(poll, 1200);
      }
    }
    poll();
    return () => {
      closed = true;
      window.removeEventListener("beforeunload", warnOnExit);
      window.removeEventListener("unhandledrejection", fail);
    };
  }, []);
  async function open(id: string, imported = false) {
    let previous = false;
    try {
      previous = sessionStorage.getItem("clipai.studio") === "true";
    } catch {}
    const next = await api("/projects/" + id);
    mode(!imported && previous);
    project(next);
    show("Studio");
    error("");
  }
  function ingest(file: File) {
    const req = new XMLHttpRequest();
    req.open("POST", base + "/projects?rights=true");
    req.setRequestHeader("X-Name", encodeURIComponent(file.name));
    req.setRequestHeader("X-ClipAI", "1");
    req.upload.onprogress = (e) =>
      progress(
        e.loaded === file.size
          ? t("checkingVideo")
          : t("copiedPercent", { n: Math.round((e.loaded / file.size) * 100) }),
      );
    req.onloadend = () => {
      progress("");
      const data = JSON.parse(req.responseText || "{}");
      if (req.status === 201) {
        reload();
        open(data.id, true);
        confirm(false);
      } else error(data.detail || t("uploadInterrupted"));
    };
    progress(t("copying"));
    req.send(file);
  }
  const navItems: { id: string; label: MessageKey }[] = [
    { id: "Studio", label: "create" },
    { id: "Projects", label: "projects" },
    { id: "Templates", label: "templates" },
    { id: "Queue", label: "navQueue" },
    { id: "Outcomes", label: "navOutcomes" },
    { id: "Doctor", label: "navDoctor" },
  ];
  const diagRows: { label: MessageKey; value: string; muted?: boolean }[] = [
    { label: "docFfmpeg", value: String(doc.ffmpeg || t("notConfigured")) },
    { label: "docFfprobe", value: String(doc.ffprobe || t("notConfigured")) },
    { label: "docH264", value: doc.h264 ? t("yes") : t("no") },
    { label: "docAac", value: doc.aac ? t("yes") : t("no") },
    { label: "docLibass", value: doc.libass ? t("yes") : t("no") },
    {
      label: "docFreeGb",
      value:
        doc.free_gb != null ? t("gbUnit", { v: String(doc.free_gb) }) : "—",
    },
    { label: "docWhisper", value: doc.whisper ? t("yes") : t("no") },
    {
      label: "docCachedModels",
      value:
        Array.isArray(doc.cached_models) && doc.cached_models.length
          ? doc.cached_models.join(", ")
          : t("none"),
      muted: !(Array.isArray(doc.cached_models) && doc.cached_models.length),
    },
    {
      label: "docWhisperModel",
      value: String(doc.whisper_model || t("notConfigured")),
    },
    {
      label: "docGeminiModel",
      value: String(doc.gemini_model || t("notConfigured")),
      muted: !doc.gemini_model,
    },
    {
      label: "docKeyConfigured",
      value: doc.key_configured ? t("yes") : t("no"),
      muted: !doc.key_configured,
    },
    {
      label: "docFreeConfirmed",
      value: doc.free_confirmed ? t("yes") : t("no"),
      muted: !doc.free_confirmed,
    },
    {
      label: "docImages",
      value: doc.images ? t("yes") : t("no"),
      muted: !doc.images,
    },
  ];
  return (
    <>
      <header>
        <strong>
          <i>◩</i> ClipAI
        </strong>
        {navItems.map((item) => (
          <button
            key={item.id}
            className={view === item.id ? "active" : ""}
            onClick={() =>
              item.id === "Studio" ? studio(false) : show(item.id)
            }
          >
            {t(item.label)}
          </button>
        ))}
        <div
          className="lang-switch"
          role="group"
          aria-label={t("langSwitchAria")}
        >
          <button
            type="button"
            className={lang === "en" ? "active" : ""}
            onClick={() => setLang("en")}
          >
            EN
          </button>
          <button
            type="button"
            className={lang === "ru" ? "active" : ""}
            onClick={() => setLang("ru")}
          >
            RU
          </button>
        </div>
        <small>{t("localBadge")}</small>
      </header>
      {err && (
        <div role="alert" onClick={() => error("")}>
          {err} ×
        </div>
      )}
      <main
        className={
          view === "Projects" || (!p && view === "Studio")
            ? "home"
            : view === "Studio" && !advanced
              ? "focus"
              : ""
        }
      >
        {(view === "Projects" ||
          (!p && view === "Studio") ||
          (advanced && view !== "Templates")) && (
          <aside>
            {(view === "Projects" || !p) && (
              <div className="welcome">
                <b>ClipAI</b>
                <h1>{t("create")}</h1>
                <p>{t("guide")}</p>
              </div>
            )}
            {p && view !== "Projects" && <h3>{t("library")}</h3>}
            <label className="check">
              <input
                type="checkbox"
                checked={rights}
                onChange={(e) => confirm(e.target.checked)}
              />
              {t("rightsLabel")}
            </label>
            <label
              className={"upload " + (!rights || upload ? "disabled" : "")}
            >
              {upload || t("importVideo")}
              <input
                type="file"
                hidden
                disabled={!rights || !!upload}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) ingest(f);
                  e.target.value = "";
                }}
              />
            </label>
            <details>
              <summary>{t("directHttps")}</summary>
              <p>{t("directHttpsNote")}</p>
              <input
                placeholder="https://…"
                value={link}
                onChange={(e) => url(e.target.value)}
              />
              <button
                disabled={!rights || !link}
                onClick={async () => {
                  await api("/imports", { rights, url: link });
                  url("");
                  confirm(false);
                  show("Queue");
                }}
              >
                {t("importLink")}
              </button>
            </details>
            <small>
              {t("managedCopy", { gb: String(doc.free_gb ?? "…") })}
            </small>
            {(view === "Projects" || !p) && <h3>{t("recent")}</h3>}
            {projects.map((x) => (
              <button
                key={x.id}
                className={"project-item " + (x.id === p?.id ? "selected" : "")}
                title={`${x.name} (${x.id.slice(0, 8)})`}
                onClick={() => open(x.id)}
              >
                <span className="project-name">{x.name}</span>
                <span className="project-meta" aria-hidden="true">
                  #{x.id.slice(0, 6)}
                  {x.created
                    ? " · " +
                      new Date(x.created * 1000).toLocaleDateString(
                        lang === "ru" ? "ru-RU" : "en-US",
                      )
                    : ""}
                </span>
              </button>
            ))}
            {p && (
              <details>
                <summary>{t("projectStorage")}</summary>
                <p>data/{p.id}</p>
                <button
                  onClick={async () => {
                    if (
                      window.prompt(t("deleteConfirm", { name: p.name })) !==
                      t("deleteKeyword")
                    )
                      return;
                    await api(
                      "/projects/" + p.id + "?confirm=delete-managed-" + p.id,
                      {},
                      "DELETE",
                    );
                    project(undefined);
                    await reload();
                  }}
                >
                  {t("deleteProject")}
                </button>
              </details>
            )}
          </aside>
        )}
        <section>
          {view === "Templates" ? (
            <Templates pid={p?.id} back={() => studio(false)} />
          ) : view === "Projects" ? null : (
            <>
              {view === "Studio" ? (
                p ? (
                  <Editor
                    advanced={advanced}
                    studio={studio}
                    projects={() => show("Projects")}
                    key={p.id}
                    p={p}
                    refresh={async () => {
                      const updated = await api("/projects/" + p.id);
                      project((old) => (old?.id === p.id ? updated : old));
                    }}
                    jobs={jobs.filter((j) => j.project === p.id)}
                  />
                ) : null
              ) : view === "Outcomes" ? (
                <Outcomes jobs={jobs} />
              ) : view === "Doctor" ? (
                <>
                  <h2>{t("localDiagnostics")}</h2>
                  <Usage />
                  <dl className="diag-grid">
                    {diagRows.map((row) => (
                      <div key={row.label} style={{ display: "contents" }}>
                        <dt>{t(row.label)}</dt>
                        <dd className={row.muted ? "diag-muted" : ""}>
                          {row.value}
                        </dd>
                      </div>
                    ))}
                  </dl>
                </>
              ) : (
                <Queue jobs={jobs} />
              )}
            </>
          )}{" "}
        </section>
      </main>
    </>
  );
}
function Queue({ jobs }: { jobs: Job[] }) {
  const { t } = useI18n();
  return (
    <>
      <h3>{t("jobsHeading")}</h3>
      {!jobs.length && <p>{t("noJobsYet")}</p>}
      {jobs.map((j) => {
        const file = base + "/jobs/" + j.id + "/files/";
        return (
          <article key={j.id}>
            <div className="row">
              <b>
                {j.kind} · {j.id.slice(0, 6)}
              </b>
              <small>{j.state}</small>
              {j.state === "RUNNING" && (
                <>
                  {j.stage}
                  <progress
                    value={j.total ? j.done : undefined}
                    max={j.total || 1}
                  />
                </>
              )}
              {["RUNNING", "QUEUED", "PLANNED"].includes(j.state)
                ? (["pause", "cancel"] as const).map((a) => (
                    <button
                      key={a}
                      onClick={() => api("/jobs/" + j.id + "/" + a, {})}
                    >
                      {t(a)}
                    </button>
                  ))
                : j.state === "COMPLETED"
                  ? j.result?.width && (
                      <>
                        {" "}
                        {j.result.width}px · {j.result.layout}{" "}
                        {j.result.fallback && t("trackingFallback")} ·{" "}
                        {secs(j.result.duration)}s{" "}
                        {[
                          "video.mp4",
                          "text.srt",
                          "text.ass",
                          "manifest.json",
                        ].map((n) => (
                          <a download key={n} href={file + n}>
                            {n}
                          </a>
                        ))}
                      </>
                    )
                  : !["PAUSING", "CANCELLING"].includes(j.state) && (
                      <button
                        onClick={() => api("/jobs/" + j.id + "/resume", {})}
                      >
                        {t("resume")}
                      </button>
                    )}
            </div>
            {j.result?.warnings?.map((w) => (
              <p className="warn" key={w}>
                {w}
              </p>
            ))}
            {j.error && <p className="warn">{j.error}</p>}
          </article>
        );
      })}
    </>
  );
}
export function Time({
  value,
  onChange,
  label,
}: {
  value: number;
  onChange: (v: number) => void;
  label: string;
}) {
  return (
    <label>
      {label}
      <input
        type="number"
        min="0"
        step=".001"
        value={value / 1000}
        onChange={(e) => onChange(Math.round(Number(e.target.value) * 1000))}
      />
    </label>
  );
}
function Editor({
  advanced,
  studio,
  projects,
  p,
  jobs,
  refresh,
}: {
  p: Project;
  jobs: Job[];
  refresh: () => Promise<void>;
  advanced: boolean;
  studio: (value: boolean) => void;
  projects: () => void;
}) {
  const { t, lang } = useI18n();
  const translate = (message: string) => reviewMessage(lang, message);
  const [plan, set] = useState<Plan>(fresh(p.media.duration)),
    [id, revision] = useState(""),
    [at, now] = useState(0);
  const video = useRef<HTMLVideoElement>(null);
  const [changed, dirty] = useState(false);
  const [ready, setReady] = useState(false);
  const [safe, persisted] = useState(true);
  const [busy, lock] = useState(true);
  const active = useRef(false);
  const mounted = useRef(true);
  const latest = useRef(plan);
  const parent = useRef<string | null>(null);
  const [recovery, setRecovery] = useState<Recovery>();
  const edit = (patch: Partial<Plan>) => {
    if (!mounted.current || active.current || id !== parent.current) return;
    const next = { ...latest.current, ...patch };
    latest.current = next;
    set(next);
    dirty(true);
    persisted(writeDraft(p.id, id, next));
  };
  const current = p.revisions.find((r) => r.id === id);
  async function run(work: () => Promise<unknown>) {
    if (active.current || !mounted.current) return;
    active.current = true;
    lock(true);
    try {
      await work();
    } finally {
      active.current = false;
      lock(false);
    }
  }
  async function load(rid: string, discard = false) {
    await run(async () => {
      const row = rid ? await api("/revisions/" + rid) : null;
      if (!mounted.current) return;
      if (row && row.project !== p.id) throw Error(t("revisionOtherProject"));
      if (discard)
        clearDraft(
          p.id,
          rid,
          recovery?.kind === "invalid" ? recovery.raw : undefined,
        );
      const draft = readDraft(p.id, rid);
      const blocked = draft.kind === "unreadable" || draft.kind === "invalid";
      setRecovery(blocked ? draft : undefined);
      const loaded =
        draft.kind === "valid"
          ? draft.plan
          : (row?.plan ?? fresh(p.media.duration));
      latest.current = loaded;
      parent.current = blocked ? null : rid;
      remember(p.id, rid);
      setReady(true);
      set(loaded);
      revision(rid);
      dirty(draft.kind === "valid");
      persisted(draft.kind === "valid" && draft.safe);
      if (video.current) video.current.currentTime = loaded.start / 1000;
    });
  }
  useEffect(() => {
    mounted.current = true;
    load(initialParent(p));
    return () => {
      mounted.current = false;
    };
  }, []);
  async function save() {
    if (id && !changed) return id;
    if (id) {
      const live: Project = await api("/projects/" + p.id);
      if (!live.revisions.some((r) => r.id === id))
        throw Error(t("parentMissing"));
      if (live.revisions[0]?.id !== id && !window.confirm(t("branchConfirm")))
        return "";
    }
    const r = await api(
      "/projects/" + p.id + "/revisions" + (id ? "?parent=" + id : ""),
      plan,
    );
    if (!mounted.current) return "";
    if (changed) {
      try {
        clearDraft(p.id, id);
      } catch {
        await refresh();
        throw Error(t("draftCleanupFailed"));
      }
    }
    remember(p.id, r.id);
    parent.current = r.id;
    revision(r.id);
    dirty(false);
    await refresh();
    return r.id;
  }
  async function action(kind: string) {
    if (
      kind === "approve" &&
      !plan.candidate &&
      plan.burn &&
      p.media.audio.length &&
      !plan.cues.some((c) => c.start < plan.end && c.end > plan.start) &&
      !window.confirm(t("noCaptionsApproveConfirm"))
    )
      return;
    const rid = await save();
    if (!rid) return;
    if (
      kind === "approve" &&
      (plan.preset || plan.candidate || p.campaign || plan.cuts.length)
    ) {
      const check = await api("/projects/" + p.id + "/check", plan);
      if (check.blocked.length)
        throw Error(check.blocked.map(translate).join(" "));
      if (
        !window.confirm(
          [...check.review, ...(preview?.result?.warnings ?? [])]
            .map(translate)
            .join("\n") + t("reviewConfirmSuffix"),
        )
      )
        return;
    }
    await api("/revisions/" + rid + "/" + kind, {});
    await refresh();
  }
  const preview = jobs.find(
    (j) =>
      j.payload.revision === id &&
      j.kind === "preview" &&
      j.state === "COMPLETED",
  );
  const parentPreview =
    current?.parent &&
    jobs.find(
      (j) =>
        j.kind === "preview" &&
        j.state === "COMPLETED" &&
        j.payload.revision === current.parent,
    );
  const seek = (n: number) => {
    if (video.current) video.current.currentTime = n / 1000;
  };
  if (!ready && !busy)
    return (
      <button onClick={() => load(initialParent(p))}>
        {t("retryOpeningEditor")}
      </button>
    );
  const flags = plan.cues.map((_, i) => reviewReason(plan.cues, i));
  const revisionPicker = (
    <select
      aria-label={t("revisionAria")}
      value={id}
      onChange={(e) => load(e.target.value)}
    >
      <option value="">
        {t("newClip")}
        {hasDraft(p.id, "") ? t("draftSuffix") : ""}
      </option>
      {p.revisions.map((r, i) => (
        <option key={r.id} value={r.id}>
          v{p.revisions.length - i}{" "}
          {hasDraft(p.id, r.id) ? t("draftSuffix") : r.approved ? "✓" : ""}
        </option>
      ))}
    </select>
  );
  if (recovery)
    return (
      <div inert={busy} aria-busy={busy}>
        <h2>{p.name}</h2>
        {!advanced && (
          <button onClick={() => studio(true)}>{t("advanced")}</button>
        )}
        <div role="alert" className="warn">
          {recovery.kind === "unreadable"
            ? t("cannotReadDraft")
            : t("invalidDraft")}
          {t("editingLocked")}
        </div>
        <div className="row">
          {revisionPicker}
          <button onClick={() => load(id)}>{t("retryRecovery")}</button>
          {recovery.kind === "invalid" && (
            <button
              onClick={() => {
                if (window.confirm(t("discardDamagedConfirm"))) load(id, true);
              }}
            >
              {t("discardDamagedDraft")}
            </button>
          )}
        </div>
        {id && (
          <>
            <h3>{t("savedRevisionReadOnly")}</h3>
            <p>
              {secs(plan.start)} – {secs(plan.end)} s
            </p>
            <div className="scroll">
              {plan.cues.map((cue, i) => (
                <p key={i}>{cue.text}</p>
              ))}
            </div>
          </>
        )}
      </div>
    );
  return (
    <div inert={busy} aria-busy={busy}>
      <div className="topline">
        <div className="row projectTitle">
          <h2>{p.name}</h2>
          <small>
            {p.media.width} × {p.media.height} · {secs(p.media.duration)}s ·{" "}
            {p.media.audio.join(", ") || t("silent")}
          </small>
        </div>
        <div className="row modes">
          <button onClick={projects}>{t("importVideo")}</button>
          <button onClick={() => studio(!advanced)}>
            {advanced ? t("quick") : t("advanced")}
          </button>
        </div>
      </div>
      {changed && (
        <div role="status" className={safe ? "draft" : "warn"}>
          {safe ? t("draftRecoverable") : t("draftMemoryOnly")}
          {id && id !== p.revisions[0]?.id && t("draftOlderParent")}
        </div>
      )}
      <AnalysisPanel
        quick={
          advanced
            ? undefined
            : {
                id,
                changed,
                refresh,
                revisionPicker,
                exportRevision: (rid) =>
                  run(() => api("/revisions/" + rid + "/export", {})),
                action: (kind) => run(() => action(kind)),
                advanced: () => studio(true),
                campaign: (
                  <CampaignPanel
                    compact
                    p={p}
                    plan={plan}
                    edit={edit}
                    refresh={refresh}
                    renew={() => {
                      if (id) edit({});
                    }}
                  />
                ),
              }
        }
        approvedId={
          current?.approved && !changed && plan.preset ? id : undefined
        }
        p={p}
        plan={plan}
        edit={edit}
        jobs={jobs}
        seek={seek}
        loadDraft={async (rid) => {
          await refresh();
          await load(rid);
          if (advanced) video.current?.scrollIntoView({ block: "center" });
        }}
      />
      {advanced && (
        <>
          {parentPreview && preview && !changed && (
            <details>
              <summary>Compare with parent revision</summary>
              <div className="row">
                {[parentPreview, preview].map((j, index) => (
                  <div key={j.id}>
                    <small>{index ? "This revision" : "Parent"}</small>
                    <video
                      controls
                      preload="none"
                      style={{
                        display: "block",
                        width: "auto",
                        maxWidth: "100%",
                        aspectRatio: "9/16",
                      }}
                      src={base + "/jobs/" + j.id + "/files/video.mp4"}
                    />
                  </div>
                ))}
              </div>
            </details>
          )}
          <div className="work">
            <div>
              <video
                data-source="true"
                ref={video}
                controls
                src={base + "/projects/" + p.id + "/source"}
                onTimeUpdate={(e) =>
                  now(Math.round(e.currentTarget.currentTime * 1000))
                }
              />
              <div className="row">
                <button onClick={() => edit({ start: at })}>
                  {t("setIn")}
                </button>
                <button onClick={() => edit({ end: at })}>{t("setOut")}</button>
                <select
                  aria-label={t("playbackSpeed")}
                  defaultValue="1"
                  onChange={(e) => {
                    if (video.current)
                      video.current.playbackRate = +e.target.value;
                  }}
                >
                  {[0.5, 1, 1.5, 2].map((rate) => (
                    <option key={rate} value={rate}>
                      {rate}×
                    </option>
                  ))}
                </select>
                <small>{t("sourceTime", { s: secs(at) })}</small>
              </div>
            </div>
            {preview && !changed ? (
              <video
                controls
                className="portrait"
                src={base + "/jobs/" + preview.id + "/files/video.mp4"}
              />
            ) : (
              <div className="portrait">
                {changed ? t("previewOutOfDate") : t("previewPlaceholder")}
              </div>
            )}
          </div>
          <div className="row">
            <Time
              label={t("inSeconds")}
              value={plan.start}
              onChange={(start) => {
                edit({ start });
                seek(start);
              }}
            />
            <Time
              label={t("outSeconds")}
              value={plan.end}
              onChange={(end) => {
                edit({ end });
              }}
            />
            <label>
              {t("framing")}
              <select
                value={plan.speaker_auto ? "auto" : plan.layout}
                onChange={(e) => {
                  const layout = e.target.value;
                  edit({
                    layout,
                    speaker_auto: false,
                    camera:
                      layout === "stream"
                        ? (plan.camera ?? corner)
                        : plan.camera,
                    events: ["stage", "stream", "track", "crop"].includes(
                      layout,
                    )
                      ? plan.events
                      : [],
                    zoom: null,
                  });
                }}
              >
                {plan.speaker_auto && (
                  <option value="auto">{t("experimentalSpeaker")}</option>
                )}
                <option value="fit">{t("framingFit")}</option>
                <option value="crop">{t("framingCrop")}</option>
                <option value="stage">{t("framingStage")}</option>
                <option value="stream">{t("framingStream")}</option>
                <option value="track">{t("framingTrack")}</option>
                <option value="group">{t("framingGroup")}</option>
                <option value="split">{t("framingSplit")}</option>
                <option value="manual_split">{t("framingManualSplit")}</option>
              </select>
            </label>
            {["crop", "manual_split"].includes(plan.layout) &&
              (["anchor", "y"] as const).map((k) => (
                <label key={k}>
                  {k === "y" ? t("vertical") : t("horizontal")}
                  <input
                    type="range"
                    min={0}
                    max={1}
                    step=".01"
                    value={plan[k]}
                    onChange={(e) => edit({ [k]: +e.target.value })}
                  />
                </label>
              ))}
            <label>
              {t("exportRes")}
              <select
                value={plan.width}
                onChange={(e) => edit({ width: +e.target.value })}
              >
                <option value="720">720 × 1280</option>
                <option value="1080">1080 × 1920</option>
              </select>
            </label>
          </div>
          {plan.layout === "stream" && (
            <Rectangle
              value={plan.camera ?? corner}
              change={(camera) => edit({ camera })}
            />
          )}
          {preview && !changed && (
            <p>
              {t("renderedSummary", {
                layout: preview.result?.layout ?? "",
                captions: preview.result?.caption_frames ?? "—",
                zooms: preview.result?.zoom_events ?? "—",
              })}{" "}
              {preview.result?.warnings?.join(" · ")}
            </p>
          )}
          <details>
            <summary>
              {t("timingOverlaysAudio", {
                zooms: plan.events?.length || 0,
                cuts: plan.cuts.length,
              })}
            </summary>
            <div className="row">
              {!!p.media.audio.length && (
                <label className="check">
                  <input
                    type="checkbox"
                    checked={!!plan.level}
                    onChange={(e) => edit({ level: e.target.checked })}
                  />
                  {t("levelOriginalAudio")}
                </label>
              )}
              <label>
                {t("edgeFade")}
                <input
                  type="number"
                  min={0}
                  max={300}
                  step={25}
                  value={plan.fade_ms ?? 0}
                  onChange={(e) => edit({ fade_ms: +e.target.value })}
                />
              </label>
              <label>
                {t("warmth", { v: plan.warmth ?? 0 })}
                <input
                  type="range"
                  min={-0.06}
                  max={0.06}
                  step={0.005}
                  value={plan.warmth ?? 0}
                  onChange={(e) => edit({ warmth: +e.target.value })}
                />
              </label>
              {["crop", "stage", "stream", "track"].includes(plan.layout) &&
                plan.zoom == null && (
                  <button
                    onClick={() =>
                      edit({
                        events: [
                          ...(plan.events ?? []),
                          {
                            at,
                            scale: 1.06,
                            ramp: 450,
                            hold: 550,
                            reason: "Manual",
                          },
                        ].sort((a, b) => a.at - b.at),
                      })
                    }
                  >
                    {t("addZoomAtPlayhead")}
                  </button>
                )}
              {!!plan.events?.length && (
                <button onClick={() => edit({ events: [] })}>
                  {t("removeAllZooms")}
                </button>
              )}
            </div>
            {plan.events?.map((z, i) => (
              <div className="row" key={i}>
                <button onClick={() => seek(z.at)}>{z.reason}</button>
                <Time
                  value={z.at}
                  label="Peak · s"
                  onChange={(at) =>
                    edit({
                      events: plan.events!.map((x, j) =>
                        i === j ? { ...x, at } : x,
                      ),
                    })
                  }
                />
                {(["scale", "ramp", "hold"] as const).map((k) => (
                  <label key={k}>
                    {k}
                    <input
                      type="number"
                      min={k === "scale" ? 1.01 : 200}
                      max={k === "scale" ? 1.12 : k === "ramp" ? 1600 : 2000}
                      step={k === "scale" ? 0.01 : 50}
                      value={z[k]}
                      onChange={(e) =>
                        edit({
                          events: plan.events!.map((x, j) =>
                            i === j ? { ...x, [k]: +e.target.value } : x,
                          ),
                        })
                      }
                    />
                  </label>
                ))}
                <button
                  onClick={() =>
                    edit({ events: plan.events!.filter((_, j) => j !== i) })
                  }
                >
                  Remove zoom
                </button>
              </div>
            ))}
            <div className="row">
              <label>
                {t("textColor")}
                <input
                  type="color"
                  value={plan.primary ?? "#ffffff"}
                  onChange={(e) => edit({ primary: e.target.value })}
                />
              </label>
              <label className="check">
                <input
                  type="checkbox"
                  checked={!!plan.box}
                  onChange={(e) => edit({ box: e.target.checked })}
                />
                {t("darkBox")}
              </label>
              {(["lines", "shadow", "intensity"] as const).map((k, i) => (
                <label key={k}>
                  {t(k)}
                  <input
                    type="number"
                    value={plan[k] ?? [2, 1, 100][i]}
                    min={i === 0 ? 1 : 0}
                    max={[3, 6, 100][i]}
                    onChange={(e) => edit({ [k]: +e.target.value })}
                  />
                </label>
              ))}
            </div>
            <div className="row">
              {plan.layout === "manual_split" && (
                <label>
                  {t("bottomCrop")}
                  <input
                    type="range"
                    min="0"
                    max="1"
                    step=".01"
                    value={plan.right ?? 0.92}
                    onChange={(e) => edit({ right: +e.target.value })}
                  />
                </label>
              )}
              {p.media.audio.length > 0 && (
                <label>
                  {t("audioTrack")}
                  <select
                    value={plan.track}
                    onChange={(e) => edit({ track: +e.target.value })}
                  >
                    {p.media.audio.map((x, i) => (
                      <option key={i} value={i}>
                        {i + 1} · {x}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {plan.layout === "crop" && !plan.events?.length && (
                <button
                  onClick={() => edit({ zoom: plan.zoom == null ? at : null })}
                >
                  {plan.zoom == null
                    ? t("emphasizePlayhead")
                    : t("clearZoom", { s: secs(plan.zoom) })}
                </button>
              )}
              <label>
                {t("crf")}
                <input
                  type="number"
                  min={15}
                  max={28}
                  value={plan.crf ?? 19}
                  onChange={(e) => edit({ crf: +e.target.value })}
                />
              </label>
              <label>
                {t("textSize")}
                <input
                  type="range"
                  min={24}
                  max={78}
                  value={plan.size}
                  onChange={(e) => edit({ size: +e.target.value })}
                />
              </label>
              {plan.layout === "group" ? (
                <small>{t("panelCaptions")}</small>
              ) : (
                <label>
                  {t("bottomMargin")}
                  <input
                    type="range"
                    min={captionDefaults[plan.style] ? 210 : 100}
                    max={760}
                    value={plan.margin}
                    onChange={(e) => edit({ margin: +e.target.value })}
                  />
                </label>
              )}
              <label>
                {t("font")}
                <select
                  value={plan.font ?? "Arial"}
                  onChange={(e) => edit({ font: e.target.value })}
                >
                  {["Arial", "Segoe UI", "Tahoma", "Verdana"].map((f) => (
                    <option key={f}>{f}</option>
                  ))}
                </select>
              </label>
              <label>
                {t("outline")}
                <input
                  type="range"
                  min={1}
                  max={8}
                  value={plan.outline ?? 3}
                  onChange={(e) => edit({ outline: +e.target.value })}
                />
              </label>
              <label>
                {t("wordsPerLine")}
                <input
                  type="number"
                  min={1}
                  max={8}
                  value={plan.words_per_cue ?? 5}
                  onChange={(e) => edit({ words_per_cue: +e.target.value })}
                />
              </label>
              <label>
                {t("accent")}
                <input
                  type="color"
                  value={plan.color}
                  onChange={(e) => edit({ color: e.target.value })}
                />
              </label>
            </div>
            <div className="row">
              <input
                placeholder={t("openingHook")}
                maxLength={85}
                value={plan.hook}
                onChange={(e) =>
                  edit({ hook: e.target.value, accept_hook: false })
                }
              />
              <label className="check">
                <input
                  type="checkbox"
                  checked={plan.accept_hook}
                  disabled={!plan.hook}
                  onChange={(e) => edit({ accept_hook: e.target.checked })}
                />
                {t("approveExactHook")}
              </label>
            </div>
            {!!plan.suggestions?.length && (
              <div className="row">
                {t("hookSuggestions")}
                {plan.suggestions.map((h) => (
                  <button
                    key={h}
                    onClick={() => edit({ hook: h, accept_hook: false })}
                  >
                    {h}
                  </button>
                ))}
              </div>
            )}
            <p>
              {t("removedPausesOutput", {
                cuts: plan.cuts.length,
                s: secs(
                  plan.end -
                    plan.start -
                    plan.cuts.reduce((sum, [a, b]) => sum + b - a, 0),
                ),
              })}
            </p>
            {plan.cuts.map(([a, b], i) => (
              <button
                key={a}
                onClick={() =>
                  edit({ cuts: plan.cuts.filter((_, j) => i !== j) })
                }
              >
                {t("restoreCut", { a: secs(a), b: secs(b) })}
              </button>
            ))}
          </details>
          <details open>
            <summary>{t("captionsCount", { n: plan.cues.length })}</summary>
            {flags.some(Boolean) && (
              <div className="caption-review">
                <strong>
                  {t("listenCheck")} · {flags.filter(Boolean).length}
                </strong>
                <div className="row">
                  {flags.map(
                    (reason, i) =>
                      reason && (
                        <button
                          key={i}
                          title={t(reason)}
                          onClick={() => {
                            seek(Math.max(0, plan.cues[i].start - 500));
                            document.getElementById("cue-" + i)?.focus();
                          }}
                        >
                          {(plan.cues[i].start / 1000).toFixed(2)} ·{" "}
                          {plan.cues[i].text}
                        </button>
                      ),
                  )}
                </div>
              </div>
            )}
            <div className="row">
              <button
                onClick={() => {
                  const start = Math.max(
                    plan.start,
                    at >= plan.end ? plan.start : at,
                    plan.cues.at(-1)?.end || 0,
                  );
                  if (start >= plan.end) {
                    alert(t("moveInsideClip"));
                    return;
                  }
                  edit({
                    cues: [
                      ...plan.cues,
                      {
                        start,
                        end: Math.min(start + 2000, plan.end),
                        text: "",
                      },
                    ],
                  });
                }}
              >
                {t("addCaption")}
              </button>
              <label className="upload">
                {t("importSrt")}
                <input
                  type="file"
                  accept=".srt"
                  hidden
                  onChange={async (e) => {
                    const f = e.target.files?.[0];
                    e.target.value = "";
                    if (f) {
                      if (f.size > 2000000) throw Error(t("useSmallerSrt"));
                      const cues = parseSRT(await f.text(), p.media.duration);
                      if (
                        !plan.cues.length ||
                        window.confirm(t("replaceCuesConfirm"))
                      )
                        edit({ cues });
                    }
                  }}
                />
              </label>
              <select
                aria-label={t("templateAria")}
                value={plan.style}
                onChange={(e) => {
                  const style = e.target.value;
                  edit({ style, ...styleDefaults(style) });
                }}
              >
                {captionStyles.map((s) => (
                  <option key={s} value={s}>
                    {captionName(s)}
                  </option>
                ))}
              </select>
              <button onClick={() => edit(styleDefaults(plan.style))}>
                {t("resetStyle")}
              </button>
              <label className="check">
                <input
                  type="checkbox"
                  checked={plan.burn}
                  onChange={(e) => edit({ burn: e.target.checked })}
                />
                {t("burnCaptions")}
              </label>
            </div>
            {(captionDefaults[plan.style] ||
              ["Gaming", "Highlight"].includes(plan.style)) &&
              plan.cues.some((c) => !c.word) && <p>{t("untimedPlainNote")}</p>}
            <div className="scroll">
              {plan.cues.map((c, i) => {
                const change = (patch: Partial<Cue>) =>
                  edit({
                    cues: plan.cues.map((x, j) =>
                      i === j ? { ...x, ...patch } : x,
                    ),
                  });
                return (
                  <div className="row" key={i}>
                    <Time
                      label={t("from")}
                      value={c.start}
                      onChange={(start) => change({ start })}
                    />
                    <Time
                      label={t("to")}
                      value={c.end}
                      onChange={(end) => change({ end })}
                    />
                    <textarea
                      id={"cue-" + i}
                      rows={1}
                      aria-label={t("captionAria")}
                      value={c.text}
                      onChange={(e) =>
                        change({
                          text: e.target.value,
                          alternative: null,
                          reviewed: false,
                        })
                      }
                    />
                    <button onClick={() => seek(c.start)}>▶</button>
                    {(flags[i] || c.reviewed) && (
                      <div className="row">
                        {flags[i] && <span>{t(flags[i]!)}</span>}
                        {c.alternative && !c.reviewed && (
                          <button
                            onClick={() =>
                              change({
                                text: c.alternative!,
                                alternative: null,
                                reviewed: true,
                              })
                            }
                          >
                            {t("useSpelling")} · {c.alternative}
                          </button>
                        )}
                        <label>
                          <input
                            type="checkbox"
                            checked={!!c.reviewed}
                            onChange={(e) =>
                              change({ reviewed: e.target.checked })
                            }
                          />
                          {t("checkedWord")}
                        </label>
                      </div>
                    )}
                    <button
                      onClick={() =>
                        edit({ cues: plan.cues.filter((_, j) => i !== j) })
                      }
                    >
                      ×
                    </button>
                  </div>
                );
              })}
            </div>
          </details>
          <CampaignPanel
            p={p}
            plan={plan}
            edit={edit}
            refresh={refresh}
            renew={() => edit({})}
          />
          <div className="row actions">
            {revisionPicker}
            <button onClick={() => run(() => save())}>
              {t("saveVersion")}
            </button>
            {changed && (
              <button
                onClick={() => {
                  if (window.confirm(t("discardDraftConfirm"))) load(id, true);
                }}
              >
                {t("discardDraft")}
              </button>
            )}
            <button onClick={() => run(() => action("preview"))}>
              {t("preview")}
            </button>
            {current?.approved && !changed ? (
              <button
                className="primary"
                onClick={() => run(() => action("export"))}
              >
                {t("exportMp4")}
              </button>
            ) : (
              <button
                className="primary"
                onClick={() => run(() => action("approve"))}
              >
                {t("approveVersion")}
              </button>
            )}
          </div>
          {plan.candidate && <p>{t("scoreOriginalNote")}</p>}
          <Queue jobs={jobs} />
        </>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  <I18nProvider>
    <App />
  </I18nProvider>,
);
