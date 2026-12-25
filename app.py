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


def simulate(c, n, start, first=None):
    limit = c.execute("SELECT limit_usd FROM config").fetchone()[0]
    for i in range(n):
        k = random.randrange(18)
        bad = random.random() < 0.15
        customer = f"CUS-{100+k}"
        amount = round(random.lognormvariate(5.95 if bad else 3.7, 0.8), 2)
        device = f"DEV-{k}" if random.random() > (0.8 if bad else 0.04) else "DEV-99"
        region = (
            ["Boston", "Denver", "Seattle"][k % 3]
            if random.random() > (0.65 if bad else 0.02)
            else "Austin"
        )
        ts = start + i if n == 100 else start
        history = rows(
            c,
            "SELECT * FROM events WHERE customer=? ORDER BY ts DESC LIMIT 20",
            customer,
        )
        count = sum(t["ts"] >= ts - 20 for t in history)
        rules = [
            (amount > limit, 25, "Above amount threshold"),
            (device != f"DEV-{k}", 20, "Unfamiliar device"),
            (region == "Austin", 20, "Outside home region"),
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
                random.choice(["Retail", "Travel", "Food", "Tech"]),
                region,
                device,
                random.choice(["Online", "Card"]),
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
