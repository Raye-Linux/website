"""Small result pages served by the backend (signup without script,
confirmation, unsubscribe). Same look as the static site, no script."""

import html

OTHER = {"fr": "en", "en": "fr"}

MESSAGES = {
    "subscribed": {
        "fr": ("Vérifiez votre boîte de réception",
               "Si l'adresse est valide, un courriel de confirmation est en route. "
               "Cliquez sur le lien qu'il contient pour finaliser l'inscription. "
               "Rien reçu d'ici quelques minutes ? Regardez dans les indésirables."),
        "en": ("Check your inbox",
               "If the address is valid, a confirmation email is on its way. "
               "Click the link inside to finish signing up. Nothing after a few "
               "minutes? Have a look in your spam folder."),
    },
    "bad_email": {
        "fr": ("Cette adresse ne semble pas valide",
               "Vérifiez l'adresse courriel saisie, puis réessayez."),
        "en": ("That address doesn't look right",
               "Check the email address you typed, then try again."),
    },
    "no_consent": {
        "fr": ("Il manque votre accord",
               "Cochez la case pour accepter de recevoir un courriel au lancement, "
               "puis réessayez."),
        "en": ("We need your consent",
               "Tick the box to agree to get an email at launch, then try again."),
    },
    "rate": {
        "fr": ("Un instant",
               "Trop de demandes en peu de temps. Réessayez un peu plus tard."),
        "en": ("Hold on",
               "Too many requests in a short time. Please try again a little later."),
    },
    "confirm_ask": {
        "fr": ("Confirmez votre inscription",
               "En confirmant, vous acceptez de recevoir un seul courriel, au lancement "
               "de Raye Linux. Vous pourrez vous désabonner en un clic."),
        "en": ("Confirm your signup",
               "By confirming, you agree to get one email, when Raye Linux launches. "
               "You can unsubscribe in one click."),
    },
    "confirmed": {
        "fr": ("C'est confirmé, vous êtes sur la liste",
               "Merci ! Nous vous écrirons quand Raye Linux sera prêt. Chaque "
               "courriel contient un lien pour vous désabonner."),
        "en": ("You're on the list",
               "Thank you! We'll write to you when Raye Linux is ready. Every "
               "email has a link to unsubscribe."),
    },
    "confirm_already": {
        "fr": ("Adresse déjà confirmée",
               "Votre adresse est déjà sur la liste. Rien d'autre à faire."),
        "en": ("Address already confirmed",
               "Your address is already on the list. Nothing else to do."),
    },
    "confirm_expired": {
        "fr": ("Ce lien a expiré",
               "Les liens de confirmation sont valables 48 heures. Inscrivez-vous "
               "de nouveau pour en recevoir un autre."),
        "en": ("This link has expired",
               "Confirmation links work for 48 hours. Sign up again to get a new one."),
    },
    "invalid": {
        "fr": ("Ce lien ne fonctionne pas",
               "Il est incomplet, expiré ou a déjà été remplacé par un plus récent. "
               "Copiez le lien en entier depuis le courriel, ou inscrivez-vous de nouveau."),
        "en": ("This link doesn't work",
               "It is incomplete, expired or was replaced by a newer one. Copy the "
               "whole link from the email, or sign up again."),
    },
    "unsub_ask": {
        "fr": ("Se désabonner",
               "Vous ne recevrez plus aucun courriel de Raye Linux."),
        "en": ("Unsubscribe",
               "You will not get any more emails from Raye Linux."),
    },
    "unsub_done": {
        "fr": ("Vous êtes désabonné",
               "C'est fait : vous ne recevrez plus de courriels de Raye Linux. "
               "Votre adresse sera effacée sous 30 jours."),
        "en": ("You're unsubscribed",
               "Done: you won't get any more emails from Raye Linux. Your address "
               "will be deleted within 30 days."),
    },
    "unsub_already": {
        "fr": ("Vous êtes déjà désabonné",
               "Cette adresse ne reçoit plus de courriels de Raye Linux."),
        "en": ("You're already unsubscribed",
               "This address no longer gets emails from Raye Linux."),
    },
    "join_ok": {
        "fr": ("Candidature envoyée",
               "Merci ! La Raye Team lit chaque candidature et vous répond sur Discord ou par "
               "courriel. Rien d'autre à faire pour l'instant."),
        "en": ("Application sent",
               "Thank you! The Raye Team reads every application and answers you on Discord "
               "or by email. Nothing else to do for now."),
    },
    "join_error": {
        "fr": ("Il manque quelque chose",
               "Revenez au formulaire et vérifiez l'adresse courriel, le nom Discord, le texte "
               "(30 caractères au moins) et la case d'accord."),
        "en": ("Something is missing",
               "Go back to the form and check the email address, the Discord name, the text "
               "(30 characters at least) and the consent box."),
    },
    "join_github_link": {
        "fr": ("Connectez votre compte GitHub",
               "Ce rôle demande un compte GitHub. Revenez au formulaire, utilisez le bouton "
               "« Connecter GitHub », puis envoyez votre candidature."),
        "en": ("Connect your GitHub account",
               "This role needs a GitHub account. Go back to the form, use the "
               "\u201cConnect GitHub\u201d button, then send your application."),
    },
    "join_github_taken": {
        "fr": ("Ce compte GitHub est déjà lié",
               "Il est lié à un autre membre de l'équipe. Revenez au formulaire et connectez le "
               "vôtre. Si c'est une erreur, écrivez à bonjour@rayelinux.com."),
        "en": ("This GitHub account is already linked",
               "It is linked to another member of the team. Go back to the form and connect your "
               "own. If this is a mistake, write to bonjour@rayelinux.com."),
    },
    "join_rate": {
        "fr": ("Un instant",
               "Trop de candidatures en peu de temps. Réessayez dans une heure."),
        "en": ("Hold on",
               "Too many applications in a short time. Please try again in an hour."),
    },
    "not_found": {
        "fr": ("Page introuvable", "Cette adresse n'existe pas sur le site."),
        "en": ("Page not found", "This address does not exist on the site."),
    },
}

BUTTONS = {
    "confirm_ask": {"fr": "Confirmer mon adresse", "en": "Confirm my address"},
    "unsub_ask": {"fr": "Me désabonner", "en": "Unsubscribe me"},
}

NEWS = {
    "fr": "Envoyez-moi aussi, de temps en temps, quelques nouvelles du projet (facultatif).",
    "en": "Also send me a bit of project news now and then (optional).",
}

# the V1 site has its French home at the root
HOME = {"fr": ("/", "Retour à l'accueil"), "en": ("/en/", "Back to the home page")}
BRAND_ALT = {"fr": "Raye Linux, accueil", "en": "Raye Linux, home"}


def _t(text: str) -> str:
    """Escape for a text node; apostrophes stay readable."""
    return html.escape(text, quote=False)


def _block(kind: str, lang: str, form_action: str | None, token: str | None) -> str:
    title, text = MESSAGES[kind][lang]
    parts = [f'<section class="result-block" lang="{lang}">',
             f"<h1>{_t(title)}</h1>", f"<p>{_t(text)}</p>"]
    if form_action and token:
        parts.append(f'<form method="post" action="{html.escape(form_action)}">'
                     f'<input type="hidden" name="t" value="{html.escape(token)}">')
        if kind == "confirm_ask":
            # the only place the news choice is made, unticked to start with
            parts.append('<label class="check"><input type="checkbox" name="news" value="on">'
                         f"<span>{_t(NEWS[lang])}</span></label>")
        parts.append(f'<button class="btn btn-accent" type="submit">'
                     f"{_t(BUTTONS[kind][lang])}</button></form>")
    href, label = HOME[lang]
    parts.append(f'<p class="result-home"><a href="{href}">{_t(label)}</a></p>')
    parts.append("</section>")
    return "".join(parts)


def render(kind: str, lang: str | None, form_action: str | None = None,
           token: str | None = None) -> str:
    """A page in the visitor's language. Without a known language (a link we
    could not match) both languages are shown, French first."""
    langs = [lang] if lang in OTHER else ["fr", "en"]
    title = MESSAGES[kind][langs[0]][0]
    blocks = "\n".join(_block(kind, l, form_action, token) for l in langs)
    return _shell(langs[0], title, blocks)


TASK = {
    "offered": {"fr": "Une tâche pour vous", "en": "A task for you"},
    "accepted": {"fr": "La tâche est à vous", "en": "The task is yours"},
    "declined": {"fr": "C'est noté, vous avez refusé", "en": "Noted, you declined"},
    "taken": {"fr": "Quelqu'un l'a déjà prise", "en": "Someone already took it"},
    "busy": {"fr": "Tu as déjà une tâche en cours", "en": "You already have a task in progress"},
    "closed": {"fr": "Cette tâche est fermée", "en": "This task is closed"},
    "invalid": {"fr": "Lien inconnu", "en": "Unknown link"},
    "done": {"fr": "Tâche terminée", "en": "Task done"},
    "proof_approved": {"fr": "Preuve validée", "en": "Proof accepted"},
    "proof_review": {"fr": "Preuve reçue, l'équipe la regarde", "en": "Proof received, staff will look"},
    "proof_rejected": {"fr": "Preuve à corriger", "en": "Proof needs fixes"},
    "proof_penalized": {"fr": "Preuve refusée", "en": "Proof refused"},
    "proof_error": {"fr": "Preuve incomplète", "en": "Proof not accepted"},
}
PROOF_RULES = {
    "fr": "Pour dire qu'une tâche est faite, il faut une preuve : un lien (pull request ou commit "
          "GitHub, message Discord, page de traduction…) ou une capture d'écran, plus un court "
          "texte. Une IA locale de Raye la compare à la tâche, sans rien envoyer à l'extérieur. "
          "Sûre que c'est fait : les points sont ajoutés. Pas sûre : l'équipe regarde. Fausse "
          "preuve vérifiée (travail de quelqu'un d'autre, page qui n'existe pas…) : des points sont "
          "retirés. Vous pouvez contester : l'équipe annule la pénalité en un clic.",
    "en": "To say a task is done you need a proof: a link (GitHub pull request or commit, Discord "
          "message, translation page…) or a screenshot, plus a short text. Raye's local AI compares "
          "it to the task and nothing is sent outside. Sure it is done: the points are added. Not "
          "sure: staff look at it. A verified fake (someone else's work, a page that does not "
          "exist…): points are removed. You can contest: staff undo the penalty in one click.",
}
PROOF_LABELS = {
    "link": {"fr": "Lien de la preuve (https://…)", "en": "Link to the proof (https://…)"},
    "shot": {"fr": "ou une capture d'écran (PNG, JPEG ou WebP, 2 Mo)", "en": "or a screenshot (PNG, JPEG or WebP, 2 MB)"},
    "text": {"fr": "Ce que vous avez fait (10 caractères au moins)", "en": "What you did (10 characters at least)"},
    "send": {"fr": "Envoyer la preuve", "en": "Send the proof"},
}
PROOF_RESULT = {
    "approved": {"fr": "L'IA a vérifié votre preuve : la tâche est terminée et ses points sont ajoutés.",
                 "en": "The AI checked your proof: the task is done and its points are added."},
    "review": {"fr": "L'IA n'est pas sûre (ou n'a pas pu vérifier) : l'équipe regarde votre preuve. Aucun point n'est retiré.",
               "en": "The AI is not sure (or could not check): staff will look at your proof. No point is removed."},
    "rejected": {"fr": "Lio (l'IA) a vérifié votre preuve et la tâche n'est pas encore complète ou ne correspond pas. Corrigez ce qui manque et renvoyez votre preuve (aucun point n'est retiré).",
                 "en": "Lio (AI) checked your proof and the task is not complete yet or does not match. Fix what is missing and submit again (no points removed)."},
    "penalized": {"fr": "La preuve a été vérifiée et ne correspond pas à votre travail : des points ont été retirés. Si c'est une erreur, écrivez à l'équipe : elle peut annuler.",
                  "en": "The proof was checked and is not your work: points were removed. If this is a mistake, write to the team: they can undo it."},
    "no_proof": {"fr": "Il faut un lien ou une capture d'écran.", "en": "A link or a screenshot is needed."},
    "text": {"fr": "Le texte doit faire entre 10 et 1000 caractères.", "en": "The text must be 10 to 1000 characters."},
    "link": {"fr": "Le lien doit être une adresse https://.", "en": "The link must be an https:// address."},
    "shot": {"fr": "La capture doit être une image PNG, JPEG ou WebP de 2 Mo au plus.", "en": "The screenshot must be a PNG, JPEG or WebP image of 2 MB at most."},
    "wait": {"fr": "Une preuve attend déjà l'équipe.", "en": "A proof is already waiting for staff."},
    "attempts": {"fr": "Trop d'essais pour cette tâche : écrivez à l'équipe.", "en": "Too many tries for this task: write to the team."},
    "state": {"fr": "Cette tâche n'accepte plus de preuve.", "en": "This task no longer takes a proof."},
    "offer": {"fr": "Ce lien ne peut pas envoyer de preuve.", "en": "This link cannot send a proof."},
}
TASK_TEXT = {
    "offered": {"fr": "La première personne qui accepte prend la tâche.",
                "en": "The first person who accepts takes the task."},
    "accepted": {"fr": "Merci ! Quand elle sera finie, envoyez votre preuve ci-dessous : "
                       "ses points s'ajouteront à votre Trust Score.",
                 "en": "Thank you! When it is done, send your proof below: its points "
                       "will be added to your Trust Score."},
    "declined": {"fr": "Pas de souci. D'autres tâches viendront.",
                 "en": "No problem. Other tasks will come."},
    "taken": {"fr": "Merci quand même ! D'autres tâches viendront.",
              "en": "Thanks anyway! Other tasks will come."},
    "busy": {"fr": "Termine d'abord ta tâche en cours, puis reviens accepter celle-ci si elle est encore libre.",
             "en": "Finish the task you already have first, then come back and accept this one if it is still free."},
    "closed": {"fr": "L'équipe l'a retirée. Rien d'autre à faire.",
               "en": "The team withdrew it. Nothing else to do."},
    "invalid": {"fr": "Ce lien ne correspond à aucune tâche.",
                "en": "This link does not match any task."},
    "done": {"fr": "Cette tâche est terminée. Merci !", "en": "This task is done. Thank you!"},
    "proof_approved": {"fr": "", "en": ""}, "proof_review": {"fr": "", "en": ""},
    "proof_rejected": {"fr": "", "en": ""}, "proof_penalized": {"fr": "", "en": ""}, "proof_error": {"fr": "", "en": ""},
}
TASK_BUTTONS = {"accept": {"fr": "Accepter", "en": "Accept"},
                "decline": {"fr": "Refuser", "en": "Decline"}}
TASK_POINTS = {"fr": "%d points", "en": "%d points"}


READ_FIRST = {"fr": "Lisez toute la description jusqu'en bas : le bouton Accepter s'active ensuite.",
              "en": "Read the whole description down to here: the Accept button unlocks afterwards."}


def render_task(state: str, task: dict | None, lang: str | None, token: str | None,
                proof_token: str | None = None, note: str | None = None) -> str:
    """The page behind a task link. The buttons only show while the offer is open;
    the proof form shows once the task is taken (proof_token), with the rules."""
    langs = [lang] if lang in OTHER else ["fr", "en"]
    blocks = []
    for l in langs:
        parts = [f'<section class="result-block" lang="{l}">', f"<h1>{_t(TASK[state][l])}</h1>"]
        if task and state != "invalid":
            parts.append(f"<h2>{_t(task['title'])}</h2>")
            parts.append(f"<p>{_t(TASK_POINTS[l] % task['points'])}</p>")
            if task.get("details"):
                paras = [x.strip() for x in task["details"].split("\n") if x.strip()]
                parts.append('<div class="task-details">'
                             + "".join(f"<p>{_t(x)}</p>" for x in paras) + "</div>")
        if TASK_TEXT[state][l]:
            parts.append(f"<p>{_t(TASK_TEXT[state][l])}</p>")
        if note:
            parts.append(f"<p><strong>{_t(PROOF_RESULT[note][l])}</strong></p>")
        if proof_token:
            parts.append(f"<p>{_t(PROOF_RULES[l])}</p>" + _proof_form(proof_token, l))
        if token:
            words = len((task or {}).get("details", "").split())
            secs = min(30, max(5, words // 4))
            parts.append(f'<p class="task-read-hint" data-read-seconds="{secs}">'
                         f"{_t(READ_FIRST[l])}</p><span id=\"task-end\"></span>")
            for answer, cls in (("accept", "btn btn-accent"), ("decline", "btn")):
                parts.append('<form method="post" action="/api/team/task">'
                             f'<input type="hidden" name="t" value="{html.escape(token)}">'
                             f'<input type="hidden" name="answer" value="{answer}">'
                             f'<button class="{cls}" type="submit">'
                             f"{_t(TASK_BUTTONS[answer][l])}</button></form>")
        parts.append("</section>")
        blocks.append("".join(parts))
    if token:
        blocks.append('<script src="/assets/task-read.js" defer></script>')
    return _shell(langs[0], TASK[state][langs[0]], "\n".join(blocks))


VERIFY = {
    "fr": {"title": "Confirmer votre candidature", "code": "Votre code à usage unique :",
           "how": "Mettez-le dans un fichier, une balise meta (name=\"raye-verify\"), un README ou un gist, "
                  "ou un enregistrement DNS TXT, puis indiquez la page ci-dessous.",
           "url": "Page où se trouve le code (https, facultatif)", "go": "Vérifier maintenant",
           "verified": "Merci : le code a été trouvé, votre candidature est confirmée.",
           "pending": "Le code n'a pas été trouvé pour l'instant. Réessayez après l'avoir ajouté.",
           "expired": "Ce code a expiré : une personne de l'équipe lira votre candidature.",
           "invalid": "Lien invalide."},
    "en": {"title": "Confirm your application", "code": "Your one-time code:",
           "how": "Put it in a file, a meta tag (name=\"raye-verify\"), a README or gist, or a DNS TXT "
                  "record, then give the page below.",
           "url": "Page where the code is (https, optional)", "go": "Check now",
           "verified": "Thank you: the code was found, your application is confirmed.",
           "pending": "The code was not found yet. Try again after adding it.",
           "expired": "This code expired: a person from the team will read your application.",
           "invalid": "Invalid link."}}


def render_verify(view, ref=None, state=None):
    """The follow-up page of an ownership challenge; view None = a bad link."""
    lang = view["lang"] if view and view.get("lang") in VERIFY else "en"
    t = VERIFY[lang]
    parts = [f'<section class="result-block" lang="{lang}">', f"<h1>{_t(t['title'])}</h1>"]
    if view is None:
        parts.append(f"<p>{_t(t['invalid'])}</p>")
    else:
        shown = state or view["state"]
        if shown in t:
            parts.append(f"<p><strong>{_t(t[shown])}</strong></p>")
        if view["state"] == "pending" and shown != "verified":
            parts.append(f"<p>{_t(t['code'])} <code>{html.escape(view['code'])}</code></p><p>{_t(t['how'])}</p>"
                         '<form method="post" action="/api/team/verify">'
                         f'<input type="hidden" name="ref" value="{html.escape(ref or "")}">'
                         f'<input type="hidden" name="code" value="{html.escape(view["code"])}">'
                         f'<label>{_t(t["url"])}<input type="url" name="url" maxlength="300"></label>'
                         f'<button class="btn btn-accent" type="submit">{_t(t["go"])}</button></form>')
    parts.append("</section>")
    return _shell(lang, t["title"], "".join(parts))


def _proof_form(token: str, l: str) -> str:
    return ('<form method="post" action="/api/team/task/proof" enctype="multipart/form-data">'
            f'<input type="hidden" name="t" value="{html.escape(token)}">'
            f'<label>{_t(PROOF_LABELS["link"][l])}<input type="url" name="link" maxlength="300"></label>'
            f'<label>{_t(PROOF_LABELS["shot"][l])}<input type="file" name="shot" '
            'accept="image/png,image/jpeg,image/webp"></label>'
            f'<label>{_t(PROOF_LABELS["text"][l])}<textarea name="text" required minlength="10" '
            'maxlength="1000" rows="4"></textarea></label>'
            f'<button class="btn btn-accent" type="submit">{_t(PROOF_LABELS["send"][l])}</button></form>')


LINK_ACCOUNT_COPY = {
    "invalid": {
        "fr": ("Ce lien n'est plus valable",
               "Ce lien de liaison a expiré ou a déjà été utilisé. Demandez un nouveau lien à la Raye Team sur Discord ou par courriel."),
        "en": ("This link is no longer valid",
               "This account linking link has expired or was already used. Ask the Raye Team on Discord or by email for a new one."),
    },
    "ask": {
        "fr": ("Lier votre compte Raye à la Raye Team",
               "Facultatif : liez votre compte Raye à votre profil Raye Team."),
        "en": ("Link your Raye Account to the Raye Team",
               "Optional: connect your Raye Account to your Raye Team profile."),
    },
    "confirm": {
        "fr": ("Confirmer la liaison de votre compte Raye",
               "Vérifiez que c'est bien votre compte Raye, puis confirmez pour le lier à votre profil Raye Team."),
        "en": ("Confirm linking your Raye Account",
               "Check that this is your Raye Account, then confirm to link it to your Raye Team profile."),
    },
    "done": {
        "fr": ("Compte Raye lié !",
               "Votre compte Raye est maintenant lié à votre profil Raye Team. Vos badges et votre statut Raye Linux se synchroniseront automatiquement."),
        "en": ("Raye Account linked!",
               "Your Raye Account is now linked to your Raye Team profile. Your badges and Raye Linux status will sync automatically."),
    },
    "error": {
        "fr": ("Impossible de lier ce compte",
               "Ce compte Raye n'a pas pu être lié (il est peut-être déjà associé à un autre membre de l'équipe, ou votre session n'a pas d'adresse courriel vérifiée)."),
        "en": ("Could not link this account",
               "This Raye Account could not be linked (it may already be attached to another team member, or your session has no verified email address)."),
    },
}


def render_link_account(state: str, member: dict | None, account: dict | None,
                        lang: str | None, token: str | None,
                        email_changed: bool = False, error: str | None = None) -> str:
    """Self-service page (/api/team/link-account) for existing Raye Team members
    to connect an existing Raye Account (same or different email) or create one."""
    import urllib.parse
    l = lang if lang in OTHER else "en"
    title, lead = LINK_ACCOUNT_COPY[state][l]
    parts = [f'<section class="result-block" lang="{l}">', f"<h1>{_t(title)}</h1>", f"<p>{_t(lead)}</p>"]
    if member and state in ("ask", "confirm", "done", "error"):
        who_lbl = "Membre Raye Team" if l == "fr" else "Raye Team member"
        cur_email = member.get("email") or ("aucune adresse enregistrée" if l == "fr" else "no email on file")
        email_lbl = "Courriel au dossier" if l == "fr" else "Email on file"
        parts.append(f"<p><strong>{_t(who_lbl)} :</strong> @{_t(member['discord'])}<br>"
                     f"<strong>{_t(email_lbl)} :</strong> {_t(cur_email)}</p>")
    if state == "ask" and member:
        signin_url = "/api/site/auth/start?return=/api/team/link-account"
        signup_url = "/api/site/auth/start?return=/api/team/link-account&screen=signup"
        if member.get("email"):
            signup_url += "&email=" + urllib.parse.quote(member["email"], safe="")
        diff_note = (
            "Vous avez déjà créé un compte Raye (même avec une adresse courriel différente) ? "
            "Connectez-vous avec : votre courriel d'équipe sera automatiquement mis à jour."
            if l == "fr" else
            "Already created a Raye Account (even with a different email address)? "
            "Sign in with it: your team email will be updated automatically."
        )
        btn_existing = ("J'ai déjà un compte Raye — Connecter et choisir ce courriel"
                        if l == "fr" else "I already have a Raye Account — Connect & use its email")
        btn_new = ("Je n'ai pas encore de compte Raye — Créer mon compte"
                   if l == "fr" else "I don't have a Raye Account yet — Create one")
        parts.append(f"<p>{_t(diff_note)}</p>")
        parts.append(f'<p><a class="btn btn-accent" href="{html.escape(signin_url)}">{_t(btn_existing)}</a></p>')
        parts.append(f'<p><a class="btn" href="{html.escape(signup_url)}">{_t(btn_new)}</a></p>')
    elif state == "confirm" and member and account and token:
        acct_lbl = "Compte Raye connecté" if l == "fr" else "Signed-in Raye Account"
        acct_email = account.get("email") or ""
        parts.append(f"<p><strong>{_t(acct_lbl)} :</strong> {_t(account['name'])}"
                     + (f" ({_t(acct_email)})" if acct_email else "") + "</p>")
        if acct_email and member.get("email") and acct_email.lower() != member["email"].lower():
            upd = (f"Votre adresse courriel d'équipe sera mise à jour de {member['email']} vers {acct_email}."
                   if l == "fr" else
                   f"Your team email address will be updated from {member['email']} to {acct_email}.")
            parts.append(f"<p><strong>{_t(upd)}</strong></p>")
        elif acct_email and not member.get("email"):
            upd = (f"Votre adresse courriel d'équipe sera définie à {acct_email}."
                   if l == "fr" else
                   f"Your team email address will be set to {acct_email}.")
            parts.append(f"<p><strong>{_t(upd)}</strong></p>")
        confirm_lbl = "Confirmer et lier ce compte Raye" if l == "fr" else "Confirm and link this Raye Account"
        switch_lbl = "Utiliser un autre compte Raye" if l == "fr" else "Use a different Raye Account"
        parts.append('<form method="post" action="/api/team/link-account">'
                     f'<input type="hidden" name="t" value="{html.escape(token)}">'
                     '<input type="hidden" name="action" value="confirm">'
                     f'<button class="btn btn-accent" type="submit">{_t(confirm_lbl)}</button></form>')
        parts.append('<form method="post" action="/api/team/link-account">'
                     f'<input type="hidden" name="t" value="{html.escape(token)}">'
                     '<input type="hidden" name="action" value="switch">'
                     f'<button class="btn" type="submit">{_t(switch_lbl)}</button></form>')
    elif state == "done" and email_changed:
        note = ("Votre nouvelle adresse courriel a bien été enregistrée pour votre profil d'équipe."
                if l == "fr" else "Your new email address has been saved to your team profile.")
        parts.append(f"<p><strong>{_t(note)}</strong></p>")
    elif state == "error" and error == "account_in_use":
        note = ("Ce compte Raye est déjà lié à un autre membre actif de la Raye Team."
                if l == "fr" else "This Raye Account is already linked to another active Raye Team member.")
        parts.append(f"<p><strong>{_t(note)}</strong></p>")
    href, label = HOME[l]
    parts.append(f'<p class="result-home"><a href="{href}">{_t(label)}</a></p>')
    parts.append("</section>")
    return _shell(l, title, "".join(parts))


LINK_GITHUB_COPY = {
    "off": {"en": ("Not available right now", "Please try again later."),
            "fr": ("Pas disponible en ce moment", "Réessayez plus tard.")},
    "discord": {"en": ("Connect your GitHub account to the Raye Team",
                       "First sign in with the Discord account you use in the Raye Team."),
                "fr": ("Connecter votre compte GitHub à la Raye Team",
                       "Connectez-vous d'abord avec le compte Discord que vous utilisez dans la Raye Team.")},
    "unknown": {"en": ("This Discord account is not in the Raye Team",
                       "Use the account you have in the team. If this is the right one, write to "
                       "bonjour@rayelinux.com."),
                "fr": ("Ce compte Discord n'est pas dans la Raye Team",
                       "Utilisez celui que vous avez dans l'équipe. Si c'est le bon, écrivez à "
                       "bonjour@rayelinux.com.")},
    "github": {"en": ("Connect your GitHub account",
                      "Sign in with GitHub, so your work is counted as yours. No account yet? You can "
                      "create one on the same page. We only keep your username and its id."),
               "fr": ("Connecter votre compte GitHub",
                      "Connectez-vous avec GitHub, pour que votre travail soit compté à votre nom. Pas "
                      "encore de compte ? Vous pouvez en créer un sur la même page. Nous gardons "
                      "seulement votre nom d'utilisateur et son identifiant.")},
    "confirm": {"en": ("Is this your GitHub account?", "Check the name, then confirm."),
                "fr": ("Est-ce bien votre compte GitHub ?", "Vérifiez le nom, puis confirmez.")},
    "done": {"en": ("Your GitHub account is connected", "Nothing else to do. You can close this page."),
             "fr": ("Votre compte GitHub est connecté", "Rien d'autre à faire. Vous pouvez fermer cette page.")},
    "taken": {"en": ("This GitHub account is already linked",
                     "It is linked to another member of the team. Connect your own. If this is a mistake, "
                     "write to bonjour@rayelinux.com."),
              "fr": ("Ce compte GitHub est déjà lié",
                     "Il est lié à un autre membre de l'équipe. Connectez le vôtre. Si c'est une erreur, "
                     "écrivez à bonjour@rayelinux.com.")},
    "retry": {"en": ("Please try again", "This page was open for too long, or in two windows."),
              "fr": ("Réessayez", "Cette page est restée ouverte trop longtemps, ou dans deux fenêtres.")},
}
LINK_GITHUB_WORDS = {
    "member": {"en": "Raye Team member:", "fr": "Membre de la Raye Team :"},
    "now": {"en": "GitHub on your record:", "fr": "GitHub sur votre fiche :"},
    "new": {"en": "GitHub account you signed in with:", "fr": "Compte GitHub que vous avez connecté :"},
    "none": {"en": "none", "fr": "aucun"},
    "verified": {"en": "connected", "fr": "connecté"},
    "staff": {"en": "set by the team, not connected", "fr": "inscrit par l'équipe, pas connecté"},
    "typed": {"en": "typed, not connected", "fr": "écrit à la main, pas connecté"},
    "discord": {"en": "Connect Discord", "fr": "Connecter Discord"},
    "other_discord": {"en": "Use another Discord account", "fr": "Utiliser un autre compte Discord"},
    "github": {"en": "Connect GitHub", "fr": "Connecter GitHub"},
    "other": {"en": "Use another GitHub account", "fr": "Utiliser un autre compte GitHub"},
    "yes": {"en": "Yes, connect this account", "fr": "Oui, connecter ce compte"},
    "failed": {"en": "The sign-in did not work. Please try again.",
               "fr": "La connexion n'a pas abouti. Réessayez."},
}


def render_link_github(state: str, lang: str, member: dict | None = None, github: str | None = None,
                       token: str | None = None, failed: bool = False) -> str:
    """The page where a member connects GitHub (/api/team/github): Discord says who they
    are, GitHub gives the account, then they confirm."""
    def word(key):
        return _t(LINK_GITHUB_WORDS[key][lang])

    def button(provider, key, accent=True):
        style = ' class="btn btn-accent"' if accent else ""
        return (f'<p><a{style} href="/api/oauth/{provider}/start?return=/api/team/github">'
                f'{word(key)}</a></p>')

    title, lead = LINK_GITHUB_COPY[state][lang]
    parts = [f'<section class="result-block" lang="{lang}">', f"<h1>{_t(title)}</h1>", f"<p>{_t(lead)}</p>"]
    if failed:
        parts.append(f'<p role="alert"><strong>{word("failed")}</strong></p>')
    if member:
        now = word("none")
        if member["github"]:
            now = f'{_t(member["github"])} ({word(member["github_state"])})'
        parts.append(f'<p><strong>{word("member")}</strong> @{_t(member["discord"])}<br>'
                     f'<strong>{word("now")}</strong> {now}</p>')
    if state == "discord":
        parts.append(button("discord", "discord"))
    elif state == "unknown":
        parts.append(button("discord", "other_discord"))
    elif state in ("github", "retry"):
        parts.append(button("github", "github"))
    elif state == "taken":
        parts.append(button("github", "other"))
    elif state == "confirm":
        parts.append(f'<p><strong>{word("new")}</strong> {_t(github)}</p>'
                     '<form method="post" action="/api/team/github">'
                     f'<input type="hidden" name="t" value="{html.escape(token)}">'
                     f'<button class="btn btn-accent" type="submit">{word("yes")}</button></form>')
        parts.append(button("github", "other", accent=False))
    href, label = HOME[lang]
    parts.append(f'<p class="result-home"><a href="{href}">{_t(label)}</a></p></section>')
    return _shell(lang, title, "".join(parts))


def _shell(main_lang: str, title: str, blocks: str) -> str:
    home, _ = HOME[main_lang]
    return f"""<!DOCTYPE html>
<html lang="{main_lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<meta name="color-scheme" content="dark">
<meta name="theme-color" content="#141318">
<title>{_t(title)} · Raye Linux</title>
<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/assets/site.css">
</head>
<body class="page-result">
<header class="topbar"><a class="brand" href="{home}" aria-label="{BRAND_ALT[main_lang]}">
<img src="/assets/raye-mark.svg" alt="" width="28" height="28"><span>Raye Linux</span></a></header>
<main id="main" class="result card">
{blocks}
</main>
</body>
</html>
"""
