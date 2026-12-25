from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from contextlib import contextmanager
import sqlite3, random, time, os, json, statistics, uuid

app = FastAPI()
DB = os.getenv("DB_PATH", "demo.db")


@contextmanager
def transaction():
    con = sqlite3.connect(DB, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        with con:
            con.execute("BEGIN IMMEDIATE")
            yield con
    finally:
        con.close()


def rows(c, sql, *args):
    return list(map(dict, c.execute(sql, args)))


def check(ok, message):
    if not ok:
        raise HTTPException(400, message)


from sklearn.ensemble import IsolationForest

rng = random.Random(42)
model = IsolationForest(n_estimators=60, random_state=42).fit(
    [[rng.lognormvariate(3.7, 0.7), rng.randint(0, 4)] for _ in range(2000)]
)


def seed(c):
    c.executescript(
        """CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,customer TEXT,amount REAL,currency TEXT,merchant TEXT,region TEXT,device TEXT,kind TEXT,ts INTEGER,label INTEGER,score INTEGER,reasons TEXT,resolved INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS config(running INTEGER,rate INTEGER,limit_usd REAL,last INTEGER);
    DELETE FROM events; DELETE FROM config;"""
    )
    now = int(time.time())
    c.execute("INSERT INTO config VALUES(0,2,350,?)", (now,))
    simulate(c, 100, now - 100)


CITIES = ("Austin", "Boston", "Seattle", "Denver", "Portland", "Chicago")


def sample(r):
    # An account profile precedes the outcome. Legitimate travel, equipment
    # changes and large purchases overlap with compromised account activity.
    k = r.randrange(36)
    home = CITIES[k % len(CITIES)]
    typical = (22, 48, 92)[(k // len(CITIES)) % 3]
    compromised = r.random() < 0.12
    travelling = r.random() < 0.12
    new_device = r.random() < 0.10
    factor = 5 if r.random() < 0.06 else 1
    if compromised:
        scenario = r.choice(["small", "resale", "resale", "takeover", "takeover"])
        if scenario == "small":
            factor = 0.25
        elif scenario == "resale":
            factor = r.uniform(3, 10)
        else:
            factor = r.uniform(1.5, 6)
        travelling |= r.random() < 0.45
        new_device |= r.random() < 0.64
    region = r.choice([city for city in CITIES if city != home]) if travelling else home
    device = f"DEV-{k}" if not new_device else f"DEV-{r.randrange(100,500)}"
    amount = round(typical * factor * r.lognormvariate(0, 0.65), 2)
    return k, home, amount, device, region, compromised


def simulate(c, n, start, first=None, generator=random):
    limit = c.execute("SELECT limit_usd FROM config").fetchone()[0]
    for i in range(n):
        k, home, amount, device, region, bad = sample(generator)
        customer = f"CUS-{100+k}"
        ts = start + i if n >= 100 else start
        history = rows(
            c,
            "SELECT * FROM events WHERE customer=? ORDER BY ts DESC LIMIT 20",
            customer,
        )
        count = sum(t["ts"] >= ts - 20 for t in history)
        rules = [
            (amount > limit, 25, "Above amount threshold"),
            (device != f"DEV-{k}", 20, "Unfamiliar device"),
            (region != home, 20, "Outside home region"),
            (count >= 4, 15, "Frequency spike"),
            (
                len(history) >= 3
                and amount > 4 * statistics.median(t["amount"] for t in history),
                20,
                "Over 4× recent median",
            ),
            (model.predict([[amount, count]])[0] < 0, 20, "Isolation Forest outlier"),
        ]
        score = min(100, sum(w for hit, w, _ in rules if hit))
        reasons = ", ".join(s for hit, _, s in rules if hit) or "Typical activity"
        c.execute(
            "INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?,?,?,?,?,?,?,0)",
            (
                first or "TX-" + uuid.uuid4().hex[:12],
                customer,
                amount,
                "USD",
                generator.choice(["Retail", "Travel", "Food", "Tech"]),
                region,
                device,
                generator.choice(["Online", "Card"]),
                ts,
                int(bad),
                score,
                reasons,
            ),
        )


with transaction() as c:
    if not rows(c, "SELECT name FROM sqlite_master WHERE name='config'"):
        seed(c)


@app.post("/api/{action}")
def request(action: str, d: dict):
    if action == "reset":
        raise HTTPException(403, "Shared data cannot be reset through HTTP")
    now = int(time.time())
    with transaction() as c:
        if action == "toggle":
            c.execute("UPDATE config SET running=1-running,last=?", (now - 1,))
        if action == "settings":
            rate, limit = int(d["rate"]), float(d["limit"])
            check(1 <= rate <= 10 and 1 <= limit <= 100000, "Check settings")
            c.execute("UPDATE config SET rate=?,limit_usd=?", (rate, limit))
        if action in ("resolve", "replay"):
            check(rows(c, "SELECT id FROM events WHERE id=?", d["id"]), "Unknown event")
            if action == "resolve":
                c.execute("UPDATE events SET resolved=1 WHERE id=?", (d["id"],))
            else:
                simulate(c, 1, now, d["id"])
        cfg = rows(c, "SELECT * FROM config")[0]
        if cfg["running"] and cfg["last"] < now:
            simulate(c, cfg["rate"], now)
            c.execute("UPDATE config SET last=?", (now,))
        return dict(
            cfg=cfg,
            events=rows(c, "SELECT * FROM events ORDER BY rowid DESC LIMIT 500"),
            message=(
                "Replay ignored · existing decision retained"
                if action == "replay"
                else ""
            ),
        )


app.mount("/", StaticFiles(directory="public", html=True))
