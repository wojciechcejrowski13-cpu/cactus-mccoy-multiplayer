"""Small room journal. Retain the latest object values and recent visual events."""

from collections import deque
import math

DAMAGE = [
    4,
    6,
    9,
    6,
    6,
    6,
    6,
    14,
    6,
    4,
    4,
    9,
    6,
    6,
    4,
    4,
    6,
    9,
    6,
    6,
    6,
    9,
    9,
    6,
    6,
    9,
    4,
    6,
    8,
    3,
    15,
    6,
    8,
    14,
    17,
    19,
]


def check(ok):
    if not ok:
        raise ValueError("bad")


def start(r):
    r.update(
        stage=r.get("stage", 0) + 1,
        seq=0,
        defeated=set(),
        expiry={},
        lost=False,
        arenaTime=None,
        world={},
        events=deque(maxlen=256),
        owners={},
        changes=deque(maxlen=512),
    )
    for p in r["members"].values():
        p.update(
            joined=0,
            out=False,
            hits={},
            deaths=0,
            mobs=0,
            kills=0,
            assists=0,
            state=None,
            ms=None,
            start=None,
            inv=0,
            serial=0,
            attacks={},
            hurt=0,
            gold=0,
        )


def put(r, k, v):
    r["seq"] += 1
    r["world"][k] = v
    r["changes"].append((r["seq"], k))


def emit(r, who, v):
    r["seq"] += 1
    r["events"].append((r["seq"], who, v))


def leave(r, p):
    if not r.get("api"):
        return
    for k, owner in list(r["owners"].items()):
        if owner == p["id"]:
            v = r["world"][k][:]
            if k.startswith("m"):
                v[3] = 0
                v[4] = 0
            else:
                v[4] = 0
                v[5] = 0
            put(r, k, v)
            del r["owners"][k]


def validate(data):
    check(type(data) == list and len(data) <= 128)
    for row in data:
        check(type(row) == list and row and type(row[0]) == str)
        k = row[0]
        size = {
            "a": 9,
            "h": 5,
            "b": 7,
            "i": 6,
            "m": 6,
            "z": 7,
            "q": 3,
            "d": 2,
            "s": 2,
            "o": 3,
            "n": 3,
            "e": 6,
            "f": 3,
            "g": 7,
            "r": 3,
            "l": 2,
            "c": 3,
            "u": 2,
            "j": 9,
            "k": 2,
            "v": 3,
        }.get(k)
        check(size == len(row))
        check(all(type(x) == int and -100000 <= x <= 100000 for x in row[1:]))
        if k not in ("a", "f", "g", "q", "r", "z", "h"):
            check(0 <= row[1] < 2048)
        if k == "j":
            check(abs(row[7]) <= 24 and 0 <= row[8] <= 2000)
        if k == "z":
            check(row[6] in (1, 5, 10))
        if k == "m":
            check(0 <= row[4] < 2000 and row[5] in (0, 1))
        if k == "a":
            check(
                0 <= row[2] < 36
                and abs(row[5]) == 1
                and abs(row[6]) <= 1
                and row[7] in (0, 1)
                and 1 <= row[8] <= 600
            )
        elif k == "h":
            check(0 <= row[2] <= 100000)
        elif k == "b":
            check(
                0 <= row[1] < 1024
                and 0 <= row[4] <= 2000
                and 0 <= row[5] <= 12
                and 0 <= row[6] <= 3
            )
        elif k == "g":
            check(0 <= row[2] < 36 and 0 <= row[5] <= 2000 and row[6] >= 0)
        elif k == "i":
            check(row[4] >= 0 and row[5] in (0, 1))
        elif k == "n":
            check(0 < row[2] <= 100000)
        elif k == "e":
            check(abs(row[4]) <= 1 and 0 <= row[5] < 2000)
        elif k == "c":
            check(0 <= row[2] <= 999999)


def sync(r, p, a, now):
    if a.get("stage") != r["stage"]:
        return {"stage": r["stage"]}
    stamp = a.get("stamp", 0)
    serial = a.get("serial", 0)
    check(type(stamp) == type(serial) == int and 0 <= stamp <= r["seq"] and serial >= 0)
    changes = a.get("changes", [])
    validate(changes)
    modern = r["api"] == 33
    if modern:
        ping = a.get("ping", 0)
        check(type(ping) == int and 0 <= ping <= 99999)
        p["ping"] = ping
        if a.get("arena") and r["arenaTime"] is None:
            r["arenaTime"] = now
        for key, deadline in list(r["expiry"].items()):
            if deadline > now:
                break
            del r["expiry"][key]
            put(r, key, [])
    if serial > p.get("serial", 0) and not p.get("out"):
        p["serial"] = serial
        who = p["id"]
        for row in changes:
            k, i, *v = row
            key = k + str(i)
            if k in ("j", "k", "v", "u") and not modern:
                continue
            if k == "j":
                emit(r, who, row)
            elif k == "k":
                if i not in r["defeated"]:
                    r["defeated"].add(i)
                    p["mobs"] = p.get("mobs", 0) + 1
            elif k == "v":
                p["deaths"] = p.get("deaths", 0) + 1
                hits = p.pop("hits", {})
                if r["pvp"] and v[0] and hits:
                    last = max(hits, key=hits.get)
                    for m in r["members"].values():
                        if now - hits.get(m["id"], now - 12) <= 10:
                            stat = "kills" if last == m["id"] else "assists"
                            m[stat] = m.get(stat, 0) + 1
                if r["mode"] == "coop" and p["deaths"] >= 5:
                    p["out"] = True
                    leave(r, p)
                    break
            elif k == "a":
                w, x, y, d, aim, low, reach = v
                if abs(x - p["state"][0]) > 720 or abs(y - p["state"][1]) > 720:
                    continue
                p["attacks"] = {
                    j: t for j, t in p.get("attacks", {}).items() if now - t[0] < 2.5
                }
                p["attacks"][i] = (now, w, x, y, reach, set())
                emit(r, who, row)
            elif k == "f":
                emit(r, who, row)
            elif k == "h":
                if not r["pvp"]:
                    continue
                target, x, y = v
                q = next((m for m in r["members"].values() if m["id"] == target), None)
                attack = p.get("attacks", {}).get(i)
                if (
                    not attack
                    or not q
                    or q is p
                    or q.get("out")
                    or q["ms"] != None
                    or not q["state"]
                    or now < q.get("inv", 0)
                ):
                    continue
                t, w, ox, oy, reach, seen = attack
                if (
                    target in seen
                    or now - t > 2.5
                    or math.hypot(x - ox, y - oy) > reach + 180
                ):
                    continue
                if abs(x - q["state"][0]) > 105 or abs(y - q["state"][1]) > 125:
                    continue
                seen.add(target)
                q["inv"] = now + 0.88
                q.setdefault("hits", {})[who] = now
                q["hurt"] = q.get("hurt", 0) + DAMAGE[w] * 2
            elif k == "m":
                owner = r["owners"].get(key)
                if owner and owner != who:
                    continue
                if v[3]:
                    r["owners"][key] = who
                else:
                    r["owners"].pop(key, None)
                put(r, key, v + [r["owners"].get(key, 0)])
            elif k == "b":
                owner = r["owners"].get(key)
                last = r["world"].get(key)
                if owner and owner != who or last and not last[3]:
                    put(r, key, last)
                    continue
                if v[4] and v[3]:
                    r["owners"][key] = who
                else:
                    r["owners"].pop(key, None)
                put(r, key, v + [r["owners"].get(key, "")])
            elif k == "n":
                put(r, key, [min(10000000, r["world"].get(key, [0])[0] + v[0])])
            elif k == "e":
                if r["mode"] == "coop":
                    put(r, key, v + [who])
            elif k in ("g", "z"):
                if len(r["world"]) < 5000:
                    token = k + str(who) + "_" + str(i)
                    put(r, token, v)
                    if modern and k == "z":
                        r["expiry"][token] = now + 12
            elif k in ("r", "q"):
                old = ("g" if k == "r" else "z") + str(i) + "_" + str(v[0])
                if old in r["world"] and r["world"][old]:
                    if k == "q":
                        reward = r["world"][old][-1]
                        for buddy in r["members"].values():
                            if buddy is p or r["mode"] == "coop":
                                buddy["gold"] = buddy.get("gold", 0) + reward
                    r["expiry"].pop(old, None)
                    put(r, old, [])
            elif len(r["world"]) < 5000 or key in r["world"]:
                if k == "i" and r["world"].get(key, [0])[-1]:
                    continue
                put(r, key, v)
    extras = {}
    if modern:
        if all(m.get("out") for m in r["members"].values()):
            r["lost"] = True
        extras = dict(
            lost=r["lost"],
            stats=[
                [
                    m["id"],
                    m.get("ping", 0),
                    m.get("mobs", 0),
                    m.get("kills", 0),
                    m.get("deaths", 0),
                    m.get("assists", 0),
                    int(m.get("out", False)),
                ]
                for m in r["members"].values()
            ],
        )
        if r["arenaTime"] is not None:
            extras["arenaTick"] = int((now - r["arenaTime"]) * 60)
    if (
        not r.get("lost")
        and r["mode"] == "coop"
        and r["stage"] < 15
        and all(q["ms"] != None or q.get("out") for q in r["members"].values())
    ):
        start(r)
        return dict(stage=r["stage"])
    keys = (
        ()
        if stamp == r["seq"]
        else (
            r["world"]
            if not stamp or not r["changes"] or stamp < r["changes"][0][0]
            else (k for j, k in reversed(r["changes"]) if j > stamp)
        )
    )
    world = {k: r["world"][k] for k in keys}
    return dict(
        stage=r["stage"],
        stamp=r["seq"],
        world=world,
        **extras,
        hurt=p.get("hurt", 0),
        gold=p.get("gold", 0),
        events=[
            (who, v)
            for j, who, v in r["events"]
            if j > max(stamp, p.get("joined", 0)) and who != p["id"]
        ],
    )
