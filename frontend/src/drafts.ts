import type { Plan, Project } from "./main";

// Tab-local storage prevents two open editors from replacing each other's work.
const prefix = "clipai.draft.v1.";
const memory = new Map<string, Plan>();
const volatile = new Set<string>();
const selected = new Map<string, string>();
const key = (project: string, parent: string) =>
  prefix + project + "." + (parent || "new");

export function remember(project: string, parent: string) {
  selected.set(project, parent);
  try {
    sessionStorage.setItem(prefix + project + ".active", parent);
  } catch {
    // Avoid reopening a previous selection after a quota failure.
    try {
      sessionStorage.removeItem(prefix + project + ".active");
    } catch {
      /* Storage blocked. */
    }
  }
}
export function initialParent(p: Project) {
  let id = selected.get(p.id);
  try {
    id ??= sessionStorage.getItem(prefix + p.id + ".active") ?? undefined;
  } catch {}
  return id === "" || p.revisions.some((r) => r.id === id)
    ? id!
    : (p.revisions[0]?.id ?? "");
}
export function writeDraft(project: string, parent: string, plan: Plan) {
  const k = key(project, parent);
  memory.set(k, plan);
  remember(project, parent);
  try {
    sessionStorage.setItem(k, JSON.stringify({ project, parent, plan }));
    volatile.delete(k);
    return true;
  } catch {
    volatile.add(k);
    try {
      sessionStorage.removeItem(k);
    } catch {
      /* Storage blocked. */
    }
    return false;
  }
}
export type Recovery =
  { kind: "unreadable" } | { kind: "invalid"; raw: string };
type Draft =
  Recovery | { kind: "absent" } | { kind: "valid"; plan: Plan; safe: boolean };

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
const numeric = (obj: Record<string, unknown>, ...fields: string[]) =>
  fields.every((field) => Number.isFinite(obj[field]));

// Validate the editor shape, allowing in-progress values like an empty caption.
// Timeline and export constraints still belong to the revision API.
function isPlan(v: unknown): v is Plan {
  if (!record(v)) return false;
  return (
    numeric(
      v,
      "start",
      "end",
      "width",
      "anchor",
      "y",
      "size",
      "margin",
      "track",
    ) &&
    ["layout", "style", "color", "hook"].every(
      (k) => typeof v[k] === "string",
    ) &&
    typeof v.accept_hook === "boolean" &&
    typeof v.burn === "boolean" &&
    ["level", "box"].every(
      (k) => v[k] === undefined || typeof v[k] === "boolean",
    ) &&
    ["font", "primary"].every(
      (k) => v[k] === undefined || typeof v[k] === "string",
    ) &&
    ["candidate", "preset"].every(
      (k) => v[k] == null || typeof v[k] === "string",
    ) &&
    [
      "right",
      "shadow",
      "lines",
      "intensity",
      "warmth",
      "outline",
      "words_per_cue",
      "crf",
      "fade_ms",
    ].every((k) => v[k] === undefined || Number.isFinite(v[k])) &&
    (v.zoom == null || Number.isFinite(v.zoom)) &&
    record(v.metadata) &&
    Object.values(v.metadata).every((x) => typeof x === "string") &&
    (v.camera == null ||
      (record(v.camera) && numeric(v.camera, "x", "y", "w", "h"))) &&
    Array.isArray(v.cues) &&
    v.cues.every(
      (c) =>
        record(c) &&
        numeric(c, "start", "end") &&
        typeof c.text === "string" &&
        (c.word === undefined || typeof c.word === "boolean"),
    ) &&
    Array.isArray(v.cuts) &&
    v.cuts.every(
      (c) => Array.isArray(c) && c.length === 2 && c.every(Number.isFinite),
    ) &&
    (v.events === undefined ||
      (Array.isArray(v.events) &&
        v.events.every(
          (e) =>
            record(e) &&
            numeric(e, "at", "scale", "ramp", "hold") &&
            typeof e.reason === "string",
        ))) &&
    (v.suggestions === undefined ||
      (Array.isArray(v.suggestions) &&
        v.suggestions.every((x) => typeof x === "string")))
  );
}

export function readDraft(project: string, parent: string): Draft {
  const k = key(project, parent);
  const cached = memory.get(k);
  if (cached) return { kind: "valid", plan: cached, safe: !volatile.has(k) };
  let raw;
  try {
    raw = sessionStorage.getItem(k);
  } catch {
    return { kind: "unreadable" };
  }
  if (raw === null) return { kind: "absent" };
  try {
    const d: unknown = JSON.parse(raw);
    if (
      record(d) &&
      d.project === project &&
      d.parent === parent &&
      isPlan(d.plan)
    ) {
      memory.set(k, d.plan);
      return { kind: "valid", plan: d.plan, safe: true };
    }
  } catch {
    /* Keep malformed JSON for an explicit recovery decision. */
  }
  return { kind: "invalid", raw };
}
export function clearDraft(project: string, parent: string, expected?: string) {
  const k = key(project, parent);
  if (expected !== undefined && sessionStorage.getItem(k) !== expected)
    throw Error("Draft changed. Retry recovery before discarding.");
  try {
    sessionStorage.removeItem(k);
  } catch {
    throw Error(
      "Could not clear draft storage. Changes retained. Check browser permissions.",
    );
  }
  memory.delete(k);
  volatile.delete(k);
}
export function hasDraft(project: string, parent: string) {
  const k = key(project, parent);
  if (memory.has(k)) return true;
  try {
    return sessionStorage.getItem(k) !== null;
  } catch {
    return false;
  }
}
export function warnOnExit(e: BeforeUnloadEvent) {
  // A reload can leave drafts for projects that haven't been reopened yet.
  let pending = memory.size > 0;
  try {
    pending ||= Object.keys(sessionStorage).some(
      (k) => k.startsWith(prefix) && !k.endsWith(".active"),
    );
  } catch {
    /* Memory is the only available signal. */
  }
  if (pending) {
    e.preventDefault();
    e.returnValue = true;
  }
}
