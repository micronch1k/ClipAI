const { test, expect } = require("@playwright/test");
test.use({ channel: "msedge" });
test("review standalone units without changing reviewed or phrase cues", () => {
  const { reviewReason } = require("./src/subtitles.ts");
  for (const text of ["$", "%", "тенге", "kg.", "км/ч", "percent"]) {
    const cue = { text, word: true, confidence: 0.99 };
    expect(reviewReason([cue], 0)).toBe("checkTerm");
    expect(reviewReason([{ ...cue, reviewed: true }], 0)).toBeUndefined();
    expect(reviewReason([{ ...cue, word: false }], 0)).toBeUndefined();
  }
});
test("manual project through playback", async ({ page }) => {
  await page.goto("http://127.0.0.1:8766/");
  await page.getByRole("checkbox").first().check();
  await page
    .locator("input[type=file]")
    .setInputFiles(
      (process.env.CLIPAI_QA_OUTPUT ?? "../data/qa") + "/input.mp4",
    );
  const experiment = page.getByLabel(/Experimental active speaker framing/);
  await expect(experiment).toHaveCount(0);
  await page.getByText("Advanced Studio", { exact: true }).click();
  await page.getByLabel("In · s").fill("0.5");
  await page.getByLabel("Out · s").fill("3.5");
  await page.getByText("Customize preset").click();
  await expect(experiment).not.toBeChecked();
  await experiment.check();
  await page.getByRole("button", { name: "RU", exact: true }).click();
  await expect(page.getByLabel(/Экспериментальное кадрирование/)).toBeChecked();
  await page.getByRole("button", { name: "EN", exact: true }).click();
  await page.getByLabel("Composition").selectOption("track");
  await expect(experiment).toHaveCount(0);
  await page.getByRole("button", { name: "RU", exact: true }).click();
  await expect(
    page.getByLabel("Композиция").locator("option:checked"),
  ).toHaveText("Следить за лицом");
  await page
    .getByLabel("Тип контента")
    .selectOption({ label: "Запись экрана" });
  await page.getByLabel("Композиция").selectOption("auto");
  await page.getByRole("button", { name: "EN", exact: true }).click();
  await expect(page.getByLabel("Content override")).toHaveValue(
    "Screen recording",
  );
  await expect(experiment).not.toBeChecked();
  await page.getByLabel("Content override").selectOption("Auto");
  await page.getByLabel("Reuse manual webcam region for this source").check();
  await page.waitForFunction(
    () => document.querySelector("video[data-source]")?.readyState >= 2,
  );
  await page.getByText("Select from current source frame").click();
  const canvas = page.locator("canvas").first();
  await canvas.scrollIntoViewIfNeeded();
  const r = await canvas.boundingBox();
  await page.mouse.move(r.x + r.width * 0.1, r.y + r.height * 0.1);
  await page.mouse.down();
  await page.mouse.move(r.x + r.width * 0.4, r.y + r.height * 0.5, {
    steps: 5,
  });
  await page.mouse.up();
  await expect(page.getByLabel("Webcam width")).toHaveValue("0.3");
  await page.getByText("Customize preset").click();
  await page.getByText("Add caption", { exact: false }).click();
  await page
    .getByRole("textbox", { name: "Caption", exact: true })
    .fill("Проверка ClipAI");
  await page.getByText("Preview", { exact: true }).click();
  await expect(page.locator("video.portrait")).toBeVisible({ timeout: 15000 });
  await page.getByText("Approve version").click();
  await page.getByText("Export MP4").click();
  await expect(page.getByText("video.mp4")).toHaveCount(2, { timeout: 15000 });
  await page.screenshot({
    path: (process.env.CLIPAI_QA_OUTPUT ?? "../data/qa") + "/editor.png",
    fullPage: true,
  });
  const url = await page.getByText("video.mp4").first().getAttribute("href");
  const played = await page.evaluate(async (url) => {
    const video = document.createElement("video");
    video.src = url;
    video.muted = true;
    document.body.appendChild(video);
    await video.play();
    await new Promise((resolve, reject) => {
      video.onended = resolve;
      video.onerror = reject;
    });
    return [video.videoWidth, video.videoHeight, video.currentTime];
  }, url);
  console.log(url, played);
  expect(played).toEqual([720, 1280, 3]);
  await page.reload();
  await page.getByText("input.mp4", { exact: true }).first().click();
  await expect(
    page.getByRole("textbox", { name: "Caption", exact: true }),
  ).toHaveValue("Проверка ClipAI");
});

test("local preferences and cancellation of limited Gemini coverage", async ({
  page,
}) => {
  await page.goto("http://127.0.0.1:8766/");
  await page.getByRole("checkbox").first().check();
  await page
    .locator("input[type=file]")
    .setInputFiles(process.env.CLIPAI_QA_OUTPUT + "/input.mp4");
  await page.getByText("Advanced Studio", { exact: true }).click();
  await page.getByText("Transcription & moments", { exact: true }).click();
  await page.getByPlaceholder("Audience, niche, platform").fill("Education");
  const auto = page.getByText("Auto Generate Clips", { exact: true });
  await expect(auto).toBeDisabled();
  let calls = 0,
    warning = "";
  await page.route("**/estimate", (r) =>
    r.fulfill({ json: { windows: 12, requests: 11, remaining: 5, daily: 9 } }),
  );
  await page.route("**/analyze", (r) => {
    calls++;
    return r.abort();
  });
  page.once("dialog", async (d) => {
    warning = d.message();
    await d.dismiss();
  });
  const provider = page.getByLabel("Highlight provider");
  await expect(provider).toHaveValue("local");
  await provider.selectOption("groq");
  const consent = page.getByLabel(/I authorize text and numeric evidence/);
  await consent.check();
  await expect(auto).toBeEnabled();
  await provider.selectOption("gemini");
  await expect(consent).not.toBeChecked();
  await expect(auto).toBeDisabled();
  await consent.check();
  await auto.click();
  await expect.poll(() => warning).toContain("Incomplete coverage");
  await expect(auto).toBeEnabled();
  expect(warning).toContain("11 estimated");
  expect(calls).toBe(0);
});

test("campaign proposals require review before attachment", async ({
  page,
}) => {
  await page.goto("http://127.0.0.1:8766/");
  await page.getByRole("checkbox").first().check();
  await page
    .locator("input[type=file]")
    .setInputFiles(
      (process.env.CLIPAI_QA_OUTPUT ?? "../data/qa") + "/input.mp4",
    );
  await page.getByText("Advanced Studio", { exact: true }).click();
  await page.getByText(/Campaign & batch/).click();
  await page.getByPlaceholder("Profile name").fill("Short brief");
  const original =
    "Duration: 2–4 seconds\nCaptions required\nDisclosure: #ad\nShow logo";
  await page.getByLabel(/Original instructions/).fill(original);
  const save = page.getByRole("button", { name: "Create & attach" });
  await expect(save).toBeDisabled();
  await page.getByText("Review extracted rules").click();
  await expect(page.getByText("Manual review · Show logo")).toBeVisible();
  await expect(save).toBeDisabled();
  await page.getByText("Confirm proposed fields").click();
  await expect(page.getByLabel("minimum seconds")).toHaveValue("2");
  page.once("dialog", (d) => d.accept());
  await save.click();
  await expect(
    page.getByLabel("Active campaign").locator("option:checked"),
  ).toHaveText("Short brief");
  await expect(page.getByLabel(/Original instructions/)).toHaveValue(original);
});

test("Quick recovery states and caption defaults", async ({ page }) => {
  await page.goto("http://127.0.0.1:8766/");
  let state = "FAILED",
    project;
  await page.route("**/api/v1/jobs", (route) =>
    route.fulfill({
      json: project
        ? [
            {
              id: "qa",
              project,
              kind: "analysis",
              state,
              payload: {},
              stage: "Analysis complete",
            },
          ]
        : [],
    }),
  );
  await page.getByRole("checkbox").first().check();
  await page
    .locator("input[type=file]")
    .setInputFiles(process.env.CLIPAI_QA_OUTPUT + "/input.mp4");
  project = (await page.locator(".sourceLine video").getAttribute("src")).split(
    "/",
  )[4];
  const settings = page.locator(".settings");
  await expect(settings).toContainText("Processing failed");
  state = "CANCELLED";
  await expect(settings).toContainText("Cancelled");
  state = "COMPLETED";
  await expect(settings).toContainText("No suitable moments");
  await page.unroute("**/api/v1/jobs");
  const btn = (name) => page.getByRole("button", { name, exact: true });
  await btn("Advanced Studio").click();
  const style = page.getByLabel("Template", { exact: true });
  await style.selectOption("Impact");
  await style.selectOption({ label: "Clean Classic" });
  const size = page
    .locator("label:has(input[type=range])")
    .filter({ hasText: "Text size" })
    .locator("input");
  await expect(size).toHaveValue("48");
  await expect(page.getByLabel("Bottom margin")).toHaveValue("250");
  await page
    .locator("details:has(input[type=range]) > summary")
    .filter({ hasText: /timing/i })
    .click();
  await size.press("ArrowRight");
  await btn("Save version").click();
  await expect(size).toHaveValue("49");
  await btn("Reset style defaults").click();
  await expect(size).toHaveValue("48");
  await btn("Quick Generate").click();
  await expect(page.locator(".viewer")).toContainText("Preview out of date");
  await expect(btn("Approve version")).toBeDisabled();
});

test("Quick layout changes branch from the approved clip and reset playback", async ({
  page,
}) => {
  const button = (name) => page.getByRole("button", { name, exact: true });
  page.on("dialog", (d) => d.accept());
  await page.goto("http://127.0.0.1:8766/");
  await page.getByRole("checkbox").first().check();
  await page
    .locator("input[type=file]")
    .setInputFiles(process.env.CLIPAI_QA_OUTPUT + "/input.mp4");
  await page.getByLabel("Layout for new clips").selectOption("group");
  await button("RU").click();
  await expect(
    page.getByLabel("Кадрирование новых клипов").locator("option:checked"),
  ).toHaveText("Интервью / Группа");
  await button("EN").click();
  await button("Advanced Studio").click();
  await button("Preview").click();
  await expect(page.locator("video.portrait")).toBeVisible({ timeout: 15000 });
  await button("Quick Generate").click();
  const revision = page.getByLabel("Revision", { exact: true });
  const original = await revision.inputValue();
  await button("Approve version").click();
  await expect(button("Export MP4")).toBeEnabled();
  await page.getByLabel("Editing preset").selectOption("Clean Minimal");
  await expect(page.locator(".settings")).toContainText(
    "Saved clips keep their settings",
  );
  await expect(button("Export MP4")).toBeEnabled();
  await page.getByLabel("This clip’s layout").selectOption("group");
  await expect(button("Approve version")).toBeDisabled();
  await button("Render preview").click();
  await expect(button("Approve version")).toBeEnabled({ timeout: 15000 });
  await expect(revision).not.toHaveValue(original);
  await expect(page.locator(".screen")).toContainText("full-frame fallback");
  await page.locator(".viewer video").evaluate((v) => {
    v.currentTime = 2;
  });
  await expect(page.locator(".screen time")).toContainText("2.0 /");
  await revision.selectOption(original);
  await expect(page.locator(".screen time")).toContainText("0.0 /");
  await expect(button("Export MP4")).toBeEnabled();
  await expect(page.getByLabel("This clip’s layout")).toHaveValue("fit");
});
