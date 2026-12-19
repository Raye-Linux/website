import assert from "node:assert/strict";
import { access, readFile } from "node:fs/promises";
import test from "node:test";

const root = new URL("../", import.meta.url);
const read = (path) => readFile(new URL(path, root), "utf8");

test("the partners page is native in both languages", async () => {
  const content = await read("src/content/partners.ts");
  for (const link of ["https://discord.gg/sched", "https://www.tiktok.com/@scheduleteams/", "https://github.com/Raye-Linux/security"]) {
    assert.ok(content.includes(link));
  }
  for (const page of ["src/app/(fr)/partenaires/page.tsx", "src/app/(en)/en/partners/page.tsx"]) await access(new URL(page, root));
  const importer = await read("scripts/import-legacy.mjs");
  for (const route of ["/partenaires/", "/en/partners/"]) assert.ok(importer.includes(`"${route}"`));
  for (const old of ["../site/partenaires/index.html", "../site/en/partners/index.html"]) {
    await assert.rejects(access(new URL(old, root)));
  }
});

for (const path of ["../site/telecharger/index.html", "../site/en/download/index.html"]) {
  test(`${path} announces Raye Linux Security without inline styles`, async () => {
    const html = await read(path);
    assert.ok(html.includes("https://github.com/Raye-Linux/security"));
    assert.ok(html.includes('id="security-edition"'));
    assert.doesNotMatch(html.match(/<main[\s\S]*<\/main>/)[0], /<style|style="/);
  });
}
