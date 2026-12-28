import { Quick, type Review, activeJob } from "./Quick";
import { useEffect, useRef, useState } from "react";
import {
  api,
  base,
  secs,
  type Plan,
  type Project,
  type Job,
  type Cue,
} from "./main";
import { QuickLayout, useSettings } from "./Presets";
import { reviewMessage, useI18n } from "./i18n";
export type Candidate = {
  provider?: string;
  local?: boolean;
  signals?: string[];
  review?: string[];
  heuristic?: number;
  components?: Record<string, number>;
  editing?: {
    genre: string;
    confidence: number;
    selected: string;
    layout: string;
    preset: string;
    style: string;
    duration: number;
    captions: number;
    uncertain: number;
    zooms: number;
    cuts: number;
    level: boolean;
  };
  draft?: string;
  id: string;
  start: number;
  end: number;
  title: string;
  hook: string;
  score: number;
  strengths: string;
  weaknesses: string;
  categories: string[];
  rubric: Record<string, number | null>;
  uncertainty: string;
  evidence_text: string[];
  alternatives: number[][];
  pause_penalty: number;
  prompt: string;
  images?: number;
};
type Analysis = {
  draft?: string;
  words: Cue[];
  model: string;
  language: string;
  track: number;
  message: string;
  coverage: number[] | null;
  limits?: number[] | null;
  rejections?: { start: number; end: number; reason: string }[];
  candidates: Candidate[];
  pauses: number[][];
  sentences: Cue[];
};
export function AnalysisPanel({
  quick,
  p,
  plan,
  edit,
  jobs,
  seek,
  loadDraft,
  approvedId,
}: {
  quick?: Review;
  approvedId?: string;
  loadDraft: (id: string) => Promise<void>;
  p: Project;
  plan: Plan;
  edit: (change: Partial<Plan>) => void;
  jobs: Job[];
  seek: (n: number) => void;
}) {
  const { t, lang } = useI18n();
  const { editing, controls, selector, quickLayout } = useSettings(
    p.id,
    !quick,
  );
  const latestPlan = useRef(plan);
  latestPlan.current = plan;
  const [data, set] = useState<Analysis | null>(null),
    [query, search] = useState(""),
    [info, doctor] = useState({
      images: false,
      gemini_model: "",
      cached_models: [] as string[],
    }),
    [profiles, load] = useState<Record<string, { name: string }>>({});
  const [opt, update] = useState({
    provider: "local",
    model: "tiny",
    language: "auto",
    download: false,
    consent: false,
    refine: false,
    images: false,
    audience: "",
    minimum: 15,
    maximum: 90,
    profile: "baseline",
  });
  const patch = (part: Partial<typeof opt>) => update({ ...opt, ...part });
  const path = "/projects/" + p.id;
  const analyses = jobs.filter((j) => j.kind === "analysis");
  const job =
    analyses.find((j) =>
      ["RUNNING", "QUEUED", "PAUSING", "CANCELLING"].includes(j.state),
    ) ??
    analyses.reduce<Job | undefined>(
      (a, b) => (!a || a.updated < b.updated ? b : a),
      undefined,
    );
  useEffect(() => {
    api("/doctor").then((d) => {
      doctor(d);
      update((old) => ({
        ...old,
        model: d.cached_models.includes(d.whisper_model)
          ? d.whisper_model
          : d.cached_models.includes("small")
            ? "small"
            : (d.cached_models[0] ?? d.whisper_model),
      }));
    });
    api("/profiles").then(load);
  }, []);
  const [resultJob, resultFor] = useState("");
  useEffect(() => {
    let active = true;
    api(path + "/analysis").then((x) => {
      if (active) {
        set(x);
        resultFor(job?.id + ":" + job?.state);
      }
    });
    return () => {
      active = false;
    };
  }, [
    job?.state,
    job?.id,
    job?.stage === "Semantic selection" ? job?.done : null,
  ]);
  const loaded = resultJob === job?.id + ":" + job?.state;
  const [submitted, submittedId] = useState("");
  useEffect(() => {
    if (loaded && submitted === job?.id && !activeJob(job)) submittedId("");
  }, [submitted, job?.id, job?.state, resultJob]);
  const [pending, busy] = useState(false);
  const running =
    pending ||
    (!!submitted && !analyses.some((j) => j.id === submitted)) ||
    (!!job &&
      ["RUNNING", "QUEUED", "PAUSING", "CANCELLING"].includes(job.state));
  async function start(mode: "auto" | "range" | "transcribe" | "offline") {
    busy(true);
    try {
      const request = {
        ...opt,
        provider: mode === "auto" ? opt.provider : "local",
        editing,
        track: plan.track,
        offline_search: mode === "offline",
        local_range: mode === "range" ? [plan.start, plan.end] : null,
        consent: mode === "auto" && opt.consent,
        images: mode === "auto" && opt.images,
        refine: mode === "auto" && opt.refine,
      };
      if (mode === "auto") {
        const estimate = await api(path + "/estimate", request);
        if (!estimate) {
          if (
            window.confirm(
              lang === "ru"
                ? "Сначала создать расшифровку на компьютере? Затем запустите создание клипов повторно для проверки числа запросов. Данные не будут отправлены."
                : "Transcribe locally first? Generate clips again afterwards to review the request estimate. No evidence will be sent.",
            )
          ) {
            submittedId(
              (
                await api(path + "/analyze", {
                  ...request,
                  provider: "local",
                  consent: false,
                  images: false,
                  refine: false,
                })
              ).id,
            );
          }
          return;
        }
        if (!estimate.windows) {
          window.alert(
            lang === "ru"
              ? "Нет фрагментов расшифровки. Данные не отправлены."
              : "No transcript windows available. No data sent.",
          );
          return;
        }
        const partial =
          estimate.requests > Math.min(estimate.remaining, estimate.daily);
        if (
          !window.confirm(
            (lang === "ru"
              ? [
                  (opt.provider === "groq" ? "Groq" : "Gemini") +
                    " · фрагментов: " +
                    estimate.windows +
                    " · ожидается запросов: " +
                    estimate.requests,
                  "Осталось в проекте: " +
                    estimate.remaining +
                    " · за сутки: " +
                    estimate.daily,
                  partial
                    ? "Бюджета не хватит для полного анализа."
                    : "При достижении лимита анализ может прерваться.",
                  opt.refine
                    ? "Проверка может добавить один запрос на клип."
                    : "",
                  opt.images
                    ? "Также могут быть отправлены выбранные кадры."
                    : "",
                  "Отправить разрешённую расшифровку и числовые данные?",
                ]
              : [
                  (opt.provider === "groq" ? "Groq" : "Gemini") +
                    " selection · " +
                    estimate.windows +
                    " windows · " +
                    estimate.requests +
                    " estimated uncached requests.",
                  "Local requests remaining · project " +
                    estimate.remaining +
                    " · rolling day " +
                    estimate.daily +
                    ".",
                  partial
                    ? "Incomplete coverage expected under current budgets."
                    : "Rate limits or retries can interrupt coverage.",
                  opt.refine
                    ? "Shortlist review may add one request per candidate."
                    : "",
                  opt.images ? "Selected frames may also be uploaded." : "",
                  "Continue with authorized transcript and numeric evidence?",
                ]
            )
              .filter(Boolean)
              .join("\n"),
          )
        )
          return;
      }
      submittedId((await api(path + "/analyze", request)).id);
    } finally {
      busy(false);
    }
  }
  function useRange(start: number, end: number, c?: Candidate) {
    const cues = data!.words
      .filter((w) => w.start >= start && w.end <= end)
      .map(({ start, end, text, word, confidence, disputed, alternative }) => ({
        start,
        end,
        text,
        word,
        confidence,
        disputed,
        alternative,
      }));
    if (!c) {
      if (plan.cues.length && !window.confirm(t("replaceCaptionsConfirm")))
        return;
      edit({ cues, smart_captions: true, question_boundaries: true, track: data!.track });
      return;
    }
    edit({
      start,
      end,
      cues,
      smart_captions: true,
      question_boundaries: true,
      track: data!.track,
      cuts: [],
      zoom: null,
      events: [],
      suggestions: [],
      candidate: c?.id || null,
      accept_hook: false,
      hook: c?.hook || "",
    });
    seek(start);
  }

  const modelReady = info.cached_models.includes(opt.model) || opt.download;
  if (quick)
    return (
      <Quick
        review={quick}
        p={p}
        jobs={jobs}
        job={job}
        running={running}
        loaded={loaded}
        fresh={!!submitted && submitted === job?.id}
        candidates={data?.candidates ?? []}
        transcriptOnly={!!data && !data.limits && !data.candidates.length}
        load={loadDraft}
        layoutControl={
          quick.id && (
            <QuickLayout
              current
              value={plan.speaker_auto ? "auto" : plan.layout}
              onChange={(layout) =>
                edit({
                  layout,
                  speaker_auto: false,
                  events: layout === "track" ? plan.events : [],
                  zoom: null,
                })
              }
            />
          )
        }
        controls={
          <>
            {selector}
            {quickLayout}
            <div className="scopeNote">{t("templateScope")}</div>
            <label>
              {t("duration")}
              <select
                value={opt.minimum + "-" + opt.maximum}
                onChange={(e) => {
                  const [minimum, maximum] = e.target.value
                    .split("-")
                    .map(Number);
                  patch({ minimum, maximum });
                }}
              >
                {[
                  ...new Set([
                    "15-90",
                    "15-30",
                    "30-60",
                    "60-90",
                    opt.minimum + "-" + opt.maximum,
                  ]),
                ].map((pair) => (
                  <option key={pair} value={pair}>
                    {pair.replace("-", "–")} {t("seconds")}
                  </option>
                ))}
              </select>
            </label>
            {quick.campaign}
            <button
              className="primary"
              disabled={
                running ||
                !modelReady ||
                jobs.some((j) => j.kind === "preview" && activeJob(j)) ||
                (opt.provider !== "local" && !opt.consent)
              }
              onClick={() =>
                start(opt.provider === "local" ? "offline" : "auto")
              }
            >
              {t("generate")}
            </button>
            <small>
              {opt.provider === "local"
                ? t("providerLocal") + " V4"
                : opt.provider === "groq"
                  ? "Groq"
                  : "Gemini"}
            </small>
            {!modelReady && (
              <p>
                {t("advanced")} · {t("chooseCachedModel")}
              </p>
            )}
            {opt.provider !== "local" && !opt.consent && (
              <p>{t("needConsent")}</p>
            )}
          </>
        }
      />
    );
  return (
    <div className="generate">
      <div className="row">
        {controls}
        {approvedId && (
          <button
            disabled={pending}
            onClick={async () => {
              busy(true);
              try {
                const r = await api(
                  "/revisions/" + approvedId + "/variant",
                  editing,
                );
                await loadDraft(r.id);
              } finally {
                busy(false);
              }
            }}
          >
            {t("createVariant")}
          </button>
        )}
      </div>
      <label>
        {t("highlightProvider")}
        <select
          value={opt.provider}
          disabled={running}
          onChange={(e) =>
            patch({
              provider: e.target.value,
              consent: false,
              images: false,
              refine: false,
            })
          }
        >
          <option value="local">{t("providerLocal")}</option>
          <option value="groq">{t("providerGroq")}</option>
          <option value="gemini">{t("providerGemini")}</option>
        </select>
      </label>
      {opt.provider === "local" ? (
        <p>{t("localRunsOfflineNote")}</p>
      ) : (
        <>
          <p>
            {opt.provider === "groq"
              ? t("providerPrivacyGroq")
              : t("providerPrivacyGemini")}
          </p>
          <label className="check">
            <input
              type="checkbox"
              checked={opt.consent}
              onChange={(e) =>
                patch({ consent: e.target.checked, images: false })
              }
            />
            {t("authorizeProvider", {
              model:
                opt.provider === "groq"
                  ? "Groq openai/gpt-oss-120b"
                  : info.gemini_model || t("modelUnset"),
            })}
          </label>
        </>
      )}
      <div className="row">
        <button
          className="primary"
          disabled={running || !opt.consent}
          onClick={() => start("auto")}
        >
          {t("autoGenerateClips")}
        </button>
        <button
          title={t("findOfflineTitle")}
          disabled={running}
          onClick={() => start("offline")}
        >
          {t("findOfflineHighlights")}
        </button>
        <button disabled={running} onClick={() => start("range")}>
          {t("autoEditRange")}
        </button>
        <small>
          {t("rangeSummary", {
            a: secs(plan.start),
            b: secs(plan.end),
            model: opt.model,
            lang: opt.language,
          })}
        </small>
      </div>
      {!info.cached_models.includes(opt.model) && (
        <p>{t("chooseCachedModel")}</p>
      )}
      {job && (
        <div className="row" role="status">
          <b>
            {job.state} · {job.stage}
          </b>
          {job.state === "RUNNING" && (
            <progress
              value={job.total ? job.done : undefined}
              max={job.total || 1}
            />
          )}
          {job.error && <span className="warn">{job.error}</span>}
        </div>
      )}
      {data && (
        <>
          <small>
            {reviewMessage(lang, data.message)} · {data.language} / {data.model}{" "}
            {data.coverage && data.coverage.join("/") + " windows"}
          </small>
          {data.limits && (
            <p>{t("selectionRangeNote", { range: data.limits.join("–") })}</p>
          )}
          {!!data.rejections?.length && (
            <details>
              <summary>{t("excludedRanges")}</summary>
              {data.rejections.map((r, i) => (
                <p key={i}>
                  {secs(r.start)}–{secs(r.end)} s ·{" "}
                  {reviewMessage(lang, r.reason)}
                </p>
              ))}
            </details>
          )}
          <div className="results">
            {data.candidates.map((c) => {
              const e = c.editing,
                rev = p.revisions.find((r) => r.id === c.draft);
              const find = (kind: string) =>
                (c.draft &&
                  jobs.find(
                    (j) => j.kind === kind && j.payload.revision === c.draft,
                  )) ||
                undefined;
              const prev = find("preview"),
                out = find("export"),
                result = prev?.result;
              return (
                <article key={c.id}>
                  <div className="row">
                    <b>
                      {c.local
                        ? c.heuristic != null
                          ? t("offlineHeuristic", { n: c.heuristic })
                          : t("unscored")
                        : t("providerRubric", {
                            provider: c.provider === "groq" ? "Groq" : "Gemini",
                            n: c.score,
                          })}{" "}
                      · {c.title}
                    </b>
                    {c.draft && (
                      <button onClick={() => loadDraft(c.draft!)}>
                        {t("reviewEdit")}
                      </button>
                    )}
                    {out?.state === "COMPLETED" && (
                      <a
                        href={base + "/jobs/" + out.id + "/files/video.mp4"}
                        download
                      >
                        {t("downloadMp4")}
                      </a>
                    )}
                  </div>
                  {c.signals && (
                    <p>
                      {t("providerLocal")} ·{" "}
                      {c.signals.map((s) => reviewMessage(lang, s)).join(" · ")}{" "}
                      · {secs(c.start)}–{secs(c.end)}s
                    </p>
                  )}
                  {c.review?.map((w) => (
                    <small className="warn" key={w}>
                      {reviewMessage(lang, w)}
                    </small>
                  ))}
                  {c.components && (
                    <small>
                      {lang === "ru" ? "Баллы" : "Points"} ·{" "}
                      {Object.entries(c.components)
                        .map(
                          ([key, value]) =>
                            reviewMessage(lang, key) + " " + value,
                        )
                        .join(" · ")}
                    </small>
                  )}
                  {!c.local && (
                    <p>
                      {c.strengths} {c.weaknesses}
                    </p>
                  )}
                  {e && (
                    <>
                      <div>
                        {secs(e.duration)}s · {e.preset} · {e.genre} (
                        {Math.round(e.confidence * 100)}% heuristic)
                        {e.genre !== e.selected ? " → " + e.selected : ""}
                      </div>
                      <div>
                        {result?.layout ?? e.layout} · {e.style} · {e.captions}{" "}
                        cues · {e.uncertain} low confidence ·{" "}
                        {result?.zoom_events ?? e.zooms} zooms · {e.cuts} cuts ·{" "}
                        {e.level ? "Leveled" : "Original audio"}
                      </div>
                    </>
                  )}
                  <small>
                    Preview {prev?.state ?? "pending"} ·{" "}
                    {rev?.approved ? "Approved" : "Needs approval"} · Export{" "}
                    {out?.state ?? "pending"}
                  </small>
                  {prev?.state === "RUNNING" && (
                    <progress
                      value={prev.total ? prev.done : undefined}
                      max={prev.total || 1}
                    />
                  )}
                  {prev?.error || out?.error || result?.warnings?.length ? (
                    <p className="warn">
                      {prev?.error || out?.error || result?.warnings?.join(" ")}
                    </p>
                  ) : null}
                </article>
              );
            })}
          </div>
        </>
      )}
      <details>
        <summary>
          {t("transcriptionMoments")}
          {data && " " + t("wordsSuffix", { n: data.words.length })}
        </summary>
        <div className="row">
          <label>
            {t("whisperCpu")}
            <select
              value={opt.model}
              onChange={(e) => patch({ model: e.target.value })}
            >
              {["tiny", "base", "small", "medium"].map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
          </label>
          <label>
            {t("language")}
            <select
              value={opt.language}
              onChange={(e) => patch({ language: e.target.value })}
            >
              {["auto", "en", "ru"].map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={opt.download}
              onChange={(e) => patch({ download: e.target.checked })}
            />
            {t("allowModelDownload")}
          </label>
        </div>
        <div className="row">
          <input
            placeholder={t("audiencePlaceholder")}
            value={opt.audience}
            onChange={(e) => patch({ audience: e.target.value })}
          />
          {(["minimum", "maximum"] as const).map((k) => (
            <label key={k}>
              {t(k === "minimum" ? "minimumS" : "maximumS")}
              <input
                type="number"
                value={opt[k]}
                onChange={(e) => patch({ [k]: +e.target.value })}
              />
            </label>
          ))}
        </div>
        {opt.consent && (
          <>
            <div className="row">
              <select
                aria-label={t("scoreProfileAria")}
                value={opt.profile}
                onChange={(e) => patch({ profile: e.target.value })}
              >
                {Object.entries(profiles).map(([id, x]) => (
                  <option key={id} value={id}>
                    {x.name}
                  </option>
                ))}
              </select>
            </div>
            <label className="check">
              <input
                type="checkbox"
                checked={opt.refine}
                onChange={(e) =>
                  patch({ refine: e.target.checked, images: false })
                }
              />
              {t("secondReview")}
            </label>
            {opt.provider === "gemini" && opt.refine && (
              <label className="check">
                <input
                  type="checkbox"
                  disabled={!info.images}
                  checked={opt.images}
                  onChange={(e) => patch({ images: e.target.checked })}
                />
                {t("authorizeStills")} {info.images ? "" : t("disabledInEnv")}
              </label>
            )}
          </>
        )}
        <div className="row">
          <button disabled={running} onClick={() => start("transcribe")}>
            {t("transcribeLocally")}
          </button>
          {job && (
            <small>
              {job.state} · {job.stage}
            </small>
          )}
        </div>
        {data && (
          <>
            <b>
              {reviewMessage(lang, data.message)} · {data.language} ·{" "}
              {data.model}{" "}
              {data.coverage && data.coverage.join("/") + " windows"}
            </b>
            <div className="row">
              {data.draft && (
                <button onClick={() => loadDraft(data.draft!)}>
                  {t("openTopDraft")}
                </button>
              )}
              <a href={base + path + "/original.srt"}>{t("originalSrt")}</a>
              <button onClick={() => useRange(plan.start, plan.end)}>
                {t("replaceCaptionsFromTranscript")}
              </button>
              <button
                disabled={running}
                onClick={async () => {
                  busy(true);
                  try {
                    const cuts = await api(path + "/pause-edits", {
                      plan,
                      editing,
                    });
                    if (latestPlan.current !== plan) return;
                    if (plan.cuts.length && !window.confirm(t("replaceCuts")))
                      return;
                    edit({ cuts });
                  } catch (error) {
                    window.alert(String(error));
                  } finally {
                    busy(false);
                  }
                }}
              >
                {t("shortenMeasuredPauses")}
              </button>
            </div>
            <input
              placeholder={t("findWordsPlaceholder")}
              value={query}
              onChange={(e) => search(e.target.value)}
            />
            {data.candidates
              .filter(
                (c) =>
                  !c.local &&
                  [c.title, ...c.categories, ...c.evidence_text]
                    .join(" ")
                    .toLowerCase()
                    .includes(query.toLowerCase()),
              )
              .map((c) => (
                <article key={c.id}>
                  <b>
                    {t("providerRubric", {
                      provider: c.provider === "groq" ? "Groq" : "Gemini",
                      n: c.score,
                    })}{" "}
                    · {c.title}
                  </b>
                  <p>
                    {c.categories.join(" · ")} · Uncertainty {c.uncertainty} ·{" "}
                    {c.prompt} · {c.images || 0} stills
                  </p>
                  <p>
                    {c.strengths} {c.weaknesses}
                  </p>
                  <p>{c.evidence_text.join(" … ")}</p>
                  <small>
                    {Object.entries(c.rubric)
                      .map(([k, v]) => k + " " + (v ?? "unknown"))
                      .join(" · ")}{" "}
                    · pause penalty {c.pause_penalty}
                  </small>
                  <div className="row">
                    <button
                      onClick={() =>
                        c.draft
                          ? loadDraft(c.draft)
                          : useRange(c.start, c.end, c)
                      }
                    >
                      Review {secs(c.start)}–{secs(c.end)}s
                    </button>
                    {c.alternatives.map(([a, b], i) => (
                      <button key={i} onClick={() => useRange(a, b, c)}>
                        Variant {i + 1}
                      </button>
                    ))}
                  </div>
                </article>
              ))}
            <div className="scroll">
              {data.sentences
                .filter((s) =>
                  s.text.toLowerCase().includes(query.toLowerCase()),
                )
                .map((s) => (
                  <p key={s.start}>
                    <button onClick={() => seek(s.start)}>
                      {secs(s.start)}
                    </button>{" "}
                    {s.text}{" "}
                    <button onClick={() => edit({ start: s.start })}>In</button>{" "}
                    <button onClick={() => edit({ end: s.end })}>Out</button>
                  </p>
                ))}
            </div>
            <p>
              Low confidence ·{" "}
              {data.words
                .filter((w) => w.confidence != null && w.confidence < 0.6)
                .slice(0, 25)
                .map((w) => (
                  <button key={w.start} onClick={() => seek(w.start)}>
                    {w.text}
                  </button>
                ))}
            </p>
          </>
        )}
      </details>
    </div>
  );
}
