"""The V1 pages about people and rules, in the V1 shell of site_v1.py:
Join the team (overview and one page per role, each with its form), the
Community page with the live Discord numbers, the community rules, the
legal pages (privacy, terms, beta program terms, legal notice, licenses),
and the roadmap and source pages of the live site, re-dressed.

Text: site_v1_join_text.py and legal_v1_text.py."""

import re

import legal_text
import legal_v1_text as LV
import site_v1_join_text as J

ARROW = ('<svg class="arrow" viewBox="0 0 16 16" aria-hidden="true" focusable="false">'
         '<path d="M3 8h9M8.5 4.5 12 8l-3.5 3.5" fill="none" stroke="currentColor" '
         'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>')
ROLE_ORDER = ["beta", "public-beta", "beta-dev", "moderator", "translator", "developer", "other"]


def t(site, pair, lang):
    return site.fill(pair[lang], lang)


def head_block(site, eyebrow, h1, lede, lang, crumbs=None, wide=False, here=None):
    """The page header. A page under another one shows the way back to it
    (breadcrumb) where the other pages show their eyebrow."""
    cls = "page-head wide" if wide else "page-head"
    if crumbs:
        links = "".join(f'<li><a href="{site.path(k, lang)}">{site.name(k, lang)}</a></li>'
                        for k in crumbs)
        if here:
            links += f'<li aria-current="page">{site.name(here, lang)}</li>'
        label = "Fil d'Ariane" if lang == "fr" else "Breadcrumb"
        top = f'<nav class="crumbs" aria-label="{label}">\n<ol>{links}</ol>\n</nav>'
    else:
        top = f'<p class="eyebrow">{eyebrow}</p>'
    return (f'<header class="{cls}">\n{top}\n'
            f'<h1>{h1}</h1>\n<p class="lede">{lede}</p>\n</header>')


# ---------------------------------------------------------------- join

def join_index(site, lang):
    j = J.JOIN
    cards = []
    for role in ROLE_ORDER:
        r = J.ROLES[role]
        key = r["page"]
        cards.append(f'<li class="role-card">\n<h3><a href="{site.path(key, lang)}">'
                     f'{site.name(key, lang)}</a></h3>\n<p>{t(site, r["summary"], lang)}</p>\n'
                     f'<span class="role-more" aria-hidden="true">{j["open"][lang]}{ARROW}</span>'
                     f'\n</li>')
    steps = "\n".join(f"<li>\n<h3>{t(site, h, lang)}</h3>\n<p>{t(site, p, lang)}</p>\n</li>"
                      for h, p in j["how"])
    why = "\n".join(f"<li>{t(site, x, lang)}</li>" for x in j["why"])
    main = f"""{head_block(site, j['eyebrow'][lang], j['h1'][lang], t(site, j['lede'], lang), lang,
            wide=True)}
<div class="article wide">
<p><a href="{site.path('team', lang)}">{J.TEAM['link'][lang]}</a></p>
<h2 id="roles">{j['roles_title'][lang]}</h2>
<ul class="role-grid">
{chr(10).join(cards)}
</ul>
<div class="split">
<section aria-labelledby="how">
<h2 id="how">{j['how_title'][lang]}</h2>
<ol class="step-list">
{steps}
</ol>
</section>
<section aria-labelledby="why">
<h2 id="why">{j['why_title'][lang]}</h2>
<ul class="text-list">
{why}
</ul>
</section>
</div>
</div>"""
    title = f"{J.PAGES['join']['name'][lang]} · Raye Linux"
    return site.page(lang, "join", title, t(site, j["description"], lang), main)


# the same rules as the backend's validate() (raye_site/applications.py)
GITHUB_REQUIRED = ("developer", "translator")
LINKS_REQUIRED = ("developer", "translator", "other")
SKILLS_REQUIRED = ("moderator", "beta", "public-beta", "beta-dev")


def field(name, label, hint, lang, kind="input", required=False, attrs="", hint_id=None):
    req = (f' <span class="req-mark" aria-hidden="true">*</span>'
           f'<span class="visually-hidden"> {J.FORM["required"][lang]}</span>') if required else ""
    hid = hint_id or f"{name}-hint"
    described = f' aria-describedby="{hid} {name}-err"'
    need = " required" if required else ""
    if kind == "textarea":
        control = (f'<textarea class="input textarea" id="{name}" name="{name}"{need}'
                   f'{described} {attrs}></textarea>')
    else:
        control = f'<input class="input" id="{name}" name="{name}"{need}{described} {attrs}>'
    return (f'<div class="field">\n<label class="field-label" for="{name}">{label}{req}</label>\n'
            f'<p class="field-hint" id="{hid}">{hint}</p>\n{control}\n'
            f'<p class="field-err" id="{name}-err" data-err-for="{name}"></p>\n</div>')


def discord_link(lang, return_path):
    """The Discord account, linked through Discord. Optional: the Raye account
    is the only required identity. The typed field stays hidden: the script
    shows it only when the server has no Discord sign-in configured."""
    f = J.FORM
    start = "/api/oauth/discord/start?return=" + return_path
    req = (f' <span class="req-mark" aria-hidden="true">*</span>'
           f'<span class="visually-hidden"> {f["required"][lang]}</span>')
    return (f'<div class="field discord-link" data-discord-link>\n'
            f'<p class="field-label" id="discord-label">{f["discord_account"][lang]}{req}</p>\n'
            f'<p class="field-hint" id="discord-link-hint">{f["discord_link_hint"][lang]}</p>\n'
            f'<div class="link-row">\n'
            f'<p class="discord-status" id="discord-status" role="status" aria-live="polite" '
            f'data-connected="{f["discord_connected"][lang]}" data-none="{f["discord_none"][lang]}" '
            f'data-failed="{f["discord_failed"][lang]}">{f["discord_none"][lang]}</p>\n'
            f'<p><a class="btn btn-quiet btn-small" id="discord-connect" href="{start}" '
            f'data-change="{f["discord_change"][lang]}" aria-describedby="discord-link-hint '
            f'discord-err">{f["discord_connect"][lang]}</a></p>\n</div>\n'
            f'<div data-discord-typed hidden>\n'
            f'<label class="field-label" for="discord">{f["discord"][lang]}</label>\n'
            f'<input class="input" id="discord" name="discord" aria-describedby="discord-hint '
            f'discord-err" type="text" autocomplete="off" maxlength="37" spellcheck="false" '
            f'autocapitalize="off">\n'
            f'<p class="field-hint" id="discord-hint">{f["discord_hint"][lang]}</p>\n</div>\n'
            f'<p class="field-err" id="discord-err" data-err-for="discord"></p>\n</div>')


def github_link(lang, return_path, hint):
    """The GitHub account, connected through GitHub like Discord. The typed field shows
    only when the server does not ask for the connection (script), or without script."""
    f = J.FORM
    start = "/api/oauth/github/start?return=" + return_path
    req = (f' <span class="req-mark" aria-hidden="true">*</span>'
           f'<span class="visually-hidden"> {f["required"][lang]}</span>')
    attrs = 'type="text" maxlength="100" autocomplete="off" spellcheck="false" autocapitalize="off"'
    return (f'<div class="field discord-link" data-github-link>\n'
            f'<p class="field-label">{f["github"][lang]}{req}</p>\n'
            f'<p class="field-hint" id="github-link-hint">{hint[lang]}</p>\n'
            f'<div class="link-row">\n'
            f'<p class="discord-status" id="github-status" role="status" aria-live="polite" '
            f'data-connected="{f["discord_connected"][lang]}" '
            f'data-failed="{f["github_failed"][lang]}">{f["discord_none"][lang]}</p>\n'
            f'<p><a class="btn btn-quiet btn-small" id="github-connect" href="{start}" '
            f'data-change="{f["discord_change"][lang]}" aria-describedby="github-link-hint '
            f'github-err">{f["github_connect"][lang]}</a></p>\n</div>\n'
            f'<div data-github-typed hidden>\n'
            f'<label class="field-label" for="github">{f["github_name"][lang]}</label>\n'
            f'<input class="input" id="github" name="github" disabled aria-describedby="github-hint '
            f'github-err" {attrs}>\n'
            f'<p class="field-hint" id="github-hint">{f["github_name_hint"][lang]}</p>\n</div>\n'
            f'<noscript><label class="field-label" for="github-plain">'
            f'{f["github_name_noscript"][lang]}</label>\n'
            f'<input class="input" id="github-plain" name="github" {attrs}></noscript>\n'
            f'<p class="field-err" id="github-err" data-err-for="github"></p>\n</div>')


def account_link(lang, return_path):
    """The Raye account, detected by email and linked via account.rayelinux.com.
    Keeps the standard #email input + label so validation and fallback work cleanly."""
    f = J.FORM
    signin = "/api/site/auth/start?return=" + return_path
    signup = signin + "&amp;screen=signup"
    req = (f' <span class="req-mark" aria-hidden="true">*</span>'
           f'<span class="visually-hidden"> {f["required"][lang]}</span>')
    return (f'<div class="field account-link" data-account-link data-return="{return_path}" '
            f'data-lang="{lang}">\n'
            f'<label class="field-label" for="email">{f["email"][lang]}{req}</label>\n'
            f'<p class="field-hint" id="email-hint">{f["email_hint"][lang]}</p>\n'
            f'<div class="account-email-row">\n'
            f'<input class="input" id="email" name="email" required '
            f'aria-describedby="email-hint email-err" type="email" inputmode="email" '
            f'autocomplete="email" maxlength="254" spellcheck="false" autocapitalize="off">\n'
            f'<button class="btn btn-quiet btn-small" type="button" id="account-check">'
            f'{f["account_check"][lang]}</button>\n'
            f'</div>\n'
            f'<p class="form-note account-note">{f["accounts"][lang]}</p>\n'
            f'<p class="account-status" id="account-status" role="status" aria-live="polite" '
            f'data-none="{f["account_none"][lang]}" '
            f'data-linked="{f["account_linked"][lang]}" '
            f'data-linked-short="{f["account_linked_short"][lang]}" '
            f'data-checking="{f["account_checking"][lang]}" '
            f'data-need-discord="{f["account_need_discord"][lang]}" '
            f'data-failed="{f["account_check_failed"][lang]}">{f["account_none"][lang]}</p>\n'
            f'<div class="account-prompt" id="account-prompt" '
            f'data-exists="{f["account_exists"][lang]}" '
            f'data-missing="{f["account_missing"][lang]}" '
            f'data-unknown="{f["account_unknown"][lang]}">\n'
            f'<p class="account-prompt-msg" id="account-prompt-msg">{f["account_unknown"][lang]}</p>\n'
            f'<div class="account-actions">\n'
            f'<a class="btn btn-quiet btn-small" id="account-connect" href="{signin}" '
            f'data-base="{signin}">{f["account_connect"][lang]}</a>\n'
            f'<a class="btn btn-quiet btn-small" id="account-create" href="{signup}" '
            f'data-base="{signup}">{f["account_create"][lang]}</a>\n'
            f'<button class="btn btn-quiet btn-small" type="button" id="account-change" hidden>'
            f'{f["account_change"][lang]}</button>\n'
            f'</div>\n'
            f'</div>\n'
            f'<p class="field-err" id="email-err" data-err-for="email"></p>\n</div>')


def step(number, key, title, *blocks):
    return (f'<section class="step" aria-labelledby="step-{key}">\n'
            f'<h3 class="step-title" id="step-{key}"><span class="step-num" aria-hidden="true">'
            f'{number}</span>{title}</h3>\n' + "\n".join(blocks) + '\n</section>')


def apply_form(site, lang, role):
    f = J.FORM
    privacy = (f'<a href="{site.path("privacy", lang)}#applications">'
               f'{f["privacy_link"][lang]}</a>')
    return_path = site.path(J.ROLES[role]["page"], lang)
    langs_label = f["languages_tr"][lang] if role == "translator" else f["languages"][lang]
    skills_label, skills_hint = f["role_skills"].get(role) or f["role_skills"]["tester"]
    github_hint = f["github_tr"] if role == "translator" else f["github_hint"]
    parts = [
        f'<input type="hidden" name="role" value="{role}">',
        f'<input type="hidden" name="lang" value="{lang}">',
        step(1, "discord", f["step_discord"][lang], discord_link(lang, return_path) + "\n" +
             field("community", f["community"][lang], f["community_hint"][lang], lang,
                   attrs='type="text" autocomplete="off" maxlength="40" spellcheck="false" autocapitalize="off"')),
        step(2, "account", f["step_account"][lang], account_link(lang, return_path)),
        step(3, "about", f["step_about"][lang],
            field("languages", langs_label, f["languages_hint"][lang], lang,
                  required=role == "translator", attrs='type="text" maxlength="120"'),
            field("skills", skills_label[lang], skills_hint[lang], lang, kind="textarea",
                  required=role in SKILLS_REQUIRED, attrs='rows="3" maxlength="600"'),
            *([github_link(lang, return_path, github_hint)] if role in GITHUB_REQUIRED else []),
            *([field("links", f["links"][lang], f["role_links"][role][lang], lang, kind="textarea",
                     required=True,
                     attrs='rows="2" maxlength="600" spellcheck="false" autocapitalize="off"')]
              if role in LINKS_REQUIRED else []),
            field("why", f["why"][lang], f["why_hint"][lang], lang, kind="textarea", required=True,
                  attrs='rows="5" minlength="30" maxlength="1500"')),
        f'<div class="checks">\n<label class="check"><input type="checkbox" name="consent" '
        f'value="on" required aria-describedby="consent-err">\n<span><span class="req">'
        f'{f["consent"][lang].format(privacy=privacy)}</span> {f["required"][lang]}</span>'
        f'</label>\n<p class="field-err" id="consent-err" data-err-for="consent"></p>\n'
        f'<label class="check"><input type="checkbox" name="verify_consent" value="on" required '
        f'aria-describedby="verify-consent-err">\n<span><span class="req">'
        f'{f["verify_consent"][lang].format(privacy=privacy)}</span> {f["required"][lang]}</span>'
        f'</label>\n<p class="field-err" id="verify-consent-err" '
        f'data-err-for="verify_consent"></p>\n</div>',
        f'<div class="hp" aria-hidden="true"><label for="website">{f["hp"][lang]}</label>\n'
        f'<input id="website" name="website" type="text" tabindex="-1" autocomplete="off"></div>',
        f'<div class="form-actions">\n<button class="btn btn-accent" type="submit" '
        f'data-sending="{f["sending"][lang]}">{f["send"][lang]}</button>\n</div>',
        f'<p class="form-msg" id="join-msg" role="status" aria-live="polite" '
        f'data-failed="{f["failed"][lang]}" data-ref="{f["reference"][lang]}"></p>',
    ]
    body = "\n".join(parts)
    return (f'<section class="apply card" id="apply" aria-labelledby="apply-title" '
            f'tabindex="-1">\n<h2 id="apply-title">{f["title"][lang]}</h2>\n'
            f'<p class="hint">{f["intro"][lang]}</p>\n'
            f'<form class="join-form" id="join-form" method="post" action="/api/join" '
            f'novalidate data-done="{f["done"][lang]}">\n{body}\n</form>\n</section>')


def role_page(site, lang, role):
    r, ui = J.ROLES[role], J.ROLE_UI
    key = r["page"]
    glance = "\n".join(f"<div>\n<dt>{t(site, k, lang)}</dt>\n<dd>{t(site, v, lang)}</dd>\n</div>"
                       for k, v in r["at"])
    means = "\n".join(f"<li>{t(site, x, lang)}</li>" for x in r["means"])
    expect = "\n".join(f"<li>{t(site, x, lang)}</li>" for x in r["expect"])
    main = f"""{head_block(site, J.JOIN['eyebrow'][lang], site.name(key, lang),
                           t(site, r['lede'], lang), lang, crumbs=['join'], here=key)}
<div class="article">
<dl class="glance" aria-label="{ui['at'][lang]}">
{glance}
</dl>
<p class="hero-actions"><a class="btn btn-accent" href="#apply">{ui['apply'][lang]}</a></p>
<h2 id="means">{ui['means'][lang]}</h2>
<ul class="text-list">
{means}
</ul>
<h2 id="expect">{ui['expect'][lang]}</h2>
<ul class="text-list">
{expect}
</ul>
<p class="approval">{ui['approval'][lang]}</p>
{apply_form(site, lang, role)}
</div>
<nav class="next wrap" aria-label="{ui['all_roles'][lang]}">
<a href="{site.path('join', lang)}"><span>{J.JOIN['eyebrow'][lang]}</span><strong>{ui['all_roles'][lang]}</strong></a>
</nav>"""
    title = f"{site.name(key, lang)} · Raye Linux"
    return site.page(lang, key, title, t(site, r["summary"], lang), main, scripts=("v1.js",))


def team(site, lang):
    copy = J.TEAM
    name = site.name("team", lang)
    description = t(site, copy["description"], lang)
    groups = "\n".join(
        f'<section hidden data-team-group="{key}" aria-labelledby="group-{key}">\n'
        f'<h2 id="group-{key}">{label[lang]}</h2>\n<ul class="team-members"></ul>\n</section>'
        for key, label in copy["groups"].items())
    main = f"""{head_block(site, "", name, description, lang, crumbs=['community'], here='team', wide=True)}
<div class="article wide" data-team>
<p data-team-status role="status" data-empty="{copy['empty'][lang]}"
   data-unavailable="{copy['unavailable'][lang]}">{copy['loading'][lang]}</p>
<noscript><p>{copy['unavailable'][lang]}</p></noscript>
{groups}
</div>"""
    return site.page(lang, "team", f"{name} · Raye Linux", description, main,
                     scripts=("v1.js",))


# ---------------------------------------------------------------- community

def community(site, lang):
    c = J.COMMUNITY
    there = "\n".join(f"<div>\n<dt>{t(site, k, lang)}</dt>\n<dd>{t(site, v, lang)}</dd>\n</div>"
                      for k, v in c["there"])
    words = {"rules": f'<a href="{site.path("rules", lang)}">{c["rules_word"][lang]}</a>',
             "join": f'<a href="{site.path("join", lang)}">{c["join_word"][lang]}</a>'}
    privacy = f'<a href="{site.path("privacy", lang)}#raye-community">{c["privacy_word"][lang]}</a>'
    main = f"""{head_block(site, c['eyebrow'][lang], c['h1'][lang], t(site, c['lede'], lang), lang)}
<div class="article">
<section class="live card" aria-labelledby="live-title" data-community>
<div class="live-head">
<img src="/assets/raye-mark.svg" alt="" width="44" height="44">
<div>
<p class="live-label" id="live-title">{c['live_label'][lang]}</p>
<p class="live-name">Raye Linux</p>
</div>
</div>
<p class="live-numbers" aria-live="polite">
<span class="live-wait" data-live-wait>{c['live_wait'][lang]}</span>
<span class="live-count" data-live-count hidden><strong data-members></strong> {c['members'][lang]}</span>
<span class="live-count live-online" data-live-count hidden><span class="dot" aria-hidden="true"></span><strong data-online></strong> {c['online'][lang]}</span>
</p>
<p><a class="btn btn-accent" href="{site.b.DISCORD}" rel="noopener">{c['join'][lang]}</a></p>
<p class="small">{c['privacy'][lang]}</p>
</section>
<h2 id="there">{c['there_title'][lang]}</h2>
<dl class="keys feature-keys">
{there}
</dl>
<h2 id="chat">{c['chat_title'][lang]}</h2>
<p>{c['chat'][lang].format(privacy=privacy)}</p>
<p><a class="btn btn-quiet" href="{site.b.COMMUNITY_CHAT}" rel="noopener">{c['chat_go'][lang]}</a></p>
<h2 id="further">{c['help_title'][lang]}</h2>
<p>{c['help'][lang].format(**words)}</p>
</div>"""
    title = f"{site.name('community', lang)} · Raye Linux"
    return site.page(lang, "community", title, t(site, c["description"], lang), main,
                     scripts=("v1.js",))


def rules(site, lang):
    r = J.RULES
    items = "\n".join(f"<li>\n<h3>{t(site, h, lang)}</h3>\n<p>{t(site, p, lang)}</p>\n</li>"
                      for h, p in r["rules"])
    mod = "\n".join(f"<li>{t(site, x, lang)}</li>" for x in r["mod"])
    main = f"""{head_block(site, r['eyebrow'][lang], r['h1'][lang], t(site, r['lede'], lang), lang,
                           crumbs=['community'], here='rules')}
<div class="article">
<ol class="step-list rules-list">
{items}
</ol>
<h2 id="moderators">{r['mod_title'][lang]}</h2>
<ul class="text-list">
{mod}
</ul>
<h2 id="appeal">{r['appeal_title'][lang]}</h2>
<p>{r['appeal'][lang]}</p>
</div>"""
    title = f"{r['h1'][lang]} · Raye Linux"
    return site.page(lang, "rules", title, t(site, r["description"], lang), main)


def people_band(site, lang):
    """The end of the home page: the community and the open roles."""
    c, j = J.COMMUNITY, J.JOIN
    return f"""<section class="people wrap" aria-labelledby="people-title">
<h2 id="people-title" class="visually-hidden">{c['eyebrow'][lang]}</h2>
<div class="people-grid">
<a class="people-card" href="{site.path('community', lang)}">
<span class="eyebrow">{c['eyebrow'][lang]}</span>
<strong>{c['h1'][lang]}</strong>
<span>{t(site, c['lede'], lang)}</span>
<span class="role-more">{site.name('community', lang)}{ARROW}</span>
</a>
<a class="people-card" href="{site.path('join', lang)}">
<span class="eyebrow">{j['eyebrow'][lang]}</span>
<strong>{j['h1'][lang]}</strong>
<span>{t(site, j['lede'], lang)}</span>
<span class="role-more">{site.name('join', lang)}{ARROW}</span>
</a>
</div>
</section>"""


# ---------------------------------------------------------------- legal

LEGAL_EYEBROW = {"fr": "Légal", "en": "Legal"}
LEGAL_DESCRIPTION = {
    "privacy": {"fr": "Ce que rayelinux.com et Raye Linux gardent sur vous : candidatures, liste "
                      "de courriels, rapports de bogue. Combien de temps, et vos droits.",
                "en": "What rayelinux.com and Raye Linux keep about you: applications, mailing "
                      "list, bug reports. How long, and your rights."},
    "terms": {"fr": "Les conditions d'utilisation du site, du logiciel Raye Linux, de la "
                    "communauté et des rôles de l'équipe.",
              "en": "The terms of use of the site, the Raye Linux software, the community and "
                    "the team roles."},
    "cookies": {"fr": "Les témoins (cookies) et le stockage local de rayelinux.com : aucun "
                      "aujourd'hui, sauf votre langue si vous la choisissez.",
                "en": "The cookies and local storage of rayelinux.com: none today, except "
                      "your language if you pick one."},
    "betaterms": {"fr": "Les conditions pour tester les bêtas de Raye Linux : ce qu'une bêta "
                        "peut faire, ce que nous demandons, et comment partir.",
                  "en": "The terms for testing Raye Linux betas: what a beta can do, what we "
                        "ask, and how to leave."},
    "notice": {"fr": "Qui publie rayelinux.com, où il est hébergé et comment signaler un "
                     "problème.",
               "en": "Who publishes rayelinux.com, where it is hosted and how to report a "
                     "problem."},
    "licenses": {"fr": "Les licences des composants de Raye Linux, et les marques.",
                 "en": "The licenses of Raye Linux's parts, and the trademarks."},
}


def legal_paths(site, lang):
    keys = ("privacy", "terms", "cookies", "notice", "licenses", "download", "betaterms", "rules", "join",
            "community")
    return {k: site.path(k, lang) for k in keys}


def legal(site, lang, key):
    paths = legal_paths(site, lang)
    if key in LV.PAGES:
        sections, summary = LV.PAGES[key]
        updated = LV.PRIVACY_UPDATED if key == "privacy" else LV.UPDATED
        inner = legal_text.render(sections, summary, lang, paths, updated=updated,
                                  version=LV.VERSION, words=LV.WORDS, note=LV.DRAFT)
        title = (LV.TITLES.get(key) or legal_text.TITLES[key])[lang]
    else:
        inner = legal_text.body(key, lang, paths)
        title = legal_text.TITLES[key][lang]
    main = f"""<header class="page-head">
<p class="eyebrow">{LEGAL_EYEBROW[lang]}</p>
<h1>{title}</h1>
</header>
<div class="article prose-v1 legal-v1">
{inner.strip()}
</div>"""
    return site.page(lang, key, f"{title} · Raye Linux", LEGAL_DESCRIPTION[key][lang], main)


# ---------------------------------------------------------------- shared pages

def roadmap_words(page, lang):
    for old, new in J.ROADMAP_V1_WORDS[lang]:
        if old not in page:
            raise SystemExit("site_v1_join_text.ROADMAP_V1_WORDS: %r is no longer on the "
                             "roadmap; remove or update it" % old)
        page = page.replace(old, new)
    return page


def borrowed(site, lang, key, html_page, description):
    """A live-site page (roadmap, source) in the V1 shell: its <main> is
    taken as it is, so the list it shows is built in one place only."""
    m = re.search(r'<main id="main"( class="[^"]*")?>\n(.*)\n</main>', html_page, re.S)
    inner = m.group(2)
    # the live pages carry their own heading levels and classes; the V1 shell
    # gives them a reading width instead of a card
    inner = inner.replace('<article class="prose card">', '<article class="prose-v1 borrowed">')
    cls = m.group(1) or ""
    title = re.search(r"<title>([^<]*)</title>", html_page).group(1)
    main = f'<div class="borrowed-wrap"><div{cls}>\n{inner}\n</div></div>'
    return site.page(lang, key, title, description, main)
