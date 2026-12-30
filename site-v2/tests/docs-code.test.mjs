import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { sanitizeRayeText } from "../scripts/sanitize-text.mjs";

const code = [
  "Run `QT_QPA_PLATFORMTHEME=kde` now.",
  "",
  "```",
  "match:class = ^(org\\.kde\\.kcalc)$",
  "```",
  "",
  "    sudo apt install debian-keyring ubuntu-drivers-common plasma-workspace",
  "",
  "See [the wiki](https://wiki.debian.org/KDE).",
].join("\n");

for (const locale of ["en", "fr"]) {
  test(`code, commands and addresses keep their real names (${locale})`, () => {
    assert.equal(sanitizeRayeText(code, locale), code);
  });
}

test("running text still follows the naming rule", () => {
  assert.equal(sanitizeRayeText("KDE uses `kde`, like Debian.", "en"), "the standard desktop uses `kde`, like the package base.");
});

test("a wrapped list line is running text, not code", () => {
  assert.equal(sanitizeRayeText("- one\n    KDE two", "en"), "- one\n    the standard desktop two");
});

test("no published code block or inline code carries a replaced name", () => {
  const { pages } = JSON.parse(readFileSync(new URL("../src/content/docs-data.json", import.meta.url), "utf8"));
  const replaced = /standard desktop|bureau standard|package base|base de paquets|base system|syst[eè]me de base|compatibility layer|couche de compatibilit|factory system|syst[eè]me d'origine|other (desktops|vendors|systems)|d'autres (syst|fabricants)|rolling systems|built-in assistants|assistants int/i;
  for (const [locale, list] of Object.entries(pages)) {
    for (const page of Object.values(list)) {
      for (const [, , body] of page.html.matchAll(/<(pre|code)\b[^>]*>([\s\S]*?)<\/\1>/g)) {
        assert.doesNotMatch(body, replaced, `${locale}/${page.slug}`);
      }
    }
  }
});

const published = () => {
  const { pages } = JSON.parse(readFileSync(new URL("../src/content/docs-data.json", import.meta.url), "utf8"));
  return Object.entries(pages).flatMap(([locale, list]) => Object.values(list).map((page) => [`${locale}/${page.slug}`, page.html]));
};

test("indented commands are shown as command blocks, one per line", () => {
  const all = published().map(([, html]) => html).join("");
  assert.match(all, /<pre><code>sudo apt install git\ngit clone /);
});

test("no page shows a markdown link as text", () => {
  for (const [name, html] of published()) {
    assert.doesNotMatch(html.replace(/<pre>[\s\S]*?<\/pre>/g, ""), /\]\s*\([^)\s]+\.md/, name);
  }
});
