import { useEffect, useState, useRef } from "react";
import { useI18n } from "./i18n";
import { captionDefaults, captionName, captionStyles } from "./subtitles";

export type Camera = { x: number; y: number; w: number; h: number };
export const corner = { x: 0, y: 0, w: 0.28, h: 0.32 };
export type Settings = {
  preset: string;
  genre: string;
  framing: string;
  camera?: Camera;
  pacing?: string;
  style?: string;
  max_zoom?: number;
  size?: number;
  color?: string;
  spacing: number;
  ramp: number;
  hold: number;
  level: boolean;
  anchor: number;
};
const presets = [
  "Podcast Viral",
  "Gaming and Streamer",
  "Educational Creator",
  "Clean Minimal",
];
const genres = {
  Auto: "autoFraming",
  "Single-speaker podcast": "soloPodcast",
  "Multi-speaker podcast": "groupPodcast",
  Interview: "interviewGenre",
  "Gaming livestream": "gamingGenre",
  Reaction: "reactionGenre",
  Educational: "educationGenre",
  "Screen recording": "screenGenre",
  "Talking head": "speakerGenre",
  Mixed: "mixedGenre",
} as const;
const compositions = {
  auto: "autoFraming",
  fit: "framingFit",
  crop: "framingCrop",
  stage: "framingStage",
  track: "framingTrack",
  group: "framingGroup",
  split: "framingSplit",
  stream: "framingStream",
} as const;
export function QuickLayout({
  value,
  onChange,
  current = false,
}: {
  value: string;
  onChange: (layout: string) => void;
  current?: boolean;
}) {
  const { t } = useI18n();
  return (
    <label>
      {t(current ? "clipLayout" : "newLayout")}
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {(!current || value === "auto") && (
          <option value="auto">
            {t(current ? "experimentalSpeaker" : "recommendedLayout")}
          </option>
        )}
        <option value="track">{t("speakerLayout")}</option>
        <option value="group">{t("framingGroup")}</option>
        <option value="fit">{t("fullLayout")}</option>
        {["split", "stage", "stream", "manual_split", "crop"].includes(
          value,
        ) && (
          <option value={value}>
            {t(
              value === "manual_split"
                ? "framingManualSplit"
                : compositions[value as keyof typeof compositions],
            )}
          </option>
        )}
      </select>
    </label>
  );
}
const defaults = (preset: string): Settings => ({
  preset,
  genre: "Auto",
  framing: "auto",
  spacing: 7000,
  ramp: 450,
  hold: 550,
  level: true,
  anchor: 0.5,
});
type Library = {
  current: string;
  values: Record<string, Settings>;
  camera?: Camera;
  disableZoom?: boolean;
};
export function useSettings(pid: string, advanced = false) {
  const [speaker, setSpeaker] = useState(false);
  const { t } = useI18n();
  const key = "clipai.v2." + pid;
  const [zoomOff, disable] = useState(
    () => localStorage.getItem("clipai.noZoom") === "true",
  );
  const [lib, set] = useState<Library>(
    () =>
      JSON.parse(localStorage.getItem(key) || "null") ?? {
        current:
          presets.find(
            (x) => x === localStorage.getItem("clipai.defaultPreset"),
          ) ?? presets[0],
        values: {},
      },
  );
  const settings = lib.values[lib.current] ?? defaults(lib.current);
  // Session only. Quick Generate shares preset storage with Studio.
  useEffect(
    () => setSpeaker(false),
    [advanced, pid, lib.current, settings.framing],
  );
  const save = (v: Library) => {
    localStorage.setItem(key, JSON.stringify(v));
    set(v);
  };
  const patch = (v: Partial<Settings>) =>
    save({
      ...lib,
      values: { ...lib.values, [lib.current]: { ...settings, ...v } },
    });
  const selector = (
    <label>
      {t("editingPreset")}
      <select
        value={lib.current}
        onChange={(e) => save({ ...lib, current: e.target.value })}
      >
        {presets.map((x) => (
          <option key={x}>{x}</option>
        ))}
      </select>
    </label>
  );
  const controls = (
    <>
      {selector}
      <details className="preset">
        <summary>{t("customizePreset")}</summary>
        <p>{t("presetBrowserNote")}</p>
        <div className="row">
          <label>
            {t("contentOverride")}
            <select
              value={settings.genre}
              onChange={(e) => patch({ genre: e.target.value })}
            >
              {Object.entries(genres).map(([value, label]) => (
                <option key={value} value={value}>
                  {t(label)}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t("composition")}
            <select
              value={settings.framing}
              onChange={(e) => patch({ framing: e.target.value })}
            >
              {Object.entries(compositions).map(([value, label]) => (
                <option key={value} value={value}>
                  {t(label)}
                </option>
              ))}
            </select>
          </label>
          {advanced && settings.framing === "auto" && (
            <label>
              <input
                type="checkbox"
                checked={speaker}
                onChange={(e) => setSpeaker(e.target.checked)}
              />
              {t("experimentalSpeakerNote")}
            </label>
          )}
          {settings.framing === "crop" && (
            <label>
              {t("horizontal")}
              <input
                type="range"
                min={0}
                max={1}
                step={0.01}
                value={settings.anchor}
                onChange={(e) => patch({ anchor: +e.target.value })}
              />
            </label>
          )}
          <label>
            {t("pacing")}
            <select
              value={settings.pacing ?? ""}
              onChange={(e) => patch({ pacing: e.target.value || undefined })}
            >
              <option value="">{t("presetOpt")}</option>
              {["Natural", "Balanced", "Fast"].map((x) => (
                <option key={x} value={x}>
                  {x === "Natural" ? t("naturalNoCuts") : x}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t("captionStyle")}
            <select
              value={settings.style ?? ""}
              onChange={(e) => patch({ style: e.target.value || undefined })}
            >
              <option value="">{t("presetOpt")}</option>
              {captionStyles.map((x) => (
                <option key={x} value={x}>
                  {captionName(x)}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t("textSize")}
            <input
              type="number"
              min={24}
              max={78}
              placeholder={t("presetOpt")}
              value={settings.size ?? ""}
              onChange={(e) => patch({ size: +e.target.value || undefined })}
            />
          </label>
          <label>
            {t("highlight")}
            <input
              type="color"
              value={
                settings.color ??
                captionDefaults[settings.style ?? ""]?.color ??
                ["#ffe34f", "#64ffcf", "#fff386", "#ffffff"][
                  presets.indexOf(lib.current)
                ]
              }
              onChange={(e) => patch({ color: e.target.value })}
            />
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={settings.level}
              onChange={(e) => patch({ level: e.target.checked })}
            />
            {t("levelAudio")}
          </label>
        </div>
        <p>{t("smartFramingNote")}</p>
        <div className="row">
          <label className="check">
            <input
              type="checkbox"
              checked={!!lib.disableZoom}
              onChange={(e) => save({ ...lib, disableZoom: e.target.checked })}
            />
            {t("disableZoomSource")}
          </label>
          <label className="check">
            <input
              type="checkbox"
              checked={zoomOff}
              onChange={(e) => {
                disable(e.target.checked);
                localStorage.setItem("clipai.noZoom", String(e.target.checked));
              }}
            />
            {t("disableZoomAll")}
          </label>
          <label>
            {t("maxZoom")}
            <input
              type="number"
              min={1}
              max={1.12}
              step={0.01}
              disabled={zoomOff || lib.disableZoom}
              placeholder={t("presetOpt")}
              value={settings.max_zoom ?? ""}
              onChange={(e) =>
                patch({ max_zoom: +e.target.value || undefined })
              }
            />
          </label>
          {(["spacing", "ramp", "hold"] as const).map((k) => (
            <label key={k}>
              {t(
                k === "spacing"
                  ? "spacingMs"
                  : k === "ramp"
                    ? "rampMs"
                    : "holdMs",
              )}
              <input
                type="number"
                step={50}
                min={k === "spacing" ? 3500 : 200}
                max={k === "spacing" ? 60000 : k === "ramp" ? 1600 : 2000}
                value={settings[k]}
                onChange={(e) => patch({ [k]: +e.target.value })}
              />
            </label>
          ))}
          <button
            onClick={() =>
              save({
                ...lib,
                values: { ...lib.values, [lib.current]: defaults(lib.current) },
              })
            }
          >
            {t("resetPreset")}
          </button>
        </div>
        <label className="check">
          <input
            type="checkbox"
            checked={!!lib.camera}
            onChange={(e) =>
              save({ ...lib, camera: e.target.checked ? corner : undefined })
            }
          />
          {t("reuseWebcam")}
        </label>
        {lib.camera && (
          <Rectangle
            value={lib.camera}
            change={(camera) => save({ ...lib, camera })}
          />
        )}
      </details>
    </>
  );
  return {
    controls,
    selector,
    quickLayout: (
      <QuickLayout
        value={settings.framing}
        onChange={(framing) => patch({ framing })}
      />
    ),
    choose: (current: string) => save({ ...lib, current }),
    editing: {
      ...settings,
      experimental_speaker: advanced && settings.framing === "auto" && speaker,
      camera: lib.camera,
      max_zoom: zoomOff || lib.disableZoom ? 1 : settings.max_zoom,
    },
  };
}
export function Rectangle({
  value,
  change,
}: {
  value: Camera;
  change: (c: Camera) => void;
}) {
  const { t } = useI18n();
  const frame = useRef<HTMLCanvasElement>(null);
  const [visible, show] = useState(false);
  const begin = useRef<number[] | null>(null);
  function point(e: React.PointerEvent<HTMLCanvasElement>) {
    const r = e.currentTarget.getBoundingClientRect();
    return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height].map(
      (x) => Math.max(0, Math.min(1, Math.round(x * 100) / 100)),
    );
  }
  const [pending, draw] = useState<Camera>();
  const box = pending ?? value;
  const camLabels = [
    t("webcamLeft"),
    t("webcamTop"),
    t("webcamWidth"),
    t("webcamHeight"),
  ];
  return (
    <>
      <div className="row">
        <button
          onClick={() => {
            const source =
              document.querySelector<HTMLVideoElement>("video[data-source]");
            if (!source || source.readyState < 2) {
              alert(t("loadFrameFirst"));
              return;
            }
            const c = frame.current!;
            c.width = Math.min(960, source.videoWidth);
            c.height = Math.round(
              (c.width * source.videoHeight) / source.videoWidth,
            );
            c.getContext("2d")!.drawImage(source, 0, 0, c.width, c.height);
            show(true);
          }}
        >
          {t("selectFromSource")}
        </button>
        {visible && (
          <button onClick={() => show(false)}>{t("closeFrame")}</button>
        )}
        {(["x", "y", "w", "h"] as const).map((k, i) => (
          <label key={k}>
            {camLabels[i]}
            <input
              type="number"
              min={i > 1 ? 0.04 : 0}
              max={1}
              step={0.01}
              value={value[k]}
              onChange={(e) => change({ ...value, [k]: +e.target.value })}
            />
          </label>
        ))}
      </div>
      <div
        hidden={!visible}
        style={{ position: "relative", width: "min(100%,680px)" }}
      >
        <canvas
          ref={frame}
          style={{
            width: "100%",
            display: "block",
            cursor: "crosshair",
            touchAction: "none",
          }}
          onPointerDown={(e) => {
            e.currentTarget.setPointerCapture(e.pointerId);
            begin.current = point(e);
          }}
          onPointerMove={(e) => {
            if (!begin.current) return;
            const [x, y] = begin.current,
              [u, v] = point(e);
            draw({
              x: Math.min(x, u),
              y: Math.min(y, v),
              w: +Math.abs(x - u).toFixed(2),
              h: +Math.abs(y - v).toFixed(2),
            });
          }}
          onPointerUp={() => {
            if (pending && pending.w >= 0.04 && pending.h >= 0.04)
              change(pending);
            draw(undefined);
            begin.current = null;
          }}
          onPointerCancel={() => {
            draw(undefined);
            begin.current = null;
          }}
        />
        <div
          style={{
            position: "absolute",
            pointerEvents: "none",
            border: "2px solid #aff6c5",
            background: "#aff6c525",
            left: box.x * 100 + "%",
            top: box.y * 100 + "%",
            width: box.w * 100 + "%",
            height: box.h * 100 + "%",
          }}
        />
      </div>
    </>
  );
}

export function Templates({ pid, back }: { pid?: string; back: () => void }) {
  const { t } = useI18n();
  const { editing, choose } = useSettings(pid ?? "default");
  return (
    <>
      <h2>{t("templates")}</h2>
      <p>{pid ? t("forProject") : t("forNew")}</p>
      <div className="cards">
        {presets.map((name, i) => (
          <button
            key={name}
            className={editing.preset === name ? "selected" : ""}
            onClick={() => {
              if (pid) choose(name);
              else localStorage.setItem("clipai.defaultPreset", name);
              back();
            }}
          >
            <h2>{name}</h2>
            <p>
              {t(
                (["podcastDesc", "gameDesc", "eduDesc", "cleanDesc"] as const)[
                  i
                ],
              )}
            </p>
          </button>
        ))}
      </div>
    </>
  );
}
