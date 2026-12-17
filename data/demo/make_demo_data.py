"""Regenerate the synthetic demo CSVs (deterministic). Run: python3 make_demo_data.py"""
import csv
import random

random.seed(42)
POOLS = {
    "login": (
        ["Login takes forever", "Signing in is really slow", "The login spinner runs for ages",
         "It takes almost a minute to log in", "Logging in is painfully slow",
         "Sign in is so slow lately", "Login hangs before the dashboard loads",
         "Slow login again", "Login is sluggish", "Sign-in takes way too long"],
        ["on my phone", "every morning", "on Android", "on the iPhone app", "on mobile data",
         "even on office wifi", "since last week", "today", "after the OTP step", "on the web app"],
    ),
    "export": (
        ["Exporting to PDF crashes the app", "PDF export closes the app", "Export to PDF fails",
         "The app crashes when I export a report"],
        ["every time", "for large reports", "on Windows", "since the update", "again"],
    ),
    "dark": (["Please add a dark mode", "A dark theme would be great", "I would love a dark mode option"],
             ["for night use", "my eyes hurt at night", "like other apps have"]),
    "notif": (["I can't find the notification settings", "Where do I turn off email notifications",
               "Notification settings are hidden too deep"], ["in the menu", "anywhere", "on mobile"]),
    "praise": (["Love the new dashboard design", "The reports are super useful",
                "The charts are beautiful and clear"], ["great work", "thank you", "keep it up"]),
    "search": (["Search results are irrelevant", "Search can't find my old projects",
                "Search ignores exact matches"], ["most of the time", "for archived items", "when I use quotes"]),
}
used = set()


def text(pool: str) -> str:
    heads, tails = POOLS[pool]
    for _ in range(200):
        t = f"{random.choice(heads)} {random.choice(tails)}{random.choice(['', '.', '!', ' :(', ', please fix'])}"
        key = " ".join(t.lower().replace(":(", "").strip(" .!,").replace(", please fix", "").split())
        if key not in used:
            used.add(key)
            return t
    raise RuntimeError("pool exhausted")


def write(name: str, start: str, days: int, plan: dict) -> None:
    y, m, d = map(int, start.split("-"))
    import datetime as dt
    base = dt.date(y, m, d)
    rows = [(text(p), (base + dt.timedelta(days=random.randrange(days))).isoformat(),
             random.choice(["app", "web", "email", "support"]))
            for p, n in plan.items() for _ in range(n)]
    random.shuffle(rows)
    with open(name, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["feedback", "date", "source"])
        w.writerows(rows)
    print(name, len(rows))


write("period1_jan.csv", "2026-01-05", 14, {"login": 5, "export": 3, "dark": 2, "notif": 2, "praise": 3})
write("period2_late_jan.csv", "2026-01-19", 14, {"login": 14, "export": 3, "dark": 1, "praise": 2, "search": 4})
write("period3_feb_after_update.csv", "2026-02-02", 14, {"login": 4, "export": 4, "dark": 2, "praise": 3, "search": 3})
