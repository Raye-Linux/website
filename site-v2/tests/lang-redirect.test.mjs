import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import vm from "node:vm";

const scriptSource = await readFile(new URL("../public/assets/lang.js", import.meta.url), "utf8");

function runLangScript({ pathname = "/", search = "", hash = "", languages = ["en-US"], language = "en-US", saved = null }) {
  let redirectedTo = null;
  const storage = new Map();
  if (saved !== null) storage.set("raye-lang", saved);
  const sandbox = {
    window: {
      location: {
        pathname,
        search,
        hash,
        replace(url) { redirectedTo = url; },
      },
      localStorage: {
        getItem(key) { return storage.has(key) ? storage.get(key) : null; },
      },
    },
    navigator: { languages, language },
  };
  vm.runInNewContext(scriptSource, sandbox);
  return redirectedTo;
}

// Root "/" redirects every browser to its language prefix (including English -> /en/)
assert.equal(runLangScript({ languages: ["en-US", "en"] }), "/en/");
assert.equal(runLangScript({ languages: ["en-GB"] }), "/en/");
assert.equal(runLangScript({ languages: ["fr-CA", "fr", "en-US"] }), "/fr/");
assert.equal(runLangScript({ languages: ["fr-FR"] }), "/fr/");
assert.equal(runLangScript({ languages: ["ru-RU", "ru"] }), "/ru/");
assert.equal(runLangScript({ languages: ["uk-UA", "ru"] }), "/uk/");
// Unsupported languages fall back to /en/
assert.equal(runLangScript({ languages: ["es-ES", "de-DE"] }), "/en/");
assert.equal(runLangScript({ languages: [] , language: "ja-JP" }), "/en/");
// First supported language in browser preference order wins
assert.equal(runLangScript({ languages: ["es-ES", "fr-FR", "en-US"] }), "/fr/");
assert.equal(runLangScript({ languages: ["de-DE", "uk", "en"] }), "/uk/");
// Saved localStorage preference overrides browser language
assert.equal(runLangScript({ languages: ["fr-CA"], saved: "en" }), "/en/");
assert.equal(runLangScript({ languages: ["en-US"], saved: "fr" }), "/fr/");
assert.equal(runLangScript({ languages: ["en-US"], saved: "ru" }), "/ru/");
assert.equal(runLangScript({ languages: ["en-US"], saved: "uk" }), "/uk/");
// Invalid saved preference falls back to browser detection
assert.equal(runLangScript({ languages: ["fr-FR"], saved: "xx" }), "/fr/");
// Query string and hash are preserved
assert.equal(runLangScript({ languages: ["en-US"], search: "?utm=1", hash: "#reviews" }), "/en/?utm=1#reviews");
assert.equal(runLangScript({ languages: ["fr-CA"], search: "?a=b", hash: "#avis" }), "/fr/?a=b#avis");
// Non-root paths are never redirected by lang.js
assert.equal(runLangScript({ pathname: "/en/", languages: ["fr-CA"] }), null);
assert.equal(runLangScript({ pathname: "/fr/", languages: ["en-US"] }), null);
assert.equal(runLangScript({ pathname: "/ru/", languages: ["en-US"] }), null);
assert.equal(runLangScript({ pathname: "/uk/", languages: ["en-US"] }), null);
assert.equal(runLangScript({ pathname: "/fr/telecharger/", languages: ["en-US"] }), null);

console.log("PASS lang.js root auto-redirect for all languages, preferences, fallback, query/hash, and non-root no-op");
