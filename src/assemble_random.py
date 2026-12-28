"""assemble_random.py —— 带约束的「设计式」随机组装（不是纯随机拼词）。

纯随机会拼出「feraligatr + toeless_legwear + prison」这种东西，所以这里先选主题
（场景 / 光 / 服装 / 动作成组），再在主题内随机取词；其余槽从 139 里按「有帖真词、
语料 ≥ 8 次」筛完再抽。

用法：
    python assemble_random.py                 # 随机 seed
    python assemble_random.py --seed 42       # 复现
    python assemble_random.py --tries 10      # 抽到自检 0 ERROR
"""
import argparse
import csv
import io
import json
import os
import random
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assemble as A
import check_prompt
import rules_loader as RL

ARCH = A.ARCH
RULES = RL.RULES
P = RL.P
ing_pat = re.compile(r"\b\w+ing\b")


def set_break(enabled):
    """GUI 的 BREAK 分段开关：False 时装配阶段就不发 BREAK。"""
    A.BREAK_ENABLED = bool(enabled)


def set_weights(enabled):
    """ver0.60 r7：权重开关——False 时光位/限时不发括号/权重语法。"""
    A.WEIGHTS_ENABLED = bool(enabled)


def set_prepend(enabled):
    """ver0.60 r7：前置开关——质量/画师/画风移到主体之前。"""
    A.PREPEND_QUALITY = bool(enabled)


# 两个一键门。furry 默认开；人类默认关（默认 0 人类相关）。
FURRY_ENABLED = True
HUMAN_ENABLED = False


def set_furry_enabled(enabled):
    global FURRY_ENABLED
    FURRY_ENABLED = bool(enabled)


def set_human_enabled(enabled):
    global HUMAN_ENABLED
    HUMAN_ENABLED = bool(enabled)


# ---- 61B HOT：五树热度加权开关 ----
# 数据：data/186_hot_20261211.json（2026-12-11 e621-latest.csv 快照，五树各算 p25 低热门槛与 sqrt 权重）
HOT_ENABLED = False
_HOT_CACHE = None


def set_hot_enabled(enabled):
    global HOT_ENABLED
    HOT_ENABLED = bool(enabled)


def _hot_data():
    global _HOT_CACHE
    if _HOT_CACHE is None:
        _HOT_CACHE = {}
        path = os.path.join(ARCH, "186_hot_20261211.json")
        try:
            with io.open(path, encoding="utf-8") as f:
                _HOT_CACHE = json.load(f) or {}
        except (OSError, ValueError):
            _HOT_CACHE = {}
    return _HOT_CACHE


def _hot_tree(name):
    if not HOT_ENABLED:
        return None
    return (_hot_data().get("trees") or {}).get(name)


def _hot_weight(tree, tag):
    """HOT 开时返回热度权重；None = 不在候选 / 缺失热度 / 低热度（本树 p25 以下）。"""
    t = _hot_tree(tree)
    if not t:
        return None
    tag = str(tag)
    p = (t.get("tags") or {}).get(tag)
    if p is None:
        return None
    if p < int(t.get("threshold_posts") or 0):
        return None
    w = (t.get("weights") or {}).get(tag)
    if w is None:
        med = float(t.get("median_posts") or 0)
        w = ((float(p) / med) ** 0.5) if med else 0.0
    return float(w) if w > 0 else None


def _hot_scaled(weights, tree):
    """按 HOT 过滤 + 加权（w × sqrt(posts/median)）；全部落选时退回原权重，避免池空。"""
    if not weights or not HOT_ENABLED:
        return weights
    out = {}
    for k, w in weights.items():
        hw = _hot_weight(tree, k)
        if hw is None:
            continue
        out[k] = max(0.0, w) * hw
    return out if out else weights


def _hot_choice(rng, pool, tree):
    """列表池的 HOT 加权抽取；池空返回 None，全部落选退回 rng.choice(pool)。"""
    if not pool:
        return None
    if HOT_ENABLED:
        got = [(x, _hot_weight(tree, x)) for x in pool]
        got = [(x, w) for x, w in got if w is not None]
        if got:
            return rng.choices([x for x, _ in got], weights=[w for _, w in got])[0]
    return rng.choice(pool)


def _hot_filter_tags(tags, tree):
    """HOT 开时把列表里属于该树候选、但低热/缺失的标签剔掉（不是候选的标签不动）。"""
    if not HOT_ENABLED:
        return tags
    cand = ((_hot_data().get("trees") or {}).get(tree) or {}).get("tags") or {}
    return [x for x in tags if (x not in cand) or (_hot_weight(tree, x) is not None)]

THEMES = RULES["themes"]


def _pick_theme(rng):
    """主题按 theme_weights 加权抽；缺省时退回均分（旧规则兼容）。

    用户反馈：街拍（alley/street/night/neon）在均分下占 1/6，
    每 6 条就有一条赛博朋克底子，压到 0.08。
    """
    names = list(THEMES)
    tw = P.get("theme_weights") or {}
    if tw:
        ws = [max(0.0, float(tw.get(n, 0.0))) for n in names]
        if sum(ws) > 0:
            return rng.choices(names, weights=ws, k=1)[0]
    return rng.choice(names)

_BAN_SCENE = set((P.get("media_only_words") or []) + (P.get("light_only_words") or []))
# ---- 全部策略值来自 150_规则表_rules.json（改规则不改代码）----
FEATURE_FORBID = set(P["feature_always_forbid"])
# 特征槽强度门（2026-12-11）：只收「决定性外观」，不收部位名。
# 说明：「hair 这种只有发长没有发色的特征词偏弱」；弱词在 139 里标 状态=弱词，全局过滤。
# ---- 体色轴（2026-12-11）：body 下分 skin / fur，scales / feathers 另起一套 ----
SURFACE_HUES = list(P["surface_hues"])
SURFACE_COLORS = {s: [f"{h}_{s}" for h in SURFACE_HUES] for s in P["surfaces"]}
COLOR_SUFFIXES = tuple(P["color_suffixes"])
PATTERN_FEAT = set(P["pattern_feat"])          # markings 是统称，不与 spots/stripes 叠加
STRUCT_FEAT = set(P["struct_feat"])            # 过类群门：horn/antlers/fangs 有角类群；mane 马科
# ---- 发/眼（必写档）：hair 必须带颜色，发长/发型只作修饰 ----
HAIR_COLORS = list(P["hair_colors"])
HAIR_LEN_F = list(P["hair_len_female"])
HAIR_LEN_M = list(P["hair_len_male"])
HAIR_STYLE = list(P["hair_styles"])
EYE_COLORS = list(P["eye_colors"])
ALIAS_FIX = dict(RL.A)
# 黑名单：这两个词直接弃用，任何池子都不许再产出
FORBIDDEN = set(P.get("forbidden_tags") or ())
# 哺乳类不带的特征词（拼在一起会闹笑话：polar_bear + scales）
NON_FUR_FEATURES = set(P["non_fur_features"])
STATE_ORDER = list(P["state_ok"])   # 按规则表顺序遍历：set 迭代顺序随进程哈希变，会破坏可复现
STATE_OK = set(P["state_ok"])


def _state_pool(by, nsfw=False, acts=None, cloaca=False):
    """状态池：state_ok ∩ 139 状态行，不含 after_*（ver0.60 r10 起 after_* 走 _after_pool，进动作槽）；NSFW-only 状态加门；已被动作占用的词不重复。"""
    _no = set(P.get("state_nsfw_only") or ())
    _used = set(acts or ())
    return [v for v in STATE_ORDER
            if not str(v).startswith("after_")
            and v not in _used
            and (nsfw or v not in _no)
            and (cloaca or "cloaca" not in str(v).lower())
            and any(r["_v"] == v for r in by.get("状态", []))]


_AFTER_KW = {
    "oral": ("oral", "fellatio", "cunnilingus", "rimming", "deep_throat", "irrumatio",
             "autocunnilingus", "autofellatio", "autocloacalingus", "autotonguejob",
             "autobeakjob", "auto_penis_lick", "autorimming", "anilingus"),
    "oral_masturbation": ("oral_masturbation", "autofellatio", "autocunnilingus",
                          "autocloacalingus", "autotonguejob", "autobeakjob"),
    "masturbation": ("masturbat", "fingering", "fisting", "autofellatio", "autocunnilingus",
                     "autocloacalingus", "toying_self", "autotitfuck", "autofootjob",
                     "pillow_humping"),
    "fingering": ("fingering", "fisting"),
    "fisting": ("fisting", "fingering"),
    "anal": ("anal",),
    "vaginal": ("vaginal",),
    "urethral": ("urethral",),
    "footjob": ("footjob",),
    "titfuck": ("titfuck",),
    "tribadism": ("tribadism",),
    "spanking": ("spanking",),
    "vore": ("vore",),
    "gangbang": ("gangbang",),
    "threesome": ("threesome",),
    "facesitting": ("facesitting",),
    "oviposition": ("oviposition",),
    "inflation": ("inflation",),
    "tentacle_sex": ("tentacle",),
    "cloacal": ("cloacal", "cloaca"),
    "clitoral": ("clitoral",),
}
_AFTER_GENERIC = {"after_orgasm", "after_sex", "after_kiss", "after_penetration",
                  "after_transformation", "after_sex_cuddling", "after_sex_sleeping",
                  "after_sex_smoking", "after_birth", "after_rape", "after_cum_kiss",
                  "after_anus_kiss"}


def _after_fits(w, acts_text):
    """after_* 需与动作相符（after_fingering 只配 fingering/fisting）。"""
    if w in _AFTER_GENERIC:
        return True
    k = str(w)[6:]
    kws = _AFTER_KW.get(k, (k,))
    return any(kw in acts_text for kw in kws)


def _after_pool(by, nsfw=False, acts=None, cloaca=False):
    """after_* 池：state_ok 的 after_* 经动作相容过滤，命中后进「动作」槽末尾。"""
    _no = set(P.get("state_nsfw_only") or ())
    _used = set(acts or ())
    _at = " ".join(str(a).lower() for a in (acts or ()))
    return [v for v in STATE_ORDER
            if str(v).startswith("after_")
            and v not in _used
            and (nsfw or v not in _no)
            and (cloaca or "cloaca" not in str(v).lower())
            and (not cloaca or not any(_k in str(v).lower() for _k in ("anus", "anal")))
            and not _is_solo_multi_tag(v)
            and any(r["_v"] == v for r in by.get("状态", []))
            and _after_fits(v, _at)]
BODY_FAT = set(P["body_fat"])
BODY_MUSC = set(P["body_musc"])
# 女性向体型词：雄性写它会画出「长着胸的男兽」，体型槽必须按性别过门
FEMALE_BODY = set(P["female_body"])
SPECIES_GROUPS = tuple(P["species_groups"])   # 2026-12-11 放开鳞类三组
# 青蛙/蝾螈/六角恐龙/蛞蝓/软体/环节动物从默认随机池移除；
# 数据仍留在 131/184，需要的人在物种门右键自己加。
SPECIES_EXCLUDE = {
    "frog", "salamander", "axolotl", "amphibian",
    "slug", "sea_slug", "mollusk", "worm", "earthworm",
    # humanoid 是「人类/兽人通用」上位词，没有细分支；
    # 放进物种池只会生成 human，不属于 furry 物种，直接从默认池剔除。
    "humanoid",
}
GENDER_TAGS = P["gender_tags"]                 # 第5轮：male/female/gynomorph/futa
CAMERA = list(P["camera"])                     # 主朝向：front_view / from_side / rear_view
CAMERA_AUX = list(P.get("camera_aux") or {})   # 辅助视角：角度/透视类
SHOT = list(P["shot"])
_ALL_BUILD = (set(P["body_build_male"]) | set(P["body_build_female"])
              | set(P["body_build_intersex"])
               | set(P.get("fat_builds") or []))


def _wchoice(rng, weights, hot_tree=None):
    """按权重抽一个键；空表返回 ""。hot_tree 给出时走 HOT 过滤+加权（全部落选退回原表）。"""
    if not weights:
        return ""
    if hot_tree:
        weights = _hot_scaled(weights, hot_tree)
    r = rng.random()
    acc = 0.0
    last = ""
    for k, w in weights.items():
        last = k
        acc += w
        if r < acc:
            return k
    return last


def rows(fn, key, allow_paren=False):
    p = os.path.join(ARCH, fn)
    out = []
    if not os.path.exists(p):
        return out
    with io.open(p, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            v = (r.get(key) or "").strip().lower()
            if not v:
                continue
            if (r.get("状态") or "").strip() in ("死标签", "弱词"):
                continue
            v = ALIAS_FIX.get(v, v)
            canon = (r.get("正名") or "").strip().lower()
            if canon:
                v = canon
            if v in FORBIDDEN:
                continue
            if (r.get("posts") or "1").strip() in ("0", ""):
                continue
            if any(ch in v for ch in "():[]"):
                if allow_paren:
                    # 用户 2026-12-18：物种表允许括号式消歧名（如 loona_(helluva_boss)）
                    if not re.match(r"^[^()\[\]:]+_\([^()\[\]:]+\)$", v):
                        continue
                elif not (v.endswith("_(species)") and not any(ch in v[:-10] for ch in "():[]")):
                    continue
            r["_v"] = v
            out.append(r)
    return out


def num(r, *keys):
    for k in keys + ("语料次数", "次数", "docs"):
        v = (r.get(k) or "").strip()
        if v.isdigit():
            return int(v)
    return 0


def _cloth_subcat(rng, subcats, weights, exclude=(), exclude_keys=(), hot_tree=None):
    """服装子类抽取：先按子类权重选类，再在类内等概率取词；
    exclude 命中的词整条跳过；exclude_keys 命中的整个子类不参与（男装排除女装子类）。
    hot_tree 给出时（61B HOT）：类内只留 HOT 合格词（类内按热度加权抽），
    子类权重 × 合格词平均热度；全树无合格词时退回原逻辑。"""
    if not subcats or not weights:
        return None
    if hot_tree and HOT_ENABLED:
        cands = []
        for k, w in weights.items():
            if w <= 0 or k not in subcats or k in exclude_keys:
                continue
            got = [(_x, _hot_weight(hot_tree, _x)) for _x in subcats[k] if _x not in exclude]
            got = [(x, hw) for x, hw in got if hw is not None]
            if not got:
                continue
            avg = sum(hw for _, hw in got) / len(got)
            cands.append((k, float(w) * avg, [x for x, _ in got], [hw for _, hw in got]))
        if cands:
            k = rng.choices([c[0] for c in cands], weights=[c[1] for c in cands])[0]
            pool, hws = next((c[2], c[3]) for c in cands if c[0] == k)
            return rng.choices(pool, weights=hws)[0]
        return _cloth_subcat(rng, subcats, weights, exclude=exclude, exclude_keys=exclude_keys)
    keys, ws = [], []
    for k, w in weights.items():
        if w <= 0 or k not in subcats or k in exclude_keys:
            continue
        pool = [x for x in subcats[k] if x not in exclude]
        if pool:
            keys.append(k)
            ws.append(w)
    if not keys:
        return None
    k = rng.choices(keys, weights=ws)[0]
    return rng.choice([x for x in subcats[k] if x not in exclude])


def build_clothes(rng, gender, nsfw, species="", bdsm_banned=False, legless=False):
    """服装类型轴：上装/下装/连体/外搭/配饰各带子类池（本地 wiki tag_group:clothes），
    外加效果轴（tight/open/lift/raised/wet/translucent/torn/oversized，wiki Misc）。

    不写鞋（写鞋会把画面默认拉成全身）。

    NSFW 仍分三档（服装状态与 NSFW 状态是两个轴）：
      nude       全裸
      bottomless 上装 + bottomless（下体本体露出）
      clothed    上装 + 下装 + fully clothed，靠「布下的证据」成立：
                 erection_under_clothing / bulge / genital_outline（男向），
                 camel_toe / vulva_outline（女向），可选 wet/translucent clothing。
    futa/herm 仍只走 nude / bottomless（有衣物时 herm 不成立）。
    """
    fem = gender in P["female_present_genders"]
    male_ex = P.get("male_top_exclude", []) if gender == "male" else []
    female_only = set(P.get("cloth_female_only_subcats") or [])
    _female_words = set()
    for _k in female_only:
        for _fk in ("cloth_top_subcats", "cloth_bottom_subcats",
                    "cloth_fullbody_subcats", "cloth_outer_subcats"):
            _female_words.update((P.get(_fk) or {}).get(_k) or [])
    # 男向「异装」门：男性只有 crossdressing 才允许穿女装子类
    cross = gender == "male" and rng.random() < float(P.get("crossdress_prob") or 0.0)
    _COVERS = ("long coat", "long_coat", "trenchcoat", "raincoat")
    _OPENISH = ("open_clothing", "clothing_lift", "raised_clothing")
    _COATW = set((P.get("cloth_outer_subcats") or {}).get("coat") or []) | {"coat", "long coat"}

    def top(allow_male_ex=False, exclude=(), allow_female=False):
        ex = () if allow_male_ex else male_ex
        _femx = (gender == "male" and not allow_female)
        t = _cloth_subcat(rng, P.get("cloth_top_subcats") or {},
                          P.get("cloth_top_subcat_weights") or {}, exclude=exclude,
                          exclude_keys=female_only if _femx else (), hot_tree="clothes")
        if t:
            return t
        _fex = _female_words if _femx else set()
        pool = [x for x in P["clothes_top"] if x not in ex and x not in exclude and x not in _fex]
        return _hot_choice(rng, pool or [x for x in P["clothes_top"] if x not in ex and x not in _fex], "clothes")

    def bottom(exclude=()):
        sub = P.get("cloth_bottom_subcats") or {}
        w = P.get("cloth_bottom_subcat_weights") or {}
        if gender == "male":
            w = P.get("cloth_bottom_subcat_weights_male") or w
        b = _cloth_subcat(rng, sub, w, exclude=exclude, exclude_keys=female_only, hot_tree="clothes")
        if b:
            return b
        pool = [x for x in P["clothes_bottom"] if x not in _female_words and x not in exclude]
        return _hot_choice(rng, pool or P["clothes_bottom"], "clothes")

    def _same_mat_words(*words):
        """与给定服装同材质的全部候选词（同材质不叠穿）。"""
        mats = {_cloth_material(x) for x in words}
        mats.discard("")
        if not mats:
            return ()
        vocab = set()
        for _k in ("clothes_top", "clothes_bottom", "clothes_outer", "clothes_onepiece"):
            vocab.update(P.get(_k) or ())
        for _k in ("cloth_top_subcats", "cloth_bottom_subcats", "cloth_fullbody_subcats",
                   "cloth_outer_subcats"):
            for _vs in (P.get(_k) or {}).values():
                vocab.update(_vs)
        return tuple(x for x in vocab if _cloth_material(x) in mats)

    def fullbody():
        f = _cloth_subcat(rng, P.get("cloth_fullbody_subcats") or {},
                          P.get("cloth_fullbody_subcat_weights") or {},
                          exclude_keys=female_only, hot_tree="clothes")
        if f:
            return f
        pool = [x for x in P["clothes_onepiece"] if x not in _female_words]
        return _hot_choice(rng, pool or P["clothes_onepiece"], "clothes")

    def cross_outfit():
        """男向异装：连衣裙或「上装 + 短裙」，必须带 crossdressing 词。"""
        if rng.random() < 0.55:
            c = [_hot_choice(rng, (P.get("cloth_fullbody_subcats") or {}).get("dress") or P["clothes_onepiece"], "clothes")]
        else:
            _t = top(allow_male_ex=True, allow_female=True)
            _sk = [x for x in ((P.get("cloth_bottom_subcats") or {}).get("skirt") or P["clothes_bottom"])
                   if x not in _same_mat_words(_t)]
            c = [_t, _hot_choice(rng, _sk or ((P.get("cloth_bottom_subcats") or {}).get("skirt") or P["clothes_bottom"]), "clothes")]
        c.append(P.get("crossdress_word") or "crossdressing")
        return c

    def outer():
        o = _cloth_subcat(rng, P.get("cloth_outer_subcats") or {},
                          P.get("cloth_outer_subcat_weights") or {}, hot_tree="clothes")
        return o or _hot_choice(rng, P["clothes_outer"], "clothes")

    def accessory():
        # BDSM 主题被禁止（theme_ban 含 bdsm）时不再抽 harness 类配饰。
        a = _cloth_subcat(rng, P.get("cloth_accessory_subcats") or {},
                          P.get("cloth_accessory_weights") or {},
                          exclude_keys=("harness",) if bdsm_banned else (), hot_tree="clothes")
        # sash 出现率过高；抽到 sash 时 65% 换成腰带/背带。
        if a == "sash" and rng.random() < 0.65:
            a = _hot_choice(rng, ["belt", "suspenders"], "clothes")
        return a

    def effect():
        return _wpick(rng, P.get("cloth_effect_weights"), "clothes")

    def dressed(onepiece_ok=True):
        if cross:
            c = cross_outfit()
        elif onepiece_ok and rng.random() < P.get("clothes_onepiece_prob", 0.0):
            c = [fullbody()]
        else:
            t = top()
            c = [t]
            o = None
            if rng.random() < P.get("clothes_outer_prob", 0.0):
                cand = outer()
                # 外搭不能和上装同词；两件外套叠穿也不要；同材质（如 denim 上装+牛仔外搭）不叠穿
                if (cand and cand not in c and not (cand in _COATW and c[0] in _COATW)
                        and not (_cloth_material(cand) and _cloth_material(cand) == _cloth_material(t))):
                    o = cand
            if o:
                c = [t, o]
                if o not in _COVERS:              # 长外搭下摆自带覆盖，不补下装
                    c.append(bottom(exclude=_same_mat_words(t, o)))
            else:
                c.append(bottom(exclude=_same_mat_words(t)))
        e = effect()
        if e == "tight_clothing" and any(x.startswith("tight") for x in c):
            e = None          # tight_pants/tight_shirt 已经在词面上表达了紧，别叠 tight_clothing
        if e:
            c.append(e)
        a = accessory()
        if a:
            c.append(a)
        if fem:
            if any(x in P["thin_materials"] for x in c):
                c.append(P["thin_material_cue"])
            elif any(x in _OPENISH for x in c):
                c.append("partially_clothed")     # 敞开/掀起与 fully clothed 互斥
            else:
                c += list(P["clothed_cues"])
        if legless or species == "naga":
            # naga/lamia/蛇形（legless）只穿上半身；
            # 全身套装/裤裙/腿部配件会让模型补出双腿——统一用 legless 精确词表过滤。
            _ldrop = _legless_drop_words()
            c = [x for x in c if not _is_legless_bad_word(x, _ldrop)]
            if "fully clothed" in c:
                c = [("partially_clothed" if x == "fully clothed" else x) for x in c]
            if not any(x in (P.get("clothes_top") or ()) or x in (P.get("clothes_outer") or ())
                       for x in c):
                c.insert(0, top())
        c = [P["coat_map"].get(x, x) for x in c]
        return _order_clothes([x for x in c if x not in P["shoes"]])   # 不写鞋：鞋子会改景别

    if nsfw:
        if gender == "futa":
            if rng.random() < 0.5:
                return ["nude"], "nude"
            return [top(), "bottomless"], "bottomless"
        w = P.get("nsfw_cloth_weights") or {"nude": 0.35, "bottomless": 0.30, "clothed": 0.35}
        mode = rng.choices(list(w.keys()), weights=list(w.values()))[0]
        if mode == "nude":
            return ["nude"], "nude"
        if mode == "bottomless":
            c = [top()]
            if rng.random() < P.get("clothes_outer_prob", 0.0):
                o = outer()
                if (o and o not in c and not (o in _COATW and c[0] in _COATW)
                        and not (_cloth_material(o) and _cloth_material(o) == _cloth_material(c[0]))):
                    c = [c[0], o]
            c = [P["coat_map"].get(x, x) for x in c if x not in P["shoes"]]
            return _order_clothes(c + ["bottomless"]), "bottomless"
        # 男向 C 档必须「上装 + 下装」：连体衣/长裙不符合 topwear+bottomwear
        c = dressed(onepiece_ok=(gender != "male"))
        # 敞开/掀起的效果词与 fully clothed 矛盾，改用 partially_clothed 定性
        if not ({"fully clothed", "partially_clothed"} & set(c)):
            cue = "partially_clothed" if any(x in c for x in _OPENISH) else P["clothed_cues"][0]
            c = c + [cue]
        if rng.random() < P.get("nsfw_wet_prob", 0.30):
            c += [x for x in (P.get("nsfw_wet_cues") or ["wet_clothing", "translucent_clothing"])
                  if x not in c]
        return _order_clothes(c), "clothed"
    return dressed(), "sfw"


def _wpick(rng, weights, hot_tree=None):
    """按权重取键；返回 None 表示「这档不写」。hot_tree 给出时走 HOT 过滤+加权（全部落选退回原表）。"""
    if not weights:
        return None
    if hot_tree:
        weights = _hot_scaled(weights, hot_tree)
    items = [(k, w) for k, w in weights.items() if k not in FORBIDDEN]
    total = sum(w for _, w in items)
    if total <= 0:
        return None
    r = rng.random() * total
    acc = 0.0
    for k, w in items:
        acc += w
        if r < acc:
            return k or None
    return items[-1][0] or None


# ver0.56 补丁 5：视角词别名归一 / 族互斥 / 槽位补词。
_VIEW_ALIASES = {
    "from_above": "high-angle_view", "high_angle": "high-angle_view",
    "high-angle_view": "high-angle_view", "high_angle_view": "high-angle_view",
    "high_angle_shot": "high-angle_view",
    "from_below": "low-angle_view", "low_angle": "low-angle_view",
    "low-angle_view": "low-angle_view", "low_angle_view": "low-angle_view",
    "low-angle_shot": "low-angle_view",
    "worm's-eye_view": "worm's-eye_view", "worms_eye_view": "worm's-eye_view",
    "bird's-eye_view": "bird's-eye_view", "birds_eye_view": "bird's-eye_view",
    "frontal": "front_view", "back_turned": "rear_view",
    "front_view": "front_view", "from_side": "from_side", "rear_view": "rear_view",
    "dutch_angle": "dutch_angle", "foreshortening": "foreshortening",
    "dynamic_angle": "dynamic_angle",
}
_VIEW_TILT_HIGH = {"high-angle_view", "bird's-eye_view"}
_VIEW_TILT_LOW = {"low-angle_view", "worm's-eye_view"}


def _view_norm(t):
    """视角词别名归一（大小写不敏感）；非视角词原样返回。"""
    s = str(t).strip()
    return _VIEW_ALIASES.get(s.lower(), s)


def _view_camera_keys():
    return [str(k).lower() for k in (P.get("camera") or {}) if str(k).strip()]


def _view_aux_keys():
    return [str(k).lower() for k in (P.get("camera_aux") or {}) if str(k).strip()]


def _view_pick_priority(words, weights):
    """同一槽多个 must 词时只留优先级最高（权重最高）的一个；平权按字典序。"""
    ws = sorted(set(words))
    if not ws:
        return None
    return sorted(ws, key=lambda w: (-float((weights or {}).get(w, 0.0)), w))[0]


def _view_slot_of(w):
    wl = _view_norm(w).lower()
    # 视角/机位合并为单一「机位」槽（含 dutch_angle 等角度词）
    if wl in set(_view_camera_keys()) or wl in set(_view_aux_keys()):
        return "机位"
    if wl in {str(x).strip().lower() for x in (P.get("shot") or [])}:
        return "景别"
    return None


def _view_aux_ban_set(forbid):
    """辅助视角 forbid 族闭包：禁低角度基础词也禁同族极端词（e621: worm's-eye→low-angle 蕴含）。"""
    ban = set()
    ban_norm = {_view_norm(x) for x in (forbid or ())}
    aux = set(_view_aux_keys()) | set(_view_camera_keys())
    for t in ban_norm:
        if t in aux:
            ban.add(t)
            if t == "low-angle_view":
                ban |= (_VIEW_TILT_LOW & aux)
            elif t == "high-angle_view":
                ban |= (_VIEW_TILT_HIGH & aux)
    return ban


def _view_insert_pos(toks, slot, spec):
    """把缺失的视角词插回 solo 首行的对应槽位（按 SLOT_ORDER 后续非空槽定位）。"""
    order = list(getattr(A, "SLOT_ORDER", []) or [])
    if slot not in order:
        return len(toks)
    later = set()
    for s in order[order.index(slot) + 1:]:
        for x in (spec or {}).get(s) or []:
            xs = str(x).strip().lower()
            if xs:
                later.add(xs)
    for i, x in enumerate(toks):
        if x.strip().lower() in later:
            return i
    return len(toks)


def _light_key(w):
    """光位/光源同义写法归一键（rim light / rim_light / rim_lighting 等不重复写）。"""
    k = re.sub(r"[\s_-]+", " ", str(w or "").strip().lower())
    return {
        "rim lighting": "rim light",
        "soft lighting": "soft light",
        "dramatic light": "dramatic lighting",
        "back lighting": "backlighting",
    }.get(k, k)


_BG_CLASSES = None


def _load_bg_classes():
    """背景相关 tag 室内/室外分类表（data/169_background_classes.json）。"""
    global _BG_CLASSES
    if _BG_CLASSES is not None:
        return _BG_CLASSES
    import json as _json, os
    import dhz_paths
    fp = os.path.join(dhz_paths.ROOT, "data", "169_background_classes.json")
    try:
        _doc = _json.load(io.open(fp, encoding="utf-8"))
        _BG_CLASSES = _doc.get("classes") or {}
    except Exception:
        _BG_CLASSES = {}
    return _BG_CLASSES


def _bg_ok(w, indoor):
    """背景词与室内/室外场景的兼容性；未复核项（review）与未收录项先放行。"""
    if indoor is None:
        return True
    cl = _load_bg_classes().get(w, "both")
    if indoor:
        return cl != "outdoor"
    return cl != "indoor"


def _light_pos(rng, th, indoor=None):
    """光位词避开场景/光已用词；R20 按室内/室外分池。"""
    used = set(th.get("scene") or []) | set(th.get("light") or [])
    used_keys = {_light_key(w) for w in used}
    key = "light_positions_indoor" if indoor else ("light_positions_outdoor" if indoor is False else "light_positions")
    pool = {k: v for k, v in (P.get(key) or P.get("light_positions") or {}).items()
            if _light_key(k) not in used_keys and _bg_ok(k, indoor)}
    if indoor is False:
        pool.pop("window light", None)
    if indoor is True:
        pool.pop("dappled sunlight", None)
    if not pool:
        pool = {"backlighting": 1.0}
    return _wpick(rng, pool) or "backlighting"


def _build_light(rng, exclude=(), indoor=None):
    """R17：光源 1 + 方向/强度/质感/遮挡各 ≤1，2–4 词；exclude 已被光位占用的词。"""
    parts = []
    _src_pool = {k: v for k, v in (P.get("light_sources") or {}).items() if _bg_ok(k, indoor)}
    src = _wpick(rng, _src_pool)
    if src:
        parts.append(src)
    _ex_keys = {_light_key(w) for w in exclude}
    qkey = "light_qualities_indoor" if indoor is True else ("light_qualities_outdoor" if indoor is False else "light_qualities")
    for prob_key, pool_key in (("light_direction_prob", "light_directions"),
                               ("light_intensity_prob", "light_intensities"),
                               ("light_quality_prob", qkey),
                               ("light_occluder_prob", "light_occluders")):
        if rng.random() < P.get(prob_key, 0.0):
            _pool = {k: v for k, v in (P.get(pool_key) or {}).items() if _bg_ok(k, indoor)}
            w = _wpick(rng, _pool)
            if w and _light_key(w) not in _ex_keys:
                parts.append(w)
                _ex_keys.add(_light_key(w))
    return _filter_indoor(parts, indoor)[:4]


def _fix_light(words, indoor=None):
    """R17：光的自洽过滤——daylight/sunlight 是同一轴；日落日出不与强日光/全暗同场。"""
    canon = {"daylight": "sunlight"}
    strong = {"sunlight", "sunrise", "sunset"}
    hard = any(canon.get(w, w) in strong for w in words)
    out, seen = [], set()
    for w in words:
        c = canon.get(w, w)
        ck = _light_key(c)
        if ck in seen:
            continue
        if c == "sunlight" and ("sunset" in words or "sunrise" in words):
            continue
        if w == "darkness" and hard:
            continue
        seen.add(ck)
        out.append(w)
    return out or (["soft_light"] if indoor is True else ["sunlight"])


def _fix_daynight(rng, scene, light):
    """火/霓虹/路灯/烛光/月光 = 夜景，补 night；夜景不写日光；夜间 35% 补 moon。"""
    nighty = set(P.get("night_light_words") or [])
    sun_only = set(P.get("sun_only_words") or [])
    scene = list(scene)
    if "night" not in scene and any(w in nighty for w in light):
        scene.append("night")
    if "night" in scene:
        light = [w for w in light if w not in sun_only]
        if (rng.random() < P.get("moon_prob", 0.35)
                and "moon" not in scene and "moonlight" not in light):
            scene.append("moon")
        if not light:
            light = ["moonlight"]
    return scene, light


_SCENE_BANK = None


def _load_scene_bank():
    global _SCENE_BANK
    if _SCENE_BANK is not None:
        return _SCENE_BANK
    import json as _json, os
    import dhz_paths
    fp = os.path.join(dhz_paths.ROOT, "data", "168_scene_dlc.json")
    try:
        _SCENE_BANK = _json.load(io.open(fp, encoding="utf-8"))
    except Exception:
        _SCENE_BANK = {"categories": {}, "env": []}
    return _SCENE_BANK


def _build_scene(rng, exclude=()):
    """R17 DLC：随机类别 → 空间/地面/锚物/环境，同类抽，2–4 词。"""
    bank = _load_scene_bank()
    cats = bank.get("categories") or {}
    if not cats:
        return [], set(), None
    _in = [n for n in sorted(cats) if cats[n].get("indoor", True)]
    _out = [n for n in sorted(cats) if not cats[n].get("indoor", True)]
    _pool = ( _in if rng.random() < 0.5 else _out ) if (_in and _out) else (_in or _out)
    name = rng.choice(_pool)
    c = cats[name]
    _ind = bool(c.get("indoor", True))

    def _cl(key):
        return [w for w in (c.get(key) or []) if _bg_ok(w, _ind)]

    _sp, _gr, _an = _cl("spaces"), _cl("grounds"), _cl("anchors")
    words = []
    if _sp:
        words.append(rng.choice(_sp))
    if _gr and rng.random() < bank.get("ground_prob", 0.75):
        words.append(rng.choice(_gr))
    if _an and rng.random() < bank.get("anchor_prob", 0.85):
        words.append(rng.choice(_an))
    if bank.get("env") and rng.random() < bank.get("env_prob", 0.30):
        words.append(rng.choice(bank["env"]))
    out = []
    for w in words:
        if w in exclude or w in out:
            continue
        out.append(w)
    if len(out) < 2:
        for w in _gr + _an + _sp:
            if w not in out and w not in exclude:
                out.append(w)
            if len(out) >= 2:
                break
    return out[:4], set(w for w in (c.get("fg") or []) if _bg_ok(w, _ind)), _ind


def _build_media(rng):
    """R17：媒介从密度池抽 1 词（0.35 权重的粒子/天气）。

    不再对池子均匀 rng.choice——dust 会跟其它词一样频繁，
    画面很脏。按 `media_word_weights` 给每个候选加权（缺省 1.0），
    medium 池里 particles 提到 2.0 成首选。
    """
    dens = _wpick(rng, P.get("media_density_weights") or {"dense": 1})
    pool = (P.get("media_pools") or {}).get(dens) or ["fog"]
    ww = P.get("media_word_weights") or {}
    weights = {w: float(ww.get(w, 1.0)) for w in pool}
    return [_wpick(rng, weights) or pool[0]]


def _build_particle_fx(rng):
    """ver0.61 批 14（61A）：粒子族独立门。

    主题默认 media 与 media_pools 已剔除 dust / particles / light particles；
    这里用 `particle_fx_rate`（缺省 0.03）统一门控，三者合计约 3% 的最终 prompt
    出现率，每次最多 1 个；`particle_fx_weights` 决定族内分布（缺省等权）。
    """
    try:
        rate = float(P.get("particle_fx_rate", 0.03))
    except (TypeError, ValueError):
        rate = 0.03
    if rate <= 0 or rng.random() >= rate:
        return []
    ww = P.get("particle_fx_weights") or {
        "dust": 1.0, "particles": 1.0, "light particles": 1.0}
    weights = {}
    for w, x in ww.items():
        try:
            x = float(x)
        except (TypeError, ValueError):
            continue
        if x > 0 and str(w).strip():
            weights[str(w)] = x
    pick = _wpick(rng, weights)
    return [pick] if pick else []


def _is_furry_species(r):
    sp = (r.get("物种") or r.get("_v") or "").strip().lower()
    if sp in ("taur", "prehistoric_species"):
        return True
    return (r.get("体表") or "").strip().lower() == "fur"


# 一键人类不是「禁止 human」，而是把真实动物请出池子，
# 但保留人形/神话/拟态/半人半兽/幽灵/机器人/IP 这些能站在人类画面里的物种。
_HUMAN_COMPATIBLE_MEN = frozenset({
    "宝可梦", "数码宝贝", "虚构·神话", "虚构物种", "机械·人造",
})
_HUMAN_EXTRA_SPECIES = frozenset({
    "human", "naga", "centaur", "minotaur", "tauren", "sphinx",
    "demon", "angel", "ghost", "robot", "mimic", "mimic_chest",
    "lamia", "draconcopode", "kitsune", "elf", "orc", "oni",
})


def _human_compatible(r):
    sp = (r.get("物种") or r.get("_v") or "").strip().lower()
    if sp == "human":
        return True
    if sp in _HUMAN_EXTRA_SPECIES:
        return True
    meta = _species_meta(sp)
    men = (meta.get("门") or "").strip()
    if men in _HUMAN_COMPATIBLE_MEN:
        return True
    # 184 未收录的 extra_species（naga/synth 等）按半人半兽放行。
    return not meta


def _species_pool():
    """R20：物种池 = 131 全部类群内物种 + extra_species（naga/synth/taur），不走作者数门。

    自动随机池只收 posts ≥ auto_species_min_posts（当前 500）的 131 物种；
    extra_species 豁免（naga / pokemon 等特殊角色与物种照旧）。
    """
    _min_posts = 0
    try:
        _min_posts = int(P.get("auto_species_min_posts") or 0)
    except (TypeError, ValueError):
        _min_posts = 0
    out = []
    for r in rows("131_species_pool_v2.csv", "物种", allow_paren=True):
        if r.get("类群") not in SPECIES_GROUPS:
            continue
        if (r.get("物种") or "").strip().lower() in SPECIES_EXCLUDE:
            continue
        # 用户 2026-12-18（ver0.56 E）：184 门=上位词的伞形物种不在 GUI 物种树里、
        # 用户禁不到，却会进自动池（demon_humanoid 等）；自动池一律不收。
        if (_species_meta(r.get("物种")) or {}).get("门") == "上位词":
            continue
        if _min_posts > 0:
            try:
                _p = int(float(r.get("posts") or 0))
            except (TypeError, ValueError):
                _p = 0
            if _p < _min_posts:
                continue
        out.append(r)
    for e in (P.get("extra_species") or []):
        if (e.get("物种") or "").strip().lower() in SPECIES_EXCLUDE:
            continue
        out.append({"_v": e["物种"], "物种": e["物种"], "类群": e.get("类群", ""),
                    "posts": str(e.get("posts", 0)), "默认体色": e.get("默认体色", ""),
                    "体表": e.get("体表", "body"), "正名": e["物种"]})
    # extra_species 与 131 现在会重合（如 pikachu / charizard），
    # 按物种名小写去重，避免同物种在池里占两份权重。
    _seen = set()
    _dedup = []
    for _r in out:
        _k = (_r.get("物种") or _r.get("_v") or "").strip().lower()
        if _k and _k in _seen:
            continue
        if _k:
            _seen.add(_k)
        _dedup.append(_r)
    out = _dedup
    # 一键禁用 furry / 人类默认关闭。
    if not FURRY_ENABLED:
        out = [r for r in out if not _is_furry_species(r)]
    if not HUMAN_ENABLED:
        out = [r for r in out if (r.get("物种") or r.get("_v") or "").strip().lower() != "human"]
    else:
        out = [r for r in out if _human_compatible(r)]
        if not any((r.get("物种") or r.get("_v") or "").strip().lower() == "human" for r in out):
            out.append({"_v": "human", "物种": "human", "类群": "人类",
                        "posts": "506288", "体表": "skin", "正名": "human"})
    return out


def _species_gate_names():
    """物种门可识别的物种名（小写）：131 非上位词行 + extra_species（排除 human）。

    物种叶子的「必须 / 禁止」走物种池层面的抽取，而不是只把
    标签补到行尾；这里供 _constrain 识别哪些 must/forbid 是物种门标签。
    """
    out = set()
    for r in rows("131_species_pool_v2.csv", "物种", allow_paren=True):
        sp = (r.get("物种") or "").strip().lower()
        if not sp or sp in SPECIES_EXCLUDE:
            continue
        if (r.get("类群") or "").strip() == "上位词":
            continue
        if (_species_meta(sp) or {}).get("门") == "上位词":
            continue
        out.add(sp)
    for e in (P.get("extra_species") or []):
        sp = (e.get("物种") or "").strip().lower()
        if sp and sp not in SPECIES_EXCLUDE:
            out.add(sp)
    out.discard("human")
    return out


def _species_force_rows():
    """手动「必须」物种用的全量候选行：越过自动池的类群 / posts 门槛（如 greymon 398），
    仍排除上位词、SPECIES_EXCLUDE、posts<=0 的 131 行；extra_species 原样追加。"""
    out = []
    seen = set()
    for r in rows("131_species_pool_v2.csv", "物种", allow_paren=True):
        sp = (r.get("物种") or "").strip().lower()
        if not sp or sp in SPECIES_EXCLUDE or sp in seen:
            continue
        if (r.get("类群") or "").strip() == "上位词":
            continue
        if (_species_meta(sp) or {}).get("门") == "上位词":
            continue
        try:
            if int(float(r.get("posts") or 0)) <= 0:
                continue
        except (TypeError, ValueError):
            pass
        out.append(r)
        seen.add(sp)
    for e in (P.get("extra_species") or []):
        sp = (e.get("物种") or "").strip().lower()
        if not sp or sp in SPECIES_EXCLUDE or sp in seen or sp == "human":
            continue
        out.append({"_v": e["物种"], "物种": e["物种"], "类群": e.get("类群", ""),
                    "posts": str(e.get("posts", 0)), "默认体色": e.get("默认体色", ""),
                    "体表": e.get("体表", "body"), "正名": e["物种"]})
        seen.add(sp)
    return out


def _species_name(r):
    return (r.get("物种") or r.get("_v") or "").strip().lower()


def _species_weight(r):
    ov = (P.get("species_weight_override") or {}).get(r.get("物种") or r.get("_v"))
    if ov is not None:
        return max(0.0, float(ov))
    p = num(r, "posts") or 0
    w = max(0.02, (float(p) ** 0.5) / 300.0)
    # R20：e621 实抓热度里犬科/猫科过高，按类群打压
    damp = (P.get("species_group_damp") or {}).get(r.get("类群"))
    if damp:
        w *= float(damp)
    # 犬科/猫科的细分品种（husky/shiba/maine_coon…）抬权重，避免只剩 domestic_xx
    boost = (P.get("species_detail_boost") or {}).get(r.get("物种") or r.get("_v"))
    if boost:
        w *= float(boost)
    return w


def _pick_species(rng, pool):
    if not pool:
        return None
    if HOT_ENABLED:
        # 61B HOT：物种只从 HOT 合格表里抽（human 属 人类 门，不归物种树，放行）；
        # 原 _species_weight 本身已按 posts^0.5 加权，这里不再叠乘热度权重。
        _hp = [r for r in pool
               if _species_name(r) == "human" or _hot_weight("species", _species_name(r)) is not None]
        if _hp:
            pool = _hp
    ws = [_species_weight(r) for r in pool]
    if sum(ws) <= 0:
        return rng.choice(pool)
    return rng.choices(pool, weights=ws)[0]


def _serpentine_allowed(sp):
    """serpentine 蛇形主题只允许 wiki 明确支持的蛇系物种（snake/cobra/naga）；
    模型训练池里少样本物种（如 skunk）容易把蛇形画成肢体错误。"""
    allow = {str(x).strip().lower() for x in (P.get("serpentine_species") or ())}
    return bool(allow) and (sp or "").strip().lower() in allow


# taur 不是 centaur 时必须补 furry + <类群> taur 连接词，
# 否则模型按「上半身是人」的半人马画。连接词按 184 的科/类群映射。
_TAUR_HUMAN_UPPER = frozenset(("centaur", "naga", "minotaur", "tauren", "sphinx"))
_TAUR_BRIDGE = {
    "canid": "canine taur", "犬科": "canine taur",
    "felid": "feline taur", "猫科": "feline taur",
    "equid": "equine taur", "马科": "equine taur",
    "bovid": "bovine taur", "cervid": "cervine taur", "鹿科": "cervine taur",
    "ursid": "ursine taur", "熊科": "ursine taur",
    "mustelid": "musteline taur", "鼬科": "musteline taur",
    "suid": "suine taur", "猪/河马": "suine taur",
    "leporid": "leporid taur", "兔科": "leporid taur",
    "murid": "murid taur", "鼠科": "murid taur",
    "sciurid": "sciurid taur", "松鼠科": "sciurid taur",
    "procyonid": "procyonid taur", "浣熊科": "procyonid taur",
    "cetacean": "cetacean taur", "鲸类": "cetacean taur",
    "pinniped": "pinniped taur", "海豹科": "pinniped taur",
    "macropod": "marsupial taur", "dasyurid": "marsupial taur", "有袋": "marsupial taur",
    "avian": "avian taur", "鸟类": "avian taur",
    "reptile": "reptile taur", "爬行/两栖": "reptile taur",
    "amphibian": "amphibian taur",
    "fish": "fish taur", "shark": "shark taur", "鲨鱼": "shark taur",
    "dragon": "dragon taur", "龙/鳞龙": "dragon taur",
    "scalie": "scalie taur", "鳞类": "scalie taur",
    "arthropod": "arthropod taur", "虫/蛛": "arthropod taur",
    "primate": "primate taur", "灵长": "primate taur",
    "mammal": "mammal taur", "兽人通用": "mammal taur",
    "牛/鹿科": "mammal taur", "啮齿/兔": "mammal taur", "海洋": "aquatic taur",
}
_TAUR_FAMILY_CACHE = None


def _taur_family(sp):
    global _TAUR_FAMILY_CACHE
    if _TAUR_FAMILY_CACHE is None:
        _TAUR_FAMILY_CACHE = {}
        try:
            for r in rows("184_species_taxonomy.csv", "物种", allow_paren=True):
                fam = (r.get("科") or "").strip()
                if fam in ("", "上位词", "未细分"):
                    fam = (r.get("类群原值") or "").strip()
                _TAUR_FAMILY_CACHE[r.get("物种") or r.get("_v") or ""] = fam
        except Exception:
            _TAUR_FAMILY_CACHE = {}
    return _TAUR_FAMILY_CACHE.get(sp, "")


def _taur_bridge(sp, grp=""):
    """taur 形态的物种连接词：人类上半身的 centaur/naga 等不补 furry。"""
    if not FURRY_ENABLED:
        return []
    if sp in _TAUR_HUMAN_UPPER:
        return []
    fam = _taur_family(sp) or (grp or "")
    tags = dict(_TAUR_BRIDGE)
    tags.update(P.get("taur_connection_tags") or {})
    return ["furry"] + ([tags[fam]] if fam in tags else [])


_SPECIES_META_CACHE = None


def _species_meta(sp):
    """184 的科/属元数据：宝可梦靠「科=宝可梦」识别，不靠标签名猜。"""
    global _SPECIES_META_CACHE
    if _SPECIES_META_CACHE is None:
        _SPECIES_META_CACHE = {}
        try:
            for r in rows("184_species_taxonomy.csv", "物种", allow_paren=True):
                _SPECIES_META_CACHE[(r.get("物种") or r.get("_v") or "").lower()] = r
        except Exception:
            _SPECIES_META_CACHE = {}
    return _SPECIES_META_CACHE.get((sp or "").lower(), {})


def _is_ip_species(sp):
    """走 IP 门/科的物种跳过「特征」「发/眼」两槽（不抽取、不组装）。"""
    meta = _species_meta(sp)
    if not meta:
        return False
    cfg = P.get("ip_skip_slots") or {}
    men = set(cfg.get("men") or ("宝可梦", "数码宝贝"))
    ke = set(cfg.get("ke") or ("最终幻想", "地狱客栈", "星际火狐", "SCP", "怪物猎人"))
    return ((meta.get("门") or "").strip() in men) or ((meta.get("科") or "").strip() in ke)


def _has_tail(sp, row=None):
    """只有真有尾巴的物种才允许「握/摸尾巴」效果词；
    否则模型会把尾巴画到胯下（单人正面尤其严重）。"""
    sp = (sp or "").strip().lower()
    if sp in ("naga", "lamia"):
        return True
    fams = set(P.get("tail_action_families") or ())
    fam = (_species_meta(sp).get("科") or "").strip()
    if fam and fam in fams:
        return True
    for key in ("科", "类群"):
        v = (row or {}).get(key) if row else ""
        if v and v in fams:
            return True
    return False


def _forces_serpentine(sp):
    """G：naga/lamia/draconcopode 的形态锚强制带 serpentine+legless。"""
    s = str(sp or "").strip().lower()
    return s in ("naga", "lamia", "draconcopode")


def _serpentine_banned(form_deny):
    """ G：form_deny 里禁了 serpentine（Draconcopode）。"""
    return "serpentine" in {str(x).strip().lower() for x in (form_deny or ())}


def _form_deny_sweep_tags(form_deny):
    """ G-C：禁 serpentine 时最终总清扫的强制蛇形词
    （serpentine / legless / draconcopode / naga）。"""
    if not _serpentine_banned(form_deny):
        return set()
    return {"serpentine", "legless", "draconcopode", "naga"}


def _species_anchor(sp, grp, row, form, form_deny=None):
    """anthro 只写物种名不够，必须补类别锚。

    - 宝可梦：pokemon（184 的科）
    - naga/lamia：serpentine + legless（否则双足人形）
    - 毛/羽/兽/皮肤类：furry（furry 是拟人兽类亚文化类别锚，不是「有毛」判定；
      有毛/无毛由 hairy/hairless 表达；鸟也不再被识别成背景）
    - 鳞/爬行：scalie
    - human/humanoid 不补；其余 skin 物种（demon/cyborg 等）也要补 furry，
      否则 anthro,<species> 会把模型拉成人形。
    """
    if form != "anthro":
        return []
    if sp in ("human", "humanoid"):
        return []
    meta = _species_meta(sp)
    if (meta.get("科") or "").strip() == "宝可梦" or sp.startswith("pokemon"):
        # 只加 franchise 锚 pokemon；2016 的世代标签会让 L20 判「宝可梦世代标签」，
        # 且对画面没有额外约束，别加 generation_*。
        return ["pokemon"]
    if sp in ("naga", "lamia"):
        # G：禁 serpentine（Draconcopode）时不得再补强制蛇形锚。
        if _serpentine_banned(form_deny):
            return []
        # lamia 同样是人上身 + 蛇尾，必须带 legless，
        # 否则模型会按「半人半兽」给两条腿。
        return ["serpentine", "legless"]
    surface = (row.get("体表") or "body").strip().lower() if row else "body"
    if surface == "scales":
        return ["scalie"]
    if surface in ("fur", "feathers", "body", "skin"):
        if not FURRY_ENABLED:
            # 关 furry 时羽类退 avian 锚；其余（含 non-human skin）直接不加毛锚，避免一键禁用后又冒 furry。
            return ["avian"] if surface == "feathers" else []
        return ["furry"]
    return []


_PREHISTORIC_WEIGHTS = (
    ("dinosaur", 0.40),
    ("saber-toothed_tiger", 0.30),
    ("tyrannosaurus_rex", 0.20),
    ("velociraptor", 0.10),
)


def _resolve_species(rng, row, pool):
    """双人也走 prehistoric 具体化；否则 prompt 里只留一个上位词。"""
    sp = (row or {}).get("_v") or "anthro"
    extra = []
    if sp == "prehistoric_species":
        alt = _pick_prehistoric(rng, pool)
        if alt:
            row, sp = alt, alt["_v"]
            extra.append("prehistoric_species")
    if sp == "naga":
        extra.append("snake")
    return row, sp, extra


def _pick_prehistoric(rng, pool):
    """prehistoric_species 是上位词，单独写它模型只会画成人；换成具体物种。"""
    by = {r.get("_v"): r for r in pool}
    for r in rows("131_species_pool_v2.csv", "物种", allow_paren=True):
        by.setdefault(r.get("_v"), r)
    cand = [(by[k], w) for k, w in _PREHISTORIC_WEIGHTS if k in by]
    if not cand:
        return None
    rows_, ws = zip(*cand)
    return rng.choices(rows_, weights=ws)[0]


_OUTDOOR_WORDS = ("beach", "lakeside", "riverbank", "forest", "grove", "mountain trail",
                  "garden", "courtyard", "backyard", "street", "alley", "plaza", "ruins",
                  "abandoned building", "overgrown temple", "campsite",
                  "cloudscape", "starfield", "dreamscape", "hot spring", "onsen",
                  "pier", "sand", "ocean", "field", "snow")
_INDOOR_WORDS = ("bedroom", "living room", "kitchen", "bathroom", "washroom", "pantry",
                 "den", "study", "hallway", "office", "classroom", "library", "museum",
                 "gallery", "cafe", "bar", "restaurant", "warehouse", "factory floor",
                 "train interior", "car interior", "tent interior", "log cabin",
                 "castle hall", "throne room", "ritual chamber", "bathhouse",
                  "dungeon", "sex_dungeon", "bdsm_dungeon", "bdsm_room")


def _scene_is_indoor(scene):
    s = " ".join(scene)
    if any(w in s for w in _OUTDOOR_WORDS):
        return False
    if any(w in s for w in _INDOOR_WORDS):
        return True
    return None


def _season_filter(scene, media):
    """R20：季节↔媒介互斥（spring 不出 snow）；无冬/阴/雪场景不出 snowflake。

    以前把雪词换成 dust、末尾还兜底 `["dust"]`，雪景不成立的场景
    全被塞成灰尘。现在只剔除，不替换、不兜底；空就是空。
    """
    if not media:
        return media
    seg = " ".join(scene)
    season = next((s for s in ("winter", "spring", "summer", "autumn") if s in seg), None)
    bad = set((P.get("season_media_forbid") or {}).get(season or "", []))
    out = [w for w in media if w not in bad]
    if not any(k in seg for k in ("winter", "snow", "overcast")):
        out = [w for w in out if w not in ("snowflake", "snow", "snowing")]
    return out


def _filter_indoor(words, indoor):
    """室内外光位/遮挡过滤：按背景分类表剔除不兼容词（169_background_classes.json）。"""
    if indoor is None:
        return words
    return [w for w in words if _bg_ok(w, indoor)]


_TIER_ORDER = ["small", "big", "huge", "gigantic", "hyper"]


def _scale_up(rng, tag, scale=""):
    """体型 gigantic 时把器官尺寸抬一档；hyper 是五档顶点，不再上抬。"""
    if not tag or scale != "gigantic":
        return tag
    su = P.get("scale_up") or {}
    for k in (su.get("size_kinds") or ()):
        pre = k + "_"
        if tag.startswith(pre) and tag[len(pre):] in _TIER_ORDER:
            i = _TIER_ORDER.index(tag[len(pre):])
            if i < len(_TIER_ORDER) - 1 and rng.random() < su.get("prob", 0.0):
                i += 1
                if i < len(_TIER_ORDER) - 1 and rng.random() < su.get("prob2", 0.0):
                    i += 1
                return pre + _TIER_ORDER[i]
            return tag
    return tag


def _genitalia_sub(grp):
    """类群 → 科属细支（genitalia_subtype_by_group，子串匹配，规则同 build_organs）。"""
    for g, m in (P.get("genitalia_subtype_by_group") or {}).items():
        if g in (grp or ""):
            return m or {}
    return {}


def _animal_penis_kind(grp):
    for g, k in (P.get("penis_animal_by_group") or {}).items():
        if g in (grp or ""):
            return k
    return ""


def _genitalia_gate(rng, form="anthro"):
    """前置门：animal_genitalia / humanoid_genitalia / anatomically_correct_genitalia。"""
    tables = P.get("genitalia_kind_by_form") or {}
    kw = tables.get(form or "anthro") or tables.get("anthro") or {"humanoid_genitalia": 1.0}
    return _wpick(rng, kw) or "humanoid_genitalia"


def _gated_penis(rng, grp, form="anthro"):
    """前置门 + 科属细分：返回 (kind_tag, family)。family ∈ humanoid/animal/ac/hybrid。"""
    sub = _genitalia_sub(grp)
    gate = _genitalia_gate(rng, form)
    if gate == "anatomically_correct_genitalia":
        return "anatomically_correct_penis", "ac"
    if gate == "animal_genitalia" and form != "feral" and rng.random() < P.get("hybrid_penis_prob", 0.0):
        return "hybrid_penis", "hybrid"
    if gate == "animal_genitalia":
        return (sub.get("penis") or _animal_penis_kind(grp) or "animal_penis"), "animal"
    return "humanoid_penis", "humanoid"


def _penis_feats_words(rng, kind_tag, family, grp=""):
    """阴茎细支词表：优先按种类直接取池（penis_feats_by_kind），无该种类时回落旧两层表。"""
    if family == "hybrid":
        pool = list(P.get("hybrid_feature_pool") or ["knot"])
        rng.shuffle(pool)
        fp = {w: 1.0 for w in pool[:2]}
    elif family == "humanoid":
        fp = ((P.get("penis_feats_by_kind") or {}).get("humanoid_penis")
              or P.get("penis_feats_humanoid") or {})
    elif family == "animal":
        fp = (P.get("penis_feats_by_kind") or {}).get(kind_tag)
        if fp is None:
            group_key = {"canine_penis": "犬科", "feline_penis": "猫科", "equine_penis": "马科",
                         "bovine_penis": "牛/鹿科", "cetacean_penis": "海洋",
                         "mustelid_penis": "鼬科", "ursine_penis": "熊科"}.get(kind_tag)
            if group_key:
                feats = (P.get("penis_feats_by_group") or {}).get(group_key) or []
                fp = {w: 1.0 for w in feats}
            if fp is None:
                for g, feats in (P.get("penis_feats_by_group") or {}).items():
                    if g and g in (grp or "") and feats:
                        fp = {w: 1.0 for w in feats}
                        break
            if fp is None:
                fp = P.get("penis_feats_animal") or {}
    else:
        fp = {}
    out = []
    for w, pr in fp.items():
        if rng.random() < pr:
            out.append(rng.choice(P.get("foreskin_words") or [w]) if w == "foreskin" else w)
    return out


def _penis_feats(rng, kind_tag, family, grp=""):
    """阴茎细支（单人/双人共用）；hybrid 从 hybrid_feature_pool 取两个。"""
    return _penis_feats_words(rng, kind_tag, family, grp)


def _cloaca_species(sp):
    """鳞类/蛇形物种标记：只有泄殖腔，没有哺乳动物外阴。"""
    names = {str(s).strip().lower() for s in (P.get("legless_species") or [])}
    return (sp or "").strip().lower() in names


def _cloaca_vulva_word(rng):
    """cloaca 三种变体（cloaca / horizontal_cloaca / vertical_cloaca）按权重抽。"""
    return _wpick(rng, P.get("cloaca_vulva_weights") or {"cloaca": 1.0}) or "cloaca"


def _gated_vulva(rng, grp, form="anthro", sp=""):
    """前置门 + 科属细分：返回外阴词（鳞类/鸟类/蛇形物种是 cloaca）。

    camel_toe / vulva_outline / humanoid_vulva 都是哺乳动物外阴，
    不该出现在 serpentine 上；泄殖腔类群无论前置门抽到什么，一律只写 cloaca 变体。
    """
    sub = _genitalia_sub(grp)
    if sub.get("vulva") == "cloaca" or _cloaca_species(sp):
        return _cloaca_vulva_word(rng)
    gate = _genitalia_gate(rng, form)
    if gate == "anatomically_correct_genitalia":
        return "anatomically_correct_vulva"
    if gate == "animal_genitalia":
        return sub.get("vulva") or "vulva"
    return "humanoid_vulva"


def _is_legless(sp, row, form):
    """serpentine/legless 形态判定（serpentine 形态 + legless_species 名单）。"""
    if (form or "").strip().lower() == "serpentine":
        return True
    return (sp or "").strip().lower() in {str(s).strip().lower()
                                          for s in (P.get("legless_species") or [])}


def _realism_legless_banned(sp):
    """写实画风排除的 legless 物种：legless_species + 新入自动池的蛇形无腿种 draconcopode。"""
    s = (sp or "").strip().lower()
    return (s in {str(x).strip().lower() for x in (P.get("legless_species") or ())}
            or s == "draconcopode")


def _is_butt_tag(t):
    """legless 禁用词判定：butt 类器官/动作/道具词。"""
    s = str(t or "").strip().lower()
    if not s:
        return False
    return ("butt" in s.split("_")) or s.startswith("buttplug")


# ver0.57：服装材质互斥、legless 统一过滤、服装槽内排序。
_MATERIAL_WORDS = ("denim", "leather", "latex")
_LEG_TOKEN_SET = {"leg", "legs", "thigh", "thighs", "shin", "shins", "calf", "calves",
                  "knee", "knees", "ankle", "ankles", "foot", "feet", "toe", "toes"}
# e621 别名：rearing / rearing_up / standing_on_hind_legs → on_hind_legs（后腿站立，腿动作）
_LEG_ALIAS_WORDS = {"rearing", "rearing_up", "standing_on_hind_legs",
                    "on_hind_legs", "hind_legs"}


def _cloth_material(w):
    """服装材质归一（同材质服装不叠穿）；jeans 归 denim。"""
    s = str(w or "").strip().lower()
    if s == "jeans":
        return "denim"
    if not s:
        return ""
    toks = set(re.split(r"[^a-z0-9]+", s))
    for m in _MATERIAL_WORDS:
        if m in toks:
            return m
    return ""


_SOLO_NSFW_ACT_PENIS = {"penile_masturbation", "autofellatio", "presenting_penis",
                        "presenting_balls",
                        # auto 族按解剖门——autofootjob/autotitfuck/autopenetration
                        # 都需要阴茎（strap-on 不行），女性不得随机抽到。
                        "autofootjob", "autotitfuck", "autopenetration"}
_SOLO_NSFW_ACT_VULVA = {"vaginal_masturbation", "clitoral_masturbation", "autocunnilingus",
                        "spread_vulva", "presenting_vulva"}
_SOLO_NSFW_ACT_CLOACA = {"cloacal_masturbation", "slit_masturbation", "spread_slit",
                         "presenting_cloaca", "spread_cloaca"}
_SOLO_NSFW_ACT_BREAST = {"autotitfuck", "presenting_breasts"}
_SOLO_NSFW_ACT_TAIL = {"tail_masturbation", "raised_tail", "tail_aside"}
_SOLO_NSFW_ACT_NO_LEGLESS = {"spread_legs", "spread_butt", "bent_over", "ass_up", "legs_up",
                             "presenting_hindquarters", "autofootjob", "spread_slit"}

# ver0.61 批4：solo 单人画面不得出现多人类标签（e.g. group_masturbation）；
# 139 词表/动作池随时可能补词，这里做代码层统一门，不只依赖删数据。
_SOLO_MULTI_TAGS = {"gangbang", "threesome", "orgy", "group_sex",
                    "after_gangbang", "after_threesome"}


def _is_solo_multi_tag(w):
    s = str(w or "").strip().lower()
    return s.startswith("group_") or s in _SOLO_MULTI_TAGS


def _solo_nsfw_act_pick(rng, P, gender, fem_present, cloaca, legless, has_tail):
    """ver0.60 r6：单人 NSFW 动作（自慰 / 展示 / 玩具）接线。
    此前 action_solo_masturbation / present / toy 三池从未被主抽，NSFW 开关只换器官/液体，
    动作槽仍是主题那几句 standing/walking/sitting——所以开跟不开差不多。
    类别权重（masturbation / present / toy）决定先抽哪一类，类内等概率。"""
    _w = P.get("solo_nsfw_action_weights") or {"masturbation": 0.5, "present": 0.3, "toy": 0.2}
    _kmap = {"masturbation": "action_solo_masturbation", "present": "action_solo_present",
             "toy": "action_solo_toy"}
    _has_penis = gender in ("male", "gynomorph", "futa")
    # gynomorph 没有外阴（e621：penis/balls/breasts, no vulva），
    # auto* 等外阴类动作只能给 female / futa（herm 有 vulva）。
    _has_vulva = gender in ("female", "futa")
    _cats = []
    for _cat, _wt in _w.items():
        try:
            _wt = float(_wt)
        except Exception:
            _wt = 0.0
        if _wt > 0 and _cat in _kmap:
            _cats.append((_cat, _wt))
    while _cats:
        _cat = _wpick(rng, {k: v for k, v in _cats})
        _list = []
        for _raw in (P.get(_kmap[_cat]) or ()):
            _x = str(_raw).strip().lower()
            if not _x:
                continue
            if _is_solo_multi_tag(_x):
                continue
            if _x in _SOLO_NSFW_ACT_PENIS and not _has_penis:
                continue
            if _x in _SOLO_NSFW_ACT_VULVA and (cloaca or not _has_vulva):
                continue
            if _x in _SOLO_NSFW_ACT_CLOACA and not cloaca:
                continue
            if _x in _SOLO_NSFW_ACT_BREAST and not fem_present:
                continue
            if _x in _SOLO_NSFW_ACT_TAIL and not has_tail:
                continue
            if legless and (_x in _SOLO_NSFW_ACT_NO_LEGLESS or _is_legless_bad_word(_x)):
                continue
            _list.append(_x)
        if _list:
            return _hot_choice(rng, _list, "action")
        _cats = [(k, v) for k, v in _cats if k != _cat]
    return ""


def _legless_drop_words():
    """legless 禁用的下装 / 全身套装 / 腿部配件 / 鞋（精确词）。"""
    out = set()
    for _k in ("cloth_bottom_subcats", "cloth_fullbody_subcats"):
        for _vs in (P.get(_k) or {}).values():
            out.update(_vs)
    out.update((P.get("cloth_accessory_subcats") or {}).get("leg") or ())
    out.update(P.get("clothes_bottom") or ())
    out.update(P.get("clothes_onepiece") or ())
    out.update(P.get("shoes") or ())
    return {str(x).strip().lower() for x in out}


def _is_legless_bad_word(w, drop=None):
    """ver0.57：legless 任何槽都不得出现腿词 / 下装词；legless 本身放行。"""
    s = str(w or "").strip().lower()
    if not s or s == "legless":
        return False
    toks = set(re.split(r"[^a-z0-9]+", s))
    if toks & _LEG_TOKEN_SET:
        return True
    if s in _LEG_ALIAS_WORDS:
        return True
    if drop is None:
        drop = _legless_drop_words()
    return s in drop


def _legless_only_acts():
    """coiling 是 legless 专属（e621：lamia/naga/snake 卷缠），其他物种不得出现。"""
    return {str(x).strip().lower() for x in (P.get("legless_only_acts") or ["coiling"])
            if str(x).strip()}


def _pos_banned(legless, solo=False):
    """ + ：coiling 只许 legless；mounting 除 legless 外单/双人通用（biped anthro 与人类也可）。"""
    bad = set()
    if not legless:
        bad |= _legless_only_acts()
    if legless:
        bad.add("mounting")
    return bad


def _clean_positions(d, bad):
    """从 spec 全槽与 prompt 中去掉不允许的体位词（不改 RNG，只做清理）。"""
    if not isinstance(d, dict) or not bad:
        return d
    sp = d.get("spec")
    if isinstance(sp, dict):
        for k, vs in list(sp.items()):
            if isinstance(vs, list):
                nv = [w for w in vs
                      if not (isinstance(w, str) and w.strip().lower() in bad)]
                if len(nv) != len(vs):
                    sp[k] = nv
        d["spec"] = sp
    pr = d.get("prompt") or ""
    if pr:
        hit = sorted({str(w).strip().lower() for w in _tok(pr)} & bad)
        if hit:
            pr2, _inj, _rem = _repair_prompt(pr, set(), set(hit), (), False, spec=None)
            d["prompt"] = pr2
    return d


def _cloth_vocab():
    """服装槽可能出现的全部词（上/下/全身/外搭/配饰/效果/定性/鞋），供排序与补词归类。"""
    out = set()
    for _k in ("cloth_top_subcats", "cloth_bottom_subcats", "cloth_fullbody_subcats",
               "cloth_outer_subcats", "cloth_accessory_subcats"):
        for _vs in (P.get(_k) or {}).values():
            out.update(_vs)
    for _k in ("clothes_top", "clothes_bottom", "clothes_outer", "clothes_onepiece",
               "shoes", "clothed_cues"):
        out.update(P.get(_k) or ())
    out.update((P.get("cloth_effect_weights") or {}).keys())
    out.update((P.get("coat_map") or {}).keys())
    out.update(P.get("thin_materials") or ())
    out.update(("nude", "bottomless", "partially_clothed", "crossdressing", "bulging breasts",
                "fully clothed", P.get("thin_material_cue") or "", "wet_clothing",
                "translucent_clothing"))
    return {str(x).strip().lower() for x in out if str(x).strip()}


def _order_clothes(c):
    """ver0.57：服装槽内顺序 上装 → 外搭 → 连体 → 下装 → 效果/定性 → 配饰（最后）。"""
    top_w = {str(x).strip().lower() for x in (P.get("clothes_top") or ())}
    for _vs in (P.get("cloth_top_subcats") or {}).values():
        top_w.update(str(x).strip().lower() for x in _vs)
    outer_w = {str(x).strip().lower() for x in (P.get("clothes_outer") or ())}
    for _vs in (P.get("cloth_outer_subcats") or {}).values():
        outer_w.update(str(x).strip().lower() for x in _vs)
    one_w = {str(x).strip().lower() for x in (P.get("clothes_onepiece") or ())}
    for _vs in (P.get("cloth_fullbody_subcats") or {}).values():
        one_w.update(str(x).strip().lower() for x in _vs)
    bot_w = {str(x).strip().lower() for x in (P.get("clothes_bottom") or ())}
    for _vs in (P.get("cloth_bottom_subcats") or {}).values():
        bot_w.update(str(x).strip().lower() for x in _vs)
    acc_w = set()
    for _vs in (P.get("cloth_accessory_subcats") or {}).values():
        acc_w.update(str(x).strip().lower() for x in _vs)
    acc_w.update(("belt", "suspenders", "sash"))

    def _rk(w):
        s = str(w).strip().lower()
        if s in top_w:
            return 0
        if s in outer_w:
            return 1
        if s in one_w:
            return 2
        if s in bot_w:
            return 3
        if s in acc_w:
            return 5
        return 4          # 效果 / 定性 / 其他（保持相对顺序）
    return sorted([w for w in c if w], key=_rk)


def _slot_insert_pos(toks, slot, spec):
    """首行动词列表 toks 中找 slot 槽的插入位置（按 SLOT_ORDER 与 spec 槽归属判定）。"""
    order = list(getattr(A, "SLOT_ORDER", []) or [])
    if not spec or slot not in order:
        return None
    si = order.index(slot)
    before, after = set(), set()
    for k in order[:si]:
        for w in (spec.get(k) or ()):
            before.add(str(w).strip().lower())
    for k in order[si + 1:]:
        for w in (spec.get(k) or ()):
            after.add(str(w).strip().lower())
    for i, t in enumerate(toks):
        tl = str(t).strip().lower()
        if tl in after and tl not in before:
            return i
    last_before = -1
    for i, t in enumerate(toks):
        if str(t).strip().lower() in before:
            last_before = i
    if last_before >= 0:
        return last_before + 1
    return len(toks)


def _legless_clean_result(d, drop=None):
    """ver0.57：非门内词（lamia / serpentine 等）经 repair 注入时，
    也按 legless 规则清扫全槽位与正文，堵住野路子把腿词 / 下装词带出来。"""
    if not isinstance(d, dict):
        return d
    if drop is None:
        drop = _legless_drop_words()
    sp = d.get("spec")
    if isinstance(sp, dict):
        for k, vs in list(sp.items()):
            if k in ("物种", "形态") or not isinstance(vs, list):
                continue
            nv = [w for w in vs
                  if str(w).strip().lower() == "legless" or not _is_legless_bad_word(w, drop)]
            if len(nv) != len(vs):
                if k == "服装":
                    nv = [("partially_clothed" if str(x).strip() == "fully clothed" else x)
                          for x in nv]
                    _ok = set(str(x).strip().lower() for x in (P.get("clothes_top") or ()))
                    _ok |= set(str(x).strip().lower() for x in (P.get("clothes_onepiece") or ()))
                    _ok |= set(str(x).strip().lower() for x in (P.get("clothes_outer") or ()))
                    if nv and not any(str(x).strip().lower() in _ok for x in nv):
                        _tops = [t for t in (P.get("clothes_top") or ()) if t not in nv]
                        if _tops:
                            nv.insert(0, _tops[0])
                sp[k] = nv
        d["spec"] = sp
    pr = d.get("prompt") or ""
    bad = sorted({str(w).strip() for w in _tok(pr)
                  if str(w).strip().lower() != "legless"
                  and _is_legless_bad_word(w, drop)})
    if bad:
        pr2, _inj, _rem = _repair_prompt(pr, set(), set(bad), (), False, spec=None)
        d["prompt"] = pr2
    return d


_SURFACE_CACHE = None


def _species_surface(sp):
    """物种体表缓存（131 种群表优先，补查 184 外的史前具体种）。"""
    global _SURFACE_CACHE
    key = (sp or "").strip().lower()
    if _SURFACE_CACHE is None:
        cache = {}
        try:
            for r in _species_pool():
                k = (r.get("_v") or r.get("物种") or "").strip().lower()
                if k:
                    cache[k] = (r.get("体表") or "").strip().lower()
        except Exception:
            pass
        try:
            for r in rows("131_species_pool_v2.csv", "物种", allow_paren=True):
                k = (r.get("_v") or r.get("物种") or "").strip().lower()
                if k and k not in cache:
                    cache[k] = (r.get("体表") or "").strip().lower()
        except Exception:
            pass
        _SURFACE_CACHE = cache
    return _SURFACE_CACHE.get(key, "")


def _is_cloaca(sp, grp):
    """泄殖腔角色判定（鳞类/爬行两栖/龙鳞龙/鸟类 + naga/lamia）。

    有 cloaca 的角色没有独立肛门，任何 anus/anal 相关标签都不得出现，
    一律改写为对应 cloaca 标签或剔除。鳞片体表（如 via prehistoric_species
    抽出的 dinosaur / velociraptor / tyrannosaurus_rex，其类群记为「其它」，
    但 prompt 会带 scalie 锚）同样按 cloaca 处理。
    """
    return (_cloaca_species(sp)
            or _genitalia_sub(grp).get("vulva") == "cloaca"
            or _species_surface(sp) == "scales")


# anus/anal 相关 → e621 合法 cloaca 对应词；无对应词的在 _to_cloaca_tag 里丢弃。
_CLOACA_TAG_MAP = {
    "anal_masturbation": "cloacal_masturbation",
    "anal_beads": "sex_toy_in_cloaca",
    "buttplug": "buttplug_in_cloaca",
    "spread_anus": "spread_cloaca",
    "presenting_anus": "presenting_cloaca",
    "autorimming": "autocloacalingus",
    "rimming": "cloacalingus",
    "anal_penetration": "cloacal_penetration",
    "tentacle_in_anus": "tentacle_in_cloaca",
    "penis_in_ass": "penis_in_cloaca",
    "strapon_in_ass": "strapon_in_cloaca",
    "penis_on_anus": "penis_on_cloaca",
    "glistening_anus": "glistening_cloaca",
    "gaping_anus": "gaping_cloaca",
    "anal_prolapse": "cloacal_prolapse",
    "anal_tugging": "cloacal_tugging",
    "tail_anus": "tail_cloaca",
    "y_anus": "y_cloaca",
    "anal_juice": "cloaca_juice",
    "anal_juices": "cloaca_juice",
    "excessive_anal_juice": "excessive_cloaca_juice",
    "anal_fluids": "cloacal_fluids",
    # ver0.57：vaginal 系 → cloaca 系（无对应词的在 _CLOACA_DROP_TAGS 丢弃）
    "vaginal": "cloacal",
    "vaginal_penetration": "cloacal_penetration",
    "vaginal_prodding": "cloacal_prodding",
    "vaginal_tugging": "cloacal_tugging",
    "gaping_vagina": "gaping_cloaca",
    "vaginal_knotting": "cloacal_knotting",
    "strapon_in_vagina": "strapon_in_cloaca",
    "tentacle_in_vagina": "tentacle_in_cloaca",
    "sex_toy_in_vagina": "sex_toy_in_cloaca",
    "dildo_in_vagina": "dildo_in_cloaca",
    "tail_in_vagina": "tail_in_cloaca",
    "penis_in_vagina": "penis_in_cloaca",
    "cum_in_vagina": "cum_in_cloaca",
    "cum_from_vagina": "cum_from_cloaca",
    "vaginal_fluids": "cloaca_juice",
    "excessive_vaginal_fluids": "excessive_cloaca_juice",
    "vaginal_fluid_drip": "cloacal_fluids",
    "vaginal_fluid_string": "cloacal_fluids",
}
# ver0.57：cloaca 无阴道——这些词无对应 cloaca 词，直接丢弃。
_CLOACA_DROP_TAGS = {"cervical_penetration", "cervical_contact", "touching_pussy",
                     "clitoris", "clitoral_stimulation"}


def _is_anus_tag(t):
    """anus/anal 相关标签判定（含 rimming/buttplug 同义族）。"""
    s = str(t or "").strip().lower()
    if not s:
        return False
    if s in _CLOACA_TAG_MAP:
        return True
    if "anus" in s or "anal" in s:
        return True
    if s.endswith(("_in_ass", "_on_ass", "_from_ass")):
        return True
    if s in ("rimming", "autorimming", "buttplug"):
        return True
    return False


def _is_vaginal_tag(t):
    """ver0.57：阴道系标签判定；cloaca 角色一律改写/丢弃。"""
    s = str(t or "").strip().lower()
    if not s:
        return False
    if s in _CLOACA_DROP_TAGS:
        return True
    if ("vagina" in s or "pussy" in s or "cervical" in s or "clitoris" in s
            or "womb" in s or "uterus" in s):
        return True
    return False


def _to_cloaca_tag(t):
    """把 anus 相关标签改写为对应 cloaca 标签；无对应词返回空串（丢弃）。
    ver0.57：vaginal 系同样改写为 cloaca 系或丢弃。"""
    s = str(t or "").strip()
    if not s:
        return s
    low = s.lower()
    if low in _CLOACA_DROP_TAGS:
        return ""
    if low in _CLOACA_TAG_MAP:
        return _CLOACA_TAG_MAP[low]
    if _is_anus_tag(s) or _is_vaginal_tag(s):
        return ""
    return s


def _strip_legless_acts(rng, acts, pov=False, fluids=None):
    """legless 不写腿部动作，否则 SDXL 会补出双脚。

    legless 同时禁止 butt 类动作/道具词（butt 类器官在 build_organs 侧禁）。
    POV 下 coiling 类动作禁用（会变成 lamia）。
    slithering 挪到 wet 附近的气液/材质区（不再留在动作槽）。
    命中即删；删到没有蛇形动作时补一个蛇形动作（coiling/slithering；rearing 是
    on_hind_legs 的别名，属腿动作，已禁），避免动作槽空着被其它词塞进 standing。
    """
    bad = set(P.get("legless_forbidden_acts") or []) | _LEG_ALIAS_WORDS
    def _coil(w):
        wl = str(w).lower()
        return ("coil" in wl) or (wl == "tail_wrap")
    # slithering 从动作槽挪到气液/材质槽（wet 附近）。
    _slither_acts = [a for a in acts if str(a).lower() == "slithering"]
    if _slither_acts:
        acts = [a for a in acts if str(a).lower() != "slithering"]
        if fluids is not None:
            for _sl in _slither_acts:
                if _sl not in fluids:
                    fluids.append(_sl)
    out = [a for a in acts if (a not in bad) and not _is_butt_tag(a)
           and not (pov and _coil(a))]
    if len(out) == len(acts):
        return acts
    _has_serp = any(("coil" in str(a).lower()) or ("slither" in str(a).lower())
                    or a == "tail_wrap" for a in out)
    if fluids is not None and not _has_serp:
        _has_serp = any(("slither" in str(f).lower()) or ("coil" in str(f).lower())
                        for f in fluids)
    if not out or (any(a in bad for a in acts) and not _has_serp):
        fb = [w for w in (P.get("legless_fallback_acts") or [])
              if w and not _is_butt_tag(w) and not (pov and _coil(w))
              and not _is_legless_bad_word(w)]
        if fb:
            _pick = rng.choice(fb)
            if _pick == "slithering" and fluids is not None:
                if "slithering" not in fluids:
                    fluids.append("slithering")
                if not out:
                    _alt = [w for w in fb if w != "slithering"]
                    if _alt:
                        out.append(_alt[0])
            elif _pick not in out:
                out.append(_pick)
    return out


def _body_lower_sizes(rng, form="anthro", legless=False, rear=False, scale=""):
    """hips → butt → thighs 是通用体型尺寸（SFW/NSFW 都抽，进「体型」槽）。
    顺序固定 hips → butt → thighs；feral 无 hips、legless 无 butt、feral/taur/legless 无大腿。
    概率/尺寸/细节沿用原 build_organs 的 bsize_prob / hips_*_weights / butt_*_weights 规则。"""
    out = []
    bp = dict(P.get("bsize_prob") or {})
    if scale == "gigantic":
        for _k, _v in ((P.get("scale_up") or {}).get("bsize_prob") or {}).items():
            bp[_k] = max(bp.get(_k, 0.0), _v)
    if form != "feral" and rng.random() < bp.get("hips", 0.0):
        _hs = _scale_up(rng, _wpick(rng, P.get("hips_size_weights") or {}) or "", scale)
        if _hs:
            out.append(_hs)
        _hd = _wpick(rng, P.get("hips_detail_weights") or {})
        if _hd:
            out.append(_hd)
    if not legless:              # ：legless 禁 butt（否则模型补尾巴 / legless 失效）
        if rear:
            out.append("butt")
            if rng.random() < 0.4:
                _bs = _scale_up(rng, _wpick(rng, P.get("butt_size_weights") or {}) or "", scale)
                if _bs:
                    out.append(_bs)
                _bd = _wpick(rng, P.get("butt_detail_weights") or {})
                if _bd:
                    out.append(_bd)
        elif rng.random() < bp.get("butt", 0.0):
            _bs = _scale_up(rng, _wpick(rng, P.get("butt_size_weights") or {}) or "", scale)
            if _bs:
                out.append(_bs)
            _bd = _wpick(rng, P.get("butt_detail_weights") or {})
            if _bd:
                out.append(_bd)
    # 大腿：紧跟 butt，没抽到 butt 也照抽；只抽一档尺寸；feral/taur/legless 无大腿组。
    if not legless and form not in ("feral", "taur"):
        _ts = _wpick(rng, P.get("thighs_size_weights") or {})
        if _ts:
            out.append(_ts)
    return out


def build_organs(rng, gender, grp, rear=False, scale="", form="anthro", sp="", anus_ok=True,
                 legless=False):
    """器官槽顺序：breasts → belly → 阴茎/balls → vulva → anus。
    hips → butt → 大腿尺寸 是通用体型尺寸（，见 _body_lower_sizes），SFW/NSFW 都抽，归「体型」槽。

    尺寸五档 small/big/huge/gigantic/hyper：gigantic_* 在词库是别名或 0 帖，
    但按本地实测（gigantic 生效、hyper 单独不生效）保留，属有意例外。
    pussy/vagina 都是 vulva 的别名，不写。
    anus = 形状档(y_anus/puffy_anus) → 通用尺寸 → 开口状态，tail_anus 只跟 puffy 走。
    阴茎分支按种类开头分 humanoid / animal 两族；hybrid_penis 是混合开关，取两个特征。
    rear=True（后视角）时 butt 必须写，否则后视机位看不到背面。
    """
    org = []
    has_penis = gender in ("male", "gynomorph", "futa")
    has_vulva = gender in ("female", "futa")
    has_breasts = gender in ("female", "gynomorph", "futa")
    knot = any(k in grp for k in P.get("knot_groups") or [])

    # 1) 胸在上，先 breasts/pecs，才往下写躯干
    # feral（wiki feral.md）：默认无半身乳房，busty_feral 是例外词，只留低概率
    if has_breasts and form == "feral":
        if rng.random() < P.get("feral_busty_prob", 0.01):
            org.append("busty_feral")
    elif has_breasts:
        org.append("breasts")
        org.append(_scale_up(rng, _wpick(rng, P["breast_size_weights"]) or "big_breasts", scale))
        _bd = _wpick(rng, P.get("breast_detail_weights") or {})
        if _bd:
            org.append(_bd)
        bb = P.get("breast_branch_probs") or {}
        _np, _ap = bb.get("nipple_size", 0.0), bb.get("areola", 0.0)
        if scale == "gigantic":
            _su = P.get("scale_up") or {}
            _np = max(_np, _su.get("nipple_size_prob", 0.0))
            _ap = max(_ap, _su.get("areola_prob", 0.0))
        if rng.random() < _np:
            org.append(rng.choice(P["nipple_size_words"]))
        if rng.random() < _ap:
            org.append(rng.choice(P["areola_words"]))
            if rng.random() < P.get("areola_color_prob", 0.0):
                _ac = _wpick(rng, P.get("areola_color_weights") or {})
                if _ac:
                    org.append(_ac)
        if rng.random() < bb.get("erect_nipples", 0.0):
            org.append("erect_nipples")
    elif gender == "male":        # male 无乳房；nipples/areola 只按低概率出
        if rng.random() < P.get("male_nipple_prob", 0.0):
            org.append("nipples")
            if rng.random() < P.get("male_areola_prob", 0.0):
                org.append("areola")

    # 2) 腰腹：belly 仍属器官槽（NSFW 分支）；hips → butt → 大腿 已改为通用体型（_body_lower_sizes），这里不再出。
    bp = dict(P.get("bsize_prob") or {})
    if scale == "gigantic":
        for _k, _v in ((P.get("scale_up") or {}).get("bsize_prob") or {}).items():
            bp[_k] = max(bp.get(_k, 0.0), _v)
    if rng.random() < bp.get("belly", 0.0):
        org.append(_scale_up(rng, _wpick(rng, P["belly_size_weights"]) or "", scale))
        _det = _wpick(rng, P.get("belly_detail_weights") or {})
        if _det:
            org.append(_det)

    # 3) 生殖器（前置门 animal/humanoid/anatomically_correct → 科属细分）
    _sub = {}
    for _g, _m in (P.get("genitalia_subtype_by_group") or {}).items():
        if _g in grp:
            _sub = _m
            break
    _forms = P.get("genitalia_kind_by_form") or {}
    _kw = _forms.get(form or "anthro") or _forms.get("anthro") or {}
    _akind = ""
    for _g, _k in (P.get("penis_animal_by_group") or {}).items():
        if _g in grp:
            _akind = _k
            break
    if has_penis:
        _kg = _wpick(rng, _kw) or "humanoid_genitalia"
        fam = "humanoid"
        _kind_tag = ""
        if _kg == "anatomically_correct_genitalia":
            org.append("anatomically_correct_penis")
            fam = "ac"
        elif _kg == "animal_genitalia" and form != "feral" and rng.random() < P.get("hybrid_penis_prob", 0.0):
            org.append("hybrid_penis")
            pool = list(P.get("hybrid_feature_pool") or ["knot"])
            rng.shuffle(pool)
            org += pool[:2]
            fam = "hybrid"
        elif _kg == "animal_genitalia":
            _kind_tag = _sub.get("penis") or _akind or "animal_penis"
            # ver0.54：cloaca 物种的「阴茎」词条就是 cloaca，挂在男性身上会被模型
            # 读成有泄殖腔/阴道（male/male 场景直接 herm 化），男性一律改 humanoid_penis。
            if _kind_tag == "cloaca" and gender == "male":
                _kind_tag = "humanoid_penis"
            org.append(_kind_tag)
            fam = "animal"
        else:
            org.append("humanoid_penis")
        size = _scale_up(rng, _wpick(rng, P["penis_size_weights"]), scale)
        if size and _kind_tag not in (P.get("duo_no_size_penis_kinds") or []):
            org.append(size)
        if fam in ("animal", "humanoid"):
            org += _penis_feats_words(rng, _kind_tag, fam, grp)
        if rng.random() < 0.80:
            org.append("balls")
            bs = _scale_up(rng, _wpick(rng, P["balls_size_weights"]), scale)
            if bs:
                org.append(bs)
            _bd = _wpick(rng, P.get("balls_detail_weights") or {})
            if _bd:
                org.append(_bd)

    if has_vulva:
        if _genitalia_sub(grp).get("vulva") == "cloaca" or _cloaca_species(sp):
            # 泄殖腔类群只写 cloaca / horizontal / vertical，
            # 不写 humanoid_vulva，也不挂 clitoris（那是哺乳动物结构）。
            org.append(_cloaca_vulva_word(rng))
        else:
            _kg = _wpick(rng, _kw) or "humanoid_genitalia"
            if _kg == "anatomically_correct_genitalia":
                org.append("anatomically_correct_vulva")
            elif _kg == "animal_genitalia":
                org.append(_sub.get("vulva") or "vulva")
            else:
                org.append("humanoid_vulva")
            _vp = P.get("vulva_branch_probs") or {}
            if rng.random() < _vp.get("clitoris", 0.0):
                org.append("clitoris")
            if rng.random() < _vp.get("clitoral_hood", 0.0):
                org.append("clitoral_hood")

    # 4) anus 最后（正面/侧面/POV 等非后视机位看不到背面，禁止写；）
    if anus_ok and not _is_cloaca(sp, grp) and rng.random() < bp.get("anus", 0.0):
        shape = _wpick(rng, P.get("anus_shape_weights") or {"": 1.0})
        size = None if shape else _scale_up(rng, _wpick(rng, P.get("anus_size_weights") or {}), scale)
        state = _wpick(rng, P.get("anus_state_weights") or {})
        aw = [x for x in (shape, size, state) if x]
        if (shape == "puffy_anus" and any(k in grp for k in P.get("tail_groups") or [])
                and rng.random() < P.get("anus_tail_prob", 0.0)):
            aw.append("tail_anus")
        if aw:
            org.append("anus")
            org += aw

    # R19.5：gigantic 贯通与唯一化
    tiers = _TIER_ORDER
    def _is_tier(w, fam):
        return w.endswith("_" + fam) and w.split("_")[0] in tiers

    gig = [w for w in org if w.startswith("gigantic_")]
    if len(gig) > 1:                       # 全局只留一个 gigantic
        seen = False
        out = []
        for w in org:
            if w.startswith("gigantic_"):
                if seen:
                    out.append("huge_" + w[len("gigantic_"):])
                else:
                    out.append(w)
                    seen = True
            else:
                out.append(w)
        org = out
        gig = [gig[0]]

    if (scale == "gigantic" and not gig
            and not any(w.startswith("hyper_") and w[6:] in
                        ("breasts", "penis", "balls", "butt", "belly", "hips", "anus")
                        for w in org)):
        for fam in ("breasts", "penis", "butt", "belly", "hips", "balls"):
            base_i = next((i for i, w in enumerate(org)
                           if w == fam or (w.endswith("_" + fam)
                                           and w.split("_")[0] not in tiers)), None)
            size_i = next((i for i, w in enumerate(org) if _is_tier(w, fam)), None)
            if base_i is None and size_i is None:
                continue
            if base_i is not None:          # 基词后插入 gigantic，保留基词
                out = []
                for i, w in enumerate(org):
                    if _is_tier(w, fam) and i != base_i:
                        continue
                    if i == base_i and _is_tier(w, fam):
                        out.append("gigantic_" + fam)
                        continue
                    out.append(w)
                    if i == base_i:
                        out.append("gigantic_" + fam)
                org = out
            else:                            # 只有尺寸词：原地替换
                org = ["gigantic_" + fam if _is_tier(w, fam) else w for w in org]
            break

    org = [w for w in org if w]
    return org


def build_nsfw(rng, gender, grp, mode="exposed", rear=False, scale="", form="anthro", sp="", anus_ok=True,
               legless=False):
    """返回 (器官, 液气) 两个列表；非 NSFW 返回空。

    mode="clothed"：C 档只给「布下的证据」，不写本体器官。
    泄殖腔类群（sp 命中 cloaca）连证据也不走 camel_toe / vulva_outline。
    """
    if mode == "clothed":
        if gender == "female":
            if _genitalia_sub(grp).get("vulva") == "cloaca" or _cloaca_species(sp):
                return list(P.get("nsfw_clothed_cues_cloaca") or []), []
            return list(P.get("nsfw_clothed_cues_female") or ["camel_toe", "vulva_outline"]), []
        cue_w = P.get("nsfw_clothed_cue_weights") or {"bulge": 0.65, "erection_under_clothing": 0.35}
        r0, acc, cue = rng.random(), 0.0, next(iter(cue_w))
        for k, w in cue_w.items():
            acc += w
            if r0 < acc:
                cue = k
                break
        cues = [cue]
        if cue == "erection_under_clothing" and rng.random() < P.get("nsfw_tenting_prob", 0.0):
            cues.append("tenting")
        if form == "feral":
            return [], []
        _base = list(P.get("nsfw_clothed_cues_male_base")
                     or ["genital_outline", "humanoid_penis", "big_penis"])
        if form == "taur":              # taur 下半身是 feral，C 档证据也走动物型
            _base = ["animal_penis" if w == "humanoid_penis" else w for w in _base]
        return _base + cues, []

    org, flu = [], []
    if rng.random() < P.get("nsfw_organ_prob", 0.0):
        org = build_organs(rng, gender, grp, rear=rear, scale=scale, form=form, sp=sp,
                           anus_ok=anus_ok, legless=legless)
        if gender in ("male", "gynomorph", "futa") and rng.random() < P.get("organ_erection_prob", 0.0):
            org.append("erection")
    if rng.random() < P.get("nsfw_fluid_prob", 0.0):
        flu = _fluid_pool(rng, gender=gender, site="solo")
    return org, flu



def _fluid_pool(rng, gender=None, site=None, has_penis=False, has_vulva=False,
                has_breast=False):
    """按类别概率抽一个液体词（第 5 轮接线）。

    生殖液体（genital）55% / 身体液体（bodily）45%，来自拆轴后的两张权重表；
    再按角色能力与场景过滤：无阴茎不写 cum/precum 族，无外阴不写 vaginal 族，
    口部场景只留唾液，肛交场景保留 anal_fluids。过滤后为空回落旧 fluids 五词。
    ver0.54：cum_in_vagina 这类以 cum 开头的词也要求外阴；breast 族要求胸在场。
    """
    gw = P.get("fluids_genital_weights") or {}
    bw = P.get("fluids_bodily_weights") or {}
    if gw and bw:
        w = dict(gw if rng.random() < P.get("fluid_genital_prob", 0.55) else bw)
    else:
        w = {}
    if gender:
        has_penis = gender in ("male", "gynomorph", "futa", "intersex")
        has_vulva = gender in ("female", "gynomorph", "futa", "intersex")
        has_breast = has_vulva
    def _cap(k):
        if not has_penis and any(t in k for t in ("cum", "precum", "ejaculation")):
            return False
        if not has_vulva and (k.startswith("vaginal") or "vagina" in k):
            return False
        if not has_breast and ("breast" in k or "lactat" in k or k in ("milk", "excessive_milk")):
            return False
        return True
    if w:
        w = {k: v for k, v in w.items() if _cap(k)}
    if w and site:
        if site in ("oral", P.get("duo_rimming_tag", "rimming")):
            keep = {"saliva", "saliva_string", "saliva_drip", "drooling", "excessive_drooling", "excessive_saliva", "wet"}
            w = {k: v for k, v in w.items() if k in keep}
        elif not site.startswith("anal"):
            w = {k: v for k, v in w.items() if not (k.startswith("anal") or "anal_juice" in k)}
    elif w:
        # site 为空（例如双人非插入分支）：肛液只在肛交场景出现
        w = {k: v for k, v in w.items() if not (k.startswith("anal") or "anal_juice" in k)}
    if not w:
        if site in ("oral", P.get("duo_rimming_tag", "rimming")):
            return ["saliva"]
        return [rng.choice(P["fluids"])]
    _w = _wpick(rng, w)
    return [_w or rng.choice(P["fluids"])]


def _fluid_umbrella(rng, word):
    """总称按词所属类别选：生殖液体→genital_fluids，身体液体→bodily_fluids。"""
    um = P.get("fluid_umbrellas") or []
    if not um:
        return word
    gw = P.get("fluids_genital_weights") or {}
    bw = P.get("fluids_bodily_weights") or {}
    pick = ("genital_fluids" if word in gw
            else "bodily_fluids" if word in bw
            else rng.choice(um))
    return pick if pick in um else rng.choice(um)


def _excessive(rng, fluids):
    """5% 概率把液体升级成 excessive_xx；无对应词则原样。"""
    if not fluids:
        return fluids
    if rng.random() >= P.get("excessive_fluid_prob", 0.0):
        return fluids
    m = P.get("excessive_fluid_map") or {}
    for i, w in enumerate(fluids):
        if w in m:
            out = list(fluids)
            out[i] = m[w]
            return out
    return fluids


def _depth(rng):
    """两档贯穿深度（批四）：shallow 40 / deep 60。"""
    w = P.get("penetration_depths") or {}
    if not w:
        return "deep_penetration"
    r, acc = rng.random(), 0.0
    for k, v in w.items():
        acc += v
        if r < acc:
            return k
    return next(iter(w))


def _has_depth(acts):
    return any(a in (P.get("penetration_depths") or {}) for a in acts)


# ver0.57：旧 「taur POV 不写贯穿」的规则被覆盖——
# POV 无论形态（含 taur）都必须给贯穿部位与深度抽签。


# POV 写 deep_penetration 却不写贯穿部位时，模型只能凭空补；
# 这些词已经点明「怎么进入」，补部位前先看有没有。
_POV_SITE_SKIP = {"vaginal_penetration", "anal_penetration", "cloacal_penetration",
                  "goo_penetration", "tentacle_penetration",
                  "tentacle_in_vagina", "tentacle_in_anus"}
# ver0.57：POV 必须有贯穿部位词（oral/anal/vaginal 三选一；cloaca 用 cloacal）。
_POV_SITE_TAGS = {"oral", "oral_penetration", "vaginal_penetration", "anal_penetration",
                  "cloacal_penetration", "strapon_in_vagina", "strapon_in_ass",
                  "strapon_in_cloaca", "goo_penetration",
                  "tentacle_penetration", "tentacle_in_vagina", "tentacle_in_anus"}


def _pov_penetration_site(rng, P, role, subject_gender, viewer_gender, cloth_mode, cloaca=False):
    """ver0.57：POV 必须有贯穿部位，候选 = oral / anal / vaginal
    （cloaca 角色仍写 cloacal_penetration；权重见 params pov_site_weights_*）。
    penetrating pov = 主体（画面里那位）被进入；receiving pov = 观者被进入。
    主体下半身还穿着（C 档）时阴道被布料挡住，不选 vaginal；男主体不选 vaginal（避免 herm 化）。"""
    # gynomorph 按 wiki 是 female body + penis（无 vulva），只能走 anal/oral。
    fem = set(P.get("pov_vulva_genders") or ["female", "futa"])
    w_vulva = P.get("pov_site_weights_vulva") or {
        "oral_penetration": 0.15, "vaginal_penetration": 0.55, "anal_penetration": 0.30}
    w_other = P.get("pov_site_weights_no_vulva") or {
        "oral_penetration": 0.25, "anal_penetration": 0.75}
    if role == "receiving_pov":
        # ver0.54 P0-B：receiving 时主体（画面里那位）是贯穿方，部位词会落在主体身上。
        # 男主体写 vaginal 会被模型画成有阴道（herm 化，男主体实测），排除 vaginal。
        if subject_gender == "male":
            return _wpick(rng, w_other) or "anal_penetration"
        receiver = "female" if viewer_gender == "female_pov" else "male"
        blocked = False              # 观者在画面外，服装不参与判断
    else:
        receiver = subject_gender
        blocked = (cloth_mode == "clothed")
    if cloaca:
        # cloaca 角色没有独立肛门，受体位一律写 cloacal_penetration。
        # ver0.57：receiving_pov 时受方是观者，也避开 vaginal 系（只走 oral/anal）。
        if role != "receiving_pov":
            return P.get("duo_cloacal_site_tag") or "cloacal_penetration"
        return _wpick(rng, w_other) or "anal_penetration"
    if receiver in fem and not blocked:
        return _wpick(rng, w_vulva) or "vaginal_penetration"
    return _wpick(rng, w_other) or "anal_penetration"


def _pov_pair_tag(role, subject_gender, viewer_gender):
    """ver0.54 P0-B：配对标签矩阵（方向 × 主体性别 × 观者性别）；两头性别不明就不写。"""
    vg = ("female" if str(viewer_gender).startswith("female")
          else "male" if str(viewer_gender).startswith("male") else "")
    sg = {"male": "male", "female": "female",
          "gynomorph": "gynomorph", "futa": "herm"}.get(subject_gender, "")
    if not vg or not sg:
        return ""
    giver, receiver = (sg, vg) if role == "receiving_pov" else (vg, sg)
    return "%s_penetrating_%s" % (giver, receiver)


# POV 细支（对照本地 e621 词表，统一用规范下划线 tag；树显示中文，prompt 仍英文）。
POV_MASTER = "POV"
POV_ROLE_ORDER = ("penetrating_pov", "receiving_pov")
POV_VIEWER_ORDER = ("male_pov", "female_pov")
POV_AGE_TAGS = ("young_pov", "older_pov")
POV_DOMSUB_TAGS = ("dominant_pov", "submissive_pov")
POV_PAIR_TAGS = ("human_on_anthro", "anthro_penetrating_human",
                 "human_on_feral", "feral_penetrating_human")
POV_DETAIL_TAGS = (set(POV_ROLE_ORDER) | set(POV_VIEWER_ORDER) | set(POV_AGE_TAGS)
                   | set(POV_DOMSUB_TAGS) | set(POV_PAIR_TAGS)
                   | {"first_person_view", "pov_hands"})
# looking_at_another 已直接从 gaze_tags 池里删除（不再需要运行时禁）。
# POV 视线全放行；looking_through_legs_at_viewer 仅 legless 禁（legless 腿词清扫已覆盖）。

# 只对非人角色把体型/体态复合词的性别后缀去掉（SDXL 先验会把
# muscular_female / slim_male 这类 xx_性别 词拉回人类）。年龄词 mature_*/older_*/younger_*
# 与贯穿/动作类标签是合法 e621 标签，保持原样；人类角色整段不动。
_BUILD_GENDER_SUFFIXES = ("male", "female", "gynomorph", "intersex", "herm", "futa")
_BUILD_NEUTRAL_BASES = ("morbidly_obese", "slightly_chubby", "muscular",
                        "overweight", "obese", "slim")


def _strip_build_gender(tags):
    """非人角色体型/体态词去性别后缀：muscular_female→muscular 等；其余标签原样保留。"""
    out = []
    for t in tags:
        if not isinstance(t, str):
            out.append(t)
            continue
        nt = t
        for base in _BUILD_NEUTRAL_BASES:
            pref = base + "_"
            if t.startswith(pref) and t[len(pref):] in _BUILD_GENDER_SUFFIXES:
                nt = base
                break
        out.append(nt)
    return out


def _pov_role_viewer(rng, P, gender, form, must, forbid, legless=False):
    """按细支约束选角色与观者性别；无约束时保持原逻辑的默认与权重。
    返回 (role, viewer_gender)；约束无解返回 (None, None)。
    legless=True 时不使用 human_on_anthro / anthro_penetrating_human 等配对定性：
    这些标签会把蛇形主体拉回有腿模型。"""
    roles = list(POV_ROLE_ORDER)
    must_r = [r for r in roles if r in must and r not in forbid]
    forbid_r = {r for r in roles if r in forbid}
    if must_r:
        roles = [r for r in roles if r in must_r]
    else:
        roles = [r for r in roles if r not in forbid_r]
    if legless:
        # legless / serpentine 的 POV 不写人类×兽人配对标签；
        # 树上若同时强制了配对子分支，也不拿它来筛角色（否则无解会误关 POV）。
        must_p, forbid_p = [], set()
        pair_by_role = {}
    else:
        must_p = [p for p in POV_PAIR_TAGS if p in must and p not in forbid]
        forbid_p = {p for p in POV_PAIR_TAGS if p in forbid}
        pair_by_role = ((P.get("pov_pair_by_role_feral") if form == "feral" else None)
                        or P.get("pov_pair_by_role") or {})
    cand = []
    for r in roles:
        pair = pair_by_role.get(r)
        if pair and pair in forbid_p:
            continue
        if must_p and pair and pair not in must_p:
            continue
        cand.append(r)
    if not cand:
        return None, None
    default_role = (P.get("pov_role_by_gender") or {}).get(gender) or "penetrating_pov"
    if default_role in cand:
        cand = [default_role] + [r for r in cand if r != default_role]
    must_v = [v for v in POV_VIEWER_ORDER if v in must and v not in forbid]
    forbid_v = {v for v in POV_VIEWER_ORDER if v in forbid}
    for r in cand:
        if r == "penetrating_pov":
            weights = {"male_pov": 1.0}
        elif gender == "male":
            weights = {"male_pov": 1.0}
        elif form == "taur":
            _p = min(1.0, max(0.0, float(P.get("taur_pov_female_viewer_prob", 0.05))))
            weights = {"female_pov": _p, "male_pov": 1.0 - _p}
        else:
            weights = dict(P.get("pov_receiving_viewer_weights")
                           or {"female_pov": 0.75, "male_pov": 0.25})
        pool = {k: w for k, w in weights.items()
                if w > 0 and k not in forbid_v and (not must_v or k in must_v)}
        if not pool:
            continue
        if len(pool) == 1:
            return r, next(iter(pool))
        vg = _wpick(rng, pool)
        if vg:
            return r, vg
    return None, None


GLISTEN_W = {
    "glistening_body": 0.28, "glistening_skin": 0.22, "glistening_breasts": 0.18,
    "glistening_nipples": 0.08, "glistening_penis": 0.12, "glistening_anus": 0.07,
    "glistening_muscles": 0.04, "glistening_tentacles": 0.01,
}


def _glisten_word(rng, gender, organs, body, features, form="anthro"):
    """裸 glistening 会把反光乱撒到全身，按实际存在的部位挑具体词。"""
    have = {"glistening_body": True, "glistening_skin": True}
    if gender in P.get("female_present_genders", []) and form != "feral":
        have["glistening_breasts"] = True
        have["glistening_nipples"] = True
    if any("penis" in o for o in organs):
        have["glistening_penis"] = True
    if any("anus" in o or o in ("spread_anus", "gaping_anus") for o in organs):
        have["glistening_anus"] = True
    if any("muscle" in w or "abs" in w or "pecs" in w for w in body):
        have["glistening_muscles"] = True
    if any("tentacle" in f for f in features):
        have["glistening_tentacles"] = True
    pool = {k: w for k, w in GLISTEN_W.items() if have.get(k)}
    tot = sum(pool.values()) or 1.0
    return _wpick(rng, {k: w / tot for k, w in pool.items()})


def _gas_words(rng, nsfw, cam, organs):
    """气体：musk 随时可用；fart/gas 只在 NSFW 且下半身可见时。"""
    gw = dict(P.get("gas_tags") or {})
    if not gw:
        return []
    rear = cam == "rear_view"
    pool = {}
    for k, w in gw.items():
        if ("fart" in k or "gas" in k) and not (nsfw and rear):
            continue
        pool[k] = w
    if not pool:
        return []
    tot = sum(pool.values()) or 1.0
    w = _wpick(rng, {k: v / tot for k, v in pool.items()})
    return [w] if w else []


# 气体槽与火源/户外/雾汽云冲突。
_FIRE_TAGS = {
    "fire", "campfire", "bonfire", "torch", "fireplace", "candle",
    "candlelight", "flame", "flames", "burning", "embers", "ember",
    "sparks", "fireworks",
}
_GAS_VISUAL_TAGS = {
    "fog", "steam", "cloud", "clouds", "smoke", "mist", "haze",
}


def _gas_conflict(scene, light, fg, media, scene_indoor):
    """火源、户外背景、已有雾汽云时禁用气体槽。"""
    if scene_indoor is False:
        return True
    tags = set(scene) | set(light) | set(fg) | set(media)
    if tags & _FIRE_TAGS:
        return True
    if tags & _GAS_VISUAL_TAGS:
        return True
    return False


def _design_once(seed, verbose=True, nsfw=False, form_deny=None,
                 form_must=None, theme_hint=None, theme_ban=None,
                 human_forced=False, gender_allow=None, art_forbid=None,
                 style_allow=None, style_must=None, pov_force=None,
                 pov_must=None, pov_forbid=None, species_must=None,
                 species_forbid=None, eye_roll_force=False,
                 cam_force=None, cam_ban=None):
    rng = random.Random(seed)
    theme_name = _pick_theme(rng)
    th = THEMES[theme_name]
    _realism_forced = _style_realism_forced(style_allow, style_must)
    # kink 类不再进体型槽；POV 时归 POV 段，单人非 POV 仅主题 incest 保留。
    _ident_kink, _incest_kink = [], []
    # ver0.57：LGBT 词并入性别槽（性别词之后），不再放特征槽。
    _gender_extra = []

    species = _species_pool()
    _sp_forbid = {str(x).strip().lower() for x in (species_forbid or ())}
    if _sp_forbid:
        _sp_fb = [r for r in species if _species_name(r) not in _sp_forbid]
        if _sp_fb:
            species = _sp_fb
    if _serpentine_banned(form_deny):
        # G-B：禁 serpentine（Draconcopode）时，强制蛇形的物种（naga/lamia/draconcopode）
        # 不进池、不被强制。
        _sp_s = [r for r in species
                 if not _forces_serpentine(r.get("物种") or r.get("_v") or "")]
        if _sp_s:
            species = _sp_s
    if form_must and "serpentine" in set(form_must):
        # serpentine 可选物种只保留蛇系（snake/cobra/naga），
        # 龙类不再进入 serpentine（naga 后面不再出现 dragon 等）；只在强制形态为 serpentine 时收窄池子。
        _sp_f = [r for r in species
                 if _serpentine_allowed(r.get("物种") or r.get("_v") or "")]
        if _sp_f:
            species = _sp_f
    if _realism_forced:
        # 写实画风只拦截 legless（serpentine 形态及 legless_species 物种）。
        _sp_r = [r for r in species
                 if not _realism_legless_banned(r.get("物种") or r.get("_v") or "")]
        if _sp_r:
            species = _sp_r
    _sp_must = {str(x).strip().lower() for x in (species_must or ())}
    if _sp_must:
        # 物种门「必须」在抽取前锁物种池；自动池没有的物种（低于 posts 门槛等）
        # 从全量可用行里找，仍受禁止门、serpentine 白名单、写实×legless 等硬约束限制。
        _sp_m = [r for r in species if _species_name(r) in _sp_must]
        if not _sp_m:
            _all_rows = _species_force_rows()
            if _sp_forbid:
                _all_rows = [r for r in _all_rows if _species_name(r) not in _sp_forbid]
            if form_must and "serpentine" in set(form_must):
                _all_rows = [r for r in _all_rows
                             if _serpentine_allowed(r.get("物种") or r.get("_v") or "")]
            if _serpentine_banned(form_deny):
                _all_rows = [r for r in _all_rows
                             if not _forces_serpentine(_species_name(r))]
            if _realism_forced:
                _all_rows = [r for r in _all_rows
                             if not _realism_legless_banned(_species_name(r))]
            if not HUMAN_ENABLED:
                _all_rows = [r for r in _all_rows if _species_name(r) != "human"]
            _sp_m = [r for r in _all_rows if _species_name(r) in _sp_must]
        if _sp_m:
            species = _sp_m
    pool = rows("139_base_tags.csv", "词")
    by = {}
    for r in pool:
        by.setdefault(r["槽"], []).append(r)

    def top(slot, n, need=None, must=None, pred=None):
        need = P["default_min_docs"] if need is None else need
        cand = [r["_v"] for r in by.get(slot, []) if num(r, "次数") >= need]
        if must:
            cand = [c for c in cand if any(m in c for m in must)]
        if pred:
            cand = [c for c in cand if pred(c)]
        cand = list(dict.fromkeys(cand))      # horns 与 horn 归一到同一个词，去重防加权
        return rng.sample(cand, min(n, len(cand))) if cand else []

    def ing_actions(n=1):
        cand = [r["_v"] for r in by.get("动作", [])
                if ing_pat.search(r["_v"]) and num(r, "docs") >= P["action_min_docs"]
                and r["_v"] not in check_prompt.COMPOSE]
        return rng.sample(cand, min(n, len(cand))) if cand else []

    gw = P["solo_gender_weights"]
    if gender_allow:
        # ver0.54 P0-A：性别门在抽签前就生效，而不是抽完再被 40 种子碰运气筛掉。
        _gw = {k: v for k, v in gw.items() if k in set(gender_allow)}
        if _gw:
            gw = _gw
    if not nsfw and P.get("futa_requires_nsfw"):   # futa/herm 只在 NSFW 分支成立
        gw = {k: v for k, v in gw.items() if k != "futa"}
    if theme_hint == "lgbt":
        # LGBT 只考虑男男 / 女女；gynomorph / herm(futa) 不进 LGBT
        _gw_lgbt = {k: v for k, v in gw.items() if k in ("male", "female")}
        if _gw_lgbt:
            gw = _gw_lgbt
    # POV 总开关「必须」时，futa/herm 机位规则（rear_view）与 POV 互斥，不再抽 futa。
    _pov_force_ok = (pov_force is True and bool(nsfw or not P.get("pov_requires_nsfw", True)))
    if _pov_force_ok:
        _gw_nf = {k: v for k, v in gw.items() if k != "futa"}
        if _gw_nf:
            gw = _gw_nf
    if HOT_ENABLED:
        # 61B HOT：性别树=低热度（p25 以下）不进 HOT；其余按 sqrt(posts/median) 热力加权。
        _gw_hot = {}
        for _gk, _gv in gw.items():
            _hw = _hot_weight("gender", _gk)
            if _hw is not None:
                _gw_hot[_gk] = max(0.0, float(_gv)) * _hw
        if _gw_hot:
            gw = _gw_hot
    gender = rng.choices(list(gw), weights=[gw[k] for k in gw])[0]
    sp_row = _pick_species(rng, species)
    sp = sp_row["_v"] if sp_row else "anthro"
    # 一键人类直接强制 human，而不是「在池子里加一条 human」。
    if HUMAN_ENABLED:
        human_forced = True
    if human_forced and HUMAN_ENABLED:
        sp_row = {"物种": "human", "_v": "human", "类群": "人类", "体表": "skin", "posts": 0}
        sp = "human"
    species_extra = []
    human_race = ""
    if sp == "prehistoric_species":
        alt = _pick_prehistoric(rng, species)
        if alt:
            sp_row, sp = alt, alt["_v"]
            species_extra.append("prehistoric_species")
    if sp == "naga":
        # naga 是体型不是基础物种，单写 naga 模型只能按人形/蛇人硬猜；
        # 按 wiki「usually snake with arms」补基础物种 snake（与 snake+serpentine 输出一致）。
        species_extra.append("snake")
    if sp == "human":
        human_race = rng.choice(P.get("human_races") or ["mixed_race"])
    # 热门 IP 角色按角色本来性别出（女性角色偏多，少量 gynomorph）
    hint = (P.get("species_gender_hint") or {}).get(sp) or {}
    if hint and rng.random() < P.get("species_gender_hint_prob", 1.0):
        if gender_allow:
            hint = {k: v for k, v in hint.items() if k in set(gender_allow)}
        if theme_hint == "lgbt":
            hint = {k: v for k, v in hint.items() if k in ("male", "female")}
        if _pov_force_ok and "futa" in hint:
            hint = {k: v for k, v in hint.items() if k != "futa"}
        if HOT_ENABLED and hint:
            _hh = {}
            for _hk, _hv in hint.items():
                _hw = _hot_weight("gender", _hk)
                if _hw is not None:
                    _hh[_hk] = max(0.0, float(_hv)) * _hw
            hint = _hh
        if hint:
            gender = rng.choices(list(hint), weights=[hint[k] for k in hint])[0]
    fem_present = gender in P["female_present_genders"]   # gynomorph/futa 呈现 female
    grp = (sp_row.get("类群") or "") if sp_row else ""
    _ip_skip = _is_ip_species(sp)   # ：IP 角色跳过 特征 / 发·眼 槽
    # 结构特征按解剖学分派，不再一锅端：
    # horn/antlers → 有角类群（熊/犬/猫/鼬/鼠/兔/鲸 不长角）
    # fangs        → 食肉目（牛/鹿/马 不长獠牙；当初 polar_bear+horn 是角的错，不是牙的错）
    # mane         → 马科
    if not _ip_skip:
        HORN_OK = tuple(P["horn_ok_groups"])
        FANG_OK = tuple(P["fang_ok_groups"])
        allow_horn = any(k in grp for k in HORN_OK)
        allow_fang = any(k in grp for k in FANG_OK)
        forbid = set(FEATURE_FORBID) | set(NON_FUR_FEATURES)
        if not allow_horn:
            forbid |= set(P["horn_forbid_words"])
        if not allow_fang:
            forbid |= set(P["fang_forbid_words"])
        if any(k in grp for k in P["mane_groups"]):   # 鬃毛只在马科成立
            pass
        else:
            forbid.add(P["mane_word"])
        # 特征槽 2026-12-11 收窄：只留决定性外观（体色 / 花纹 / 结构）。
        # 体色轴：body 是总称，下分 skin / fur，scales / feathers 另起一套——
        # 物种池带「默认体色」时以物种为准（北极熊要白、臭鼬要黑白条纹），没标就按
        # 「体表」取同族随机色（蛇拿 green_scales，不会拿到 green_fur）。
        feat_pool = [r["_v"] for r in by.get("特征", [])
                     if num(r, "次数") >= P["feature_min_docs"] and r["_v"] not in forbid]
        extras = [c for c in feat_pool if c in PATTERN_FEAT or c in STRUCT_FEAT]
        species_colors = [c.strip() for c in (sp_row.get("默认体色") or "").split(";")
                          if c.strip()] if sp_row else []
        surface = (sp_row.get("体表") or "body").strip().lower() if sp_row else "body"
        if surface not in SURFACE_COLORS:
            surface = "body"
        family = SURFACE_COLORS[surface]
        # 特征槽可空（只走 C）：blue_fur 的 canid 很常见，幻想种更多，
        # 不拿「物种=体色」的现实规则框死；空槽整个省掉，不写体色也不写花纹。
        feat_omit = rng.random() < P.get("feature_omit_prob", 0.0)
        if sp == "human":
            # 人类肤色走独立池；不套 fur/scales 色板，也不吃 feature_omit。
            features = [rng.choice(P.get("human_skin_tones") or ["tan_skin"])]
        elif feat_omit:
            features = []
        elif species_colors:
            features = [c for c in species_colors if c not in forbid]
        else:
            # 兜底色不用 multicolored_*：一身五彩是强词，不能当「未知物种」的默认
            fam = [c for c in family if not c.startswith("multicolored")]
            features = [rng.choice(fam or family)]
        # 签名结构词按类群常驻：有角类群必须出角、马科必须出鬃毛，
        # 「野山羊没有角」「马没有鬃毛」比少写一个花纹错得多。
        sig = None
        if allow_horn:
            sig = "antlers" if any(k in sp for k in P["antler_keywords"]) else "horn"
            if sig in forbid:
                sig = None
        if sig is None and "马科" in grp and P["mane_word"] not in forbid:
            sig = P["mane_word"]
        if sig and sig not in features:
            features.append(sig)          # 角/鬃毛占掉第二个位置，不再叠花纹
        elif not feat_omit and not species_colors and extras and rng.random() < P["extras_prob"]:
            w = rng.choice(extras)
            # markings 是统称：已有花纹就不再叠一层
            if not (w == "markings" and any(e in PATTERN_FEAT for e in features)):
                features.append(w)
        if not features and not feat_omit:
            features = top("特征", 1, P["feature_min_docs"], pred=lambda c: c not in forbid)

        # ---- 发/眼（必写档）：hair 一定带发色，发长/发型是修饰 ----
        def _hue(tag):
            return tag.split("_")[0]

        body_hue = next((_hue(f) for f in features
                         if any(f.endswith(s) for s in COLOR_SUFFIXES)
                         and not f.startswith("multicolored")), None)
        # 相邻色也避开：orange_hair 配 tan_fur 读起来糊成一团（第 2 轮统计 5.4%）
        near = set(P.get("near_hues", {}).get(body_hue, [])) if body_hue else set()
        hair_pick = [c for c in HAIR_COLORS
                     if _hue(c) != body_hue and _hue(c) not in near]
        # 体色本身就是 multicolored 时不再给 multicolored_hair：一身五颜六色 + 五彩头发读起来像调色盘
        if any(f.startswith("multicolored") for f in features):
            hair_pick = [c for c in hair_pick if c != "multicolored_hair"]
        hair_color = rng.choice(hair_pick or HAIR_COLORS)
        eye = [rng.choice([c for c in EYE_COLORS if _hue(c) != _hue(hair_color)] or EYE_COLORS)]
        hair_len = rng.choice(HAIR_LEN_F if fem_present else HAIR_LEN_M)
        hair = [hair_color, hair_len]
        if rng.random() < P["hair_style_prob"]:
            if sp == "human":
                styles = P.get("human_hair_styles") or HAIR_STYLE
            elif hair_len == "short_hair":
                styles = P["hair_style_short"]
            elif hair_len == "medium_hair":
                styles = P["hair_style_medium"]
            else:
                styles = HAIR_STYLE
            hair.append(rng.choice(styles))
        # 竖瞳只给猫科 / 鼬科 / 龙
        if any(k in grp for k in P["slit_pupil_groups"]) and rng.random() < P["slit_pupil_prob"]:
            eye.append("slit_pupils")
        hair_eye = hair + eye
    else:
        # IP 角色跳过「特征」（body/花纹）与「发/眼」槽：不抽取、不组装，直接到性别
        features = []
        hair_eye = []
    # ---- 体型（R13）：体质 × 轮廓 × 身份词 ----
    # 语料体型池只有 muscular/slim/voluptuous 可用，且混着别名与弱词；改成结构池，
    # 体质按性别分池，轮廓词只给女体（wide_hips/thick_thighs/top_heavy）。
    build_key = ("male" if not fem_present
                 else ("female" if gender == "female" else "intersex"))
    build = _wchoice(rng, P.get("body_build_%s" % build_key) or {})
    body = [build] if build else []
    # 体型档给轮廓词（hourglass/venus/curvy/bottom_heavy/top_heavy/voluptuous），不再单出 gigantic
    _sil = _wchoice(rng, P.get("body_silhouette_weights") or {})
    if _sil and (fem_present or _sil not in (P.get("body_silhouette_female_only") or [])):
        body.append(_sil)
    # 肥胖轴分级——morbidly_obese 35%，余下 obese/overweight 均分
    if build and build in (P.get("fat_builds") or []) and build != "stocky":
        _fg = _wchoice(rng, P.get("fat_grades") or {})
        if _fg:
            body = [_fg + ("male" if build_key == "male" else ("female" if build_key == "female" else "intersex"))]
    # 肌肉分级 / musclegut / 胸肌 / 腹肌变种 / 腰胯（wiki: 肌肉尺 athletic→big→huge→hyper）
    _mg = ""
    if build in (P.get("muscle_builds") or []) and rng.random() < P.get("muscle_grade_prob", 0.0):
        _g = _wpick(rng, P.get("muscle_grades") or {})
        if _g:
            body.append(_g)
            _mg = _g
    if build in (P.get("muscle_builds") or []) or build == "musclegut":
        for _k, _w in (P.get("muscle_detail_weights") or {}).items():
            if rng.random() < _w:
                body.append(_k)
    if build == "musclegut":          # wiki: musclegut = 肌肉 + 大肚，男性特有体型
        body.append(P.get("musclegut_belly") or "big_belly")
    _fat = build in (P.get("fat_builds") or [])
    if gender == "male":              # gynomorph/futa 有乳房，走乳房分支
        if _fat and rng.random() < P.get("moobs_prob", 0.0):
            body.append(_wpick(rng, P.get("moobs_weights") or {"moobs": 1.0}) or "moobs")
        elif rng.random() < P.get("pecs_prob", 0.0):
            _pw = _wpick(rng, P.get("pecs_weights") or {})
            if _pw:
                body.append(_pw)
    if build in ("muscular", "athletic") and rng.random() < P.get("abs_prob", 0.0):
        # ver0.57：已抽肌肉档（big/huge/gigantic/hyper_muscles）不与 soft_abs 并存
        _avw = dict(P.get("abs_variants") or {})
        if _mg:
            _avw.pop("soft_abs", None)
        _aw = _wpick(rng, _avw)
        if _aw:
            body.append(_aw)
    if _fat:
        for _k, _w in (P.get("fat_detail_weights") or {}).items():
            if rng.random() < _w:
                body.append(_k)
    if _fat and rng.random() < P.get("love_handles_prob", 0.0):
        body.append("love_handles")
    if (fem_present or build in ("slim", "skinny", "athletic")) and rng.random() < P.get("small_waist_prob", 0.0):
        body.append("small_waist")
    body = [w for w in body if w]
    # 身份词：用户要 himbo/bimbo/daddy/mommy，但它们在 e621 是无效词/消歧页，
    # 只能写视觉等价真词（himbo→barazoku、mommy→older_female…）；性别门不过就不出。
    ident = _wchoice(rng, P.get("identity_weights") or {})
    if ident and gender not in (P.get("identity_gender") or {}).get(ident, []):
        ident = ""                    # 门不过就连年龄都不换，避免男性挂 older_female
    if ident:
        for t in (P.get("identity_tags") or {}).get(ident, []):
            if t in ("daddy_kink", "mommy_kink"):
                # kink 词不归体型槽；POV（两个人）时才启用，见 POV 段。
                if t not in _ident_kink:
                    _ident_kink.append(t)
                continue
            if t not in body and t not in features:
                body.append(t)
    # 用户卡自带 body 时仍要过 fat/abs 互斥
    if body and any(b in BODY_FAT for b in body) and any(b in BODY_MUSC for b in body):
        body = [b for b in body if b in BODY_FAT][:1]
    # 体量档（批次二）：gigantic 为本地实测规则（词库 cat=3，属有意例外）；
    # overweight 已由 fat/plump 别名归一产出，这里不重复造词。
    sw = P.get("body_scale_weights") or {}
    if sw:
        rw, accw, pickw = rng.random(), 0.0, ""
        for k, w in sw.items():
            accw += w
            if rw < accw:
                pickw = k
                break
        if pickw:
            body = [b for b in body if b not in (P.get("body_scale_exclude") or [])]
            if not any(b in _ALL_BUILD for b in body):
                # slim/skinny 与 gigantic 同框会读成「巨型瘦子」；排掉后没有体质词就补肌肉
                body.insert(0, "muscular")
                _g2 = _wpick(rng, P.get("muscle_grades") or {})
                if _g2:
                    body.append(_g2)
            body.append(pickw)
    if sp != "human":
        # 非人角色体型/体态词去性别后缀（人类模式不动；年龄/动作标签保留）。
        # 放在形态映射之前，taur/feral 才能正常接成 muscular_taur / muscular_feral。
        body = _strip_build_gender(body)
    gaze = []
    if P.get("gaze_tags"):
        _gz_pool = dict(P["gaze_tags"])
        _gz = _wpick(rng, _gz_pool)
        if _gz:
            gaze = [_gz]
    else:
        gaze = top("视线", 1, P["gaze_min_docs"])
    if not gaze:
        gaze = ["looking at viewer"]
    if eye_roll_force:
        # ver0.57：eye_roll 并入视线池（同一次抽取）；must eye_roll 时锁定视线词
        gaze = ["eye_roll"]
    # mb06111：表情与性格从「视线」拆出各占一槽
    expr = []
    if rng.random() < P.get("expression_prob", 0.0):
        _e = _wpick(rng, P.get("expression_tags") or {}, "expression")
        if _e:
            expr = [_e]
    # 眼部抽取：eye_tags 不再只做面板门，按权重进「表情」槽
    if expr and rng.random() < P.get("eye_expression_prob", 0.0):
        _ew = _wpick(rng, P.get("eye_expression_weights") or {})
        if _ew and _ew not in expr:
            expr.append(_ew)
    # submissive、dominant、seductive、playful、shy、serious、confident
    # 都属动作词，统一走动作槽；不再有单独的「性格」槽。
    _trait_act = ""
    if rng.random() < P.get("action_trait_prob", 0.0):
        _trait_act = _wpick(rng, P.get("action_trait_tags") or {}, "action") or ""
    # 口部三分（+）：open 35% / closed 30% / licking lips 35%；
    # tongue out、blep 是可选捆绑，不是强制——open 不必然带 tongue out。
    # 主题 act 里若含视线词（如 街拍 looking at viewer / 森林 looking back），
    # 一律从动作槽剔除，只由「视线」槽输出，避免全局尾序被动作槽里的视线词打乱。
    _gz_words = set((P.get("gaze_tags") or {}).keys()) | {"looking at viewer"}
    acts = [a for a in th["act"] if a and a not in _gz_words]
    if _trait_act:
        acts.append(_trait_act)
    mw = P.get("mouth_weights") or {"open": 0.35, "closed": 0.30, "lips": 0.35}
    mv = P.get("mouth_variants") or {}
    r0, acc, mkey = rng.random(), 0.0, next(iter(mw))
    for k, w in mw.items():
        acc += w
        if r0 < acc:
            mkey = k
            break
    # 口型词归表情槽（在表情标签之后），
    # 全局顺序为 动作(smiling…) → 表情(smug, mouth closed) → 视线 → 景别 → 气液。
    for _mw in (mv.get(mkey) or []):
        if _mw and _mw not in expr:
            expr.append(_mw)
    opt = (P.get("mouth_extra") or {}).get(mkey) or {}
    if opt.get("tag") and rng.random() < opt.get("prob", 0.0):
        if opt["tag"] not in expr:
            expr.append(opt["tag"])
    # 单人 SFW 口部小动作：biting_lip/whistling/blowing_kiss/yawn/kissing
    if not nsfw and rng.random() < P.get("mouth_sfw_extra_prob", 0.0):
        _ms = _wpick(rng, P.get("mouth_sfw_extra_weights") or {})
        if _ms and _ms not in acts:
            acts.append(_ms)
    # ver0.57：eye_roll 并入视线池一起抽（不再是独立槽）；NSFW 可配 ahegao。
    if "eye_roll" in gaze and nsfw and rng.random() < P.get("eye_roll_ahegao_prob", 0.0):
        _ex = set((P.get("expression_tags") or {}).keys()) | {"mouth closed"}
        expr = [w for w in expr if w not in _ex]
        if "ahegao" not in expr:
            expr.append("ahegao")
    # ver0.57：情绪词互斥——smile 族与 serious 族只留一个（表情槽优先）
    _MOOD_POS = {"smiling", "smile", "smirk", "smug", "grin", "laugh", "happy", "wink"}
    _MOOD_STERN = {"serious", "frown", "scowl", "angry", "pouting"}
    _MOODS = _MOOD_POS | _MOOD_STERN
    _mk = next((w for w in expr if w in _MOODS), "") or next((w for w in acts if w in _MOODS), "")
    if _mk:
        acts = [a for a in acts if a not in _MOODS or a == _mk]
        expr = [e for e in expr if e not in _MOODS or e == _mk]
    # close up 里不配位移动作：看不见的走路会让模型把镜头拉远（第 2 轮统计 4.8%）
    shot = rng.choice(SHOT)
    if shot in P.get("close_shots", []):
        acts = [a for a in acts if a not in P.get("movement_actions", [])] or acts
    # ⑥动作：有 pose 就必须有一个「真动作」ing 词（compose/noise 规则同机审 C07）
    _compose = set(P.get("compose") or [])
    _noise = set(P.get("noise_suffix") or [])
    def _is_action(t):
        if t in _compose or not ing_pat.search(t):
            return False
        return not (set(t.split()) & _noise)
    def _ing_pick(pool):
        # ver0.58：ing 兜底动作按权重取；stretching 刻意降权（默认 1.0）
        _iw = P.get("ing_action_weights") or {}
        _w = {w: max(0.0, float(_iw.get(w, 1.0))) for w in pool}
        return _wpick(rng, _w, "action")

    def _ing_fallback_pool():
        # ver0.60 r5：补位池不再只从 ing_actions(6) 采样（那会把池限制成 2 个词），
        # 改为「139 里全部 ing 真动作 + solo 动作池（含 NSFW）里的 ing 词」，滤掉位移/构成/情绪词。
        _cands = list(ing_actions(999))
        _keys = ["action_solo_sfw", "action_solo_nsfw", "action_solo_masturbation",
                 "action_solo_present"] if nsfw else ["action_solo_sfw"]
        for _k in _keys:
            _cands.extend(x for x in (P.get(_k) or ()) if isinstance(x, str))
        _mv = set(P.get("movement_actions") or ())
        _tr = set(P.get("action_trait_tags") or {}) | {"smiling", "smile"}
        _out = []
        for _w in _cands:
            if _w in _mv or _w in _tr or not _is_action(_w):
                continue
            if _is_solo_multi_tag(_w):
                continue
            if _w not in _out:
                _out.append(_w)
        return _out

    if (set(acts) & _compose) and not any(_is_action(a) for a in acts):
        # I：静态姿势优先——补「真动作」ing 词时排除位移动作，
        # 不许出现 sitting + walking/dancing 这类并存。
        _ic = _ing_fallback_pool()
        if _ic:
            acts.append(_ing_pick(_ic) or rng.choice(_ic))
    if _static_move_conflict(acts, P):
        # I：冲突时保留静态姿态，要么静态要么位移。
        _mv = set(P.get("movement_actions") or ())
        acts = [a for a in acts if a not in _mv]
        if (set(acts) & _compose) and not any(_is_action(a) for a in acts):
            _fb = _ing_fallback_pool()
            if _fb:
                acts.append(_ing_pick(_fb) or rng.choice(_fb))
    # ver0.57：ing 补位可能再次带入情绪词（smiling 等）——再互斥一次
    _mk = next((w for w in expr if w in _MOODS), "") or next((w for w in acts if w in _MOODS), "")
    if _mk:
        acts = [a for a in acts if a not in _MOODS or a == _mk]
        expr = [e for e in expr if e not in _MOODS or e == _mk]
    cloth, cloth_mode = build_clothes(rng, gender, nsfw, sp,
                                      bdsm_banned=bool(theme_ban and "bdsm" in theme_ban),
                                      legless=_is_legless(sp, sp_row, ""))
    # 形态槽：anthro 85% / feral 5% / taur 10%；feral 不着衣
    # 安全基线：form_deny 里的形态从权重表里剔掉，taur/feral 不触发
    _fw = dict(P.get('form_weights') or
               {'anthro': 0.80, 'feral': 0.05, 'taur': 0.10, 'serpentine': 0.05})
    _serp_ok = _serpentine_allowed(sp)
    if not _serp_ok:
        # 非蛇/龙类物种不参与 serpentine 形态（强制的物种池已在上面收窄）。
        _fw = {k: v for k, v in _fw.items() if k != "serpentine"}
    if _realism_forced:
        # 写实画风只拦截 legless（serpentine 形态）；taur 不拦。
        _fw = {k: v for k, v in _fw.items() if k != "serpentine"}
    if form_deny:
        _fw = {k: v for k, v in _fw.items() if k not in set(form_deny)}
        if not _fw:
            _fw = {'anthro': 1.0}
    _fw0 = dict(_fw)
    if form_must:
        _fm = {k: v for k, v in _fw0.items() if k in set(form_must)}
        if _fm:
            _fw = _fm
            # feral 与 taur 互斥，强制一个就不许另一个再进权重表；serpentine 同理。
            _fmst = set(form_must)
            if "serpentine" in _fmst:
                _fw = {k: v for k, v in _fw.items() if k not in ("feral", "taur")}
            elif "feral" in _fmst:
                _fw = {k: v for k, v in _fw.items() if k not in ("taur", "serpentine")}
            elif "taur" in _fmst:
                _fw = {k: v for k, v in _fw.items() if k not in ("feral", "serpentine")}
        elif _fw0:
            # 强制形态与当前物种/deny 不兼容时，不越过物种白名单硬塞形态。
            _fw = dict(_fw0)
    if not FURRY_ENABLED:
        # 一键禁用 furry 时，形态层也不允许再出 taur/feral。
        _fw = {k: v for k, v in _fw.items() if k not in ("taur", "feral")}
        if not _fw:
            _fw = {"anthro": 1.0}
    form = _wchoice(rng, _fw)
    if sp == "naga" and form != "serpentine":
        # naga 不套 taur/feral，蛇身只走上半身；避免全身紧身衣画出双腿。
        form = "anthro"
    if form == "serpentine" and not _serp_ok:
        form = "anthro"
    if sp == "human":
        # 人类没有 feral/taur 形态；一键启用人类时统一按 anthro 处理。
        form = "anthro"
    if form == 'feral':
        # 槽不许空。feral 不着衣，但「全裸」要由 nude 词
        # 显式表达，否则服装槽空掉、下游无法区分「没写」与「全裸」。
        cloth, cloth_mode = ["nude"], 'nude'
        _fb, _ff = (P.get("feral_build_map") or {}), set(P.get("feral_forbid_body") or ())
        # 女性/双性体型的后缀也要落回 feral 体型（如 slim_feral），
        # 禁止 body 词（curvy_figure 等人类轮廓）已由 feral_forbid_body 拦截。
        _mapped = []
        for b in body:
            if not b or b in _ff:
                continue
            nb = _fb.get(b)
            if not nb:
                for _suf in ("_male", "_female", "_intersex"):
                    if b.endswith(_suf) and b[:-len(_suf)] in _fb:
                        nb = _fb[b[:-len(_suf)]]
                        break
            nb = nb or b
            if nb not in _mapped:
                _mapped.append(nb)
        if not any(w in set(_fb.values()) for w in _mapped):
            # 禁项可能把体质/轮廓全滤掉（broad_shoulders 等），
            # 兜底给一个 feral 体型，保证体型槽不空。
            _mapped.insert(0, (_fb.get("slim") or "slim_feral"))
        body = _mapped
        if shot == "upper body":
            shot = "full body"
        _hair_tags = (set(HAIR_COLORS) | set(HAIR_LEN_F) | set(HAIR_LEN_M)
                      | set(HAIR_STYLE) | set(P.get("human_hair_styles") or ())
                      | set(P.get("hair_style_short") or ())
                      | set(P.get("hair_style_medium") or ()))
        hair_eye = [w for w in hair_eye if w not in _hair_tags]
    elif form == 'taur':
        _tb = P.get("taur_build_map") or {}
        body = [_tb.get(b, b) for b in body]
        if shot not in ("full body", "cowboy shot"):
            shot = "full body"
    elif form == 'serpentine':
        # serpentine 是 legless 蛇形主题；禁掉下半身服装（语义同 naga）。
        # ver0.57：统一用 legless 精确词表（含全身套装/下装/腿部配件）。
        _ldrop = _legless_drop_words()
        _sc = [x for x in cloth if not _is_legless_bad_word(x, _ldrop)]
        if len(_sc) != len(cloth):
            _sc = [("partially_clothed" if x == "fully clothed" else x) for x in _sc]
        if cloth_mode != "nude" and not any(
                x in (P.get("clothes_top") or []) or x in (P.get("clothes_onepiece") or [])
                or x in (P.get("clothes_outer") or []) for x in _sc):
            _tops = [t for t in (P.get("clothes_top") or []) if t not in _sc]
            if _tops:
                _sc.insert(0, rng.choice(_tops))
        cloth = _sc
    # feral 没有能「拿/抓/摸」东西的人手，不写 effect_xx 手部动作。
    # 尾巴类效果词只给真有尾巴的物种（正面/POV 见下面机位过滤）。
    _tail_ok = _has_tail(sp, sp_row)
    _ev = "" if form == "feral" else _effect_word(
        rng, P, nsfw and cloth_mode != "clothed",
        has_breast=fem_present, has_vulva=fem_present,
        has_penis=(gender in ("male", "gynomorph", "futa")),
        has_tail=_tail_ok)
    if _ev and _ev not in acts:
        acts.append(_ev)
    _cam_force = _view_norm(cam_force) if cam_force else None
    _cam_bans = {_view_norm(x) for x in (cam_ban or ()) if str(x).strip()}
    _cam_pool = ({k: v for k, v in (P.get("camera") or {}).items()
                  if str(k).lower() not in _cam_bans}
                 if isinstance(P.get("camera"), dict) else {})
    cam = (_wpick(rng, _cam_pool) if _cam_pool else rng.choice(CAMERA))
    pov = False
    _pov_ok = bool(nsfw or not P.get("pov_requires_nsfw", True))
    if gender == "futa":
        cam = P["herm_camera"]      # herm 只在 rear view 机位成立
    else:
        _pov_roll = rng.random() if _pov_ok else 0.0
        if pov_force is True:
            _want_pov = _pov_ok
        elif pov_force is False:
            _want_pov = False
        else:
            _want_pov = bool(_pov_ok and _pov_roll < P.get("pov_prob", 0.0))
        # 2026-12-25：机位/视角合并单槽；明确指定视角词时不让自动 POV 吞掉
        if _cam_force and pov_force is not True and not pov_must:
            _want_pov = False
        if _want_pov:
            cam = P["pov_camera"]       # POV：观者是人类，跨种标签写 human on anthro；只在 NSFW 分支
            pov = True
    # C 档靠「布下证据」成立，rear_view 看不到正面/侧面轮廓 → 换机位（规则）
    if cloth_mode == "clothed" and cam == "rear_view":
        cam = rng.choice(["front_view", "from_side"])
    if _cam_force and not pov and gender != "futa":
        cam = _cam_force
    # POV 下的 looking_down/up 会被读成俯/仰机位——
    # 第一人称机位没有写 high-angle/low-angle 时，模型会拿它们自动补 from below，
    # 机位被「无效化」。竖直类视线词一律剔除，回落到平视。
    # POV 只保留看向别处/看向观者，否则 looking_at_another 等会写出第三者或回望。
    if pov:
        # POV 视线全放行；looking_through_legs_at_viewer 仅 legless 禁（腿词清扫已覆盖）。
        gaze = [g for g in gaze if g] or ["looking at viewer"]
        # ver0.57：POV 是第一人称性爱场景，不写位移动作（walking/running/jumping/dancing），
        # 主题「森林」自带的 walking 会与贯穿动作叠在一起（边走边插入）。
        # POV 禁词再加 standing（只在 POV 过滤，词池保留）。
        _mv_pov = set(P.get("movement_actions") or ()) | set(P.get("pov_ban_actions") or ())
        acts = [a for a in acts if a not in _mv_pov]
        if not acts:
            # POV 只禁动态 tag（位移动作），静态 tag 及其细支具体动作保留；
            # 动作为空时优先补静态姿势（compose），不从 waving/pointing/reaching 等池里乱抽。
            _pov_static = set(P.get("compose") or ())
            _pov_fb = [w for w in (P.get("action_solo_sfw") or ())
                       if w in _pov_static and w not in _mv_pov and w not in _gz_words]
            if not _pov_fb:
                _pov_fb = [w for w in (P.get("action_solo_sfw") or ())
                           if w not in _mv_pov and w not in _gz_words]
            if _pov_fb:
                acts.append(rng.choice(_pov_fb))
        # POV 禁 full body 景别（景别槽在 POV 后归位）。
        # POV 景别只留 close up / wide shot，各 30%，其余 40% 不写景别。
        _shot_ban = set(P.get("pov_ban_shots") or ())
        _psw = P.get("pov_shot_weights") or {}
        if _psw:
            _pr = rng.random(); _acc = 0.0; _pick = ""
            for _sw, _swp in _psw.items():
                _acc += _swp
                if _pr < _acc:
                    _pick = _sw; break
            shot = "" if _pick in _shot_ban else _pick
        elif shot in _shot_ban:
            _sok = [s for s in SHOT if s not in _shot_ban]
            if _sok:
                shot = rng.choice(_sok)
    # front view 不能与 looking back 族同框（放在 rear→front 改换之后）
    if cam in ("front_view", "from_side"):
        # ver0.57：from_side 与 front 一样不配回望族视线（像扭头）
        _bk = {"looking back", "looking_back_at_viewer", "glancing_back"}
        gaze = [g for g in gaze if g not in _bk] or ["looking at viewer"]
    # 视线词只进「视线」槽，不得留在「动作」槽（主题 act 也可能带视线）。
    # 否则动作槽里的 looking at viewer 会让全局尾序（表情→视线→景别→气液）错位。
    acts = [a for a in acts if a not in _gz_words]
    # 单人正面/POV 看不到背后尾巴；无尾物种同理。
    # 否则「holding_tail/hand_on_tail/touching_tail」会被模型读成胯下多长一根尾巴。
    _tail_ban = set(P.get("tail_action_banned_cams") or ("front_view", "first_person_view"))
    if (not _tail_ok) or cam in _tail_ban:
        acts = [a for a in acts if "tail" not in str(a).lower()]
    # 后视角允许 close up，但 upper body 看不到背面，仍换 cowboy/full body；butt 由 build_organs(rear=True) 保证
    if cam == "rear_view" and shot == "upper body":
        shot = rng.choice(["cowboy shot", "full body"])
    _legless = _is_legless(sp, sp_row, form)
    _cloaca = _is_cloaca(sp, grp)
    # hips → butt → thighs 是通用体型尺寸（SFW/NSFW 都抽，归「体型」槽，不是器官）。
    body = body + _body_lower_sizes(rng, form=form, legless=_legless,
                                    rear=(cam == "rear_view"),
                                    scale=("gigantic" if "gigantic" in body else ""))
    organs, fluids = (build_nsfw(rng, gender, grp, cloth_mode, rear=(cam == "rear_view"),
                                anus_ok=(cam == "rear_view" and not _cloaca),
                                scale=("gigantic" if "gigantic" in body else ""), form=form, sp=sp,
                                legless=_legless)
                      if nsfw else ([], []))
    # solo 额外主题：触手 / vore（这两类一直缺）
    # 门联动：主题门设「必须」→ theme_hint 强制该主题；
    # 设「禁止」→ theme_ban 从权重表剔掉该主题。
    ew = P.get("solo_extra_weights") or {}
    if theme_ban:
        ew = {k: v for k, v in ew.items() if k not in theme_ban}
    if not nsfw:
        # ver0.57：incest 是 NSFW 分支主题，SFW 下不抽、也不接受强制
        ew = {k: v for k, v in ew.items() if k != "incest"}
    if gender not in ("male", "female"):
        # LGBT 只考虑男男 / 女女；gynomorph / herm 不出 lgbt 主题
        ew = {k: v for k, v in ew.items() if k != "lgbt"}
    ekey = ""
    if ew:
        ekey = theme_hint if theme_hint in ew else ""
        if theme_hint == "goo":
            # goo 并入 tentacles，旧状态里的 goo 键仍按触手处理
            ekey = "tentacles"
        if not ekey:
            r1, acc1 = rng.random(), 0.0
            for k, w in ew.items():
                acc1 += w
                if r1 < acc1:
                    ekey = k
                    break
    if ekey == "vore":
        # vore 任何阶段都不触发 blood；blood 只在液体槽正常出现。
        fluids[:] = [w for w in fluids
                     if "blood" not in w and w not in ("bleeding",)]
    if ew:
        if sp == "human" and ekey == "tentacles":
            # 人类不吃触手主题的解剖附加；否则 human 会带 back_tentacles 之类。
            ekey = ""
        if ekey == "tentacles":
            # 2026-12-15 修：NSFW 走统一细节包（类型/动作/部位/缠绕/束缚），不再固定 goo_tentacles
            if nsfw:
                _has_p_pack = any("penis" in w for w in organs)
                _pack_breast = ("busty_feral" in organs) or (
                    form != "feral" and gender in P.get("female_present_genders", []))
                _pack_vulva = gender in (P.get("pov_vulva_genders") or ["female", "futa"])
                for _tx in _tentacle_nsfw_pack(rng, has_vulva=_pack_vulva,
                                               has_breast=_pack_breast,
                                               has_penis=_has_p_pack, cloaca=_cloaca,
                                               legless=_legless):
                    if _tx and _tx not in acts:
                        acts.append(_tx)
            else:
                # SFW 写具体解剖，不写动作；旧 goo 词保留
                acts += [x for x in (P.get("solo_goo_tags") or []) if x not in acts]
                if not _ip_skip:
                    _tf = _wpick(rng, P.get("tentacle_sfw_features") or {})
                    if _tf:
                        features.append(_tf)
                    if rng.random() < P.get("tentacle_color_prob", 0.0):
                        _tc = _wpick(rng, P.get("tentacle_colors") or {})
                        if _tc:
                            features.append(_tc)
        elif ekey == "vore" and nsfw:
            acts += list(P.get("solo_vore_tags") or [])
            if rng.random() < P.get("solo_vore_sub_prob", 0.85):
                pool = [t for t in (P.get("solo_vore_sub_tags") or [])
                        if t != "cock_vore" or "gigantic_penis" in organs]
                if pool:
                    _sub = rng.choice(pool)
                    acts.append(_sub)
                    _mark_after = False
                    if _sub == "cock_vore":
                        # R19.7：只保留完成态
                        _mark_after = True
                    elif _sub in ("oral_vore", "soft_vore"):
                        # R19.7：after_vore > imminent_oral_vore > imminent_vore + mouth_shot
                        _r = rng.random()
                        _p_after = P.get("solo_oral_after_prob", 0.60)
                        _p_i = P.get("solo_oral_imminent_prob", 0.25)
                        if _r < _p_after:
                            _mark_after = True
                        elif _r < _p_after + _p_i:
                            _t = P.get("vore_imminent_oral_tag", "imminent_oral_vore")
                            if _t not in acts:
                                acts.append(_t)
                        else:
                            _t1 = P.get("vore_imminent_tag", "imminent_vore")
                            _t2 = P.get("vore_mouth_shot_tag", "mouth_shot")
                            for _t in (_t1, _t2):
                                if _t and _t not in acts:
                                    acts.append(_t)
                    if _mark_after:
                        if P.get("vore_after_tag") and P["vore_after_tag"] not in acts:
                            acts.append(P["vore_after_tag"])
                        if _sub != "cock_vore" and P.get("vore_belly_tag"):
                            organs[:] = [w for w in organs if w not in
                                         ("belly", "big_belly", "huge_belly",
                                          "gigantic_belly", "hyper_belly")]
                            if P["vore_belly_tag"] not in organs:
                                organs.append(P["vore_belly_tag"])
                    if _sub == "cock_vore":
                        _tiers = ["small", "big", "huge", "gigantic", "hyper"]
                        _bi = next((i for i, w in enumerate(organs)
                                    if w == "balls"), None)
                        if _bi is not None:
                            _si = next((i for i in range(_bi + 1, len(organs))
                                        if organs[i].split("_")[0] in _tiers
                                        and organs[i].endswith("_balls")), None)
                            if _si is not None:
                                _t = organs[_si].split("_")[0]
                                _j = _tiers.index(_t)
                                if _t != "small" and _j < len(_tiers) - 1:
                                    _nxt = _tiers[_j + 1]
                                    # 全局只许一个 gigantic：阴茎已是 gigantic 时 balls 封顶 huge
                                    if (_nxt == "gigantic"
                                            and any(w.startswith("gigantic_")
                                                    for w in organs if w != organs[_si])):
                                        _nxt = "huge"
                                    organs[_si] = _nxt + "_balls"
                            else:
                                organs.insert(_bi + 1, "huge_balls")
                        else:
                            organs.append("balls")
                            organs.append("huge_balls")
        elif ekey == "bdsm":
            # BDSM 主题——配件以已记录的 collar 为主，加束缚/姿态词；
            # 只做少量扩充（wiki：sub 常见戴 collar；支配/臣服靠权力差成立，不堆梗）。
            if rng.random() < P.get("solo_bdsm_accessory_prob", 0.9):
                _acc = _wpick(rng, P.get("solo_bdsm_accessories") or {})
                # 颈部已有 choker/项链就不再叠 collar（e621 上双颈饰语义重复）
                _neck = (P.get("cloth_accessory_subcats") or {}).get("neck") or []
                if _acc in _neck and any(w in cloth for w in _neck if w != _acc):
                    _acc = None
                if _acc and _acc not in cloth:
                    cloth.append(_acc)
            _bt = ("bdsm" if theme_hint == "bdsm"
                   else _wpick(rng, P.get("solo_bdsm_tags") or {}))
            if _bt and _bt not in acts:
                acts.append(_bt)
            if rng.random() < P.get("solo_bdsm_posture_prob", 0.5):
                _bp = _wpick(rng, P.get("solo_bdsm_posture_tags") or {})
                if _bp and _bp not in acts:
                    acts.append(_bp)
        elif ekey == "incest":
            # incest (lore) 主战场在双人；单人没有对象，只写身份/幻想词，
            # 不写 mother_and_son 这类血缘配对（solo 下语义自相矛盾）。
            # ver0.57：incest 主题整体属于 NSFW 分支，SFW 不出（含主题强制）。
            if nsfw:
                _fem_present = gender in (P.get("female_present_genders") or [])
                _ik = "mommy_kink" if _fem_present else "daddy_kink"
                # kink 词 POV 时进 POV 段；非 POV 单人仅 incest 主题保留（限制单人可用性）。
                if _ik not in _incest_kink:
                    _incest_kink.append(_ik)
                if rng.random() < P.get("solo_incest_fantasy_prob", 0.35):
                    _if = P.get("solo_incest_fantasy_tag") or "incestuous_fantasy"
                    if _if not in acts:
                        acts.append(_if)
                if theme_hint == "incest" and "incest" not in acts:
                    acts.append("incest")
        elif ekey == "lgbt":
            # 单人只留 male {barazoku,femboy} / female {lesbian} 细支；
            # 骄傲旗词全部剔除；主题设「必须」时补 homosexual（不再输出 lgbt）。
            # ver0.57：这些词并入「性别」槽（性别词之后）；
            # femboy × himbo 互斥（himbo 时不出 femboy）。
            # LGBT 只考虑男男 / 女女；gynomorph / herm 不进 LGBT。
            if not _ip_skip and gender in ("male", "female"):
                _lg = P.get("lgbt_solo_tags") or {}
                _lpool = _lg.get(gender) or _lg.get("default") or {}
                if ident == "himbo":
                    _lpool = {k: v for k, v in _lpool.items() if k != "femboy"}
                _lt = _wpick(rng, _lpool)
                if _lt and _lt not in _gender_extra:
                    _gender_extra.append(_lt)
                if theme_hint == "lgbt" and "homosexual" not in _gender_extra:
                    _gender_extra.append("homosexual")
    # ver0.60 r6：单人 NSFW 动作接线——开 NSFW 时高概率从
    # 「单人·自慰 / 展示 / 玩具」三池抽一个替掉主题那几句简单动作。
    # 之前三池只出现在 gate / 兜底里，主抽从未调用，所以 NSFW 开与不开动作槽没差别。
    if nsfw and not pov and rng.random() < P.get("solo_nsfw_action_prob", 0.0):
        _na = _solo_nsfw_act_pick(rng, P, gender, fem_present, _cloaca, _legless, _tail_ok)
        if _na == "oral_masturbation":
            # ver0.60 r10：oral_masturbation 太泛——按解剖写成具体动作（e621：autofellatio→autocunnilingus→autocloacalingus）
            if gender in ("male", "gynomorph", "futa"):
                _na = "autofellatio"
            elif _cloaca:
                _na = "autocloacalingus"
            else:
                _na = "autocunnilingus"
        if _na:
            _th_acts = {str(w).strip().lower() for w in (th.get("act") or ()) if str(w).strip()}
            acts = [a for a in acts if str(a).strip().lower() not in _th_acts]
            if _na not in acts:
                acts.insert(0, _na)
        # ver0.60 r10：oral 自慰动作不该挂腿/大腿 effect 词（holding_leg 会把构图拉成 fingering_self）
        if any(str(a).lower() in ("autofellatio", "autocunnilingus", "autocloacalingus", "oral_masturbation") for a in acts):
            acts = [a for a in acts if str(a).strip().lower() not in (
                "holding_leg", "holding_thigh", "hand_on_thigh", "holding_ankle",
                "holding_own_leg", "touching_leg")]
    # tentacle/goo 的 NSFW 必须绑身体液体槽（不强制湿衣）
    if nsfw and ekey in ("tentacles", "goo") and not fluids:
        fluids = _fluid_pool(rng, gender=gender, site="solo")
    # ---- ④ 贯穿桥接：触手/goo 这类贯穿主题才有深度两档 ----
    if nsfw and not _has_depth(acts) and any(a in (P.get("solo_penetration_acts") or []) for a in acts):
        if rng.random() < P.get("solo_depth_prob", 0.0):
            acts.append(_depth(rng))
    # abdominal_bulge 也属于贯穿本身：深贯穿 + 大件/触手
    if (nsfw and P.get("vore_belly_tag") not in organs and "deep_penetration" in acts
            and (ekey == "tentacles"
                 or any(o in organs for o in (P.get("penetration_bulge_organs") or [])))):
        if rng.random() < P.get("penetration_bulge_prob", 0.15):
            organs.append(P["vore_belly_tag"])
    # ---- POV 段（定稿顺序）----
    # 前置串：物种配对 → 性别×性别 → 性别大小 → 年龄差异；之后才是 POV 视角词
    # （first_person_view、观者性别、角色、pov_hands、主从）；kink 附在 POV 段尾。
    # 部位/深度词归动作槽末尾（动作/体位词之后）。
    pov_front, pov_view = [], []
    pov_head = []
    pov_cam_extra = []
    pick1 = ""
    if pov:
        _pm = set(pov_must or ())
        _pf = set(pov_forbid or ())
        # solo POV 抽到 lgbt 主题的 lesbian（female）时，
        # 观者强制 female_pov + 受方位（主体=贯穿方）；与显式 POV 必须/禁止冲突时
        # 保留 POV 约束并撤掉 lesbian 身份词。
        _pov_lesbian = (ekey == "lgbt" and gender == "female" and not _ip_skip)
        if _pov_lesbian:
            if ((_pm & {"male_pov", "penetrating_pov"})
                    or (_pf & {"female_pov", "receiving_pov"})):
                _gender_extra = [w for w in _gender_extra if w not in ("lesbian", "homosexual")]
                _pov_lesbian = False
            else:
                _pm |= {"female_pov", "receiving_pov"}
                _pf |= {"male_pov", "penetrating_pov"}
        # POV 细支约束（树上的 POV 子分支）；无约束时保持原分布。
        role, _vg = _pov_role_viewer(rng, P, gender, form, _pm, _pf, legless=_legless)
        if role is None:
            # 约束互相矛盾时宁可不出 POV，也不输出冲突标签
            pov = False
            pov_front, pov_view = [], []
            if cam == P.get("pov_camera"):
                _cam_pool2 = ({k: v for k, v in (P.get("camera") or {}).items()
                               if str(k).lower() not in _cam_bans}
                              if isinstance(P.get("camera"), dict) else {})
                cam = (_wpick(rng, _cam_pool2) if _cam_pool2
                       else rng.choice(CAMERA)) or "front_view"
                if _cam_force and gender != "futa":
                    cam = _cam_force
        else:
            # 配对方向跟着角色走（ver0.54 P0-B）：receiving = 主体进入观者，主体在语境上是
            # 主动方，配对写 anthro_penetrating_human；penetrating 才是 human_on_anthro。
            # legless（serpentine / naga 等蛇形）不写 human_on_anthro /
            # anthro_penetrating_human 这类配对定性——SDXL 会据此补出双腿，导致 legless 失效。
            if not _legless:
                _pair_by_role = ((P.get("pov_pair_by_role_feral") if form == "feral" else None)
                                 or P.get("pov_pair_by_role") or {})
                _sp_pair = (_pair_by_role.get(role)
                            or P.get("pov_pair_default", "human_on_anthro"))
                if _sp_pair:
                    pov_front.append(_sp_pair)
            pov_view.append(_vg)
            pov_view.append(role)
            # 年龄_pov：主体多为 mature，POV 反而多为 young（观者年轻）；older_pov 少用
            _age_must = [k for k in POV_AGE_TAGS if k in _pm and k not in _pf]
            if _age_must:
                pick1 = _age_must[0]
            else:
                aw = P.get("pov_age_weight") or {}
                pick1 = ""
                if aw:
                    _aw = {k: w for k, w in aw.items() if k not in _pf}
                    _tot = sum(w for w in _aw.values() if w > 0)
                    if _tot > 0:
                        r1, acc1 = rng.random() * _tot, 0.0
                        for k, w in _aw.items():
                            if w <= 0:
                                continue
                            acc1 += w
                            if r1 < acc1:
                                pick1 = k
                                break
            if "pov_hands" in _pm and "pov_hands" not in _pf:
                pov_view.append("pov_hands")
            elif "pov_hands" not in _pf and rng.random() < P.get("pov_hands_prob", 0.0):
                pov_view.append("pov_hands")
            _dom_pat, _sub_pat = "dominant_pov", "submissive_pov"
            _dom_req = _dom_pat in _pm and _dom_pat not in _pf
            _sub_req = _sub_pat in _pm and _sub_pat not in _pf
            if _dom_req and not _sub_req:
                pov_view.append(_dom_pat)
            elif _sub_req and not _dom_req:
                pov_view.append(_sub_pat)
            elif _dom_req and _sub_req:
                pov_view.append(_dom_pat)
            elif (_pm | _pf) & {_dom_pat, _sub_pat}:
                _dp = P.get("pov_dom_prob", 0.0) if _dom_pat not in _pf else 0.0
                _sp = P.get("pov_sub_prob", 0.0) if _sub_pat not in _pf else 0.0
                r = rng.random()
                if r < _dp:
                    pov_view.append(_dom_pat)
                elif r < _dp + _sp:
                    pov_view.append(_sub_pat)
            else:
                r = rng.random()
                if r < P.get("pov_dom_prob", 0.0):
                    pov_view.append(_dom_pat)
                elif r < P.get("pov_dom_prob", 0.0) + P.get("pov_sub_prob", 0.0):
                    pov_view.append(_sub_pat)
            # POV 的第一人称机位与 side/front/rear view、from_* 互斥，
            # 旧逻辑再抽一个 pov_views 拼进机位，会出「first_person_view,side view」这种自相矛盾画面。
            # POV 下机位只保留 first_person_view（由 cam 提供），不再追加视角词。
            # penis worship 只在 receiving POV（观者被进入）时成立
            if role == "receiving_pov" and P.get("pov_extra_acts") and rng.random() < P.get("pov_extra_act_prob", 0.0):
                acts = [P["pov_extra_acts"][0]] + acts
            # ④ POV 贯穿：深度写进动作槽（POV 段不塞器官/深度，见 顺序）
            # POV 动作顺序改为 配对 → 部位 → 深度，再排其余动作。
            _pov_depth_tag = ""
            if (nsfw and not _has_depth(acts)
                    and rng.random() < P.get("pov_depth_prob", 0.0)):
                _pov_depth_tag = _depth(rng)
            # 深度不能孤零零出现（POV 只给 deep_penetration、不给部位，
            # 结果「两人都穿好衣服，没事发生」）。受体侧补 *_penetration：
            # 主体下半身还穿着时阴道被挡，只能选肛；观者侧按观者性别（观者不在画面）。
            _pov_site_tag, _pov_pair_word = "", ""
            _pov_oral_sub = ""
            _pov_oral_seq = []
            _pov_av_seq = []
            _pov_nonoral_pen = False
            # ver0.57：POV 一律要有贯穿部位（oral/anal/vaginal 三选一；cloaca 角色 cloacal）；
            # taur POV 不豁免；不再依赖深度抽签（深度仍按 pov_depth_prob 抽）。
            if (nsfw
                    and not any(a in _POV_SITE_SKIP for a in acts)):
                _site = _pov_penetration_site(rng, P, role, gender, _vg, cloth_mode, cloaca=_cloaca)
                _ptag = _pov_pair_tag(role, gender, _vg)
                _pov_nonoral_pen = (str(_site) != "oral_penetration")
                if _pov_lesbian:
                    # 女/女 POV 的贯穿方（主体）补 strapon 道具前置，
                    # 部位词改用 strapon_in_*（与 duo 女/女同源）。
                    _st_sites = P.get("duo_strapon_site_tags") or {
                        "vaginal": "strapon_in_vagina", "anal": "strapon_in_ass",
                        "cloaca": "strapon_in_cloaca"}
                    if str(_site) == "oral_penetration":
                        _st_key = ""
                    else:
                        _st_key = ("vaginal" if str(_site).startswith("vaginal")
                                   else ("cloaca" if "cloac" in str(_site) else "anal"))
                        _site = _st_sites.get(_st_key, _site)
                    for _st in (P.get("duo_strapon_tags") or ["strapon", "strapon_harness"]):
                        if _st and _st not in cloth:
                            cloth.append(_st)
                # 配对标签跟着部位词一起进 —— 只写部位不写配对，模型就按默认 herm 补全。
                _pov_site_tag, _pov_pair_word = _site, _ptag
                if str(_pov_site_tag) == "oral_penetration":
                    # ver0.57：oral 总分支三阶段：
                    # prodding → oral + oral 相关词（不贯穿，无 oral_penetration / 深度）
                    # shallow  → oral + oral_penetration + fellatio 类细支 + shallow_penetration
                    # deep     → oral + oral_penetration + fellatio + deep_throat + deep_penetration
                    # oral 总分支词必须先于 oral_penetration；禁 gagged/gagging/breastfeeding/vomiting。
                    _um = P.get("pov_oral_umbrella_tag") or "oral"
                    if _has_depth(acts):
                        _ostage = "deep" if "deep_penetration" in acts else "shallow"
                    else:
                        _ostage = _wpick(rng, P.get("pov_oral_stage_weights") or {}) or "prodding"
                    _pov_depth_tag = ""
                    if _pov_lesbian:
                        # 用户 item 10 femalepov：女/女 strapon POV 的口交动作不得用
                        # fellatio / deep_throat / irrumatio 等「阴茎专属」词；改用 strapon_fellatio。
                        _st_oral_tag = P.get("pov_strapon_oral_tag") or "strapon_fellatio"
                        if _ostage == "prodding":
                            _pov_oral_seq = [_um, _st_oral_tag]
                        elif _ostage == "shallow":
                            _pov_oral_seq = [_um, "oral_penetration", _st_oral_tag, "shallow_penetration"]
                        else:
                            _pov_oral_seq = [_um, "oral_penetration", _st_oral_tag]
                            if not _has_depth(acts):
                                _pov_oral_seq.append("deep_penetration")
                    elif _ostage == "prodding":
                        _ps = _wpick(rng, P.get("pov_oral_prodding_weights") or {}) or "penis_lick"
                        _pov_oral_seq = [_um, _ps]
                    elif _ostage == "shallow":
                        _ss = _wpick(rng, P.get("pov_oral_shallow_weights") or {}) or "fellatio"
                        _pov_oral_seq = [_um, "oral_penetration", _ss]
                        if not _has_depth(acts):
                            _pov_oral_seq.append("shallow_penetration")
                    else:
                        _pov_oral_seq = ([_um, "oral_penetration"]
                                         + list(P.get("pov_oral_deep_tags") or ["fellatio", "deep_throat"]))
                        if not _has_depth(acts):
                            _pov_oral_seq.append("deep_penetration")
                    _pov_site_tag = ""
                elif str(_pov_site_tag) in ("anal_penetration", "strapon_in_ass",
                                            "vaginal_penetration", "strapon_in_vagina"):
                    # ver0.57：anal / vaginal 三阶段：
                    # prodding → 总分支 + *_prodding（不写部位贯穿词/深度）
                    # shallow  → 总分支 + 部位词 + shallow_penetration
                    # deep     → 总分支 + 部位词 + deep_penetration
                    # （vaginal 可带 cervical_contact / cervical_penetration；
                    # 前文已出 knot 时才可带 *_knotting；tugging/gaping 属通用状态挂 shallow/deep）
                    _av = ("anal" if str(_pov_site_tag) in ("anal_penetration", "strapon_in_ass")
                           else "vaginal")
                    _pov_depth_tag = ""
                    if _has_depth(acts):
                        _avstage = "deep" if "deep_penetration" in acts else "shallow"
                    else:
                        _avstage = (_wpick(rng, P.get("pov_%s_stage_weights" % _av) or {})
                                    or "prodding")
                    if _avstage == "prodding":
                        _pov_av_seq = [_av, P.get("pov_%s_prodding_tag" % _av) or (_av + "_prodding")]
                    else:
                        _pov_av_seq = [_av, str(_pov_site_tag)]
                        if _avstage == "shallow":
                            _pov_av_seq.append("shallow_penetration")
                        else:
                            _pov_av_seq.append("deep_penetration")
                            if _av == "vaginal":
                                _cv = _wpick(rng, P.get("pov_vaginal_cervical_weights") or {})
                                if _cv:
                                    _pov_av_seq.append(_cv)
                            if ("knot" in set(organs) | set(body) | set(features) | set(acts)
                                    and rng.random() < P.get("pov_knotting_prob", 0.35)):
                                _pov_av_seq.append(P.get("pov_%s_knotting_tag" % _av)
                                                  or (_av + "_knotting"))
                        _ax = _wpick(rng, P.get("pov_%s_state_extra_weights" % _av) or {})
                        if _ax:
                            _pov_av_seq.append(_ax)
                    _pov_site_tag = ""
            if _pov_pair_word:
                pov_front.append(_pov_pair_word)
            if pick1:
                _size_g = (P.get("duo_size_words") or {}).get(gender, gender)
                if pick1 == "young_pov":
                    pov_front.append("larger_" + str(_size_g))
                elif pick1 == "older_pov":
                    pov_front.append("smaller_" + str(_size_g))
                pov_front.append(pick1)
            if _pov_oral_seq or _pov_av_seq:
                # 部位/深度词归动作槽末尾（动作/体位词之后），不再放最前。
                acts = acts + [w for w in (_pov_oral_seq + _pov_av_seq) if w]
            elif _pov_site_tag or _pov_depth_tag:
                acts = acts + [w for w in (_pov_site_tag, _pov_oral_sub, _pov_depth_tag) if w]
    if not pov:
        # 单人非 POV 仅主题 incest 保留 kink；身份 kink 不落 non-POV。
        for _kt in _incest_kink:
            if _kt and _kt not in acts:
                acts.append(_kt)
    if pov:
        _pov_kinks = []
        for _kt in _ident_kink + _incest_kink:
            if _kt and _kt not in _pov_kinks:
                _pov_kinks.append(_kt)
        # cam=first_person_view 属 POV 视角词：放在前置串之后、观者/角色词之前。
        pov_head = list(pov_front) + ([cam] if cam else []) + list(pov_view) + _pov_kinks
    if pov and form == "taur" and _pov_nonoral_pen and nsfw:
        # taur 身型在正面且无低角度时会被画布画成双足 anthro。
        # POV 的非 oral 贯穿只允许：rear_view + from_behind_position，或 front_view + low-angle_view。
        _tp_rear_ok = ("rear_view" not in _cam_bans)
        _tp_front_ok = ("front_view" not in _cam_bans and "low-angle_view" not in _cam_bans)
        if _tp_rear_ok or _tp_front_ok:
            # ver0.62：rear_view 不得与前器官词同框（regress.view_conflict）——
            # 有 vulva/clitoris/camel_toe 时优先走正面机位；若正面被禁只能走后视角，则清掉前器官词。
            _tp_vulva = any(("vulva" in str(o).lower()) or ("clitoris" in str(o).lower())
                            or ("camel_toe" in str(o).lower()) for o in organs)
            if _tp_rear_ok and _tp_front_ok:
                _tp_front = rng.random() < P.get("taur_pov_front_prob", 0.5)
            else:
                _tp_front = bool(_tp_front_ok)
            if _tp_vulva and _tp_front_ok:
                _tp_front = True
            if _tp_front:
                pov_cam_extra = list(P.get("taur_pov_front_views") or ["front_view", "low-angle_view"])
            else:
                pov_cam_extra = list(P.get("taur_pov_rear_views") or ["rear_view"])
                organs = [o for o in organs if not (("vulva" in str(o).lower())
                          or ("clitoris" in str(o).lower()) or ("camel_toe" in str(o).lower()))]
                _tp = P.get("taur_pov_rear_position") or "from_behind_position"
                if _tp and _tp not in acts:
                    acts.append(_tp)
        # ver0.62：POV taur 正面机位（front_view/from_side）与回望族视线互斥——
        # 机位 3144 处冲突清理发生在 pov_cam_extra 选定之前，这里补一次。
        if pov_cam_extra and set(pov_cam_extra) & {"front_view", "from_side"}:
            _bk_p = {"looking back", "looking_back_at_viewer", "glancing_back"}
            gaze = [g for g in gaze if g not in _bk_p] or ["looking at viewer"]
    # legless 的 POV 配对兜底清理（包括约束里带进来的配对词）。
    if _legless and pov_head:
        pov_head = [t for t in pov_head if t not in POV_PAIR_TAGS]
    # ver0.57：取消旧 「taur 正面 POV 不写贯穿部位」——
    # POV 一律保留贯穿部位（taur 也一样）。
    # cloaca 角色没有独立肛门，anus/anal 相关标签在主题/POV 全部追加后统一改写/剔除。
    if _cloaca:
        acts = [w for w in (_to_cloaca_tag(a) for a in acts) if w]
        organs = [w for w in (_to_cloaca_tag(o) for o in organs) if w]
        fluids = [w for w in (_to_cloaca_tag(f) for f in fluids) if w]
    acts = _hot_filter_tags(acts, "action")
    # serpentine/legless 不写腿部动作（standing/kneeling/…），
    # 否则 SDXL 会按动作词补出两条腿，出现「蛇尾 + 双脚」的解剖错误。
    if _legless:
        acts = _strip_legless_acts(rng, acts, pov=pov, fluids=fluids)
    if pov:
        # POV 下 coiling 类动作不能用（会变成 lamia），非 legless 来源也一并拦。
        acts = [a for a in acts if ("coil" not in str(a).lower())
                and str(a).lower() != "tail_wrap"]
    # feral 动作清理放在主题/POV/legless 全部追加之后，兜住所有来源。
    if form == "feral":
        acts = _feral_actions_fix(rng, P, acts)
    # ver0.57：feral 动作兜底（smiling 等）也可能带入情绪词——再互斥一次
    _mk = next((w for w in expr if w in _MOODS), "") or next((w for w in acts if w in _MOODS), "")
    if _mk:
        acts = [a for a in acts if a not in _MOODS or a == _mk]
        expr = [e for e in expr if e not in _MOODS or e == _mk]
    # ver0.61 批4：solo 最终动作清扫（主题/兜底/约束修补来源都收口，多人类标签不进单人图）
    acts = [a for a in acts if not _is_solo_multi_tag(a)]
    if form == "feral" and not acts:
        # 回归兜底：feral 主题动作被 feral_forbid 清空、或兜底 smiling 被情绪互斥删掉时，补一个非情绪 ing 动作
        _fpool = [w for w in (P.get("feral_ing_fallback_actions") or ["smiling", "stretching"])
                  if w not in _MOODS]
        if _fpool:
            _iwf = P.get("ing_action_weights") or {}
            _wf = {w: max(0.0, float(_iwf.get(w, 1.0))) for w in _fpool}
            acts.append(_wpick(rng, _wf) or rng.choice(_fpool))
    # R19.5：动作与解剖一致（无阴茎不写 holding_own_penis）
    _has_p = any("penis" in w for w in organs)
    if not _has_p and "holding_own_penis" in acts:
        acts = [("hand_on_crotch" if a == "holding_own_penis" else a) for a in acts]
    # POV 动作槽末统一重排——其余动作 → 部位词 → 深度词。
    # 放在 legless 兜底动作 / 主题追加之后，避免 fallback 又排到部位/深度后面。
    if pov:
        _site_tags = {"oral_penetration", "anal_penetration", "vaginal_penetration", "cloacal_penetration",
                      "strapon_in_ass", "strapon_in_vagina", "strapon_in_cloaca"}
        _depth_tags = {"deep_penetration", "shallow_penetration"}
        _um_tags = {"oral", "anal", "vaginal"}
        _pov_extra_tags = {"cervical_contact", "cervical_penetration",
                           "anal_tugging", "gaping_anus", "vaginal_tugging", "gaping_vagina",
                           "anal_knotting", "vaginal_knotting"}
        if any(a in _site_tags or a in _depth_tags for a in acts):
            _other = [a for a in acts if a not in _site_tags and a not in _depth_tags
                      and a not in _um_tags and a not in _pov_extra_tags]
            _umbs = [a for a in acts if a in _um_tags]
            _sites = [a for a in acts if a in _site_tags]
            _depths = [a for a in acts if a in _depth_tags]
            _extras = [a for a in acts if a in _pov_extra_tags]
            _seen = set()
            _newacts = []
            for a in _other + _extras + _umbs + _sites + _depths:
                if a not in _seen:
                    _seen.add(a)
                    _newacts.append(a)
            acts = _newacts

    # 器官 / 气液各归各槽（以前塞进「状态」，knot/vagina 才会排到 glistening 后面）
    if nsfw and not organs:
        if gender in ("male", "gynomorph", "futa"):
            organs = ["penis"]
        elif _genitalia_sub(grp).get("vulva") == "cloaca" or _cloaca_species(sp):
            # 兜底也不能写 vulva——鳞类只写 cloaca 变体。
            organs = [_cloaca_vulva_word(rng)]
        else:
            organs = ["vulva"]
    # 后视角：背面必须能看见 butt（器官抽取没中时也要补，且排在生殖器前）
    if cam == "rear_view" and nsfw and not _legless and "butt" not in organs:
        gi = next((i for i, w in enumerate(organs)
                   if ("penis" in w or w == "balls" or "vulva" in w or "anus" in w)), len(organs))
        organs.insert(gi, "butt")
    # 状态：glistening 是哨兵词，按部位具体化；其余照常单抽
    state = []
    if rng.random() < P["state_prob"]:
        pool_state = _state_pool(by, nsfw, acts, cloaca=_cloaca)
        pool_state = list(pool_state) + _after_pool(by, nsfw, acts, cloaca=_cloaca)
        if HOT_ENABLED and pool_state:
            # 61B HOT：after_* 属动作树「行为之后」分支——低热不进、合格按热度加权；
            # 普通状态词（blush/sweat…）不属于五树，保持等权不动。
            _atags = ((_hot_data().get("trees") or {}).get("action") or {}).get("tags") or {}
            _hp, _hw = [], []
            for _ps in pool_state:
                if _ps in _atags:
                    _ww = _hot_weight("action", _ps)
                    if _ww is None:
                        continue
                    _hp.append(_ps)
                    _hw.append(_ww)
                else:
                    _hp.append(_ps)
                    _hw.append(1.0)
            pick = rng.choices(_hp, weights=_hw)[0] if _hp else rng.choice(pool_state)
        else:
            pick = rng.choice(pool_state) if pool_state else None
        if pick == "glistening":
            pick = _glisten_word(rng, gender, organs, body, features, form=form)
        if pick and str(pick).startswith("after_"):
            # ver0.60 r10：after_* 是行为之后的状态——抽中后进「动作」槽末尾，状态槽不再放
            # 若动作槽尾部已有 POV/触手的贯穿部位→深度（必须留在最末），插在它们之前
            if pick not in acts:
                _tailq = {"oral_penetration", "anal_penetration", "vaginal_penetration",
                          "cloacal_penetration", "strapon_in_vagina", "strapon_in_ass",
                          "strapon_in_cloaca", "tentacle_in_vagina", "tentacle_in_anus",
                          "goo_penetration", "tentacle_penetration", "oral",
                          "shallow_penetration", "deep_penetration"}
                _qix = next((_i for _i, _a in enumerate(acts) if str(_a) in _tailq), None)
                if _qix is None:
                    acts.append(pick)
                else:
                    acts.insert(_qix, pick)
            pick = None
        state = [pick] if pick else []
    if _cloaca and state:
        state = [w for w in (_to_cloaca_tag(s) for s in state) if w]
    state = _hot_filter_tags(state, "action")
    # 总体液体通名：只进气液，绝不进媒介
    if nsfw and cloth_mode != "clothed" and rng.random() < P.get("fluid_umbrella_prob", 0.0):
        _kept_slither = "slithering" in fluids
        _base_flu = [w for w in fluids if w != "slithering"]
        fluids = [_fluid_umbrella(rng, _base_flu[0] if _base_flu else "")]
        if _kept_slither:
            fluids.append("slithering")
    fluids = _excessive(rng, fluids)

    # 前景：50% 抽 depth of field；抽中后再 50% 附加 wide dynamic range
    optics = []
    if rng.random() < 0.5:
        optics.append("depth of field")
        if rng.random() < 0.5:
            optics.append("wide dynamic range")
    scene = [w for w in list(th["scene"]) if w not in _BAN_SCENE]
    scene_fg = None
    scene_dlc = False
    scene_indoor = None
    if rng.random() < P.get("scene_dlc_prob", 0.50):
        _sc, _fg, _ind = _build_scene(rng)
        if _sc:
            scene, scene_fg, scene_dlc, scene_indoor = _sc, _fg, True, _ind
    if scene_indoor is None:
        scene_indoor = _scene_is_indoor(scene)
    lp = _light_pos(rng, th, scene_indoor)
    light, light_from_pool = list(th["light"]), False
    if rng.random() < P.get("light_prob", 0.75):
        _l = _build_light(rng, exclude={lp}, indoor=scene_indoor)
        if _l:
            light, light_from_pool = _l, True
    light = _fix_light(light, scene_indoor)
    if scene_fg is not None:
        _loc = set((P.get("light_occluders") or {}).keys())
        light = [w for w in light if (w not in _loc) or (w in scene_fg)]
    light = _filter_indoor(light, scene_indoor)
    media = list(th.get("media") or [])
    if rng.random() < P.get("media_reroll_prob", 0.30):
        media = _build_media(rng)
    media = _season_filter(scene, media)
    media = media + _build_particle_fx(rng)
    # ver0.57：室内且场景/媒介无水源时不出 wet 状态
    _w_indoor = (scene_indoor is True) or (_scene_is_indoor(scene) is True)
    if state == ["wet"] and _w_indoor:
        _wjoin = " ".join(list(scene) + list(scene_fg or []) + list(media)).lower()
        _wsrc = any(k in _wjoin for k in (
            "rain", "water", "wet", "shower", "bath", "pool", "river", "lake", "ocean",
            "sea", "beach", "steam", "puddle", "spring", "tap"))
        if not _wsrc:
            _pst = [v for v in _state_pool(by, nsfw, acts, cloaca=_cloaca) if v != "wet"]
            _pk = rng.choice(_pst) if _pst else None
            if _pk == "glistening":
                _pk = _glisten_word(rng, gender, organs, body, features, form=form)
            state = [_pk] if _pk else []
    scene, light = _fix_daynight(rng, scene, light)
    # R19.5：雨/雪/雾/阴天不得同时写直射阳光
    _wet = set(P.get("wet_weather_tags") or [])
    _lp_key = _light_key(lp)
    if _wet & (set(scene) | set(media)):
        light = [("overcast" if w in ("sunlight", "daylight") else w) for w in light]
        light = [w for w in light if w not in ("god rays",)]
        if "overcast" in light:
            light = [w for w in light if w != "backlighting"]
        _can_soft = ("overcast" in scene) and _lp_key != "soft light"
        if not light:
            light = ["soft_light" if _can_soft else "overcast"]
        else:
            light = [("soft_light" if (w == "overcast" and _can_soft) else w)
                     for w in light]
    # 光槽与光位不得同义重复（rim_light / rim light 等归一化后比对）
    _seen_light = {_lp_key}
    _light_dedup = []
    for w in light:
        _wk = _light_key(w)
        if _wk not in _seen_light:
            _light_dedup.append(w)
            _seen_light.add(_wk)
    light = _light_dedup
    if not light:
        if _wet & (set(scene) | set(media)):
            light = ["overcast"]
        elif scene_indoor is True:
            light = ["window light" if _lp_key != "window light" else "soft_light"]
        else:
            light = ["sunlight"]

    # 前景遮挡物（curtains 等）是内容词，必须排在景深/动态范围这类光学效果词之前，
    # 不允许出现 `depth of field,curtains` 这种遮挡物落在景深后面的错位。
    fg_occl_words, fg_occl = [], False
    if rng.random() < P.get("foreground_prob", 0.25):
        _pool = P.get("foreground_occluders") or {}
        if scene_fg is not None:
            _pool = {w: c for w, c in _pool.items() if w in scene_fg}
        if scene_indoor is not None:
            _pool = {w: c for w, c in _pool.items() if _bg_ok(w, scene_indoor)}
        _oc = _wpick(rng, _pool)
        if _oc and _oc not in fg_occl_words:
            fg_occl_words.append(_oc)
            fg_occl = True
    fg = fg_occl_words + list(optics)
    # 气体：等场景/光/前景都定下来再抽，且火源或户外直接禁用。
    # 火、火把、营火、余烬会与 fog/steam/cloud 打架；户外背景同理。
    # 气体只保留配件词，fart/gas 已移到动作槽。
    gas = []
    if (nsfw and cloth_mode != "clothed"
            and rng.random() < P.get("gas_prob", 0.0)
            and not _gas_conflict(scene, light, fg, media, scene_indoor)):
        gas = _gas_words(rng, nsfw, cam, organs)
    if gas:
        fluids = list(fluids) + gas
    style_key = _pick_style(rng, style_must=style_must, style_allow=style_allow,
                            exclude=("写实",) if (_legless or _realism_legless_banned(sp)) else None)
    # 形态附加词：taur/feral 必须把 quadruped 写进画面词。
    # 「形态」是标记槽、不进 SLOT_ORDER，所以附加词同时并进「物种」槽才会被渲染。
    _form_extra = list((P.get("form_extra_tags") or {}).get(form) or [])
    if form == "serpentine" and sp in ("naga", "lamia"):
        _form_extra = [w for w in _form_extra if w != "naga"]
    if form == "feral":
        # 海洋物种 / 虫蛛没有「四足」；鸟类 feral 按 bipedal_feral 标。
        # 优先用 184 分类学的「科」（131 类群有历史错分，如 elephant 被归到 虫/蛛）。
        _fmeta = _species_meta(sp)
        _fmen = (_fmeta.get("门") or "").strip()
        _fke = (_fmeta.get("科") or "").strip()
        _fgrp = (sp_row.get("类群") or "").strip() if sp_row else ""
        if _fmen:
            _fnoq = _fke in set(P.get("feral_no_quadruped_families") or ())
            _fbip = _fke in set(P.get("feral_bipedal_families") or ())
        else:
            _fnoq = _fgrp in set(P.get("feral_no_quadruped_groups") or ())
            _fbip = _fgrp in set(P.get("feral_bipedal_groups") or ())
        if _fnoq:
            _form_extra = ["bipedal_feral"] if _fbip else []
    _human_count = []
    if HUMAN_ENABLED and sp == "human":
        # 1boy/1girl 是人类专用计数词，不能再作为通用触发词。
        if gender == "male":
            _human_count = ["1boy"]
        elif gender == "female":
            _human_count = ["1girl"]
    if sp == "human":
        # 人类不写 anthro，也不补 furry/scalie 锚；人种紧跟 human。
        # 1boy/1girl 是人类专用计数词，放在 human 后面（的排版）。
        _species_tags = ["human"] + _human_count + ([human_race] if human_race else [])
    elif HUMAN_ENABLED:
        # 一键人类下 anthro 也被禁；保留半人半兽的 taur/feral/serpentine 形态词。
        # serpentine 分支补 draconcopode 锚（无腿蛇身+人形上身）。
        if form == "serpentine":
            # 实测结论——serpentine 仍须 anthro 锚（solo,anthro,draconcopode,serpentine）。
            _species_tags = ["anthro", "draconcopode", form] + _form_extra
        elif form in ("taur", "feral"):
            _species_tags = [form]
        else:
            _species_tags = []
        _species_tags += [sp] + species_extra
    else:
        if form == "serpentine":
            # draconcopode 是 wiki 的无腿蛇身+人形上身锚点；
            # anthro 锚仍要保留（solo,anthro,draconcopode,serpentine,legless,naga,...）。
            _species_tags = ["anthro", "draconcopode", form] + _form_extra + [sp] + species_extra
        else:
            _species_tags = [("anthro" if form == "anthro" else form)]
            if form == "taur":
                _species_tags += _taur_bridge(sp, grp)
            elif form == "anthro":
                # 先写类别锚，再写具体物种；否则会出现
                # anthro,furred_dragon,furry 这种倒序，模型容易把 furry 当附加状态。
                _species_tags += _species_anchor(sp, grp, sp_row, form, form_deny)
            _species_tags += ([sp] + species_extra + _form_extra)
    if (cloth_mode in ("clothed", "sfw") and gender in ("intersex", "gynomorph", "futa")
            and "bulge" not in cloth):
        # intersex 即使 SFW、穿衣也要写 bulge，否则仍读成 female。
        # build_clothes 的 SFW 穿衣档返回 "sfw"，不是 "clothed"。
        cloth.append("bulge")
    if _legless:
        organs = [w for w in organs if not _is_butt_tag(w)]
    # ver0.57：close up 与下半身/腹部强调词联动——有则改景别
    if shot == "close up":
        _lbw = {"huge_butt", "big_butt", "hyper_butt", "thick_thighs", "huge_thighs",
                "hyper_thighs", "thin_thighs", "wide_hips",
                "huge_hips", "hyper_hips", "narrow_hips", "hip_dips", "abdominal_bulge"}
        # 大腿是体型强调词（起归体型槽，SFW/NSFW 通用），POV 特写里直接去词而不是改广角，保住 close up 占比下限
        _pov_emp = {"thick_thighs", "huge_thighs", "hyper_thighs", "thin_thighs"}
        if any(w in _lbw for w in list(organs) + list(body)):
            if pov:
                # ver0.62：POV 景别只允许 close up / wide shot，且 close up 占比有下限；
                # 体型强调词（大腿/胯）在特写里本就看不到，直接去掉即可，只有器官类强调才改广角。
                if any(w in _lbw and w not in _pov_emp for w in organs):
                    shot = "wide shot"
                else:
                    body = [w for w in body if w not in _lbw]
                    organs = [w for w in organs if w not in _pov_emp]
            else:
                shot = rng.choice([x for x in SHOT if x != "close up"])
    # 2026-12-25：机位/景别/口型/状态冲突收口
    def _is_front_organ(w):
        x = str(w).strip().lower()
        return ("vulva" in x) or ("clitoris" in x) or ("camel_toe" in x)

    def _is_lower_body(w):
        x = str(w).strip().lower()
        if not x:
            return False
        if _is_front_organ(x):
            return True
        toks = set(re.split(r"[^a-z0-9]+", x))
        if toks & {"penis", "balls", "ball", "testicle", "testicles", "scrotum",
                   "anus", "anal", "butt", "asshole", "vagina", "genital", "genitalia",
                   "erection", "cum", "precum", "pussy", "thigh", "thighs"}:
            return True
        return x in {"genital_outline", "erection_under_clothing", "presenting",
                     "spread_legs", "spread_butt", "spread_anus", "bent_over", "ass_up",
                     "legs_up", "spread_slit", "presenting_anus", "presenting_hindquarters",
                     "arse", "buttplug", "anal_beads"}

    _front_act = [a for a in acts if str(a).strip().lower() in _SOLO_NSFW_ACT_VULVA
                  or _is_front_organ(a)]
    _front_org = [o for o in organs if _is_front_organ(o)]
    if cam == "rear_view" and not pov and (_front_act or _front_org):
        _can_switch = (not _cam_force) and (gender != "futa")
        if _can_switch:
            _newcam = "front_view"
            if _newcam in _cam_bans:
                _newcam = "from_side" if "from_side" not in _cam_bans else _newcam
            cam = _newcam
            if cam in ("front_view", "from_side"):
                _bk2 = {"looking back", "looking_back_at_viewer", "glancing_back"}
                gaze = [g for g in gaze if g not in _bk2] or ["looking at viewer"]
        else:
            acts = [a for a in acts if a not in _front_act]
            organs = [o for o in organs if not _is_front_organ(o)]
            if nsfw and not acts:
                acts.append("presenting")
    # upper body 看不到下半身：有下半身器官/动作时改中景
    _nsfw_lb_acts = set()
    for _k in ("action_solo_masturbation", "action_solo_present", "action_solo_toy"):
        _nsfw_lb_acts |= {str(x).strip().lower() for x in (P.get(_k) or ())}
    _nsfw_lb_acts -= {"presenting_breasts", "autotitfuck"}
    _has_lb = any(_is_lower_body(w) for w in list(organs) + list(acts) + list(cloth) + list(body)) \
        or any(str(a).strip().lower() in _nsfw_lb_acts for a in acts)
    if shot == "upper body" and _has_lb and not pov:
        shot = "cowboy shot" if "cowboy shot" in SHOT else "wide shot"
    # 口腔动作与 mouth closed 互斥（autocunnilingus + mouth closed；
    # 用户 item 10 femalepov：POV/fellatio/deep_throat/oral_penetration 下也不得留 mouth closed / blep）
    _oral_self = {"autofellatio", "autocunnilingus", "autocloacalingus", "oral_masturbation"}
    _oral_any = _oral_self | {"oral", "fellatio", "deep_throat", "irrumatio", "cunnilingus",
                              "rimming", "oral_penetration", "strapon_fellatio", "sucking",
                              "penis_lick", "kissing_penis", "holding_in_mouth", "mouth_play",
                              "suckling", "tentacle_fellatio", "tentacle_in_mouth",
                              "oral_vore", "imminent_oral_vore", "mouth_shot", "penis_in_mouth"}
    _acts_l = {str(a).strip().lower() for a in acts}
    _has_self_oral = bool(_acts_l & _oral_self)
    if _acts_l & _oral_any:
        _ne = []
        for _e in expr:
            _le = str(_e).strip().lower()
            if _le == "mouth closed":
                if _has_self_oral and "open mouth" not in _ne and "open mouth" not in expr:
                    _ne.append("open mouth")
                continue
            if _le == "blep":
                continue
            _ne.append(_e)
        expr = _ne
    # 自慰/自口交不是「sex 之后」
    if "after_sex" in acts and any(
            ("masturbat" in str(a).lower()) or (str(a).strip().lower() in _oral_self)
            or (str(a).strip().lower() in _SOLO_NSFW_ACT_VULVA)
            or ("self" in str(a).lower()) for a in acts):
        acts = [a for a in acts if a != "after_sex"]
    # 双手自慰需要双手；被触手缠臂/束缚时不得并存（种子 71476203）
    _arm_restrain = {"restrained_by_tentacles", "tentacle_around_arm", "hands_behind_back",
                     "bound_wrists", "bound_arms", "arms_behind_back", "straitjacket"}
    _hand_need = {"two-handed_masturbation", "fingering_self", "autofisting", "spread_vulva",
                  "spread_anus", "spreading", "toying_self", "sex_toy_insertion", "dildo",
                  "vibrator", "buttplug", "anal_beads", "magic_wand", "improvised_sex_toy"}
    _acts_l2 = {str(a).strip().lower() for a in acts}
    if _acts_l2 & _arm_restrain:
        acts = [a for a in acts if str(a).strip().lower() not in _hand_need]
    spec = {
        "数量": ["solo"],
        "物种": _species_tags,
        "性别": list(GENDER_TAGS[gender]) + [w for w in _gender_extra if w not in GENDER_TAGS[gender]],
        "年龄": [("older_male" if ident == "daddy" else
                  "older_female" if ident == "mommy" else
                  P["age_word_by_gender"][gender])],
        "特征": features,
        "发/眼": hair_eye,
        "体型": body,
        "服装": cloth,
        "器官": organs,
        "气液": fluids,
        "视线": gaze,
        "动作": [a for a in acts if a],
        # POV 时 first_person_view 放在 POV 段最前，机位槽留空；
        # 非 POV 保持原有机位槽。
        "机位": (list(pov_cam_extra) if pov_cam_extra else ([] if pov else [cam])),
        "POV": pov_head if pov else [],
        "景别": [shot] if shot else [],
        "表情": expr,
        "状态": state,
        "画风": [style_key] if style_key else [],
        "画师": [_ar] if (_ar := _artist_anchor(rng, P, style_key, gender, art_forbid)) else [],
        "场景": scene,
        "光": light,
        "光位": [lp],
        "前景": fg,
        "限时": media,
        "形态": [form] + _form_extra,
    }
    if HUMAN_ENABLED and sp == "human":
        # 人类模式只留 human/人种/肤色/发型，不叠尾巴、耳朵、角、鳞羽等种族件。
        _hn = {"tail", "animal_tail", "fluffy_tail", "dragon_tail", "demon_tail",
               "cat_tail", "fox_tail", "wolf_tail", "rabbit_tail", "horse_tail",
               "tail_anus", "animal_ears", "cat_ears", "dog_ears", "fox_ears",
               "wolf_ears", "rabbit_ears", "horse_ears", "elf_ears", "horns",
               "demon_horns", "dragon_horns", "wings", "demon_wings", "angel_wings",
               "feathers", "scales", "fur", "claws", "paws"}
        for _k in ("特征", "发/眼", "体型", "服装", "动作", "器官", "气液", "状态", "表情"):
            spec[_k] = [w for w in spec[_k] if w not in _hn]
    # vore=belly 特殊膨胀：普通腹围词与腹部细节让位
    if P.get("vore_belly_tag") in (spec.get("器官") or []):
        _bw = {"belly", "big_belly", "huge_belly", "gigantic_belly", "hyper_belly"}
        _bd = set((P.get("belly_detail_weights") or {}).keys()) - {""}
        spec["体型"] = [w for w in spec["体型"] if w not in _bw]
        spec["器官"] = [w for w in spec["器官"] if w not in _bw and w not in _bd]
    if _legless:
        # ver0.57：legless 的任何槽都不得出现腿词 / 下装 / 全身套装 / 腿部配件。
        _ldrop_s = _legless_drop_words()
        for _k in list(spec):
            if _k in ("物种", "形态") or not isinstance(spec.get(_k), list):
                continue
            spec[_k] = [w for w in spec[_k] if not _is_legless_bad_word(w, _ldrop_s)]
        if not spec.get("视线"):
            spec["视线"] = ["looking at viewer"]
    if form in ("feral", "taur") or _legless:
        # feral / taur / legless 不出大腿组（任何槽位都不留；防 must/repair 回灌）
        _tdrop = {"thin_thighs", "thick_thighs", "huge_thighs", "hyper_thighs"}
        for _k in list(spec):
            if _k in ("物种", "形态") or not isinstance(spec.get(_k), list):
                continue
            spec[_k] = [w for w in spec[_k] if w not in _tdrop]

    # 去重：同一词不跨槽重复（sunset 既当场景又当光会加重）
    # 形态是「标记槽」不是画面词——feral/anthro/taur 与物种槽同值，
    # 不能因此被去重吃掉，否则形态槽空、下游拿不到形态。
    # 必填槽（机审 SLOTS）去重后不许空：宁可跨槽重复一个词，也不留空槽。
    _MARK_SLOTS = {"形态"}
    _REQUIRED = {"数量", "物种", "性别", "发/眼", "年龄", "体型", "服装",
                 "动作", "机位", "景别", "视线", "画风", "场景", "光", "限时"}
    seen, clean = set(), {}
    for k, vs in spec.items():
        if k in _MARK_SLOTS:
            clean[k] = vs
            continue
        keep = []
        for v in vs:
            if v in seen:
                continue
            seen.add(v)
            keep.append(v)
        if not keep and vs and k in _REQUIRED:
            keep = [vs[0]]          # 保槽：允许与别的槽重复，不留空
        if keep:
            clean[k] = keep
    spec = clean
    # K：所有 cloth_mode=="nude" 路径统一——把 nude 放到首个生殖器词之前
    # （hips/butt 之后）；cloaca/anus 也算生殖器；无生殖器时 nude 留在服装槽，SFW 补遮蔽词。
    if cloth_mode == "nude":
        _GEN = {"penis", "balls", "testicles", "testicle", "vulva", "cloaca", "anus", "hemipenes"}
        _gend = next((i for i, w in enumerate(spec.get("器官") or [])
                      if _toksel(w) & _GEN), None)
        if _gend is not None:
            spec["服装"] = [w for w in (spec.get("服装") or []) if w != "nude"]
            _org = list(spec.get("器官") or [])
            _org.insert(_gend, "nude")
            spec["器官"] = _org
        elif not nsfw:
            _cov = rng.choice(["crotch_tuft", "featureless_crotch"])
            _sp_org = list(spec.get("器官") or [])
            if _cov not in _sp_org and _cov not in (spec.get("服装") or []):
                _sp_org.append(_cov)
                spec["器官"] = _sp_org
    # G-C：禁 serpentine 时最终总清扫，任何槽都不得残留强制蛇形词。
    _sweep = _form_deny_sweep_tags(form_deny)
    if _sweep:
        for _k in list(spec):
            if _k == "形态":
                continue
            spec[_k] = [w for w in (spec[_k] or [])
                        if str(w).strip().lower() not in _sweep]

    idx = A.load_pools()
    corpus = A.load_corpus_index()
    prompt, used = A.assemble(spec, idx)
    _p0 = prompt
    _sv_acts = {str(a).strip().lower() for a in (spec.get("动作") or [])}
    prompt, spec = _cap_super(prompt, spec,
                              prefer=("gigantic_penis",) if "cock_vore" in _sv_acts else None)
    if prompt != _p0:
        prompt, used = A.assemble(spec, idx)
    prov = A.provenance(used, idx, corpus)
    res = check_prompt.check(prompt, break_required=getattr(A, "BREAK_ENABLED", True))
    errs = [r for r in res if r[0] == "ERROR"]
    warns = [r for r in res if r[0] == "WARN"]

    if verbose:
        print(f"=== seed {seed} · 主题 {theme_name} ===")
        for k, v in spec.items():
            if v is None:
                print(f"  {k}: -")
            elif isinstance(v, (list, tuple)):
                print(f"  {k}: {', '.join(str(x) for x in v)}")
            else:
                print(f"  {k}: {v}")
        print("\n" + prompt + "\n")
        print("--- 出处 ---")
        for slot, tag, pool_name, row, hits, lex, st in prov:
            loc = f"{pool_name}:{row}" if row else pool_name
            print(f"  {slot:4s} {tag:26s} {loc:22s} {hits:>5s} {lex:10s} {st}")
        print(f"\n--- 自检 ERROR {len(errs)} / WARN {len(warns)} ---")
        for lv, rule, msg in res:
            if lv != "OK":
                print(f"  [{lv}] {rule} {msg}")
    _d = dict(seed=seed, theme=theme_name, spec=spec, prompt=prompt,
              prov=prov, errors=errs, warns=warns, nsfw_words=organs + fluids,
              r17={"light_pool": light_from_pool, "fg_occl": fg_occl, "media": media, "scene_dlc": scene_dlc})
    return _clean_positions(_d, _pos_banned(_legless, solo=True))


def _effect_ok(word, has_breast=False, has_vulva=False, has_penis=False, has_tail=True):
    """ver0.54：动作词必须落在场上的解剖上——男性在场不写 breast/pussy 族。

    2026-12-15 修（female/female 双人）：场上没有阴茎时不写 penis/balls 族动作词
    （touching_balls / touching_penis / holding_balls 等）。
    2026-12-16：没有尾巴的物种不写 tail 族效果词。
    """
    w = str(word).lower()
    if "breast" in w and not has_breast:
        return False
    if ("pussy" in w or "vulva" in w or "vagina" in w) and not has_vulva:
        return False
    if (not has_penis) and ("penis" in w or "balls" in w or "testicl" in w):
        return False
    if (not has_tail) and "tail" in w:
        return False
    return True


def _static_move_conflict(acts, P):
    """静态姿势词 与 位移动作词 并存 → True（I）。"""
    comp = set(P.get("compose") or ())
    move = set(P.get("movement_actions") or ())
    return bool((set(acts) & comp) and (set(acts) & move))


def _feral_actions_fix(rng, P, acts):
    """feral 四足没有可持物的手、也不该做人类体态动作；
    同时清理「静态姿势 + 位移」并存，并补 C07 需要的 ing 动作。"""
    ban = set(P.get("feral_forbid_actions") or ())
    acts = [a for a in acts if a not in ban]
    comp = set(P.get("compose") or ())
    move = set(P.get("movement_actions") or ())
    noise = set(P.get("noise_suffix") or ())
    if _static_move_conflict(acts, P):
        acts = [a for a in acts if a not in move]
    if ((set(acts) & comp) or not acts) and not any(
            (a not in comp) and ing_pat.search(a) and not (set(a.split()) & noise)
            for a in acts):
        pool = [w for w in (P.get("feral_ing_fallback_actions") or ["smiling", "stretching"])
                if w not in acts]
        if pool:
            _iwf = P.get("ing_action_weights") or {}
            _wf = {w: max(0.0, float(_iwf.get(w, 1.0))) for w in pool}
            acts.append(_wpick(rng, _wf) or rng.choice(pool))
    return acts


def _effect_word(rng, P, nsfw, has_breast=False, has_vulva=False, has_penis=False, has_tail=True):
    """holding/grabbing/touching 必须带目标：按 SFW/NSFW 分支取 effect_xx。"""
    if rng.random() >= P.get("effect_verb_prob", 0.0):
        return ""
    fams = P.get("effect_verbs") or {}
    if not fams:
        return ""
    w = P.get("effect_verb_weights") or {}
    keys = [k for k in fams if k in w] or list(fams)
    fam = rng.choices(keys, weights=[w.get(k, 1.0) for k in keys])[0]
    pool = (fams[fam].get("nsfw") if nsfw else fams[fam].get("sfw")) or []
    if pool:
        pool = [x for x in pool if _effect_ok(x, has_breast, has_vulva, has_penis, has_tail)]
    return rng.choice(pool) if pool else ""


def _wrap_pool(has_breast=False, has_penis=True):
    """触手缠绕池：没有胸/阴茎在场就剔掉对应部位词（ver0.54； feral）。"""
    pool = P.get("tentacle_nsfw_wrap") or {}
    return {k: v for k, v in pool.items()
            if (has_breast or ("breast" not in k.lower() and "nipple" not in k.lower()))
            and (has_penis or "penis" not in k.lower())}


def _tentacle_nsfw_pack(rng, has_vulva=False, has_breast=False, has_penis=True, cloaca=False,
                        legless=False):
    """2026-12-15 修：触手 NSFW 细节包——类型不再固定 goo_tentacles，且必带具体部位词。

    类型：goo_tentacles / penis_tentacles / tentacle_ovipositor（带 oviposition）。
    动作后按动作补 tentacle_in_*；缠绕按概率抽，既没部位也没缠绕时兜底给一个缠绕，
    避免只出现裸 tentacle_sex / goo_tentacles。
    legless（含 legless+POV）禁用缠绕类（tentacle_around_*
    与 restrained_by_tentacles），保留触手动作与穿刺部位词；非 legless 不禁。
    """
    out = []
    tw = P.get("tentacle_type_weights") or {
        "goo_tentacles": 0.34, "penis_tentacles": 0.33, "tentacle_ovipositor": 0.33}
    typ = _wpick(rng, tw)
    if typ:
        out.append(typ)
    if typ == "goo_tentacles":
        if rng.random() < P.get("solo_goo_creature_prob", 0.0):
            gc = P.get("solo_goo_creature_tag") or "goo_creature"
            if gc:
                out.append(gc)
        if rng.random() < P.get("solo_goo_nsfw_prob", 0.0):
            gp = P.get("solo_goo_nsfw_tags") or []
            if gp:
                out.append(rng.choice(gp))
    elif typ == "tentacle_ovipositor":
        for ot in (P.get("tentacle_ovipositor_tags") or ["oviposition"]):
            if ot and ot not in out:
                out.append(ot)
    _taw = dict(P.get("tentacle_nsfw_actions") or {})
    if not has_penis:
        # tentaclejob / tentacle_fellatio 依 e621 wiki 都作用于阴茎，无阴茎角色不得出
        _taw = {k: v for k, v in _taw.items() if k not in ("tentaclejob", "tentacle_fellatio")}
    _act = _wpick(rng, _taw)
    if _act:
        out.append(_act)
    _site = ""
    if _act in ("tentacle_sex", "tentacle_penetration"):
        if cloaca:
            # cloaca 角色不写 tentacle_in_anus（也没有阴道选项）。
            _site = _wpick(rng, {"tentacle_in_cloaca": 0.75,
                                 "tentacle_in_mouth": 0.25}) or ""
        elif has_vulva:
            _site = _wpick(rng, {"tentacle_in_vagina": 0.55,
                                 "tentacle_in_anus": 0.25,
                                 "tentacle_in_mouth": 0.20}) or ""
        else:
            _site = _wpick(rng, {"tentacle_in_anus": 0.55,
                                 "tentacle_in_mouth": 0.45}) or ""
        if _site:
            out.append(_site)
    _wrap = ""
    if not legless:
        if rng.random() < P.get("tentacle_wrap_prob", 0.0):
            _wrap = _wpick(rng, _wrap_pool(has_breast, has_penis)) or ""
        if not _wrap and not _site:
            _wrap = _wpick(rng, _wrap_pool(has_breast, has_penis)) or ""
        if _wrap:
            out.append(_wrap)
        if rng.random() < P.get("tentacle_restrain_prob", 0.0):
            _rt = P.get("tentacle_restrain_tag") or "restrained_by_tentacles"
            if _rt and _rt not in out:
                out.append(_rt)
    return out


def _artist_pool(pool=None):
    """171_画师性别池.csv（优先，含性别池）→ 61_artist索引.csv 兜底（规则 07 §E24）。"""
    out = []
    try:
        import csv as _csv
        p171 = os.path.join(ARCH, "171_artist_gender_pool_20261212.csv")
        if os.path.exists(p171):
            with io.open(p171, encoding="utf-8-sig", newline="") as f:
                for r in _csv.DictReader(f):
                    a = (r.get("artist_tag") or "").strip()
                    pl = (r.get("pool") or "").strip()
                    if a and (pool is None or pl == pool or pl == "both"):
                        out.append(a)
        if not out:
            with io.open(os.path.join(ARCH, "61_artist_index.csv"), encoding="utf-8-sig", newline="") as f:
                for r in _csv.DictReader(f):
                    a = (r.get("artist_tag") or "").strip().replace(" ", "_")
                    if a:
                        out.append(a)
    except Exception:
        pass
    return list(dict.fromkeys(out))


def _artist_anchor(rng, P, style="", gender="", forbid=None):
    # 3D/写实不启用画师；仅 2D/厚涂启用。
    # 内置画师一律等概率，取消性别池分流（发布版自定义画师走 overlay 触发率）。
    # 2026-12-15 修：画师禁项在抽样阶段就过滤（此前 `by X` 塞进 prompt 后整词匹配不到
    # 裸名 X，禁了画师仍会出；且树里只列前 30 个，池里其余画师根本禁不掉）。
    if style not in ("2D", "厚涂"):
        return ""
    if rng.random() >= P.get("artist_prob", 0.0):
        return ""
    pool = _artist_pool()
    if forbid:
        _fb = {str(x).strip().lower() for x in forbid}
        pool = [a for a in pool
                if a.lower() not in _fb and ("by " + a).lower() not in _fb]
    if len(pool) < 2:
        return ""
    cw = P.get("artist_count_weights") or {"2": 0.6, "3": 0.4}
    n = int(rng.choices(list(cw), weights=[cw[k] for k in cw])[0])
    pick = rng.sample(pool, min(n, len(pool)))
    return ", ".join("by " + a for a in pick)


def _species_color(row, rng=None):
    """取物种默认体色；没有默认值时按体表从色板抽（params.body_color_fallback）。"""
    body = (row.get("默认体色") or "").strip()
    if body:
        return body.split(";")[0].strip()
    surf = (row.get("体表") or "fur").strip() or "fur"
    pal = (P.get("body_color_fallback") or {}).get(surf) or P["body_color_fallback"]["fur"]
    return rng.choice(pal) if rng else pal[0]


def duo_relation_keys():
    """双人可用配对：双方性别都在 duo_genders 内（herm 不进双人，用户 2026-12-11 定）。"""
    allowed = set(P["duo_genders"])
    return [k for k in P["duo_relation_weights"]
            if all(g in allowed for g in k.split("_", 1))]


def _design_duo_once(seed, verbose=True, nsfw=False, form_deny=None,
                     form_must=None, theme_hint=None, theme_ban=None,
                     gender_allow=None, art_forbid=None,
                     style_allow=None, style_must=None, species_must=None,
                     species_forbid=None):
    """双人：关系按 duo_relation_weights 抽，性别轴 female/male/gynomorph（不出 herm，无机位槽）。"""
    rng = random.Random(seed)
    theme_name = _pick_theme(rng)
    th = THEMES[theme_name]
    _realism_forced = _style_realism_forced(style_allow, style_must)
    pool_rows = _species_pool()
    # 人类双人尚未接：双人块仍按 form+species 组装，先不让 human 进双人池。
    pool_rows = [r for r in pool_rows
                 if (r.get("物种") or r.get("_v") or "").strip().lower() != "human"]
    _sp_forbid = {str(x).strip().lower() for x in (species_forbid or ())}
    if _sp_forbid:
        _pr = [r for r in pool_rows if _species_name(r) not in _sp_forbid]
        if _pr:
            pool_rows = _pr
    if _serpentine_banned(form_deny):
        # G-B：禁 serpentine 时双人池同样排除强制蛇形物种（naga/lamia/draconcopode）。
        _pr = [r for r in pool_rows if not _forces_serpentine(_species_name(r))]
        if _pr:
            pool_rows = _pr
    if _realism_forced:
        # 写实画风只拦截 legless；双人两侧都不出 legless 物种。
        _pr = [r for r in pool_rows
               if not _realism_legless_banned(r.get("物种") or r.get("_v") or "")]
        if _pr:
            pool_rows = _pr
    _sp_must = {str(x).strip().lower() for x in (species_must or ())}
    if _sp_must:
        # 双人物种门「必须」同样锁池；自动池没有的物种从全量可用行取。
        _pr = [r for r in pool_rows if _species_name(r) in _sp_must]
        if not _pr:
            _all_rows = _species_force_rows()
            _all_rows = [r for r in _all_rows
                         if _species_name(r) != "human"
                         and _species_name(r) not in _sp_forbid]
            if _serpentine_banned(form_deny):
                _all_rows = [r for r in _all_rows
                             if not _forces_serpentine(_species_name(r))]
            if _realism_forced:
                _all_rows = [r for r in _all_rows
                             if not _realism_legless_banned(_species_name(r))]
            _pr = [r for r in _all_rows if _species_name(r) in _sp_must]
        if _pr:
            pool_rows = _pr

    rel_keys = duo_relation_keys()
    # 2026-12-15：LGBT 主题只配非直配（男女之外的关系）；主题被禁止时双人只留男女。
    _lgbt_ban = bool(theme_ban and "lgbt" in theme_ban)
    if _lgbt_ban:
        _rk = [k for k in rel_keys if k == "male_female"]
        if _rk:
            rel_keys = _rk
    elif theme_hint == "lgbt":
        # LGBT 只考虑男男 / 女女；gynomorph / herm 配对不进 LGBT
        _rk = [k for k in rel_keys if k in ("male_male", "female_female")]
        if _rk:
            rel_keys = _rk
    if gender_allow:
        # ver0.54 P0-A：禁止的性别不进配对池（禁三性别 → 只剩 male/male）。
        _rk = [k for k in rel_keys if all(g in set(gender_allow) for g in k.split("_", 1))]
        if _rk:
            rel_keys = _rk
    if theme_hint == "lgbt":
        _rk = [k for k in rel_keys if k in ("male_male", "female_female")]
        if _rk:
            rel_keys = _rk
    rel = rng.choices(rel_keys, weights=[P["duo_relation_weights"][k] for k in rel_keys])[0]
    ga, gb = rel.split("_", 1)
    # gynomorph/male：gynomorph 一律 larger + older（，仅此一条配对）
    _force = (P.get("duo_force_order") or {}).get(rel)
    if _force:
        ga, gb = _force
    _age = (P.get("duo_force_age") or {}).get(rel) or {}
    # 角色：larger_dom / larger_sub / power_bottom / larger_penetrated（以前只有 larger_dom）
    # ⑤ 器官词暴露的硬约束：贯穿方必须有阴茎；只有一个有阴茎的配对里，
    # 「被插入方是有阴茎的那位」的角色（如 larger_penetrated 落在 male 上）必须排除，
    # 否则会出现 female 插入 male 这种解剖错误（seed 1 无 penis 只有 vulva 的源头）。
    _pw = P.get("duo_role_weights") or {"larger_dom": 1.0}
    _pen_genders = set(P.get("duo_organ_penis_genders") or ["male", "gynomorph"])
    _roles = P.get("duo_roles") or {}

    def _receiver_of(rn):
        """受体侧 a/b——性别字符串会撞（male/male 两边都是 male），方向判定必须走侧标。"""
        r = _roles.get(rn) or {}
        return r.get("penetrated") or "b"

    def _giver_of(rn):
        return "b" if _receiver_of(rn) == "a" else "a"

    def _side_gender(side):
        return ga if side == "a" else gb

    if ga in _pen_genders or gb in _pen_genders:
        _ok = {k: w for k, w in _pw.items() if _side_gender(_giver_of(k)) in _pen_genders}
        if _ok:
            _pw = _ok
    role_name = rng.choices(list(_pw), weights=list(_pw.values()))[0]
    role = _roles.get(role_name) or {"tail": [], "penetrated": "b", "acts": []}
    receiver_side = _receiver_of(role_name)
    giver_side = "b" if receiver_side == "a" else "a"
    receiver = _side_gender(receiver_side)
    giver = _side_gender(giver_side)
    _role_tail = list(role.get("tail") or [])
    if any(a in ("smaller_penetrated", "larger_penetrated") for a in _role_tail):
        _gpen_t = "%s_penetrated" % (P.get("duo_size_words", {}).get(receiver) or receiver)
        _role_tail = [_gpen_t] + _role_tail
    # 贯穿部位：以前只写 deep penetration，不写哪个部位
    # ⑤ 按受体解剖选部位：受体有外阴 → 阴道/肛门 7:3；受体无外阴（male）→ 只能肛门。
    if receiver in (P.get("female_present_genders") or ["female", "gynomorph", "futa"]):
        site = rng.choices(["vaginal_penetration", "anal_penetration"], [0.7, 0.3])[0]
    else:
        site = "anal_penetration"
    if rng.random() < P.get("duo_oral_prob", 0.0):
        site = P.get("duo_oral_tag", "oral")
    # 双人 oral 有 30% 走 rimming（anilingus），只写受体肛门
    if site == P.get("duo_oral_tag", "oral") and rng.random() < P.get("duo_rimming_prob", 0.0):
        site = P.get("duo_rimming_tag", "rimming")
    # 体位：以前几乎只有 doggystyle
    _pw = dict(P.get("duo_positions") or {"doggystyle": 1.0})
    _fem_only = set(P.get("duo_female_bottom_positions") or [])
    _fem_bottom = gb in P.get("female_present_genders", [])
    _pos_pool = {k: w for k, w in _pw.items() if not (k in _fem_only and not _fem_bottom)}
    if HOT_ENABLED:
        _pos_pool = _hot_scaled(_pos_pool, "action")
    position = rng.choices(list(_pos_pool), weights=list(_pos_pool.values()))[0]
    # rimming 只用背向体位：正面/倒立类插入姿势会把舔肛读成性交
    if site == P.get("duo_rimming_tag", "rimming"):
        _rp = P.get("duo_rimming_positions") or {}
        if _rp:
            position = _wchoice(rng, _rp, "action")
    # 体量先验：A 块写 "larger ..."、B 块写 "smaller ..."，所以 A 的物种必须真的不比 B 小；
    # 男体（male/gynomorph）× female 时严格更大，否则 07 实例的「狼×兔」那种体型关系会被物种先验反转
    # （seed 4 熊当 smaller female、犬当 larger male，模型把体型词按视觉体量错绑）。
    _ov = P.get("species_bulk_override") or {}
    bulk = lambda r: _ov.get(r["_v"], P["species_bulk"].get((r.get("类群") or "").strip(), 1))
    # 一律严格：A 的物种体量必须大于 B（B 不取最高档），否则 "larger/smaller" 会被物种先验压回去
    # 体色要求「主要颜色不同」：同一主色（如 equine/shark 都是 brown）会被模型并成一个身体
    # ；褐 vs 浅褐、橙 vs 红这种同族不同色可以（18:45 放宽）。
    main = lambda c: c.split("_")[0]
    # 一律严格：A 物种体量必须大于 B（B 不取最高档）；且两人体色必须不同色系——
    # 同色（如 equine/shark 都是 brown）会被模型并成一个身体。
    # 主题提前抽：feral 合并 bestiality；incest 需要同种配对，故先定主题。
    _tw = P.get("duo_theme_weights") or {}
    if theme_ban:
        _tw = {k: v for k, v in _tw.items() if k not in theme_ban}
    if not nsfw:
        # feral / bestiality 是 NSFW 主题：安全模式下连抽都不抽，否则 B 侧 feral 与关系词会漏进安全词表。
        _tw = {k: v for k, v in _tw.items() if k not in ("feral", "bestiality")}
    # LGBT 只考虑男男 / 女女；gynomorph / herm 及其他配对不允许抽到 lgbt 主题。
    if rel not in ("male_male", "female_female"):
        _tw = {k: v for k, v in _tw.items() if k != "lgbt"}
    _ek = theme_hint if theme_hint in _tw else ""
    if not _ek and _tw:
        _r0, _acc = rng.random(), 0.0
        for _k, _w in _tw.items():
            _acc += _w
            if _r0 < _acc:
                _ek = _k
                break
    _sp_single_forced = bool(_sp_must) and len(pool_rows) == 1
    if len(pool_rows) < 2 and not _sp_single_forced:
        raise RuntimeError("物种池不足 2 条（%d）：exe 的 data\\ 目录缺 131_species_pool_v2.csv 或全部被门禁过滤" % len(pool_rows))
    _fm_set = set(form_must or ())
    _fd_set = set(form_deny or ())
    if _realism_forced:
        # 写实画风只拦截 legless（serpentine 形态）；taur 不拦。
        _fm_set.discard("serpentine")
        _fd_set.add("serpentine")
    _taste_forms = ("serpentine", "taur", "feral")
    if _fm_set & set(_taste_forms):
        # serpentine/taur/feral 互斥（serpentine 必须禁 taur），强制一个即禁其余。
        _keep = next((f for f in _taste_forms if f in _fm_set), None)
        _fm_set = {_keep} if _keep else _fm_set
        _fd_set |= (set(_taste_forms) - _fm_set)
    _serp_forced = "serpentine" in _fm_set
    # serpentine 只对蛇系物种（snake/cobra/naga）物种启用（A 侧蛇形；incest 同种时 B 也必须入白名单）。
    _serp_pool = ([r for r in pool_rows
                   if _serpentine_allowed(r.get("物种") or r.get("_v") or "")]
                  if _serp_forced else [])
    _pool_a = _serp_pool or pool_rows
    _pool_b = (_serp_pool or pool_rows) if (_serp_forced and _ek == "incest") else pool_rows
    cand_b = [r for r in _pool_b if bulk(r) <= 2] or list(_pool_b)
    a_row = b_row = None
    if _sp_single_forced:
        # 单一必须物种在双人里两侧同种（同 incest 同种语义）；以下走同色系换色兜底。
        a_row = b_row = pool_rows[0]
        ca, cb = _species_color(a_row, rng), _species_color(b_row, rng)
    else:
        for _ in range(80):
            b_row = _pick_species(rng, cand_b)
            need = bulk(b_row) + 1
            cand_a = [r for r in _pool_a if bulk(r) >= need and r is not b_row]
            if not cand_a:
                cand_a = [r for r in _pool_a if bulk(r) > bulk(b_row) and r is not b_row]
            if not cand_a:
                cand_a = [r for r in _pool_a if r is not b_row]
            a_row = _pick_species(rng, cand_a)
            ca, cb = _species_color(a_row, rng), _species_color(b_row, rng)
            if main(ca) != main(cb):
                break
        else:
            # 仍撞色：B 从自己的体表色板换一个异色系（物种默认色不是硬教条）
            ca, cb = _species_color(a_row, rng), _species_color(b_row, rng)
            pal = (P.get("body_color_fallback") or {}).get((b_row.get("体表") or "fur").strip(), [])
            alt = [c for c in pal if main(c) != main(ca)]
            if alt:
                cb = rng.choice(alt)
    a_row, a_sp, a_extra = _resolve_species(rng, a_row, pool_rows)
    b_row, b_sp, b_extra = _resolve_species(rng, b_row, pool_rows)
    ca, cb = _species_color(a_row, rng), _species_color(b_row, rng)
    if _ek == "incest":
        # incest 必须同种——A 侧直接取 B 侧同一物种，避免「父女不同种」
        a_row = b_row
        a_sp, a_extra = b_sp, list(b_extra)
        ca = _species_color(a_row, rng)
    if main(ca) == main(cb):
        pal = (P.get("body_color_fallback") or {}).get((b_row.get("体表") or "fur").strip(), [])
        alt = [c for c in pal if main(c) != main(ca)]
        if alt:
            cb = rng.choice(alt)
    # IP 角色侧的体色词（body 槽等价物）跳过不组装
    _a_ip = _is_ip_species(a_sp)
    _b_ip = _is_ip_species(b_sp)
    # 器官尺寸按体型差：最多一个 gigantic，另一侧最多 big，
    # 两个都 gigantic 会把模型注意力摊平，最后没有大小差、全都很大。
    _bulk_a, _bulk_b = bulk(a_row), bulk(b_row)
    _diff = str(max(1, min(2, _bulk_a - _bulk_b)))
    _pen_pool = (P.get("duo_penis_size_by_diff") or {}).get(_diff) or {"big_penis": 1.0}
    _br_pool = (P.get("duo_breast_size_by_diff") or {}).get(_diff) or {"big_breasts": 1.0}
    _tier = {"small_penis": 0, "big_penis": 1, "huge_penis": 2, "gigantic_penis": 3, "hyper_penis": 4}
    _btier = {"small_breasts": 0, "big_breasts": 1, "huge_breasts": 2, "gigantic_breasts": 3,
              "hyper_breasts": 4}
    _pen_word = _wpick(rng, _pen_pool) or "big_penis"
    _br_word = _wpick(rng, _br_pool) or "big_breasts"
    # 降级规则：只留一个 gigantic 及以上（huge < gigantic < hyper）；若大的在阴茎，胸最多 big；反之亦然
    if _tier[_pen_word] >= 3 and _btier[_br_word] > 1:
        _br_word = "big_breasts"
    elif _btier[_br_word] >= 3 and _tier[_pen_word] > 1:
        _pen_word = "big_penis"
    # 阴茎/外阴词不再写死：按前置门 + 类群细支出（-12-12 双人接门）
    _anus_word = (P.get("duo_organ_tags") or {}).get("anus") or "anus"
    # 计数词只用 duo：1girl/1boy/2boys/2girls 会把画面拉向人类（用户 2026-12-11 17:47）
    counts = P["duo_count_tag"]

    # serpentine 只对蛇系物种（snake/cobra/naga）物种启用（蛇形只落在 A 侧）。
    _b_feral = (_ek in ("feral", "bestiality"))
    if "serpentine" in _fm_set:
        _a_form = "serpentine"
    elif "taur" in _fm_set:
        _a_form = "taur"
    elif "feral" in _fm_set:
        _a_form = "feral"
    elif ("taur" not in _fd_set and "serpentine" not in _fd_set
          and rng.random() < P.get("duo_taur_prob", 0.0)):
        _a_form = "taur"
    else:
        _a_form = "anthro"
    if _a_form == "serpentine" and not _serpentine_allowed(a_sp):
        _a_form = "anthro"
    # serpentine 侧加 draconcopode 锚，跟单人同源。
    # 双人同样保留 anthro 锚（[性别],anthro,draconcopode,serpentine）。
    _a_head = GENDER_TAGS[ga] + (["anthro", "draconcopode"] if _a_form == "serpentine" else []) + [_a_form]
    if _ek in ("feral", "bestiality") and _a_form == "taur":
        # feral 主题是 anthro × feral，A 侧不允许 taur
        _a_form = "anthro"
        _a_head = GENDER_TAGS[ga] + [_a_form]
    if _a_form == "taur":
        _a_head += _taur_bridge(a_sp, a_row.get("类群") or "")
    elif _a_form == "serpentine":
        _a_head += ["legless"] + ([] if a_sp in ("naga", "lamia") else ["naga"])
    a_block = (_a_head
               + (_species_anchor(a_sp, a_row.get("类群") or "", a_row, _a_form, form_deny)
                  if _a_form == "anthro" else [])
               + [a_sp] + a_extra
               + ([] if _a_ip else [ca])
               + [P["duo_a_extra_by_gender"][ga]])
    if _age.get("a"):
        a_block.append(_age["a"])
    if _a_form == "taur":
        a_block.append(P.get("duo_taur_size_word", "larger_taur"))
    elif _a_form == "feral":
        a_block.append(P.get("duo_feral_size_word", "larger_feral"))
    else:
        a_block.append("larger " + P["duo_size_words"][ga])
    if rng.random() < P.get("duo_muscle_grade_prob", 0.5):
        _dg = _wpick(rng, P.get("muscle_grades") or {})
        if _dg:
            a_block.append(_dg)
    _b_form = "feral" if _b_feral else "anthro"
    b_block = (GENDER_TAGS[gb] + [_b_form]
               + (_species_anchor(b_sp, b_row.get("类群") or "", b_row, _b_form, form_deny)
                  if _b_form == "anthro" else [])
               + [b_sp] + b_extra
               + ([] if _b_ip else [cb])
               + [P["duo_b_extra_by_gender"][gb]])
    if _age.get("b"):
        b_block.append(_age["b"])
    if _b_feral:
        b_block.append(P.get("duo_bestiality_size_word", "smaller_feral"))
    else:
        b_block.append("smaller " + P["duo_size_words"][gb])
    # 特殊形态的体位约束：legless（naga/lamia）只能蛇形；taur/feral 只能四足兼容体位。
    # 只对命中特殊形态的样本重抽体位（非特殊样本的随机序列保持不变）。
    _a_legless = _is_legless(a_sp, a_row, _a_form)
    _b_legless = _is_legless(b_sp, b_row, _b_form)
    _legless_any = _a_legless or _b_legless
    _a_cloaca = _is_cloaca(a_sp, a_row.get("类群") or "")
    _b_cloaca = _is_cloaca(b_sp, b_row.get("类群") or "")
    _rcv_cloaca = False
    _special_pos = None
    if _legless_any:
        _special_pos = P.get("duo_positions_legless") or {"coiling": 1.0}
    elif _a_form in ("taur", "feral") or _b_form in ("taur", "feral"):
        _special_pos = (P.get("duo_positions_taur_feral")
                        or {"mounting": 0.4, "belly_riding": 0.3, "doggystyle": 0.3})
    if _special_pos:
        _p2 = _wpick(rng, _special_pos, "action")
        if _p2:
            position = _p2
    _fl = []  # 气液，仅 NSFW 分支填
    # ver0.54 P0-B：场上有没有胸/外阴，决定动作词与液体词能不能谈这两个部位。
    # 旧逻辑只按角色性别抽词，male/male 会拼出 touching_breast / cum_on_breasts。
    _fem_g = P.get("female_present_genders") or ["female", "gynomorph", "futa"]
    _any_breast = ((_a_form != "feral" and ga in _fem_g)
                   or (_b_form != "feral" and gb in _fem_g))
    _any_vulva = receiver in _fem_g
    # ver0.56 A：「关系块」= 配对词 + 跨物种词 + size difference + 角色关系词。
    # 从表头后移到互动段：深度/abdominal_bulge 之后，<gender>_penetrated / _racts / incest / kink 之前。
    # bestiality 时配对关系词换成「anthro on feral / feral on taur / feral on feral」。
    _inter_tag = P["duo_interspecies_tag"]
    if _tw and _ek in ("feral", "bestiality"):
        if _a_form == "feral":
            _inter_tag = P.get("duo_bestiality_feral_relation_tag") or "feral on feral"
        elif _a_form == "taur":
            _inter_tag = P.get("duo_bestiality_taur_relation_tag") or "feral on taur"
        else:
            _inter_tag = P.get("duo_bestiality_relation_tag") or "anthro on feral"
    _rel_block = [P["duo_pair_tags"][rel], _inter_tag, "size difference"] + list(_role_tail)
    # hips → butt → thighs 是通用体型尺寸（SFW/NSFW 都抽，A 侧 larger），顺序 hips → butt → thighs。
    # 全局只允许一个 gigantic：primary 已是 gigantic 时其余最多 big；后续也不允许再出 gigantic。
    _big_size = ("gigantic", "hyper")
    _extra_giant = nsfw and (_pen_word.startswith(_big_size) or _br_word.startswith(_big_size))

    def _extra_word(pool_key):
        nonlocal _extra_giant
        pool = {k: v for k, v in (P.get(pool_key) or {}).items() if k}
        if _extra_giant:
            pool = {k: v for k, v in pool.items()
                    if not k.startswith(("gigantic_", "hyper_"))}
        if not pool:
            return ""
        w = _wpick(rng, pool)
        if w and w.startswith("gigantic_"):
            _extra_giant = True
        return w

    for _pk, _pp in (
        ("hips_size_weights", "duo_extra_size_hips_prob"),
        ("butt_size_weights", "duo_extra_size_butt_prob"),
        ("thighs_size_weights", "duo_extra_size_thighs_prob"),
    ):
        if _pk == "hips_size_weights" and _a_form == "feral":
            continue
        if _pk == "butt_size_weights" and _a_legless:
            # legless 禁 butt 部件（否则模型补尾巴 / 多一条尾巴 / legless 失效）
            continue
        if _pk == "thighs_size_weights" and (_a_legless or _a_form in ("feral", "taur")):
            # 大腿词：legless 无腿、feral/taur 形态都不出大腿组
            continue
        if rng.random() < P.get(_pp, 0.0):
            _w = _extra_word(_pk)
            if _w:
                a_block.append(_w)

    if nsfw:
        # 器官尺寸：乳房词挂在有胸那位的块上（A 恒 larger，先给 A；B 若也有胸则共用同一档）
        _fem_present = _fem_g
        # 两侧都有胸时只给 A（larger）写一次尺寸词：两个同档词并排会被模型摊平
        if ga in _fem_present:
            a_block.append(_br_word)
            _brd = _wpick(rng, P.get("breast_detail_weights") or {})
            if _brd:
                a_block.append(_brd)
        elif gb in _fem_present and not _b_feral:
            b_block.append(_br_word)
            _brd = _wpick(rng, P.get("breast_detail_weights") or {})
            if _brd:
                b_block.append(_brd)
        # ① 额外部位尺寸：belly 仍属 NSFW 器官（hips/butt/大腿 见上方通用段），balls 给贯穿方。
        # belly 与 muscular 同框会互相抵消（实测 15.5%）：写腹部尺寸时把 A 的体型换成
        # overweight_*（比 slim/muscular 更贴合大肚子），避免两个词打架
        if rng.random() < P.get("duo_extra_size_belly_prob", 0.0):
            _w = _extra_word("belly_size_weights")
            if _w:
                # muscular + 大肚 = musclegut，不再把体型换掉
                a_block.append(_w)
        if _a_legless or _a_form in ("feral", "taur"):
            # feral / taur / legless 不出大腿组
            _tdrop = {"thin_thighs", "thick_thighs", "huge_thighs", "hyper_thighs"}
            a_block = [w for w in a_block if w not in _tdrop]
        if _b_legless or _b_form in ("feral", "taur"):
            _tdrop = {"thin_thighs", "thick_thighs", "huge_thighs", "hyper_thighs"}
            b_block = [w for w in b_block if w not in _tdrop]
        if giver in (P.get("duo_organ_penis_genders") or ["male", "gynomorph"]):
            _bblk = a_block if giver_side == "a" else b_block
            if rng.random() < P.get("duo_extra_size_balls_prob", 0.0):
                _w = _extra_word("balls_size_weights")
                if _w:
                    _bblk.append(_w)
            _bdd = _wpick(rng, P.get("balls_detail_weights") or {})
            if _bdd:
                _bblk.append(_bdd)
        # ④ imminent sex：只写「即将插入/抵着」的 prodding 状态，不写深度
        # ⑤ 器官词：贯穿方给 penis，受体按部位给 vulva / anus（批次五）
        # 2026-12-12 接前置门：按贯穿方/受体的性别与类群出
        # humanoid_* / canine_penis / canine_vulva / AC 等；鳞类与鸟类只有单一泄殖腔，
        # 写 cloaca + cloacal_penetration（关系词 penis_in_cloaca）。
        _giver_penis = giver in (P.get("duo_organ_penis_genders") or ["male", "gynomorph"])
        _rcv_vulva = receiver in (P.get("female_present_genders") or [])
        _oral = P.get("duo_oral_tag", "oral")
        _rim = P.get("duo_rimming_tag", "rimming")
        _cloa = P.get("duo_cloacal_site_tag") or "cloacal_penetration"
        _grp_a = (a_row.get("类群") or "").strip()
        _grp_b = (b_row.get("类群") or "").strip()
        _giv_grp = _grp_a if giver_side == "a" else _grp_b
        _rcv_grp = _grp_a if receiver_side == "a" else _grp_b
        _giv_form = _a_form if giver_side == "a" else _b_form
        _rcv_form = _a_form if receiver_side == "a" else _b_form
        _rcv_sp = ((a_row if receiver_side == "a" else b_row).get("_v") or "").strip().lower()
        _rcv_cloaca = _a_cloaca if receiver_side == "a" else _b_cloaca
        if _rcv_cloaca and site not in (_oral, _rim):
            # cloaca 受体没有独立肛门；原来的 anal/vaginal 部位一律改成 cloacal。
            site = _cloa
        _pen_words = []
        if _giver_penis:
            _pk, _pf = _gated_penis(rng, _giv_grp, _giv_form)
            _pen_words = [_pk]
            if _pk not in (P.get("duo_no_size_penis_kinds") or ["cloaca", "hemipenes"]):
                _pen_words.append(_pen_word)
            _pen_words += _penis_feats(rng, _pk, _pf, _giv_grp)
        _vulva_words = []
        _rel_ok = bool(_pen_words) and _pen_words[0] != "cloaca"   # 泄殖腔不是阴茎，不配 penis_in_* 关系词
        if _rcv_vulva and site not in (_oral, _rim):
            _vulva_kind = _gated_vulva(rng, _rcv_grp, _rcv_form, _rcv_sp)
            if _vulva_kind == "cloaca":
                site = _cloa
            if site.startswith("vaginal") or site == _cloa:
                _vulva_words = [_vulva_kind]
                if _vulva_kind != "cloaca":
                    for _vw, _vpr in (P.get("vulva_branch_probs") or {}).items():
                        if rng.random() < _vpr:
                            _vulva_words.append(_vw)
        # 2026-12-15 修（female/female 双人）：贯穿方没有阴茎时，插入动作必须有道具前置。
        # 默认场景下给贯穿方加 strapon / strapon_harness，互动词用 strapon_in_vagina / strapon_in_ass；
        # vore 会整体改写互动词、tentacles 自带触手贯穿，这两种不叠 strapon。
        _strapon = (not _giver_penis
                    and site in ("vaginal_penetration", "anal_penetration", _cloa)
                    and _ek not in ("vore", "tentacles", "goo"))
        if _strapon:
            _stblk = a_block if giver_side == "a" else b_block
            for _st in (P.get("duo_strapon_tags") or ["strapon", "strapon_harness"]):
                if _st and _st not in _stblk:
                    _stblk.append(_st)

        def _add(words):
            for w in words:
                if w and w not in inter:
                    inter.append(w)

        if rng.random() < P.get("duo_imminent_prob", 0.0):
            inter = [position] + list(P.get("duo_imminent_tags") or [])
            ex = [w for w in (P.get("duo_imminent_extras") or [])
                  if _giver_penis or "penis" not in w]
            if _rcv_cloaca:
                ex = [w for w in (_to_cloaca_tag(x) for x in ex) if w]
            if ex and rng.random() < P.get("duo_imminent_extra_prob", 0.0):
                inter.append(_hot_choice(rng, ex, "action"))
            if _giver_penis:
                _add(_pen_words)
            elif _strapon:
                _st_act = P.get("duo_strapon_act_tag") or "strapon_sex"
                if _st_act:
                    _add([_st_act])
            _add(_rel_block)
        else:
            if _strapon:
                _st_sites = P.get("duo_strapon_site_tags") or {
                    "vaginal": "strapon_in_vagina", "anal": "strapon_in_ass",
                    "cloaca": "strapon_in_cloaca"}
                _st_key = ("vaginal" if site.startswith("vaginal")
                           else ("cloaca" if site == _cloa else "anal"))
                inter = [position, _st_sites.get(_st_key, site)]
            else:
                _site_word = site
                if site == _rim and _rcv_cloaca:
                    _site_word = P.get("duo_cloacalingus_tag") or "cloacalingus"
                inter = [position, _site_word]
            # 口部性行为按贯穿方能力出动作词（阴茎→fellatio 族，外阴→cunnilingus 族）
            if site == _oral and rng.random() < P.get("duo_oral_action_prob", 1.0):
                if _rel_ok:
                    _oa = _wpick(rng, P.get("duo_oral_penis_weights") or {})
                elif giver in (P.get("female_present_genders") or []):
                    _oa = _wpick(rng, P.get("duo_oral_vulva_weights") or {})
                else:
                    _oa = ""
                if _oa:
                    _add([_oa])
            if site not in (_oral, _rim) and _giver_penis:
                _add(_pen_words)
            if site in (_oral, _rim):
                if site != _oral and not _rcv_cloaca:
                    _add([_anus_word])
            elif site.startswith("anal"):
                _add([_anus_word])
            elif site == _cloa or site.startswith("vaginal"):
                _add(_vulva_words)
            if _rel_ok and site.startswith("anal"):
                _add([P.get("duo_relation_anal_tag", "penis_in_ass")])
            elif _rel_ok and (site == _cloa or site.startswith("vaginal")):
                _add([P.get("duo_relation_cloacal_tag", "penis_in_cloaca") if site == _cloa
                      else P.get("duo_relation_vaginal_tag", "penis_in_vagina")])
            if site not in (_oral, P.get("duo_rimming_tag", "rimming")):
                if rng.random() < P.get("duo_depth_prob", P.get("duo_deep_prob", 0.0)):
                    inter.append(_depth(rng))
                if ("deep_penetration" in inter
                        and rng.random() < P.get("penetration_bulge_prob", 0.15)):
                    inter.append(P.get("vore_belly_tag") or "abdominal_bulge")
            _add(_rel_block)
            _racts = list(role.get("acts") or [])
            # 只给 smaller_penetrated / larger_penetrated 时，模型分不清被插入方性别；
            # 在前面补一个受体性别的 <gender>_penetrated（male_penetrated / female_penetrated / ...）。
            if any(a in ("smaller_penetrated", "larger_penetrated") for a in _racts):
                _gpen = "%s_penetrated" % (P.get("duo_size_words", {}).get(receiver) or receiver)
                if _gpen not in inter:
                    inter.append(_gpen)
            inter += _racts
        # 气液：双人也走单人规则；仅 NSFW；5% excessive 升级
        _fl = []
        if rng.random() < P.get("nsfw_fluid_prob", 0.0):
            _fl = _fluid_pool(rng, site=site, has_penis=_giver_penis,
                              has_vulva=bool(_vulva_words) or _any_vulva,
                              has_breast=_any_breast)
        if _fl and rng.random() < P.get("fluid_umbrella_prob", 0.0):
            _fl = [_fluid_umbrella(rng, _fl[0])]
        # ③ 双人主题：主题键在组块前已抽好（bestiality 需要先定 B 侧形态）。
        # bestiality 为双人专用，B 侧 feral（wiki feral.md 的 anthro_on_feral 谱系）。
        if _tw:
            if _ek == "tentacles":
                # 2026-12-15 修：与单人共用细节包；两方任意一方有外阴即可用阴道部位
                _tp_vg = P.get("pov_vulva_genders") or ["female", "futa"]
                _tp_pg = set(P.get("duo_organ_penis_genders") or ["male", "gynomorph"]) | {"futa"}
                _tp_genders = (giver, receiver, ga, gb)
                _has_v = any((g in _tp_vg) for g in _tp_genders) or bool(_vulva_words)
                for _tx in _tentacle_nsfw_pack(rng, has_vulva=_has_v,
                                               has_breast=_any_breast,
                                               has_penis=bool(nsfw and any((g in _tp_pg) for g in _tp_genders)),
                                               cloaca=_a_cloaca or _b_cloaca,
                                               legless=_a_legless or _b_legless):
                    if _tx and _tx not in inter:
                        inter.append(_tx)
            elif _ek in ("feral", "bestiality"):
                # 核心：bestiality 伞词；配对关系词在关系块里替换（见 _inter_tag）
                for _bt in (P.get("duo_bestiality_core_tags") or ["bestiality"]):
                    if _bt and _bt not in inter:
                        inter.append(_bt)
                if rng.random() < P.get("duo_bestiality_focus_prob", 0.75):
                    _bf = P.get("duo_bestiality_focus_tag") or "feral_focus"
                    if _bf and _bf not in inter:
                        inter.append(_bf)
                # 配件：按 B 侧角色给「feral 被贯穿/贯穿」证据词（口部/rimming 由后处理剔除）
                if receiver_side == "b":
                    _bp = P.get("duo_bestiality_penetrated_tag") or "feral_penetrated"
                elif giver_side == "b":
                    _bp = P.get("duo_bestiality_penetrating_tag") or "feral_penetrating"
                else:
                    _bp = ""
                if _bp and _bp not in inter:
                    inter.append(_bp)
            elif _ek == "vore":
                # 双人 vore 也不出 blood；血液只走普通液体槽。
                _fl = [w for w in _fl
                       if "blood" not in w and w != "bleeding"]
                # 双人 vore 只做 imminent 阶段——口部含住对方头部/上身，
                # 不写吞入后的腹围、深度、插入关系；镜头给 mouth shot。
                inter = [P.get("duo_vore_tag") or "imminent_oral_vore",
                         P.get("duo_vore_head_tag") or "head_in_mouth"]
                if rng.random() < P.get("duo_vore_mawplay_prob", 0.5):
                    inter.append(P.get("duo_vore_mawplay_tag") or "mawplay")
                if rng.random() < P.get("duo_vore_shot_prob", 0.7):
                    inter.append(P.get("duo_vore_shot_tag") or "mouth_shot")
                elif P.get("duo_vore_mawplay_tag") not in inter:
                    inter.append(P.get("duo_vore_mawplay_tag") or "mawplay")
                inter += list(P.get("duo_vore_predator_tags") or ["open_mouth", "tongue"])
                if rng.random() < P.get("duo_vore_prey_tremble_prob", 0.4):
                    inter.append("trembling")
                # vore 风味分流：soft / hard / gore 各带自己的口部证据词
                _fw = _wpick(rng, P.get("duo_vore_flavor_weights") or {})
                for _ft in ((P.get("duo_vore_flavor_tags") or {}).get(_fw) or []):
                    if _ft and _ft not in inter:
                        inter.append(_ft)
                _add(_rel_block)
                _fl = ["saliva"] if rng.random() < P.get("duo_vore_saliva_prob", 0.7) else []
            elif _ek == "incest":
                # incest (lore) 双人主战场——核心关系词 + 可选 mommy/daddy kink；
                # hint 强制时写字面 incest 供主题门逐字核对，自然命中走 lore 词表。
                # 补关系细支（父女/母子/兄妹…），hint 时强制带一个关系词与一个 kink。
                _core = ("incest" if theme_hint == "incest"
                         else _wpick(rng, P.get("duo_incest_tags") or {}))
                if _core and _core not in inter:
                    inter.append(_core)
                _rel = _wpick(rng, P.get("duo_incest_relation_tags") or {})
                if _rel and _rel not in inter:
                    inter.append(_rel)
                if theme_hint == "incest" or rng.random() < P.get("duo_incest_kink_prob", 0.55):
                    _lk = []
                    if "female" in (ga, gb):
                        _lk.append("mommy_kink")
                    if "male" in (ga, gb):
                        _lk.append("daddy_kink")
                    if _lk:
                        _ik = rng.choice(_lk)
                        if _ik not in inter:
                            inter.append(_ik)
            elif _ek == "lgbt" and rel in ("male_male", "female_female"):
                # 双人 MxM 只留 gay_couple、FxF 只留 lesbian_couple；
                # 主题设「必须」时补 homosexual（不再输出 lgbt）。
                _lgd = P.get("duo_lgbt_tags") or {}
                _lpool = _lgd.get(rel) or _lgd.get("default") or {}
                _lt = _wpick(rng, _lpool)
                if _lt and _lt not in inter:
                    inter.append(_lt)
                if theme_hint == "lgbt" and "homosexual" not in inter:
                    inter.append("homosexual")
            # 双人 tentacle/goo 同样强制液体槽
            if _ek in ("tentacles", "goo") and not _fl:
                _fl = _fluid_pool(rng, site=site, has_penis=_giver_penis,
                                  has_vulva=bool(_vulva_words) or _any_vulva,
                                  has_breast=_any_breast)
        inter += list(P.get("duo_interaction_nsfw") or [])
        if _tw and _ek == "vore":
            # 口部 imminent 与性交词互斥：剔除插入/深度/性交状态词
            _drop = {"heavy thrusting", "aroused", "panting", "touching_butt",
                     "holding_belly", "hand_on_penis", "penis_in_ass", "penis_in_vagina"}
            inter = [w for w in inter
                     if w not in _drop
                     and "penetration" not in w
                     and not w.endswith("penetrated")
                     and w not in ("shallow_penetration", "deep_penetration")]
        if site == P.get("duo_rimming_tag", "rimming"):
            inter = [w for w in inter if w not in ("heavy thrusting", "aroused")
                     and not w.endswith("penetrated") and "penis" not in w]
            inter.append("licking")
    else:
        # 双人 SFW 抽一个亲密动作（抱/亲/舔），smile 再按概率补
        _pool = list(P.get("duo_interaction_sfw") or [])
        _one = rng.choice(_pool) if _pool else ""
        inter = [_one] if _one else []
        if rng.random() < P.get("duo_sfw_smile_prob", 0.6):
            inter.append("smile")
        for _w in _rel_block:
            if _w and _w not in inter:
                inter.append(_w)
    _duo_tail = _has_tail(a_sp, a_row) or _has_tail(b_sp, b_row)
    _ev = "" if (_a_form == "feral" and _b_form == "feral") else _effect_word(
        rng, P, nsfw,
        has_breast=_any_breast, has_vulva=_any_vulva,
        has_penis=bool(nsfw and _giver_penis),
        has_tail=_duo_tail)
    if _ev and _ev not in inter:
        inter.append(_ev)
    if not _duo_tail:
        inter = [w for w in inter if "tail" not in str(w).lower()]
    if nsfw and _tw and _ek == "vore":
        _drop2 = {"touching_butt", "holding_belly", "hand_on_penis", "heavy thrusting",
                  "aroused", "panting", "penis_in_ass", "penis_in_vagina"}
        inter = [w for w in inter
                 if w not in _drop2
                 and "penetration" not in w
                 and not w.endswith("penetrated")]
    if _legless_any:
        inter = _strip_legless_acts(rng, inter, fluids=_fl)
    style_key = _pick_style(rng, style_must=style_must, style_allow=style_allow,
                            exclude=("写实",) if (_legless_any
                                                 or _realism_legless_banned(a_sp)
                                                 or _realism_legless_banned(b_sp)) else None)
    style_pair = A.STYLE_PAIRS.get(style_key)
    scene = [w for w in list(th["scene"]) if w not in _BAN_SCENE]
    scene_fg = None
    scene_dlc = False
    scene_indoor = None
    if rng.random() < P.get("scene_dlc_prob", 0.50):
        _sc, _fg, _ind = _build_scene(rng)
        if _sc:
            scene, scene_fg, scene_dlc, scene_indoor = _sc, _fg, True, _ind
    if scene_indoor is None:
        scene_indoor = _scene_is_indoor(scene)
    lp = _light_pos(rng, th, scene_indoor)
    light, light_from_pool = list(th["light"]), False
    if rng.random() < P.get("light_prob", 0.75):
        _l = _build_light(rng, exclude={lp}, indoor=scene_indoor)
        if _l:
            light, light_from_pool = _l, True
    light = _fix_light(light, scene_indoor)
    if scene_fg is not None:
        _loc = set((P.get("light_occluders") or {}).keys())
        light = [w for w in light if (w not in _loc) or (w in scene_fg)]
    light = _filter_indoor(light, scene_indoor)
    if not light:
        if "night" in scene:
            light = ["moonlight"]
        elif scene_indoor is True:
            light = ["window light" if _light_key(lp) != "window light" else "soft_light"]
        else:
            light = ["sunlight"]
    media = list(th.get("media") or [])
    if rng.random() < P.get("media_reroll_prob", 0.30):
        media = _build_media(rng)
    media = _season_filter(scene, media)
    media = media + _build_particle_fx(rng)
    # 双人气体同样等场景定完再抽；火源/户外/雾汽云禁用。
    _gas = []
    if (nsfw and rng.random() < P.get("gas_prob", 0.0)
            and not _gas_conflict(scene, light, [], media, scene_indoor)):
        _gas = _gas_words(rng, True, "rear_view", [])
    _fl = _excessive(rng, _fl + _gas)
    if _a_cloaca or _b_cloaca:
        _fl = [w for w in (_to_cloaca_tag(x) for x in _fl) if w]

    # cloaca 侧/受体互动槽不允许残留 anus/anal 相关标签（含主题与触手追加）。
    if _rcv_cloaca:
        inter = [w for w in (_to_cloaca_tag(x) for x in inter) if w]
    inter = _hot_filter_tags(inter, "action")
    if _a_cloaca:
        a_block = [w for w in (_to_cloaca_tag(x) for x in a_block) if w]
    a_block = _hot_filter_tags(a_block, "action")
    if _b_cloaca:
        b_block = [w for w in (_to_cloaca_tag(x) for x in b_block) if w]
    b_block = _hot_filter_tags(b_block, "action")
    # legless 侧禁 butt 类器官/动作/道具残留（含互动槽兜底）
    if _legless_any:
        inter = [w for w in inter if not _is_butt_tag(w)]
    if _a_legless:
        a_block = [w for w in a_block if not _is_butt_tag(w)]
    if _b_legless:
        b_block = [w for w in b_block if not _is_butt_tag(w)]
    # ver0.57：legless 侧任何槽不得出现腿词 / 下装词。
    if _legless_any:
        _ldrop_d = _legless_drop_words()
        inter = [w for w in inter if not _is_legless_bad_word(w, _ldrop_d)]
        if _a_legless:
            a_block = [w for w in a_block if not _is_legless_bad_word(w, _ldrop_d)]
        if _b_legless:
            b_block = [w for w in b_block if not _is_legless_bad_word(w, _ldrop_d)]
    # 双人池现在不含人类；双侧非人角色的体型/体态词去性别后缀
    # （年龄 older_*/younger_* 与贯穿/动作类标签保留，不改生成 tag 的年龄语义）。
    if a_sp != "human":
        a_block = _strip_build_gender(a_block)
    if b_sp != "human":
        b_block = _strip_build_gender(b_block)
    # G-C：禁 serpentine 时双人 prompt 也做最终总清扫。
    _sweep = _form_deny_sweep_tags(form_deny)
    if _sweep:
        a_block = [w for w in a_block if str(w).strip().lower() not in _sweep]
        b_block = [w for w in b_block if str(w).strip().lower() not in _sweep]
        inter = [w for w in inter if str(w).strip().lower() not in _sweep]
    # ver0.56 A：表头只留 duo / duo focus（+ 数量词）；关系块已移入 BREAK 后的互动段
    head = ",".join([counts, "duo focus"])
    seg1 = head + ",\n" + ",".join(a_block) + ",\n" + ",".join(b_block)
    # ver0.61 批4：双人 prompt 手写装配也必须吃两枚输出开关——
    # 权重大关（WEIGHTS_ENABLED）去光位/限时括号权重语法；前置开（PREPEND_QUALITY）
    # 把 [质量][画师][画风] 三块按原顺序移到主体前，尾部块留在末尾（BREAK 之后）。
    _lead = [A.QUALITY]
    _ar = _artist_anchor(rng, P, style_key, ga, art_forbid)
    if _ar:
        _lead.append(_ar)
    # 双人关系向的 LGBT/骄傲标签：放在既有随机抽取之后，避免改变旧种子的其余输出
    _prp = P.get("duo_pride_prob") or {}
    _pp = _prp.get(rel, _prp.get("default", 0.0))
    if _pp and rng.random() < _pp:
        _ptags = P.get("duo_pride_tags") or {}
        _ppool = _ptags.get(rel) or _ptags.get("default") or {}
        _ptag = _wpick(rng, _ppool)
        if _ptag and _ptag not in inter:
            inter.append(_ptag)
    seg2 = ",".join(inter)
    if style_pair:
        _lead.append(",".join(style_pair))
    _w_on = getattr(A, "WEIGHTS_ENABLED", True)
    _rest = [A.LIGHT_POSITION if _w_on
             else "shaded,%s" % getattr(A, "LIGHT_POSITION_TAG", "backlighting")]
    if media:
        _rest.append("[" + ", ".join(media) + ",::0.35]" if _w_on else ",".join(media))
    tail, seen = [], set()
    for t in scene + light + ["blurred background"]:
        if t in seen:
            continue
        seen.add(t)
        tail.append(t)
    _rest.append(",".join(tail))
    _fl_line = (",\n" + ",".join(_fl)) if _fl else ""
    _break_on = getattr(A, "BREAK_ENABLED", True)
    _bp = "BREAK,\n" if _break_on else ""
    if getattr(A, "PREPEND_QUALITY", False):
        _seq = [b for b in _lead if b] + [seg1]
        if _break_on:
            _seq.append("BREAK")
        _inter_block = seg2 + _fl_line
        if _inter_block:
            _seq.append(_inter_block)
        if _break_on:
            _seq.append("BREAK")
        _tail_block = ",\n".join(_rest)
        if _tail_block:
            _seq.append(_tail_block)
        prompt = ",\n".join(_seq) + ","
    else:
        seg3 = _lead + _rest
        prompt = (seg1 + ",\n" + _bp + seg2 + _fl_line
                  + ",\n" + _bp + ",\n".join(seg3) + ",")

    spec = {
        "数量": [counts, "duo focus"],
        "性别": [ga, gb],
        # 性别字符串会撞（male/male 两边都是 "male"），方向判定要用侧标
        "贯穿方侧": giver_side,
        "受体侧": receiver_side,
        "物种": [a_sp, b_sp],
        "体量": [bulk(a_row), bulk(b_row)],
        "体色": [ca, cb],
        "关系": [P["duo_pair_tags"][rel], _inter_tag]
                + _role_tail,
        "A": a_block,
        "B": b_block,
        "互动": inter,
        "贯穿方": giver if nsfw else None,
        "受体": receiver if nsfw else None,
        "画风": [style_key] if style_key else [],
        "画师": [_ar] if _ar else [],
        "场景": scene,
        "光": light,
        "限时": media,
        "气液": _fl,
    }
    prompt, spec = _cap_super(prompt, spec)
    if verbose:
        print(f"=== seed {seed} · 双人 · {rel} · 主题 {theme_name} ===")
        for k, v in spec.items():
            if v is None:
                print(f"  {k}: -")
            elif isinstance(v, (list, tuple)):
                print(f"  {k}: {', '.join(str(x) for x in v)}")
            else:
                print(f"  {k}: {v}")
        print("\n" + prompt + "\n")
    _d = dict(seed=seed, theme=theme_name, spec=spec, prompt=prompt,
              errors=[], warns=[], nsfw_words=_fl,
              r17={"light_pool": light_from_pool, "fg_occl": False, "media": media, "scene_dlc": scene_dlc})
    return _clean_positions(_d, _pos_banned(_legless_any, solo=False))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int)
    ap.add_argument("--tries", type=int, default=1)
    a = ap.parse_args()
    base = a.seed if a.seed is not None else random.randrange(10 ** 9)
    best = None
    for i in range(a.tries):
        d = design(base + i, verbose=(a.tries == 1 or i == a.tries - 1))
        if best is None or len(d["errors"]) < len(best["errors"]):
            best = d
        if not d["errors"]:
            break
    if a.tries > 1:
        print(f"\n最佳 seed {best['seed']}（{best['theme']}）："
              f"ERROR {len(best['errors'])} / WARN {len(best['warns'])}")
    return 1 if best["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())


# ---------------- R20.2 约束下发（GUI 必须/禁止） ----------------
def _tok(prompt):
    return set(w.strip() for line in prompt.split("\n") for w in line.split(",") if w.strip())


def _toksel(chunk):
    """标签按下划线/连字符再分词，用于安全基线的 token 级禁止。"""
    return set(re.split(r"[_\-\s]+", str(chunk).strip().lower()))


# ---- 全局超级上限：一份 prompt 最多 1 个 gigantic/hyper 尺寸词 ----
def _is_super_token(chunk):
    c = str(chunk).strip()
    if not c or any(ch in c for ch in "()[]{}:"):
        return False
    return bool(_toksel(c) & {"gigantic", "hyper"})


def _super_rank(tok):
    ts = _toksel(tok)
    return 3 if "hyper" in ts else (2 if "gigantic" in ts else 0)


def _vocab_all():
    """当前规则表里出现过的标签集合（用于降档时判断 huge_/big_/裸词是否有效）。"""
    out = set()

    def walk(x):
        if isinstance(x, str):
            for w in re.findall(r"[a-z0-9_]+", x.lower()):
                out.add(w)
        elif isinstance(x, dict):
            for k, v in x.items():
                walk(k)
                walk(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                walk(v)

    walk(P)
    return out


def _downgrade_super(tok, vocab):
    """把超出上限的 super 词降到 super 以下可用的档（huge_/big_/裸词），无则 None。"""
    low = str(tok).strip().lower()
    m = re.match(r"^(?:gigantic|hyper)_(.+)$", low)
    if m:
        rest = m.group(1)
        chain = ["huge_" + rest, "big_" + rest, rest]
    else:
        chain = ["huge", "big"]
    for cand in chain:
        if cand in vocab:
            return cand
    return None


def _cap_super(prompt, spec=None, prefer=None):
    """全局硬上限：一份 prompt 最多 1 个 gigantic/hyper 尺寸词。

    保留优先级：prefer 指定的必须词 > hyper 档 > gigantic 档，同档取先出现者；
    其余逐级降档（huge_/big_/裸词），没有可用降档词就删掉。prompt 与 spec 同步改写。
    """
    if not prompt:
        return prompt, spec
    lines = prompt.split("\n")
    occ = []
    for li, ln in enumerate(lines):
        for ci, raw in enumerate(ln.split(",")):
            if _is_super_token(raw):
                occ.append((li, ci, raw.strip()))
    if len(occ) <= 1:
        return prompt, spec
    _pref = {str(x).strip().lower() for x in (prefer or ())}
    keep_i = None
    if _pref:
        keep_i = next((i for i, o in enumerate(occ) if o[2].lower() in _pref), None)
    if keep_i is None:
        keep_i = max(range(len(occ)), key=lambda i: (_super_rank(occ[i][2]), -i))
    vocab = _vocab_all()
    actions = {}
    for i, (_li, _ci, tok) in enumerate(occ):
        key = tok.lower()
        if i == keep_i:
            actions.setdefault(key, []).append(("keep", None))
        else:
            actions.setdefault(key, []).append(
                ("replace", _downgrade_super(tok, vocab)))
    k = 0
    new_lines = []
    for li, ln in enumerate(lines):
        chunks = ln.split(",")
        out = []
        for ci, raw in enumerate(chunks):
            if k < len(occ) and occ[k][0] == li and occ[k][1] == ci:
                if k == keep_i:
                    out.append(raw)
                else:
                    rep = _downgrade_super(occ[k][2], vocab)
                    if rep:
                        out.append(rep)
                k += 1
            else:
                out.append(raw)
        while out and not out[0].strip():
            out.pop(0)
        while out and not out[-1].strip():
            out.pop()
        new_lines.append(",".join(out))
    prompt2 = "\n".join(new_lines)
    if spec is not None and isinstance(spec, dict):
        todo = {kk: list(vv) for kk, vv in actions.items()}
        for slot, vs in spec.items():
            if not isinstance(vs, list):
                continue
            new_vs = []
            for item in vs:
                if isinstance(item, str) and _is_super_token(item):
                    q = todo.get(item.strip().lower())
                    if q:
                        act, rep = q.pop(0)
                        if act == "keep":
                            new_vs.append(item)
                        elif rep:
                            new_vs.append(rep)
                    else:
                        rep = _downgrade_super(item, vocab)
                        if rep:
                            new_vs.append(rep)
                else:
                    new_vs.append(item)
            spec[slot] = new_vs
    return prompt2, spec


# ---- 性别禁项分类（ver0.54 P0-A，用户 2026-12-14）----
# 整词精确匹配只认得出 `female`；同一性别还有 1girl / mature_female / muscular_female /
# woman 这些写法，禁三性别仍会漏（测试记录：禁了 female 照样出 female 内容）。
# 女性专属解剖词（breast/pussy/vaginal…）在没有女性在场时出现就是 herm 化，单列成解剖类，
# 只在「整个池子已经没有任何 female 呈现性别」时生效，避免误伤仍允许 gynomorph 的配置。
_FEMALE_ID_STEMS = frozenset({
    "female", "1girl", "girl", "girls", "woman", "women", "lady", "ladies",
    "milf", "mother", "daughter", "sister", "niece", "aunt",
})
_MALE_ID_STEMS = frozenset({
    "male", "1boy", "boy", "boys", "man", "men", "father", "son",
    "brother", "uncle", "nephew",
})
_FEMALE_ANATOMY_STEMS = frozenset({
    "breast", "breasts", "pussy", "vulva", "vulvar", "vagina", "vaginal",
    "womb", "uterus", "labia", "clitoris", "clit", "milking", "lactation",
    "tits", "boobs", "cunt", "squirting", "ova", "ovary", "cervix",
})
_FEMALE_ANATOMY_PHRASES = ("camel_toe", "cameltoe", "clitoris", "areola")


def _gender_class_hit(chunk, forbid, anatomy_ban=False):
    """禁项 ∩ 性别类：`female` 连带 1girl/woman/…，`futa` 连带 herm，解剖类按在场性别。"""
    if not forbid and not anatomy_ban:
        return False
    low = str(chunk).strip().lower()
    parts = set(re.split(r"[_\-\s/]+", low))
    if "female" in forbid and (parts & _FEMALE_ID_STEMS):
        return True
    if "male" in forbid and (parts & _MALE_ID_STEMS):
        return True
    if "futa" in forbid and (parts & {"herm", "futanari", "dickgirl"}):
        return True
    if "gynomorph" in forbid and "gynomorph" in parts:
        return True
    if {"futa", "gynomorph"} <= set(forbid) and "intersex" in parts:
        return True
    if anatomy_ban and (parts & _FEMALE_ANATOMY_STEMS
                        or any(p in low for p in _FEMALE_ANATOMY_PHRASES)):
        return True
    return False


def _forbid_hit(chunk, forbid, forbid_tokens, anatomy_ban=False):
    c = str(chunk).strip()
    if c in forbid:
        return True
    # 画师锚以 `by <name>` 进 prompt；forbid 里是裸画师名（树叶子），
    # 不做前缀剥离的话禁了画师也命中不了（2026-12-15 修）。
    if c[:3].lower() == "by " and c[3:].strip() in forbid:
        return True
    if forbid_tokens and (_toksel(c) & forbid_tokens):
        return True
    return _gender_class_hit(c, forbid, anatomy_ban)


def _vocab_sets():
    light = set(P.get("light_positions") or {})
    media = set(P.get("media_only_words") or [])
    for _pool in (P.get("media_pools") or {}).values():
        media.update(_pool or [])
    media.update((P.get("particle_fx_weights") or {}).keys())
    media.update(P.get("decor") or [])
    scene = set()
    try:
        bank = _load_scene_bank() or {}
        for cat in (bank.get("categories") or {}).values():
            for k in ("spaces", "grounds", "anchors"):
                scene.update(cat.get(k) or [])
        scene.update(bank.get("env") or [])
    except Exception:
        pass
    for _th in (THEMES or {}).values():
        if isinstance(_th, dict):
            scene.update(_th.get("scene") or [])
            media.update(_th.get("media") or [])
    return light, media, scene


def _light_slot_words():
    """ver0.60 r5：光槽（light）实际会出现的词集合——区别于光位（light_positions）。"""
    out = set()
    for _k in ("light_sources", "light_intensities", "light_qualities",
               "light_directions", "light_occluders"):
        out.update(str(x).strip().lower() for x in (P.get(_k) or ()))
    out.update(("overcast", "daylight", "god rays"))
    return out


def _light_pos_norm(w):
    """把词归一到 light_positions 的 canonical 键；不在光位池则返回 None（ver0.60 r5）。
    只做字面匹配（空格归一）：soft_light/rim_light 是光槽词，soft lighting/rim light 才是光位词。"""
    _ws = re.sub(r"\s+", " ", str(w or "").strip().lower())
    for _k in (P.get("light_positions") or {}):
        if re.sub(r"\s+", " ", str(_k).strip().lower()) == _ws:
            return _k
    return None


def _word_slot_map():
    """ver0.60 r5：must 补词写回 spec 用——词（lower）→ 槽名。"""
    m = {}

    def _flat(v):
        if isinstance(v, dict):
            out = [str(x) for x in v.keys()]
            for vv in v.values():
                out.extend(_flat(vv))
            return out
        if isinstance(v, (list, tuple, set)):
            out = []
            for x in v:
                out.extend(_flat(x))
            return out
        if isinstance(v, str):
            return [v]
        return []

    def _add(slot, *vals):
        for v in vals:
            for x in _flat(v):
                xs = x.strip().lower()
                if xs and xs not in m:
                    m[xs] = slot

    _add("服装", _cloth_vocab())
    _add("视线", P.get("gaze_tags"), {"looking at viewer"})
    _add("光位", P.get("light_positions"))
    _add("光", P.get("light_sources"), P.get("light_intensities"), P.get("light_qualities"),
         P.get("light_directions"), P.get("light_occluders"), P.get("light_src"),
         P.get("light_only_words"), P.get("night_light_words"),
         ["overcast", "daylight", "god rays", "sunlight", "sunrise", "sunset", "moonlight"])
    try:
        _bank = _load_scene_bank() or {}
        for _cat in (_bank.get("categories") or {}).values():
            for _kk in ("spaces", "grounds", "anchors"):
                _add("场景", _cat.get(_kk))
        _add("前景", [_c.get("fg") for _c in (_bank.get("categories") or {}).values()])
        _add("场景", _bank.get("env"))
    except Exception:
        pass
    for _slot_t, _fld in (("动作", "act"), ("场景", "scene"), ("服装", "cloth"),
                          ("光", "light"), ("限时", "media")):
        _add(_slot_t, [x for _t in (THEMES or {}).values() if isinstance(_t, dict)
                       for x in (_t.get(_fld) or [])])
    _add("状态", [w for w in (P.get("state_ok") or ()) if not str(w).startswith("after_")],
         [w for w in (P.get("state_nsfw_only") or ()) if not str(w).startswith("after_")])
    _add("气液", P.get("fluids_genital_weights"), P.get("fluids_bodily_weights"),
         P.get("gas_tags"), P.get("fluids"))
    _add("动作", P.get("action_solo_sfw"), P.get("action_solo_nsfw"), P.get("action_solo_masturbation"),
         P.get("action_solo_toy"), P.get("action_solo_present"), P.get("solo_penetration_acts"),
         P.get("solo_bdsm_posture_tags"), P.get("solo_bdsm_tags"), P.get("holding_sfw"),
         P.get("holding_nsfw"), P.get("movement_actions"), P.get("tentacle_nsfw_actions"),
         P.get("solo_tentacle_tags"), P.get("solo_goo_nsfw_tags"), P.get("solo_vore_tags"))
    # ver0.60 r10：after_* 归「动作·行为之后」，不再归状态
    _add("动作", [w for w in (P.get("state_ok") or ()) if str(w).startswith("after_")],
         [w for w in (P.get("state_nsfw_only") or ()) if str(w).startswith("after_")])
    _add("表情", P.get("expression_sfw"), P.get("expression_nsfw"), P.get("expression_tags"),
         P.get("mouth_sfw"), P.get("mouth_nsfw"), P.get("mouth_weights"),
         P.get("mouth_sfw_extra_weights"), P.get("eye_expression_weights"))
    _add("体型", P.get("body_build_male"), P.get("body_build_female"), P.get("body_build_intersex"),
         P.get("body_silhouette_weights"),
         P.get("body_silhouette_female_only"), P.get("body_scale_weights"), P.get("muscle_builds"),
         P.get("muscle_grades"), P.get("muscle_detail_weights"), P.get("fat_grades"),
         P.get("fat_builds"), P.get("fat_detail_weights"), P.get("abs_variants"),
         P.get("pecs_weights"), P.get("moobs_weights"), P.get("butt_size_weights"),
         P.get("butt_detail_weights"), P.get("hips_size_weights"), P.get("hips_detail_weights"),
         P.get("thighs_size_weights"), P.get("belly_size_weights"), P.get("belly_detail_weights"),
         [x for _v in (P.get("identity_tags") or {}).values()
          for x in (_v if isinstance(_v, (list, tuple)) else [])],
         ["body_musc", "body_fat", "love_handles", "musclegut",
          "obese", "morbidly_obese", "slightly_chubby"])
    _add("器官",
         P.get("organ_noun"),
         P.get("organs_male"), P.get("organs_female"), P.get("breast_size_weights"),
         P.get("breast_detail_weights"), P.get("areola_words"), P.get("nipple_size_words"),
         P.get("penis_size_weights"), P.get("balls_size_weights"), P.get("balls_detail_weights"),
         P.get("cloaca_vulva_weights"), P.get("anus_state_weights"), P.get("anus_shape_weights"),
         P.get("anus_size_weights"), P.get("areola_color_weights"), P.get("penis_feats_by_kind"),
         P.get("penis_feats_animal"), P.get("penis_feats_canine"), P.get("penis_feats_equine"),
         P.get("penis_feats_feline"), P.get("penis_feats_humanoid"), P.get("organ_state"))
    _add("机位", P.get("camera"))
    _add("景别", P.get("shot"))
    _add("限时", P.get("media_only_words"), P.get("decor"), P.get("media_word_weights"),
         list((P.get("media_pools") or {}).values()),
         list((P.get("particle_fx_weights") or {}).keys()))
    _add("前景", P.get("foreground_occluders"), ["depth of field", "wide dynamic range", "bokeh"])
    _add("画风", P.get("style_pairs"))
    _add("性别", P.get("gender_tags"), P.get("gender_words"))
    _add("年龄", P.get("age_words"))
    _add("物种", [x for _s in (P.get("form_extra_tags") or {}).values()
                  for x in (_s if isinstance(_s, (list, tuple)) else [])],
         [e.get("物种") for e in (P.get("extra_species") or []) if isinstance(e, dict)])
    _add("特征", P.get("pattern_feat"), P.get("non_fur_features"))
    _add("发/眼", P.get("hair_colors"), P.get("eye_colors"), P.get("eye_tags"),
         P.get("hair_styles"), P.get("human_hair_styles"), P.get("hair_len_male"),
         P.get("hair_len_female"), P.get("hair_style_short"), P.get("hair_style_medium"),
         ["slit_pupils"])

    # ver0.62：树补全后，把剩余有来源的池也归槽（survey 实测词）。
    def _vals(v):
        if isinstance(v, dict):
            out = []
            for vv in v.values():
                out.extend(_vals(vv))
            return out
        if isinstance(v, (list, tuple, set)):
            out = []
            for x in v:
                out.extend(_vals(x))
            return out
        if isinstance(v, str):
            return [v]
        return []

    _add("关系", P.get("duo_pair_tags"), P.get("duo_roles"),
         P.get("duo_interspecies_tag"), P.get("duo_bestiality_relation_tag"))
    _add("互动",
         P.get("duo_positions"), P.get("duo_positions_legless"), P.get("duo_positions_taur_feral"),
         P.get("duo_female_bottom_positions"), P.get("duo_rimming_positions"),
         P.get("duo_interaction_sfw"), P.get("duo_interaction_nsfw"),
         P.get("duo_incest_relation_tags"), P.get("duo_incest_tags"), P.get("duo_incest_kink_tags"),
         P.get("duo_penetration_sites"), P.get("duo_strapon_site_tags"),
         P.get("duo_oral_penis_weights"), P.get("duo_oral_tag"), P.get("duo_rimming_tag"),
         P.get("duo_imminent_tags"), P.get("duo_imminent_extras"),
         P.get("duo_lgbt_tags"), P.get("duo_cloacal_site_tag"), P.get("duo_cloacalingus_tag"),
         P.get("duo_strapon_act_tag"),
         P.get("duo_relation_anal_tag"), P.get("duo_relation_vaginal_tag"), P.get("duo_relation_cloacal_tag"),
         P.get("duo_vore_tag"), P.get("duo_vore_head_tag"), P.get("duo_vore_mawplay_tag"),
         P.get("duo_vore_shot_tag"), P.get("duo_vore_predator_tags"),
         P.get("duo_bestiality_core_tags"), P.get("duo_bestiality_penetrated_tag"),
         P.get("duo_bestiality_penetrating_tag"), P.get("duo_bestiality_focus_tag"),
         P.get("tentacle_nsfw_wrap"), ["trembling"])
    _add("动作", P.get("action_trait_tags"), P.get("effect_verbs"),
         list((P.get("duo_strapon_site_tags") or {}).keys()),
         list((P.get("tentacle_type_weights") or {}).keys()),
         P.get("tentacle_ovipositor_tags"), P.get("solo_goo_tags"), P.get("vore_imminent_tag"),
         P.get("legless_fallback_acts"), P.get("legless_only_acts"), P.get("penetration_depths"),
         P.get("pov_extra_acts"), P.get("pov_anal_prodding_tag"), P.get("pov_vaginal_prodding_tag"),
         P.get("solo_vore_sub_tags"), P.get("tentacle_restrain_tag"), P.get("pov_oral_prodding_weights"),
         P.get("pov_oral_stage_weights"), P.get("pov_vaginal_cervical_weights"),
         ["anal_prodding", "vaginal_prodding", "cervical_penetration"])
    _add("特征", P.get("struct_feat"), P.get("tentacle_sfw_features"), P.get("tentacle_colors"),
         P.get("hybrid_feature_pool"))
    _add("体色", P.get("body_color_fallback"), P.get("human_skin_tones"))
    _add("器官", _vals(P.get("genitalia_subtype_by_group")),
         _flat(P.get("vulva_branch_probs")), _flat(P.get("breast_branch_probs")),
         _flat(P.get("nsfw_clothed_cue_weights")), P.get("nsfw_clothed_cues_male_base"),
         P.get("foreskin_words"), _flat(P.get("penis_kind_weights")), P.get("vore_belly_tag"),
         _flat(P.get("penis_animal_by_group")),
         ["featureless_crotch", "crotch_tuft",
          "anatomically_correct_genitalia", "anatomically_correct_penis",
          "anatomically_correct_vulva", "animal_genitalia", "humanoid_genitalia"])
    _add("体型", _vals(P.get("feral_build_map")), _vals(P.get("taur_build_map")), ["small_waist"])
    _add("年龄", _vals(P.get("age_word_by_gender")), ["older_male", "older_female"])
    _add("性别", _flat(P.get("lgbt_solo_tags")))
    _add("表情", _vals(P.get("mouth_extra")), _vals(P.get("mouth_variants")))
    _add("场景", ["moon"])
    _add("数量", P.get("duo_count_tag"), ["duo focus", "solo"])
    _add("服装", P.get("solo_bdsm_accessories"), P.get("duo_strapon_tags"))
    _add("气液", _vals(P.get("excessive_fluid_map")), P.get("fluid_umbrellas"))
    _add("状态", list(GLISTEN_W))
    # ---- 第二波：代码拼出来的词 + 泄殖腔映射 + 剩余池 ----
    _add("体色", ["%s_%s" % (_h, _s) for _s in (P.get("surfaces") or ())
                  for _h in (P.get("surface_hues") or ())])
    _add("特征", ["wings", "hooves"], P.get("body_hair_status_tags"),
         P.get("optics"), P.get("human_races"))
    _add("器官", ["humanoid_vulva", "erect_nipples", "areola", "tenting", "clitoris"],
         _flat(list((P.get("genitalia_kind_by_form") or {}).values())))
    _add("POV", P.get("pov_gate_subbranches"), P.get("pov_camera"),
         P.get("pov_pair_by_role"), P.get("pov_pair_by_role_feral"),
         P.get("pov_role_by_gender"), P.get("pov_viewer_gender"),
         P.get("pov_age_weight"), P.get("pov_interspecies_tag"),
         P.get("pov_pair_default"), P.get("pov_pair_anthro"),
         P.get("pov_oral_umbrella_tag"), P.get("pov_extra_acts"),
         P.get("pov_views"),
         ["%s_penetrating_%s" % (_g, _v)
          for _g in ("male", "female", "gynomorph", "herm")
          for _v in ("male", "female", "gynomorph", "herm")])
    _add("动作", ["tentacle_in_vagina", "tentacle_in_anus", "tentacle_in_mouth",
                  "tentacle_in_cloaca", "spread_cloaca", "presenting_cloaca",
                  "cloacal_masturbation", "cloacal_penetration", "cloacal_prodding"])
    _add("互动", ["size difference", "feral on feral", "feral on taur"])
    _add("状态", ["clothed"])
    _add("物种", ["bipedal_feral", "quadruped"])
    _add("体型", ["butt"])
    _add("数量", P.get("count_tags_deprecated"))
    _add("限时", P.get("wet_weather_tags"))
    _sz = list((P.get("duo_size_words") or {}).values()) or ["male", "female", "gynomorph", "herm"]
    _add("POV", ["larger_" + _s for _s in _sz], ["smaller_" + _s for _s in _sz])
    _add("A", ["larger " + _s for _s in _sz],
         [P.get("duo_taur_size_word") or "larger_taur",
          P.get("duo_feral_size_word") or "larger_feral"])
    _add("B", ["smaller " + _s for _s in _sz],
         [P.get("duo_bestiality_size_word") or "smaller_feral"])
    _add("互动", ["%s_penetrated" % _s for _s in _sz])
    for _fa in (P.get("duo_force_age") or {}).values():
        if isinstance(_fa, dict):
            _add("A", [_fa["a"]] if _fa.get("a") else [])
            _add("B", [_fa["b"]] if _fa.get("b") else [])
    for _k, _v in (globals().get("_CLOACA_TAG_MAP") or {}).items():
        _s = m.get(str(_k).lower())
        if _s and str(_v).lower() not in m:
            m[str(_v).lower()] = _s
    # ---- 第三波：剩余硬编码词 ----
    _add("动作", ["anal_knotting", "cloacal_knotting", "dildo_in_cloaca", "tail_in_cloaca",
                  "strapon_fellatio", "from_behind_position", "oral_penetration"],
         P.get("pov_strapon_oral_tag"))
    _add("气液", ["cum_from_cloaca"])
    _add("物种", ["anthro", "furry", "pokemon"], list(_TAUR_BRIDGE.values()))
    return m


def _sync_spec_repair(spec, injected, removed):
    """ver0.60 r5：把 _repair_prompt 的加词/删词写回 spec。
    之后 tag_sources.apply_result 或任何从 spec 重拼 prompt 的路径都不会把禁词复活、把 must 丢掉。"""
    if not isinstance(spec, dict):
        return spec
    _rem = {str(x).strip().lower() for x in (removed or ()) if str(x).strip()}
    _lp_keys = set(P.get("light_positions") or {})
    _lp_norms = {_light_key(k) for k in _lp_keys}
    if _rem:
        _lp_hit = False
        for _k, _vs in list(spec.items()):
            if not isinstance(_vs, list):
                continue
            _nv = []
            for _x in _vs:
                _xs = str(_x).strip()
                if _xs.lower() in _rem or _xs in _rem:
                    if _light_key(_xs) in _lp_norms:
                        _lp_hit = True
                    continue
                _nv.append(_x)
            if len(_nv) != len(_vs):
                spec[_k] = _nv
        if _lp_hit and not spec.get("光位"):
            spec["光位"] = ["off"]
    if injected:
        _slotmap = _word_slot_map()
        for _w in sorted(set(str(x).strip() for x in injected if str(x).strip())):
            _wl = _w.lower()
            _done = False
            for _vs in spec.values():
                if isinstance(_vs, list) and any(str(x).strip().lower() == _wl for x in _vs):
                    _done = True
                    break
            if _done:
                continue
            _lpn = _light_pos_norm(_w)
            if _lpn is not None:
                spec["光位"] = [_lpn]
                continue
            _slot = _slotmap.get(_wl)
            if not _slot or _slot == "光位":
                continue
            _tgt = _slot
            if not isinstance(spec.get(_tgt), list):
                for _alt in {"特征": ("体色",), "体色": ("特征",),
                             "互动": ("动作",), "动作": ("互动",),
                             "关系": ("互动", "动作"),
                             "A": ("体型", "特征"), "B": ("体型", "特征")}.get(_slot, ()):
                    if isinstance(spec.get(_alt), list):
                        _tgt = _alt
                        break
            if not isinstance(spec.get(_tgt), list):
                spec[_tgt] = []
            spec[_tgt] = list(spec[_tgt]) + [_w]
    return spec


def _repair_prompt(prompt, must, forbid, forbid_tokens=(), anatomy_ban=False, spec=None):
    lines = prompt.split("\n")
    # ver0.60 r9：PREPEND_QUALITY 开启时首行是 [质量]（其后画师/画风），
    # 主体槽不在 lines[_sid]——修补必须写进主体行，否则 must 词会塞进质量块。
    _sid = 0
    if getattr(A, "PREPEND_QUALITY", False) and lines:
        if isinstance(spec, dict):
            _sid = 1 + (1 if spec.get("画师") else 0) + (1 if spec.get("画风") else 0)
            _sid = max(0, min(_sid, len(lines) - 1))
        else:
            _sid = next((_i for _i, _ln in enumerate(lines)
                         if any(x.strip() in ("solo", "duo", "duo focus") for x in _ln.split(","))), 0)
    removed = []
    # ver0.60 r5：先处理括号修饰（光位 `(shaded, x:0.55)` / 限时 `[deco,::0.35]`），
    # 再按普通逗号删禁词——否则 forbid backlighting / particles 这类词永远删不掉。
    _br_re = re.compile(r"\([^()]*:0\.55\)|\[[^\[\]]*::0\.35\]")

    def _br_clean(mt):
        raw = mt.group(0)
        if raw.startswith("("):
            parts = [p.strip() for p in raw[1:-1].split(",") if p.strip()]
            if len(parts) < 2:
                return raw
            lp0 = re.sub(r":\d+(?:\.\d+)?$", "", parts[-1]).strip()
            if lp0 and _forbid_hit(lp0, forbid, forbid_tokens, anatomy_ban):
                removed.append(lp0)
                return ""
            return raw
        parts = [p.strip() for p in raw[1:-1].split(",")]
        tail = parts[-1] if parts and parts[-1] else "::0.35"
        kept = []
        for t in parts[:-1]:
            if not t:
                continue
            if _forbid_hit(t, forbid, forbid_tokens, anatomy_ban):
                removed.append(t)
            else:
                kept.append(t)
        if not kept:
            return ""
        return "[" + ", ".join(kept) + "," + tail + "]"

    for i in range(len(lines)):
        lines[i] = _br_re.sub(_br_clean, lines[i])
    for i, ln in enumerate(lines):
        keep = []
        for p in ln.split(","):
            if _forbid_hit(p, forbid, forbid_tokens, anatomy_ban):
                removed.append(p.strip())
                continue
            keep.append(p)
        lines[i] = ",".join(keep)
    light_pos, media, scene = _vocab_sets()
    light_slot = _light_slot_words()
    _slotmap = _word_slot_map()
    injected = []
    for w in sorted(must):
        if any(w == x.strip() for ln in lines for x in ln.split(",")):
            continue
        _tlw = str(w).strip().lower()
        _vslot = _view_slot_of(w)
        if _vslot and lines:
            _toks0 = [x.strip() for x in lines[_sid].split(",") if x.strip()]
            _pos = _view_insert_pos(_toks0, _vslot, spec or {})
            _toks0.insert(_pos, w)
            lines[_sid] = ",".join(_toks0) + ","
            injected.append(w)
            continue
        if lines and spec is not None and _tlw in (set((P.get("gaze_tags") or {}).keys()) | {"looking at viewer"}):
            # ver0.57：eye_roll 并入视线池；缺失的视线词补进视线槽
            _toks0 = [x.strip() for x in lines[_sid].split(",") if x.strip()]
            _pos = _slot_insert_pos(_toks0, "视线", spec)
            _pos = len(_toks0) if _pos is None else _pos
            _toks0.insert(_pos, w)
            lines[_sid] = ",".join(_toks0) + ","
            injected.append(w)
            continue
        if lines and spec is not None and _tlw in _cloth_vocab():
            # ver0.57：补进服装槽（在器官槽之前），不再一律追加到行末
            _toks0 = [x.strip() for x in lines[_sid].split(",") if x.strip()]
            _pos = _slot_insert_pos(_toks0, "服装", spec)
            _pos = len(_toks0) if _pos is None else _pos
            _toks0.insert(_pos, w)
            lines[_sid] = ",".join(_toks0) + ","
            injected.append(w)
            continue
        # ver0.60 r5：光位词补进 `(shaded, x:0.55)` 括号位（进 光位槽，不进 光 槽）
        _lpn = _light_pos_norm(w)
        if lines and _lpn is not None:
            _w_on = getattr(A, "WEIGHTS_ENABLED", True)
            _hit = False
            for _li, _ln in enumerate(lines):
                if _w_on:
                    _m = re.search(r"\(shaded,\s*[^()]*:0\.55\)", _ln)
                    if _m:
                        lines[_li] = _ln[:_m.start()] + "(shaded, %s:0.55)" % _lpn + _ln[_m.end():]
                        _hit = True
                        break
                else:
                    _m = re.search(r"(shaded,\s*)([^,\n]+)", _ln)
                    if _m:
                        lines[_li] = _ln[:_m.start(2)] + _lpn + _ln[_m.end(2):]
                        _hit = True
                        break
            if not _hit:
                _le = max(i for i, ln in enumerate(lines) if ln.strip())
                _lt = lines[_le].rstrip()
                if _lt.endswith(","):
                    _lt = _lt[:-1]
                if _w_on:
                    lines[_le] = _lt + ",(shaded, %s:0.55)," % _lpn
                else:
                    lines[_le] = _lt + ",shaded,%s," % _lpn
            if spec is not None and isinstance(spec, dict) and "光位" in spec:
                spec["光位"] = [_lpn]
            injected.append(w)
            continue
        _slot = _slotmap.get(_tlw)
        if _slot in ("光", "场景", "限时", "前景") or (w in light_pos or w in scene or w in light_slot):
            # 场景/光/限时/前景都落在最后一行（装配器实际布局）；光位已在上面处理
            idx = max(i for i, ln in enumerate(lines) if ln.strip())
        elif _slot and lines and spec is not None:
            _toks0 = [x.strip() for x in lines[_sid].split(",") if x.strip()]
            _pos = _slot_insert_pos(_toks0, _slot, spec)
            if _pos is not None:
                _toks0.insert(_pos, w)
                lines[_sid] = ",".join(_toks0) + ","
                injected.append(w)
                continue
            idx = _sid
        elif w in media:
            idx = next((i for i, ln in enumerate(lines) if ln.lstrip().startswith("[")), len(lines) - 1)
        elif w in light_pos or w in scene or w in light_slot:
            idx = max(i for i, ln in enumerate(lines) if ln.strip())
        else:
            idx = _sid
        ln = lines[idx].rstrip()
        if ln.endswith(","):
            ln = ln[:-1]
        lines[idx] = ln + "," + w + ","
        injected.append(w)
    return "\n".join(lines), injected, removed



    lines = prompt.split("\n")
    removed = []
    for i, ln in enumerate(lines):
        keep = []
        for p in ln.split(","):
            if _forbid_hit(p, forbid, forbid_tokens, anatomy_ban):
                removed.append(p.strip())
                continue
            keep.append(p)
        lines[i] = ",".join(keep)
    light, media, scene = _vocab_sets()
    injected = []
    for w in sorted(must):
        if any(w == x.strip() for ln in lines for x in ln.split(",")):
            continue
        _vslot = _view_slot_of(w)
        if _vslot and lines:
            _toks0 = [x.strip() for x in lines[0].split(",") if x.strip()]
            _pos = _view_insert_pos(_toks0, _vslot, spec or {})
            _toks0.insert(_pos, w)
            lines[0] = ",".join(_toks0) + ","
            injected.append(w)
            continue
        if lines and spec is not None and str(w).strip().lower() in (set((P.get("gaze_tags") or {}).keys()) | {"looking at viewer"}):
            # ver0.57：eye_roll 并入视线池；缺失的视线词补进视线槽
            _toks0 = [x.strip() for x in lines[0].split(",") if x.strip()]
            _pos = _slot_insert_pos(_toks0, "视线", spec)
            _pos = len(_toks0) if _pos is None else _pos
            _toks0.insert(_pos, w)
            lines[0] = ",".join(_toks0) + ","
            injected.append(w)
            continue
        if lines and spec is not None and str(w).strip().lower() in _cloth_vocab():
            # ver0.57：补进服装槽（在器官槽之前），不再一律追加到行末
            _toks0 = [x.strip() for x in lines[0].split(",") if x.strip()]
            _pos = _slot_insert_pos(_toks0, "服装", spec)
            _pos = len(_toks0) if _pos is None else _pos
            _toks0.insert(_pos, w)
            lines[0] = ",".join(_toks0) + ","
            injected.append(w)
            continue
        idx = 0
        if w in media:
            idx = next((i for i, ln in enumerate(lines) if ln.lstrip().startswith("[")), len(lines) - 1)
        elif w in light or w in scene:
            # 场景/光词都落在最后一行（装配器实际布局）
            idx = max(i for i, ln in enumerate(lines) if ln.strip())
        ln = lines[idx].rstrip()
        if ln.endswith(","):
            ln = ln[:-1]
        lines[idx] = ln + "," + w + ","
        injected.append(w)
    return "\n".join(lines), injected, removed


def _style_alias_map():
    """画风别名 → STYLE_PAIRS 键。

    约束树里的叶子是中文标签（如「2D 动画」「厚涂」），而 prompt 里写的是
    STYLE_PAIRS 的成对英文 token；键名与标签也不总相同（键 "2D"、标签 "2D 动画"）。
    整词匹配只认 token，所以按别名统一归一到键。
    """
    out = {}
    for k, pair in A.STYLE_PAIRS.items():
        out[str(k).strip().lower()] = k
        for t in pair:
            out[str(t).strip().lower()] = k
    for row in (P.get("style_pairs") or []):
        if not (isinstance(row, (list, tuple)) and len(row) >= 2 and row[0]):
            continue
        label = str(row[0]).strip()
        lk = label.lower()
        key = None
        if lk in out:
            key = out[lk]
        else:
            pair = tuple(str(x).strip().lower() for x in (row[1] or []))
            key = next((k for k, v in A.STYLE_PAIRS.items()
                        if tuple(str(x).strip().lower() for x in v) == pair), None)
            if key is None:
                key = next((k for k in A.STYLE_PAIRS
                            if lk.startswith(str(k).strip().lower())), None)
        if key in A.STYLE_PAIRS:
            out.setdefault(lk, key)
    return out


def _style_plan(must, forbid):
    """把画风别名从 must 里剥离、把被禁画风的成对 token 并进 forbid。

    返回 (must_without_style, forbid_with_style_tokens, style_allow, style_must)。
    """
    amap = _style_alias_map()

    def _sk(x):
        return amap.get(str(x).strip().lower())

    must_styles = {_sk(x) for x in must} - {None}
    forbid_styles = {_sk(x) for x in forbid} - {None}
    must2 = {x for x in must if _sk(x) not in A.STYLE_PAIRS}
    forbid2 = set(forbid)
    for k in forbid_styles:
        forbid2.update(A.STYLE_PAIRS.get(k) or ())
    allow = [k for k in A.STYLE_PAIRS if k not in forbid_styles]
    req = [k for k in allow if k in must_styles]
    return must2, forbid2, allow, req


def _style_realism_forced(style_allow=None, style_must=None):
    """写实画风是否被约束强制（style_must 只要求写实，或允许池只剩写实）。"""
    allowed = [k for k in A.STYLE_PAIRS
               if style_allow is None or k in style_allow]
    if "写实" not in allowed:
        return False
    must = [k for k in allowed if style_must and k in style_must]
    if must:
        return must == ["写实"]
    return allowed == ["写实"]


def _pick_style(rng, style_must=None, style_allow=None, exclude=None):
    """按约束选画风：只在允许池里挑；style_must 与允许池的交集优先。

    exclude：调用方临时排除的画风键（写实画风不出 legless）。
    没有候选（四档全禁）返回 ""，由调用方省略画风段。
    """
    _ex = set(exclude or ())
    allowed = [k for k in A.STYLE_PAIRS
               if (style_allow is None or k in style_allow) and k not in _ex]
    if style_must:
        req = [k for k in allowed if k in style_must]
        if req:
            allowed = req
    if not allowed:
        return ""
    weights = {k: v for k, v in (P.get("style_weights") or {}).items()
               if k in allowed}
    chosen = _wpick(rng, weights)
    if chosen is None:
        chosen = rng.choice(allowed)
    return chosen


def _constrain(fn, seed, verbose, nsfw, constraints):
    must = set(constraints.get("must") or [])
    forbid = set(constraints.get("forbid") or [])
    ft = set(constraints.get("forbid_tokens") or ())
    # J：「必须」组语义 = 该组至少一个（而不是所有叶子都必须）。
    # constraints["must_any"] = [组1, 组2, ...]，每组是候选 token 列表（或 {"any": [...]}）。
    _ma_groups = []
    for _g in (constraints.get("must_any") or []):
        if isinstance(_g, dict):
            _g = (_g.get("any") or _g.get("tags") or _g.get("members")
                  or _g.get("leaves") or [])
        _gs = {str(x).strip() for x in (_g or []) if str(x).strip()}
        if _gs:
            _ma_groups.append(_gs)
    _ma_lower = [{str(x).strip().lower() for x in g} for g in _ma_groups]
    # POV 门：树上的 POV 总开关与细支都是引擎级参数，不当作 prompt token 注入。
    _pov_force = constraints.get("pov")
    if "POV" in forbid:
        _pov_force = False
    elif "POV" in must:
        _pov_force = True
    _pov_must, _pov_forbid = set(), set()
    if _pov_force is not False:
        _pov_must = (must & POV_DETAIL_TAGS) - forbid
        _pov_forbid = forbid & POV_DETAIL_TAGS
        if _pov_must and _pov_force is None:
            _pov_force = True
        if "first_person_view" in forbid:
            _pov_force = False
    _pov_req = _pov_must if _pov_force is not False else set()
    _pov_ban = _pov_forbid if _pov_force is not False else set()
    # ver0.57：POV 必须门强制时（必须 POV / 必须 POV 细支），
    # 结果必须带一个贯穿部位词；设计端 _design_once 已保证，此处再兜一道门（缺则重抽 / 修补）。
    _pov_site_need = bool(nsfw and _pov_force is True)
    _pov_tokens = set(POV_DETAIL_TAGS) | {"POV"}
    must -= _pov_tokens
    forbid -= _pov_tokens
    ft -= _pov_tokens
    # 2026-12-25：机位/视角合并为单槽（dutch_angle 等角度词与主朝向互斥二选一）。
    _cam_keys = set(_view_camera_keys()) | set(_view_aux_keys())
    if _cam_keys:
        must = {_view_norm(t) if _view_slot_of(t) else t for t in must}
        forbid = {_view_norm(t) if _view_slot_of(t) else t for t in forbid}
    _cam_must = {t for t in must if str(t).strip().lower() in _cam_keys}
    _cam_ban = {str(t).strip().lower() for t in forbid
                if str(t).strip().lower() in _cam_keys}
    _cam_ban |= _view_aux_ban_set(forbid)
    _cam_one = _view_pick_priority(_cam_must, P.get("camera") or {})
    must -= _cam_must
    _cam_force = None
    if _cam_one and _cam_one not in _cam_ban:
        _cam_force = _cam_one
        must.add(_cam_one)
    # POV 明确必须时 POV 优先：视角词强制作废并从必须项移除（机位槽为空）
    if _pov_force is True or _pov_req:
        _cam_force = None
        if _cam_one:
            must.discard(_cam_one)
    # 画风约束走选档阶段（树标签与 prompt token 不同名，整词匹配够不着）；2026-12-15 修。
    must, forbid, _style_allow, _style_must = _style_plan(must, forbid)
    # ver0.54 P0-A：先把「还能出现哪些性别」算出来再下发——只做整词检查的话，
    # female 被禁了 futa/gynomorph 仍可能在抽签里胜出，输出里就带 herm 内容。
    _g_all = [g for g in (P.get("solo_gender_weights") or {}) if g]
    _allow = [g for g in _g_all if g not in forbid]
    if set(_allow) >= set(_g_all):
        _allow = None
    _fem = P.get("female_present_genders") or ["female", "gynomorph", "futa"]
    _anatomy_ban = bool(_allow) and not any(g in _fem for g in _allow)
    # 主题门联动：must/forbid 命中额外主题键时，直接控制主题分支，
    # 不再靠 40 个种子碰运气。solo 与 duo 的主题表取并集；incest 是两者共通键。
    _theme_keys = ({k for k in (P.get("solo_extra_weights") or {}) if k}
                   | {k for k in (P.get("duo_theme_weights") or {}) if k})
    # 旧状态里的 goo / bestiality 键归并到新主题名
    _alias = {"goo": "tentacles", "bestiality": "feral"}
    _th = next((_alias.get(t, t) for t in sorted(must)
                if _alias.get(t, t) in _theme_keys), None)
    _tb = {_alias.get(t, t) for t in forbid
           if _alias.get(t, t) in _theme_keys} or None
    if _th == "lgbt":
        # lgbt 主题只作 homosexual 参考，要求词面改用 homosexual。
        must = (must - {"lgbt"}) | {"homosexual"}
    if not nsfw and "incest" in must:
        # ver0.57：incest 是 NSFW 主题，SFW 下不吃 must、不强制
        must = must - {"incest"}
        if _th == "incest":
            _th = next((_alias.get(t, t) for t in sorted(must)
                        if _alias.get(t, t) in _theme_keys), None)
    _fm_c = list(constraints.get("form_must") or ())
    _fd_c = constraints.get("form_deny")
    # 物种门的 must/forbid 交给物种池抽取（提前锁池），不再靠 repair 补标签。
    # 多个物种同时必须时按「多选一」处理（单/双人都不可能同时长成两个物种）。
    _sp_gate = _species_gate_names()
    _sp_must = {t for t in must if str(t).strip().lower() in _sp_gate}
    _sp_forbid = {t for t in forbid if str(t).strip().lower() in _sp_gate}
    _sp_must_l = {str(t).strip().lower() for t in _sp_must}
    _core_must = set(must) - _sp_must
    # ver0.57：legless 被强制（蛇形形态 / naga·lamia 物种）时，
    # must 里的腿词/下装词一律移除（也不允许被修补回正文）；非门内词（lamia / serpentine 等
    # 走 repair 注入的野路子）也强制走 serpentine 形态 + 全槽位清扫（_legless_clean_result）。
    _must_low_c = {str(t).strip().lower() for t in must}
    _legless_req = ("serpentine" in set(_fm_c or ()) or "serpentine" in _must_low_c
                    or any(_forces_serpentine(str(t)) for t in must)
                    or any(_forces_serpentine(str(t)) for t in _sp_must))
    if _legless_req and "serpentine" not in {str(x).strip().lower() for x in (_fm_c or ())}:
        _fm_c = list(_fm_c or []) + ["serpentine"]
    if _legless_req:
        _ldrop_c = _legless_drop_words()
        _core_must = {t for t in _core_must if not _is_legless_bad_word(t, _ldrop_c)}
    # 全局超级上限：must 里点了多个 gigantic/hyper 词时只保留一个（hyper 优先）。
    _sm = [t for t in _core_must if _is_super_token(t)]
    if len(_sm) > 1:
        _keep_sm = max(sorted(_sm), key=_super_rank)
        _core_must -= (set(_sm) - {_keep_sm})
    if _sp_must or _sp_forbid:
        # must 里点了非 serpentine 白名单物种时，既不强制蛇形，也不让随机蛇形漏出。
        # 物种名范围用全量物种门（含低于 posts 门槛的物种），不只自动池。
        _bad_must_sp = any(str(t).strip().lower() in _sp_gate
                           and not _serpentine_allowed(t) for t in _sp_must)
        if _bad_must_sp:
            _fm_c = [x for x in _fm_c if x != "serpentine"]
            _fd_c = sorted(set(_fd_c or ()) | {"serpentine"})
    if _serpentine_banned(_fd_c):
        # G-B：禁 serpentine 时，强制蛇形物种的「必须」不再硬补。
        _sp_must = {t for t in _sp_must if not _forces_serpentine(str(t))}
        _sp_must_l = {str(t).strip().lower() for t in _sp_must}
        _core_must = {t for t in must if str(t).strip().lower() not in _sp_gate}
    # 0.56a：eye_roll 独立槽；必须词命中时强制它出现在「视线」之后。
    _eyr_force = any(str(t).strip().lower() == "eye_roll" for t in must)
    best, best_score = None, -10 ** 9
    for i in range(40):
        s = seed + i * 1000003
        _fd = _fd_c
        _fm = _fm_c
        if fn is _design_once:
            d = fn(s, verbose=verbose, nsfw=nsfw,
                   form_deny=_fd, form_must=_fm,
                   theme_hint=_th, theme_ban=_tb,
                   human_forced=bool(constraints.get("human")),
                   gender_allow=_allow, art_forbid=forbid,
                   style_allow=_style_allow, style_must=_style_must,
                   pov_force=_pov_force,
                   pov_must=_pov_must, pov_forbid=_pov_forbid,
                   eye_roll_force=_eyr_force,
                   species_must=_sp_must or None, species_forbid=_sp_forbid or None,
                   cam_force=_cam_force, cam_ban=_cam_ban)
        else:
            d = fn(s, verbose=verbose, nsfw=nsfw,
                   form_deny=_fd, form_must=_fm,
                   theme_hint=_th, theme_ban=_tb,
                   gender_allow=_allow, art_forbid=forbid,
                   style_allow=_style_allow, style_must=_style_must,
                   species_must=_sp_must or None, species_forbid=_sp_forbid or None)
        toks = _tok(d.get("prompt") or "")
        _tl = {str(t).strip().lower() for t in toks}
        miss = (_core_must - toks) | (_pov_req - toks)
        if _pov_site_need and not (_tl & _POV_SITE_TAGS):
            miss = miss | {"__pov_site__"}
        _sp_ok = (not _sp_must) or any(str(t).strip().lower() in _sp_must_l for t in toks)
        if not _sp_ok:
            miss = miss | {"__species__"}
        _ma_ok = sum(1 for _g in _ma_lower if _g & _tl)
        if _ma_ok < len(_ma_lower):
            miss = miss | {"__must_any_%d__" % _i for _i, _g in enumerate(_ma_lower)
                           if not (_g & _tl)}
        bad = {c for c in toks if _forbid_hit(c, forbid, ft, _anatomy_ban)}
        if _pov_ban:
            bad |= (toks & _pov_ban)
        score = (len((_core_must & toks) | (_pov_req & toks))
                 + len(_sp_must_l & _tl) + _ma_ok) * 2 \
            - len(miss) * 3 - len(bad) * 5
        if not miss and not bad:
            if _legless_req:
                d = _legless_clean_result(d)
            d["constraint"] = {"mode": "natural", "seed_used": s}
            return d
        if score > best_score:
            best_score, best = score, d
    _rep_must = set(_core_must)
    if _sp_must and best is not None:
        _btoks = _tok(best.get("prompt") or "")
        if not any(str(t).strip().lower() in _sp_must_l for t in _btoks):
            _rep_must.add(sorted(_sp_must)[0])
    if _ma_groups and best is not None:
        _btl = {str(t).strip().lower() for t in _tok(best.get("prompt") or "")}
        for _g, _gl in zip(_ma_groups, _ma_lower):
            if not (_gl & _btl):
                _rep_must.add(sorted(_g)[0])
    if _pov_site_need and best is not None:
        _btl = {str(t).strip().lower() for t in _tok(best.get("prompt") or "")}
        if not (_btl & _POV_SITE_TAGS):
            _cand = next((c for c in ("oral_penetration", "anal_penetration",
                                      "vaginal_penetration", "cloacal_penetration")
                          if c not in forbid), "oral_penetration")
            if _cand == "oral_penetration" and "oral" not in forbid:
                _rep_must.add("oral")
            _rep_must.add(_cand)
    pr, inj, rem = _repair_prompt(best.get("prompt") or "", _rep_must, forbid, ft, _anatomy_ban,
                                  spec=best.get("spec"))
    pr, _cap_spec = _cap_super(pr, prefer=_rep_must)
    best["prompt"] = pr
    if fn is _design_once:
        # ver0.60 r5：repair 写回 spec，apply_result 重拼时禁词不复活、must 不丢
        try:
            _sync_spec_repair(best.get("spec"), inj, rem)
        except Exception:
            pass
    best["constraint"] = {"mode": "repaired", "injected": inj, "removed": rem}
    if _legless_req and best is not None:
        best = _legless_clean_result(best)
    if best is not None:
        _tl_p = {str(t).strip().lower() for t in _tok(best.get("prompt") or "")}
        _lg_p = ("legless" in _tl_p) or ("serpentine" in _tl_p)
        best = _clean_positions(best, _pos_banned(_lg_p, solo=(fn is _design_once)))
    return best


def _deep_merge(base, over):
    out = dict(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def design(seed, verbose=True, nsfw=False, constraints=None, params=None):
    global P
    saved = P
    if params:
        P = _deep_merge(saved, params)
    try:
        _fd = (constraints or {}).get("form_deny")
        _fm = (constraints or {}).get("form_must")
        _hf = bool((constraints or {}).get("human"))
        _pov = (constraints or {}).get("pov")
        if constraints and (constraints.get("must") or constraints.get("forbid")
                            or constraints.get("must_any")):
            return _constrain(_design_once, seed, verbose, nsfw, constraints)
        return _design_once(seed, verbose, nsfw, form_deny=_fd, form_must=_fm,
                            human_forced=_hf, pov_force=_pov)
    finally:
        P = saved


def design_duo(seed, verbose=True, nsfw=False, constraints=None, params=None):
    global P
    saved = P
    if params:
        P = _deep_merge(saved, params)
    try:
        _fd = (constraints or {}).get("form_deny")
        _fm = (constraints or {}).get("form_must")
        if constraints and (constraints.get("must") or constraints.get("forbid")
                            or constraints.get("must_any")):
            return _constrain(_design_duo_once, seed, verbose, nsfw, constraints)
        return _design_duo_once(seed, verbose, nsfw, form_deny=_fd, form_must=_fm)
    finally:
        P = saved


