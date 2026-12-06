// Runs before the page draws: default visitors on "/" to English (/en/)
// unless they explicitly selected French with the language switch.
(function () {
  "use strict";
  if (window.location.pathname !== "/") return;
  var choice = null;
  try { choice = window.localStorage.getItem("raye-lang"); } catch (e) { /* storage off */ }
  if (choice === "fr") return;
  window.location.replace("/en/" + window.location.search + window.location.hash);
})();
