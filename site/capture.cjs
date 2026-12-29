// Capture actual CLI output with an isolated profile and no network access.
const { firefox } = require("../result-site/node_modules/playwright");
const { execFileSync } = require("node:child_process");
const { mkdtempSync, writeFileSync } = require("node:fs");
const { resolve } = require("node:path");
const home = mkdtempSync(resolve("result-site/capture-"));
const env = { HOME: home, PATH: process.env.PATH, XDG_CONFIG_HOME: home };
function run(cmd, args) {
  return execFileSync("./scripts/" + cmd, args, {env, encoding: "utf8"}).trimEnd();
}
writeFileSync(home + "/fixture", "");
run("everyware", ["setup", "--host", "192.0.2.40", "--user", "demo", "--identity", home + "/fixture"]);

(async () => {
  const browser = await firefox.launch();
  try {
    const page = await browser.newPage({viewport: {width: 720, height: 640}, deviceScaleFactor: 2});
    for (const [name, title, cmd, commands] of [
      ["connect", "EVERYWARE  /  CONNECT", "everyware", [["--version"], ["doctor"]]],
      ["operator", "EVERYWARE  /  OPERATOR", "control", [["request", "demo", "ams3"], ["status"]]]
    ]) {
      await page.setContent(`<style>
        *{box-sizing:border-box}body{margin:0}main{background:#262522;color:#fbf1c7;font:18px/1.55 "Source Code Pro",monospace}
        header{border-bottom:1px solid #57534a;padding:17px 28px;display:flex;justify-content:space-between;align-items:center;font-size:14px;letter-spacing:1px}
        header span{color:#c1b79c}pre{padding:22px 28px 28px;white-space:pre-wrap;margin:0;font:inherit}
        b{color:#fe9a56}i{font-style:normal;color:#b8c97c}
        </style><main><header>${title}<span>LOCAL DEMO</span></header><pre></pre></main>`);
      const steps = commands.map(args => [((cmd === "control") ? "scripts/" : "") + cmd + " " + args.join(" "), run(cmd, args)]);
      await page.evaluate(steps => {
        const out = document.querySelector("pre");
        for (const [cmd, result] of steps) {
          if (out.childNodes.length) out.append("\n\n");
          const prompt = document.createElement("b");
          prompt.textContent = "$ " + cmd;
          out.append(prompt);
          for (const line of result.split("\n")) {
            const row = document.createElement(line.includes("  OK  ") ? "i" : "span");
            row.textContent = line;
            out.append("\n", row);
          }
        }
      }, steps);
      await page.locator("main").screenshot({path: "site/assets/" + name + ".png"});
    }
  } finally {
    await browser.close();
  }
})().catch(err => { console.error(err); process.exitCode = 1; });
