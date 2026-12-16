"""Small two-seat HTTPS deployment check. Leaves the temporary room when done."""

import json, sys, secrets, urllib.request, urllib.error

root = sys.argv[1].rstrip("/")
if not root.startswith("https://"):
    raise SystemExit("Use HTTPS")


def post(**data):
    data["api"] = 33
    req = urllib.request.Request(
        root + "/v1",
        data=json.dumps(data).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 400:
            return json.load(e)
        raise


tokens = []
try:
    pw = secrets.token_urlsafe(12)
    level = dict(
        name="Probe",
        format="SG18",
        theme=1,
        objects=[
            ["start", 96, 320, 0, 0],
            ["rockwall", 0, 320, 640, 256],
            ["exit", 480, 320, 0, 0],
        ],
    )
    a = post(
        op="create",
        mode="edit",
        name="Test " + secrets.token_hex(3),
        data=level,
        pw=pw,
        nick="Host",
        color=[100, 80, 0],
    )
    tokens.append(a["token"])
    rid = a["room"]["id"]
    assert any(r["id"] == rid and r["private"] for r in post(op="list")["rooms"])

    def join(p):
        return post(op="join", id=rid, pw=p, nick="Guest", color=[214, 80, 0])

    assert join("wrong")["error"] == "password"
    b = join(pw)
    tokens.append(b["token"])
    assert b["data"] == level
    level["objects"].append(["coin23", 192, 320, 0, 0])
    state = [96, 320, 1, -1, 0, 0, 1, 0, 0]
    result = post(op="sync", token=tokens[0], state=state, rev=0, data=level)
    assert result["ok"] and result["rev"] == 1
    peer = post(op="sync", token=tokens[1], state=state, rev=0)
    assert peer["data"] == level and len(peer["players"]) == 2
    print("OK - HTTPS, room, password, upload, two players and edit replication")
finally:
    for t in tokens:
        post(op="leave", token=t)
