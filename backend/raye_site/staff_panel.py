"""The three files of the staff panel page. They hold no data and no secret:
the token is typed by the person and kept in the tab (sessionStorage) only.
Everything the script writes in the page goes through textContent."""

HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow, noarchive">
<title>Raye Team panel</title>
<link rel="stylesheet" href="/api/staff/panel.css">
</head><body>
<header><h1>Raye Team panel</h1><p id="who" class="muted"></p></header>
<main>
<section id="login">
<p>This panel is for the Raye Team.</p>
<p><a class="button" href="/api/staff/auth/start">Sign in with my Raye account</a></p>
<p id="login-error" role="alert" class="error"></p>
<details><summary class="muted">Owner backup sign-in</summary>
<form id="login-form" autocomplete="off">
<label>Admin token <input id="token" type="password" required></label>
<label>Your name <input id="name" minlength="3" maxlength="40"></label>
<button type="submit">Sign in</button>
</form></details></section>
<section id="app" hidden>
<nav id="tabs" aria-label="Lists"></nav>
<div class="cols">
<div><h2>Applications</h2><ul id="list" class="list"></ul><p id="empty" class="muted" hidden>Nothing here.</p></div>
<div id="detail" aria-live="polite"><p class="muted">Pick an application.</p></div>
</div>
<details id="logbox"><summary>Action log</summary><ol id="log"></ol></details>
<p><button id="signout" type="button">Sign out</button></p>
</section></main>
<script src="/api/staff/panel.js"></script>
</body></html>
"""

CSS = """
:root{color-scheme:dark;--bg:#0f1220;--card:#181c30;--line:#2b3150;--fg:#e8eaf6;--mute:#9aa3c7;--acc:#7aa2ff;--bad:#ff8a8a}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,sans-serif}
header,main{max-width:1100px;margin:0 auto;padding:12px 16px}h1{font-size:1.3rem;margin:0}h2{font-size:1.05rem}
.muted{color:var(--mute)}.error{color:var(--bad);min-height:1.5em}
label{display:block;margin:10px 0}input,textarea,select{width:100%;max-width:420px;background:var(--card);color:var(--fg);border:1px solid var(--line);border-radius:6px;padding:8px}
textarea{max-width:none;min-height:80px}
a.button{display:inline-block;background:var(--acc);color:#0b0e1c;border-radius:6px;padding:10px 18px;font-weight:600;text-decoration:none}
button{background:var(--acc);color:#0b0e1c;border:0;border-radius:6px;padding:8px 14px;font:inherit;cursor:pointer}
button.alt{background:var(--card);color:var(--fg);border:1px solid var(--line)}button:focus-visible,input:focus-visible,textarea:focus-visible,li button:focus-visible{outline:3px solid #fff;outline-offset:2px}
#tabs{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}#tabs button[aria-pressed=true]{background:var(--acc);color:#0b0e1c}#tabs button{background:var(--card);color:var(--fg);border:1px solid var(--line)}
.cols{display:grid;grid-template-columns:minmax(240px,1fr) 2fr;gap:16px}@media(max-width:700px){.cols{grid-template-columns:1fr}}
.list{list-style:none;margin:0;padding:0}.list li button{display:block;width:100%;text-align:left;background:var(--card);color:var(--fg);border:1px solid var(--line);margin-bottom:6px}
.list li button[aria-current=true]{border-color:var(--acc)}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:12px 14px;margin-bottom:10px}
.why{white-space:pre-wrap}dl{display:grid;grid-template-columns:max-content 1fr;gap:4px 12px}dt{color:var(--mute)}dd{margin:0;overflow-wrap:anywhere}
.row{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}
.tag{display:inline-block;padding:0 8px;border-radius:99px;border:1px solid var(--line);font-size:.85rem}
@media(forced-colors:active){button{border:1px solid ButtonText}}
"""

JS = r"""
(function () {
  'use strict';
  var KEY = 'raye-staff';
  var STATES = [['new', 'New'], ['in_review', 'In review'], ['accepted', 'Accepted'], ['declined', 'Declined'], ['team', 'Team'], ['tasks', 'Tasks']];
  var LEVELS = { '-1': 'revoked', 0: 'level 0', 1: 'level 1', 2: 'level 2', 3: 'level 3' };
  var creds = null, state = 'new', current = null, owner = false;
  var $ = function (id) { return document.getElementById(id); };

  function el(tag, text, cls) {
    var e = document.createElement(tag);
    if (text != null) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  }
  function when(ts) { return ts ? new Date(ts * 1000).toISOString().replace('T', ' ').slice(0, 16) + ' UTC' : ''; }

  function api(method, path, body) {
    var opt = { method: method, headers: { 'Authorization': 'Bearer ' + creds.token }, cache: 'no-store' };
    if (creds.name) opt.headers['X-Staff-Name'] = creds.name;
    if (creds.account) opt.headers['X-Raye-Account'] = creds.account;
    if (body) { opt.headers['Content-Type'] = 'application/json'; opt.body = JSON.stringify(body); }
    return fetch('/api/staff/' + path, opt).then(function (r) {
      return r.json().catch(function () { return { ok: false, error: 'bad_response' }; }).then(function (j) { j.status = r.status; return j; });
    });
  }

  function signOut() {
    if (creds && creds.token && creds.token.indexOf('rss_') === 0) {
      fetch('/api/staff/auth/signout', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token: creds.token }) });
    }
    sessionStorage.removeItem(KEY); creds = null; $('app').hidden = true; $('login').hidden = false; $('who').textContent = ''; }

  function signIn(c) {
    creds = c;
    return api('GET', 'me').then(function (j) {
      if (!j.ok) {
        creds = null;
        if (c.token && c.token.indexOf('rss_') === 0) {   // the session ended: just show the button
          sessionStorage.removeItem(KEY); return;
        }
        var m = { denied: 'Your session ended. Sign in again.', limited: 'Too many tries. Wait ten minutes.', name: 'Give a name of 3 to 40 letters or digits.', staff_off: 'The panel is switched off.' };
        $('login-error').textContent = m[j.error] || 'Cannot sign in.';
        return;
      }
      sessionStorage.setItem(KEY, JSON.stringify(c));
      $('login-error').textContent = '';
      $('login').hidden = true; $('app').hidden = false;
      owner = !!j.owner;
      $('who').textContent = 'Signed in as ' + j.staff + (owner ? ' (owner)' : '');
      drawTabs(j.counts); load();
    });
  }

  function drawTabs(counts) {
    var nav = $('tabs'); nav.textContent = '';
    STATES.forEach(function (s) {
      var b = el('button', s[1] + (s[0] === 'team' || s[0] === 'tasks' ? '' : ' (' + (counts[s[0]] || 0) + ')'));
      b.type = 'button'; b.setAttribute('aria-pressed', String(s[0] === state));
      b.addEventListener('click', function () { state = s[0]; current = null; refresh(); });
      nav.appendChild(b);
    });
  }

  function refresh() { api('GET', 'me').then(function (j) { if (j.ok) drawTabs(j.counts); }); load(); showDetail(null); }

  function load() {
    if (state === 'team') return loadTeam();
    if (state === 'tasks') return loadTasks();
    api('GET', 'applications?state=' + state).then(function (j) {
      var ul = $('list'); ul.textContent = '';
      if (!j.ok) { $('empty').hidden = false; $('empty').textContent = 'Cannot load the list.'; return; }
      $('empty').hidden = j.applications.length > 0; $('empty').textContent = 'Nothing here.';
      j.applications.forEach(function (a) {
        var sc = a.start_score == null ? '' : ' / score ' + a.start_score;
        var li = el('li'), b = el('button', a.role + ' / ' + a.discord + sc + ' / ' + when(a.created_at));
        b.type = 'button'; if (a.ref === current) b.setAttribute('aria-current', 'true');
        b.addEventListener('click', function () { current = a.ref; load(); open(a.ref); });
        li.appendChild(b); ul.appendChild(li);
      });
    });
  }

  function open(ref) { api('GET', 'applications/' + ref).then(function (j) { showDetail(j.ok ? j.application : null); }); }

  function showDetail(a) {
    var d = $('detail'); d.textContent = '';
    if (!a) { d.appendChild(el('p', 'Pick an application.', 'muted')); return; }
    var card = el('div', null, 'card');
    card.appendChild(el('h2', a.role + ' (' + a.lang + ')'));
    card.appendChild(el('span', a.state.replace('_', ' '), 'tag'));
    var dl = el('dl');
    [['Reference', a.ref], ['Discord', a.discord], ['Email', a.email || (a.account ? 'Raye account' : '')], ['Languages', a.languages],
     ['Skills', a.skills], ['Links', a.links], ['GitHub', a.github || ''], ['Start score', a.start_score == null ? 'not worked out yet' : String(a.start_score)],
     ['Score reasons', (a.start_reasons || []).join('\n')], ['Sent', when(a.created_at)], ['Decided', a.decided_at ? when(a.decided_at) + ' by ' + (a.decided_by || '') : ''],
     ['Decision note', a.decision_note || ''], ['Discord role given', a.role_given_at ? when(a.role_given_at) : '']].forEach(function (p) {
      if (!p[1]) return; dl.appendChild(el('dt', p[0])); dl.appendChild(el('dd', p[1]));
    });
    card.appendChild(dl);
    card.appendChild(el('h3', 'Why'));
    card.appendChild(el('p', a.why, 'why'));
    d.appendChild(card);

    var acts = el('div', null, 'row');
    function act(label, action, alt, ask) {
      var b = el('button', label); b.type = 'button'; if (alt) b.className = 'alt';
      b.addEventListener('click', function () {
        var note = '';
        if (ask) { note = window.prompt('Note for the record (optional)', '') || ''; }
        api('POST', 'applications/' + a.ref + '/state', { action: action, note: note }).then(function (j) {
          if (!j.ok) { window.alert(j.error === 'cannot' ? 'It cannot move that way now.' : 'Failed.'); return; }
          refresh(); open(a.ref);
        });
      });
      acts.appendChild(b);
    }
    if (a.state === 'new') act('Start review', 'in_review', true);
    if (a.state === 'in_review') act('Back to new', 'new', true);
    if (a.state === 'new' || a.state === 'in_review') { act('Accept', 'accepted', false, true); act('Decline', 'declined', true, true); }
    if (a.state === 'accepted') { var mb = el('button', 'Open the member'); mb.type = 'button'; mb.className = 'alt'; mb.addEventListener('click', function () { state = 'team'; refresh(); openMember(a.discord); }); acts.appendChild(mb); }
    d.appendChild(acts);

    var nc = el('div', null, 'card'); nc.appendChild(el('h3', 'Internal notes'));
    a.notes.forEach(function (n) { var p = el('p'); p.appendChild(el('span', when(n.at) + ' ' + n.staff + ': ', 'muted')); p.appendChild(el('span', n.text, 'why')); nc.appendChild(p); });
    var f = el('form'), ta = el('textarea'); ta.maxLength = 1000; ta.setAttribute('aria-label', 'New note');
    var sb = el('button', 'Add note'); sb.type = 'submit';
    f.appendChild(ta); f.appendChild(sb);
    f.addEventListener('submit', function (e) {
      e.preventDefault(); if (!ta.value.trim()) return;
      api('POST', 'applications/' + a.ref + '/note', { text: ta.value }).then(function (j) { if (j.ok) open(a.ref); });
    });
    nc.appendChild(f); d.appendChild(nc);
  }

  var SITE_ROLES = 'beta, public-beta, beta-dev, translator, developer, other, moderator, admin, team';

  function addMember() {
    var name = window.prompt('Discord username of the person to add', ''); if (!name) return;
    var email = window.prompt('Their email address (their Raye account is found by it)', ''); if (!email) return;
    var role = window.prompt('Role: ' + SITE_ROLES, 'beta'); if (!role) return;
    var lang = window.confirm('Send their welcome mail in French? (Cancel = English)') ? 'fr' : 'en';
    api('POST', 'members', { discord: name, email: email, role: role.trim(), lang: lang }).then(function (j) {
      if (!j.ok) { window.alert({ owner_only: 'Only the owner can add a moderator.', cannot: 'Not possible: check the name, the address and the role, or the person is already in the team.' }[j.error] || 'Failed.'); return; }
      current = j.member.discord; loadTeam(); showMember(j.member);
    });
  }

  function loadTeam() {
    api('GET', 'members').then(function (j) {
      var ul = $('list'); ul.textContent = '';
      var add = el('button', '+ Add a member'); add.type = 'button';
      add.addEventListener('click', addMember);
      var li0 = el('li'); li0.appendChild(add); ul.appendChild(li0);
      if (!j.ok) { $('empty').hidden = false; $('empty').textContent = 'Cannot load the team.'; return; }
      $('empty').hidden = j.members.length > 0; $('empty').textContent = 'Nobody yet.';
      j.members.forEach(function (m) {
        var li = el('li'), b = el('button', m.discord + ' / ' + LEVELS[m.level] + ' / score ' + m.score + (m.probation ? ' / probation' : '') + (m.frozen ? ' / frozen' : ''));
        b.type = 'button'; if (m.discord === current) b.setAttribute('aria-current', 'true');
        b.addEventListener('click', function () { current = m.discord; loadTeam(); openMember(m.discord); });
        li.appendChild(b); ul.appendChild(li);
      });
    });
  }

  function addTask(skills) {
    var title = window.prompt('Task title (4 to 120 characters)', ''); if (!title) return;
    var skill = window.prompt('Skill it needs: ' + skills.join(', '), 'developer'); if (!skill) return;
    var points = window.prompt('Points added to the Trust Score when it is done (1 to 25)', '5'); if (!points) return;
    var details = window.prompt('Details (optional, up to 1500 characters)', '') || '';
    api('POST', 'tasks', { title: title, skill: skill.trim(), points: parseInt(points, 10), details: details }).then(function (j) {
      if (!j.ok) { window.alert('Not possible: check the title, the skill and the points.'); return; }
      current = j.task.id; loadTasks();
    });
  }

  function loadTasks() {
    api('GET', 'tasks').then(function (j) {
      var ul = $('list'); ul.textContent = '';
      if (!j.ok) { $('empty').hidden = false; $('empty').textContent = 'Cannot load the tasks.'; return; }
      var add = el('button', '+ New task'); add.type = 'button';
      add.addEventListener('click', function () { addTask(j.skills); });
      var li0 = el('li'); li0.appendChild(add); ul.appendChild(li0);
      $('empty').hidden = j.tasks.length > 0; $('empty').textContent = 'No task yet.';
      var shown = null;
      j.tasks.forEach(function (t) {
        var li = el('li'), b = el('button', t.title + ' / ' + t.skill + ' / ' + t.state + (t.assignee ? ' / ' + t.assignee : ''));
        b.type = 'button'; if (t.id === current) { b.setAttribute('aria-current', 'true'); shown = t; }
        b.addEventListener('click', function () { current = t.id; loadTasks(); });
        li.appendChild(b); ul.appendChild(li);
      });
      showTask(shown);
    });
  }

  function showTask(t) {
    var d = $('detail'); d.textContent = '';
    if (!t) { d.appendChild(el('p', 'Pick a task.', 'muted')); return; }
    var card = el('div', null, 'card');
    card.appendChild(el('h2', t.title));
    card.appendChild(el('span', t.skill + ' / ' + t.points + ' points / ' + t.state, 'tag'));
    var dl = el('dl');
    [['Details', t.details || ''], ['Taken by', t.assignee || ''], ['Created', when(t.created_at) + ' by ' + t.created_by],
     ['Offered to', t.offers.map(function (o) { return o.discord + ' (' + o.state + ')'; }).join(', ')]].forEach(function (p) {
      dl.appendChild(el('dt', p[0])); dl.appendChild(el('dd', p[1], 'why'));
    });
    card.appendChild(dl);
    var acts = el('div', null, 'acts');
    function act(label, path, body, ask) {
      var b = el('button', label); b.type = 'button';
      b.addEventListener('click', function () {
        if (ask && !window.confirm(ask)) return;
        api('POST', 'tasks/' + t.id + '/' + path, body).then(function (j) {
          if (!j.ok) { window.alert('Not possible now.'); return; }
          if (j.offered) window.alert(j.offered.length ? 'Offered to: ' + j.offered.join(', ') : 'Nobody new to offer it to.');
          loadTasks();
        });
      });
      acts.appendChild(b);
    }
    if (t.state === 'open') act('Offer to the members with this skill', 'offer', {}, 'Send a Discord message with Accept and Decline to every active member with the skill "' + t.skill + '"?');
    if (t.state === 'taken') act('Mark done (adds the points)', 'state', { state: 'done' }, 'Mark "' + t.title + '" done? ' + t.assignee + ' gets ' + t.points + ' points.');
    if (t.state === 'open' || t.state === 'taken') act('Withdraw', 'state', { state: 'closed' }, 'Withdraw this task? Open offers close.');
    card.appendChild(acts);
    d.appendChild(card);
  }

  function openMember(name) {
    api('GET', 'members/' + encodeURIComponent(name)).then(function (j) { showMember(j.ok ? j.member : null); });
  }

  function showMember(m) {
    var d = $('detail'); d.textContent = '';
    if (!m) { d.appendChild(el('p', 'Pick a member.', 'muted')); return; }
    var card = el('div', null, 'card');
    card.appendChild(el('h2', m.discord));
    card.appendChild(el('span', LEVELS[m.level] + ' / score ' + m.score, 'tag'));
    var dl = el('dl');
    [['Status', m.status + (m.probation ? ', probation' : '') + (m.frozen ? ', score frozen' : '')], ['Email', m.email || ''],
     ['GitHub', m.github || ''], ['Access', m.roles.join(', ')], ['Joined', when(m.joined_at)],
     ['Start score', (m.start_reasons || []).join('\n')]].forEach(function (p) {
      if (!p[1]) return; dl.appendChild(el('dt', p[0])); var dd = el('dd', p[1]); dd.className = 'why'; dl.appendChild(dd);
    });
    card.appendChild(dl); d.appendChild(card);

    var acts = el('div', null, 'row');
    function post(label, path, body, confirmText, alt) {
      var b = el('button', label); b.type = 'button'; if (alt) b.className = 'alt';
      b.addEventListener('click', function () {
        if (confirmText && !window.confirm(confirmText)) return;
        var data = typeof body === 'function' ? body() : body; if (data === null) return;
        api('POST', 'members/' + encodeURIComponent(m.discord) + '/' + path, data).then(function (j) {
          if (!j.ok) { window.alert({ owner_only: 'Only the owner can do this.', cannot: 'Not possible for this member now.', bad_request: 'That value is not valid.' }[j.error] || 'Failed.'); return; }
          showMember(j.member); loadTeam();
        });
      });
      acts.appendChild(b);
    }
    if (m.status === 'active') {
      post('Add to the score', 'event', function () {
        var pts = window.prompt('Points, from -25 to 25', '5'); if (pts === null) return null;
        var why = window.prompt('Why (kept in the history)', ''); if (!why) return null;
        return { points: parseInt(pts, 10) || 0, reason: why };
      });
      post('Red flag', 'event', function () { var why = window.prompt('What was found? The score freezes.', ''); return why ? { points: 0, reason: why, red: true } : null; }, null, true);
      if (m.frozen) post('Unfreeze the score', 'flag', { field: 'frozen', value: false }, 'Unfreeze the score?', true);
      if (m.probation) post('End probation (gives the full role)', 'flag', { field: 'probation', value: false }, 'End the probation of ' + m.discord + '?');
      post('Give a role', 'role', function () { var r = window.prompt('Role to give: ' + SITE_ROLES, ''); return r ? { role: r.trim(), add: true } : null; }, null, true);
      post('Take a role', 'role', function () { var r = window.prompt('Role to take: ' + SITE_ROLES, ''); return r ? { role: r.trim(), add: false } : null; }, null, true);
      if (!m.email) post('Invite by email', 'email', function () { var e = window.prompt('Their email: they get a link to create their Raye account, signed in right away'); return e ? { email: e.trim() } : null; }, null, true);
      post('Set GitHub login', 'github', function () { var l = window.prompt('GitHub login (empty to clear)', m.github || ''); return l === null ? null : { login: l }; }, null, true);
      if (owner && !m.level3) post('Open level 3 (servers)', 'flag', { field: 'level3', value: true }, 'Give ' + m.discord + ' access to the servers?', true);
      post('Revoke everything', 'revoke', {}, 'Remove every access of ' + m.discord + ' now?', true);
    }
    d.appendChild(acts);

    var h = el('div', null, 'card'); h.appendChild(el('h3', 'Score history'));
    var ol = el('ol');
    (m.events || []).forEach(function (e) { ol.appendChild(el('li', when(e.at) + ' ' + (e.points > 0 ? '+' : '') + e.points + ' ' + e.reason + ' (' + e.by + ')' + (e.red ? ' RED FLAG' : ''))); });
    h.appendChild(ol);
    if ((m.grants || []).length) {
      h.appendChild(el('h3', 'Access changes'));
      var gl = el('ol');
      m.grants.forEach(function (g) { gl.appendChild(el('li', when(g.at) + ' ' + g.op + ' ' + g.kind + ':' + g.value + ' ' + g.state + (g.error ? ' (' + g.error + ')' : ''))); });
      h.appendChild(gl);
    }
    d.appendChild(h);
  }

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
  $('logbox').addEventListener('toggle', function () {
    if (!$('logbox').open) return;
    api('GET', 'log').then(function (j) {
      var ol = $('log'); ol.textContent = '';
      (j.log || []).forEach(function (r) { ol.appendChild(el('li', when(r.at) + ' ' + r.staff + ' ' + r.action + (r.ref ? ' ' + r.ref : ''))); });
    });
  });
  try { var saved = JSON.parse(sessionStorage.getItem(KEY) || 'null'); if (saved && saved.token) signIn(saved); } catch (e) { signOut(); }
})();
"""
