// Fails when a join page or its form scrolls sideways at 390 px or 1300 px.
// Needs a running server (SITE_URL) and Playwright with a Chromium (CHROMIUM_PATH if not bundled).
import { createRequire } from "node:module";

const base = process.env.SITE_URL ?? "http://127.0.0.1:3000";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const pages = [
  ...["beta", "public-beta", "beta-dev", "developer", "translator", "moderator", "design-and-more"].map((r) => `/en/join/${r}/`),
  ...["beta-privee", "beta-publique", "beta-dev", "developpement", "traduction", "moderation", "design-et-autres"].map((r) => `/rejoindre/${r}/`),
];
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined, args: ["--no-sandbox"] });
const failures = [];
for (const theme of ["dark", "light"]) {
  for (const width of [390, 1300]) {
    const page = await browser.newPage({ viewport: { width, height: 900 } });
    for (const path of pages) {
      await page.goto(base + path, { waitUntil: "networkidle" });
      await page.evaluate((t) => { document.documentElement.dataset.theme = t; }, theme);
      const wide = await page.evaluate(() => {
        const limit = document.documentElement.clientWidth;
        const form = document.querySelector("#join-form");
        const out = [];
        if (document.documentElement.scrollWidth > limit) out.push("page");
        for (const el of form ? form.querySelectorAll("*") : []) {
          if (el.closest("[hidden], .hp, .visually-hidden")) continue;
          const box = el.getBoundingClientRect();
          if (box.width && (box.right > limit + 0.5 || box.left < -0.5)) out.push(el.id || el.className || el.tagName);
        }
        return out;
      });
      if (wide.length) failures.push(`${path} ${theme} ${width}px: ${wide.slice(0, 3).join(", ")}`);
    }
    await page.close();
  }
}
await browser.close();
if (failures.length) { console.error(failures.join("\n")); process.exit(1); }
console.log(`Join forms: no horizontal overflow (${pages.length} pages, 390 and 1300 px, light and dark).`);
