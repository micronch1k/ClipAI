const { test, expect } = require("@playwright/test");
const fs = require("node:fs");
test.use({ channel: "msedge" });
const host = "http://127.0.0.1:8766";
const api = host + "/api/v1";
const button = (p, name) => p.getByRole("button", { name, exact: true });
const cue = (p) =>
  p.getByRole("textbox", { name: "Caption", exact: true }).first();
const headers = { "X-ClipAI": "1" };
async function post(p, path, data) {
  const r = await p.request.post(api + path, { headers, data });
  expect(r.ok()).toBeTruthy();
  return (await r.json()).id;
}
async function seed(p, name) {
  const id = (
    await (
      await p.request.post(api + "/projects?rights=true", {
        headers: { ...headers, "X-Name": name },
        data: fs.readFileSync(process.env.CLIPAI_QA_OUTPUT + "/input.mp4"),
      })
    ).json()
  ).id;
  const revision = await version(p, id, "Original");
  return { id, revision };
}
const version = (p, id, text) =>
  post(p, "/projects/" + id + "/revisions", {
    start: 0,
    end: 3000,
    cues: [{ start: 0, end: 1200, text }],
  });
const revision = async (p, id) =>
  (await p.request.get(api + "/revisions/" + id)).json();
async function open(p, name) {
  await p.goto(host);
  await button(p, name).click();
  await button(p, "Advanced Studio").click();
  await cue(p).waitFor();
}
test("Studio navigation, projects, reload and explicit discard", async ({
  page: p,
}) => {
  await seed(p, "First");
  await seed(p, "Second");
  await open(p, "First");
  await cue(p).fill("First correction");
  for (const tab of ["Processing queue", "Settings & diagnostics"]) {
    await button(p, tab).click();
    await button(p, "Create clips").click();
    await button(p, "Advanced Studio").click();
    await expect(cue(p)).toHaveValue("First correction");
  }
  await button(p, "Second").click();
  await expect(cue(p)).toHaveValue("Original");
  await cue(p).fill("Second correction");
  await button(p, "First").click();
  await expect(cue(p)).toHaveValue("First correction");
  await p.reload();
  await button(p, "First").click();
  await expect(cue(p)).toHaveValue("First correction");
  p.once("dialog", (d) => d.dismiss());
  await button(p, "Discard draft").click();
  await expect(cue(p)).toHaveValue("First correction");
  p.once("dialog", (d) => d.accept());
  await button(p, "Discard draft").click();
  await expect(cue(p)).toHaveValue("Original");
  await p.reload();
  await button(p, "First").click();
  await expect(cue(p)).toHaveValue("Original");
  await button(p, "Second").click();
  await expect(cue(p)).toHaveValue("Second correction");
});
test("stale parent, revisions and approval isolation", async ({ page: p }) => {
  const branch = "Branch " + test.info().repeatEachIndex;
  const { id, revision: parent } = await seed(p, branch);
  await post(p, "/revisions/" + parent + "/approve", {});
  await open(p, branch);
  await expect(button(p, "Export MP4")).toBeVisible();
  await cue(p).fill("Branch correction");
  await expect(button(p, "Export MP4")).toHaveCount(0);
  const other = await version(p, id, "Newer");
  p.once("dialog", (d) => d.dismiss());
  await button(p, "Save version").click();
  await p.locator('div[aria-busy="false"]').waitFor();
  await expect(cue(p)).toHaveValue("Branch correction");
  await p.reload();
  await button(p, branch).click();
  await expect(cue(p)).toHaveValue("Branch correction");
  const select = p.getByLabel("Revision", { exact: true });
  await select.selectOption(other);
  await expect(cue(p)).toHaveValue("Newer");
  await cue(p).fill("Other correction");
  await select.selectOption(parent);
  await expect(cue(p)).toHaveValue("Branch correction");
  p.once("dialog", (d) => d.accept());
  await button(p, "Save version").click();
  await p.locator('div[aria-busy="false"]').waitFor();
  await expect(button(p, "Discard draft")).toHaveCount(0);
  const child = await select.inputValue();
  const row = await revision(p, child);
  expect(row.parent).toBe(parent);
  expect(row.plan.cues[0].text).toBe("Branch correction");
  expect(row.approved).toBeNull();
  expect(
    (
      await p.request.post(api + "/revisions/" + child + "/export", {
        headers,
        data: {},
      })
    ).status(),
  ).toBe(409);
  expect((await revision(p, parent)).plan.cues[0].text).toBe("Original");
  expect((await revision(p, other)).plan.cues[0].text).toBe("Newer");
  await select.selectOption(other);
  await expect(cue(p)).toHaveValue("Other correction");
  await select.selectOption(parent);
  await expect(cue(p)).toHaveValue("Original");
});
test("failed revision write and browser quota keep drafts recoverable", async ({
  page: p,
}) => {
  const { id } = await seed(p, "Failure");
  await open(p, "Failure");
  await cue(p).fill("Retry me");
  await p.route(
    "**/projects/" + id + "/revisions?*",
    (r) => r.fulfill({ status: 503, json: { detail: "Storage unavailable" } }),
    { times: 1 },
  );
  await button(p, "Save version").click();
  await expect(p.getByRole("alert")).toContainText("Storage unavailable");
  await p.reload();
  await button(p, "Failure").click();
  await expect(cue(p)).toHaveValue("Retry me");
  await p.evaluate(() => {
    Storage.prototype.setItem = () => {
      throw new DOMException("Full", "QuotaExceededError");
    };
  });
  await cue(p).fill("In memory");
  await expect(p.getByText(/Draft in memory only/)).toBeVisible();
  await button(p, "Processing queue").click();
  await button(p, "Create clips").click();
  await button(p, "Advanced Studio").click();
  await expect(cue(p)).toHaveValue("In memory");
  await button(p, "Save version").click();
  await expect(button(p, "Discard draft")).toHaveCount(0);
  await p.reload();
  await button(p, "Failure").click();
  await expect(cue(p)).toHaveValue("In memory");
});

test("new clip draft is independent of its project's saved revisions", async ({
  page: p,
}) => {
  const { revision: parent } = await seed(p, "Separate");
  await open(p, "Separate");
  const select = p.getByLabel("Revision", { exact: true });
  await select.selectOption("");
  await expect(cue(p)).toHaveCount(0);
  await p.getByText("Add caption", { exact: false }).click();
  await cue(p).fill("Independent draft");
  await select.selectOption(parent);
  await expect(cue(p)).toHaveValue("Original");
  await p.reload();
  await button(p, "Separate").click();
  await expect(cue(p)).toHaveValue("Original");
  await select.selectOption("");
  await expect(cue(p)).toHaveValue("Independent draft");
  await button(p, "Save version").click();
  await expect(button(p, "Discard draft")).toHaveCount(0);
  const row = await revision(p, await select.inputValue());
  expect(row.parent).toBeNull();
  expect(row.approved).toBeNull();
  await select.selectOption("");
  await expect(cue(p)).toHaveCount(0);
});

const draftKey = (id, rid) => "clipai.draft.v1." + id + "." + rid;
const stored = (p, k) => p.evaluate((key) => sessionStorage.getItem(key), k);
for (const name of ["Echo", "Lake"])
  test(
    name + " protects corrections during read denial",
    async ({ page: p }) => {
      const { id, revision: parent } = await seed(p, name);
      const key = draftKey(id, parent);
      const select = p.getByLabel("Revision", { exact: true });
      await open(p, name);
      await cue(p).fill("Keep " + name);
      const original = await stored(p, key);
      const sibling = name === "Lake" ? await version(p, id, "Sibling") : null;
      if (sibling) {
        await p.reload();
        await button(p, name).click();
        await select.selectOption(sibling);
        await expect(cue(p)).toHaveValue("Sibling");
        await cue(p).fill("Sibling draft");
        await select.selectOption(parent);
        await expect(cue(p)).toHaveValue("Keep " + name);
      }
      const siblingRaw = sibling && (await stored(p, draftKey(id, sibling)));
      await p.reload();
      await p.evaluate((k) => {
        const read = Storage.prototype.getItem;
        Storage.prototype.getItem = function (key) {
          if (this === sessionStorage && key === k)
            throw new DOMException("Denied", "SecurityError");
          return read.call(this, key);
        };
        window.restoreRead = () => (Storage.prototype.getItem = read);
      }, key);
      await button(p, name).click();
      await expect(p.getByRole("alert")).toContainText("Cannot read draft");
      await expect(p.getByText("Original", { exact: true })).toBeVisible();
      await expect(button(p, "Save version")).toHaveCount(0);
      await expect(button(p, "Discard damaged draft")).toHaveCount(0);
      await p.evaluate(() => window.restoreRead());
      expect(await stored(p, key)).toBe(original);
      const style = p.getByLabel("Template", { exact: true });
      await expect(style).toHaveCount(0);
      await button(p, "Retry recovery").click();
      await expect(cue(p)).toHaveValue("Keep " + name);
      await style.selectOption("Bold");
      expect(JSON.parse(await stored(p, key)).plan.cues[0].text).toBe(
        "Keep " + name,
      );
      await p.reload();
      await button(p, name).click();
      await expect(cue(p)).toHaveValue("Keep " + name);
      await expect(style).toHaveValue("Bold");
      if (sibling) {
        expect(await stored(p, draftKey(id, sibling))).toBe(siblingRaw);
        expect((await revision(p, sibling)).plan.cues[0].text).toBe("Sibling");
      }
      expect((await revision(p, parent)).plan.cues[0].text).toBe("Original");
    },
  );
test("null cue cannot crash Studio", async ({ page: p }) => {
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  const { id, revision: parent } = await seed(p, "Flint");
  await open(p, "Flint");
  await cue(p).fill("Damaged");
  const key = draftKey(id, parent);
  const d = JSON.parse(await stored(p, key));
  d.plan.cues[0] = null;
  const raw = JSON.stringify(d);
  await p.evaluate(([k, v]) => sessionStorage.setItem(k, v), [key, raw]);
  for (let i = 0; i < 2; i++) {
    await p.reload();
    await button(p, "Flint").click();
    await expect(p.getByRole("alert")).toContainText("Invalid draft");
    await expect(button(p, "Create clips")).toBeVisible();
    await expect(p.getByText("Original", { exact: true })).toBeVisible();
    expect(await stored(p, key)).toBe(raw);
  }
  await button(p, "Settings & diagnostics").click();
  await button(p, "Create clips").click();
  await button(p, "Advanced Studio").click();
  const select = p.getByLabel("Revision", { exact: true });
  await select.selectOption("");
  await expect(button(p, "Save version")).toBeVisible();
  await select.selectOption(parent);
  p.once("dialog", (d) => d.dismiss());
  await button(p, "Discard damaged draft").click();
  expect(await stored(p, key)).toBe(raw);
  p.once("dialog", (d) => d.accept());
  await button(p, "Discard damaged draft").click();
  await expect(cue(p)).toHaveValue("Original");
  expect(await stored(p, key)).toBeNull();
  expect(errors).toEqual([]);
});

test("invalid nested records remain isolated until recovery", async ({
  page: p,
}) => {
  const { id, revision: parent } = await seed(p, "Nested");
  await open(p, "Nested");
  await cue(p).fill("Recover me");
  const key = draftKey(id, parent);
  const valid = await stored(p, key);
  const original = JSON.parse(valid);
  await p.reload();
  const replace = (v) =>
    p.evaluate(([k, raw]) => sessionStorage.setItem(k, raw), [key, v]);
  for (const raw of [
    "{",
    "",
    JSON.stringify({ ...original, parent: "wrong" }),
    ...[
      { cuts: [null] },
      { events: [{}] },
      { suggestions: [{}] },
      { camera: {} },
      { metadata: { TikTok: [] } },
    ].map((patch) =>
      JSON.stringify({ ...original, plan: { ...original.plan, ...patch } }),
    ),
  ]) {
    await replace(raw);
    await button(p, "Nested").click();
    await expect(p.getByRole("alert")).toContainText("Invalid draft");
    expect(await stored(p, key)).toBe(raw);
    await button(p, "Processing queue").click();
  }
  await button(p, "Nested").click();
  await expect(p.getByRole("alert")).toContainText("Invalid draft");
  await replace(valid);
  p.once("dialog", (d) => d.accept());
  await button(p, "Discard damaged draft").click();
  await expect(p.getByText(/Draft changed/)).toBeVisible();
  expect(await stored(p, key)).toBe(valid);
  await button(p, "Retry recovery").click();
  await expect(cue(p)).toHaveValue("Recover me");
});

test("Studio listens and saves a spelling as an unapproved child", async ({
  page: p,
}) => {
  const { id } = await seed(p, "Caption review");
  const parent = await post(p, "/projects/" + id + "/revisions", {
    start: 0,
    end: 3000,
    smart_captions: true,
    cues: [
      { start: 200, end: 600, text: "the", word: true, confidence: 0.95 },
      {
        start: 1200,
        end: 1600,
        text: "DOB",
        word: true,
        confidence: 0.45,
        alternative: "Dove",
        disputed: true,
      },
      {
        start: 1600,
        end: 2000,
        text: "satellites",
        word: true,
        confidence: 0.97,
      },
      {
        start: 2000,
        end: 2300,
        text: "satellites",
        word: true,
        confidence: 0.99,
      },
    ],
  });
  await open(p, "Caption review");
  const select = p.getByLabel("Revision", { exact: true });
  await select.selectOption(parent);
  await button(p, "1.20 · DOB").click();
  await expect(p.locator("#cue-1")).toBeFocused();
  await expect(p.getByText("Possible repeat", { exact: true })).toBeVisible();
  await button(p, "Use spelling · Dove").click();
  const saved = p.waitForResponse(
    (response) =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/api/v1/projects/" + id + "/revisions",
  );
  await button(p, "Save version").click();
  const child = (await (await saved).json()).id;
  expect(child).not.toBe(parent);
  await expect(select).toHaveValue(child);
  await expect(button(p, "Discard draft")).toHaveCount(0);
  const row = await revision(p, child);
  expect(row.parent).toBe(parent);
  expect(row.approved).toBeNull();
  expect(row.plan.cues[1]).toMatchObject({
    text: "Dove",
    reviewed: true,
    start: 1200,
    end: 1600,
  });
  expect((await revision(p, parent)).plan.cues[1].text).toBe("DOB");
});
