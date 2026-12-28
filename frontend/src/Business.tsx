import { useState, useEffect } from "react";
import { api, type Project, type Plan, type Job } from "./main";
import { useI18n } from "./i18n";
const platforms = ["TikTok", "Reels", "Shorts"];
const blank = {
  name: "",
  instructions: "",
  reference: "",
  checked: null as string | null,
  minimum: 15,
  maximum: 90,
  platforms,
  captions: false,
  no_cuts: false,
  no_zoom: false,
  disclosure: "",
  rules: "",
  topics: "",
  excluded: "",
};
type Campaign = typeof blank;
export function CampaignPanel({
  compact,
  p,
  plan,
  edit,
  refresh,
  renew,
}: {
  compact?: boolean;
  p: Project;
  plan: Plan;
  edit: (x: Partial<Plan>) => void;
  refresh: () => Promise<void>;
  renew: () => void;
}) {
  const { t } = useI18n();
  const [campaigns, list] = useState<Record<string, Campaign>>({}),
    [c, set] = useState(blank),
    [check, show] = useState<{ blocked: string[]; review: string[] }>(),
    [ids, select] = useState<string[]>([]);
  const [review, reviewed] = useState<{
    text: string;
    proposed: Partial<Campaign>;
    manual: string[];
  }>();
  const [confirmed, confirmBrief] = useState(false);
  const path = "/projects/" + p.id;
  async function extract() {
    const text = c.instructions;
    busy(true);
    try {
      const result = await api("/campaigns/extract", { instructions: text });
      reviewed({ ...result, text });
    } finally {
      busy(false);
    }
  }
  const [pending, busy] = useState(false);
  async function suggestions() {
    if (!window.confirm(t("suggestCopyConfirm"))) return;
    busy(true);
    try {
      edit({ metadata: await api(path + "/suggest?consent=true", plan) });
    } finally {
      busy(false);
    }
  }
  const reload = async () => {
    const data = await api("/campaigns");
    list(data);
    set({ ...blank, ...data[p.campaign || ""] });
    reviewed(undefined);
    confirmBrief(false);
  };
  useEffect(() => {
    reload();
  }, [p.campaign]);
  useEffect(() => {
    show(undefined);
  }, [plan, p.campaign]);
  async function assign(key: string) {
    await api(path + "/campaign?key=" + key, {});
    renew();
    await refresh();
    if (key === p.campaign) await reload();
  }
  async function save(change: boolean) {
    if (c.instructions && !confirmed) return;
    if (
      !window.confirm(
        t("saveCampaignConfirm") +
          (change ? t("saveCampaignShared") : t("saveCampaignLocal")),
      )
    )
      return;
    const r = await api(
      "/campaigns?confirmed=" +
        confirmed +
        (change ? "&replace=" + p.campaign : ""),
      c,
    );
    await assign(r.id);
  }
  const selector = (
    <select
      aria-label={t("activeCampaignAria")}
      value={p.campaign || ""}
      onChange={(e) => assign(e.target.value)}
    >
      <option value="">{t("generic")}</option>
      {Object.entries(campaigns).map(([id, x]) => (
        <option key={id} value={id}>
          {x.name}
        </option>
      ))}
    </select>
  );
  if (compact)
    return (
      <label>
        {t("campaignChoice")}
        {selector}
      </label>
    );
  return (
    <details>
      <summary>
        {t("campaignBatch")} ·{" "}
        {campaigns[p.campaign || ""]?.name || t("generic")}
      </summary>
      <div className="row">
        {selector}
        <input
          placeholder={t("profileNamePlaceholder")}
          value={c.name}
          onChange={(e) => set({ ...c, name: e.target.value })}
        />
        <input
          placeholder={t("offerRefPlaceholder")}
          value={c.reference}
          onChange={(e) => set({ ...c, reference: e.target.value })}
        />
        <label>
          {t("rulesChecked")}
          <input
            type="date"
            value={c.checked || ""}
            onChange={(e) => set({ ...c, checked: e.target.value || null })}
          />
        </label>
        {(["minimum", "maximum"] as const).map((k) => (
          <label key={k}>
            {t(k === "minimum" ? "minimumSeconds" : "maximumSeconds")}
            <input
              type="number"
              value={c[k]}
              onChange={(e) => set({ ...c, [k]: +e.target.value })}
            />
          </label>
        ))}
      </div>
      <div className="row">
        {platforms.map((x) => (
          <label key={x} className="check">
            <input
              type="checkbox"
              aria-label={t("eligibleAria", { platform: x })}
              checked={c.platforms.includes(x)}
              onChange={(e) =>
                set({
                  ...c,
                  platforms: e.target.checked
                    ? [...c.platforms, x]
                    : c.platforms.filter((a) => a !== x),
                })
              }
            />
            {x}
          </label>
        ))}
        {(["captions", "no_cuts", "no_zoom"] as const).map((k) => (
          <label key={k} className="check">
            <input
              type="checkbox"
              checked={c[k]}
              onChange={(e) => set({ ...c, [k]: e.target.checked })}
            />
            {t(`rule_${k}`)}
          </label>
        ))}
      </div>
      <h3>{t("whopInstructions")}</h3>
      <label>
        {t("originalInstructions")}
        <textarea
          rows={6}
          maxLength={16000}
          style={{ width: "100%" }}
          placeholder={
            "Duration: 20–35 seconds\nPreferred topics: gaming\nExclude: gambling\nCaptions required\nDisclosure: #ad"
          }
          value={c.instructions}
          onChange={(e) => {
            set({ ...c, instructions: e.target.value });
            reviewed(undefined);
            confirmBrief(false);
          }}
        />
      </label>
      <div className="row">
        <button disabled={pending || !c.instructions.trim()} onClick={extract}>
          {t("reviewExtractedRules")}
        </button>
      </div>
      {review && review.text === c.instructions && (
        <div>
          <p>{t("suggestedFieldsNote")}</p>
          {Object.entries(review.proposed).map(([k, v]) => (
            <p key={k}>
              {k} · {String(v)}
            </p>
          ))}
          {review.manual.map((line) => (
            <p className="warn" key={line}>
              {t("manualReviewPrefix", { line })}
            </p>
          ))}
          <div className="row">
            <button
              disabled={!Object.keys(review.proposed).length || confirmed}
              onClick={() => {
                set({ ...c, ...review.proposed });
                confirmBrief(true);
              }}
            >
              {t("confirmProposedFields")}
            </button>
            <button disabled={confirmed} onClick={() => confirmBrief(true)}>
              {t("useManualFields")}
            </button>
          </div>
          {confirmed && <p role="status">{t("confirmedStatusNote")}</p>}
        </div>
      )}
      <p>{t("automaticChecksNote")}</p>
      <div className="campaign-grid">
        <label>
          {t("topicsLabel")}
          <input
            placeholder={t("topicsPlaceholder")}
            value={c.topics ?? ""}
            onChange={(e) => set({ ...c, topics: e.target.value })}
          />
        </label>
        <label>
          {t("excludedLabel")}
          <input
            placeholder={t("excludedPlaceholder")}
            value={c.excluded ?? ""}
            onChange={(e) => set({ ...c, excluded: e.target.value })}
          />
        </label>
        <label>
          {t("disclosureLabel")}
          <input
            placeholder={t("disclosurePlaceholder")}
            value={c.disclosure}
            onChange={(e) => set({ ...c, disclosure: e.target.value })}
          />
        </label>
        <label className="span-2">
          {t("rulesNotesLabel")}
          <textarea
            rows={2}
            placeholder={t("rulesNotesPlaceholder")}
            value={c.rules}
            onChange={(e) => set({ ...c, rules: e.target.value })}
          />
        </label>
      </div>
      <div className="row">
        <button
          disabled={pending || (!!c.instructions && !confirmed)}
          onClick={() => save(false)}
        >
          {t("createAndAttach")}
        </button>
        {p.campaign && (
          <button
            disabled={pending || (!!c.instructions && !confirmed)}
            onClick={() => save(true)}
          >
            {t("updateSharedProfile")}
          </button>
        )}
      </div>
      <p>{t("platformTextNote")}</p>
      {campaigns[p.campaign || ""]?.disclosure && (
        <p>
          {t("includeDisclosureNote", {
            d: campaigns[p.campaign || ""].disclosure,
          })}
        </p>
      )}
      <button disabled={pending} onClick={suggestions}>
        {pending ? t("requesting") : t("suggestCopyGemini")}
      </button>
      <div className="campaign-grid">
        {platforms.map((x) => (
          <label key={x}>
            {x}
            <textarea
              rows={2}
              aria-label={t("copyAria", { platform: x })}
              value={plan.metadata[x] || ""}
              onChange={(e) =>
                edit({ metadata: { ...plan.metadata, [x]: e.target.value } })
              }
            />
          </label>
        ))}
      </div>
      <button onClick={async () => show(await api(path + "/check", plan))}>
        {t("checkCurrentEdit")}
      </button>
      {check && (
        <>
          {check.blocked.map((x) => (
            <p key={x} className="warn">
              {x}
            </p>
          ))}
          {check.review.map((x) => (
            <p key={x}>{t("manualReviewPrefix", { line: x })}</p>
          ))}
        </>
      )}
      <div className="row">
        {p.revisions.map((r, i) =>
          r.approved ? (
            <label className="check" key={r.id}>
              <input
                type="checkbox"
                checked={ids.includes(r.id)}
                onChange={(e) =>
                  select(
                    e.target.checked
                      ? [...ids, r.id]
                      : ids.filter((x) => x !== r.id),
                  )
                }
              />
              v{p.revisions.length - i}
            </label>
          ) : null,
        )}
        <button
          disabled={!ids.length}
          onClick={async () => {
            await api(path + "/batch", ids);
            select([]);
          }}
        >
          {t("exportSelected", { n: ids.length })}
        </button>
      </div>
    </details>
  );
}
type Analytics = {
  cohorts: {
    campaign: string;
    platform: string;
    hours: number;
    n: number;
    views: number | null;
  }[];
  rows: Record<string, string | number | null>[];
};
type Profile = {
  name: string;
  threshold: number;
  weights: Record<string, number>;
};
export function Outcomes({ jobs }: { jobs: Job[] }) {
  const { t } = useI18n();
  const [data, show] = useState<Analytics>(),
    [profile, set] = useState<Profile>(),
    [profiles, list] = useState<Record<string, Profile>>({});
  const completedExports = jobs.filter(
    (j) => j.kind === "export" && j.state === "COMPLETED",
  );
  const reload = async () => {
    show(await api("/analytics"));
    const p = await api("/profiles");
    list(p);
    set(p.baseline);
  };
  useEffect(() => {
    reload();
  }, []);
  return (
    <>
      <h2>{t("publicationOutcomes")}</h2>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          const f = e.currentTarget;
          const { job, ...fields } = Object.fromEntries(new FormData(f));
          const payload = Object.fromEntries(
            Object.entries(fields).filter(([, v]) => v !== ""),
          );
          await api("/exports/" + job + "/outcomes", payload);
          f.reset();
          await reload();
        }}
      >
        <div className="outcome-grid">
          <label>
            {t("exportField")}
            <select name="job" required disabled={!completedExports.length}>
              {!completedExports.length && (
                <option value="">{t("noCompletedExports")}</option>
              )}
              {completedExports.map((j) => (
                <option value={j.id} key={j.id}>
                  {j.id.slice(0, 8)} · {j.payload.revision.slice(0, 8)}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t("platformField")}
            <select name="platform">
              {platforms.map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          <label>
            {t("publishedField")}
            <input name="published" type="date" required />
          </label>
          <label>
            {t("campaignStatusField")}
            <select name="status">
              {["unknown", "pending", "approved", "rejected"].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          <label style={{ flex: "1 1 220px" }}>
            {t("postUrlField")}
            <input name="url" type="url" placeholder="https://…" />
          </label>
        </div>
        <div className="outcome-grid">
          {[
            "window_hours",
            "views",
            "watch_seconds",
            "completion",
            "likes",
            "comments",
            "shares",
            "saves",
          ].map((x) => (
            <label key={x}>
              {x.replace("_", " ")}
              {x === "completion" ? " %" : ""}
              <input
                type="number"
                name={x}
                min={x === "window_hours" ? 1 : 0}
                step={["completion", "watch_seconds"].includes(x) ? ".01" : "1"}
                required={x === "window_hours"}
              />
            </label>
          ))}
          <button disabled={!completedExports.length}>
            {t("recordObservation")}
          </button>
        </div>
      </form>
      <p>{t("outcomesNote")}</p>
      {data?.cohorts.map((x, i) => (
        <article key={i}>
          {x.campaign} · {x.platform} · {x.hours}h · n={x.n} ·{" "}
          {t("medianViews")} {x.views ?? t("unknown")}{" "}
          {x.n < 20 && t("limitedSample")}
        </article>
      ))}
      <details>
        <summary>{t("history")}</summary>
        {data?.rows.map((x) => (
          <p key={x.id}>{JSON.stringify(x)}</p>
        ))}
      </details>
      {profile && (
        <details>
          <summary>{t("scoringProfiles")}</summary>
          <p>{t("scoringProfilesNote")}</p>
          <div className="row">
            <select
              aria-label={t("sourceProfileAria")}
              onChange={(e) => set(profiles[e.target.value])}
            >
              {Object.entries(profiles).map(([id, x]) => (
                <option key={id} value={id}>
                  {x.name}
                </option>
              ))}
            </select>
            <input
              aria-label={t("profileNameAria")}
              value={profile.name}
              onChange={(e) => set({ ...profile, name: e.target.value })}
            />
            {Object.entries(profile.weights).map(([k, v]) => (
              <label key={k}>
                {k}
                <input
                  type="number"
                  value={v}
                  onChange={(e) =>
                    set({
                      ...profile,
                      weights: { ...profile.weights, [k]: +e.target.value },
                    })
                  }
                />
              </label>
            ))}
            <label>
              {t("threshold")}
              <input
                type="number"
                value={profile.threshold}
                onChange={(e) =>
                  set({ ...profile, threshold: +e.target.value })
                }
              />
            </label>
            <button
              onClick={async () => {
                await api("/profiles", profile);
                await reload();
              }}
            >
              {t("saveNewProfile")}
            </button>
          </div>
        </details>
      )}
    </>
  );
}
export function Usage() {
  const { t } = useI18n();
  const [usage, show] = useState<{
    limits: Record<string, number>;
    requests: Record<string, unknown>[];
  }>();
  useEffect(() => {
    api("/usage").then(show);
  }, []);
  return (
    <details>
      <summary>{t("geminiHistory")}</summary>
      <p>
        {t("limits")}: {JSON.stringify(usage?.limits ?? {})}
      </p>
      {usage?.requests?.length ? (
        usage.requests.map((r, i) => <p key={i}>{JSON.stringify(r)}</p>)
      ) : (
        <p>{t("noRequestsYet")}</p>
      )}
    </details>
  );
}
