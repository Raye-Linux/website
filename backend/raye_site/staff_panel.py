"""The files of the staff panel page. They hold no data and no secret:
the token is typed by the person and kept in the tab (sessionStorage) only.
Everything the script writes in the page goes through textContent."""

HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow, noarchive">
<title>Raye Team panel</title>
<link rel="stylesheet" href="/api/staff/panel.css">
<link rel="icon" href="/api/staff/panel.svg" type="image/svg+xml">
</head><body>
<header class="top"><div class="wrap bar">
<h1>Raye Team panel</h1>
<p id="who"></p>
<button id="notify" class="plain" type="button" hidden>Enable desktop notifications</button>
<button id="signout" class="plain" type="button" hidden>Sign out</button>
</div></header>
<main class="wrap">
<section id="login">
<h2>Sign in</h2>
<p>This panel is for members of the Raye Team.</p>
<p><a class="button" href="/api/staff/auth/start">Sign in with your Raye account</a></p>
<p id="login-error" class="error" role="alert"></p>
<details><summary>Backup sign-in for the owner</summary>
<form id="login-form" autocomplete="off">
<label><span>Admin token</span><input id="token" type="password" required></label>
<label><span>Your name</span><input id="name" minlength="3" maxlength="40"></label>
<button type="submit">Sign in</button>
</form></details>
</section>
<section id="app" hidden>
<nav id="tabs" aria-label="Sections"></nav>
<div id="bar" role="search" aria-label="Filters" hidden><input id="q" type="search" placeholder="Search" aria-label="Search" maxlength="80" autocomplete="off"><div id="filters"></div><button id="clear" class="plain" type="button">Clear</button></div>
<button id="back" class="plain" type="button">Back to the list</button>
<div id="cols" class="cols">
<div id="side"><datalist id="specialties"><option value="designer"><option value="animator"><option value="writer"><option value="events"><option value="support"></datalist><div id="tools"></div><input id="find" type="search" placeholder="Search a name, a role…" aria-label="Search the list" autocomplete="off"><ul id="list" class="list"></ul><p id="empty" class="muted" hidden></p><nav id="pager" aria-label="Pages"></nav></div>
<div id="detail" aria-live="polite"></div>
</div>
</section>
</main>
<script src="/api/staff/panel.js"></script>
</body></html>
"""

CSS = """
:root{color-scheme:light dark;--bg:#f5f5f3;--panel:#fff;--line:#d8d8d3;--fg:#1c1c1a;--mute:#62625b;
--acc:#1f5bb8;--accfg:#fff;--sel:#e7edf8;--bad:#b02a1f;--good:#1d6a33}
@media(prefers-color-scheme:dark){:root{--bg:#141513;--panel:#1c1d1b;--line:#363832;--fg:#e8e8e3;--mute:#a2a39b;
--acc:#7ea6ea;--accfg:#0f1520;--sel:#25304a;--bad:#ff9a8d;--good:#8ccf9b}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
.wrap{max-width:1120px;margin:0 auto;padding:0 20px}
.top{background:var(--panel);border-bottom:1px solid var(--line)}
.bar{display:flex;flex-wrap:wrap;align-items:center;gap:8px 16px;min-height:52px}
h1{font-size:1rem;font-weight:600;margin:0}
h2{font-size:1.15rem;margin:0 0 4px}
h3{font-size:.95rem;margin:22px 0 8px}
#who{margin:0 0 0 auto;color:var(--mute)}
a{color:var(--acc)}
.muted,.meta{color:var(--mute)}
.meta{margin:0}
.error{color:var(--bad);margin:8px 0 0}
.error:empty{display:none}
.done{color:var(--good);margin:0 0 12px}
#login{max-width:420px;margin:56px auto}
details summary{cursor:pointer;color:var(--mute);margin-top:28px}
details form{margin-top:12px}
label{display:block;margin:0 0 12px}
label span{display:block;font-size:.85rem;color:var(--mute);margin-bottom:3px}
label.check{display:flex;gap:8px;align-items:flex-start}
label.check span{display:inline;margin:0}
label input[type=checkbox]{width:auto;margin:3px 0 0}
details.rules{margin-top:14px}
details.rules summary{cursor:pointer;color:var(--mute)}
details.rules p{margin:6px 0}
input,textarea,select{width:100%;font:inherit;color:var(--fg);background:var(--panel);border:1px solid var(--line);border-radius:4px;padding:7px 9px}
textarea{min-height:84px;resize:vertical}
button,a.button{display:inline-block;font:inherit;cursor:pointer;text-decoration:none;border-radius:4px;padding:6px 14px;
border:1px solid var(--acc);background:var(--acc);color:var(--accfg)}
button.plain{background:var(--panel);color:var(--fg);border-color:var(--line)}
button.danger{background:var(--bad);border-color:var(--bad);color:#fff}
button:disabled{opacity:.6;cursor:default}
:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
#tabs{display:flex;overflow-x:auto;scrollbar-width:thin;gap:28px;border-bottom:1px solid var(--line);margin:18px 0 20px}
#tabs button{flex:none;white-space:nowrap;background:none;border:0;border-bottom:2px solid transparent;border-radius:0;color:var(--mute);padding:8px 0}
#tabs button[aria-current=page]{color:var(--fg);border-bottom-color:var(--acc);font-weight:600}
#bar{display:flex;align-items:center;gap:6px;margin:0 0 16px;overflow-x:auto;scrollbar-width:thin;padding:3px;margin:0 -3px 13px}
#back{display:none}
#bar[hidden]{display:none}
#filters{display:contents}
#bar select{flex:0 1 auto;width:auto;min-width:88px;field-sizing:content;padding:6px 0 6px 2px;font-size:13px}
#bar input{flex:1 1 70px;width:70px;min-width:70px}
#bar button{flex:none;padding:6px 10px}
.cols{display:grid;grid-template-columns:320px minmax(0,1fr);gap:24px;align-items:start}
.cols.single{grid-template-columns:minmax(0,1fr)}
#side,#detail{min-width:0}
.list button,.meta{overflow-wrap:anywhere}
.cols.single #side{display:none}
#tools{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px}
#tools:empty{display:none}
#tools button[aria-pressed=true]{background:var(--sel);border-color:var(--acc)}
#find[hidden]{display:none}
#find{display:block;width:100%;margin:0 0 8px;padding:8px 10px;font:inherit;color:inherit;background:var(--panel);border:1px solid var(--line);border-radius:4px}
#pager{display:flex;align-items:center;gap:8px;margin-top:8px;flex-wrap:wrap}
.list{list-style:none;margin:0;padding:0;background:var(--panel);border:1px solid var(--line);border-radius:4px}
.list:empty{display:none}
.list li+li{border-top:1px solid var(--line)}
.list button{display:block;width:100%;text-align:left;background:none;border:0;border-radius:0;color:var(--fg);padding:9px 12px}
.list button small{display:block;color:var(--mute);font-size:.85rem}
.list button[aria-current=true]{background:var(--sel)}
.box{background:var(--panel);border:1px solid var(--line);border-radius:4px;padding:16px 18px;margin-bottom:16px}
.box>h3:first-child{margin-top:0}
dl{display:grid;grid-template-columns:max-content 1fr;gap:6px 16px;margin:14px 0 0}
dt{color:var(--mute)}
dd{margin:0;white-space:pre-wrap;overflow-wrap:anywhere}
.text{margin:0;white-space:pre-wrap;overflow-wrap:anywhere}
.row{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}
.notice{margin-top:14px;padding:10px 14px;background:var(--sel);border-left:3px solid var(--acc)}
.notice p{margin:0}
.bad{color:var(--bad)}
.ask{max-width:520px;margin-top:16px;padding-top:14px;border-top:1px solid var(--line)}
.ask:empty{display:none}
.ask h3{margin-top:0}
ol{margin:0;padding-left:22px}
li p{margin:0}
table{width:100%;border-collapse:collapse;background:var(--panel);border:1px solid var(--line)}
th,td{text-align:left;vertical-align:top;padding:7px 10px;border-bottom:1px solid var(--line)}
th{font-size:.85rem;font-weight:600;color:var(--mute)}
@media(max-width:760px){
.wrap{padding:0 14px}
.bar{padding-top:8px;padding-bottom:8px}
#who{margin:0;flex:1 1 100%;order:3}
h1{flex:1}
#notify{order:4}
#tabs{gap:22px;margin:10px 0 16px}
#bar{padding:3px 3px 8px;margin:0 -3px 10px}
#bar input,#bar select{flex:0 0 calc((100% - 16px)/2.5);width:auto;min-width:0;field-sizing:fixed;font-size:16px}
.reading #side,.reading #bar{display:none}
.reading #back{display:inline-block;margin-bottom:12px}
.cols{grid-template-columns:minmax(0,1fr)}
.box{padding:14px;overflow-x:auto}
#detail{overflow-x:auto;scroll-margin-top:12px}
dl{grid-template-columns:minmax(0,1fr);gap:2px}
dd{margin-bottom:8px}
input,textarea,select{font-size:16px}
}
@media(forced-colors:active){button{border:1px solid ButtonText}}
"""

SW = """self.addEventListener('push', function (event) {
  event.waitUntil(self.registration.showNotification('Raye Team', {
    body: 'Something is waiting for a human in the panel.', tag: 'raye-team-human', icon: '/api/staff/panel.svg' }));
});
self.addEventListener('notificationclick', function (event) {
  event.notification.close();
  event.waitUntil(clients.openWindow('/api/staff/panel'));
});
"""

JS = r"""
(function () {
  'use strict';
  var KEY = 'raye-staff';
  var SECTIONS = [['applications', 'Applications'], ['team', 'Team'], ['tasks', 'Tasks'], ['proposals', 'Proposed tasks'], ['sanctions', 'Sanctions'], ['reviews', 'Reviews'], ['email', 'Email'], ['log', 'Log']];
  var STATES = [['new', 'New'], ['in_review', 'In review'], ['accepted', 'Accepted'], ['declined', 'Declined'], ['blocked', 'Blocked']];
  var ROLES = ['beta', 'public-beta', 'beta-dev', 'translator', 'developer', 'other', 'moderator', 'admin', 'team'];
  var OWNER_ROLES = ['moderator', 'admin', 'team'];
  var PROBATION_ROLES = ['moderator'];
  var LEVELS = { '-1': 'Revoked', 0: 'Level 0', 1: 'Level 1', 2: 'Level 2', 3: 'Level 3' };
  var NO_CONTACT = 'Cannot accept: this person has no Discord linked and no Raye Community account, so the team cannot reach them in chat. Ask them to connect Discord or sign in to community.rayelinux.com with their Raye account, then accept again.';
  var ERRORS = {
    no_contact: NO_CONTACT,
    owner_only: 'Only the owner can do this.', cannot: 'Not possible right now.', role_full: 'Admin is full: nobody new can get it.',
    bad_request: 'One of the values is not valid.', note: 'The note is empty or too long.',
    forbidden: 'You cannot do this.', send_failed: 'The email could not be sent. Try again later.',
    not_found: 'Not found.', denied: 'Your session ended. Sign in again.', limited: 'Too many tries. Wait ten minutes.'
  };
  var emailLevel = null, replies = false, creds = null, owner = false, counts = {}, section = 'applications', state = 'new', current = null;
  var $ = function (id) { return document.getElementById(id); };

  function el(tag, text, cls) {
    var e = document.createElement(tag);
    if (text != null) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  }
  function button(text, cls, onClick) {
    var b = el('button', text, cls); b.type = 'button';
    if (onClick) b.addEventListener('click', onClick);
    return b;
  }
  function input(type, value, attrs) {
    var i = el(type === 'textarea' ? 'textarea' : 'input');
    if (type !== 'textarea') i.type = type;
    if (value != null) i.value = value;
    Object.keys(attrs || {}).forEach(function (k) { i.setAttribute(k, attrs[k]); });
    return i;
  }
  function choice(options, value) {
    var s = el('select');
    options.forEach(function (o) {
      var pair = typeof o === 'string' ? [o, o] : o, opt = el('option', pair[1]);
      opt.value = pair[0]; if (pair[0] === value) opt.selected = true; s.appendChild(opt);
    });
    return s;
  }
  function when(ts) { return ts ? new Date(ts * 1000).toISOString().replace('T', ' ').slice(0, 16) + ' UTC' : ''; }
  // a person without Discord is keyed by a placeholder: show a readable name
  function nameOf(x) {
    return x.discord_linked === false ? 'No Discord #' + String(x.discord).slice(-4) : x.discord;
  }
  function reach(x) {
    var d = x.discord_linked ? 'Discord \u2713' : 'Discord: not linked';
    var c = x.community ? 'Raye Community \u2713' : (x.community_known === false ? 'Raye Community: unknown' : 'Raye Community: no account');
    return d + ' \u00b7 ' + c;
  }
  function facts(pairs) {
    var dl = el('dl');
    pairs.forEach(function (p) { if (!p[1]) return; dl.appendChild(el('dt', p[0])); dl.appendChild(el('dd', p[1])); });
    return dl;
  }
  function probationNote(m, role) {
    return 'Added as ' + role + ', in probation: the Discord ' + role + ' role is given when you end the probation.';
  }
  // The one exception to the return penalty: a note starting exactly with
  // BUG:. The box makes the server write it, so nobody has to type it right.
  var BUG_LABEL = 'Removed because of a bug: no return penalty / Retrait dû à un bug : aucune pénalité de retour';
  function bugFields() {
    return [{ name: 'note', label: 'Note (kept in the history) / Note (gardée dans l’historique)', input: input('text', '', { maxlength: '200' }) },
            { name: 'bug', label: BUG_LABEL, input: input('checkbox', null, {}) }];
  }
  function days(n) { return n === 1 ? '1 day' : n + ' days'; }
  function unselect() {
    current = null;
    Array.prototype.forEach.call($('list').querySelectorAll('button'), function (x) { x.removeAttribute('aria-current'); });
  }

  function api(method, path, body) {
    var opt = { method: method, headers: { 'Authorization': 'Bearer ' + creds.token }, cache: 'no-store' };
    if (creds.name) opt.headers['X-Staff-Name'] = creds.name;
    if (creds.account) opt.headers['X-Raye-Account'] = creds.account;
    if (body) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body); }
    return fetch('/api/staff/' + path, opt).then(function (r) {
      return r.json().catch(function () { return { ok: false, error: 'bad_response' }; })
        .then(function (j) { j.status = r.status; return j; });
    }, function () { return { ok: false, error: 'offline' }; });
  }

  // A small form shown in the page, in place of a browser prompt or confirm.
  // opts: title, text, fields [{name, label, input}], ok, danger, path, body(values), done(reply), errors
  function ask(box, opts) {
    box.textContent = '';
    var f = el('form'), err = el('p', null, 'error'), fields = opts.fields || [];
    err.setAttribute('role', 'alert');
    if (opts.title) f.appendChild(el('h3', opts.title));
    if (opts.text) f.appendChild(el('p', opts.text));
    fields.forEach(function (x) {
      var l = el('label', null, x.input.type === 'checkbox' ? 'check' : null);
      if (x.input.type === 'checkbox') { l.appendChild(x.input); l.appendChild(el('span', x.label)); }
      else { l.appendChild(el('span', x.label)); l.appendChild(x.input); }
      f.appendChild(l);
    });
    var ok = el('button', opts.ok, opts.danger ? 'danger' : null); ok.type = 'submit';
    var row = el('div', null, 'row');
    row.appendChild(ok);
    row.appendChild(button('Cancel', 'plain', function () { box.textContent = ''; if (opts.cancel) opts.cancel(); }));
    f.appendChild(row); f.appendChild(err);
    f.addEventListener('submit', function (e) {
      e.preventDefault();
      var values = {};
      fields.forEach(function (x) { values[x.name] = x.input.type === 'checkbox' ? x.input.checked : x.input.value.trim(); });
      ok.disabled = true; err.textContent = '';
      api('POST', opts.path, opts.body ? opts.body(values) : {}).then(function (j) {
        ok.disabled = false;
        if (!j.ok) {
          err.textContent = (opts.errors || {})[j.error] || ERRORS[j.error] || 'That did not work. Try again.';
          return;
        }
        box.textContent = '';
        opts.done(j);
      });
    });
    box.appendChild(f);
    (f.querySelector('input, select, textarea') || ok).focus();
  }

  // ---- sign in and out

  function signOut() {
    if (creds && creds.token && creds.token.indexOf('rss_') === 0) {
      fetch('/api/staff/auth/signout', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token: creds.token }) });
    }
    sessionStorage.removeItem(KEY); creds = null;
    $('app').hidden = true; $('login').hidden = false; $('signout').hidden = true; $('who').textContent = '';
  }

  function setupNotify() {
    var b = $('notify');
    if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) return;
    b.hidden = false;
    b.onclick = function () {
      Notification.requestPermission().then(function (p) {
        if (p !== 'granted') { b.textContent = 'Notifications are blocked in this browser'; return null; }
        return api('GET', 'push/key').then(function (k) {
          var raw = atob(k.key.replace(/-/g, '+').replace(/_/g, '/')), key = new Uint8Array(raw.length);
          for (var i = 0; i < raw.length; i++) key[i] = raw.charCodeAt(i);
          return navigator.serviceWorker.register('/api/staff/sw.js').then(function () {
            return navigator.serviceWorker.ready;
          }).then(function (reg) {
            return reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
          });
        }).then(function (sub) { return api('POST', 'push/subscribe', { endpoint: sub.endpoint }); })
          .then(function (j) { b.textContent = j.ok ? 'Desktop notifications are on' : 'Could not turn them on'; b.disabled = !!j.ok; });
      });
    };
  }

  function signIn(c) {
    creds = c;
    return api('GET', 'me').then(function (j) {
      if (!j.ok) {
        creds = null;
        if (c.token && c.token.indexOf('rss_') === 0) { sessionStorage.removeItem(KEY); return; }
        var m = { denied: 'Wrong token.', limited: ERRORS.limited,
                  name: 'Give a name of 3 to 40 letters or digits.', staff_off: 'The panel is switched off.' };
        $('login-error').textContent = m[j.error] || 'Cannot sign in.';
        return;
      }
      sessionStorage.setItem(KEY, JSON.stringify(c));
      $('login-error').textContent = '';
      $('login').hidden = true; $('app').hidden = false; $('signout').hidden = false;
      setupNotify();
      owner = !!j.owner; counts = j.counts || {}; emailLevel = j.email || null; replies = !!j.replies;
      $('who').textContent = j.staff + (owner ? ' (owner)' : '');
      var at = fromAddress(location.hash) || fromAddress(sessionStorage.getItem(KEY + '-at'));
      sessionStorage.removeItem(KEY + '-at');
      if (at && (at.section !== 'email' || emailLevel)) {
        section = at.section; history.replaceState(null, '', location.pathname);
        params = at.params; history.replaceState(null, '', address());
        go(at.section, at.params);
      } else go(section);
    });
  }

  // ---- lists filtered, counted and cut in pages by the server
  // The choices are kept in the address: #sanctions?kind=warn&page=2

  var params = new URLSearchParams(), asked = 0, typing = null;
  function address() { var q = params.toString(); return location.pathname + '#' + section + (q ? '?' + q : ''); }
  function narrow(name, value, replace) {
    if (value) params.set(name, value); else params.delete(name);
    if (name !== 'page') params.delete('page');
    history[replace ? 'replaceState' : 'pushState'](null, '', address());
    LISTS[section]();
  }
  // an answer that arrives after a newer question is dropped
  function getList(path, then) {
    var mine = ++asked, q = params.toString();
    api('GET', path + (q ? '?' + q : '')).then(function (j) { if (mine === asked) then(j); });
  }
  function select(name, label, options, value, usual) {
    var s = choice(options, value);
    s.name = name; s.setAttribute('aria-label', label);
    s.addEventListener('change', function () { narrow(name, s.value === usual ? '' : s.value); });
    return s;
  }
  function drawBar(list) {
    var box = $('filters'), had = document.activeElement && document.activeElement.name;
    box.textContent = '';
    list.filters.forEach(function (f) {
      box.appendChild(select(f.name, f.label, f.choices.map(function (c) {
        return [c[0], c[1] + ' (' + c[2] + ')'];
      }), f.value, f['default']));
    });
    box.appendChild(select('sort', 'Sort', list.sorts, list.sort, list.sorts[0][0]));
    if (had && box.querySelector('[name="' + had + '"]')) box.querySelector('[name="' + had + '"]').focus();
    $('clear').disabled = !params.toString();
  }
  function showList(j, items, failText, emptyText, label, key, pick) {
    var ul = $('list'), e = $('empty'), pager = $('pager');
    ul.textContent = ''; pager.textContent = '';
    if (!j.ok) { e.hidden = false; e.textContent = failText; return; }
    var list = j.list;
    drawBar(list);
    listState = { label: label, key: key, pick: pick };
    items.forEach(row);
    e.hidden = items.length > 0; e.textContent = params.toString() ? 'Nothing matches these filters.' : emptyText;
    if (!list.total) return;
    pager.appendChild(el('span', list.first + '-' + list.last + ' of ' + list.total, 'meta'));
    if (list.pages > 1) {
      pager.appendChild(button('Previous', 'plain', function () { narrow('page', String(list.page - 1)); })).disabled = list.page <= 1;
      pager.appendChild(button('Next', 'plain', function () { narrow('page', String(list.page + 1)); })).disabled = list.page >= list.pages;
    }
  }
  function fromAddress(hash) {
    var m = /^#([a-z]+)(?:\?(.*))?$/.exec(hash || '');
    if (!m || !SECTIONS.some(function (s) { return s[0] === m[1]; })) return null;
    return { section: m[1], params: new URLSearchParams(m[2] || '') };
  }

  // ---- on a phone the details take the place of the list (the class does nothing on a wide screen)

  var phone = window.matchMedia('(max-width:760px)'), listAt = 0;
  function reading(on) { $('app').classList.toggle('reading', on); }
  function isReading() { return $('app').classList.contains('reading'); }
  function openDetail() {
    if (!phone.matches || isReading()) return;
    listAt = window.scrollY;
    history.pushState({ detail: true }, '', location.href);
    reading(true);
    window.scrollTo(0, 0);
  }
  function backToList() {
    reading(false);
    window.scrollTo(0, listAt);
    var at = $('list').querySelector('[aria-current]');
    if (at) { at.focus({ preventScroll: true }); at.scrollIntoView({ block: 'nearest' }); }
  }
  function closeDetail() { if (history.state && history.state.detail) history.back(); else backToList(); }

  // ---- sections

  // from: the section and filters read in the address; without it, a fresh section
  function go(name, from) {
    section = name; current = null; asked++; reading(false); listState = null;
    params = from || new URLSearchParams();
    if (!from) history.pushState(null, '', address());
    $('bar').hidden = !LISTS[section];
    $('filters').textContent = ''; $('pager').textContent = '';
    $('find').hidden = !!LISTS[section];
    $('q').value = params.get('q') || '';
    var nav = $('tabs'); nav.textContent = '';
    SECTIONS.filter(function (s) { return s[0] !== 'email' || emailLevel; }).forEach(function (s) {
      var b = button(s[1], null, function () { go(s[0]); });
      if (s[0] === section) b.setAttribute('aria-current', 'page');
      nav.appendChild(b);
    });
    var here = nav.querySelector('[aria-current]');
    if (here) nav.scrollLeft = here.offsetLeft - nav.offsetLeft - 24;
    $('cols').className = section === 'log' ? 'cols single' : 'cols';
    $('tools').textContent = ''; $('list').textContent = ''; $('empty').hidden = true;
    if (section === 'applications') { drawStates(); loadApps(); blank('Pick an application.'); }
    if (section === 'team') { loadTeam(); blank('Pick a member, or add one.'); }
    if (section === 'tasks') { loadTasks(); blank('Pick a task, or create one.'); }
    if (section === 'proposals') { loadProposals(); blank('Pick a proposed task.'); }
    if (section === 'sanctions') { loadSanctions(); blank('Pick a sanction.'); }
    if (section === 'reviews') { loadReviews(); blank('Pick a review.'); }
    if (section === 'email') { loadEmail(); }
    if (section === 'log') loadLog();
  }

  function blank(text) { var d = $('detail'); d.textContent = ''; d.appendChild(el('p', text, 'muted')); }

  // the list on the left: searched, sorted by score (highest first), 20 a page
  var PAGE = 20, listState = null;
  function fill(items, failText, emptyText, label, key, pick, score) {
    listState = { items: items, failText: failText, emptyText: emptyText, label: label, key: key,
                  pick: pick, score: score, page: 0 };
    $('find').value = '';
    draw();
  }
  function draw() {
    var st = listState, ul = $('list'), e = $('empty'), pager = $('pager');
    ul.textContent = ''; pager.textContent = '';
    if (!st) return;
    if (!st.items) { e.hidden = false; e.textContent = st.failText; return; }
    var q = $('find').value.trim().toLowerCase();
    var shown = st.items.filter(function (it) { return !q || st.label(it).join(' ').toLowerCase().indexOf(q) >= 0; });
    if (st.score) shown = shown.slice().sort(function (x, y) { return (st.score(y) || 0) - (st.score(x) || 0); });
    e.hidden = shown.length > 0; e.textContent = q ? 'Nobody matches "' + q + '".' : st.emptyText;
    var pages = Math.max(1, Math.ceil(shown.length / PAGE));
    if (st.page >= pages) st.page = pages - 1;
    shown.slice(st.page * PAGE, st.page * PAGE + PAGE).forEach(function (it) { row(it); });
    if (pages > 1) {
      pager.appendChild(button('Previous', 'plain', function () { st.page--; draw(); })).disabled = st.page === 0;
      pager.appendChild(el('span', 'Page ' + (st.page + 1) + ' of ' + pages + ' (' + shown.length + ')', 'meta'));
      pager.appendChild(button('Next', 'plain', function () { st.page++; draw(); })).disabled = st.page >= pages - 1;
    }
  }
  function row(it) {
    var st = listState, ul = $('list'), label = st.label, key = st.key, pick = st.pick;
    {
      var t = label(it), b = button(t[0]);
      b.appendChild(el('small', t[1]));
      if (key(it) === current) b.setAttribute('aria-current', 'true');
      b.addEventListener('click', function () {
        unselect(); current = key(it);
        b.setAttribute('aria-current', 'true');
        openDetail();
        if (phone.matches) blank('Loading.');
        pick(it);
      });
      var li = el('li'); li.appendChild(b); ul.appendChild(li);
    }
  }

  // ---- applications

  function drawStates() {
    var tools = $('tools'); tools.textContent = '';
    STATES.forEach(function (s) {
      var b = button(s[1] + ' (' + (counts[s[0]] || 0) + ')', 'plain', function () {
        state = s[0]; current = null; drawStates(); loadApps(); blank('Pick an application.');
      });
      b.setAttribute('aria-pressed', String(s[0] === state));
      tools.appendChild(b);
    });
  }

  function refreshCounts() {
    api('GET', 'me').then(function (j) { if (j.ok) { counts = j.counts; if (section === 'applications') drawStates(); } });
  }

  function loadApps() {
    api('GET', 'applications?state=' + state).then(function (j) {
      if (section !== 'applications') return;
      fill(j.ok ? j.applications : null, 'Cannot load the applications.', 'No application here.',
        function (a) { return [(a.flag && a.state !== 'blocked' ? '\u26a0 ' : '') + nameOf(a),
          a.role + (a.start_score == null ? '' : ', score ' + a.start_score) + ', ' + when(a.created_at)
          + (a.discord_linked || a.community ? '' : ', no way to reach')
          + (a.flag ? ' \u2014 ' + (a.state === 'blocked' ? '' : 'flagged: ') + a.flag : '')]; },
        function (a) { return a.ref; }, function (a) { openApp(a.ref); },
        function (a) { return a.start_score; });
    });
  }

  function openApp(ref, msg) {
    api('GET', 'applications/' + ref).then(function (j) {
      if (j.ok) showApp(j.application, msg); else blank('Cannot open this application.');
    });
  }

  // verification: what the applicant agreed to be checked, with the source of every signal
  function drawVerification(box, a) {
    box.textContent = '';
    box.appendChild(el('h3', 'Verification'));
    box.appendChild(el('p', 'Only what the applicant gave, their history inside Raye, and abuse signals. Never a search of their name. ' +
      'It never declines anyone: a doubt means a person reads it.', 'meta'));
    api('GET', 'applications/' + a.ref + '/verification').then(function (j) {
      if (!j.ok) { box.appendChild(el('p', 'Cannot load the verification.', 'error')); return; }
      var v = j.verification;
      box.appendChild(el('p', (v.summary.verdict === 'clear' ? 'Clear: nothing needs a human beyond the usual read.' : 'A person should read this one.') +
        (v.summary.needs_proof ? ' Ownership of a link is not confirmed.' : ''), v.summary.verdict === 'clear' ? 'done' : 'error'));
      if (!v.checks.length) box.appendChild(el('p', 'Not run yet.', 'muted'));
      v.checks.forEach(function (c) {
        var mark = c.level === 'ok' ? 'OK' : c.level === 'warn' ? 'WARNING' : 'Note';
        box.appendChild(el('p', mark + ': ' + c.text + ' (' + c.source + ')', c.level === 'warn' ? 'error' : 'text'));
      });
      if (v.challenge) box.appendChild(el('p', 'Ownership code: ' + v.challenge.state + ', expires ' + when(v.challenge.expires_at), 'meta'));
      var row = el('div', null, 'row'), area = el('div', null, 'ask');
      function act(label, path, text) {
        row.appendChild(button(label, 'plain', function () {
          ask(area, { text: text, ok: label, path: 'applications/' + a.ref + '/' + path, done: function () { drawVerification(box, a); } });
        }));
      }
      act('Run the checks', 'verify', 'Fetch the links and the public GitHub profile the applicant gave and store the result?');
      if (a.email) act('Ask for proof of ownership', 'challenge', 'Email the applicant a one-time code and a few questions, from no-reply? The code expires in 7 days.');
      if (v.challenge && v.challenge.state === 'pending') act('Check the code now', 'challenge-check', 'Look for the code where the applicant was asked to put it?');
      box.appendChild(row); box.appendChild(area);
    });
  }

  function showApp(a, msg) {
    var d = $('detail'); d.textContent = '';
    var box = el('div', null, 'box'), area = el('div', null, 'ask');
    if (msg) box.appendChild(el('p', msg, 'done'));
    box.appendChild(el('h2', nameOf(a)));
    box.appendChild(el('p', a.role + ' application, ' + a.state.replace('_', ' '), 'meta'));
    if (a.state === 'blocked') box.appendChild(el('p', 'Blocked by the automated moderation: ' + (a.moderation_reason || '')
      + '. It was never in New nor posted to Discord; the person was only told it could not be accepted.', 'error'));
    else if (a.flag) box.appendChild(el('p', '\u26a0 Flagged by the automated moderation: ' + a.flag + '. Read it with care.', 'error'));
    var rayeOsText = 'No Raye Linux PC synced';
    if (a.raye_os && a.raye_os.devices > 0) {
      rayeOsText = a.raye_os.devices + ' PC' + (a.raye_os.devices > 1 ? 's' : '') +
        (a.raye_os.version ? ', v' + a.raye_os.version : '');
    }
    box.appendChild(facts([
      ['Reference', a.ref], ['Language', a.lang],
      ['Email', a.email || (a.account ? 'Raye account' : '')],
      ['Raye account', a.account ? 'Linked (verified)' : 'Not linked'],
      ['Raye Linux', a.account ? rayeOsText : ''],
      ['Contact', reach(a)], ['Discord ID', a.discord_id ? a.discord_id + ' (linked)' : ''],
      ['Raye Community profile', a.community_url || ''],
      ['Automated check', a.moderation ? a.moderation + (a.moderation_reason ? ': ' + a.moderation_reason : '') : 'not run'],
      ['Languages', a.languages], ['Skills', a.skills], ['Links', a.links], ['GitHub', a.github || ''], ['Raye Community', a.community || ''],
      ['Start score', a.start_score == null ? 'Not worked out yet' : String(a.start_score)],
      ['Score reasons', (a.start_reasons || []).join('\n')], ['Sent', when(a.created_at)],
      ['Decided', a.decided_at ? when(a.decided_at) + ' by ' + (a.decided_by || '') : ''],
      ['Decision note', a.decision_note || ''], ['Discord role given', a.role_given_at ? when(a.role_given_at) : '']]));
    box.appendChild(el('h3', 'Why they want to join'));
    box.appendChild(el('p', a.why, 'text'));

    var row = el('div', null, 'row');
    function move(action) {
      api('POST', 'applications/' + a.ref + '/state', { action: action, note: '' }).then(function (j) {
        refreshCounts(); loadApps();
        openApp(a.ref, j.ok ? null : (j.error === 'no_contact' ? NO_CONTACT : j.error === 'cannot' ? 'It cannot move that way now.' : 'That did not work.'));
      });
    }
    function decide(action, label) {
      ask(area, { title: label + ' ' + nameOf(a), ok: label, danger: action === 'declined',
        fields: [{ name: 'note', label: 'Note for the record (optional)', input: input('textarea', '', { maxlength: '1000' }) }],
        path: 'applications/' + a.ref + '/state', body: function (v) { return { action: action, note: v.note }; },
        errors: { cannot: 'It cannot move that way now.', no_contact: NO_CONTACT },
        done: function () { refreshCounts(); loadApps(); openApp(a.ref, label === 'Accept' ? 'Accepted.' : 'Declined.'); } });
    }
    if (a.state === 'new') row.appendChild(button('Start review', 'plain', function () { move('in_review'); }));
    if (a.state === 'in_review') row.appendChild(button('Back to new', 'plain', function () { move('new'); }));
    if (a.state === 'new' || a.state === 'in_review') {
      row.appendChild(button('Accept', null, function () { decide('accepted', 'Accept'); }));
      row.appendChild(button('Decline', 'plain', function () { decide('declined', 'Decline'); }));
    }
    if (a.state === 'blocked') row.appendChild(button('Restore to New', 'plain', function () { move('restore'); }));
    if (a.state === 'accepted') {
      row.appendChild(button('Open the member', 'plain', function () { go('team'); current = a.discord; openDetail(); openMember(a.discord); }));
    }
    if (row.childNodes.length) box.appendChild(row);
    box.appendChild(area);
    d.appendChild(box);

    var ver = el('div', null, 'box'); d.appendChild(ver); drawVerification(ver, a);

    var notes = el('div', null, 'box');
    notes.appendChild(el('h3', 'Internal notes'));
    if (!a.notes.length) notes.appendChild(el('p', 'No note yet.', 'muted'));
    a.notes.forEach(function (n) {
      var p = el('p'); p.appendChild(el('span', when(n.at) + ', ' + n.staff + ': ', 'muted'));
      p.appendChild(el('span', n.text, 'text')); notes.appendChild(p);
    });
    var f = el('form'), ta = input('textarea', '', { maxlength: '1000', 'aria-label': 'New note' }), err = el('p', null, 'error');
    var sb = el('button', 'Add note'); sb.type = 'submit';
    var r = el('div', null, 'row'); r.appendChild(sb);
    f.appendChild(el('h3', 'Add a note')); f.appendChild(ta); f.appendChild(r); f.appendChild(err);
    f.addEventListener('submit', function (e) {
      e.preventDefault(); if (!ta.value.trim()) return;
      api('POST', 'applications/' + a.ref + '/note', { text: ta.value }).then(function (j) {
        if (j.ok) openApp(a.ref); else err.textContent = ERRORS[j.error] || 'The note was not saved.';
      });
    });
    notes.appendChild(f);
    d.appendChild(notes);
  }

  // ---- team

  function rolesFor(list) {
    return list.filter(function (r) { return owner || OWNER_ROLES.indexOf(r) < 0; });
  }

  var teamFilter = { status: '', role: '', account: '', discord: '' };
  function teamMatches(m) {
    var f = teamFilter;
    if (f.status && m.status !== f.status) return false;
    if (f.role && m.roles.indexOf('site:' + f.role) < 0) return false;
    if (f.account && (f.account === 'linked') !== (m.account_status === 'linked')) return false;
    if (f.discord && (f.discord === 'linked') !== !!m.discord_linked) return false;
    return true;
  }
  function loadTeam() {
    var tools = $('tools'); tools.textContent = '';
    tools.appendChild(button('Add a member', null, addMember));
    api('GET', 'members').then(function (j) {
      if (section !== 'team') return;
      var all = j.ok ? j.members : null;
      function pickFilter(key, label, options) {
        var s = choice([['', label]].concat(options), teamFilter[key]);
        s.addEventListener('change', function () { teamFilter[key] = s.value; show(); });
        tools.appendChild(s);
      }
      if (all) {
        var statuses = [], roles = [];
        all.forEach(function (m) {
          if (statuses.indexOf(m.status) < 0) statuses.push(m.status);
          m.roles.forEach(function (r) { if (r.indexOf('site:') === 0 && roles.indexOf(r.slice(5)) < 0) roles.push(r.slice(5)); });
        });
        pickFilter('status', 'Any status', statuses.sort());
        pickFilter('role', 'Any role', roles.sort());
        pickFilter('account', 'Raye account: any', [['linked', 'Raye account linked'], ['none', 'No Raye account']]);
        pickFilter('discord', 'Discord: any', [['linked', 'Discord linked'], ['none', 'No Discord']]);
      }
      function show() {
        fill(all ? all.filter(teamMatches) : null, 'Cannot load the team.', 'Nobody matches.',
          function (m) {
            return [nameOf(m), LEVELS[m.level] + ', score ' + m.score + (m.status !== 'active' ? ', ' + m.status : '') +
              (m.probation ? ', probation' : '') + (m.frozen ? ', frozen' : '') +
              ((m.suspended || []).length ? ', role suspended' : '') + (m.away_until && m.away_until * 1000 > Date.now() ? ', away' : '') +
              (m.discord_linked ? '' : ', Discord not linked')];
          },
          function (m) { return m.discord; }, function (m) { openMember(m.discord); },
          function (m) { return m.score; });
      }
      show();
    });
  }

  function addMember() {
    var picked = '';
    unselect(); openDetail();
    var d = $('detail'); d.textContent = '';
    var box = el('div', null, 'box'); d.appendChild(box);
    ask(box, { title: 'Add a member', ok: 'Add', cancel: closeDetail,
      text: 'For someone who joins without an application. They get the access of their role and a welcome mail.',
      fields: [
        { name: 'discord', label: 'Discord username', input: input('text', '', { required: '', maxlength: '40' }) },
        { name: 'email', label: 'Email (their Raye account is found by it)', input: input('email', '', { required: '' }) },
        { name: 'role', label: 'Role', input: choice(rolesFor(ROLES), 'beta') },
        { name: 'lang', label: 'Welcome mail in', input: choice([['en', 'English'], ['fr', 'French']], 'en') }],
      path: 'members', body: function (v) { picked = v.role; return v; },
      errors: { owner_only: 'Only the owner can add a moderator, admin or team member.',
                cannot: 'Not possible: check the name, the address and the role, or the person is already in the team.' },
      done: function (j) {
        current = j.member.discord; loadTeam();
        showMember(j.member, j.member.probation && PROBATION_ROLES.indexOf(picked) >= 0 ? probationNote(j.member, picked) : 'Added.');
      } });
  }

  function openMember(name) {
    api('GET', 'members/' + encodeURIComponent(name)).then(function (j) {
      if (j.ok) showMember(j.member); else blank('Cannot open this member.');
    });
  }

  function showMember(m, msg) {
    var d = $('detail'); d.textContent = '';
    var box = el('div', null, 'box'), area = el('div', null, 'ask');
    if (msg) box.appendChild(el('p', msg, 'done'));
    box.appendChild(el('h2', nameOf(m)));
    box.appendChild(el('p', LEVELS[m.level] + ', score ' + m.score, 'meta'));
    var acctLabel = m.account_status === 'linked' ? 'Linked' : 'Not linked';
    var osLabel = 'No Raye Linux PC synced';
    if (m.raye_os && m.raye_os.devices > 0) {
      osLabel = (m.raye_os.active ? 'Active' : 'Inactive') + ' \u00b7 ' + m.raye_os.devices + ' PC' +
        (m.raye_os.devices > 1 ? 's' : '') + (m.raye_os.version ? ', v' + m.raye_os.version : '') +
        (m.raye_os.uptodate ? ' (up to date)' : '');
    }
    box.appendChild(facts([
      ['Status', m.status + (m.probation ? ', probation' : '') + (m.frozen ? ', score frozen' : '')],
      ['Raye account', acctLabel], ['Discord', m.discord_linked ? 'linked' : 'not linked'],
      ['Raye Community', m.community ? 'account' + (m.community_url ? ': ' + m.community_url : '') : (m.community_known === false ? 'unknown' : 'no account')],
      ['Raye Linux', osLabel],
      ['Role', (m.catalog || []).join(', ')], ['Specialty', m.specialty || ''], ['What they do', m.about || ''],
      ['Email', m.has_email ? 'on file (kept private)' : ''], ['GitHub', m.github || ''], ['Access', m.roles.join(', ')],
      ['Joined', when(m.joined_at)], ['Start score', (m.start_reasons || []).join('\n')],
      ['Last activity', m.status === 'active' ? when(m.last_active) + ' (' + days(m.idle_days) + ' ago)' : ''],
      ['Away until', m.away_until ? when(m.away_until) + (m.away_reason ? ', ' + m.away_reason : '') : ''],
      ['Suspended for inactivity', (m.suspended || []).join(', ')],
      ['Return penalty', m.slow_until && m.slow_until * 1000 > Date.now() ? 'automatic points count half until ' + when(m.slow_until) : ''],
      ['Removals', m.removals ? m.removals + (m.last_removal ? ' (last: ' + m.last_removal + ')' : '') : '']]));

    var base = 'members/' + encodeURIComponent(m.discord) + '/';
    if (m.status === 'active' && m.probation) {
      var note = el('div', null, 'notice');
      note.appendChild(el('p', 'In probation. Their Discord staff role (moderator) is given only when you end the probation.'));
      var nr = el('div', null, 'row');
      nr.appendChild(button('End probation (gives the Discord role)', null, function () {
        ask(area, { text: 'End the probation of ' + m.discord + '? Their Discord role is queued now.', ok: 'End probation',
          path: base + 'flag', body: function () { return { field: 'probation', value: false }; },
          done: function (j) { loadTeam(); showMember(j.member, 'Probation ended. The Discord role is queued: see Access changes below.'); } });
      }));
      note.appendChild(nr); box.appendChild(note);
    }
    var saved = function (j) { loadTeam(); showMember(j.member, 'Saved.'); };
    var row = el('div', null, 'row');
    function act(label, opts, cls) {
      opts.path = base + opts.path; opts.done = opts.done || saved;
      row.appendChild(button(label, cls == null ? 'plain' : cls, function () { ask(area, opts); }));
    }
    if (m.status === 'active' && m.has_email && emailLevel) {
      row.appendChild(button('Email this member', null, function () { composeMail(area, m.discord, null, '', function () { showMember(m, 'Email sent.'); }); }));
    }
    if (m.status === 'active') {
      var have = m.roles.filter(function (r) { return r.indexOf('site:') === 0; }).map(function (r) { return r.slice(5); });
      act('Change score', { title: 'Change the score', ok: 'Save', path: 'event',
        fields: [{ name: 'points', label: 'Points, from -25 to 25', input: input('number', '5', { min: '-25', max: '25', step: '1', required: '' }) },
                 { name: 'reason', label: 'Reason (kept in the history)', input: input('text', '', { required: '' }) }],
        body: function (v) { return { points: parseInt(v.points, 10) || 0, reason: v.reason }; } }, '');
      act('Red flag', { title: 'Red flag', text: 'The score freezes until someone unfreezes it.', ok: 'Add red flag', danger: true,
        path: 'event', fields: [{ name: 'reason', label: 'What was found', input: input('text', '', { required: '' }) }],
        body: function (v) { return { points: 0, reason: v.reason, red: true }; } });
      if (m.frozen) act('Unfreeze score', { text: 'Unfreeze the score of ' + m.discord + '?', ok: 'Unfreeze', path: 'flag',
        body: function () { return { field: 'frozen', value: false }; } });
      var give = rolesFor(ROLES).filter(function (r) { return have.indexOf(r) < 0; });
      var picked = '';
      if (give.length) act('Give role', { title: 'Give a role', ok: 'Give', path: 'role',
        fields: [{ name: 'role', label: 'Role', input: choice(give, give[0]) }],
        body: function (v) { picked = v.role; return { role: v.role, add: true }; },
        done: function (j) {
          loadTeam();
          showMember(j.member, j.member.probation && PROBATION_ROLES.indexOf(picked) >= 0 ? probationNote(j.member, picked) : 'Role given.');
        } });
      var take = rolesFor(have.length ? have : ROLES);
      if (take.length) act('Take role', { title: 'Take a role', ok: 'Take', path: 'role',
        fields: [{ name: 'role', label: 'Role', input: choice(take, take[0]) }].concat(bugFields()),
        body: function (v) { return { role: v.role, add: false, note: v.note, bug: v.bug === true }; } });
      if (!m.has_email) act('Invite by email', { title: 'Invite by email', ok: 'Send invite', path: 'email',
        text: 'They get a link to create their Raye account, already signed in.',
        fields: [{ name: 'email', label: 'Email', input: input('email', '', { required: '' }) }],
        body: function (v) { return { email: v.email }; } });
      if (owner) act('Edit role card', { title: 'Role card', ok: 'Save', path: 'profile',
        text: 'The specialty only applies to the Other role (designer, animator, writer, events, support, or your own words).',
        fields: [{ name: 'specialty', label: 'Specialty (Other role only)', input: input('text', m.specialty || '', { maxlength: '60', list: 'specialties' }) },
                 { name: 'about', label: 'What they do (one line, 300 characters)', input: input('text', m.about || '', { maxlength: '300' }) }],
        body: function (v) { return { specialty: v.specialty, about: v.about }; },
        errors: { bad_request: 'Specialty only for the Other role; no < > & characters; 300 characters at most.' } });
      act('GitHub login', { title: 'GitHub login', ok: 'Save', path: 'github',
        fields: [{ name: 'login', label: 'GitHub login (leave empty to clear)', input: input('text', m.github || '', { maxlength: '39' }) }],
        body: function (v) { return { login: v.login }; } });
      if (owner && !m.level3) act('Open level 3', { text: 'Give ' + m.discord + ' access to the servers (level 3)?',
        ok: 'Open level 3', path: 'flag', body: function () { return { field: 'level3', value: true }; } });
      act('Set absence', { title: 'Absence / Absence', ok: 'Save', path: 'away',
        text: 'No inactivity loss until it ends. / Aucune perte pour inactivité jusqu’à la fin.',
        fields: [{ name: 'days', label: 'Days (1 to 90) / Jours (1 à 90)', input: input('number', '14', { min: '1', max: '90', step: '1', required: '' }) },
                 { name: 'reason', label: 'Reason / Raison', input: input('text', '', { maxlength: '200' }) }],
        body: function (v) { return { days: parseInt(v.days, 10) || 0, reason: v.reason }; } });
      if (m.away_until) act('End absence', { text: 'End the absence of ' + m.discord + '?', ok: 'End absence', path: 'away',
        body: function () { return { days: 0 }; } });
      act('Revoke all access', { text: 'Remove every access of ' + m.discord + ' now? This cannot be undone from here. ' +
        'Coming back later is slower, unless you tick the bug box. / Le retour sera plus lent, sauf si vous cochez la case bug.',
        ok: 'Revoke all access', danger: true, path: 'revoke', fields: bugFields(),
        body: function (v) { return { note: v.note, bug: v.bug === true }; } });
    }
    if (m.inactivity_rules) {
      var rules = el('details', null, 'rules');
      rules.appendChild(el('summary', 'Inactivity and returns / Inactivité et retours'));
      m.inactivity_rules.en.forEach(function (t, i) {
        rules.appendChild(el('p', t)); rules.appendChild(el('p', m.inactivity_rules.fr[i], 'muted'));
      });
      box.appendChild(rules);
    }
    if (row.childNodes.length) box.appendChild(row);
    box.appendChild(area);
    d.appendChild(box);

    if ((m.grants || []).length) {
      var g = el('div', null, 'box'), table = el('table'), head = el('tr');
      g.appendChild(el('h3', 'Access changes'));
      ['When', 'Change', 'State', 'Problem'].forEach(function (x) { head.appendChild(el('th', x)); });
      table.appendChild(head);
      m.grants.forEach(function (x) {
        var tr = el('tr');
        tr.appendChild(el('td', when(x.at)));
        tr.appendChild(el('td', (x.op === 'add' ? 'Give ' : 'Take ') + x.kind + ' ' + x.value));
        tr.appendChild(el('td', x.state, x.state === 'failed' ? 'bad' : (x.state === 'pending' ? 'muted' : null)));
        tr.appendChild(el('td', x.error || '', x.error ? 'bad' : null));
        table.appendChild(tr);
      });
      g.appendChild(table);
      g.appendChild(el('p', 'Pending: not done yet. Failed: it stopped, see the problem.', 'muted'));
      d.appendChild(g);
    }

    var h = el('div', null, 'box');
    h.appendChild(el('h3', 'Score history'));
    var kinds = Object.keys(m.by_kind || {}).filter(function (k) { return m.by_kind[k]; });
    if (kinds.length) {
      h.appendChild(el('p', 'Where the points come from / D’où viennent les points: ' + kinds.sort(function (a, b) {
        return m.by_kind[b] - m.by_kind[a]; }).map(function (k) {
        return k + ' ' + (m.by_kind[k] > 0 ? '+' : '') + m.by_kind[k]; }).join(', '), 'muted'));
    }
    var ol = el('ol');
    (m.events || []).forEach(function (e) {
      var li = el('li');
      li.appendChild(el('strong', (e.points > 0 ? '+' : '') + e.points + ' ' + (e.kind || e.by)));
      li.appendChild(document.createTextNode(', ' + when(e.at) + ': ' + e.reason + ' (' + e.by + ')' + (e.red ? ', red flag' : '')));
      if (e.link && /^https:\/\/(github\.com|discord\.com)\//.test(e.link)) {
        var a = el('a', 'open');
        a.href = e.link; a.rel = 'noopener noreferrer'; a.target = '_blank';
        li.appendChild(document.createTextNode(' '));
        li.appendChild(a);
      }
      ol.appendChild(li);
    });
    if (ol.childNodes.length) h.appendChild(ol); else h.appendChild(el('p', 'Nothing yet.', 'muted'));
    d.appendChild(h);
  }

  // ---- proposed tasks (the local AI proposes, staff decides)

  function loadProposals(msg) {
    getList('proposals', function (j) {
      var tools = $('tools'); tools.textContent = '';
      if (j.ok && owner) tools.appendChild(button('Auto-accept: ' + j.auto, 'plain', function () { autoMode(j.auto); }));
      var shown = null;
      showList(j, j.proposals, 'Cannot load the proposals.', 'Nothing proposed yet.',
        function (p) {
          if (p.id === current) shown = p;
          return [p.title, p.state + ', ' + p.skill + ', ' + p.points + ' points, size ' + p.size + ', access ' + p.access +
            ' -> ' + p.assignee + (p.decided_by === 'auto' ? ' (AUTOMATIC)' : '')];
        },
        function (p) { return p.id; }, function (p) { showProposal(p); });
      if (shown) showProposal(shown, msg);
      else if (msg) blank(msg);
    });
  }

  function autoMode(now) {
    unselect(); openDetail();
    var d = $('detail'); d.textContent = '';
    var box = el('div', null, 'box'); d.appendChild(box);
    ask(box, { title: 'Auto-accept', ok: 'Save', cancel: closeDetail, path: 'proposals/auto',
      text: 'off: every proposal waits for you. small: the AI is sure, the task is small, the assignee is a member with the right role and no lab access. medium: small and medium. Every automatic task is marked and can be undone here.',
      fields: [{ name: 'mode', label: 'Mode', input: choice(['off', 'small', 'medium'], now) }],
      body: function (v) { return { mode: v.mode }; }, done: function () { loadProposals('Saved.'); } });
  }

  function showProposal(p, msg) {
    var d = $('detail'); d.textContent = '';
    var box = el('div', null, 'box'), area = el('div', null, 'ask');
    if (msg) box.appendChild(el('p', msg, 'done'));
    box.appendChild(el('h2', p.title));
    box.appendChild(el('p', p.state + ', ' + p.skill + ', ' + p.points + ' points, size ' + p.size, 'meta'));
    box.appendChild(facts([['Details', p.details || ''], ['Access needed', p.access], ['Proposed for', p.assignee],
      ['AI confidence', Math.round(p.confidence * 100) + '%'], ['From', p.source], ['Proposed', when(p.created_at)],
      ['Decision', p.decided_by ? p.decided_by + ', ' + when(p.decided_at) : ''], ['Task', p.task_id ? '#' + p.task_id : '']]));
    var row = el('div', null, 'row');
    function act(label, opts, cls) {
      opts.path = 'proposals/' + p.id + '/' + opts.path; opts.done = opts.done || function () { loadProposals('Saved.'); };
      row.appendChild(button(label, cls == null ? 'plain' : cls, function () { ask(area, opts); }));
    }
    if (p.state === 'proposed') {
      act('Accept', { path: 'accept', ok: 'Accept', text: p.assignee === 'owner' ? 'Create the task and keep it for the owner?' :
        'Create the task and send the offer to ' + p.assignee + ' as a Discord message?' }, '');
      act('Edit', { title: 'Edit', ok: 'Save', path: 'edit',
        fields: [{ name: 'title', label: 'Title', input: input('text', p.title, { required: '', minlength: '4', maxlength: '120' }) },
                 { name: 'points', label: 'Points (1 to 25)', input: input('number', String(p.points), { min: '1', max: '25', step: '1', required: '' }) },
                 { name: 'assignee', label: 'Assignee (a member name, or owner)', input: input('text', p.assignee, { required: '' }) },
                 { name: 'details', label: 'Details', input: input('textarea', p.details || '', { maxlength: '4000' }) }],
        body: function (v) { return { title: v.title, points: parseInt(v.points, 10), assignee: v.assignee, details: v.details }; },
        errors: { bad_request: 'Check the title, the points and that the assignee is an active member.' } }, '');
      act('Reject', { path: 'reject', ok: 'Reject', danger: true, text: 'Reject it? It will not be proposed again.' });
    }
    if (p.state === 'accepted') act('Undo', { path: 'undo', ok: 'Undo', danger: true,
      text: 'Close the task and its open offer? It will not be proposed again.' });
    box.appendChild(row); box.appendChild(area); d.appendChild(box);
  }

  // ---- tasks

  function loadTasks(msg) {
    getList('tasks', function (j) {
      var tools = $('tools'); tools.textContent = '';
      if (j.ok) tools.appendChild(button('New task', null, function () { newTask(j.skills); }));
      var shown = null;
      showList(j, j.tasks, 'Cannot load the tasks.', 'No task yet.',
        function (t) {
          if (t.id === current) shown = t;
          return [t.title, t.skill + ', ' + t.state + ', ' + t.points + ' points' + (t.assignee ? ', ' + t.assignee : '') +
            (t.proofs.some(function (p) { return p.outcome === 'review'; }) ? ', PROOF TO REVIEW' : '') +
            (t.proofs.some(function (p) { return p.merge_state === 'failed'; }) ? ', MERGE FAILED' : '')];
        },
        function (t) { return t.id; }, function (t) { showTask(t); });
      if (shown) showTask(shown, msg);
      else if (msg) blank(msg);
    });
  }

  function newTask(skills) {
    unselect(); openDetail();
    var d = $('detail'); d.textContent = '';
    var box = el('div', null, 'box'); d.appendChild(box);
    ask(box, { title: 'New task', ok: 'Create task', cancel: closeDetail,
      fields: [
        { name: 'title', label: 'Title (4 to 120 characters)', input: input('text', '', { required: '', minlength: '4', maxlength: '120' }) },
        { name: 'skill', label: 'Skill it needs', input: choice(skills, 'developer') },
        { name: 'points', label: 'Points added to the score when done (1 to 25)', input: input('number', '5', { min: '1', max: '25', step: '1', required: '' }) },
        { name: 'details', label: 'Details (optional, up to 4000 characters)', input: input('textarea', '', { maxlength: '4000' }) }],
      path: 'tasks',
      body: function (v) { return { title: v.title, skill: v.skill, points: parseInt(v.points, 10), details: v.details }; },
      errors: { bad_request: 'Check the title, the skill and the points.' },
      done: function (j) {
        current = j.task.id; params = new URLSearchParams(); $('q').value = '';
        history.replaceState(null, '', address()); loadTasks('Task created.');
      } });
  }

  function showTask(t, msg) {
    var d = $('detail'); d.textContent = '';
    var box = el('div', null, 'box'), area = el('div', null, 'ask');
    if (msg) box.appendChild(el('p', msg, 'done'));
    box.appendChild(el('h2', t.title));
    box.appendChild(el('p', t.skill + ', ' + t.points + ' points, ' + t.state, 'meta'));
    box.appendChild(facts([
      ['Details', t.details || ''], ['Taken by', t.assignee || ''],
      ['Created', when(t.created_at) + ' by ' + t.created_by],
      ['Offered to', t.offers.map(function (o) { return o.discord + ' (' + o.state + ')'; }).join(', ')]]));
    var row = el('div', null, 'row');
    function act(label, opts, cls) {
      opts.path = 'tasks/' + t.id + '/' + opts.path;
      opts.done = opts.done || function () { loadTasks('Saved.'); };
      row.appendChild(button(label, cls == null ? 'plain' : cls, function () { ask(area, opts); }));
    }
    if (t.state === 'open') act('Offer to members', { path: 'offer', ok: 'Send offers',
      text: 'Send a Discord message with Accept and Decline to every active member with the skill "' + t.skill + '"?',
      done: function (j) { loadTasks(j.offered.length ? 'Offered to: ' + j.offered.join(', ') : 'Nobody new to offer it to.'); } }, '');
    if (t.state === 'taken') act('Mark done', { path: 'state', ok: 'Mark done',
      text: 'Mark "' + t.title + '" done? ' + t.assignee + ' gets ' + t.points + ' points.',
      body: function () { return { state: 'done' }; } }, '');
    if (t.state === 'open' || t.state === 'taken') act('Withdraw', { path: 'state', ok: 'Withdraw', danger: true,
      text: 'Withdraw this task? Open offers close.', body: function () { return { state: 'closed' }; } });
    if (row.childNodes.length) box.appendChild(row);
    box.appendChild(area);
    box.appendChild(el('h3', 'Proofs'));
    box.appendChild(el('p', 'A member must send a proof (a link or a screenshot, plus a text) to claim a task. ' +
      'Raye\'s local AI checks it and the real data of the link, and nothing is sent outside. Sure it is done: the points ' +
      'are added by themselves. Not sure, or the AI is down: it waits here for you. A verified fake (someone else\'s work, ' +
      'a page that does not exist) costs the member up to 10 points; you can undo it in one click. The AI alone never removes points.', 'meta'));
    if (!t.proofs.length) box.appendChild(el('p', 'No proof yet.', 'meta'));
    t.proofs.forEach(function (p) { box.appendChild(proofBox(p, t)); });
    d.appendChild(box);
  }

  function proofBox(p, t) {
    var b = el('div', null, 'box');
    var ev = p.evidence ? JSON.parse(p.evidence) : null;
    b.appendChild(el('p', when(p.at) + ' by ' + p.discord + ': ' + p.outcome.toUpperCase() +
      (p.penalty ? ' (' + p.penalty + ' points)' : '') + (p.auto ? ' (automatic)' : p.decided_by ? ' (by ' + p.decided_by + ')' : ''), 'meta'));
    b.appendChild(facts([['Link', p.link || ''], ['Text', p.text],
      ['AI', p.verdict ? p.verdict + ' ' + Math.round(p.confidence * 100) + '%' : 'did not answer'],
      ['Checked data', ev ? ev.note + (ev.title ? ' (' + ev.title + ')' : '') : ''], ['Why', p.reason],
      ['Merge', p.merge_state === 'failed' ? 'FAILED: ' + p.merge_note : p.merge_state === 'pending' ? 'waiting for the merge job'
        : p.merge_state === 'merged' ? 'merged. ' + p.merge_note : '']]));
    var area = el('div', null, 'ask'), row = el('div', null, 'row');
    function act(label, verb, text, danger) {
      row.appendChild(button(label, danger ? 'plain' : '', function () {
        ask(area, { path: 'proofs/' + p.id + '/' + verb, ok: label, danger: !!danger, text: text,
          done: function () { loadTasks('Saved.'); } }); }));
    }
    if (p.has_shot) row.appendChild(button('Show screenshot', 'plain', function () {
      api('GET', 'proofs/' + p.id + '/shot').then(function (j) {
        if (!j.ok) return;
        var img = document.createElement('img'); img.src = 'data:' + j.type + ';base64,' + j.data;
        img.style.maxWidth = '100%'; area.textContent = ''; area.appendChild(img); }); }));
    if (p.outcome === 'review') {
      act('Approve', 'approve', 'Approve this proof? ' + p.discord + ' gets ' + t.points + ' points.');
      act('Reject', 'reject', 'Reject this proof? Nothing is removed, they can try again.', true);
    }
    if (p.merge_state === 'failed') act('Try the merge again', 'merge', 'Ask the merge job to merge this pull request again?');
    if (p.outcome === 'penalized') act('Undo penalty', 'undo', 'Give the ' + p.penalty + ' points back to ' + p.discord + '?');
    b.appendChild(row); b.appendChild(area);
    return b;
  }

  // ---- sanctions given on Discord (sanctions.py)

  var SANCTION_STATES = { waiting: 'WAITING for the owner', counted: 'Counted', dismissed: 'Dismissed',
    returned: 'Points given back', removed: 'Removed on Discord' };

  var decides = false;
  function loadSanctions(msg) {
    getList('sanctions', function (j) {
      decides = !!j.decides;
      var shown = null;
      showList(j, j.sanctions, 'Cannot load the sanctions.', 'No sanction.',
        function (s) {
          if (s.id === current) shown = s;
          return [s.kind + ': ' + s.discord, SANCTION_STATES[s.state] + ', ' + when(s.at)];
        },
        function (s) { return s.id; }, function (s) { showSanction(s); });
      if (shown) showSanction(shown, msg);
      else if (msg) blank(msg);
    });
  }

  function showSanction(s, msg) {
    var d = $('detail'); d.textContent = '';
    var box = el('div', null, 'box'), area = el('div', null, 'ask'), row = el('div', null, 'row');
    if (msg) box.appendChild(el('p', msg, 'done'));
    box.appendChild(el('h2', s.kind + ': ' + s.discord));
    box.appendChild(el('p', SANCTION_STATES[s.state] + ', ' + when(s.at), 'meta'));
    box.appendChild(facts([['Reason', s.reason], ['Given by', s.given_by], ['Points', String(s.points)],
      ['Decided by', s.decided_by ? s.decided_by + ', ' + when(s.decided_at) : '']]));
    function act(label, verb, text, danger) {
      row.appendChild(button(label, danger ? 'plain' : '', function () {
        ask(area, { path: 'sanctions/' + s.id + '/' + verb, ok: label, danger: !!danger, text: text,
          done: function () { loadSanctions('Saved.'); } }); }));
    }
    if (decides && s.state === 'waiting') {
      act('Dismiss', 'dismiss', 'Dismiss it? ' + s.discord + ' loses nothing.');
      act('Take the points', 'confirm', 'Take ' + s.points + ' points from ' + s.discord + '?', true);
    }
    if (decides && s.state === 'counted') act('Give the points back', 'return', 'Give ' + s.points + ' points back to ' + s.discord + '?');
    if (s.state === 'waiting') box.appendChild(el('p', 'A sanction of a staff member never takes points by itself: the owner decides here.', 'meta'));
    box.appendChild(row); box.appendChild(area); d.appendChild(box);
  }

  // ---- reviews of the website (reviews.py): the AI's verdict, then people decide

  var reviewState = 'pending';
  var REVIEW_STATES = [['pending', 'Waiting'], ['published', 'Published'], ['rejected', 'Refused']];
  function stars(n) { return '\u2605\u2605\u2605\u2605\u2605'.slice(0, n) + '\u2606\u2606\u2606\u2606\u2606'.slice(0, 5 - n); }

  function loadReviews(msg) {
    api('GET', 'reviews?state=' + reviewState).then(function (j) {
      if (section !== 'reviews') return;
      var tools = $('tools'); tools.textContent = '';
      REVIEW_STATES.forEach(function (st) {
        var b = button(st[1], st[0] === reviewState ? '' : 'plain', function () {
          reviewState = st[0]; current = null; loadReviews(); blank('Pick a review.'); });
        tools.appendChild(b);
      });
      var shown = null;
      fill(j.ok ? j.reviews : null, 'Cannot load the reviews.', 'No review here.',
        function (r) {
          if (r.account === current) shown = r;
          return [r.name + '  ' + stars(r.stars), r.text.slice(0, 80)];
        },
        function (r) { return r.account; }, function (r) { showReview(r); });
      if (shown) showReview(shown, msg);
      else if (msg) blank(msg);
    });
  }

  function showReview(r, msg) {
    var d = $('detail'); d.textContent = '';
    var box = el('div', null, 'box'), area = el('div', null, 'ask');
    if (msg) box.appendChild(el('p', msg, 'done'));
    box.appendChild(el('h2', r.name + '  ' + stars(r.stars)));
    box.appendChild(el('p', r.state + ', ' + when(r.updated), 'meta'));
    box.appendChild(facts([['Review', r.text], ['Why', r.reason || ''], ['Decided by', r.by || ''],
      ['Team reply', r.reply ? r.reply + '  (' + (r.reply_by || '') + ', ' + when(r.reply_updated) + ')' : 'none']]));
    var row = el('div', null, 'row');
    function act(label, action, opts, cls) {
      opts.path = 'reviews/' + r.account + '/' + action;
      opts.done = opts.done || function () { loadReviews(label + ': done.'); };
      row.appendChild(button(label, cls == null ? 'plain' : cls, function () { ask(area, opts); }));
    }
    var again = input('checkbox', null);
    var replyFields = [{ name: 'text', label: 'Reply, shown under the review (up to 1000 characters)',
      input: input('textarea', r.reply || '', { maxlength: '1000' }) }];
    if (r.reply) replyFields.push({ name: 'notify', label: 'Notify the author again by email', input: again });
    act(r.reply ? 'Edit reply' : 'Reply', 'reply', { ok: r.reply ? 'Save reply' : 'Send reply',
      title: r.reply ? 'Edit the reply' : 'Reply to this review',
      text: r.reply ? 'The author is emailed again only if the box is ticked.'
        : 'It shows on rayelinux.com as "Reply from the Raye team", and the author gets an email.',
      fields: replyFields, body: function (v) { return { text: v.text, notify: !!v.notify }; },
      errors: { bad_request: 'The reply is empty or longer than 1000 characters.' },
      done: function (j) {
        loadReviews(!j.notified ? (j.mail_failed ? 'Reply saved, but the email did not go out.' : 'Reply saved.')
          : 'Reply saved and the author was emailed.'); } });
    if (r.reply) act('Delete reply', 'unreply', { ok: 'Delete reply', danger: true,
      text: 'Remove the reply from the site? Nothing is emailed.' });
    if (r.state !== 'published') act('Publish', 'publish', { ok: 'Publish',
      text: 'Show this review on rayelinux.com?' }, '');
    if (r.state !== 'rejected') act('Refuse', 'reject', { ok: 'Refuse',
      text: 'Hide this review from the site? Its author still sees it as refused.' });
    act('Delete', 'delete', { ok: 'Delete', danger: true,
      text: 'Delete this review for good? The author may write a new one.' });
    box.appendChild(row);
    box.appendChild(area);
    d.appendChild(box);
  }

  // ---- email (the server decides who may do what; the page only follows)

  function composeMail(box, member, thread, subject, done) {
    api('GET', 'email/template?member=' + encodeURIComponent(member)).then(function (j) {
      if (!j.ok) { box.textContent = ''; box.appendChild(el('p', ERRORS[j.error] || 'Cannot write to this member.', 'error')); return; }
      var lang = choice([['en', 'English'], ['fr', 'Fran\u00e7ais']], j.template.lang);
      var subj = input('text', thread ? subject : j.template.subject, { required: '', maxlength: '150' });
      var text = input('textarea', '', { required: '', maxlength: '5000', rows: '8' });
      ask(box, { title: (thread ? 'Reply to ' : 'Email ') + member, ok: 'Send', path: 'email/send',
        text: 'Sent from bonjour@rayelinux.com. The address stays hidden. A greeting and a signature are added; the language sets them.',
        fields: [{ name: 'lang', label: 'Language of the greeting', input: lang },
                 { name: 'subject', label: 'Subject', input: subj }, { name: 'text', label: 'Message', input: text }],
        body: function (v) { return { member: member, subject: v.subject, text: v.text, lang: v.lang, thread: thread }; },
        done: done });
    });
  }

  function loadEmail() {
    var d = $('detail');
    api('GET', 'email/threads').then(function (j) {
      if (section !== 'email') return;
      if (!j.ok) { fill(null, 'Cannot load the conversations.', '', null, null, null); return; }
      replies = !!j.replies;
      $('tools').textContent = '';
      var sync = button('Check for replies', 'plain', function () {
        sync.disabled = true;
        api('POST', 'email/sync', {}).then(function () { sync.disabled = false; loadEmail(); });
      });
      if (replies) $('tools').appendChild(sync);
      fill(j.threads, 'Cannot load the conversations.',
        emailLevel === 'team' ? 'No conversation yet. Write to a member from their card.' : 'You have not written to anyone yet. Use \u201cEmail this member\u201d on a member\u2019s card.',
        function (t) { return [t.member, t.subject + ' \u00b7 ' + when(t.last_at)]; },
        function (t) { return t.id; }, function (t) { openThread(t.id); });
      d.textContent = '';
      var box = el('div', null, 'box');
      box.appendChild(el('h2', emailLevel === 'team' ? 'Everything sent from the panel' : 'What you sent'));
      if (!replies) box.appendChild(el('p', 'Replies are not connected yet: only the emails sent from here are shown.', 'notice'));
      else if (j.error) box.appendChild(el('p', 'The mailbox could not be read at the last try (' + j.error + ').', 'error'));
      d.appendChild(box);
      api('GET', 'email/log').then(function (l) {
        if (section !== 'email' || !l.ok) return;
        if (!l.log.length) { box.appendChild(el('p', 'Nothing sent yet.', 'muted')); return; }
        var table = el('table'), head = el('tr');
        ['When', 'Who', 'To', 'Subject'].forEach(function (h) { head.appendChild(el('th', h)); });
        table.appendChild(head);
        l.log.forEach(function (r) {
          var tr = el('tr');
          [when(r.at), r.staff.replace(/^[a-z]+:/, ''), r.member, r.subject].forEach(function (c) { tr.appendChild(el('td', c)); });
          table.appendChild(tr);
        });
        box.appendChild(table);
      });
    });
  }

  function openThread(id, msg) {
    api('GET', 'email/threads/' + id).then(function (j) {
      var d = $('detail'); d.textContent = '';
      if (!j.ok) { blank('Cannot open this conversation.'); return; }
      var t = j.thread, box = el('div', null, 'box'), area = el('div', null, 'ask');
      if (msg) box.appendChild(el('p', msg, 'done'));
      box.appendChild(el('h2', t.member));
      box.appendChild(el('p', t.subject, 'meta'));
      t.messages.forEach(function (m) {
        var one = el('div', null, 'box');
        one.appendChild(el('p', (m.direction === 'out' ? 'Sent' : 'Received') + ' \u00b7 ' + when(m.at) +
          (m.direction === 'out' && m.staff ? ' \u00b7 ' + m.staff.replace(/^[a-z]+:/, '') : ''), 'meta'));
        var body = el('p', m.body); body.style.whiteSpace = 'pre-wrap';
        one.appendChild(body); box.appendChild(one);
      });
      var row = el('div', null, 'row');
      row.appendChild(button('Reply', null, function () {
        composeMail(area, t.member, t.id, t.subject, function () { openThread(id, 'Email sent.'); });
      }));
      box.appendChild(row); box.appendChild(area);
      d.appendChild(box);
    });
  }

  // ---- log

  function loadLog() {
    var d = $('detail'); d.textContent = '';
    api('GET', 'log').then(function (j) {
      if (section !== 'log') return;
      d.textContent = '';
      if (!j.ok) { d.appendChild(el('p', 'Cannot load the log.', 'muted')); return; }
      if (!j.log.length) { d.appendChild(el('p', 'Nothing in the log yet.', 'muted')); return; }
      var table = el('table'), head = el('tr');
      ['When', 'Who', 'Action', 'About'].forEach(function (h) { head.appendChild(el('th', h)); });
      table.appendChild(head);
      j.log.forEach(function (r) {
        var tr = el('tr');
        [when(r.at), r.staff, r.action, r.ref || ''].forEach(function (c) { tr.appendChild(el('td', c)); });
        table.appendChild(tr);
      });
      d.appendChild(table);
    });
  }

  // the sections whose list the server cuts in pages
  var LISTS = { tasks: loadTasks, proposals: loadProposals, sanctions: loadSanctions };

  // ---- start

  $('login-form').addEventListener('submit', function (e) {
    e.preventDefault();
    signIn({ name: $('name').value.trim(), token: $('token').value.trim() });
    $('token').value = '';
  });
  // back from the Raye account site: the ticket is in the fragment, never sent to a server log
  if (location.hash.indexOf('#ticket=') === 0) {
    var ticket = decodeURIComponent(location.hash.slice(8));
    history.replaceState(null, '', '/api/staff/panel');
    fetch('/api/staff/auth/session', { method: 'POST', credentials: 'same-origin', cache: 'no-store',
      headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ticket: ticket }) })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        if (j.ok) { signIn({ token: j.token }); return; }
        $('login-error').textContent = j.error === 'not_staff'
          ? 'This Raye account is not part of the Raye Team panel.' : 'Sign-in failed. Try again.';
      });
  }
  $('signout').addEventListener('click', signOut);
  // the list keeps its own place when the details close
  history.scrollRestoration = 'manual';
  window.addEventListener('popstate', function (e) {
    var at = creds && fromAddress(location.hash);
    if (!at) return;
    var here = location.pathname + location.hash === address();
    // forward again to the details just left
    if (here && e.state && e.state.detail) { reading(true); window.scrollTo(0, 0); return; }
    if (isReading()) backToList();
    if (!here) go(at.section, at.params);
  });
  $('back').addEventListener('click', closeDetail);
  $('q').addEventListener('input', function () {
    clearTimeout(typing);
    var at = section;
    typing = setTimeout(function () { if (at === section) narrow('q', $('q').value.trim(), true); }, 250);
  });
  $('clear').addEventListener('click', function () {
    params = new URLSearchParams(); $('q').value = '';
    history.pushState(null, '', address());
    LISTS[section]();
  });
  // signing in leaves the page: keep the address of a shared link for the way back
  if (fromAddress(location.hash)) sessionStorage.setItem(KEY + '-at', location.hash);
  $('find').addEventListener('input', function () { if (listState) { listState.page = 0; draw(); } });
  try { var saved = JSON.parse(sessionStorage.getItem(KEY) || 'null'); if (saved && saved.token) signIn(saved); } catch (e) { signOut(); }
})();
"""

ICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><rect width="16" height="16" rx="3" fill="#1f5bb8"/></svg>
"""
