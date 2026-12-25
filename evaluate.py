"""Evaluate on a fresh deterministic synthetic sequence, isolated from demo.db."""

import random
import sqlite3


def evaluate(n=2000):
    import app

    con = sqlite3.connect(":memory:")
    con.row_factory = sqlite3.Row
    app.seed(con)
    con.execute("DELETE FROM events")
    app.simulate(con, n, 1700000000, generator=random.Random(839))
    sample = app.rows(con, "SELECT * FROM events")
    con.close()
    predicates = {
        "Austin": lambda t: t["region"] == "Austin",
        "Over $350": lambda t: t["amount"] > 350,
        "Combined": lambda t: t["score"] >= 60,
    }
    result = {}
    positive = sum(t["label"] for t in sample)
    for name, flag in predicates.items():
        hits = [t for t in sample if flag(t)]
        tp = sum(t["label"] for t in hits)
        result[name] = dict(
            flagged=len(hits),
            true_positive=tp,
            precision=tp / max(1, len(hits)),
            recall=tp / max(1, positive),
        )
    print(f"{positive} labels out of {len(sample)} synthetic events")
    for name, row in result.items():
        print(
            f"{name}: {row['flagged']} flags, {row['true_positive']} correct, {row['precision']:.1%} precision, {row['recall']:.1%} recall"
        )
    return result


if __name__ == "__main__":
    import tempfile, os

    with tempfile.TemporaryDirectory() as folder:
        os.environ["DB_PATH"] = folder + "/eval.db"
        evaluate()
