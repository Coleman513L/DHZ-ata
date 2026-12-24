# -*- coding: utf-8 -*-
"""assemble_caption.py —— DHZ 衔接器（ver0.60 试验）：把装配后的 spec 渲染成手写风格的英文 caption。

定位：
- 输入是 design()/design_duo() 的 spec（已含全部抽签结果与 overlay 改名后的词），不是最终 tag 串；
  所以不解析括号、权重、BREAK，也不会重新抽任何东西。
- 输出是一段连续的英文描述（无质量串、无权重、无 BREAK、无否定句），供 LLM 文本编码器类模型使用。
- 纯离线、确定性：同 spec → 同文本。
- 英文词保持 spec 原样（只把下划线换成空格），用英语虚词/句式把它们接起来；
  少数常见词（视角、视线等）走短词组表，避免生硬直译。
- 句式（ver0.60 r2， 反馈）：少逗号、成句；主体短语把 物种/形态 + 性别年龄 + 体型
  并成一句（"an anthropomorphic furry weasel mature female in athletic build with soft abs and wide hips"），
  特征/发眼另起一句，长列表按槽位截断（场景 3 / 光 2 / 光位 1 / 前景 2 / 限时 1 / 动作 2 / 表情 2）。
"""
import re

_STYLE = {
    "厚涂": "semi-impasto painterly",
    "2D": "2D flat-color anime",
    "3D": "3D-rendered",
    "写实": "photorealistic",
}

_SPECIAL = {
    "looking at viewer": "looking at the viewer",
    "looking_back": "looking back",
    "looking_back_at_viewer": "looking back at the viewer",
    "looking_aside": "looking aside",
    "looking_down": "looking down",
    "looking_up": "looking up",
    "glancing_back": "glancing back",
    "eye_contact": "making eye contact with the viewer",
    "eye_roll": "rolling the eyes",
    "looking_through_legs_at_viewer": "looking through the legs at the viewer",
    "front_view": "from the front",
    "from_side": "from the side",
    "rear_view": "from behind",
    "first_person_view": "first-person view",
    "low-angle_view": "a low-angle view",
    "high-angle_view": "a high-angle view",
    "worm's-eye_view": "a worm's-eye view",
    "bird's-eye_view": "a bird's-eye view",
    "dutch_angle": "a dutch angle",
    "dynamic_angle": "a dynamic angle",
    "foreshortening": "foreshortening",
    "from_above": "a view from above",
    "high_angle": "a high angle",
    "upper body": "an upper-body shot",
    "cowboy shot": "a cowboy shot",
    "wide shot": "a wide shot",
    "full body": "a full-body shot",
    "close up": "a close-up shot",
    "half-closed_eyes": "half-closed eyes",
    "half-closed eyes": "half-closed eyes",
}

_ANTHRO = {}  # ：anthro 不译成 anthropomorphic（少耳朵会被读成拟人）
_GARMENT_STATES = ("fully clothed", "partially clothed", "bottomless", "topless", "clothed")
_EXPR_ART = {
    "smile": "a smile", "grin": "a grin", "smirk": "a smirk", "frown": "a frown",
    "laugh": "a laugh", "wink": "a wink", "scowl": "a scowl", "blep": "a blep",
    "smug": "a smug look", "angry": "an angry look", "happy": "a happy look",
    "playful": "a playful look", "shy": "a shy look", "pouting": "a pout",
}
_VIEW_SPECIAL = {
    "low-angle_view": "a low-angle view",
    "high-angle_view": "a high-angle view",
    "worm's-eye_view": "a worm's-eye view",
    "bird's-eye_view": "a bird's-eye view",
    "dutch_angle": "a dutch angle",
    "dynamic_angle": "a dynamic angle",
    "foreshortening": "foreshortening",
}
_SINGULAR_ORGAN_HEADS = {"butt", "vulva", "penis", "sheath", "anus", "clitoris", "pussy", "tail", "knot", "womb", "ass"}
_HAIR_STYLES = {
    "ponytail": "ponytail", "side ponytail": "side ponytail", "twintails": "twintails",
    "braid": "braid", "braided": "braid", "hime cut": "hime cut", "bob cut": "bob cut",
    "updo": "updo", "twin braids": "twin braids", "side braid": "side braid",
}


def _cap(s):
    return (s[:1].upper() + s[1:]) if s else s


def _a(word):
    """不定冠词 a/an（按首字母元音粗判）。"""
    w = (word or "").strip()
    if not w:
        return "a"
    return "an " + w if w[0].lower() in "aeiou" else "a " + w


def _w(tag):
    s = str(tag).strip()
    if not s:
        return ""
    if s in _SPECIAL:
        return _SPECIAL[s]
    sl = s.lower()
    if sl in _SPECIAL:
        return _SPECIAL[sl]
    s = s.replace("_", " ")
    s = re.sub(r"\s+", " ", s).strip()
    if s.lower() in _SPECIAL:
        return _SPECIAL[s.lower()]
    return s


def _tagw(tag):
    """物种/形态用：anthro 原样保留（不译成 anthropomorphic）。"""
    w = _w(tag)
    return _ANTHRO.get(w.lower(), w)


def _tags(spec, key):
    v = (spec or {}).get(key) or []
    if isinstance(v, str):
        v = [v]
    out = []
    for x in v:
        if isinstance(x, (list, tuple)):
            out.extend(str(y).strip() for y in x if str(y).strip())
        else:
            s = str(x).strip()
            if s:
                out.append(s)
    return out


def _join(items, conj="and"):
    """英文列举：无牛津逗号（x, y and z），少一个逗号。"""
    xs = [str(x).strip() for x in (items or []) if str(x).strip()]
    if not xs:
        return ""
    if len(xs) == 1:
        return xs[0]
    if len(xs) == 2:
        return xs[0] + " " + conj + " " + xs[1]
    return ", ".join(xs[:-1]) + " " + conj + " " + xs[-1]


def _dedup(items):
    out = []
    seen = set()
    for x in items:
        k = str(x).lower()
        if k and k not in seen:
            seen.add(k)
            out.append(x)
    return out


def _take(items, n):
    return list(items)[:n]


_MULTI_OK = {"a", "an", "the", "and", "with", "in", "of", "on", "to", "by", "or", "as"}


def _dedup_words(s):
    """去掉同句中重复的实词（保留虚词重复），如 taur … taur build → taur … build。"""
    out = []
    seen = set()
    for w in str(s).split():
        k = w.lower()
        if k in seen and k not in _MULTI_OK:
            continue
        if k not in seen:
            seen.add(k)
        out.append(w)
    return " ".join(out)


def _artists(spec):
    names = []
    for chunk in _tags(spec, "画师"):
        for p in str(chunk).split(","):
            p = p.strip()
            if p.lower().startswith("by "):
                p = p[3:].strip()
            if p:
                names.append(p)
    return _dedup(names)


def _gender_age(spec):
    """性别 + 年龄合成一个短语（如 'mature female'）。"""
    words = []
    for tok in _tags(spec, "年龄") + _tags(spec, "性别"):
        for part in _w(tok).split():
            pl = part.lower()
            if pl and pl not in words:
                words.append(pl)
    return " ".join(words)


def _hair_eyes_parts(spec):
    """把「发/眼」槽拆成 发型短语 + 眼睛短语。"""
    hair_desc = []
    hair_style = ""
    eye_main = ""
    eye_extra = []
    other = []
    for t in _tags(spec, "发/眼"):
        tl = _w(t).lower()
        if "hair" in tl or tl in _HAIR_STYLES or tl == "bun":
            if tl in ("hair bun", "bun"):
                hair_style = "bun"
            elif tl in _HAIR_STYLES:
                hair_style = _HAIR_STYLES[tl]
            elif tl.endswith(" hair"):
                hair_desc.append(tl[:-5].strip())
            elif tl == "hair":
                pass
            else:
                hair_desc.append(tl)
        elif "eye" in tl or "pupil" in tl:
            if "pupil" in tl:
                eye_extra.append(tl)
            elif not eye_main:
                eye_main = tl
            else:
                eye_extra.append(tl)
        else:
            other.append(tl)
    out = []
    if hair_desc or hair_style:
        lens = ["very long", "absurdly long", "long", "medium", "short"]
        ordered = [w for w in lens if w in hair_desc] + [w for w in hair_desc if w not in lens]
        hp = " ".join(ordered) + (" hair" if ordered else "hair")
        if hair_style:
            hp += " in a " + hair_style
        out.append(hp)
    if eye_main:
        ep = eye_main
        if eye_extra:
            ep += " with " + _join(_dedup(eye_extra))
        out.append(ep)
    out.extend(other)
    return out


def _traits(spec):
    """特征 + 发/眼 → 一句 "The character has ..." 的内容。"""
    items = [_w(t) for t in _tags(spec, "特征")]
    items += _hair_eyes_parts(spec)
    return _join(_dedup(items))


def _build_parts(spec):
    """体型：第一项作 build 形状（athletic），其余作 "with ..." 细节（soft abs and wide hips）。"""
    ts = [_w(t) for t in _tags(spec, "体型")]
    if not ts:
        return "", []
    return ts[0], ts[1:]


def _clothing(spec):
    ts = [_w(t) for t in _tags(spec, "服装")]
    if not ts:
        return ""
    lead = [t for t in ts if t.lower() in _GARMENT_STATES]
    rest = [t for t in ts if t not in lead]
    out = []
    if lead:
        out.append(_join(lead))
    if rest:
        out.append("wearing " + _join(rest))
    return " and ".join(out)


def _organ_np(tags):
    """器官短语：按中心词归并形容词（breasts + huge_breasts + pointy_breasts → huge pointy breasts）。"""
    groups = []
    idx = {}
    for t in tags:
        words = t.split()
        if not words:
            continue
        head = words[-1]
        adj = words[:-1]
        if head in idx:
            idx[head][1].extend(adj)
        else:
            g = [head, list(adj)]
            idx[head] = g
            groups.append(g)
    out = []
    for head, adj in groups:
        np = " ".join(_dedup(adj) + [head])
        if head in _SINGULAR_ORGAN_HEADS:
            np = _a(np)
        out.append(np)
    return _join(out)


def _organs(spec):
    ts = [_w(t) for t in _tags(spec, "器官")]
    if not ts:
        return ""
    nude = any(t.lower() == "nude" for t in ts)
    rest = [t for t in ts if t.lower() != "nude"]
    np = _organ_np(rest) if rest else ""
    if nude:
        return "nude" + (" with " + np if np else "")
    return ("with " + np) if np else ""


def _states(spec):
    ts = [_w(t) for t in _tags(spec, "状态")]
    return _join(ts)


def _actions(spec):
    return _join([_w(t) for t in _take(_tags(spec, "动作"), 2)])


def _expr(spec):
    ts = []
    for t in _take(_tags(spec, "表情"), 2):
        w = _w(t)
        ts.append(_EXPR_ART.get(w.lower(), w))
    return _join(ts)


def _gaze(spec):
    ts = [_w(t) for t in _tags(spec, "视线")] + [_w(t) for t in _tags(spec, "眼向")]
    return _join(_dedup(ts))


def _camera_clause(spec):
    cam = [_w(t) for t in _tags(spec, "机位")]
    shot = [_w(t) for t in _tags(spec, "景别")]
    aux = [_w(t) for t in _tags(spec, "辅助视角")]
    bits = []
    if cam:
        bits.append(_join(cam))
    if shot:
        bits.append("in " + _join(shot))
    if aux:
        bits.append("with " + _join(_VIEW_SPECIAL.get(a.lower(), a) for a in aux))
    return ("The view is " + " ".join(bits) + ".") if bits else ""


def _pov_clause(spec):
    ts = [_w(t) for t in _tags(spec, "POV")]
    ts = [t for t in ts if t.lower() != "first-person view"]
    if not ts:
        return ""
    return "The scene is seen from a first-person POV (" + _join(ts) + ")."


def _scene_clause(spec):
    sc = _take([_w(t) for t in _tags(spec, "场景")], 3)
    li = _take([_w(t) for t in _tags(spec, "光")], 2)
    lp = _take([_w(t) for t in _tags(spec, "光位")], 1)
    fg = _take([_w(t) for t in _tags(spec, "前景")], 2)
    tm = _take([_w(t) for t in _tags(spec, "限时")], 1)
    sents = []
    if sc:
        sents.append("The scene is set in " + _join(sc) + ".")
    if li or lp:
        s = ""
        if li:
            s = "It is lit by " + _join(li)
        if lp:
            s += (" with " if s else "With ") + _join(lp)
        sents.append(_cap(s) + ".")
    comp = []
    if fg:
        comp.extend(fg)
    if tm:
        comp.append(_join(tm) + " in the air")
    if comp:
        sents.append("The composition includes " + _join(comp) + ".")
    return " ".join(sents)


def _style_head(spec):
    styles = _tags(spec, "画风")
    if not styles:
        return "A digital artwork"
    s = styles[0]
    st = _STYLE.get(s, _w(s))
    return "A digital artwork rendered in a %s style" % st


def _opening(spec, nsfw):
    head = _style_head(spec)
    if nsfw:
        return head + ", specified nsfw sexually explicit uncensored pornographic content, depicts:"
    return head + " depicts:"


def _np_head(sp):
    """把物种/形态列表接成名词短语：an anthropomorphic pokemon flareon。"""
    if not sp:
        return ""
    if len(sp) == 1:
        return _a(sp[0])
    return _a(sp[0]) + " " + " ".join(sp[1:])


def _solo_body(spec):
    sents = []
    # 段序按手写样本：数量+物种 → 特征/发眼/体色 → 性别年龄/体型 → 服装/器官 → 气液/状态 → 动作/表情/视线 → 镜头 → 场景/光 → 画师
    # --- 第 1 句：数量 + 物种/形态 + 特征/发·眼（手写样本把发眼/体色接在物种后面） ---
    cnt_ts = _tags(spec, "数量")
    cnt = _w(cnt_ts[0]).lower() if cnt_ts else "solo"
    sp = _dedup([_tagw(x) for x in (_tags(spec, "物种") + _tags(spec, "形态"))])
    tr = _traits(spec)
    lead = cnt
    if sp:
        lead += ", " + _np_head(sp)
    if tr:
        lead += " with " + tr
    sents.append(_cap(_dedup_words(lead)) + ".")
    # --- 第 2 句：性别年龄 + 体型（手写样本放在发眼/体色之后） ---
    ga = _gender_age(spec)
    shape, details = _build_parts(spec)
    b = ""
    if ga:
        b = "a " + ga
    if shape:
        b += ((" in " + shape + " build") if b else ("in " + shape + " build"))
        if details:
            b += ", with " + _join(details)
    elif details:
        b += ((", with " if b else "with ") + _join(details))
    if b:
        sents.append(_cap(b) + ".")
    # --- 第 3 句：服装 / 器官 ---
    cl = _clothing(spec)
    org = _organs(spec)
    if cl and org:
        joiner = ", " if org.startswith("with ") else " and "
        sents.append("The character is " + cl + joiner + org + ".")
    elif cl or org:
        sents.append("The character is " + (cl or org) + ".")
    fl = _join([_w(t) for t in _tags(spec, "气液")])
    if fl:
        sents.append("There are " + fl + ".")
    # --- 第 3b 句：状态 ---
    st_ts = _tags(spec, "状态")
    if st_ts:
        after = [t for t in st_ts if _w(t).lower().startswith("after ")]
        other = [t for t in st_ts if t not in after]
        if after:
            sents.append("The scene takes place " + _join([_w(t).lower() for t in after]) + ".")
        if other:
            sents.append("The character is " + _join([_w(t) for t in other]) + ".")
    # --- 第 4 句：动作 / 表情 / 视线 ---
    ac = _actions(spec)
    ex = _expr(spec)
    gz = _gaze(spec)
    sent = ""
    if ac:
        sent = "The character is " + ac
    if ex:
        sent += (" with " if sent else "The character has ") + ex
    if gz:
        sent += (", " if sent else "") + gz
    if sent:
        sents.append(_cap(sent) + ".")
    # --- 第 5 句：POV + 机位/景别/辅助视角 ---
    pov = _pov_clause(spec)
    if pov:
        sents.append(pov)
    cam = _camera_clause(spec)
    if cam:
        sents.append(cam)
    # --- 第 6 句：场景/光/光位/前景/限时 ---
    scn = _scene_clause(spec)
    if scn:
        sents.append(scn)
    # --- 第 7 句：画师 ---
    arts = _artists(spec)
    if arts:
        sents.append("Art by " + _join(arts) + ".")
    return " ".join(sents)


def _person_desc(tags):
    """双人 A/B 标签列表 → 短语描述。"""
    ts = [_tagw(t) if str(t).lower() == "anthro" else _w(t) for t in _take(tags, 12)]
    if not ts:
        return ""
    return _join(ts)


def _duo_body(spec):
    sents = []
    ga = _dedup(_tags(spec, "性别"))
    sp = _dedup(_tags(spec, "物种"))
    cols = _dedup(_tags(spec, "体色"))
    A = _tags(spec, "A")
    B = _tags(spec, "B")
    rel = [_w(t) for t in _tags(spec, "关系")]
    inter = [_w(t) for t in _tags(spec, "互动")]
    # 1: 双人总述
    first = "Duo"
    if sp:
        first += ", " + _join([_w(x) for x in sp])
    if ga:
        first += " " + _join([_w(x) for x in ga])
    if cols:
        first += " with " + _join([_w(x) for x in cols])
    if rel:
        first += " in a " + _join(rel) + " relationship"
    sents.append(_cap(first) + ".")
    # 2: A / B
    a_txt = _person_desc(A)
    b_txt = _person_desc(B)
    if a_txt:
        sents.append("The first character is " + a_txt + ".")
    if b_txt:
        sents.append("The second character is " + b_txt + ".")
    # 3: 体量 / 贯穿方 / 受体
    bits = []
    vol = (spec or {}).get("体量")
    if isinstance(vol, (list, tuple)) and len(vol) == 2:
        bits.append("their sizes are %s and %s" % (vol[0], vol[1]))
    pen = (spec or {}).get("贯穿方")
    recv = (spec or {}).get("受体")
    if pen:
        bits.append("the penetrating partner is " + _w(pen))
    if recv:
        bits.append("the receiving partner is " + _w(recv))
    if bits:
        sents.append(_cap("; ".join(bits)) + ".")
    # 4: 互动
    if inter:
        sents.append("Their interaction includes " + _join(_take(inter, 8)) + ".")
    # 5: 场景等与单人共用
    scn = _scene_clause(spec)
    if scn:
        sents.append(scn)
    fl = _join([_w(t) for t in _tags(spec, "气液")])
    if fl:
        sents.append("There are " + fl + ".")
    arts = _artists(spec)
    if arts:
        sents.append("Art by " + _join(arts) + ".")
    return " ".join(sents)


def _guess_duo(spec):
    if (spec or {}).get("A") or (spec or {}).get("B"):
        return True
    cnt = _tags(spec, "数量")
    return any("duo" in str(x).lower() for x in cnt)


def render_caption(spec, nsfw=False):
    """把一份 spec 渲染成英文 caption 段落（单段，逗号/句号分隔）。"""
    spec = spec or {}
    try:
        head = _opening(spec, bool(nsfw))
        body = _duo_body(spec) if _guess_duo(spec) else _solo_body(spec)
        if body:
            body = body[:1].lower() + body[1:]
        txt = head + " " + body
        return re.sub(r"\s+", " ", txt).strip()
    except Exception:
        # 任何意外都不让 GUI/CLI 崩：退化成空 caption
        return ""


def word_count(text):
    try:
        return len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-/]*", str(text or "")))
    except Exception:
        return 0
