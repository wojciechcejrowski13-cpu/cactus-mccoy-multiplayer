"""One authoritative in-memory directory. Run as one threaded WSGI worker."""

import schema
import os, time, secrets, hashlib, hmac, json, threading, collections
from pathlib import Path

types = json.loads(Path(__file__).with_name("types.json").read_text())
rooms = {}
sessions = {}
limit = {}
lock = threading.RLock()
TTL = 35
MAX = 8


def need(test, error="bad"):
    if not test:
        raise ValueError(error)


def word(v, n):
    need(
        type(v) == str
        and 1 <= len(v) <= n
        and v.strip()
        and v.isprintable()
        and all(ord(c) < 65536 for c in v)
    )
    return v.strip()


def num(v, a, b):
    need(type(v) == int and a <= v <= b)
    return v


def check(d, play):
    need(
        type(d) == dict
        and d.get("format") == "SG18"
        and not set(d)
        - set(
            "format name theme objects styles rules25 channels25 fx25 materials30".split()
        ),
        "map",
    )
    word(d["name"], 26)
    num(d["theme"], 1, 15)
    rows = d["objects"]
    need(type(rows) == list and len(rows) <= 500)
    for row in rows:
        need(type(row) == list and len(row) == 5 and row[0] in types["keys"])
        k, x, y, w, h = row
        for i in row[1:]:
            num(i, -16000, 16000)
        if k in types["tiles"] + types["water"]:
            num(w, 96 if k in types["water"] else 32, 1024)
            num(h, 32, 640)
        elif k in types["links"]:
            need((x, y) != (w, h) and (k != "lift" or x == w))
        else:
            need(w == h == 0)
    need(schema.valid(d) and schema.check(d), "map")
    if play:
        for k in ("start", "exit"):
            need(sum(r[0] == k for r in rows) == 1, "map")
        need(sum(r[0] == "archway" for r in rows) % 2 == 0, "map")


def drop(t):
    if t in sessions:
        r = sessions.pop(t)
        r["members"].pop(t)
        if not r["members"]:
            rooms.pop(r["id"])


def view(r):
    return dict(
        id=r["id"],
        name=r["name"],
        mode=r["mode"],
        private=bool(r["secret"]),
        count=len(r["members"]),
        level=r["data"]["name"],
    )


def digest(s, p):
    return hashlib.pbkdf2_hmac("sha256", p.encode(), s, 180000)


def throttle(ip, event, count, now):
    k = ip, event
    n, until = limit.get(k, (0, 0))
    if until < now:
        n, until = 0, now + 10
    need(n < count, "limit")
    limit[k] = n + 1, until


def handle(a, ip):
    now = time.monotonic()
    op = a["op"]
    with lock:
        for t, r in list(sessions.items()):
            if now - r["members"][t]["at"] > TTL:
                drop(t)
        if len(limit) > 1024:
            for k in list(limit):
                if limit[k][1] < now:
                    limit.pop(k)
        throttle(ip, "all", 2000, now)
        if op == "list":
            return dict(rooms=[view(r) for r in rooms.values()])
        if op in ("create", "join"):
            throttle(ip, op, 20, now)
            nick = word(a["nick"], 16)
            c = a["color"]
            need(type(c) == list and len(c) == 3)
            num(c[0], 0, 360)
            num(c[1], 0, 100)
            num(c[2], -60, 60)
            pw = a.get("pw", "")
            need(type(pw) == str and len(pw) <= 64)
            if op == "create":
                need(len(rooms) < 100, "full")
                mode = a["mode"]
                need(mode in ("race", "edit"))
                need(not pw or len(pw.strip()) >= 4, "password")
                check(a["data"], mode == "race")
                salt = secrets.token_bytes(16)
                rid = secrets.token_hex(6)
                r = dict(
                    id=rid,
                    name=word(a["name"], 28),
                    mode=mode,
                    data=a["data"],
                    rev=0,
                    salt=salt,
                    secret=digest(salt, pw) if pw else None,
                    members={},
                )
                rooms[rid] = r
            else:
                r = rooms.get(a["id"])
                need(r, "gone")
                if r["secret"]:
                    need(
                        hmac.compare_digest(r["secret"], digest(r["salt"], pw)),
                        "password",
                    )
            need(len(r["members"]) < MAX, "full")
            need(
                all(
                    p["nick"].casefold() != nick.casefold()
                    for p in r["members"].values()
                ),
                "nick",
            )
            t = secrets.token_urlsafe(28)
            sessions[t] = r
            r["members"][t] = dict(
                nick=nick, color=c, at=now, state=None, start=None, ms=None
            )
            return dict(room=view(r), token=t, rev=r["rev"], data=r["data"])
        t = a["token"]
        need(t in sessions, "gone")
        r = sessions[t]
        if op == "leave":
            drop(t)
            return {}
        need(op == "sync")
        p = r["members"][t]
        v = a["state"]
        need(type(v) == list and len(v) == 9)
        for i, (lo, hi) in zip(
            v,
            [(-100000, 100000)] * 2
            + [(-1, 1), (-47, 15), (-9, 9), (0, 1), (0, 1), (0, 1), (0, 35)],
        ):
            num(i, lo, hi)
        p["at"] = now
        p["state"] = v
        if p["start"] == None:
            p["start"] = now
        if v[7] and p["ms"] == None:
            p["ms"] = int((now - p["start"]) * 1000)
        out = {}
        if r["mode"] == "edit":
            if a["rev"] != r["rev"]:
                out["data"] = r["data"]
            elif "data" in a:
                check(a["data"], False)
                r["data"] = a["data"]
                r["rev"] += 1
                out["ok"] = True
        out["rev"] = r["rev"]
        out["elapsed"] = int((now - p["start"]) * 1000)
        out["players"] = [
            {k: m[k] for k in ("nick", "color", "state", "ms")}
            for m in r["members"].values()
        ]
        return out


def bad(x):
    raise ValueError("bad")


def app(env, start):
    status = "200 OK"
    try:
        if env["PATH_INFO"] == "/health":
            result = {"service": "shadowgate-31"}
        else:
            need(env["PATH_INFO"] == "/v1" and env["REQUEST_METHOD"] == "POST")
            need(env.get("CONTENT_TYPE") == "application/json")
            n = int(env.get("CONTENT_LENGTH") or 0)
            need(0 < n <= 524288, "size")
            ip = env.get("REMOTE_ADDR", "")
            if os.getenv("TRUST_PROXY") == "1":
                ip = env.get("HTTP_X_FORWARDED_FOR", ip).split(",")[-1].strip()
            result = handle(
                json.loads(env["wsgi.input"].read(n).decode(), parse_constant=bad), ip
            )
        buf = json.dumps(
            result, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode()
    except Exception as e:
        err = str(e)
        buf = json.dumps(
            {
                "error": (
                    err
                    if err
                    in ("size", "password", "nick", "limit", "full", "gone", "map")
                    else "bad"
                )
            }
        ).encode()
        status = "400 Bad Request"
    start(
        status,
        [
            ("Content-Type", "application/json"),
            ("Content-Length", str(len(buf))),
            ("Cache-Control", "no-store"),
        ],
    )
    return [buf]


if __name__ == "__main__":
    from wsgiref.simple_server import make_server

    make_server("127.0.0.1", 8765, app).serve_forever()
