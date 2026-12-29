import assert from "node:assert/strict";
import { access, readFile } from "node:fs/promises";
import test from "node:test";

const root = new URL("../", import.meta.url);
const read = (path) => readFile(new URL(path, root), "utf8");

test("the partners page is native in both languages", async () => {
  const content = await read("src/content/partners.ts");
  for (const link of [
    "https://discord.gg/sched",
    "https://www.tiktok.com/@scheduleteams/",
    "https://github.com/Raye-Linux/raye-shade",
  ]) {
    assert.ok(content.includes(link), `missing ${link}`);
  }
  assert.ok(content.includes("Raye Shade"));
  assert.ok(!content.includes("Raye Linux Security"));
  assert.ok(!content.includes("raye-arch"), "Arch edition must not appear on the Partners page");
  for (const page of ["src/app/(fr)/fr/partenaires/page.tsx", "src/app/(en)/en/partners/page.tsx"]) {
    await access(new URL(page, root));
  }
  const importer = await read("scripts/import-legacy.mjs");
  for (const route of ["/partenaires/", "/en/partners/"]) assert.ok(importer.includes(`"${route}"`));
  for (const old of ["../site/partenaires/index.html", "../site/en/partners/index.html"]) {
    await assert.rejects(access(new URL(old, root)));
  }
});

for (const [path, archTitle] of [
  ["../site/telecharger/index.html", ">Raye Linux édition Arch</h2>"],
  ["../site/en/download/index.html", ">Raye Linux Arch edition</h2>"],
]) {
  test(`${path} announces Raye Shade and Arch edition without inline styles`, async () => {
    const html = await read(path);
    assert.ok(html.includes("Raye Shade"));
    assert.ok(!html.includes("Raye Linux Security"));
    assert.ok(html.includes("https://github.com/Raye-Linux/raye-shade"));
    assert.ok(html.includes(archTitle));
    assert.ok(html.includes("https://github.com/Raye-Linux/raye-arch"));
    assert.ok(html.includes(">Raye Linux Net Install</h2>"));
    assert.ok(!html.includes(".iso</h2>"), "titles name the product, not the file");
    assert.ok(!html.includes("style="), "inline styles must not be used");
  });
}
