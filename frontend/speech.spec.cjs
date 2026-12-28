const { test, expect } = require("@playwright/test");
const fs = require("node:fs");
const output = process.env.CLIPAI_QA_OUTPUT ?? "../data/qa/v2";
test.use({ channel: "msedge" });
test("offline CPU speech to edited MP4", async ({ page }) => {
  test.skip(process.env.CLIPAI_SPEECH_QA !== "1");
  test.setTimeout(380000);
  const errors = [];
  page.on("pageerror", (err) => errors.push(err.message));
  page.on("dialog", (dialog) => dialog.accept());
  page.on("response", (response) => {
    if (response.status() >= 400)
      console.log(response.status(), response.url());
  });
  await page.goto("http://127.0.0.1:8766/");
  await page.getByRole("checkbox").first().check();
  await page
    .locator("input[type=file]")
    .setInputFiles("../data/qa/v2/source.mp4");
  await page.getByText("Advanced Studio", { exact: true }).click();
  await page
    .getByLabel("Editing preset")
    .selectOption({ label: "Gaming and Streamer" });
  await page.getByText("Transcription & moments", { exact: true }).click();
  await page.getByLabel("Whisper CPU").selectOption("small");
  await page.getByRole("combobox", { name: "Language" }).selectOption("ru");
  await page.getByLabel("In · s").fill("61.24");
  await page.getByLabel("Out · s").fill("96.96");
  await expect(
    page.getByText("Auto Generate Clips", { exact: true }),
  ).toBeDisabled();
  await page.getByText("Auto Edit Range", { exact: true }).click();
  const review = page.getByText("Review edit", { exact: true });
  await expect(review).toBeVisible({ timeout: 260000 });
  await review.click();
  await expect(page.locator("video.portrait")).toBeVisible({ timeout: 30000 });
  // Verify that a recovered correction is exported from a separately reviewed child.
  const caption = page
    .getByRole("textbox", { name: "Caption", exact: true })
    .first();
  const revision = page.getByLabel("Revision", { exact: true });
  const parent = await revision.inputValue();
  const marker = "QA01";
  await caption.fill(marker);
  await page.reload();
  await page.getByText("source.mp4", { exact: true }).first().click();
  await expect(caption).toHaveValue(marker);
  await page.getByText("Preview", { exact: true }).click();
  await expect(page.locator("video.portrait")).toBeVisible({ timeout: 30000 });
  const child = await revision.inputValue();
  expect(child).not.toBe(parent);
  const saved = await (
    await page.request.get(
      new URL("/api/v1/revisions/" + child, page.url()).href,
    )
  ).json();
  expect(saved.parent).toBe(parent);
  expect(saved.approved).toBeNull();
  await page.locator("video.portrait").evaluate(async (v) => {
    v.muted = true;
    await v.play();
    v.pause();
    v.currentTime = 6.7;
    await new Promise((ok) => (v.onseeked = ok));
  });
  await page.screenshot({ path: output + "/studio.png" });
  await page.getByText("Approve version").click();
  await page.getByText("Export MP4").click();
  // The candidate card links only to its own export. Use the child export job.
  const link = page
    .getByRole("article")
    .filter({ hasText: /export ·/ })
    .getByRole("link", { name: "video.mp4", exact: true });
  await expect(link).toBeVisible({ timeout: 50000 });
  const url = new URL(await link.getAttribute("href"), page.url()).href;
  const response = await page.request.get(url);
  expect(response.ok()).toBeTruthy();
  fs.writeFileSync(output + "/browser-edit.mp4", await response.body());
  const manifest = await (
    await page.request.get(url.replace("video.mp4", "manifest.json"))
  ).json();
  fs.writeFileSync(output + "/browser-manifest.json", JSON.stringify(manifest));
  expect(manifest.plan.cues[0].text).toBe(marker);
  console.log(manifest.output, manifest.plan.cues.length);
  expect(manifest.output.caption_frames).toBeGreaterThan(0);
  expect(manifest.output.layout).toMatch(/^(stream|stage)$/);
  const play = await page.evaluate(async (url) => {
    const v = document.createElement("video");
    v.muted = true;
    v.src = url;
    v.playbackRate = 4;
    document.body.appendChild(v);
    await v.play();
    await new Promise((ok, fail) => {
      v.onended = ok;
      v.onerror = fail;
    });
    return [v.videoWidth, v.videoHeight, v.currentTime];
  }, url);
  console.log("Played through", play);
  expect(play.slice(0, 2)).toEqual([720, 1280]);
  await page.reload();
  await page.getByText("source.mp4", { exact: true }).first().click();
  await expect(page.getByLabel("Editing preset")).toHaveValue(
    "Gaming and Streamer",
  );
  await expect(page.getByText("Export MP4")).toBeVisible();
  await page.getByLabel("Editing preset").selectOption("Clean Minimal");
  await page.getByText("Create variant with preset").click();
  await expect(page.getByText("Compare with parent revision")).toBeVisible({
    timeout: 30000,
  });
  await expect(page.getByText("Approve version")).toBeVisible();
  await expect(page.getByLabel("Template", { exact: true })).toHaveValue(
    "Clean",
  );
  expect(errors).toEqual([]);
});
