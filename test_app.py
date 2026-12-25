import os, tempfile, time

with tempfile.TemporaryDirectory() as folder:
    os.environ["DB_PATH"] = folder + "/test.db"
    import app
    from fastapi.testclient import TestClient

    client = TestClient(app.app)

    def call(action, **kwargs):
        result = client.post("/api/" + action, json=dict(user="test", **kwargs))
        assert result.status_code == 200, result.text
        return result.json()

    assert client.post("/api/reset", json={"user":"admin"}).status_code == 403
    start = time.perf_counter()
    events = call("state")["events"]
    assert len(events) == 100
    e = max(events, key=lambda t: t["score"])
    assert e["reasons"] and e["score"] >= 60
    assert call("replay", id=e["id"])["events"] == events
    call("resolve", id=e["id"])
    assert next(t for t in call("state")["events"] if t["id"] == e["id"])["resolved"]
    call("toggle")
    assert len(call("toggle")["events"]) > 100
    print("Replay, resolution and stream tests passed")
    print("Elapsed seconds excluding startup", round(time.perf_counter() - start, 3))
