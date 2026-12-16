"""One authoritative in-memory directory. Run as one threaded WSGI worker."""

import schema, room32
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
        room32.leave(r, r["members"][t])
        r["members"].pop(t)
        r["version"] = r.get("version", 0) + 1
        if not r["members"]:
            rooms.pop(r["id"])


def view(r):
    return dict(
        id=r["id"],
        name=r["name"],
        mode=r["mode"],
        private=bool(r["secret"]),
        count=len(r["members"]),
        level=(
            ("Co-op " + str(r["stage"]) + "/15")
            if r["mode"] == "coop"
            else r["data"]["name"]
        ),
        api=r["api"],
        pvp=r["pvp"],
        stage=r.get("stage", 1),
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


last_clean = 0


def handle(a, ip):
    global last_clean
    now = time.monotonic()
    op = a["op"]
    # Slow password derivation should not stall simulation traffic for other rooms.
    password_hash = None
    if op in ("create", "join"):
        with lock:
            throttle(ip, op, 20, now)
            password = a.get("pw", "")
            need(type(password) == str and len(password) <= 64)
            candidate = rooms.get(a.get("id")) if op == "join" else None
            salt = candidate["salt"] if candidate else secrets.token_bytes(16)
        if (op == "create" and password) or (candidate and candidate["secret"]):
            password_hash = digest(salt, password)
    with lock:
        if now - last_clean >= 2:
            last_clean = now
            for t, r in list(sessions.items()):
                if now - r["members"][t]["at"] > TTL:
                    drop(t)
        if len(limit) > 1024:
            for k in list(limit):
                if limit[k][1] < now:
                    limit.pop(k)
        throttle(ip, "all", 3200, now)
        api = a.get("api") if a.get("api") in (32, 33) else 0
        if op == "list":
            return dict(
                rooms=[view(r) for r in rooms.values() if r["api"] == api], api=33
            )
        if op in ("create", "join"):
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
                need(mode in ("race", "edit") or (api and mode == "coop"))
                need(not pw or len(pw.strip()) >= 4, "password")
                if mode == "coop":
                    a["data"] = {"name": "Co-op"}
                else:
                    check(a["data"], mode == "race")
                rid = secrets.token_hex(6)
                r = dict(
                    id=rid,
                    name=word(a["name"], 28),
                    mode=mode,
                    data=a["data"],
                    rev=0,
                    salt=salt,
                    secret=password_hash,
                    members={},
                    api=api,
                    pvp=bool(api and mode != "edit" and a.get("pvp") == True),
                )
                if api:
                    room32.start(r)
                rooms[rid] = r
            else:
                r = rooms.get(a["id"])
                need(r and r["api"] == api and not r.get("lost"), "gone")
                if r["secret"]:
                    need(
                        password_hash is not None
                        and hmac.compare_digest(r["secret"], password_hash),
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
            r["version"] = r.get("version", 0) + 1
            r["uid"] = r.get("uid", 0) + 1
            r["members"][t] = dict(
                id=r["uid"],
                joined=r.get("seq", 0),
                nick=nick,
                color=c,
                at=now,
                state=None,
                start=None,
                ms=None,
            )
            return dict(
                room=view(r),
                token=t,
                rev=r["rev"],
                data=r["data"],
                uid=r["uid"],
                stamp=r.get("seq", 0),
            )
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
        if r["api"] and r["mode"] != "edit" and a.get("stage") != r["stage"]:
            return dict(stage=r["stage"], rev=0, elapsed=0, players=[])
        p["at"] = now
        p["state"] = v
        if p["start"] == None:
            p["start"] = now
        if v[7] and not p.get("out") and p["ms"] == None:
            p["ms"] = int((now - (p["start"] or now)) * 1000)
        out = room32.sync(r, p, a, now) if r["api"] and r["mode"] != "edit" else {}
        if r["mode"] == "edit":
            if a["rev"] != r["rev"]:
                out["data"] = r["data"]
            elif "data" in a:
                check(a["data"], False)
                r["data"] = a["data"]
                r["rev"] += 1
                out["ok"] = True
        out["rev"] = r["rev"]
        out["elapsed"] = int((now - (p["start"] or now)) * 1000)
        if r["api"] and a.get("compact") == 1:
            if a.get("version") != r["version"]:
                out["roster"] = [
                    [m["id"], m["nick"], m["color"]] for m in r["members"].values()
                ]
            out["version"] = r["version"]
            out["frames"] = [
                [m["id"], m["state"], m["ms"]] for m in r["members"].values()
            ]
            return out
        out["players"] = [
            {k: m[k] for k in ("nick", "color", "state", "ms", "id")}
            for m in r["members"].values()
        ]
        return out


def bad(x):
    raise ValueError("bad")


def app(env, start):
    status = "200 OK"
    try:
        if env["PATH_INFO"] == "/health":
            result = {"service": "shadowgate-33"}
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
