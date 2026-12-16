"""SG18 editor schema from the client, without rendering dependencies."""

field = "materials30"
kinds = ("sky", "rockwall", "deck", "back")
triggers = range(10)
actions = range(13)


def key(row):
    return "|".join(map(str, row))


def materials(d):
    m = d.get(field, {})
    if type(m) is not dict or len(m) > 504:
        return False
    keys = {"@" + k for k in kinds}
    keys.update(key(r) for r in d["objects"] if r[0] in kinds[1:])
    return all(k in keys and type(n) is int and 1 <= n <= 15 for k, n in m.items())


def valid(d):

    if not materials(d):
        return False
    m = d.get("styles", {})
    if not isinstance(m, dict) or len(m) > 500:
        return False
    keys = {key(r): r[0] for r in d["objects"]}
    for k, v in m.items():
        if k not in keys or type(v) != list or len(v) != 5:
            return False
        if not all(
            type(v[i]) == int and a <= v[i] <= b
            for i, a, b in [(0, 0, 360), (1, 0, 100), (2, -100, 100), (4, 12, 64)]
        ):
            return False
        if (
            type(v[3]) != str
            or len(v[3]) > 80
            or not v[3].isprintable()
            or any(ord(a) > 65535 for a in v[3])
        ):
            return False
        if keys[k] == "text23" and not v[3].strip():
            return False
    return all(k != "text23" or t in m for t, k in keys.items())


def check(d):
    keys = {key(r): r[0] for r in d["objects"]}
    for name in ("fx25", "rules25", "channels25"):
        m = d.get(name, {})
        if type(m) != dict or len(m) > 500:
            return False
        for k, v in m.items():
            if k not in keys:
                return False
            if name == "channels25":
                if type(v) != int or not 1 <= v <= 99:
                    return False
            if name == "fx25":
                if (
                    type(v) != list
                    or len(v) != 5
                    or any(
                        type(n) != int or not a <= n <= b
                        for n, (a, b) in zip(
                            v, [(0, 359), (25, 300), (0, 1), (0, 100), (-1, 1)]
                        )
                    )
                ):
                    return False
            if name == "rules25":
                if keys[k] != "zone25" or type(v) != list or len(v) > 8:
                    return False
                for rule in v:
                    if type(rule) != list or len(rule) != 6:
                        return False
                    a, b, c, e, f, t = rule
                    if any(type(n) != int for n in rule[:5]) or not (
                        0 <= a < len(triggers)
                        and 1 <= b <= 999
                        and 0 <= c < len(actions)
                        and 0 <= e <= 999
                        and 0 <= f <= 999
                    ):
                        return False
                    if (
                        type(t) != str
                        or len(t) > 100
                        or not t.isprintable()
                        or any(ord(ch) > 65535 for ch in t)
                    ):
                        return False
    if "audio25" in d:
        a = d["audio25"]
        if type(a) != list or len(a) != 2 or not all(type(v) == str for v in a):
            return False
        if not (
            a[0].isprintable()
            and len(a[0]) <= 120
            and a[0].lower().endswith((".ogg", ".wav", ".mp3"))
            and len(a[1]) <= 16777216
        ):
            return False
    return True
