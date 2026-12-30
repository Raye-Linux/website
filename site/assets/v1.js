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
    languages: "languages", consent: "consent", account: "email", account_link: "email",
    github: "github", github_link: "github", github_taken: "github",
    account_unavailable: "email", discord_link: "discord" };

  var DRAFT_TTL = 30 * 60 * 1000;

  function draftKey() {
    return "raye-join-draft:" + location.pathname;
  }

  function storageGet(key) {
    try {
      var v = localStorage.getItem(key);
      if (v !== null) return v;
    } catch (e) { /* localStorage off */ }
    try {
      return sessionStorage.getItem(key);
    } catch (e) { return null; }
  }

  function storageSet(key, val) {
    try { localStorage.setItem(key, val); return; } catch (e) { /* fallback */ }
    try { sessionStorage.setItem(key, val); } catch (e) { /* nothing kept */ }
  }

  function storageDel(key) {
    try { localStorage.removeItem(key); } catch (e) { /* ignore */ }
    try { sessionStorage.removeItem(key); } catch (e) { /* ignore */ }
  }

  function saveDraft(form) {
    var keep = {};
    Array.prototype.forEach.call(form.elements, function (el) {
      if (!el.name || el.type === "hidden" || el.name === "website") return;
      if (el.type === "checkbox") {
        if (el.checked) keep[el.name] = true;
      } else if (el.value) {
        keep[el.name] = el.value;
      }
    });
    storageSet(draftKey(), JSON.stringify({ v: 1, ts: Date.now(), fields: keep }));
  }

  function restoreDraft(form) {
    var raw = storageGet(draftKey());
    if (!raw) return;
    try {
      var parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== "object") return;
      if (parsed.v === 1) {
        if (parsed.ts && Date.now() - parsed.ts > DRAFT_TTL) {
          storageDel(draftKey());
          return;
        }
        parsed = parsed.fields || {};
      }
      Object.keys(parsed).forEach(function (name) {
        var el = form.elements[name];
        if (!el || el.type === "hidden" || name === "website") return;
        if (el.type === "checkbox") {
          if (parsed[name] === true) el.checked = true;
        } else if (!el.value && typeof parsed[name] === "string") {
          el.value = parsed[name];
        }
      });
    } catch (e) { /* ignore corrupt draft */ }
  }

  function clearDraft() {
    storageDel(draftKey());
  }

  function looksLikeEmail(value) {
    return typeof value === "string" && value.length >= 5 && value.length <= 254 &&
      /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(value);
  }

  // Discord and GitHub are connected through them (/api/oauth/*), not typed
  function setupLink(form, provider, onConnected) {
    var box = form.querySelector("[data-" + provider + "-link]");
    if (!box) return;
    var status = document.getElementById(provider + "-status");
    var connect = document.getElementById(provider + "-connect");
    if (new RegExp("[?&]oauth_error=" + provider).test(location.search)) {
      status.textContent = status.getAttribute("data-failed");
    }
    connect.addEventListener("click", function () {
      saveDraft(form);
    });
    fetch("/api/oauth/status", { headers: { "Accept": "application/json" }, credentials: "same-origin" })
      .then(function (res) { return res.json(); })
      .then(function (data) {
        if (!data || !data.providers) return;
        // no sign-in on this server, or one it does not ask for: the name can be typed
        if (!data.providers[provider] || (data.require && data.require[provider] === false)) {
          box.querySelector("[data-" + provider + "-typed]").hidden = false;
          form.elements[provider].disabled = false;
        }
        if (!data.providers[provider]) {
          connect.parentNode.hidden = true;
          status.hidden = true;
          document.getElementById(provider + "-link-hint").hidden = true;
          if (onConnected) onConnected();
          return;
        }
        var linked = data.connected && data.connected[provider];
        if (linked) {
          status.textContent = status.getAttribute("data-connected").replace("{name}", linked.username);
          connect.textContent = connect.getAttribute("data-change");
          if (onConnected) onConnected();
        }
      })
      .catch(function () { /* the button still works */ });
  }

  // the Raye account: auto-detects from email and links via account.rayelinux.com
  function setupRayeAccount(form) {
    var box = form.querySelector("[data-account-link]");
    if (!box) return null;
    var emailInput = document.getElementById("email");
    var emailErr = document.getElementById("email-err");
    var checkBtn = document.getElementById("account-check");
    var status = document.getElementById("account-status");
    var prompt = document.getElementById("account-prompt");
    var promptMsg = document.getElementById("account-prompt-msg");
    var connectBtn = document.getElementById("account-connect");
    var createBtn = document.getElementById("account-create");
    var changeBtn = document.getElementById("account-change");
    var note = box.querySelector(".account-note");
    var returnPath = box.getAttribute("data-return") || location.pathname;
    var lang = box.getAttribute("data-lang") || "en";

    var signedIn = false;
    var requireAccount = true;
    var discordReady = true;
    var lastChecked = "";
    var debounceTimer = null;
    var checkSeq = 0;

    function updateLinks(rawEmail) {
      var val = (rawEmail || "").trim().toLowerCase();
      var suffix = looksLikeEmail(val) ? "&email=" + encodeURIComponent(val) : "";
      connectBtn.setAttribute("href", connectBtn.getAttribute("data-base") + suffix);
      createBtn.setAttribute("href", createBtn.getAttribute("data-base") + suffix);
    }

    function setLinked(me) {
      signedIn = true;
      if (me.email) emailInput.value = me.email;
      emailInput.readOnly = true;
      emailInput.removeAttribute("aria-invalid");
      if (emailErr) emailErr.textContent = "";
      status.className = "account-status is-linked";
      var tpl = me.email ? status.getAttribute("data-linked") : status.getAttribute("data-linked-short");
      status.textContent = tpl.replace("{name}", me.name || "").replace("{email}", me.email || "");
      prompt.setAttribute("data-state", "linked");
      promptMsg.textContent = "";
      checkBtn.hidden = true;
      connectBtn.hidden = true;
      createBtn.hidden = true;
      changeBtn.hidden = false;
    }

    function setUnlinked() {
      signedIn = false;
      emailInput.readOnly = false;
      status.className = "account-status";
      status.textContent = status.getAttribute("data-none");
      prompt.removeAttribute("data-state");
      promptMsg.textContent = prompt.getAttribute("data-unknown");
      connectBtn.className = "btn btn-quiet btn-small";
      createBtn.className = "btn btn-quiet btn-small";
      checkBtn.hidden = false;
      connectBtn.hidden = false;
      createBtn.hidden = false;
      changeBtn.hidden = true;
      updateLinks(emailInput.value);
    }

    function checkEmail(explicit) {
      if (signedIn || !requireAccount) return;
      var val = (emailInput.value || "").trim().toLowerCase();
      updateLinks(val);
      if (!looksLikeEmail(val)) {
        if (explicit && val && emailErr) {
          emailInput.focus();
        }
        return;
      }
      if (!explicit && val === lastChecked) return;
      lastChecked = val;
      var seq = ++checkSeq;
      if (emailErr) emailErr.textContent = "";
      emailInput.removeAttribute("aria-invalid");
      status.className = "account-status";
      status.textContent = status.getAttribute("data-checking");
      fetch("/api/join/account-check", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: JSON.stringify({ email: val, "return": returnPath, lang: lang })
      }).then(function (res) {
        return res.json().catch(function () { return {}; });
      }).then(function (reply) {
        if (seq !== checkSeq || signedIn) return;
        if (reply && reply.ok) {
          if (reply.signin_url) connectBtn.setAttribute("href", reply.signin_url);
          if (reply.signup_url) createBtn.setAttribute("href", reply.signup_url);
          status.className = "account-status";
          status.textContent = status.getAttribute("data-none");
          if (reply.exists === true) {
            prompt.setAttribute("data-state", "exists");
            promptMsg.textContent = prompt.getAttribute("data-exists");
            connectBtn.className = "btn btn-accent btn-small";
            connectBtn.hidden = false;
            createBtn.className = "btn btn-quiet btn-small";
            createBtn.hidden = true;
          } else if (reply.exists === false) {
            prompt.setAttribute("data-state", "missing");
            promptMsg.textContent = prompt.getAttribute("data-missing");
            createBtn.className = "btn btn-accent btn-small";
            createBtn.hidden = false;
            connectBtn.className = "btn btn-quiet btn-small";
            connectBtn.hidden = false;
          } else {
            prompt.removeAttribute("data-state");
            promptMsg.textContent = prompt.getAttribute("data-unknown");
            connectBtn.className = "btn btn-quiet btn-small";
            connectBtn.hidden = false;
            createBtn.className = "btn btn-quiet btn-small";
            createBtn.hidden = false;
          }
          return;
        }
        if (reply && reply.error === "discord_link") {
          lastChecked = "";
          status.className = "account-status is-warn";
          status.textContent = status.getAttribute("data-need-discord");
          prompt.removeAttribute("data-state");
          promptMsg.textContent = prompt.getAttribute("data-unknown");
          connectBtn.className = "btn btn-quiet btn-small";
          connectBtn.hidden = false;
          createBtn.className = "btn btn-quiet btn-small";
          createBtn.hidden = false;
          return;
        }
        if (reply && reply.error === "not_accepted") {
          status.className = "account-status is-warn";
          status.textContent = "";
          if (emailErr) emailErr.textContent = reply.message || "";
          connectBtn.hidden = true;
          createBtn.hidden = true;
          return;
        }
        if (reply && reply.error === "email") {
          lastChecked = "";
          status.className = "account-status";
          status.textContent = status.getAttribute("data-none");
          if (explicit && emailErr) emailErr.textContent = reply.message || "";
          return;
        }
        lastChecked = "";
        status.className = "account-status is-warn";
        status.textContent = (reply && reply.message) || status.getAttribute("data-failed");
        connectBtn.hidden = false;
        createBtn.hidden = false;
      }).catch(function () {
        if (seq !== checkSeq || signedIn) return;
        lastChecked = "";
        status.className = "account-status is-warn";
        status.textContent = status.getAttribute("data-failed");
        connectBtn.hidden = false;
        createBtn.hidden = false;
      });
    }

    connectBtn.addEventListener("click", function () { saveDraft(form); });
    createBtn.addEventListener("click", function () { saveDraft(form); });
    checkBtn.addEventListener("click", function () { saveDraft(form); checkEmail(true); });

    emailInput.addEventListener("input", function () {
      if (signedIn || !requireAccount) return;
      var val = (emailInput.value || "").trim().toLowerCase();
      updateLinks(val);
      if (val !== lastChecked) {
        lastChecked = "";
        prompt.removeAttribute("data-state");
        promptMsg.textContent = prompt.getAttribute("data-unknown");
        connectBtn.className = "btn btn-quiet btn-small";
        connectBtn.hidden = false;
        createBtn.className = "btn btn-quiet btn-small";
        createBtn.hidden = false;
      }
      if (debounceTimer) clearTimeout(debounceTimer);
      if (looksLikeEmail(val)) {
        debounceTimer = setTimeout(function () { checkEmail(false); }, 650);
      }
    });

    emailInput.addEventListener("blur", function () {
      if (signedIn || !requireAccount) return;
      if (debounceTimer) { clearTimeout(debounceTimer); debounceTimer = null; }
      checkEmail(false);
    });

    changeBtn.addEventListener("click", function () {
      saveDraft(form);
      changeBtn.disabled = true;
      fetch("/api/site/auth/signout", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: "{}"
      }).then(function () {
        lastChecked = "";
        setUnlinked();
        emailInput.focus();
      }).catch(function () {
        /* keep current state on network failure */
      }).then(function () {
        changeBtn.disabled = false;
      });
    });

    // the page header may have asked already (site-v2, lib/visit.ts)
    var shared = window.rayeVisit && window.rayeVisit["/api/site/me"];
    var me = shared ? shared.answer : fetch("/api/site/me", { headers: { "Accept": "application/json" }, credentials: "same-origin" })
      .then(function (res) { return res.json(); });
    if (!shared) (window.rayeVisit = window.rayeVisit || {})["/api/site/me"] = { at: Date.now(), answer: me };
    me
      .then(function (data) {
        if (!data || !data.ok) return;
        if (data.signed_in) {
          setLinked(data);
          return;
        }
        if (data.require_account === false) {
          requireAccount = false;
          checkBtn.hidden = true;
          status.hidden = true;
          prompt.hidden = true;
          if (note) note.hidden = true;
          return;
        }
        setUnlinked();
        if (discordReady && looksLikeEmail((emailInput.value || "").trim())) {
          checkEmail(false);
        }
      })
      .catch(function () { /* buttons remain clickable */ });

    return {
      onDiscordConnected: function () {
        discordReady = true;
        if (!signedIn && requireAccount && looksLikeEmail((emailInput.value || "").trim())) {
          lastChecked = "";
          checkEmail(false);
        }
      }
    };
  }

  function setupForm(form) {
    var button = form.querySelector("button[type=submit]");
    var msg = document.getElementById("join-msg");
    var label = button.textContent;
    var draftTimer = null;

    restoreDraft(form);
    form.addEventListener("input", function () {
      if (draftTimer) clearTimeout(draftTimer);
      draftTimer = setTimeout(function () { saveDraft(form); }, 250);
    });
    form.addEventListener("change", function () {
      saveDraft(form);
    });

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
        // a hidden name field: the button is what has to be used
        (input.offsetParent ? input : document.getElementById(name + "-connect") || input).focus();
        msg.textContent = "";
        msg.className = "form-msg";
      } else {
        msg.textContent = text;
        msg.className = "form-msg error";
      }
    }

    function done(data) {
      clearDraft();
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

  function teamCard(member) {
    var card = document.createElement("li");
    card.className = "card team-member";
    var avatar = document.createElement("span");
    avatar.className = "team-avatar";
    avatar.setAttribute("aria-hidden", "true");
    avatar.textContent = Array.from(member.name)[0].toLocaleUpperCase();
    if (/^\/api\/team\/avatar\/[0-9]+\.png$/.test(member.avatar)) {
      var picture = document.createElement("img");
      picture.alt = "";
      picture.loading = "lazy";
      picture.width = picture.height = 48;
      picture.addEventListener("error", function () { picture.remove(); });
      picture.src = member.avatar;
      avatar.appendChild(picture);
    }
    var name = document.createElement("span");
    name.textContent = member.name;
    if (Array.isArray(member.role_names) && member.role_names.length) {
      var roles = document.createElement("small");
      roles.className = "team-role-names";
      roles.textContent = member.role_names.join(" · ");
      name.appendChild(roles);
    }
    card.append(avatar, name);
    return card;
  }

  function setupTeam(box) {
    var status = box.querySelector("[data-team-status]");
    fetch("/api/team/public", { cache: "no-cache", headers: { "Accept": "application/json" } })
      .then(function (res) {
        if (!res.ok) throw new Error("Team list unavailable");
        return res.json();
      })
      .then(function (data) {
        var shown = false;
        box.querySelectorAll("[data-team-group]").forEach(function (section) {
          var group = data.groups.find(function (item) {
            return item.key === section.getAttribute("data-team-group");
          });
          if (!group || !group.members.length) return;
          var list = section.querySelector("ul");
          group.members.forEach(function (member) { list.appendChild(teamCard(member)); });
          section.hidden = false;
          shown = true;
        });
        status.textContent = shown ? "" : status.getAttribute("data-empty");
        status.hidden = shown;
      })
      .catch(function () {
        status.textContent = status.getAttribute("data-unavailable");
      });
  }

  ready(function () {
    var form = document.getElementById("join-form");
    if (form) {
      setupForm(form);
      var account = setupRayeAccount(form);
      setupLink(form, "discord", account ? account.onDiscordConnected : null);
      setupLink(form, "github");
    }
    var live = document.querySelector("[data-community]");
    if (live) setupCommunity(live);
    var team = document.querySelector("[data-team]");
    if (team) setupTeam(team);
  });
})();
