import type { Cue } from "./main";

// Keep the persisted Clean key for existing revisions and preset defaults.
export const captionDefaults: Record<
  string,
  {
    size: number;
    color: string;
    outline: number;
    font: string;
    margin: number;
  }
> = {
  Creator: {
    size: 56,
    color: "#58FFD1",
    outline: 4,
    font: "Segoe UI",
    margin: 270,
  },
  "Clean V1": {
    size: 46,
    color: "#A5DCFF",
    outline: 2,
    font: "Segoe UI",
    margin: 230,
  },
  Impact: {
    size: 68,
    color: "#FFCE39",
    outline: 6,
    font: "Arial",
    margin: 300,
  },
};
export const captionStyles = [
  ...Object.keys(captionDefaults),
  "Clean",
  "Highlight",
  "Bold",
  "Gaming",
];
export function captionName(style: string) {
  return style === "Clean"
    ? "Clean Classic"
    : style === "Clean V1"
      ? "Clean"
      : style;
}

export function parseSRT(raw: string, duration: number): Cue[] {
  const result: Cue[] = [];
  const millis = (t: string) => {
    const [h, m, s, ms] = t.split(/[:,.]/).map(Number);
    return ((h * 60 + m) * 60 + s) * 1000 + ms;
  };
  for (const block of raw
    .replace(/\r/g, "")
    .trim()
    .split(/\n\s*\n/)) {
    const lines = block.split("\n");
    if (/^\d+$/.test(lines[0])) lines.shift();
    const match = lines
      .shift()
      ?.match(/^(\d+:\d\d:\d\d[,.]\d{3})\s*-->\s*(\d+:\d\d:\d\d[,.]\d{3})$/);
    if (!match) throw Error("Use UTF-8 SRT with source-relative times.");
    const start = millis(match[1]),
      end = millis(match[2]),
      text = lines.join("\n").trim();
    if (
      start < (result.at(-1)?.end ?? 0) ||
      start >= end ||
      end > duration ||
      !text ||
      text.length > 300
    )
      throw Error(
        "Check SRT times, overlap and text near cue " + (result.length + 1),
      );
    result.push({ start, end, text });
  }
  return result;
}
export function reviewReason(cues: Cue[], i: number) {
  const c = cues[i];
  if (c.reviewed) return;
  const clean = (s: string) => s.toLowerCase().replace(/[.,!?;:…”»]+$/u, "");
  const before = cues[i - 1];
  if (c.disputed) return "decodeDifference";
  if (
    before &&
    before.end + 600 >= c.start &&
    clean(before.text) &&
    clean(before.text) === clean(c.text)
  )
    return "repeatWord";
  if (c.confidence != null && c.confidence < 0.6) return "weakWord";
  if (!c.word) return;
  if (c.confidence == null) return "unknownWord";
  if (
    /\d|\p{Sc}|[%‰]|\p{Lu}{2}|\p{Ll}\p{Lu}/u.test(c.text) ||
    /^(?:usd|eur|rub|kzt|dollars?|euros?|pounds?|cents?|руб(?:ль|ля|лей)?|тенге|percent(?:age)?|процент(?:а|ов)?|kg|g|cm|mm|km|ml|mph|km\/h|hz|mhz|°[cf]|кг|см|мм|км|мл|км\/ч|гц|мгц|(?:kilo)?grams?|(?:kilo|centi|milli)?met(?:er|re)s?|inches|feet)$/u.test(
      clean(c.text),
    ) ||
    (before && !/[.!?…]$/.test(before.text) && /^\p{Lu}\p{Ll}/u.test(c.text))
  )
    return "checkTerm";
}
