"""Filters, counts and pages for the lists of the staff panel.

The caller gives `base`, a SELECT of exactly the rows the person may see. Every row and
every count is read from that SELECT, so a filter can only narrow it. Column names,
conditions and sort orders come from the code; what comes from the address is only ever
compared with the fixed lists or passed as a parameter."""

PER_PAGE = 25
SEARCH_MAX = 80
DAY = 86400


class Filter:
    """choices: (value, label, condition, parameters). `default` is the value without a choice."""

    def __init__(self, name, label, choices, default="any", any_label=None):
        if any_label:
            choices = [("any", any_label, "1", ())] + list(choices)
        self.name, self.label, self.choices, self.default = name, label, choices, default

    def pick(self, value):
        by_value = {c[0]: c for c in self.choices}
        return by_value.get(value) or by_value[self.default]


def equals(name, label, column, pairs, any_label="Any"):
    return Filter(name, label, [(v, text, column + " = ?", (v,)) for v, text in pairs],
                  any_label=any_label)


def periods(name, label, column, now):
    since = column + " >= ?"
    return Filter(name, label, [("1d", "Last 24 hours", since, (now - DAY,)),
                                ("7d", "Last 7 days", since, (now - 7 * DAY,)),
                                ("30d", "Last 30 days", since, (now - 30 * DAY,)),
                                ("older", "Older than 30 days", column + " < ?", (now - 30 * DAY,))],
                  any_label="Any date")


def values(conn, base, args, column, label=None):
    """(value, label) of what the visible rows really hold, for a filter on `column`."""
    sql = "SELECT %s, MIN(%s) FROM (%s) AS v WHERE COALESCE(%s, '') <> '' GROUP BY 1" % (
        column, label or column, base, column)
    found = [(str(r[0]), str(r[1])) for r in conn.execute(sql, args)]
    return sorted(found, key=lambda pair: pair[1].casefold())


def _where(parts):
    sql = " AND ".join("(%s)" % condition for condition, _ in parts) or "1"
    return sql, tuple(p for _, params in parts for p in params)


def _number(text):
    return int(text) if isinstance(text, str) and text.isdecimal() and len(text) < 9 else 1


def run(conn, base, args, filters, sorts, query, search=()):
    """(rows, what the page needs to draw the bar and the pager).
    sorts: (value, label, ORDER BY), the first one is the default."""
    conn.create_function("fold", 1, lambda s: str(s or "").casefold(), deterministic=True)
    args = tuple(args)
    text = str(query.get("q") or "").strip()[:SEARCH_MAX]
    common = []
    if text and search:
        common.append(("instr(fold(%s), ?) > 0" % " || ' ' || ".join(
            "COALESCE(%s, '')" % c for c in search), (text.casefold(),)))
    picked = {f.name: f.pick(query.get(f.name)) for f in filters}

    def chosen(but=None):
        return common + [(picked[f.name][2], picked[f.name][3]) for f in filters if f.name != but]

    where, params = _where(chosen())
    total = conn.execute("SELECT COUNT(*) FROM (%s) AS v WHERE %s" % (base, where),
                         args + params).fetchone()[0]
    pages = max(1, (total + PER_PAGE - 1) // PER_PAGE)
    page = min(max(1, _number(query.get("page"))), pages)
    order = {s[0]: s for s in sorts}
    sort = order.get(query.get("sort")) or sorts[0]
    rows = [dict(r) for r in conn.execute(
        "SELECT * FROM (%s) AS v WHERE %s ORDER BY %s LIMIT ? OFFSET ?" % (base, where, sort[2]),
        args + params + (PER_PAGE, (page - 1) * PER_PAGE))]

    shown = []
    for f in filters:
        where, params = _where(chosen(but=f.name))
        sums = ", ".join("COALESCE(SUM(CASE WHEN %s THEN 1 ELSE 0 END), 0)" % c[2] for c in f.choices)
        row = conn.execute("SELECT %s FROM (%s) AS v WHERE %s" % (sums, base, where),
                           tuple(p for c in f.choices for p in c[3]) + args + params).fetchone()
        shown.append({"name": f.name, "label": f.label, "value": picked[f.name][0],
                      "default": f.default,
                      "choices": [[c[0], c[1], row[i]] for i, c in enumerate(f.choices)]})
    first = (page - 1) * PER_PAGE + 1 if total else 0
    return rows, {"total": total, "page": page, "pages": pages, "first": first,
                  "last": first + len(rows) - 1 if total else 0, "q": text, "sort": sort[0],
                  "sorts": [[s[0], s[1]] for s in sorts], "filters": shown}
