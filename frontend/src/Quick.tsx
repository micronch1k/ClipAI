import { useEffect, useRef, useState, type ReactNode } from "react";
import { base, type Project, type Job } from "./main";
import { hasDraft } from "./drafts";
import type { Candidate } from "./Analysis";
import { reviewMessage, useI18n } from "./i18n";

export type Review = {
  id: string;
  changed: boolean;
  revisionPicker: ReactNode;
  campaign: ReactNode;
  exportRevision: (rid: string) => Promise<void>;
  action: (kind: string) => Promise<void>;
  advanced: () => void;
  refresh: () => Promise<void>;
};
export const activeJob = (j?: Job) =>
  !!j &&
  ["PLANNED", "QUEUED", "RUNNING", "PAUSING", "CANCELLING"].includes(j.state);
const url = (j: Job) => base + "/jobs/" + j.id + "/files/video.mp4";
function problem(j?: Job) {
  if (!j || activeJob(j) || j.state === "COMPLETED") return;
  return j.state === "FAILED"
    ? "failedJob"
    : j.state === "CANCELLED"
      ? "cancelledJob"
      : "waitingJob";
}
function clipStatus(
  render: Job | undefined,
  file: Job | undefined,
  approved: boolean,
) {
  if (activeJob(render)) return "rendering";
  if (render?.state === "CANCELLED") return "retryCancelled";
  if (render?.state === "FAILED") return "retryFailed";
  if (render?.state !== "COMPLETED") return problem(render) ?? "needsPreview";
  if (activeJob(file)) return "exporting";
  if (file?.state === "COMPLETED") return "exported";
  return problem(file) ?? (approved ? "reviewed" : "readyReview");
}
function Progress({ job }: { job?: Job }) {
  const { t } = useI18n();
  return (
    <>
      {job?.state === "RUNNING" && job.total > 0 && (
        <progress value={job.done} max={job.total} />
      )}
      {job?.error && (
        <details>
          <summary>{t("detailsJob")}</summary>
          {job.error}
        </details>
      )}
    </>
  );
}

export function Quick({
  review,
  p,
  jobs,
  job,
  running,
  loaded,
  fresh,
  candidates,
  controls,
  layoutControl,
  load,
  transcriptOnly,
}: {
  review: Review;
  p: Project;
  jobs: Job[];
  job?: Job;
  running: boolean;
  loaded: boolean;
  fresh: boolean;
  candidates: Candidate[];
  controls: ReactNode;
  layoutControl: ReactNode;
  load: (id: string) => Promise<void>;
  transcriptOnly: boolean;
}) {
  const { t, lang } = useI18n();
  const { id, changed, action } = review;
  const [clock, seek] = useState({ id: "", elapsed: 0 });
  const [playable, ready] = useState("");
  const [broken, fail] = useState("");
  const handled = useRef("");
  const first = candidates.find((c) => c.draft)?.draft;
  useEffect(() => {
    if (
      !loaded ||
      running ||
      !first ||
      handled.current === (job?.id ?? "saved")
    )
      return;
    handled.current = job?.id ?? "saved";
    if (
      !changed &&
      (!id || (fresh && job?.state === "COMPLETED")) &&
      first !== id
    )
      void load(first);
    else if (!p.revisions.some((r) => r.id === first)) void review.refresh();
  }, [loaded, running, first, job?.id, id, changed, fresh]);
  const latest = (rid: string, kind: string) =>
    jobs.find((j) => j.payload.revision === rid && j.kind === kind);
  const preview = changed ? undefined : latest(id, "preview");
  const output = changed ? undefined : latest(id, "export");
  const approved = !changed && p.revisions.find((r) => r.id === id)?.approved;
  const rendered = preview?.state === "COMPLETED";
  const canReview =
    rendered && playable === preview.id && broken !== preview.id;
  const pending =
    jobs.find((j) => j.kind === "preview" && j.state === "RUNNING") ??
    jobs.find((j) => j.kind === "preview" && activeJob(j));
  function generationStatus() {
    if (job?.state === "QUEUED") return "queued";
    if (running)
      return /Comparing|Semantic|Planning|selection/i.test(job?.stage ?? "")
        ? "selecting"
        : "analyzing";
    if (problem(job)) return problem(job);
    if (pending) return "rendering";
    if (!loaded) return "loadingClip";
    if (transcriptOnly) return "transcriptDone";
    if (job && !candidates.length) return "zero";
    if (!job) return "imported";
  }
  const status = generationStatus();
  function playerStatus() {
    if (changed) return "previewOutOfDate";
    if (!id) return status && status !== "imported" ? status : "emptyPreview";
    if (rendered && broken === preview.id) return "badClip";
    if (rendered && !canReview) return "loadingClip";
    return clipStatus(preview, output, !!approved);
  }
  const state = playerStatus();
  const select = async (rid: string, edit = false) => {
    if (rid !== id) await load(rid);
    if (edit) review.advanced();
    window.scrollTo(0, 0);
  };
  return (
    <>
      <div className="quickGrid">
        <div className="panel settings">
          <h2>{t("quick")}</h2>
          <div className="sourceLine">
            <video
              muted
              preload="metadata"
              aria-label={t("sourceClips")}
              src={base + "/projects/" + p.id + "/source#t=0.2"}
            />
            <div>
              <b>{t("sourceClips")}</b>
              <div>{p.name}</div>
            </div>
          </div>
          {controls}
          <div role="status">
            {status && t(status)}
            <Progress job={running ? job : (pending ?? job)} />
          </div>
        </div>
        <div className="panel screen">
          <div className="row">
            <b>{t("previewTitle")} · 9:16</b>
            {review.revisionPicker}
          </div>
          <div className="viewer">
            {rendered && broken !== preview.id && (
              <video
                key={preview.id}
                className="portrait"
                controls
                playsInline
                onTimeUpdate={(e) =>
                  seek({ id: preview.id, elapsed: e.currentTarget.currentTime })
                }
                src={url(preview)}
                onLoadedData={(e) => {
                  seek({
                    id: preview.id,
                    elapsed: e.currentTarget.currentTime,
                  });
                  ready(preview.id);
                }}
                onError={() => fail(preview.id)}
              />
            )}
            {!canReview && (
              <div role="status" className="empty">
                <span>▷</span>
                {t(state)}
                <Progress job={preview} />
              </div>
            )}
          </div>
          {canReview && (
            <div role="status">
              <time>
                {(clock.id === preview.id ? clock.elapsed : 0).toFixed(1)} /{" "}
                {((preview.result?.duration ?? 0) / 1000).toFixed(1)}{" "}
                {t("seconds")}
              </time>{" "}
              · {t(state)} <Progress job={output} />
            </div>
          )}
          {layoutControl}
          {candidates
            .find((c) => c.draft === id)
            ?.review?.map((w) => (
              <small key={w} className="warn">
                {reviewMessage(lang, w)}
              </small>
            ))}
          {preview?.result?.warnings?.map((w) => (
            <small key={w} className="warn">
              {reviewMessage(lang, w)}
            </small>
          ))}
          <div className="row">
            {(!canReview || changed) && (
              <button
                disabled={
                  activeJob(preview) ||
                  (!id && !changed) ||
                  (!!rendered && broken !== preview.id)
                }
                onClick={() => action("preview")}
              >
                {t("renderClip")}
              </button>
            )}
            {!approved ? (
              <button disabled={!canReview} onClick={() => action("approve")}>
                {t("approveVersion")}
              </button>
            ) : output?.state === "COMPLETED" ? (
              <a download href={url(output)}>
                {t("downloadClip")}
              </a>
            ) : (
              <button
                disabled={!canReview || activeJob(output)}
                onClick={() => action("export")}
              >
                {t("exportMp4")}
              </button>
            )}
          </div>
        </div>
      </div>
      {!!candidates.length && (
        <>
          <h2>
            {t("clips")} · {candidates.length}
          </h2>
          <div className="cards">
            {candidates.map((c, i) => {
              const rid = c.draft;
              const render = (rid && latest(rid, "preview")) || undefined;
              const file = (rid && latest(rid, "export")) || undefined;
              const stale = rid && hasDraft(p.id, rid);
              const ok =
                !stale && p.revisions.find((r) => r.id === rid)?.approved;
              const done = render?.state === "COMPLETED";
              const label = !rid
                ? "noDraft"
                : stale
                  ? "previewOutOfDate"
                  : clipStatus(render, file, !!ok);
              return (
                <article
                  key={c.id}
                  className={rid && rid === id ? "selected" : ""}
                >
                  <div className="cardInfo">
                    {done && !stale && (
                      <video
                        muted
                        preload="metadata"
                        src={url(render) + "#t=0.2"}
                      />
                    )}
                    <div>
                      <small>
                        {String(i + 1).padStart(2, "0")} /{" "}
                        {Math.round(
                          (render?.result?.duration ??
                            c.editing?.duration ??
                            c.end - c.start) / 1000,
                        )}{" "}
                        {t("seconds")}
                      </small>
                      <h4>{c.title || p.name}</h4>
                      {t(label)}
                    </div>
                  </div>
                  {rid && (
                    <div className="row">
                      <button onClick={() => select(rid)}>
                        {t("preview")}
                      </button>
                      <button onClick={() => select(rid, true)}>
                        {t("editClip")}
                      </button>
                      {ok && file?.state === "COMPLETED" ? (
                        <a download href={url(file)}>
                          MP4
                        </a>
                      ) : (
                        <button
                          disabled={!ok || !done || activeJob(file)}
                          onClick={() => review.exportRevision(rid)}
                        >
                          {t("exportClip")}
                        </button>
                      )}
                    </div>
                  )}
                </article>
              );
            })}
          </div>
        </>
      )}
    </>
  );
}
