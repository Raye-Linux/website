// The Accept button of a task unlocks once the whole description was scrolled
// to the bottom and a few seconds went by. Without JavaScript it stays usable.
(function () {
  var hint = document.querySelector(".task-read-hint");
  var end = document.getElementById("task-end");
  var accept = document.querySelectorAll('input[name="answer"][value="accept"]');
  if (!hint || !end || !accept.length) return;
  var buttons = [];
  accept.forEach(function (input) {
    var b = input.form.querySelector("button");
    b.disabled = true;
    buttons.push(b);
  });
  var seconds = parseInt(hint.getAttribute("data-read-seconds"), 10) || 5;
  var timed = false, seen = false;
  function unlock() {
    if (!timed || !seen) return;
    buttons.forEach(function (b) { b.disabled = false; });
    hint.hidden = true;
  }
  function check() {
    if (end.getBoundingClientRect().top <= window.innerHeight) { seen = true; unlock(); }
  }
  setTimeout(function () { timed = true; unlock(); }, seconds * 1000);
  window.addEventListener("scroll", check, { passive: true });
  window.addEventListener("resize", check);
  check();
})();
