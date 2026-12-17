"""raye-site-admin: look at the list on launch day.

    raye-site-admin count            how many pending, confirmed, unsubscribed
    raye-site-admin list             confirmed addresses, one per line
    raye-site-admin export           confirmed addresses as CSV on stdout
    raye-site-admin delete ADDRESS   erase an address (deletion request)
    raye-site-admin purge            run the cleanup now (applications too)

    raye-site-admin applications count | list [--status S] | show REF
    raye-site-admin applications notify [--all]   tell the staff channel again
    raye-site-admin applications delete REF       erase one (deletion request)
    raye-site-admin applications forget --email A | --discord NAME
    raye-site-admin applications moderate [--apply]  automated moderation of open ones

There is deliberately no command that sends mail to the list.
"""

import argparse
import csv
import json
import os
import sys
from datetime import datetime, timezone

from . import app_moderation
from . import applications as apps
from .config import Config
from .store import Store

DEFAULT_DB = os.path.join(os.environ.get("STATE_DIRECTORY", "/var/lib/raye-site").split(":")[0],
                          "site.db")


def _when(ts) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _cell(value: str) -> str:
    # a spreadsheet would run a cell starting with one of these as a formula
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="raye-site-admin",
                                     description="Launch list of rayelinux.com")
    parser.add_argument("--db", default=DEFAULT_DB, help="database file")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("count", help="pending, confirmed and unsubscribed addresses")
    sub.add_parser("list", help="confirmed addresses")
    sub.add_parser("export", help="confirmed addresses as CSV")
    d = sub.add_parser("delete", help="erase one address")
    d.add_argument("address")
    sub.add_parser("purge", help="remove expired entries now")
    lm = sub.add_parser("launch-mail", help="queue the one launch email (dry run unless --send)")
    lm.add_argument("--send", action="store_true", help="really queue it")
    a = sub.add_parser("applications", help="applications to join the team")
    asub = a.add_subparsers(dest="what", required=True)
    asub.add_parser("count")
    al = asub.add_parser("list")
    al.add_argument("--status", choices=apps.STATUSES)
    ash = asub.add_parser("show")
    ash.add_argument("ref")
    an = asub.add_parser("notify")
    an.add_argument("--all", action="store_true", help="also the ones past their retries")
    ad = asub.add_parser("delete")
    ad.add_argument("ref")
    af = asub.add_parser("forget")
    af.add_argument("--email")
    af.add_argument("--discord")
    am = asub.add_parser("moderate", help="moderate open applications not judged yet (dry run)")
    am.add_argument("--apply", action="store_true", help="really block or clear them")
    t = sub.add_parser("team", help="the Raye Team after acceptance")
    tsub = t.add_subparsers(dest="what", required=True)
    tsub.add_parser("list")
    ti = tsub.add_parser("import", help="members accepted before the trust score (dry run)")
    ti.add_argument("seed", help="staff-seed.json")
    ti.add_argument("--apply", action="store_true", help="really write them")
    ta = tsub.add_parser("announce", help="tell existing members about the system, once each")
    ta.add_argument("--send", action="store_true", help="really queue the mails and messages")
    tg = tsub.add_parser("ask-github", help="ask members with no GitHub account, once, on Discord")
    tg.add_argument("--send", action="store_true", help="really queue the Discord messages")
    tr = tsub.add_parser("rescore", help="the value scale on the points already given (dry run)")
    tr.add_argument("--prs", help="what each merged PR is worth: raye-forge github.sync assess --dump")
    tr.add_argument("--apply", action="store_true", help="really change the scores (owner's go only)")
    tb = tsub.add_parser("badges", help="queue Raye account badges owed to linked members")
    tb.add_argument("--send", action="store_true", help="really queue them")
    treq = tsub.add_parser("require-accounts",
                           help="queue mandatory Raye account mail/invite/DM for unlinked members (dry run)")
    treq.add_argument("--days", type=int, default=7, help="deadline in days (default: 7)")
    treq.add_argument("--send", action="store_true", help="really queue them")
    args = parser.parse_args(argv)

    store = Store(args.db)
    store.init()
    join = apps.Store(args.db)
    join.init()

    if args.command == "applications":
        return applications_command(args, join)
    if args.command == "team":
        return team_command(args, join)

    if args.command == "count":
        for key, value in store.counts().items():
            print(f"{key}: {value}")
        print(f"queued mails: {store.queue_size()}")
    elif args.command == "list":
        for row in store.confirmed():
            news = "news" if row["news"] else "-"
            print(f"{row['email']}\t{row['lang']}\t{news}\t{_when(row['confirmed_at'])}")
    elif args.command == "export":
        out = csv.writer(sys.stdout)
        out.writerow(["email", "lang", "news", "confirmed_at"])
        for row in store.confirmed():
            out.writerow([_cell(row["email"]), row["lang"], "yes" if row["news"] else "no",
                          _when(row["confirmed_at"])])
    elif args.command == "delete":
        if not store.delete(args.address):
            print("not found", file=sys.stderr)
            return 1
        print("deleted")
    elif args.command == "purge":
        print(store.purge())
        print(join.purge())
    elif args.command == "launch-mail":
        n = store.queue_announcement("launch", dry_run=not args.send)
        print(f"{'queued' if args.send else 'would queue'}: {n}")
    return 0


def applications_command(args, join) -> int:
    if args.what == "count":
        for key, value in join.counts().items():
            print(f"{key}: {value}")
    elif args.what == "list":
        for row in join.list(status=args.status):
            print(f"{row['id']}\t{row['status']}\t{row['role']}\t{row['discord']}\t"
                  f"{_when(row['created_at'])}")
    elif args.what == "show":
        row = join.get(args.ref)
        if row is None:
            print("not found", file=sys.stderr)
            return 1
        for key, value in row.items():
            if key.endswith("_at") and value:
                value = _when(value)
            print(f"{key}: {value}")
    elif args.what == "notify":
        # the webhook path comes from the same place as the service's
        config = Config.from_env()
        sent, failed = apps.Applications(join, config.join_webhook_paths,
                                         background=False).deliver_pending(every=args.all)
        print(f"sent: {sent}, failed: {failed}")
        return 1 if failed else 0
    elif args.what == "delete":
        if not join.delete(args.ref):
            print("not found", file=sys.stderr)
            return 1
        print("deleted")
    elif args.what == "forget":
        print(f"deleted: {join.delete_person(email=args.email, discord=args.discord)}")
    elif args.what == "moderate":
        # the AI address comes from the same place as the service's; the text is never printed
        config = Config.from_env()
        mod = app_moderation.Moderator(join, ai=lambda a: app_moderation.ai_verdict(
            config.support_ollama_url, config.support_model, a))
        results = mod.scan(apply=args.apply, include_checking=False)
        for r in results:
            print(f"{r['ref']}\t{r['was'] or '-'} -> {r['state']}\t{r['reason']}")
        blocked = sum(r["state"] == "blocked" for r in results)
        print(f"{'done' if args.apply else 'dry run'}: {len(results)} checked, {blocked} blocked")
    return 0


def team_command(args, join) -> int:
    import json
    import shutil
    import tempfile
    from . import team as tm
    if args.what == "list":
        group = tm.Team(join)
        group.init()
        for m in group.members():
            print(f"{m['discord']}\t{m['status']}\tlevel {m['level']}\tscore {m['score']}\t"
                  f"{','.join(m['roles'])}")
        return 0
    if args.what == "rescore":
        from . import rescore
        prs = {}
        if args.prs:
            with open(args.prs, encoding="utf-8") as f:
                prs = json.load(f)
        group = tm.Team(join)
        group.init()
        rows = rescore.plan(args.db, prs)
        print(rescore.table(rows))
        if args.apply:
            print("applied: %d members" % rescore.apply(args.db, rows))
        else:
            print("dry run: nothing changed (add --apply after the owner's go)")
        return 0
    if args.what == "badges":
        group = tm.Team(join)
        group.init()
        for name, todo in group.resync_badges(send=args.send):
            print(f"{name}\t{','.join(todo)}")
        return 0
    if args.what == "require-accounts":
        from .team_mail import account_required_dm, build
        group = tm.Team(join)
        group.init()
        todo = group.require_accounts(days=args.days, send=args.send)
        for item in todo:
            how = "mail + invite" if item["has_email"] else "Discord DM (no email)"
            print(f"{item['discord']}\t{item['lang']}\t{how}")
        if todo and not args.send:
            sample = next((i for i in todo if i["has_email"]), None)
            if sample:
                m = dict(group.member(sample["discord"]))
                m["account_due_at"] = group.clock() + int(args.days) * 86400
                fake = {"id": "sample", "discord": m["discord"], "email": m["email"],
                        "lang": m["lang"], "role": "other"}
                msg = build("account_required", fake, member=m, secret="<token>", days=args.days)
                print("\n--- sample mail to %s ---\nSubject: %s\n%s" % (
                    m["discord"], msg["Subject"], msg.get_body(("plain",)).get_content()))
            sample_dm = next((i for i in todo if not i["has_email"]), None)
            if sample_dm:
                m = group.member(sample_dm["discord"])
                print("--- sample Discord DM to %s ---\n%s" % (
                    m["discord"], account_required_dm(
                        m, "https://www.rayelinux.com/api/team/link-account?t=<token>", days=args.days)))
        print(f"{'queued' if args.send else 'would notify'}: {len(todo)}")
        return 0
    if args.what == "ask-github":
        from .team_mail import github_ask_text
        group = tm.Team(join)
        group.init()
        todo = group.ask_github(send=args.send)
        print("\n".join(todo))
        if todo and not args.send:
            for name in todo:
                m = group.member(name)
                if "site:developer" in m["roles"] or "site:translator" in m["roles"]:
                    print("--- sample Discord message (developer/translator) ---\n" + github_ask_text(m))
                    break
            print("--- sample Discord message (others) ---\n" + github_ask_text(
                {"discord": todo[0], "roles": []}))
        print(f"{'queued' if args.send else 'would ask'}: {len(todo)}")
        return 0
    if args.what == "announce":
        from .team_mail import build, dm_text
        group = tm.Team(join)
        group.init()
        todo = group.announce(send=args.send)
        for name, mail, dm in todo:
            print(f"{name}\t{'mail' if mail else 'no mail'}\tDiscord message if on the server")
        if todo and not args.send:
            name = next((n for n, mail, _ in todo if mail), todo[0][0])
            m = group.member(name)
            ref = group.last_application(name)
            if ref:
                msg = build("system", join.get(ref), score=m["score"], member=m)
                print("\n--- sample mail to %s ---\nSubject: %s\n%s" % (
                    name, msg["Subject"], msg.get_body(("plain",)).get_content()))
            print("--- sample Discord message ---\n" + dm_text(m))
        print(f"{'queued' if args.send else 'would tell'}: {len(todo)}")
        return 0
    with open(args.seed, encoding="utf-8") as f:
        seed = json.load(f)
    if args.apply:
        db = join.path
    else:
        # a dry run works on a copy: the list is exact, nothing is written
        tmp = tempfile.mkdtemp()
        db = shutil.copy(join.path, tmp)
    group = tm.Team(apps.Store(db))
    group.init()
    added = group.import_existing(seed)
    for name in added:
        m = group.member(name)
        print(f"{name}\tscore {m['score']}\tlevel {m['level']}\t{','.join(m['roles'])}")
    print(f"{'imported' if args.apply else 'would import'}: {len(added)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
