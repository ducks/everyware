const { firefox } = require("../result-site/node_modules/playwright");
const { mkdirSync } = require("node:fs");
const { spawn } = require("node:child_process");
const { once } = require("node:events");
const assert = require("node:assert/strict");
const offer = require("./content/offer.json");
const shots = "result-site/screens";
mkdirSync(shots, { recursive: true });

async function test(browser, baseURL) {
  const page = await browser.newPage({ baseURL, colorScheme: "light" });
  page.setDefaultTimeout(5000);
  const errors = [],
    plates = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("request", (r) => {
    if (r.url().endsWith(".webp")) plates.push(r.url().split("/").pop());
    if (!r.url().startsWith(baseURL)) errors.push(r.url());
  });
  const mode = async (value) =>
    page.waitForSelector('html[data-mode="' + value + '"]');
  const ready = () =>
    page.evaluate(async () => {
      await document.fonts.ready;
      return [...document.fonts].map((f) => f.status);
    });
  const visit = async (path) => {
    const response = await page.goto(path);
    assert([200, 304].includes(response.status()), path);
    await ready();
    const mismatches = await page.evaluate(() => {
      const roles = {
        "h1, h2, .brand, .big, nav a": "Vault Alarm",
        "body, p, .actions a": "Atkinson Hyperlegible",
        "small, footer, .flow text, .price > div, .metadata, label, time": "Berkeley Mono",
      };
      const errors = [];
      for (const [selector, family] of Object.entries(roles)) {
        for (const el of document.querySelectorAll(selector)) {
          const actual = getComputedStyle(el).fontFamily.split(",")[0].replaceAll('"', "");
          if (actual !== family || !document.fonts.check(`16px "${family}"`))
            errors.push({ selector, family, actual });
        }
      }
      return errors;
    });
    assert.deepEqual(mismatches, [], path);
  };
  const fits = async () => {
    const issue = await page.evaluate(() => {
      const bounds = (s) => document.querySelector(s).getBoundingClientRect();
      const menu = [...document.querySelectorAll(".footer-menu a")].map(
        (a) => a.getBoundingClientRect(),
      );
      const research = bounds('.footer-side a[href="https://research.getmoist.dev/"]');
      if (menu[0].top !== menu[1].top || menu[1].left <= menu[0].right)
        return "footer menu is not horizontal";
      if (innerWidth >= 768 && menu.some(link => link.top !== menu[0].top))
        return "footer menu wrapped on desktop";
      if (menu.some(link => link.bottom > research.top && link.right >= research.left))
        return "footer links overlap";
      if (document.documentElement.scrollWidth > innerWidth)
        return "page overflow";
      if (
        bounds(".brand").right > bounds("#theme").left &&
        bounds(".brand").bottom > bounds("#theme").top
      )
        return "brand collision";
      if (getComputedStyle(document.querySelector("h1")).transform !== "none")
        return "headline font distorted";
      if (bounds("h1").right > innerWidth + 1) return "headline overflow";
      if (
        document.querySelector(".hero") &&
        bounds("strong").right > innerWidth
      )
        return "period clipped";
      if (
        document.querySelector(".price") &&
        bounds(".price img").left < bounds(".price div:nth-child(2)").right
      )
        return "price collision";
      return "";
    });
    assert(!issue, page.url() + " " + page.viewportSize().width + " " + issue);
  };
  await visit("/");
  assert.deepEqual(await ready(), ["loaded", "loaded", "loaded"]);
  assert.deepEqual(plates, ["station-day.webp"]);
  await page.setViewportSize({ width: 1536, height: 1024 });
  const geometry = await page.evaluate(() => {
    const bounds = (s) => document.querySelector(s).getBoundingClientRect();
    return [
      bounds("header").bottom,
      bounds(".overview").top,
      bounds("strong").right,
    ];
  });
  assert(
    Math.abs(geometry[0] - 84) < 3 &&
      Math.abs(geometry[1] - 840) < 3 &&
      geometry[2] < 520,
    geometry,
  );
  await page.emulateMedia({ colorScheme: "dark" });
  await mode("night");
  await page.emulateMedia({ colorScheme: "light" });
  await mode("day");
  await page.keyboard.press("Tab");
  for (let i = 0; i < 4; i++) await page.keyboard.press("Tab");
  assert(await page.locator("#theme:focus").count());
  await page.keyboard.press("Enter");
  await mode("night");
  const pricing = page.locator('nav a[href="/pricing/"]');
  const checkAccent = async () => {
    const styles = await pricing.evaluate((link) => {
      const css = getComputedStyle(link);
      return [css.color, css.textDecorationLine, getComputedStyle(document.querySelector("small")).color];
    });
    assert.equal(styles[0], styles[2]);
    assert.equal(styles[1], "none");
  };
  await pricing.hover();
  await checkAccent();
  await page.mouse.down();
  await checkAccent();
  await page.mouse.up();
  await page.waitForURL("**/pricing/");
  await page.mouse.move(0, 0);
  await checkAccent();
  await page.reload();
  await mode("night");
  assert.equal(new URL(page.url()).pathname, "/pricing/");
  await page.goBack();
  await mode("night");
  assert.equal(new URL(page.url()).pathname, "/");
  await page.goForward();
  await mode("night");
  assert.equal(await page.locator("footer button").count(), 0);
  await page.click("#theme", { modifiers: ["Shift"] });
  await mode("day");
  await checkAccent();
  await page.click('footer a[href="/pricing/"]');
  await page.click('nav a[href="/network/"]');
  assert.equal(await page.getAttribute('nav a[href="/network/"]', 'aria-current'), 'page');
  await page.click('main a[href="/pricing/"]');
  assert(await page.locator("nav a[aria-current=page]").count());
  for (const width of [320, 390, 768, 1024, 1280, 1536, 1920]) {
    await page.setViewportSize({ width, height: 1024 });
    for (const [theme, scheme] of [
      ["day", "light"],
      ["night", "dark"],
    ]) {
      await page.emulateMedia({ colorScheme: scheme });
      for (const [name, path] of [
        ["home", "/"],
        ["pricing", "/pricing/"],
        ["guide", "/how-it-works/"],
      ]) {
        await visit(path);
        await mode(theme);
        await fits();
        if (name === "pricing") {
          const text = await page.innerText("main");
          for (const term of [offer.amount, offer.unit, offer.status])
            assert(text.includes(term), term);
        }
        await page.screenshot({
          path: shots + "/" + name + "-" + theme + "-" + width + ".png",
          fullPage: true,
        });
      }
    }
    console.log("Checked day and night at", width);
  }
  for (const width of [320, 561, 640, 1024, 1536]) {
    await page.setViewportSize({ width, height: 720 });
    for (const path of [
      "/",
      "/pricing/",
      "/status/",
      "/network/",
      "/how-it-works/",
    ]) {
      await visit(path);
      await fits();
    }
  }
  assert.equal((await page.goto("/absent/deep/path/")).status(), 404);
  assert.equal(await page.textContent("h1"), "Signal lost.");
  await page.click('main a[href="/"]');
  assert.deepEqual(errors, []);
  const zoom = await browser.newPage({
    baseURL,
    viewport: { width: 768, height: 512 },
    deviceScaleFactor: 2,
    reducedMotion: "reduce",
  });
  await zoom.goto("/");
  await zoom.locator('nav a[href="/pricing/"]').focus();
  await zoom.keyboard.press("Enter");
  await zoom.waitForURL("**/pricing/");
  await zoom.evaluate(() => document.fonts.ready);
  assert(
    await zoom.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  assert(await zoom.locator(".big").isVisible());
  const tab = await browser.newPage({ baseURL });
  await tab.goto("/pricing/");
  assert.equal(await tab.textContent(".big"), offer.amount);
  const denied = await browser.newPage({ baseURL, colorScheme: "light" });
  await denied.addInitScript(() =>
    Object.defineProperty(window, "localStorage", {
      get() {
        throw new Error("blocked");
      },
    }),
  );
  await denied.goto("/");
  await denied.click("#theme");
  assert.equal(await denied.getAttribute("html", "data-mode"), "night");
  const nojs = await browser.newPage({
    baseURL,
    javaScriptEnabled: false,
    colorScheme: "dark",
  });
  const nightAssets = [];
  nojs.on("request", (r) => {
    if (r.url().endsWith(".webp")) nightAssets.push(r.url().split("/").pop());
  });
  await nojs.goto("/");
  assert.deepEqual(nightAssets, ["station-night.webp"]);
  assert(
    (
      await nojs
        .locator(".hero")
        .evaluate((el) => getComputedStyle(el, "::before").backgroundImage)
    ).includes("station-night"),
  );
  await nojs.click('nav a[href="/pricing/"]');
  assert.equal(await nojs.textContent(".big"), offer.amount);
  console.log("Navigation, keyboard, theme, privacy and 404 checks passed.");
}

(async () => {
  const server = spawn("python3", ["site/serve.py"], {
    env: { ...process.env, PORT: "0" },
    stdio: ["ignore", "pipe", "ignore"],
  });
  try {
    const [url] = await once(server.stdout, "data");
    const browser = await firefox.launch();
    try {
      await test(browser, url.toString().trim());
    } finally {
      await browser.close();
    }
  } finally {
    server.kill();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
