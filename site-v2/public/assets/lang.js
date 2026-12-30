// Runs before the page draws on "/": send every browser to its language
// prefix (/en/, /fr/, /ru/, /uk/), defaulting to /en/ even when the browser
// is already in English (while "/" itself renders English for crawlers and
// no-JS clients).
(function () {
  "use strict";
  if (window.location.pathname !== "/") return;
  var SUPPORTED = { en: "/en/", fr: "/fr/", ru: "/ru/", uk: "/uk/" };
  var target = null;
  try {
    var saved = window.localStorage.getItem("raye-lang");
    if (saved && SUPPORTED[saved]) target = SUPPORTED[saved];
  } catch (e) { /* storage off */ }
  if (!target) {
    var langs = navigator.languages && navigator.languages.length
      ? navigator.languages : [navigator.language || "en"];
    for (var i = 0; i < langs.length; i++) {
      var code = String(langs[i] || "").toLowerCase().split(/[-_]/)[0];
      if (SUPPORTED[code]) { target = SUPPORTED[code]; break; }
    }
  }
  if (!target) target = "/en/";
  window.location.replace(target + window.location.search + window.location.hash);
})();
