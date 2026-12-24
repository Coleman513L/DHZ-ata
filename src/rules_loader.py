"""rules_loader.py —— 规则表的唯一执行入口（150_规则表_rules.json）。

生成器（assemble_random）与自检（check_prompt）都从这里取规则，
改规则只改 JSON，不改代码。

对外：
    RULES = load()               # 整表
    P = RULES["params"]          # 参数
    A = RULES["aliases"]         # 别名 → 正名
    check(prompt) -> [(level, rule_id, msg), ...]
"""
import io
import json
import os
import re
import sqlite3

import dhz_paths

ROOT = dhz_paths.ROOT
RULES_PATH = os.path.join(ROOT, "data", "150_rules.json")
LEX_DB = dhz_paths.LEX_DB
WIKI = dhz_paths.WIKI
SCENE_CSV = os.path.join(ROOT, "data", "88_background_pool_plugin.csv")

RULES = {}
P = {}
A = {}
_STATE = {}


def load(path=None):
    global RULES, P, A
    with io.open(path or RULES_PATH, encoding="utf-8") as f:
        RULES = json.load(f)
    P = RULES["params"]
    A = RULES["aliases"]
    return RULES


load()


def _p(rule_params, key):
    """把 '*_param' 引用解析成 params 里的实际值。"""
    v = rule_params.get(key)
    if isinstance(key, str) and key.endswith("_param"):
        return P[v]
    return v


def _resolved(rule):
    out = {}
    for k, v in rule.get("params", {}).items():
        if isinstance(k, str) and k.endswith("_param"):
            out[k[:-6]] = P[v]
        else:
            out[k] = v
    return out


# ---------------- 词表 / 缓存 ----------------
def _set(key):
    if key not in _STATE:
        _STATE[key] = None
    return _STATE[key]


def scene_set():
    if "scene" in _STATE:
        return _STATE["scene"]
    s = set(P["scene"])
    try:
        import csv
        with io.open(SCENE_CSV, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                t = (r.get("tag") or "").strip().lower().replace("_", " ")
                if t and (r.get("类") in ("场景", "环境")):
                    s.add(t)
    except Exception:
        pass
    _STATE["scene"] = s
    return s


def wiki_known():
    if "wiki" in _STATE:
        return _STATE["wiki"]
    s = set()
    if os.path.exists(WIKI):
        s = {l.strip().replace(" ", "_").lower() for l in io.open(WIKI, encoding="utf-8") if l.strip()}
    # R17 场景 DLC：模型认识的造景词，不在 wiki/词库，按“已知”放行 ⑨
    try:
        import json as _json
        _fp = os.path.join(dhz_paths.ROOT, "data", "168_scene_dlc.json")
        _d = _json.load(io.open(_fp, encoding="utf-8"))
        for _c in (_d.get("categories") or {}).values():
            for _w in (_c.get("spaces") or []) + (_c.get("grounds") or []) + (_c.get("anchors") or []):
                s.add(_w.replace(" ", "_").lower())
        for _w in _d.get("env") or []:
            s.add(_w.replace(" ", "_").lower())
    except Exception:
        pass
    # 画师锚：61_artist索引.csv 的 by <artist>，规则 07 §E24 只写真 tag
    try:
        import csv as _csv
        _af = os.path.join(dhz_paths.ROOT, "data", "61_artist_index.csv")
        if os.path.exists(_af):
            with io.open(_af, encoding="utf-8-sig", newline="") as _f:
                for _r in _csv.DictReader(_f):
                    _a = (_r.get("artist_tag") or "").strip()
                    if _a:
                        s.add(("by " + _a).replace(" ", "_").lower())
    except Exception:
        pass
    _STATE["wiki"] = s
    return s


def lexicon():
    if "lex" in _STATE:
        return _STATE["lex"]
    e, d = set(), set()
    flat = os.path.join(os.path.dirname(LEX_DB), "lexicon_states.txt")
    if os.path.exists(flat):
        with io.open(flat, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if not line:
                    continue
                k, _, v = line.partition("\t")
                if k == "E":
                    e.add(v)
                elif k == "M":
                    d.add(v)
    else:
        try:
            db = sqlite3.connect(LEX_DB)
            cur = db.cursor()
            cur.execute("select name from tags where posts>0")
            e = {r[0] for r in cur.fetchall()}
            cur.execute("select alias from aliases")
            d = {r[0] for r in cur.fetchall()}
            db.close()
        except Exception:
            pass
    _STATE["lex"] = (e, d)
    return _STATE["lex"]


def lexicon_state(tag):
    t = tag.replace(" ", "_").lower()
    e, d = lexicon()
    if t in e:
        return "E"
    if t in d:
        return "M"
    if t in wiki_known():
        return "W"
    # XX_(species) 物种限定词：基词已知即按已知词放行（避免新物种写法被⑨词库误报）
    if t.endswith("_(species)") and (t[:-10] in e or t[:-10] in d):
        return "W"
    return "-"


# ---------------- prompt 解析 ----------------
def _clean(t):
    t = t.strip()
    for _ in range(5):
        before = t
        t = re.sub(r"^\(([^()]*)\)$", r"\1", t).strip()
        t = re.sub(r"^\[([^\[\]]*)\]$", r"\1", t).strip()
        if t.startswith(("(", "[")):
            t = t[1:].strip()
        if t.endswith((")", "]")) and "(" not in t and "[" not in t:
            t = t[:-1].strip()
        t = re.sub(r"::[\d.]*\s*$", "", t).strip()
        t = re.sub(r":[\d.]+\s*$", "", t).strip()
        if t == before:
            break
    return t.lower()


def norm_tokens(prompt):
    out = []
    for seg in prompt.split("BREAK"):
        for raw in seg.split(","):
            if raw.strip():
                t = _clean(raw)
                if t:
                    out.append(t)
    return out


def find_bracket_groups(prompt):
    return re.findall(r"\[([^\[\]]*?)::([\d.]+)\]", prompt)


# ---------------- 规则处理器 ----------------
def _break_count(ctx, rp, msg):
    n = len(re.findall(r"\bBREAK\b", ctx["plain"]))
    # ver0.60 r9：BREAK 开关关闭时允许 0 个 BREAK（开关本身会关 BREAK）；
    # 默认（break_required=True）行为不变：必须恰好 rp["exact"] 个。
    if not ctx.get("break_required", True):
        if n == 0:
            return [("OK", msg["ok"].format(n=n))]
        return [("ERROR", msg["bad"].format(n=n))]
    if n == rp["exact"]:
        return [("OK", msg["ok"].format(n=n))]
    return [("ERROR", msg["bad"].format(n=n))]


def _style_pair(ctx, rp, msg):
    pairs = P["style_pairs"]
    hits = [(name, pair) for name, pair in pairs
            if pair[0] in ctx["set"] or pair[1] in ctx["set"]]
    if not hits:
        return [("OK", msg["none"])]
    if len(hits) > 1:
        return [("ERROR", msg["multi"].format(names=" / ".join(h[0] for h in hits)))]
    name, pair = hits[0]
    miss = [w for w in pair if w not in ctx["set"]]
    if miss:
        return [("ERROR", msg["miss"].format(name=name, miss=miss))]
    return [("OK", msg["ok"].format(name=name))]


def _weight_group(ctx, rp, msg):
    grp = find_bracket_groups(ctx["plain"])
    if len(grp) > rp["max"]:
        return [("ERROR", msg["multi"].format(n=len(grp)))]
    if len(grp) == 1:
        inner = [x.strip().lower() for x in grp[0][0].split(",") if x.strip()]
        bad = [x for x in inner if x in rp["forbid_inner"]]
        if bad:
            return [("ERROR", msg["bad"].format(bad=bad))]
        return [("OK", msg["ok"].format(n=len(inner)))]
    return []


def _light_source(ctx, rp, msg):
    shade = bool(ctx["set"] & set(rp["shade"]))
    src = bool(ctx["set"] & set(rp["sources"]))
    if shade and not src:
        return [("WARN", msg["warn"])]
    if src:
        return [("OK", msg["ok"])]
    return []


def _artist_max(ctx, rp, msg):
    artists = [t for t in ctx["toks"] if t.startswith(rp["prefix"])]
    if len(artists) > rp["max"]:
        return [("WARN", msg["warn"].format(n=len(artists), names=str(artists)))]
    if artists:
        return [("OK", msg["ok"].format(name=artists[0][len(rp["prefix"]):]))]
    return []


def _background(ctx, rp, msg):
    scene = scene_set()
    scene_toks = (ctx["set"] & scene) - set(P["light_src"]) - set(rp["optics"])
    n = len(scene_toks)
    out = []
    if rp["detail_word"] in ctx["set"]:
        out.append(("WARN", msg["detail"]))
    if n > rp["scene_max"]:
        out.append(("WARN", msg["many"].format(n=n)))
    elif n:
        out.append(("OK", msg["ok"].format(n=n)))
    return out


def _compose_ing(ctx, rp, msg):
    compose = set(rp["compose"])
    noise = set(rp["noise"])

    def is_action(t):
        if t in compose or not re.search(r"\w+ing\b", t):
            return False
        return not (set(t.split()) & noise)

    if (ctx["set"] & compose) and not any(is_action(t) for t in ctx["toks"]):
        return [("WARN", msg["warn"])]
    return []


def _organ_state(ctx, rp, msg):
    if (ctx["set"] & set(rp["states"])) and not (ctx["set"] & set(rp["nouns"])):
        return [("WARN", msg["warn"])]
    return []


def _mature_gender(ctx, rp, msg):
    if rp["word"] in ctx["set"] and not (ctx["set"] & set(rp["genders"])):
        return [("WARN", msg["warn"])]
    return []


def _female_short_hair(ctx, rp, msg):
    if rp["gender"] in ctx["set"] and rp["hair"] in ctx["set"]:
        return [("WARN", msg["warn"])]
    return []


def _depth_chain(ctx, rp, msg):
    if rp["hdr"] in ctx["set"]:
        return [("ERROR", msg["hdr"])]
    out = []
    if ctx["set"] & set(rp["dr"]):
        out.append(("OK", msg["dr"]))
    if rp["dof"] in ctx["set"]:
        out.append(("OK", msg["dof"]))
    return out


def _teeth(ctx, rp, msg):
    if rp["word"] in ctx["set"] and not (ctx["set"] & set(rp["unless"])):
        return [("ERROR", msg["msg"])]
    return []


def _absolute_words(ctx, rp, msg):
    return [("WARN", msg["warn"].format(w=w)) for w in rp["words"] if w in ctx["plain"]]


def _nudity_cover(ctx, rp, msg):
    """K：nude 视为裸体。有生殖器词（NSFW）时裸体成立；
    无生殖器词（SFW）时必须带 crotch_tuft / featureless_crotch 遮蔽词。"""
    nude = set(rp.get("nude") or ["nude"])
    toks = ctx["set"]
    if not (toks & nude):
        return []
    gen = set(rp.get("genital") or ())
    has_gen = bool(toks & gen)
    if not has_gen:
        for t in toks:
            parts = set(re.split(r"[_\-\s]+", str(t).lower()))
            if parts & {"penis", "balls", "testicle", "testicles", "vulva",
                        "cloaca", "anus", "pussy", "vagina"}:
                has_gen = True
                break
    if has_gen:
        return [("OK", msg.get("ok") or "nude：NSFW 裸体")]
    if toks & set(rp.get("cover") or ()):
        return [("OK", msg.get("ok") or "nude：SFW 已遮蔽")]
    return [("WARN", msg.get("warn")
             or "nude 视为裸体：无生殖器（SFW）时应带 crotch_tuft 或 featureless_crotch")]


def _lexicon(ctx, rp, msg):
    # 画师锚写作 <by a, by b>，token 会带尖括号和 "by " 前缀
    def _tok(t):
        t = t.strip().strip("<>").strip()
        return t[3:].strip() if t.startswith("by ") else t
    ignore = set(rp["ignore"])
    prefixes = tuple(rp["media"])
    unknown = [t for t in ctx["toks"]
               if lexicon_state(_tok(t)) == "-" and len(t) > rp["min_len"] - 1
               and t not in ignore and not t.startswith(prefixes)]
    if unknown:
        preview = ", ".join(unknown[:rp["max_preview"]])
        if len(unknown) > rp["max_preview"]:
            preview += "..."
        return [("WARN", msg["warn"].format(n=len(unknown), list=preview))]
    return [("OK", msg["ok"])]


HANDLERS = {
    "break_count": _break_count,
    "style_pair": _style_pair,
    "weight_group": _weight_group,
    "light_source": _light_source,
    "artist_max": _artist_max,
    "background": _background,
    "compose_ing": _compose_ing,
    "organ_state": _organ_state,
    "mature_gender": _mature_gender,
    "female_short_hair": _female_short_hair,
    "depth_chain": _depth_chain,
    "teeth": _teeth,
    "absolute_words": _absolute_words,
    "lexicon": _lexicon,
    "nudity_cover": _nudity_cover,
}
MSG_KEYS = ("ok", "bad", "none", "multi", "miss", "warn", "detail", "many",
            "hdr", "dr", "dof", "msg")


def check(prompt, break_required=True):
    toks = norm_tokens(prompt)
    ctx = {"toks": toks, "set": set(toks), "plain": prompt,
           "break_required": bool(break_required)}
    out = []
    for rule in RULES["check"]:
        fn = HANDLERS.get(rule["kind"])
        if not fn:
            continue
        msg = {k[4:]: rule["msg_" + k[4:]] for k in MSG_KEYS if "msg_" + k[4:] in rule}
        msg = {"ok": rule.get("msg_ok"), "bad": rule.get("msg_bad"),
               "none": rule.get("msg_none"), "multi": rule.get("msg_multi"),
               "miss": rule.get("msg_miss"), "warn": rule.get("msg_warn"),
               "detail": rule.get("msg_detail"), "many": rule.get("msg_many"),
               "hdr": rule.get("msg_hdr"), "dr": rule.get("msg_dr"),
               "dof": rule.get("msg_dof"), "msg": rule.get("msg")}
        for level, text in fn(ctx, _resolved(rule), msg):
            out.append((level, rule.get("label") or rule["id"], text))
    return out


def gate_rule(rule_id):
    for r in RULES["gate"]:
        if r["id"] == rule_id:
            return r
    return None


def gate_rules():
    return RULES["gate"]


def params_param(name):
    return P[name]
