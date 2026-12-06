// rayelinux.com, V1 pages: the "Join the team" form and the live numbers of
// the Community page. Both talk to our own server only (/api/join,
// /api/community); nothing is loaded from elsewhere. Without this script the
// form still works (a plain POST answered by a page) and the Community page
// still has its button.
// Source: tools/site_v1.js, copied to assets/v1.js by site_v1.py.
(function () {
  "use strict";
  if (!window.fetch || !document.querySelector) return;

  function ready(fn) {
    if (document.readyState !== "loading") fn();
    else document.addEventListener("DOMContentLoaded", fn);
  }

  // which field an answer of /api/join is about
  var FIELD = { email: "email", discord: "discord", why_short: "why", links: "why", work_links: "links",
    languages: "languages", consent: "consent", account: "email", github: "github",
    account_unavailable: "email" };

  var OAUTH_LANG = document.documentElement.lang === "fr" ? "fr" : "en";
  var OAUTH_TEXT = {
    fr: {
      discord: "Connecter avec Discord",
      github: "Connecter avec GitHub",
      connected: "Connecté :",
      disconnect: "Déconnecter",
      failed: "La connexion a échoué. Réessayez ou entrez votre nom d'utilisateur ci-dessous.",
      unavailable: "La connexion OAuth n'est pas encore activée sur ce serveur — entrez votre nom d'utilisateur ci-dessous."
    },
    en: {
      discord: "Connect with Discord",
      github: "Connect with GitHub",
      connected: "Connected as",
      disconnect: "Disconnect",
      failed: "Connection failed. Try again or type your username below.",
      unavailable: "OAuth sign-in isn't enabled on this server yet — type your username below."
    }
  }[OAUTH_LANG];

  var OAUTH_PATHS = {
    discord: "M20.317 4.37a19.8 19.8 0 0 0-4.885-1.515.074.074 0 0 0-.079.037c-.21.375-.444.864-.608 1.25a18.3 18.3 0 0 0-5.487 0 13 13 0 0 0-.617-1.25.08.08 0 0 0-.079-.037A19.7 19.7 0 0 0 3.677 4.37a.1.1 0 0 0-.032.027C.533 9.046-.32 13.58.099 18.057a.08.08 0 0 0 .031.057a19.9 19.9 0 0 0 5.993 3.03.08.08 0 0 0 .084-.028c.462-.63.874-1.295 1.226-1.994.021-.041.001-.09-.041-.106a13 13 0 0 1-1.872-.892.077.077 0 0 1-.008-.128 10 10 0 0 0 .372-.292.07.07 0 0 1 .077-.01c3.928 1.793 8.18 1.793 12.062 0a.07.07 0 0 1 .078.01q.181.149.373.292a.077.077 0 0 1-.006.127 12.3 12.3 0 0 1-1.873.892.077.077 0 0 0-.041.107c.36.698.772 1.362 1.225 1.993a.08.08 0 0 0 .084.028 19.8 19.8 0 0 0 6.002-3.03.08.08 0 0 0 .032-.054c.5-5.177-.838-9.674-3.549-13.66a.06.06 0 0 0-.031-.03M8.02 15.33c-1.182 0-2.157-1.085-2.157-2.419 0-1.333.956-2.419 2.157-2.419 1.21 0 2.176 1.096 2.157 2.42 0 1.333-.956 2.418-2.157 2.418m7.975 0c-1.183 0-2.157-1.085-2.157-2.419 0-1.333.955-2.419 2.157-2.419 1.21 0 2.176 1.096 2.157 2.42 0 1.333-.946 2.418-2.157 2.418",
    github: "M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"
  };

  function oauthSvg(provider) {
    var ns = "http:" + "//www.w3.org/2000/svg";
    var svg = document.createElementNS(ns, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("width", "16");
    svg.setAttribute("height", "16");
    svg.setAttribute("fill", "currentColor");
    svg.setAttribute("aria-hidden", "true");
    var path = document.createElementNS(ns, "path");
    path.setAttribute("d", OAUTH_PATHS[provider]);
    svg.appendChild(path);
    return svg;
  }

  function setupOAuth(form) {
    if (form.dataset.oauthMounted) return;
    form.dataset.oauthMounted = "1";
    var draftKey = "raye-join-draft:" + location.pathname;
    var providers = { discord: false, github: false };
    var controls = {};

    function saveDraft() {
      var data = {};
      Array.prototype.forEach.call(form.elements, function (el) {
        if (!el.name || el.type === "hidden" || el.name === "website") return;
        data[el.name] = el.type === "checkbox" ? el.checked : el.value;
      });
      try { sessionStorage.setItem(draftKey, JSON.stringify(data)); } catch (e) {}
    }

    function restoreDraft() {
      var raw = null;
      try { raw = sessionStorage.getItem(draftKey); } catch (e) {}
      if (!raw) return;
      try {
        var data = JSON.parse(raw);
        Object.keys(data).forEach(function (name) {
          var el = form.elements[name];
          if (!el || el.readOnly) return;
          if (el.type === "checkbox") el.checked = !!data[name];
          else if (!el.value && typeof data[name] === "string") el.value = data[name];
        });
      } catch (e) {}
    }

    function renderControl(provider, connected) {
      var ctl = controls[provider];
      if (!ctl) return;
      while (ctl.row.firstChild) ctl.row.removeChild(ctl.row.firstChild);
      ctl.note.textContent = "";
      if (connected && connected.username) {
        var badge = document.createElement("span");
        badge.className = "oauth-badge";
        badge.appendChild(oauthSvg(provider));
        badge.appendChild(document.createTextNode(OAUTH_TEXT.connected + " " + connected.username));
        var disc = document.createElement("button");
        disc.type = "button";
        disc.className = "oauth-disconnect";
        disc.textContent = OAUTH_TEXT.disconnect;
        disc.addEventListener("click", function () {
          disc.disabled = true;
          fetch("/api/oauth/disconnect", {
            method: "POST",
            headers: { "Content-Type": "application/json", "Accept": "application/json" },
            body: JSON.stringify({ provider: provider }),
            credentials: "same-origin"
          }).then(function (r) { return r.json().catch(function () { return {}; }); })
            .then(function (res) {
              ctl.input.readOnly = false;
              ctl.input.value = "";
              renderControl(provider, res.connected && res.connected[provider]);
            })
            .catch(function () { disc.disabled = false; });
        });
        ctl.row.appendChild(badge);
        ctl.row.appendChild(disc);
        ctl.input.value = connected.username;
        ctl.input.readOnly = true;
      } else {
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "oauth-btn oauth-btn-" + provider;
        btn.appendChild(oauthSvg(provider));
        btn.appendChild(document.createTextNode(OAUTH_TEXT[provider]));
        btn.addEventListener("click", function () {
          if (!providers[provider]) {
            ctl.note.textContent = OAUTH_TEXT.unavailable;
            ctl.input.focus();
            return;
          }
          saveDraft();
          location.href = "/api/oauth/" + provider + "/start?return=" + encodeURIComponent(location.pathname);
        });
        ctl.row.appendChild(btn);
        ctl.input.readOnly = false;
      }
    }

    ["discord", "github"].forEach(function (provider) {
      var input = form.elements[provider];
      if (!input || !input.parentNode) return;
      var wrap = document.createElement("div");
      wrap.className = "oauth-connect";
      var row = document.createElement("div");
      row.className = "oauth-row";
      var note = document.createElement("p");
      note.className = "oauth-note";
      note.setAttribute("role", "status");
      wrap.appendChild(row);
      wrap.appendChild(note);
      input.parentNode.insertBefore(wrap, input);
      controls[provider] = { input: input, row: row, note: note };
      renderControl(provider, null);
    });

    restoreDraft();

    var params = new URLSearchParams(location.search);
    var oauthErr = params.get("oauth_error");
    if (params.has("oauth") || oauthErr) {
      if (oauthErr && controls[oauthErr]) {
        controls[oauthErr].note.textContent = OAUTH_TEXT.failed;
      }
      params.delete("oauth");
      params.delete("oauth_error");
      var nextSearch = params.toString();
      if (window.history && history.replaceState) {
        history.replaceState(null, "", location.pathname + (nextSearch ? "?" + nextSearch : "") + location.hash);
      }
    }

    fetch("/api/oauth/status", { headers: { "Accept": "application/json" }, credentials: "same-origin" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data) return;
        if (data.providers) providers = data.providers;
        ["discord", "github"].forEach(function (provider) {
          var connected = data.connected && data.connected[provider];
          renderControl(provider, connected || null);
        });
      })
      .catch(function () {});

    return {
      clearDraft: function () {
        try { sessionStorage.removeItem(draftKey); } catch (e) {}
      }
    };
  }

  function setupForm(form) {
    var oauth = setupOAuth(form);
    var button = form.querySelector("button[type=submit]");
    var msg = document.getElementById("join-msg");
    var label = button.textContent;

    function clearErrors() {
      Array.prototype.forEach.call(form.querySelectorAll("[data-err-for]"), function (p) {
        p.textContent = "";
      });
      Array.prototype.forEach.call(form.querySelectorAll("[aria-invalid]"), function (el) {
        el.removeAttribute("aria-invalid");
      });
    }

    function fail(code, text) {
      var name = FIELD[code];
      var input = name && form.elements[name];
      var slot = name && form.querySelector('[data-err-for="' + name + '"]');
      if (input && slot) {
        slot.textContent = text;
        input.setAttribute("aria-invalid", "true");
        input.focus();
        msg.textContent = "";
        msg.className = "form-msg";
      } else {
        msg.textContent = text;
        msg.className = "form-msg error";
      }
    }

    function done(data) {
      if (oauth) oauth.clearDraft();
      var box = document.createElement("div");
      box.className = "done";
      box.setAttribute("tabindex", "-1");
      var h = document.createElement("h3");
      h.textContent = form.getAttribute("data-done");
      var p = document.createElement("p");
      p.textContent = data.message || "";
      box.appendChild(h);
      box.appendChild(p);
      if (data.reference) {
        var ref = document.createElement("p");
        ref.className = "small";
        ref.textContent = msg.getAttribute("data-ref") + " : " + data.reference;
        box.appendChild(ref);
      }
      form.parentNode.replaceChild(box, form);
      box.focus();
    }

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      clearErrors();
      var data = {};
      Array.prototype.forEach.call(form.elements, function (el) {
        if (!el.name) return;
        data[el.name] = el.type === "checkbox" ? el.checked : el.value;
      });
      button.disabled = true;
      button.textContent = button.getAttribute("data-sending");
      fetch(form.getAttribute("action"), {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: JSON.stringify(data),
        credentials: "same-origin"
      }).then(function (res) {
        return res.json().catch(function () { return {}; });
      }).then(function (reply) {
        if (reply.ok) return done(reply);
        fail(reply.error, reply.message || msg.getAttribute("data-failed"));
      }).catch(function () {
        fail(null, msg.getAttribute("data-failed"));
      }).then(function () {
        button.disabled = false;
        button.textContent = label;
      });
    });
  }

  function setupCommunity(box) {
    fetch("/api/community", { headers: { "Accept": "application/json" } })
      .then(function (res) { return res.json(); })
      .then(function (data) {
        if (!data || !data.ok) return;
        var fmt = function (n) {
          try { return n.toLocaleString(document.documentElement.lang); } catch (e) { return String(n); }
        };
        box.querySelector("[data-members]").textContent = fmt(data.members);
        box.querySelector("[data-online]").textContent = fmt(data.online);
        Array.prototype.forEach.call(box.querySelectorAll("[data-live-count]"), function (el) {
          el.hidden = false;
        });
        box.querySelector("[data-live-wait]").hidden = true;
      })
      .catch(function () { /* the wait text stays: the button still works */ });
  }

  ready(function () {
    var form = document.getElementById("join-form");
    if (form) setupForm(form);
    var live = document.querySelector("[data-community]");
    if (live) setupCommunity(live);
  });
})();
