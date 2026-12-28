const { test, expect } = require("@playwright/test");
const fs = require("node:fs");
const out = "../data/qa/quick";
test.use({ channel: "msedge" });
test("Quick Generate offline to approved MP4", async ({ page }) => {
  test.skip(process.env.CLIPAI_SPEECH_QA !== "1");
  test.setTimeout(395000);
  const button = (name) => page.getByRole("button", { name, exact: true });
  const errors = [];
  page.on("pageerror", (err) => errors.push(err.message));
  page.on("dialog", (d) => d.accept());
  await page.goto("http://127.0.0.1:18766");
  const headers = { "X-ClipAI": "1" };
  const api = new URL("/api/v1/", page.url()).href;
  const campaign = await page.request.post(api + "campaigns", {
    headers,
    data: { name: "Review rules", minimum: 15, maximum: 30 },
  });
  expect(campaign.ok()).toBeTruthy();
  await page.screenshot({ path: out + "/import.png" });
  await page.getByRole("checkbox").first().check();
  await page
    .locator("input[type=file]")
    .setInputFiles("../data/qa/quick/source.mp4");
  await page.getByLabel("Editing preset").selectOption("Clean Minimal");
  async function shots(prefix) {
    for (const lang of ["RU", "EN"]) {
      await button(lang).click();
      for (const [width, height] of [
        [1024, 768],
        [1440, 900],
      ]) {
        await page.setViewportSize({ width, height });
        expect(
          await page.evaluate(() => document.documentElement.scrollWidth),
        ).toBe(width);
        await page.screenshot({
          path: out + "/" + prefix + "-" + lang + width + ".png",
        });
      }
    }
  }
  await shots("after");
  const generate = page.locator(".settings button.primary");
  await generate.click();
  await expect(generate).toBeDisabled();
  const video = page.locator(".viewer video");
  await expect(video).toBeVisible({ timeout: 255000 });
  await video.evaluate(async (v) => {
    await v.play();
    v.pause();
    v.currentTime = 3;
    await new Promise((ok) => (v.onseeked = ok));
  });
  await shots("review");
  await page.screenshot({ path: out + "/gallery.png", fullPage: true });
  await expect(page.locator(".cards article").first()).toHaveClass("selected");
  await expect(
    page
      .locator(".cards article")
      .first()
      .getByRole("button", { name: "Export" }),
  ).toBeDisabled();
  await button("Approve version").click();
  await button("Export MP4").click();
  const download = page.locator(".screen a");
  await expect(download).toBeVisible({ timeout: 100000 });
  const url = new URL(await download.getAttribute("href"), page.url()).href;
  const result = await page.request.get(url);
  expect(result.ok()).toBeTruthy();
  fs.writeFileSync(out + "/export.mp4", await result.body());
  const preview = await page.request.get(await video.evaluate((v) => v.src));
  fs.writeFileSync(out + "/preview.mp4", await preview.body());
  console.log(
    await page.evaluate(async (src) => {
      const v = document.createElement("video");
      v.src = src;
      v.muted = true;
      v.playbackRate = 8;
      await v.play();
      await new Promise((ok, fail) => {
        v.onended = ok;
        v.onerror = fail;
      });
      return [v.videoWidth, v.videoHeight, v.duration];
    }, url),
  );
  await button("RU").click();
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("lang", "ru");
  await button("source.mp4").click();
  await expect(download).toBeVisible();
  await button("EN").click();
  await button("Processing queue").click();
  await button("Create clips").click();
  await expect(download).toBeVisible();
  const revision = page.getByLabel("Revision", { exact: true });
  const rid = await revision.inputValue();
  await button("Templates").click();
  await page.getByRole("button", { name: /Educational Creator/ }).click();
  await expect(page.getByLabel("Editing preset")).toHaveValue(
    "Educational Creator",
  );
  await expect(download).toBeVisible();
  const cards = page.locator(".cards article");
  await expect(cards).toHaveCount(2);
  await video.evaluate((v) => {
    v.currentTime = 32;
  });
  await expect(page.locator(".screen time")).toContainText("32.0 /");
  await cards.last().getByRole("button", { name: "Preview" }).click();
  await expect(revision).not.toHaveValue(rid);
  await expect(button("Approve version")).toBeEnabled();
  await expect(page.locator(".screen time")).toContainText("0.0 /");
  await cards.last().getByRole("button", { name: "Edit" }).click();
  await expect(page.locator("video[data-source]")).toBeVisible();
  await button("Quick Generate").click();
  await cards.first().getByRole("button", { name: "Preview" }).click();
  await expect(revision).toHaveValue(rid);
  await expect(download).toBeVisible();
  await page.screenshot({ path: out + "/completed.png", fullPage: true });
  await page
    .getByLabel("Active campaign")
    .selectOption({ label: "Review rules" });
  await expect(page.locator(".viewer")).toContainText("Preview out of date");
  const blocked = await page.request.post(
    api + "revisions/" + rid + "/export",
    { headers, data: {} },
  );
  expect(blocked.status()).toBe(409);
  expect(await blocked.text()).toContain("Campaign changed");
  expect(errors).toEqual([]);
});
