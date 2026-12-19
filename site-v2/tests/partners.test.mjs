import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import test from "node:test";

const site = new URL("../../site/", import.meta.url);
const read = (path) => readFile(new URL(path, site), "utf8");

for (const [path, discord, other] of [
  ["partenaires/index.html", "https://discord.gg/sched", "/en/partners/"],
  ["en/partners/index.html", "https://discord.gg/sched", "/partenaires/"],
]) {
  test(`${path} links Schedule and its other language`, async () => {
    const html = await read(path);
    assert.ok(html.includes(discord));
    assert.ok(html.includes("https://www.tiktok.com/@scheduleteams/"));
    assert.ok(html.includes(`href="${other}"`));
    assert.match(html, /<img [^>]*alt="[^"]+"/);
  });
}

for (const path of ["telecharger/index.html", "en/download/index.html"]) {
  test(`${path} announces Raye Linux Security`, async () => {
    const html = await read(path);
    assert.ok(html.includes("https://github.com/Raye-Linux/security"));
    assert.ok(html.includes('id="security-edition"'));
  });
}
