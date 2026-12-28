# -*- coding: utf-8 -*-
"""DHZ 组装器 ver0.5 —— 类别树 / 标签编辑 / 结果 / 结构检查（自适应三栏）。

ver0.4（批准）：
- 左栏全部叶子可双击改名、右键增删；场景/物种分支可加分类；删除先确认。
- 自定义标签写 %APPDATA%\\DHZ\\tag_tree.json，不改包内数据；生成时按权重进词池。
- BREAK 分段可关（ComfyUI 不认 A1111 的 BREAK）。
"""
import copy
import csv
import json
import math
import os
import colorsys
import random
import re
import shutil
import sys
import time
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, simpledialog, ttk
from pathlib import Path

ROOT = Path(os.environ.get("DHZ_ROOT") or Path(__file__).resolve().parent.parent)
sys.path.insert(0, str(ROOT / "src"))

import assemble_random as A  # noqa: E402
import assemble_caption as CAP  # noqa: E402
import tag_sources as TS
import dhz_paths as DP  # noqa: E402
import preset_store as PS  # noqa: E402
import dhz_widgets as W  # noqa: E402
from dhz_i18n import tr, gate_label, sub_label, cat_label, param_label, spec_label, LANG_DEFAULT  # noqa: E402

APP = "DHZ 组装器"
VER = "ver0.62"
FONT_UI = "Microsoft YaHei"
FONT_MONO = "Consolas"

DISCLAIMER = ("本工具仅为提示词分类与拼装工具，不内置任何画师标签，也不包含任何图片或模型。"
              "左栏全部词条可由使用者自行添加、改名、删除；使用者录入的内容、生成的提示词及由此产生的图片，"
              "由使用者自行负责。使用者应自行确认所用模型、平台与素材的许可与使用条款。"
              "本工具不收集、不上传任何数据。")
THEMES = {
    "dark": {"bg": "#0f1115", "panel": "#161a20", "panel2": "#1d222a", "line": "#2a3240",
             "txt": "#e6ebf3", "dim": "#8a94a6", "blue": "#4f8cff", "red": "#e06a75",
             "green": "#4cc38a", "gold": "#d9b45c", "sel": "#1e2a3a",
             "card": "#141922", "border": "#2b3442", "accent": "#58a0ff", "title": "#ffffff"},
    "light": {"bg": "#f4f6fa", "panel": "#ffffff", "panel2": "#eef2f7", "line": "#d8dfe8",
              "txt": "#1b222b", "dim": "#5f6a78", "blue": "#2f6fd0", "red": "#b23b46",
              "green": "#1f8a5a", "gold": "#a8791f", "sel": "#e3edfd",
              "card": "#fbfcfe", "border": "#dde4ee", "accent": "#2f6fd0", "title": "#1b222b"},
}
# ver0.61 批 10：可自定义的界面颜色项（RGB 对话框编辑，按主题分存到 color_overrides）
COLOR_ROLES = ("title", "txt", "dim", "accent", "blue", "green", "gold", "red",
               "bg", "panel", "panel2", "card", "border", "line", "sel")
HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
WALLPAPER_MODES = ("fill", "fit", "center", "stretch", "free")


def _hex_to_rgb(h):
    h = str(h or "").strip().lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    if len(h) != 6:
        return 0, 0, 0
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except Exception:
        return 0, 0, 0


def _rgb_to_hex(r, g, b):
    def _c(v):
        try:
            return max(0, min(255, int(round(float(v)))))
        except Exception:
            return 0
    return "#%02x%02x%02x" % (_c(r), _c(g), _c(b))


def _lc(lang):
    """提示文本拼接用冒号（中英标点不同）。"""
    return ": " if lang == "en" else "："


def _lp(lang, text):
    """括号补充说明（中英括号不同）。"""
    return " (%s)" % text if lang == "en" else "（%s）" % text
STATE_MARK = {"auto": "○", "req": "●", "forb": "✕"}

# ---- ver0.61 批 13：三栏几何纯计算 + Win32 原生移动同步 ----
def _calc_pane_rects(bw, bh, sl, sc, sr, left_w, right_w):
    """按显示状态算三栏在 body 内的矩形（x, y, w, h）。纯 Python，Win32 回调里也用它。"""
    rects = {}
    left_w = int(left_w) if sl else 0
    right_w = int(right_w) if sr else 0
    if sc:
        nsplit = (1 if sl else 0) + (1 if sr else 0)
        avail = bw - 8 * nsplit - (left_w + right_w)
        if avail < 260:
            need = 260 - avail
            can_l = max(0, left_w - 240) if sl else 0
            can_r = max(0, right_w - 280) if sr else 0
            tot = can_l + can_r
            if tot > 0:
                take_l = min(can_l, int(need * can_l / tot) if tot else 0)
                take_r = min(can_r, max(0, need - take_l))
                take_l = min(can_l, max(0, need - take_r))
                left_w -= take_l
                right_w -= take_r
            avail = max(160, bw - 8 * nsplit - (left_w + right_w))
        x = 0
        if sl:
            rects["left"] = (x, 0, left_w, bh)
            x += left_w + 8
        rects["center"] = (x, 0, avail, bh)
        x += avail
        if sr:
            x += 8
            rects["right"] = (x, 0, max(0, bw - x), bh)
    else:
        if sl and sr:
            if left_w + right_w <= bw:
                extra = bw - left_w - right_w
                left_w += extra // 2
                right_w += extra - extra // 2
            else:
                tot = left_w + right_w
                l = max(240, int(bw * left_w / float(tot))) if tot else bw // 2
                left_w = l
                right_w = max(240, bw - l)
            rects["left"] = (0, 0, left_w, bh)
            rects["right"] = (left_w, 0, right_w, bh)
        elif sl:
            rects["left"] = (0, 0, bw, bh)
        elif sr:
            rects["right"] = (0, 0, bw, bh)
    return rects


_W32 = None


def _w32():
    """加载 Win32 API（带签名；仅 Windows）。失败返回 None（退回 Tk 同步）。"""
    global _W32
    if _W32 is not None:
        return _W32 or None
    try:
        if not sys.platform.startswith("win"):
            _W32 = False
            return None
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        u.GetParent.argtypes = [wintypes.HWND]
        u.GetParent.restype = wintypes.HWND
        u.GetTopWindow.argtypes = [wintypes.HWND]
        u.GetTopWindow.restype = wintypes.HWND
        u.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
        u.GetWindow.restype = wintypes.HWND
        u.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        u.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wintypes.UINT]
        u.IsWindowVisible.argtypes = [wintypes.HWND]
        u.IsWindowVisible.restype = ctypes.c_bool
        u.IsIconic.argtypes = [wintypes.HWND]
        u.IsIconic.restype = ctypes.c_bool
        u.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
        u.SetWindowLongPtrW.restype = ctypes.c_void_p
        u.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT,
                                      wintypes.WPARAM, wintypes.LPARAM]
        u.CallWindowProcW.restype = ctypes.c_ssize_t
        _W32 = (ctypes, wintypes, u)
        return _W32
    except Exception:
        _W32 = False
        return None


def _csv_species():
    rows = []
    p = ROOT / "data" / "131_species_pool_v2.csv"
    if not p.exists():
        return rows
    with open(p, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            try:
                sp = (r.get("物种") or "").strip()
                if sp.lower() in A.SPECIES_EXCLUDE:
                    continue
                rows.append((sp, r.get("类群", ""), int(r.get("posts") or 0)))
            except Exception:
                pass
    return rows


def _csv_taxonomy():
    p = ROOT / "data" / "184_species_taxonomy.csv"
    rows = []
    try:
        with open(p, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                sp = (r.get("物种") or "").strip()
                if not sp or sp.lower() in A.SPECIES_EXCLUDE:
                    continue
                try:
                    posts = int(r.get("posts") or 0)
                except Exception:
                    posts = 0
                rows.append(((r.get("门") or "未分类").strip(),
                             (r.get("科") or "未细分").strip(),
                             (r.get("属") or "未细分").strip(), sp, posts))
    except Exception:
        return []
    return rows


def _sum_posts(nodes):
    tot = 0
    for _name, val in nodes:
        if isinstance(val, list):
            tot += _sum_posts(val)
        else:
            tot += int(val or 0)
    return tot


def _blank_species_branches():
    """猪/昆虫/节肢类/软体类只保留分支与细支槽位，不预置具体物种 tag。"""
    p = ROOT / "data" / "185_species_blank_branches.json"
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    br = raw.get("branches") if isinstance(raw, dict) else None
    return br if isinstance(br, dict) else {}


def _build_species_tree(rows):
    tree = {}
    for men, ke, shu, sp, posts in rows:
        if posts <= 0:
            continue
        if sp.strip().lower() in A.SPECIES_EXCLUDE:
            # humanoid 等上位词/排除种不进左栏物种树。
            continue
        if men == '上位词':
            continue
        tree.setdefault(men, {}).setdefault(ke, {}).setdefault(shu, []).append((posts, sp))
    # 空分支骨架：保留门/科/属（细支槽位），不预置叶子；用户可右键添加标签。
    for men, kes in _blank_species_branches().items():
        if not isinstance(kes, dict):
            continue
        for ke, shus in kes.items():
            ke_map = tree.setdefault(men, {}).setdefault(ke, {})
            if isinstance(shus, list):
                for shu in shus:
                    ke_map.setdefault(str(shu), [])
    out = []
    for men, kes in tree.items():
        ke_nodes = []
        for ke, shus in kes.items():
            shu_nodes = []
            for shu, leaves in shus.items():
                leaves.sort(reverse=True)
                shu_nodes.append((shu, [(sp, posts) for posts, sp in leaves]))
            shu_nodes.sort(key=lambda kv: -_sum_posts(kv[1]))
            ke_nodes.append((ke, shu_nodes))
        ke_nodes.sort(key=lambda kv: -_sum_posts(kv[1]))
        out.append((men, ke_nodes))
    out.sort(key=lambda kv: -_sum_posts(kv[1]))
    return out


def build_gates():
    P = A.P
    tax = _csv_taxonomy()
    species_gate = _build_species_tree(tax) if tax else []
    if not species_gate:  # 兜底：旧 131 CSV 按类群
        SP = _csv_species()
        groups = {}
        seen = set()
        for sp, grp, posts in SP:
            if posts <= 0 or sp in seen:
                continue
            seen.add(sp)
            groups.setdefault(grp, []).append((posts, sp))
        for grp, items in sorted(groups.items(), key=lambda kv: -sum(p for p, _ in kv[1])):
            items.sort(reverse=True)
            species_gate.append((grp, [(sp, posts) for posts, sp in items[:40]]))

    def pct(v):
        try:
            return int(round(v * 100)) if v <= 1 else int(round(v))
        except Exception:
            return 0

    theme_children = [(k, pct(v)) for k, v in
                      (P.get("solo_extra_weights") or {}).items()]
    # 品味批量开关：放进主题门，选中后点「必须/禁止」即整组生效。
    # gigantic/hyper 批量作用于体型/器官里含这两个词的叶子；taur/feral 是形态开关，且互斥。
    # goo 已并入 tentacles、bestiality 已并入 feral，不再单列。
    theme_children += [("gigantic/hyper", 0), ("taur", 0), ("feral", 0), ("serpentine", 0)]
    # POV 门移进顶部门类（主题）里，并展开细支（receiving_pov 等）。
    _pov_rows = [("POV", 0)]
    for _bn, _tags in (P.get("pov_gate_subbranches") or []):
        _rows, _seen = [], set()
        for _t in (_tags or []):
            _t = str(_t)
            if _t and _t not in _seen:
                _seen.add(_t)
                _rows.append((_t, 0))
        if _rows:
            _pov_rows.append((str(_bn), _rows))
    theme_children.append(("POV", _pov_rows if len(_pov_rows) > 1 else 0))
    artist_rows = []
    try:
        with open(ROOT / "data" / "171_artist_gender_pool_20261212.csv", encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                nm = r.get("artist_tag") or ""
                if nm:
                    artist_rows.append((nm, 0))
    except Exception:
        pass

    def _uniq(rows):
        seen, out = set(), []
        for k, v in rows:
            if k and k not in seen:
                seen.add(k)
                out.append((k, v))
        return out

    def dkeys(name):
        v = P.get(name) or {}
        return [k for k in (v.keys() if isinstance(v, dict) else v)]

    def ckeys(*names):
        out = []
        for n in names:
            v = P.get(n) or {}
            if isinstance(v, str):
                out.append(v)
            elif isinstance(v, dict):
                out.extend(v.keys())
            else:
                out.extend(x for x in v if isinstance(x, str))
        return out

    def _vals(name):
        """递归取池里的字符串值（dict 只取 value，不取 key）。"""
        out = []

        def _w(x):
            if isinstance(x, dict):
                for _vv in x.values():
                    _w(_vv)
            elif isinstance(x, (list, tuple, set)):
                for _vv in x:
                    _w(_vv)
            elif isinstance(x, str):
                out.append(x)

        _w(P.get(name))
        return out

    def th_words(field):
        out = []
        for _t in (getattr(A, "THEMES", {}) or {}).values():
            if isinstance(_t, dict):
                out.extend(str(x) for x in (_t.get(field) or []) if isinstance(x, str))
        return out

    def _axis_words(new_name, legacy_name):
        out = []
        v = P.get(new_name) or {}
        if isinstance(v, dict):
            for sub in v.values():
                if isinstance(sub, list):
                    out.extend(x for x in sub if isinstance(x, str))
        if not out:
            out = [x for x in (P.get(legacy_name) or []) if isinstance(x, str)]
        return _uniq([(x, 0) for x in out])

    def _uniq_names(names):
        out, seen = [], set()
        for nm in names:
            x = str(nm).strip()
            if x and x not in seen:
                seen.add(x)
                out.append((x, 0))
        return out

    species_gate = list(species_gate) + [
        ("形态", _uniq_names(
            _vals("form_extra_tags")
            + ["anthro", "furry", "legless", "naga", "pokemon", "scalie", "avian",
               "draconcopode", "bipedal_feral"]
            + sorted(set((getattr(A, "_TAUR_BRIDGE", {}) or {}).values())))),
        ("特征", _uniq_names(
            _vals("struct_feat") + _vals("pattern_feat") + _vals("mane_word")
            + ["horn", "antlers", "wings", "hooves"]
            + list((P.get("tentacle_sfw_features") or {}).keys())
            + list((P.get("tentacle_colors") or {}).keys())
            + _vals("non_fur_features"))),
    ]

    cloth_gate = [
        ("上装", _axis_words("cloth_top_subcats", "clothes_top")),
        ("下装", _axis_words("cloth_bottom_subcats", "clothes_bottom")),
        ("连体", _axis_words("cloth_fullbody_subcats", "clothes_onepiece")),
        ("外搭", _axis_words("cloth_outer_subcats", "clothes_outer")),
        ("配饰", _axis_words("cloth_accessory_subcats", "")),
        ("效果", _uniq([(k, 0) for k in dkeys("cloth_effect_weights") if k])),
        ("状态", _uniq([(k, 0) for k in list(dkeys("nsfw_cloth_weights")) + ["crossdressing"]])),
        ("主题·服装", _uniq([(w, 0) for w in th_words("cloth")])),
        ("衣着状态", _uniq([(w, 0) for w in (
            _vals("clothed_cues") + ["partially_clothed"] + _vals("nsfw_clothed_cues_female")
            + _vals("nsfw_clothed_cues_male_base") + ["nipple_outline", "bulge"])])),
        ("束缚配饰", _uniq([(w, 0) for w in (
            list((P.get("solo_bdsm_accessories") or {}).keys()) + ["strapon", "strapon_harness"])])),
    ]

    # 角色相关槽（BREAK 前）：动作池来自 139_基础词池.csv 的「动作」行；其余参数直接读 150。
    # 词池里有「(sitting)」这类语料噪声和 disambiguation 弱词，界面只给可用词，第二格显示语料次数。
    act_words = []
    try:
        with open(ROOT / "data" / "139_base_tags.csv", encoding="utf-8-sig", newline="") as f:
            for _r in csv.DictReader(f):
                if _r.get("槽") != "动作":
                    continue
                _w = (_r.get("正名") or "").strip()
                if not _w or _w.startswith("(") or "disambiguation" in _w:
                    continue
                act_words.append((_w, int(_r.get("次数") or 0)))
    except Exception:
        pass
    mouth_words = []
    _mv = P.get("mouth_variants") or {}
    if isinstance(_mv, dict):
        for _vs in _mv.values():
            mouth_words.extend(x for x in (_vs or []) if isinstance(x, str))
    _me = P.get("mouth_extra") or {}
    if isinstance(_me, dict):
        for _d in _me.values():
            if isinstance(_d, dict) and _d.get("tag"):
                mouth_words.append(_d["tag"])

    gates = [
        ("主题", "theme", theme_children),
        ("物种", "species", species_gate),
        ("人类", "human", [
            ("人数", _uniq([(k, 0) for k in ("1boy", "1girl", "2boys", "2girls")])),
            ("人种", _uniq([(k, 0) for k in (P.get("human_races") or [])])),
            ("肤色", _uniq([(k, 0) for k in (P.get("human_skin_tones") or [])]
                           + [(f"{h}_skin", 0) for h in (P.get("surface_hues") or [])])),
            ("发色", _uniq([(k, 0) for k in (P.get("hair_colors") or [])])),
            ("瞳色", _uniq([(k, 0) for k in (P.get("eye_colors") or [])])),
            ("发长", _uniq([(k, 0) for k in (list(P.get("hair_len_male") or [])
                                          + list(P.get("hair_len_female") or []))])),
            ("发型", _uniq([(k, 0) for k in (list(P.get("human_hair_styles") or [])
                                          + list(P.get("hair_styles") or [])
                                          + list(P.get("hair_style_short") or [])
                                          + list(P.get("hair_style_medium") or []))])),
            ("体色", _uniq([(f"{h}_body", 0) for h in (P.get("surface_hues") or [])])),
            ("毛色", _uniq([(f"{h}_fur", 0) for h in (P.get("surface_hues") or [])])),
            ("鳞色", _uniq([(f"{h}_scales", 0) for h in (P.get("surface_hues") or [])])),
            ("羽色", _uniq([(f"{h}_feathers", 0) for h in (P.get("surface_hues") or [])])),
            ("毛发状态", _uniq([(k, 0) for k in (P.get("body_hair_status_tags") or [])])),
            ("年龄", _uniq([(w, 0) for w in (
                _vals("age_words") + _vals("age_word_by_gender")
                + ["younger_male", "older_gynomorph", "older_male", "older_female"])])),
            ("性别身份", _uniq([(w, 0) for w in (
                _vals("gender_words")
                + [x for _sub in (P.get("lgbt_solo_tags") or {}).values()
                   for x in (_sub.keys() if isinstance(_sub, dict) else (_sub or []))]
                + ["barazoku", "femboy", "lesbian"])])),
            ("人数词", _uniq([(k, 0) for k in ("solo", "duo", "duo focus")])),
        ]),
        ("性别", "gender", [(k, pct(v)) for k, v in (P.get("solo_gender_weights") or {}).items()]),
        ("体型", "body", [
            ("体质基底", _uniq([(k, 0) for k in (
                dkeys("body_build_male") + dkeys("body_build_female") + dkeys("body_build_intersex"))])),
            ("肌肉量", _uniq([(k, 0) for k in dkeys("muscle_grades")])),
            ("脂肪量", _uniq([(k.rstrip("_"), 0) for k in dkeys("fat_grades")])),
            ("体型档", _uniq([(k, 0) for k in dkeys("body_silhouette_weights") if k])),
            ("肌肉细节", _uniq([(k, 0) for k in dkeys("muscle_detail_weights")])),
            ("脂肪细节", _uniq([(k, 0) for k in dkeys("fat_detail_weights")])),
            ("胸肌", _uniq([(k, 0) for k in dkeys("pecs_weights")]
                        + [(k, 0) for k in dkeys("moobs_weights")])),
            ("腹", _uniq([(k, 0) for k in (dkeys("belly_size_weights") + dkeys("belly_detail_weights"))])),
            ("胯", _uniq([(k, 0) for k in (dkeys("hips_size_weights") + dkeys("hips_detail_weights"))])),
            ("臀", _uniq([(k, 0) for k in (dkeys("butt_size_weights") + dkeys("butt_detail_weights"))])),
            ("大腿", _uniq([(k, 0) for k in dkeys("thighs_size_weights")])),
            ("身份", _uniq([(k, 0) for k in _vals("identity_tags")])),
            ("兽化体型", _uniq([(k, 0) for k in (_vals("feral_build_map") + _vals("taur_build_map"))])),
            ("体型差", _uniq([(w, 0) for w in (
                ["larger " + str(v) for v in (P.get("duo_size_words") or {}).values()]
                + ["smaller " + str(v) for v in (P.get("duo_size_words") or {}).values()]
                + [P.get("duo_taur_size_word"), P.get("duo_feral_size_word"),
                   P.get("duo_bestiality_size_word")]
                + _vals("duo_force_age"))])),
            ("体量补充", _uniq([(w, 0) for w in
                              ("small_waist", "butt", "abs", "soft_abs", "muscle_tone")])),
        ]),
        ("器官", "organs", [
            ("人形生殖器", _uniq([("humanoid_genitalia", 0), ("humanoid_penis", 0), ("humanoid_vulva", 0)])),
            ("动物生殖器", _uniq([(x, 0) for g in (P.get("genitalia_subtype_by_group") or {}).values()
                              for x in g.values()] + [("animal_genitalia", 0), ("animal_penis", 0)])),
            ("解剖正解", _uniq([("anatomically_correct_genitalia", 0), ("anatomically_correct_penis", 0),
                            ("anatomically_correct_vulva", 0)])),
            ("胸", _uniq([(k, 0) for k in (dkeys("breast_size_weights") + dkeys("breast_detail_weights"))])),
            ("乳首", _uniq([(k, 0) for k in dkeys("nipple_size_words")])),
            ("乳晕", _uniq([(k, 0) for k in (["areola"] + dkeys("areola_words") + dkeys("areola_color_weights"))])),
            ("阴茎尺寸", _uniq([(k, 0) for k in dkeys("penis_size_weights")])),
            ("阴茎细支", _uniq([(w, 0) for w in ("glans", "unretracted_foreskin", "retracted_foreskin",
                                            "urethra", "medial_ring", "knot", "sheath", "penile_spines")])),
            ("外阴细支", _uniq([(w, 0) for w in ("vulva", "humanoid_vulva", "clitoris", "clitoral_hood",
                                            "pubic_mound")])),
            ("球", _uniq([(k, 0) for k in (dkeys("balls_size_weights") + dkeys("balls_detail_weights"))])),
            ("肛", _uniq([(k, 0) for k in (dkeys("anus_size_weights")
                                        + dkeys("anus_shape_weights")
                                        + dkeys("anus_state_weights"))])),
            ("器官泛词", _uniq([(w, 0) for w in (
                _vals("organ_noun") + _vals("organs_male") + _vals("organs_female")
                + ["breasts", "balls", "nipples", "anus"])])),
            ("器官状态", _uniq([(w, 0) for w in (
                _vals("organ_state")
                + sorted(getattr(A, "GLISTEN_W", {}) or {})
                + ["erect_nipples", "erection_under_clothing", "genital_outline", "bulge",
                   "abdominal_bulge", "camel_toe", "vulva_outline", "tenting",
                   "featureless_crotch", "crotch_tuft", "genital_slit", "horizontal_cloaca",
                   "vertical_cloaca", "hybrid_penis", "marsupial_penis", "flared_glans",
                   "spiked_penis"])])),
            ("杂交特征", _uniq([(w, 0) for w in (
                _vals("hybrid_feature_pool") + _vals("penis_animal_by_group")
                + ["hybrid_penis", "marsupial_penis", "flared_glans", "spiked_penis",
                   "knot", "sheath", "glans"])])),
            ("泄殖腔", _uniq([(w, 0) for w in (
                ["cloaca", "cloacal"]
                + sorted(set((getattr(A, "_CLOACA_TAG_MAP", None) or {}).values())))])),
        ]),
        ("服装", "clothes", cloth_gate),
        ("动作", "action", [
            ("单人·SFW", _uniq([(w, 0) for w in ckeys("action_solo_sfw")]) or _uniq(act_words)),
            ("单人·自慰", _uniq([(w, 0) for w in ckeys("action_solo_masturbation")])),
            ("单人·玩具", _uniq([(w, 0) for w in ckeys("action_solo_toy")])),
            ("单人·展示", _uniq([(w, 0) for w in ckeys("action_solo_present")])),
            ("双人·SFW", _uniq([(w, 0) for w in ckeys("duo_interaction_sfw")])),
            ("双人·NSFW", _uniq([(w, 0) for w in dkeys("duo_positions")]
                              + [(x, 0) for v in (P.get("duo_penetration_sites") or {}).values() for x in v]
                              + [(w, 0) for w in ckeys("duo_oral_tag", "duo_rimming_tag",
                                      "duo_imminent_tags", "duo_imminent_extras")])),
            ("行为/状态", _uniq([(k, 0) for k in dkeys("action_trait_tags")])),
            ("单人·通用NSFW", _uniq([(w, 0) for w in ckeys("action_solo_nsfw")])),
            ("单人·贯穿", _uniq([(w, 0) for w in ckeys("solo_penetration_acts") + dkeys("penetration_depths")])),
            ("单人·束缚", _uniq([(w, 0) for w in dkeys("solo_bdsm_tags") + dkeys("solo_bdsm_posture_tags")])),
            ("触手·黏液", _uniq([(w, 0) for w in (
                dkeys("tentacle_nsfw_actions") + dkeys("tentacle_nsfw_wrap")
                + ckeys("tentacle_ovipositor_tags") + ckeys("solo_tentacle_tags")
                + ckeys("solo_tentacle_nsfw_tags") + ckeys("solo_goo_tags")
                + ckeys("solo_goo_nsfw_tags") + dkeys("tentacle_type_weights")
                + ckeys("tentacle_restrain_tag")
                + ["tentacle_in_anus", "tentacle_in_mouth", "tentacle_in_vagina",
                   "tentacle_in_cloaca"])])),
            ("吞食", _uniq([(w, 0) for w in (
                ckeys("solo_vore_tags") + ckeys("solo_vore_sub_tags")
                + ckeys("vore_belly_tag", "vore_after_tag", "vore_imminent_tag",
                        "vore_imminent_oral_tag", "vore_mouth_shot_tag", "duo_vore_tag",
                        "duo_vore_head_tag", "duo_vore_mawplay_tag", "duo_vore_shot_tag")
                + ckeys("duo_vore_predator_tags") + dkeys("duo_vore_flavor_tags")
                + ["trembling"])])),
            ("主题·动作", _uniq([(w, 0) for w in th_words("act")])),
            ("双人·互动补充", _uniq([(w, 0) for w in ckeys("duo_interaction_nsfw")])),
            ("双人·关系", _uniq([(w, 0) for w in (
                _vals("duo_pair_tags") + _vals("duo_interspecies_tag") + ["size difference"]
                + [x for _r in (P.get("duo_roles") or {}).values()
                   for _k in ("tail", "acts") for x in (_r.get(_k) or [])]
                + _vals("duo_bestiality_core_tags") + _vals("duo_bestiality_relation_tag")
                + _vals("duo_bestiality_taur_relation_tag") + _vals("duo_bestiality_feral_relation_tag")
                + _vals("duo_bestiality_focus_tag") + _vals("duo_bestiality_penetrated_tag")
                + _vals("duo_bestiality_penetrating_tag")
                + [x for _sub in (P.get("duo_lgbt_tags") or {}).values()
                   for x in (_sub.keys() if isinstance(_sub, dict) else (_sub or []))])])),
            ("乱伦·亲属", _uniq([(w, 0) for w in (
                dkeys("solo_incest_kink_tags") + dkeys("duo_incest_kink_tags")
                + _vals("solo_incest_fantasy_tag") + dkeys("duo_incest_tags")
                + dkeys("duo_incest_relation_tags"))])),
            ("持物·触碰", _uniq([(w, 0) for w in (
                ckeys("holding_sfw") + ckeys("holding_nsfw")
                + [x for _g in (P.get("effect_verbs") or {}).values()
                   for _p in (_g or {}).values() for x in (_p or []) if isinstance(x, str)])])),
            ("状态词", _uniq([(w, 0) for w in (
                [x for x in (P.get("state_ok") or []) if not str(x).startswith("after_")]
                + [x for x in (P.get("state_nsfw_only") or []) if not str(x).startswith("after_")]
                + sorted(getattr(A, "GLISTEN_W", {}) or {}))])),
            ("双人·体位补充", _uniq([(w, 0) for w in (
                dkeys("duo_positions_legless") + dkeys("duo_positions_taur_feral")
                + ckeys("duo_oral_tag", "duo_rimming_tag"))])),
            ("配对·体量", _uniq([(w, 0) for w in (
                ["larger_" + g for g in ("male", "female", "gynomorph", "herm")]
                + ["smaller_" + g for g in ("male", "female", "gynomorph", "herm")]
                + [a + "_penetrating_" + b for a in ("male", "female", "gynomorph")
                   for b in ("male", "female", "gynomorph")]
                + [str(v) + "_penetrated" for v in (P.get("duo_size_words") or {}).values()])])),
            ("贯穿·部位", _uniq([(w, 0) for w in (
                [_v for _v in (
                    P.get("duo_relation_anal_tag"), P.get("duo_relation_vaginal_tag"),
                    P.get("duo_relation_cloacal_tag"), P.get("duo_cloacal_site_tag"),
                    P.get("duo_cloacalingus_tag"), P.get("duo_strapon_act_tag"),
                    P.get("pov_vaginal_prodding_tag"), P.get("pov_anal_prodding_tag"),
                    P.get("pov_anal_knotting_tag"), "strapon_fellatio",
                    "penis_on_cloaca", "from_behind_position") if isinstance(_v, str)]
                + _vals("duo_strapon_site_tags") + dkeys("duo_strapon_site_tags")
                + dkeys("pov_site_weights_no_vulva") + dkeys("pov_site_weights_vulva")
                + dkeys("pov_vaginal_cervical_weights") + dkeys("pov_oral_prodding_weights")
                + _vals("pov_extra_acts") + dkeys("duo_oral_penis_weights")
                + sorted(set((getattr(A, "_CLOACA_TAG_MAP", None) or {}).values())))])),
            ("无腿·动作", _uniq([(w, 0) for w in ckeys("legless_fallback_acts")])),
            ("行为之后·SFW", _uniq([(w, 0) for w in (P.get("state_ok") or [])
                if str(w).startswith("after_") and w not in (P.get("state_nsfw_only") or ())])),
            ("行为之后·NSFW", _uniq([(w, 0) for w in (P.get("state_ok") or [])
                if str(w).startswith("after_") and w in (P.get("state_nsfw_only") or ())])),
        ]),
        ("机位", "camera", _uniq([(w, 0) for w in dkeys("camera")]
                                 + [(w, 0) for w in dkeys("camera_aux")])),
        ("景别", "shot", _uniq([(w, 0) for w in ckeys("shot")])),
        ("眼神", "gaze", _uniq([(w, 0) for w in dkeys("gaze_tags") if w != "eye_contact"])),
        ("眼部", "eye", [
            ("眼部词", _uniq([(w, 0) for w in ckeys("eye_tags")])),
            ("瞳孔", _uniq([(w, 0) for w in (["slit_pupils"] + dkeys("eye_expression_weights"))])),
        ]),
        ("嘴部", "mouth", [
            ("嘴部·SFW", _uniq([(w, 0) for w in ckeys("mouth_sfw")]) or _uniq([(w, 0) for w in mouth_words])),
            ("嘴部·NSFW", _uniq([(w, 0) for w in ckeys("mouth_nsfw")])),
            ("口型", _uniq([(w, 0) for w in mouth_words])),
        ]),
        ("表情", "expression", [
            ("表情·SFW", _uniq([(w, 0) for w in (ckeys("expression_sfw")
                                                + ["pouting", "half-closed_eyes", "lidded_eyes"])])),
            ("表情·NSFW", _uniq([(w, 0) for w in ckeys("expression_nsfw")])
             or _uniq([(w, 0) for w in dkeys("expression_tags")])),
        ]),
        ("气体", "gas", _uniq([(w, 0) for w in dkeys("gas_tags")])),
        ("液体", "fluids", [
            ("生殖液体", _uniq([(w, 0) for w in dkeys("fluids_genital_weights")])
             or _uniq([(w, 0) for w in ckeys("fluids")])),
            ("身体液体", _uniq([(w, 0) for w in dkeys("fluids_bodily_weights")])),
            ("其他液体", _uniq([(w, 0) for w in (
                _vals("fluid_umbrellas") + _vals("excessive_fluid_map")
                + ["slithering", "cloaca_juice", "cloacal_fluids", "excessive_cloaca_juice",
                   "cum_in_cloaca", "fart"] + ckeys("legless_fallback_acts"))])),
        ]),
        ("场景", "scene", []),
        ("光位", "light_pos", [(k, pct(v)) for k, v in (P.get("light_positions") or {}).items()]),
        ("光", "light", _uniq([(w, 0) for w in (dkeys("light_sources") + dkeys("light_intensities")
                                               + dkeys("light_qualities") + dkeys("light_directions")
                                               + dkeys("light_occluders")
                                               + ckeys("light_only_words", "night_light_words",
                                                       "sun_only_words")
                                               + th_words("light")
                                               + ["overcast", "daylight", "god rays"])])),

        ("媒介", "media", [
            ("基本媒介", _uniq([(str(k), 0) for k in ckeys("media_only_words")])),
            ("天气/媒介", _uniq([(w, 0) for w in (
                _vals("wet_weather_tags") + _vals("media_pools")
                + dkeys("media_word_weights") + th_words("media"))])),
            ("粒子", _uniq([(w, 0) for w in (
                dkeys("particle_fx_weights") + ckeys("decor"))])),
            ("前景·光学", _uniq([(w, 0) for w in (
                ckeys("optics") + dkeys("foreground_occluders"))])),
        ]),
        ("画质", "quality", [(str(p[0]), 0) for p in (P.get("style_pairs") or []) if isinstance(p, (list, tuple)) and p]),
        ("画师", "artist", artist_rows),
    ]
    try:
        sc = json.loads((ROOT / "data" / "168_scene_dlc.json").read_text(encoding="utf-8"))
        cats = sc.get("categories") or {}
        scene_gate = []
        for cat, d in cats.items():
            if isinstance(d, dict):
                _sw = []
                for _k2 in ("spaces", "grounds", "anchors", "fg"):
                    _sw.extend(str(x) for x in (d.get(_k2) or []) if isinstance(x, str))
                if _sw:
                    scene_gate.append((cat, _uniq([(t, 0) for t in _sw])))
        _env = sc.get("env")
        if isinstance(_env, list):
            scene_gate.append(("季节/环境", _uniq([(str(t), 0) for t in _env if isinstance(t, str)]
                                                 + [("moon", 0)])))
        _sc_theme = th_words("scene")
        if _sc_theme:
            scene_gate.append(("主题·场景", _uniq([(t, 0) for t in _sc_theme])))
        for i, (_gn, _gk, _gc) in enumerate(gates):
            if _gk == "scene":
                gates[i] = ("场景", "scene", scene_gate)
                break
    except Exception:
        pass
    return TS.apply_tree(gates)



PARAM_ORDER = ["solo_extra", "solo_bdsm", "solo_incest", "solo_gender", "duo_theme",
               "duo_incest", "species", "gender",
               "body_build", "body_scale", "muscle", "fat", "breast", "thigh",
               "organ", "penis", "anus", "vulva", "hs_", "light", "media", "scene",
               "style", "artist", "mouth", "gaze", "expr", "personality", "identity",
               "duo_", "pov", "nsfw", "vore", "tentacle", "goo", "optics"]


def _rank(key):
    for i, pre in enumerate(PARAM_ORDER):
        if key.startswith(pre):
            return i
    return len(PARAM_ORDER)


PARAM_GROUP = {
    "solo_extra_weights": "单人额外主题",
    "solo_lgbt_pride_prob": "单人 LGBT 骄傲旗概率",
    "lgbt_solo_tags": "LGBT 单人身份/取向词",
    "lgbt_duo_tags": "LGBT 双人身份/取向词",
    "lgbt_pride_tags": "LGBT 骄傲旗词",
    "duo_pride_prob": "双人骄傲旗概率",
    "duo_pride_tags": "双人骄傲旗词",
    "solo_bdsm_tags": "BDSM 核心词",
    "solo_bdsm_posture_tags": "BDSM 姿态词",
    "solo_bdsm_posture_prob": "BDSM 姿态概率",
    "solo_bdsm_accessories": "BDSM 配件",
    "solo_bdsm_accessory_prob": "BDSM 配件概率",
    "solo_incest_kink_tags": "乱伦 kink 词",
    "solo_incest_fantasy_prob": "乱伦幻想概率",
    "solo_incest_fantasy_tag": "乱伦幻想词",
    "duo_incest_tags": "双人乱伦核心词",
    "duo_incest_kink_prob": "双人乱伦 kink 概率",
    "duo_incest_kink_tags": "双人乱伦 kink 词",
    "duo_theme_weights": "双人额外主题",
    "duo_feral_size_word": "双人 feral 尺寸词",
    "duo_bestiality_core_tags": "bestiality 核心词",
    "duo_bestiality_relation_tag": "bestiality 关系词（anthro）",
    "duo_bestiality_taur_relation_tag": "bestiality 关系词（taur）",
    "duo_bestiality_feral_relation_tag": "bestiality 关系词（feral）",
    "duo_bestiality_focus_prob": "bestiality 聚焦概率",
    "duo_bestiality_focus_tag": "bestiality 聚焦词",
    "duo_bestiality_penetrated_tag": "feral 被贯穿词",
    "duo_bestiality_penetrating_tag": "feral 贯穿词",
    "duo_bestiality_size_word": "bestiality 尺寸词",
    "species_weight_override": "额外物种权重",
    "species_damp": "类群压制",
    "species_detail_boost": "细分支加成",
    "species_bulk": "类群体量",
    "solo_gender_weights": "单人性别",
    "body_build": "体型基底",
    "body_scale_weights": "体格大小",
    "muscle_grades": "肌肉分级",
    "fat_grades": "脂肪分级",
    "breast_size_weights": "胸部尺寸",
    "pecs_weights": "胸肌尺寸",
    "belly_size_weights": "腹部尺寸",
    "hips_size_weights": "髋部尺寸",
    "butt_size_weights": "臀部尺寸",
    "balls_size_weights": "睾丸尺寸",
    "penis_size_weights": "阴茎尺寸",
    "penis_kind_weights": "阴茎种类",
    "anus_shape_weights": "肛门形态",
    "anus_size_weights": "肛门尺寸",
    "anus_state_weights": "肛门状态",
    "organ_size_weights": "器官尺寸概率",
    "light_positions": "光源词权重",
    "media_weights": "媒介词权重",
    "media_density_weights": "媒介密度",
    "style_weights": "画质",
    "artist_count_weights": "画师数量",
    "effect_verb_weights": "动作动词",
    "identity_weights": "身份词",
    "mouth_weights": "口部",
    "gaze_weights": "视线",
    "expr_weights": "表情",
    "personality_weights": "性格",
    "nsfw_cloth_weights": "NSFW 服装",
    "cloth_top_subcats": "上装子类",
    "cloth_top_subcat_weights": "上装子类权重",
    "cloth_bottom_subcats": "下装子类",
    "cloth_bottom_subcat_weights": "下装子类权重",
    "cloth_bottom_subcat_weights_male": "下装子类权重（男）",
    "cloth_fullbody_subcats": "连体子类",
    "cloth_fullbody_subcat_weights": "连体子类权重",
    "cloth_outer_subcats": "外搭子类",
    "cloth_outer_subcat_weights": "外搭子类权重",
    "cloth_accessory_subcats": "配饰子类",
    "cloth_accessory_weights": "配饰权重",
    "cloth_female_only_subcats": "女装专属子类",
    "crossdress_prob": "异装概率",
    "crossdress_word": "异装词",
    "cloth_effect_weights": "服装效果",
    "nsfw_clothed_cue_weights": "布下证据",
    "duo_relation_weights": "双人关系",
    "duo_role_weights": "双人角色",
    "pov_age_weight": "POV 年龄",
    # —— 2026-12-12 21:35 补齐剩余参数的中文名 ——
    "abs_prob": "腹部细节概率",
    "abs_variants": "腹部变体",
    "action_min_docs": "动作词最低帖数",
    "action_solo_sfw": "单人动作（SFW）",
    "action_solo_nsfw": "单人动作（NSFW 并集）",
    "action_solo_masturbation": "单人动作（自慰）",
    "action_solo_toy": "单人动作（玩具）",
    "action_solo_present": "单人动作（展示）",
    "age_word_by_gender": "年龄词（按性别）",
    "anatomically_correct_prob": "解剖正解概率",
    "anus_tail_prob": "肛门尾巴概率",
    "areola_color_prob": "乳晕着色概率",
    "areola_color_weights": "乳晕颜色",
    "artist_prob": "画师锚概率",
    "balls_detail_weights": "睾丸细支",
    "belly_detail_weights": "腹部细支",
    "body_build_female": "女性体型基底",
    "body_build_intersex": "间性体型基底",
    "body_build_male": "男性体型基底",
    "body_color_fallback": "体色兜底",
    "body_min_docs": "体型词最低帖数",
    "body_silhouette_weights": "体征轮廓",
    "breast_branch_probs": "胸部细支概率",
    "breast_detail_weights": "乳房细支",
    "bsize_prob": "腰腹胯出词概率",
    "butt_detail_weights": "臀部细支",
    "camera": "机位",
    "clothes_onepiece_prob": "连体衣概率",
    "clothes_outer_prob": "外套概率",
    "coat_map": "外套映射",
    "cock_vore_after_prob": "cock_vore 完成态概率",
    "default_min_docs": "默认最低帖数",
    "duo_a_extra_by_gender": "A 侧额外部位（按性别）",
    "duo_b_extra_by_gender": "B 侧额外部位（按性别）",
    "duo_breast_size_by_diff": "双人胸尺寸（按体量差）",
    "duo_deep_prob": "双人深贯穿概率",
    "duo_depth_prob": "双人深度词概率",
    "duo_extra_size_balls_prob": "双人额外球尺寸概率",
    "duo_extra_size_belly_prob": "双人额外腹尺寸概率",
    "duo_extra_size_butt_prob": "双人额外臀尺寸概率",
    "duo_extra_size_hips_prob": "双人额外胯尺寸概率",
    "duo_extra_size_thighs_prob": "双人额外大腿尺寸概率",
    "duo_force_age": "双人固定年龄",
    "duo_force_order": "双人固定主从",
    "duo_imminent_extra_prob": "imminent 额外词概率",
    "duo_imminent_prob": "imminent 贯穿概率",
    "duo_muscle_grade_prob": "双人肌肉分级概率",
    "duo_oral_prob": "双人口交概率",
    "duo_oral_action_prob": "双人口交动作概率",
    "duo_oral_penis_weights": "双人口交动作（阴茎侧）",
    "duo_oral_vulva_weights": "双人口交动作（外阴侧）",
    "duo_organ_tags": "双人器官槽兜底",
    "duo_pair_tags": "双人配对词",
    "duo_penetration_sites": "双人贯穿位",
    "duo_penis_size_by_diff": "双人阴茎尺寸（按体量差）",
    "duo_positions": "双人体位",
    "duo_rimming_positions": "双人舔肛体位",
    "duo_rimming_prob": "双人舔肛概率",
    "duo_roles": "双人角色细分",
    "duo_sfw_smile_prob": "SFW 微笑概率",
    "duo_size_words": "双人尺寸词",
    "duo_taur_prob": "双人 taur 概率",
    "duo_vore_mawplay_prob": "双人 vore 口腔玩概率",
    "duo_vore_prey_tremble_prob": "双人猎物颤抖概率",
    "duo_vore_saliva_prob": "双人 vore 唾液概率",
    "duo_vore_shot_prob": "双人 vore 内射概率",
    "effect_verb_prob": "动作动词概率",
    "effect_verbs": "动作动词池",
    "excessive_fluid_map": "过量液体映射",
    "excessive_fluid_prob": "过量液体概率",
    "expression_nsfw": "表情池（NSFW）",
    "expression_prob": "表情概率",
    "expression_sfw": "表情池（SFW）",
    "expression_tags": "表情池",
    "extras_prob": "额外部位概率",
    "eye_tags": "眼部池",
    "fat_detail_weights": "脂肪细支",
    "feature_min_docs": "特征词最低帖数",
    "feature_omit_prob": "特征省略概率",
    "feral_build_map": "兽形体型映射",
    "feral_busty_prob": "兽形有胸概率",
    "fluid_umbrella_prob": "液体总称概率",
    "fluids_genital_weights": "生殖液体权重",
    "fluids_bodily_weights": "身体液体权重",
    "fluid_genital_prob": "生殖液体概率",
    "foreground_occluders": "前景遮挡物",
    "foreground_prob": "前景概率",
    "form_extra_tags": "形态附加词（按形态）",
    "form_weights": "形态权重",
    "futa_requires_nsfw": "futa 需 NSFW",
    "gas_prob": "气体概率",
    "gas_tags": "气体词",
    "gaze_min_docs": "视线词最低帖数",
    "gaze_prob": "视线概率",
    "gaze_tags": "视线池",
    "gender_tags": "性别标签",
    "genitalia_kind_by_form": "生殖器门（按形态）",
    "genitalia_subtype_by_group": "生殖器科属细分",
    "gynomorph_cloth_prob": "gynomorph 服装概率",
    "gynomorph_clue_min": "gynomorph 线索最低数",
    "hair_style_prob": "发型概率",
    "herm_requires_camera": "herm 需机位",
    "hips_detail_weights": "髋部细支",
    "holding_prob": "手持概率",
    "hue_family": "色相族",
    "hybrid_penis_prob": "混合阴茎概率",
    "identity_gender": "身份性别",
    "identity_tags": "身份池",
    "light_direction_prob": "光方向概率",
    "light_directions": "光方向",
    "light_intensities": "光强度",
    "light_intensity_prob": "光强度概率",
    "light_occluder_prob": "遮光物概率",
    "light_occluders": "遮光物",
    "light_positions_indoor": "室内光源",
    "light_positions_outdoor": "室外光源",
    "light_prob": "光概率",
    "light_qualities": "光质",
    "light_qualities_indoor": "室内光质",
    "light_qualities_outdoor": "室外光质",
    "light_quality_prob": "光质概率",
    "light_sources": "光源词",
    "love_handles_prob": "腰间肉概率",
    "male_areola_prob": "男性乳晕概率",
    "male_nipple_prob": "男性乳首概率",
    "media_pools": "媒介池",
    "media_reroll_prob": "媒介重抽概率",
    "particle_fx_rate": "粒子特效概率",
    "particle_fx_weights": "粒子特效权重",
    "moobs_prob": "男性乳房概率",
    "moon_prob": "月亮概率",
    "mouth_extra": "口部额外",
    "mouth_variants": "口部变体",
    "mouth_sfw": "嘴部动作（SFW）",
    "mouth_sfw_extra_prob": "口部小动作概率",
    "mouth_sfw_extra_weights": "口部小动作权重",
    "eye_expression_prob": "眼部表情概率",
    "eye_expression_weights": "眼部表情权重",
    "eye_roll_ahegao_prob": "eye_roll 配 ahegao 概率（NSFW）",
    "duo_vore_flavor_weights": "双人 vore 风味权重",
    "duo_vore_flavor_tags": "双人 vore 风味词",
    "mouth_nsfw": "嘴部动作（NSFW）",
    "muscle_detail_weights": "肌肉细支",
    "muscle_grade_prob": "肌肉分级概率",
    "near_hues": "邻近色相",
    "nsfw_fluid_prob": "NSFW 液体概率",
    "nsfw_nude_prob": "NSFW 裸体概率",
    "nsfw_organ_prob": "NSFW 器官概率",
    "nsfw_tenting_prob": "布下顶起概率",
    "nsfw_wet_prob": "湿身概率",
    "organ_erection_prob": "器官勃起概率",
    "pecs_prob": "胸肌概率",
    "penetration_bulge_prob": "贯穿隆起概率",
    "penetration_depths": "深度词",
    "penis_animal_by_group": "阴茎动物词（按类群）",
    "penis_feats_animal": "阴茎细支·动物",
    "penis_feats_by_group": "阴茎细支（按类群，旧）",
    "penis_feats_by_kind": "阴茎细支（按种类）",
    "penis_feats_canine": "阴茎细支·犬科",
    "penis_feats_equine": "阴茎细支·马科",
    "penis_feats_feline": "阴茎细支·猫科",
    "penis_feats_humanoid": "阴茎细支·人形",
    "action_trait_prob": "动作特质概率",
    "action_trait_tags": "动作特质池（动作词）",
    "pov_body_anthro_prob": "POV 身体 anthro 概率",
    "pov_depth_prob": "POV 深度概率",
    "pov_dom_prob": "POV 主从概率",
    "pov_extra_act_prob": "POV 额外动作概率",
    "pov_hands_prob": "POV 手部概率",
    "pov_prob": "POV 概率",
    "pov_receiving_viewer_weights": "POV 观者性别权重（承接方）",
    "pov_requires_nsfw": "POV 需 NSFW",
    "pov_role_by_gender": "POV 角色（按性别）",
    "pov_sub_prob": "POV 顺从概率",
    "taur_pov_female_viewer_prob": "taur POV 女观者概率",
    "pov_viewer_gender": "POV 观者性别",
    "pov_gate_subbranches": "POV 门细支",
    "scale_up": "大件联动抬档",
    "scene_dlc_prob": "场景 DLC 概率",
    "season_media_forbid": "季节媒介禁用",
    "slit_pupil_prob": "竖瞳概率",
    "small_waist_prob": "细腰概率",
    "solo_depth_prob": "单人深度概率",
    "solo_goo_creature_prob": "单人 goo 生物概率",
    "solo_goo_nsfw_prob": "单人 goo NSFW 概率",
    "solo_oral_after_prob": "单人口交完成态概率",
    "solo_oral_imminent_prob": "单人口交 imminent 概率",
    "solo_vore_prob": "单人 vore 概率",
    "solo_vore_sub_prob": "单人 vore 子类概率",
    "species_bulk_override": "类群体量覆盖",
    "species_gender_hint": "物种性别提示",
    "species_gender_hint_prob": "物种性别提示概率",
    "species_group_damp": "类群压制细分",
    "species_min_authors": "物种最低作者数",
    "state_prob": "状态概率",
    "taur_build_map": "taur 体型映射",
    "taur_humanoid_penis_prob": "taur 人形阴茎概率",
    "tentacle_color_prob": "触手颜色概率",
    "tentacle_colors": "触手颜色",
    "tentacle_nsfw_actions": "触手 NSFW 动作",
    "tentacle_nsfw_wrap": "触手 NSFW 缠绕",
    "tentacle_restrain_prob": "触手束缚概率",
    "tentacle_sfw_features": "触手 SFW 特征",
    "tentacle_wrap_prob": "触手缠绕概率",
    "vulva_branch_probs": "外阴细支概率",
    "cloaca_vulva_weights": "泄殖腔外阴细支权重",
    "duo_incest_relation_tags": "双人乱伦关系词",
    "duo_positions_legless": "双人无腿体位",
    "duo_positions_taur_feral": "双人 taur/feral 体位",
    "duo_pride_prob": "双人骄傲旗概率",
    "media_word_weights": "媒介词权重",
    "tentacle_type_weights": "触手类型权重",
    "theme_weights": "主题权重",
    "thighs_size_weights": "大腿尺寸",
    "auto_species_min_posts": "自动物种最小帖子数",
    "ing_action_weights": "进行中动作权重",
    "moobs_weights": "男性乳房权重",
    "pov_anal_stage_weights": "POV 肛门阶段权重",
    "pov_anal_state_extra_weights": "POV 肛门状态附加权重",
    "pov_knotting_prob": "POV 结锁概率",
    "pov_oral_prodding_weights": "POV 口腔顶弄权重",
    "pov_oral_shallow_weights": "POV 口腔浅层权重",
    "pov_oral_stage_weights": "POV 口腔阶段权重",
    "pov_shot_weights": "POV 景别权重",
    "pov_site_weights_no_vulva": "POV 部位权重（无外阴）",
    "pov_site_weights_vulva": "POV 部位权重（有外阴）",
    "pov_vaginal_cervical_weights": "POV 阴道宫颈权重",
    "pov_vaginal_stage_weights": "POV 阴道阶段权重",
    "pov_vaginal_state_extra_weights": "POV 阴道状态附加权重",
    "solo_nsfw_action_prob": "单人 NSFW 动作概率",
    "solo_nsfw_action_weights": "单人 NSFW 动作权重",
}


def _fmt(v, lang="zh"):
    if isinstance(v, bool):
        return tr("on", lang) if v else tr("off", lang)
    if isinstance(v, float):
        return "%.2f" % v
    return str(v)


class ParamsPanel:
    """从 rules 的 params 自动生成滑杆/开关；改动只作用于下一次生成。"""

    def __init__(self, app, parent):
        self.app = app
        self.parent = parent
        self.pending = {}      # key -> value / {sub: value}
        self.rows = []         # (kind, key, sub, var, label, original)
        self._build()

    def _build(self):
        t = self.app.theme
        bar = tk.Frame(self.parent, bg=t["panel"])
        bar.pack(fill="x")
        tk.Label(bar, text=self.app.T("params_hint"), bg=t["panel"], fg=t["dim"],
                 font=(FONT_UI, 8)).pack(side="left", padx=8, pady=4)
        for text, cmd in ((self.app.T("reset"), self.reset), (self.app.T("save"), self.save),
                          (self.app.T("load"), self.load)):
            self.app._btn(bar, text, cmd, padx=8, fs=8).pack(side="right", padx=4, pady=3)

        wrap = tk.Frame(self.parent, bg=t["panel"])
        wrap.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(wrap, bg=t["panel"], highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview,
                           style="Center.Vertical.TScrollbar")
        self.inner = tk.Frame(self.canvas, bg=t["panel"])
        win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=sb.set)
        sb.configure(command=self.canvas.yview)
        self.canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(win, width=e.width))
        self.inner.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta / 120), "units"))
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.inner.bind("<MouseWheel>", self._on_wheel)

        keys = [k for k in A.P.keys() if self._exposable(A.P[k])]
        keys.sort(key=lambda k: (_rank(k), k))
        for key in keys:
            val = A.P[key]
            if isinstance(val, dict):
                sec = tk.Label(self.inner, text=self.app.plabel(key), bg=t["panel"],
                               fg="#9fc1ff", anchor="w", font=(FONT_UI, 9, "bold"))
                sec.pack(fill="x", padx=8, pady=(9, 2))
                for sub in sorted(val.keys()):
                    v = val[sub]
                    if isinstance(v, (int, float)) and not isinstance(v, bool):
                        self._row(key, sub, v)
            elif isinstance(val, bool):
                self._row_bool(key, val)
            elif isinstance(val, (int, float)):
                self._row(key, None, val)

        for w in self._descendants(self.inner):
            w.bind("<MouseWheel>", self._on_wheel)

    def _on_wheel(self, e):
        self.canvas.yview_scroll(int(-e.delta / 120), "units")
        return "break"


    def _descendants(self, w):
        out = []
        for c in w.winfo_children():
            out.append(c)
            out.extend(self._descendants(c))
        return out

    @staticmethod
    def _exposable(v):
        if isinstance(v, bool):
            return True
        if isinstance(v, (int, float)):
            return True
        if isinstance(v, dict) and v:
            return all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v.values())
        return False

    def _row(self, key, sub, v):
        t = self.app.theme
        row = tk.Frame(self.inner, bg=t["panel"])
        row.pack(fill="x", padx=8, pady=(2, 0))
        head = tk.Frame(row, bg=t["panel"])
        head.pack(fill="x")
        name = self.app.plabel(key, sub)
        tk.Label(head, text=name, bg=t["panel"], fg=t["txt"], anchor="w",
                 font=(FONT_UI, 8)).pack(side="left")
        var = tk.DoubleVar(value=float(v))
        lab = tk.Label(head, text=_fmt(v, self.app.lang), bg=t["panel"], fg="#9fc1ff", width=7, anchor="e",
                       font=(FONT_MONO, 8))
        lab.pack(side="right")

        def on(_v, var=var, lab=lab, key=key, sub=sub):
            x = var.get()
            if isinstance(v, int) and not isinstance(v, bool):
                x = int(round(x))
            else:
                x = round(float(x), 2)
                var.set(x)
            lab.configure(text=_fmt(x, self.app.lang))
            if sub is None:
                self.pending[key] = x
            else:
                self.pending.setdefault(key, {})
                self.pending[key][sub] = x

        hi = 1.0 if isinstance(v, float) and v <= 1 else max(1.0, float(v) * 1.6)
        sc = ttk.Scale(row, from_=0, to=hi, variable=var, command=on)
        sc.pack(fill="x", padx=(2, 2), pady=(0, 2))
        self.rows.append(("num", key, sub, var, lab, v))

    def _row_bool(self, key, v):
        t = self.app.theme
        var = tk.BooleanVar(value=bool(v))
        def on():
            self.pending[key] = bool(var.get())
        cb = self.app._check(self.inner, self.app.plabel(key), var, command=on,
                             bg=t["panel"], fs=8)
        cb.pack(fill="x", padx=8, pady=1)
        self.rows.append(("bool", key, None, var, None, v))

    def changed(self):
        return dict(self.pending) if self.pending else None

    def reset(self):
        self.pending.clear()
        for kind, key, sub, var, lab, orig in self.rows:
            var.set(float(orig) if not isinstance(orig, bool) else bool(orig))
            if lab is not None:
                lab.configure(text=_fmt(orig, self.app.lang))
        self.app.status.configure(text=self.app.T("param_reset"))

    def save(self):
        # ver0.61 批 3：参数快照搬到用户数据目录，不再写进程序目录（只读安装也能存）。
        path = str(PS.default_params_path())
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.pending, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
        self.app.status.configure(text=self.app.T("param_saved"))

    def load(self):
        # 先读新位置；没有则回退旧位置（<root>/data/gui_params.json，只读不写）。
        path = None
        for cand in (PS.default_params_path(), PS.default_legacy_params_path()):
            if os.path.exists(str(cand)):
                path = str(cand)
                break
        if path is None:
            self.app.status.configure(text=self.app.T("param_none"))
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            self.app.status.configure(text=self.app.T("param_fail"))
            return
        if not isinstance(data, dict):
            self.app.status.configure(text=self.app.T("param_fail"))
            return
        for kind, key, sub, var, lab, orig in self.rows:
            if sub is None:
                if key in data:
                    var.set(data[key]); lab and lab.configure(text=_fmt(data[key], self.app.lang))
            elif isinstance(data.get(key), dict) and sub in data[key]:
                var.set(data[key][sub]); lab and lab.configure(text=_fmt(data[key][sub], self.app.lang))
        self.pending = data
        self.app.status.configure(text=self.app.T("param_loaded"))

    def set_pending(self, data):
        """语言切换重建后 / 套用预设参数节时恢复参数面板状态。

        传入 None/空 dict 表示「无未保存改动」：所有控件回到默认值。
        """
        self.pending = dict(data) if isinstance(data, dict) else {}
        for kind, key, sub, var, lab, orig in self.rows:
            val = orig
            if sub is None and key in self.pending:
                val = self.pending[key]
            elif sub is not None and isinstance(self.pending.get(key), dict) and sub in self.pending[key]:
                val = self.pending[key][sub]
            try:
                if isinstance(orig, bool):
                    var.set(bool(val))
                else:
                    var.set(float(val))
            except Exception:
                pass
            if lab is not None:
                try:
                    lab.configure(text=_fmt(val, self.app.lang))
                except Exception:
                    pass


class App:
    def __init__(self, root, theme="dark"):
        self.root = root
        # ver0.61 批 6：按系统已安装字体选 UI/等宽字体（中英全覆盖，避免方块字）。
        global FONT_UI, FONT_MONO
        FONT_UI, FONT_MONO = W.init_fonts(self.root)
        # ver0.61：语言/主题从设置读（缺省回落参数/默认），套用预设的「应用偏好」节可改。
        _lang = TS.load_setting("lang", LANG_DEFAULT)
        if _lang not in ("zh", "en"):
            _lang = LANG_DEFAULT
        self.lang = _lang
        _theme = TS.load_setting("theme", theme)
        if _theme not in THEMES:
            _theme = theme if theme in THEMES else "dark"
        self.theme_name = _theme
        self._color_overrides = self._load_color_overrides()
        self.theme = self._theme_dict(_theme)
        self.nodes = {}      # item_id -> (kind, gkey, name, val)
        self.node_paths = {}  # item_id -> 路径元组（父分支名）
        self.state = {}      # (gkey, name) -> 'auto'|'req'|'forb'
        self._iid_map = {}   # (gkey, name) -> 叶子 iid（_fill_tree 建立）
        self.break_on = bool(TS.load_setting("break", True))
        A.set_break(self.break_on)
        self.cap_on = bool(TS.load_setting("caption", False))  # ver0.60：衔接器（caption 渲染）
        # ver0.60 r7：权重开关（默认开）/ 前置开关（默认关）
        self.weights_on = bool(TS.load_setting("weights", True))
        self.prepend_on = bool(TS.load_setting("prepend", False))
        A.set_weights(self.weights_on)
        A.set_prepend(self.prepend_on)
        # 默认一键 furry（人类关）。老配置只迁移一次，
        # 迁移后用户手动改的开关照旧保存、不被覆盖。
        if TS.load_setting("defaults_v051", None) != 1:
            TS.save_setting("furry", True)
            TS.save_setting("human", False)
            TS.save_setting("defaults_v051", 1)
        self.furry_on = bool(TS.load_setting("furry", True))
        self.human_on = bool(TS.load_setting("human", False))
        A.set_furry_enabled(self.furry_on)
        A.set_human_enabled(self.human_on)
        self.nsfw_on = bool(TS.load_setting("nsfw", False))
        # ver0.61 批 61B：HOT 热度开关（按本地 e621 热度表给五门加权；默认关＝原权重）。
        self.hot_on = bool(TS.load_setting("hot", False))
        A.set_hot_enabled(self.hot_on)
        self.safe_form = False   # 安全基线：禁 taur/feral
        self.results = []    # [(seed, spec, prompt)]
        self.selected = 0
        self.mode = "solo"   # ：默认单人
        self.wide = True
        # 左/中/右三栏可拖拽调宽，宽度落盘。
        try:
            self.left_w = int(TS.load_setting("pane_left_w", 340))
            self.right_w = int(TS.load_setting("pane_right_w", 380))
        except Exception:
            self.left_w, self.right_w = 340, 380
        self.left_w = max(330, min(820, self.left_w))
        self.right_w = max(380, min(860, self.right_w))
        self._pane_side = None
        # ver0.61 批 5：三栏可收起（落盘）；中栏自定义背景图（落盘）。
        _ph = TS.load_setting("panes_hidden", [])
        if isinstance(_ph, str):
            _ph = [_ph]
        if not isinstance(_ph, (list, tuple, set)):
            _ph = []
        self.pane_hidden = {str(x) for x in _ph if str(x) in ("left", "center", "right")}
        self._right_pin = False
        _bg = TS.load_setting("center_bg_image", "")
        self._center_bg_path = _bg.strip() if isinstance(_bg, str) else ""
        self._bg_src = None
        self._bg_scaled = None
        self._bg_key = None
        self._bg_job = None
        # ver0.61 批 10：壁纸对齐方式 / 虚化可见度（0-100）/ 自由拖动偏移 / 缩放缓存
        _al = TS.load_setting("bg_align", "fill")
        self._bg_align = _al if _al in WALLPAPER_MODES else "fill"
        try:
            self._bg_fade = max(0, min(100, int(TS.load_setting("bg_fade", 40))))
        except Exception:
            self._bg_fade = 40
        self._bg_off = [0, 0]
        _bo = TS.load_setting("bg_offset", [0, 0])
        if isinstance(_bo, (list, tuple)) and len(_bo) == 2:
            try:
                self._bg_off = [int(_bo[0]), int(_bo[1])]
            except Exception:
                self._bg_off = [0, 0]
        self._bg_drag = None
        self._bg_cache = {}
        self._fade_job = None
        self._bg_off_job = None
        # 三栏改为无边框 Toplevel（可半透明叠在整窗壁纸上），见 _build_ui/_apply_pane_layout
        self._pane_wins = {}
        self._pane_geom = {}
        self._pane_last_shown = {}
        self._pane_sync_job = None
        self._card_resize_job = None
        self._pending_cw = None
        self._in_layout = False
        self._layout_pending = False
        self._cards = []
        self._card_wins = []
        self._empty_item = None
        try:
            self.font_size = int(TS.load_setting("font_size_v04", 10))
        except Exception:
            self.font_size = 10
        self.font_size = max(8, min(18, self.font_size))
        self._font_job = None
        self._font_targets = None
        self._last_snapshot = None    # 读取预设 / 撤销读取用
        self._preset_win = None
        self._pm_entries = []
        self._apply_ttk()
        self._build_ui()
        self._fill_tree()
        # 启动默认套用安全基线（主题门 10 项禁用），不是空白树。
        # 手动「加载上次启用」可以覆盖它。
        self.reset_safe()
        root.bind("<Configure>", self._on_resize)
        root.protocol("WM_DELETE_WINDOW", self._on_win_close)
        # ver0.61 批 10：三栏是无边框 Toplevel（叠在 body 壁纸 canvas 上），
        # 主窗映射/最小化/还原时同步显隐。
        root.bind("<Map>", self._on_root_map, add="+")
        root.bind("<Unmap>", self._on_root_unmap, add="+")
        root.bind_all("<FocusIn>", self._on_root_focus, add="+")
        # 新映射的对话框（Toplevel）要抬到三栏之上：Windows 上新开的 transient 对话
        # 框可能被 overrideredirect 的三栏窗盖住，映射后再补抬一次。
        root.bind_all("<Map>", self._on_dialog_map, add="+")
        # ver0.61 批 13：初始化 Win32 owner 与 WndProc 同步（映射后再确认一次，见 _on_root_map）
        try:
            root.after_idle(self._w32_install)
        except Exception:
            pass
        # ver0.61 批 2：旧版 state_last.json 自动迁成用户预设（幂等，只迁一次；
        # 失败不影响启动）。旧 save/load 按钮已移除，状态只走预设存档。
        try:
            PS.migrate_legacy_slot()
        except Exception:
            pass
        if os.environ.get("DHZ_GUI_DEMO"):
            self.after_demo()

    # ---------------- i18n helpers ----------------
    def T(self, key):
        return tr(key, self.lang)

    def plabel(self, key, sub=None):
        base = param_label(key, self.lang, PARAM_GROUP.get(key, key))
        if sub is None:
            return base
        if sub == "":
            return "%s · %s" % (base, "默认" if self.lang == "zh" else "default")
        return "%s · %s" % (base, cat_label(str(sub), self.lang))

    def gname(self, gkey, zh):
        return gate_label(gkey, zh, self.lang)

    def sname(self, name):
        return sub_label(name, self.lang)

    def gate_disp(self, gkey):
        zh = getattr(self, "_gate_disp", {}).get(gkey, gkey)
        return gate_label(gkey, zh, self.lang)

    def after_demo(self):
        gates = self.tree.get_children()
        for gid in gates[:4]:
            self.tree.item(gid, open=True)
        kids = self.tree.get_children(gates[1]) if len(gates) > 1 else []
        if kids:
            self.tree.selection_set(kids[0])
        self.count_var.set(5)
        self.generate()

    # ---------------- ver0.61 批 10：主题 / 颜色自定义 ----------------
    def _load_color_overrides(self):
        raw = TS.load_setting("color_overrides", {})
        if not isinstance(raw, dict):
            return {}
        out = {}
        for tname, ov in raw.items():
            if tname not in THEMES or not isinstance(ov, dict):
                continue
            good = {}
            for k, v in ov.items():
                if k in COLOR_ROLES and isinstance(v, str) and HEX_COLOR_RE.match(v):
                    good[k] = v.lower()
            if good:
                out[tname] = good
        return out

    def _theme_dict(self, name):
        d = dict(THEMES.get(name) or THEMES["dark"])
        ov = getattr(self, "_color_overrides", {}).get(name) or {}
        for k, v in ov.items():
            if k in d:
                d[k] = v
        return d

    def _theme_role_label(self, role):
        return self.T("color_role_" + role)

    def _theme_color(self, role, name=None):
        name = name or self.theme_name
        d = dict(THEMES.get(name) or THEMES["dark"])
        ov = getattr(self, "_color_overrides", {}).get(name) or {}
        return ov.get(role) or d.get(role, "#000000")

    def _set_theme(self, name):
        """齿轮菜单：日/夜间主题切换（保留该主题的自定义 RGB 覆盖）。"""
        if name not in THEMES or name == getattr(self, "theme_name", ""):
            return False
        self.theme_name = name
        self.theme = self._theme_dict(name)
        try:
            TS.save_setting("theme", name)
        except Exception:
            pass
        self._rebuild_ui()
        return True

    def _apply_color_overrides(self, overrides):
        """保存 RGB 覆盖并重建界面（theme/颜色修改统一入口）。"""
        clean = {}
        for tname, ov in (overrides or {}).items():
            if tname not in THEMES or not isinstance(ov, dict):
                continue
            good = {}
            for k, v in ov.items():
                if k in COLOR_ROLES and isinstance(v, str) and HEX_COLOR_RE.match(v):
                    good[k] = v.lower()
            if good:
                clean[tname] = good
        self._color_overrides = clean
        try:
            TS.save_setting("color_overrides", clean)
        except Exception:
            pass
        self.theme = self._theme_dict(self.theme_name)
        self._rebuild_ui()

    def _set_theme_color(self, role, rgb_or_hex, save=True):
        """单色设置（便于自检/快捷调用）：rgb 传 (r,g,b) 或 '#rrggbb'。"""
        if role not in COLOR_ROLES:
            return False
        if isinstance(rgb_or_hex, (tuple, list)) and len(rgb_or_hex) == 3:
            hx = _rgb_to_hex(*rgb_or_hex)
        else:
            hx = str(rgb_or_hex or "").strip().lower()
        if not HEX_COLOR_RE.match(hx):
            return False
        ov = {k: dict(v) for k, v in getattr(self, "_color_overrides", {}).items()}
        ov.setdefault(self.theme_name, {})[role] = hx
        self._color_overrides = ov
        if save:
            try:
                TS.save_setting("color_overrides", ov)
            except Exception:
                pass
            self.theme = self._theme_dict(self.theme_name)
            self._rebuild_ui()
        return True

    # ---------------- UI ----------------
    def _apply_ttk(self):
        t = self.theme
        try:
            st = ttk.Style(self.root)
            st.theme_use("clam")
            st.configure("Treeview", background=t["panel"], fieldbackground=t["panel"],
                         foreground=t["txt"], borderwidth=0, rowheight=self._tree_rowheight())
            st.map("Treeview", background=[("selected", t["blue"])],
                   foreground=[("selected", "#ffffff")])
            st.configure("TScrollbar", troughcolor=t["panel"], background=t["panel2"],
                         bordercolor=t["panel"], arrowcolor=t["dim"], relief="flat")
            st.map("TScrollbar", background=[("active", t["line"])])
            st.configure("Center.Vertical.TScrollbar", troughcolor=t["panel"],
                         background=t["line"], bordercolor=t["panel"],
                         arrowcolor=t["dim"], lightcolor=t["panel2"],
                         darkcolor=t["panel2"], gripcount=0)
            st.configure('TScale', background=t['panel'], troughcolor=t['panel2'])
            st.configure('Horizontal.TScale', background=t['panel'], troughcolor=t['panel2'], lightcolor=t['line'], darkcolor=t['line'])
            st.configure("TNotebook", background=t["panel"], borderwidth=0)
            st.configure("TNotebook.Tab", background=t["panel2"], foreground=t["dim"], padding=[10, 4])
            st.map("TNotebook.Tab", background=[("selected", t["panel"])],
                   foreground=[("selected", t["title"])])
        except Exception:
            pass

    def _disp(self, gkey, name):
        if gkey == "theme" and name == "":
            return self.T("none_theme")
        return cat_label(str(name), self.lang, gkey)

    def _tree_rowheight(self, fs=None):
        """按实际字体行高算 Treeview 行高，避免高 DPI 下字母下半截（g/p/y）被裁。"""
        fs = fs or getattr(self, "font_size", 10) or 10
        try:
            f1 = tkfont.Font(root=self.root, family=FONT_UI, size=fs)
            f2 = tkfont.Font(root=self.root, family=FONT_UI, size=fs, weight="bold")
            ls = max(f1.metrics("linespace"), f2.metrics("linespace"))
        except Exception:
            ls = fs + 10
        return max(24, ls + 10)

    def _fit_tree_col(self, event=None):
        try:
            w = int(getattr(event, "width", 0) or self.tree.winfo_width())
            if w > 20:
                self.tree.column("#0", width=max(80, w - 4))
        except Exception:
            pass

    def _surround(self, parent, fallback=None):
        try:
            return parent.cget("bg")
        except Exception:
            return fallback or self.theme["panel"]

    def _btn(self, parent, text, cmd, bg=None, fg=None, padx=10, bold=False, fs=None,
             pady=3):
        # ver0.61 批 6：自绘圆角按钮（圆润外框 + 3 层柔边 + 悬停/按下/禁用状态）。
        t = self.theme
        fill = bg or t["panel2"]
        text_fg = fg or t["txt"]
        surround = self._surround(parent, t["panel"])
        if fill == t["blue"]:
            outline = W.blend("#ffffff", fill, 0.55)
            hover_outline = W.blend("#ffffff", fill, 0.25)
        else:
            outline = W.blend(t["accent"], fill, 0.42)
            hover_outline = t["accent"]
        return W.RoundButton(parent, text=text, command=cmd, fill=fill, fg=text_fg,
                             outline=outline, surround=surround,
                             hover_outline=hover_outline, padx=padx, pady=pady, radius=11,
                             font=(FONT_UI, fs or 9, "bold" if bold else "normal"))

    def _check(self, parent, text, variable, command=None, bg=None, fg=None, fs=None, state="normal"):
        """ver0.61 批 6：统一样式的自绘勾选框（BooleanVar）。"""
        t = self.theme
        surround = bg or self._surround(parent, t["panel"])
        return W.RoundCheck(parent, text=text, variable=variable, command=command,
                            fg=fg or t["txt"], surround=surround,
                            outline=W.blend(t["accent"], surround, 0.45),
                            accent=t["blue"], font=(FONT_UI, fs or 9), state=state)

    def _radio(self, parent, text, variable, value, command=None, bg=None, fg=None, fs=None,
               state="normal"):
        """ver0.61 批 6：统一样式的自绘单选圈（variable + value）。"""
        t = self.theme
        surround = bg or self._surround(parent, t["panel"])
        return W.RoundRadio(parent, text=text, variable=variable, value=value, command=command,
                            fg=fg or t["txt"], surround=surround,
                            outline=W.blend(t["accent"], surround, 0.45),
                            accent=t["blue"], font=(FONT_UI, fs or 9), state=state)

    def _build_ui(self):
        t = self.theme
        self.root.title("%s · %s" % (self.T("app"), self.T("ver")))
        self.root.configure(bg=t["bg"])
        # 默认 1440 宽时顶栏右侧的“保存/复制”会被挤掉；
        # 这里按屏幕可用宽度收口，并把结果相关按钮移到结果标题栏。
        _dw, _dh = 1440, 920
        try:
            _dw = min(_dw, max(1120, self.root.winfo_screenwidth() - 40))
            _dh = min(_dh, max(700, self.root.winfo_screenheight() - 120))
        except Exception:
            pass
        self.root.geometry(os.environ.get("DHZ_GUI_GEOM", "%dx%d" % (_dw, _dh)))
        self.root.minsize(1120, 700)
        # 记住上次窗口大小与位置。
        _g = TS.load_setting("win_geom", "")
        if isinstance(_g, str) and _g.count("x") == 1 and ("+" in _g or "-" in _g[1:]):
            try:
                self.root.geometry(_g)
            except Exception:
                pass


        # 0.53 起顶栏分两行——上行身份/种子/条数/生成，下行开关组。
        # 窄窗口不再把「生成」或某个开关挤掉。
        bar = tk.Frame(self.root, bg=t["panel"], height=92)
        bar.pack(side="top", fill="x")
        bar.pack_propagate(False)
        self._topbar = bar
        row1 = tk.Frame(bar, bg=t["panel"], height=46)
        row1.pack(side="top", fill="x")
        row1.pack_propagate(False)
        row2 = tk.Frame(bar, bg=t["panel"], height=46)
        row2.pack(side="top", fill="x")
        row2.pack_propagate(False)

        # ver0.61 批 8：右上角两个主按钮放大；「清除本次生成」紧挨在「生成」左侧。
        self.generate_btn = self._btn(row1, self.T("generate"), self.generate, bg=t["blue"],
                                      fg="#ffffff", padx=22, bold=True, fs=11, pady=5)
        self.generate_btn.pack(side="right", padx=(8, 10), pady=4)
        self.clear_btn = self._btn(row1, self.T("clear_results"), self._clear_results,
                                   padx=18, fs=11, pady=5)
        self.clear_btn.pack(side="right", padx=(0, 0), pady=4)

        self.fs_var = tk.StringVar(value=str(self.font_size))

        # ver0.61 批 9：左上角齿轮总开关（样式管理器 / 恢复安全默认 / 使用说明）。
        self.gear_btn = self._btn(row1, "⚙", self._open_gear_menu, padx=7, fs=13, pady=2)
        self.gear_btn.pack(side="left", padx=(8, 2))
        tk.Frame(row1, bg=t["accent"], width=4).pack(side="left", fill="y", padx=(0, 10))
        tk.Label(row1, text=self.T("app"), bg=t["panel"], fg=t["title"],
                 font=(FONT_UI, 12, "bold")).pack(side="left")
        tk.Label(row1, text=" " + self.T("ver"), bg=t["panel"], fg=t["green"],
                 font=(FONT_UI, 9)).pack(side="left", padx=(2, 12))

        self.mode_var = tk.StringVar(value="solo")
        for txt, val in ((self.T("solo"), "solo"), (self.T("duo"), "duo")):
            self._radio(row1, txt, self.mode_var, val, self._switch_mode,
                        bg=t["panel"], fs=9).pack(side="left", padx=(4, 0))
        tk.Frame(row1, bg=t["line"], width=1, height=22).pack(side="left", padx=10)
        tk.Label(row1, text=self.T("seeds"), bg=t["panel"], fg=t["dim"],
                 font=(FONT_UI, 9)).pack(side="left", padx=(0, 4))
        self.seed_var = tk.IntVar(value=1)
        tk.Spinbox(row1, from_=1, to=99999999, width=9, textvariable=self.seed_var, bg=t["panel2"],
                   fg=t["txt"], insertbackground=t["txt"], relief="flat", bd=0,
                   buttonbackground=t["panel2"], font=(FONT_MONO, 9)).pack(side="left", ipady=3)
        self.rand_var = tk.BooleanVar(value=False)
        self._check(row1, self.T("rand"), self.rand_var, bg=t["panel"], fs=9).pack(
            side="left", padx=(8, 0))
        tk.Label(row1, text=self.T("count"), bg=t["panel"], fg=t["dim"],
                 font=(FONT_UI, 9)).pack(side="left", padx=(12, 4))
        self.count_var = tk.IntVar(value=10)
        tk.Spinbox(row1, from_=1, to=200, width=5, textvariable=self.count_var, bg=t["panel2"],
                   fg=t["txt"], insertbackground=t["txt"], relief="flat", bd=0,
                   buttonbackground=t["panel2"], font=(FONT_MONO, 9)).pack(side="left", ipady=3)
        # ver0.61 批 8：三栏收起/展开按钮移到右下角状态栏、语言切换左侧（见下）。

        self.nsfw_var = tk.BooleanVar(value=self.nsfw_on)
        self._check(row2, self.T("nsfw"), self.nsfw_var, self._on_nsfw,
                    bg=t["panel"], fs=9).pack(side="left", padx=(18, 10))
        self.break_var = tk.BooleanVar(value=self.break_on)
        self._check(row2, self.T("break_seg"), self.break_var, self._on_break,
                    bg=t["panel"], fs=9).pack(side="left", padx=(0, 10))
        self.furry_var = tk.BooleanVar(value=self.furry_on)
        self._check(row2, self.T("oneclick_furry"), self.furry_var, self._on_furry,
                    bg=t["panel"], fs=9).pack(side="left", padx=(0, 6))
        self.human_var = tk.BooleanVar(value=self.human_on)
        self._check(row2, self.T("oneclick_human"), self.human_var, self._on_human,
                    bg=t["panel"], fs=9).pack(side="left", padx=(0, 10))
        self.cap_var = tk.BooleanVar(value=self.cap_on)
        self._check(row2, self.T("caption_mode"), self.cap_var, self._on_caption,
                    bg=t["panel"], fs=9).pack(side="left", padx=(0, 10))
        self.weight_var = tk.BooleanVar(value=self.weights_on)
        self._check(row2, self.T("weights_mode"), self.weight_var, self._on_weights,
                    bg=t["panel"], fs=9).pack(side="left", padx=(0, 10))
        self.prepend_var = tk.BooleanVar(value=self.prepend_on)
        self._check(row2, self.T("prepend_mode"), self.prepend_var, self._on_prepend,
                    bg=t["panel"], fs=9).pack(side="left", padx=(0, 10))

        # ver0.61 批 10：body 改为整块 Canvas 壁纸；左/中/右三栏改为无边框 Toplevel，
        # 可设 -alpha 叠在壁纸上，实现「背景可见度」滑块与整窗背景图对齐/拖放。
        body = tk.Canvas(self.root, bg=t["bg"], highlightthickness=0, bd=0)
        body.pack(side="top", fill="both", expand=True)
        self.body = body
        body.bind("<Configure>", self._on_body_configure)
        body.bind("<ButtonPress-1>", self._bg_drag_start, add="+")
        body.bind("<B1-Motion>", self._bg_drag_move, add="+")
        body.bind("<ButtonRelease-1>", self._bg_drag_end, add="+")
        self._pane_wins = {}
        for _side in ("left", "center", "right"):
            _win = tk.Toplevel(self.root)
            _win.withdraw()
            _win.overrideredirect(True)
            try:
                _win.transient(self.root)
            except Exception:
                pass
            _pbg = t["panel"] if _side != "center" else t["bg"]
            _win.configure(bg=_pbg)
            _fr = tk.Frame(_win, bg=_pbg)
            _fr.pack(fill="both", expand=True)
            self._pane_wins[_side] = _win
            if _side == "left":
                self.left = _fr
            elif _side == "center":
                self.center = _fr
            else:
                self.right = _fr
        self.split_l = tk.Frame(self.body, bg=t["line"], width=8, cursor="sb_h_double_arrow")
        self.split_r = tk.Frame(self.body, bg=t["line"], width=8, cursor="sb_h_double_arrow")
        self.split_l.bind("<ButtonPress-1>", lambda e: self._pane_begin("left", e))
        self.split_l.bind("<B1-Motion>", self._pane_move)
        self.split_l.bind("<ButtonRelease-1>", self._pane_end)
        self.split_r.bind("<ButtonPress-1>", lambda e: self._pane_begin("right", e))
        self.split_r.bind("<B1-Motion>", self._pane_move)
        self.split_r.bind("<ButtonRelease-1>", self._pane_end)
        self._pane_geom = {}
        self._pane_last_shown = {}
        self._pane_side = None

        self._build_tree_panel()
        self._build_inspector(self.right)
        self._build_center()
        for _win in self._pane_wins.values():
            try:
                _win.bind("<F2>", lambda e: self.nb.select(1))
                _win.bind("<F3>", lambda e: self.nb.select(0))
            except Exception:
                pass
        self._apply_pane_alpha()
        self._apply_pane_layout()

        sb = tk.Frame(self.root, bg=t["panel"])
        sb.pack(side="bottom", fill="x")
        self.status = tk.Label(sb, text=self.T("ready"), anchor="w", bg=t["panel"], fg=t["dim"],
                               padx=12, pady=4, font=(FONT_UI, 9))
        self.status.pack(side="left", fill="x", expand=True)
        self._btn(sb, "A+", lambda: self._font(1), padx=6, fs=9).pack(side="right", padx=(2, 8))
        self._btn(sb, "A-", lambda: self._font(-1), padx=6, fs=9).pack(side="right", padx=2)
        tk.Label(sb, textvariable=self.fs_var, bg=t["panel"], fg=t["dim"], width=3,
                 anchor="center", font=(FONT_MONO, 9)).pack(side="right", padx=(0, 2))
        self._btn(sb, self.T("lang"), self.toggle_lang, padx=10, fs=9,
                  fg=t["accent"], bold=True).pack(side="right", padx=(2, 8))
        # ver0.61 批 8：三栏收起/展开开关（● 显示 / ○ 隐藏）放状态栏、语言切换左边。
        pane_bar = tk.Frame(sb, bg=t["panel"])
        pane_bar.pack(side="right", padx=(0, 6))
        self._pane_btns = {}
        for _side in ("left", "center", "right"):
            b = self._btn(pane_bar, "○ " + self.T("pane_" + _side),
                          lambda k=_side: self._toggle_pane(k), padx=8, fs=9, pady=2)
            b.pack(side="left", padx=(0, 4))
            self._pane_btns[_side] = b
        self._apply_fonts()
        if os.environ.get("DHZ_GUI_SELFTEST"):
            self.root.after(900, self._selftest_drag)

    # ---- 三栏拖拽调宽----
    def _pane_begin(self, side, e):
        self._pane_side = side
        self._pane_x0 = e.x_root
        self._pane_w0 = self.left_w if side == "left" else self.right_w
        (self.split_l if side == "left" else self.split_r).configure(bg=self.theme["accent"])

    def _pane_move(self, e):
        if not self._pane_side:
            return
        body_w = self.body.winfo_width()
        if body_w < 400:
            body_w = max(600, self.root.winfo_width() - 12)
        if self._pane_side == "left":
            w = self._pane_w0 + (e.x_root - self._pane_x0)
            hi = max(330, body_w - self.right_w - 400)
            w = max(330, min(w, hi))
            self.left_w = w
        else:
            w = self._pane_w0 - (e.x_root - self._pane_x0)
            hi = max(380, body_w - self.left_w - 400)
            w = max(380, min(w, hi))
            self.right_w = w
        self._apply_pane_layout()

    def _pane_end(self, _e=None):
        side, self._pane_side = self._pane_side, None
        self.split_l.configure(bg=self.theme["line"])
        self.split_r.configure(bg=self.theme["line"])
        if side == "left":
            TS.save_setting("pane_left_w", int(self.left_w))
        elif side == "right":
            TS.save_setting("pane_right_w", int(self.right_w))

    # ---- ver0.61 批 5：三栏收起/展开（落盘）----
    def _pane_shown(self):
        return {
            "left": "left" not in self.pane_hidden,
            "center": "center" not in self.pane_hidden,
            "right": ("right" not in self.pane_hidden) and (self.wide or self._right_pin),
        }

    def _pane_body_size(self):
        """body 画布尺寸；未映射（自检/刚建）时按主窗估算。"""
        try:
            bw, bh = int(self.body.winfo_width()), int(self.body.winfo_height())
        except Exception:
            bw, bh = 0, 0
        if bw < 20 or bh < 20:
            try:
                bw = max(600, int(self.root.winfo_width()) - 16)
            except Exception:
                bw = 1100
            try:
                bh = max(400, int(self.root.winfo_height()) - 126)
            except Exception:
                bh = 700
        return bw, bh

    def _pane_rects(self, bw, bh):
        """按显示状态算出三栏在 body 内的矩形（x, y, w, h）与拖条位置。"""
        shown = self._pane_shown()
        sl, sc, sr = shown["left"], shown["center"], shown["right"]
        rects = _calc_pane_rects(bw, bh, sl, sc, sr, self.left_w, self.right_w)
        splitters = {}
        if sc and sl and "left" in rects:
            splitters["split_l"] = (rects["left"][0] + rects["left"][2], 0, 8, bh)
        if sc and sr and "right" in rects:
            splitters["split_r"] = (rects["right"][0] - 8, 0, 8, bh)
        return shown, rects, splitters

    def _schedule_pane_sync(self):
        if getattr(self, "_pane_sync_job", None):
            try:
                self.root.after_cancel(self._pane_sync_job)
            except Exception:
                pass
        try:
            self._pane_sync_job = self.root.after(16, self._flush_pane_sync)
        except Exception:
            self._pane_sync_job = None

    def _flush_pane_sync(self):
        self._pane_sync_job = None
        self._apply_pane_layout()

    # ---- ver0.61 批 13：Win32 owner + WndProc 同步 ----
    def _w32_pane_hwnd(self, side):
        """三栏 wrapper HWND（TkTopLevel）；不读 Tk 之外的属性，可被 WndProc 安全调用。"""
        cache = getattr(self, "_w32_hwnd", None)
        if cache is None:
            cache = self._w32_hwnd = {}
        win = getattr(self, "_pane_wins", {}).get(side)
        if getattr(self, "_w32_rebuild", False):
            # 重建 UI 后旧 HWND 全部失效，首次取时重建缓存
            cache.clear()
            self._w32_rebuild = False
        h = cache.get(side)
        if h:
            return h
        if win is None:
            return None
        w3 = _w32()
        if not w3:
            return None
        try:
            win.update_idletasks()
            h = w3[2].GetParent(win.winfo_id())
        except Exception:
            h = None
        if h:
            cache[side] = int(h)
            return int(h)
        return None

    def _w32_root_hwnd(self):
        w3 = _w32()
        if not w3:
            return None
        try:
            h = w3[2].GetParent(self.root.winfo_id())
            return int(h) if h else None
        except Exception:
            return None

    def _w32_own_panes(self):
        """三栏设 Win32 owner=主窗：overrideredirect 的 transient 在 Tk 里不生效，
        三栏成了无主顶层窗，焦点切到对话框时会被主窗盖住 → 闪烁/抽搐。
        设 owner 后三栏永远压在主窗之上，新建对话框仍自然在它们之上。"""
        w3 = _w32()
        if not w3:
            return
        ctypes, _wintypes, u = w3
        rw = self._w32_root_hwnd()
        if not rw:
            return
        for side in ("left", "center", "right"):
            h = self._w32_pane_hwnd(side)
            if not h:
                continue
            try:
                u.SetWindowLongPtrW(h, -8, ctypes.c_void_p(rw))
            except Exception:
                pass

    def _w32_install(self):
        """在主窗真实 HWND（TkTopLevel 包装窗）上装 WndProc 子类，并给三栏设 owner。"""
        if getattr(self, "_w32_proc", None) is not None:
            self._w32_rebuild = True
            self._w32_own_panes()
            return
        w3 = _w32()
        if not w3:
            return
        ctypes, wintypes, u = w3
        rw = self._w32_root_hwnd()
        if not rw:
            return
        try:
            proc = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                                      wintypes.WPARAM, wintypes.LPARAM)(self._w32_wndproc)
            old = u.SetWindowLongPtrW(rw, -4, ctypes.cast(proc, ctypes.c_void_p))
            self._w32_root = rw
            self._w32_proc = proc
            self._w32_old = old
            self._w32_hwnd = {}
            self._native = None
            self._w32_own_panes()
        except Exception:
            self._w32_proc = None
            self._w32_root = None

    def _w32_call_old(self, hwnd, msg, wparam, lparam):
        w3 = _w32()
        if not w3 or not getattr(self, "_w32_old", None):
            return 0
        return w3[2].CallWindowProcW(self._w32_old, hwnd, msg, wparam, lparam)

    def _w32_wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == 0x0047:   # WM_WINDOWPOSCHANGED：主窗移动/缩放的同步时机
                self._w32_sync()
        except Exception:
            pass
        try:
            return self._w32_call_old(hwnd, msg, wparam, lparam)
        except Exception:
            return 0

    def _w32_sync(self):
        """WM_WINDOWPOSCHANGED 里直接按主窗新位置/尺寸搬三栏（不等 Tk 事件循环）。
        位置和尺寸只读 Win32 + 缓存，不调 Tk，拖动时三栏逐帧跟手。"""
        d = getattr(self, "_native", None)
        if not d:
            return
        w3 = _w32()
        if not w3:
            return
        ctypes, wintypes, u = w3
        rh = getattr(self, "_w32_root", 0)
        if not rh:
            return
        try:
            if not u.IsWindowVisible(rh) or u.IsIconic(rh):
                return
            rc = wintypes.RECT()
            u.GetClientRect(rh, ctypes.byref(rc))
            cw, ch = int(rc.right), int(rc.bottom)
            pt = wintypes.POINT(0, 0)
            u.ClientToScreen(rh, ctypes.byref(pt))
            ox, oy = int(pt.x), int(pt.y)
        except Exception:
            return
        if (cw, ch, ox, oy) != (d["cw"], d["ch"], d["ox"], d["oy"]):
            if (cw, ch) != (d["cw"], d["ch"]):
                nbw = max(1, d["bw"] + (cw - d["cw"]))
                nbh = max(1, d["bh"] + (ch - d["ch"]))
                rects = _calc_pane_rects(nbw, nbh, d["sl"], d["sc"], d["sr"], d["lw"], d["rw"])
                d["bw"], d["bh"] = nbw, nbh
                d["panes"] = {s: (d["bx"] + x, d["by"] + y, w, h)
                              for s, (x, y, w, h) in rects.items()}
            d["cw"], d["ch"], d["ox"], d["oy"] = cw, ch, ox, oy
            SWP = 0x0004 | 0x0010 | 0x0200   # NOZORDER | NOACTIVATE | NOOWNERZORDER
            hwnds = getattr(self, "_w32_hwnd", {})
            geom = getattr(self, "_pane_geom", None)
            for side, geo in d["panes"].items():
                if not d["vis"].get(side):
                    continue
                h = hwnds.get(side)
                if not h:
                    continue
                x, y, w, hh = geo
                try:
                    u.SetWindowPos(h, 0, int(ox + x), int(oy + y),
                                   max(1, int(w)), max(1, int(hh)), SWP)
                    # 让 Tk 侧的几何缓存同步，避免拖动后下一次 _apply_pane_layout 再抢一次几何
                    if isinstance(geom, dict):
                        geom[side] = (max(1, int(w)), max(1, int(hh)), int(ox + x), int(oy + y))
                except Exception:
                    pass
        # 主窗激活/对话框打开时 Windows 可能把主窗抬到三栏前面：每一拍顺带校正层级
        try:
            self._w32_raise_panes()
        except Exception:
            pass

    def _w32_above(self, h, ref):
        """h 是否在 z 序上位于 ref 之上（顶在前）。"""
        w3 = _w32()
        if not w3 or not h or not ref:
            return False
        u = w3[2]
        try:
            cur = u.GetTopWindow(0)
            while cur:
                cur = int(cur)
                if cur == int(h):
                    return True
                if cur == int(ref):
                    return False
                cur = u.GetWindow(cur, 2)
        except Exception:
            pass
        return False

    def _w32_raise_panes(self):
        """把落到主窗后面的三栏插回主窗正上方（不盖到已在其上的对话框/菜单）。"""
        w3 = _w32()
        if not w3:
            return
        ctypes, wintypes, u = w3
        rh = getattr(self, "_w32_root", 0)
        if not rh:
            return
        hwnds = getattr(self, "_w32_hwnd", {})
        vis = getattr(self, "_native", None)
        SWP = 0x0002 | 0x0001 | 0x0010 | 0x0200  # NOMOVE|NOSIZE|NOACTIVATE|NOOWNERZORDER
        for side, h in hwnds.items():
            if not h:
                continue
            try:
                if vis is not None and not vis.get("vis", {}).get(side):
                    continue
                if self._w32_above(h, rh):
                    continue
                # 实测 SetWindowPos(h, X) 把 h 插到 X 的下面：取紧贴主窗之上的那个窗口作
                # X，三栏就落在它下面、主窗上面；主窗在最顶时 prev=0 → HWND_TOP。
                prev = u.GetWindow(rh, 3)   # GW_HWNDPREV
                u.SetWindowPos(h, int(prev) if prev else 0, 0, 0, 0, 0, SWP)
            except Exception:
                pass

    def _fix_pane_stack(self):
        """三栏压在主窗上 → 已开的对话框再压在三栏上。"""
        self._w32_raise_panes()
        self._lift_dialogs()

    def _native_update(self, bw, bh, shown, rects, bx, by):
        """缓存三栏相对主窗客户区的几何，供 _w32_sync 在消息回调里直接用。"""
        w3 = _w32()
        if not w3:
            return
        ctypes, wintypes, u = w3
        rh = getattr(self, "_w32_root", 0)
        if not rh:
            return
        try:
            rc = wintypes.RECT()
            u.GetClientRect(rh, ctypes.byref(rc))
            cw, ch = int(rc.right), int(rc.bottom)
            pt = wintypes.POINT(0, 0)
            u.ClientToScreen(rh, ctypes.byref(pt))
            ox, oy = int(pt.x), int(pt.y)
        except Exception:
            return
        bx_r, by_r = int(bx - ox), int(by - oy)
        panes, vis = {}, {}
        for side, (x, y, w, h) in rects.items():
            panes[side] = (bx_r + int(x), by_r + int(y), int(w), int(h))
            win = self._pane_wins.get(side)
            try:
                vis[side] = bool(win is not None and win.winfo_viewable())
            except Exception:
                vis[side] = False
            if vis[side]:
                self._w32_pane_hwnd(side)
        self._native = {
            "cw": cw, "ch": ch, "ox": ox, "oy": oy,
            "bw": int(bw), "bh": int(bh), "bx": bx_r, "by": by_r,
            "sl": bool(shown.get("left")), "sc": bool(shown.get("center")),
            "sr": bool(shown.get("right")),
            "lw": int(self.left_w), "rw": int(self.right_w),
            "panes": panes, "vis": vis,
        }

    def _apply_pane_layout(self):
        if not hasattr(self, "body") or not getattr(self, "_pane_wins", None):
            return
        bw, bh = self._pane_body_size()
        shown, rects, splitters = self._pane_rects(bw, bh)
        self._pane_last_shown = dict(shown)
        bx = by = 0
        try:
            bx, by = self.body.winfo_rootx(), self.body.winfo_rooty()
        except Exception:
            pass
        mapped = False
        try:
            mapped = bool(self.root.winfo_ismapped())
        except Exception:
            pass
        if mapped and _w32() and getattr(self, "_w32_proc", None) is None:
            self._w32_install()
        for side, win in self._pane_wins.items():
            try:
                rect = rects.get(side)
                if rect and mapped:
                    x, y, w, h = rect
                    w, h = max(40, int(w)), max(40, int(h))
                    g = (w, h, int(bx + x), int(by + y))
                    # Windows 上三窗首次映射（deiconify）那一刻设置的几何会被丢弃成 +0+0，
                    # 必须先让它映射完，再在下一拍重设。
                    if not win.winfo_viewable():
                        win.deiconify()
                        self._schedule_pane_sync()
                        continue
                    if self._pane_geom.get(side) != g:
                        self._pane_geom[side] = g
                        win.geometry("%dx%d+%d+%d" % g)
                else:
                    self._pane_geom[side] = None
                    if win.winfo_viewable():
                        win.withdraw()
            except Exception:
                pass
        for name, w in (("split_l", getattr(self, "split_l", None)),
                        ("split_r", getattr(self, "split_r", None))):
            if w is None:
                continue
            r = splitters.get(name)
            try:
                if r and mapped:
                    x, y, sw, sh = r
                    w.place(x=int(x), y=0, width=int(sw), height=int(sh))
                    w.lift()
                else:
                    w.place_forget()
            except Exception:
                pass
        for side, b in getattr(self, "_pane_btns", {}).items():
            try:
                b.configure(
                    text=("● " if shown[side] else "○ ") + self.T("pane_" + side),
                    fg=self.theme["accent"] if shown[side] else self.theme["dim"])
            except Exception:
                pass
        if mapped:
            self._w32_own_panes()
            self._native_update(bw, bh, shown, rects, bx, by)

    def _on_root_map(self, e):
        if e.widget is not self.root:
            return
        try:
            # 先装 WndProc/owner（同步拖动与层级的基础），再重排三栏
            self.root.after_idle(self._w32_install)
            self.root.after_idle(self._apply_pane_layout)
            self.root.after(80, self._fix_pane_stack)
        except Exception:
            pass

    def _on_root_unmap(self, e):
        if e.widget is not self.root:
            return
        for win in getattr(self, "_pane_wins", {}).values():
            try:
                win.withdraw()
            except Exception:
                pass

    def _on_root_focus(self, e=None):
        # bind_all：只在「焦点所在顶层窗」真的变化时动作一次。
        # 不再每次 FocusIn 都抬三栏：那会在拖动/菜单/对话框间造成 z-order 抖动闪烁。
        w = getattr(e, "widget", None)
        try:
            top = w.winfo_toplevel() if w is not None else None
        except Exception:
            top = None
        if top is None or isinstance(top, tk.Menu):
            return
        panes = set(getattr(self, "_pane_wins", {}).values())
        if top in panes:
            top = self.root
        key = str(top)
        if key == getattr(self, "_focus_top", None):
            return
        self._focus_top = key
        self._focus_toplevel = top
        try:
            self.root.after_idle(self._flush_focus_lift)
        except Exception:
            pass

    def _flush_focus_lift(self):
        top = getattr(self, "_focus_toplevel", None)
        if top is None:
            return
        try:
            if not top.winfo_exists():
                return
        except Exception:
            return
        if top is self.root or top in set(getattr(self, "_pane_wins", {}).values()):
            self._fix_pane_stack()
        else:
            self._lift_dialog_now(top)

    def _flush_raise_panes(self):
        self._raise_job = None
        self._raise_panes()

    def _all_dialogs(self):
        """root 下面所有对话框 Toplevel（递归，排除三栏窗）。"""
        panes = set(getattr(self, "_pane_wins", {}).values())
        out = []
        try:
            stack = list(self.root.winfo_children())
        except Exception:
            stack = []
        while stack:
            w = stack.pop(0)
            if w in panes:
                continue
            try:
                stack.extend(w.winfo_children())
            except Exception:
                pass
            if isinstance(w, tk.Toplevel):
                out.append(w)
        return out

    def _lift_dialogs(self):
        """把已显示的对话框抬到三栏/主窗之上（已经在上面就不再抬，避免闪烁）。"""
        for w in self._all_dialogs():
            try:
                if not (w.winfo_exists() and w.winfo_viewable()):
                    continue
                w3 = _w32()
                if w3:
                    dw = w3[2].GetParent(w.winfo_id())
                    if dw:
                        refs = [getattr(self, "_w32_root", 0)]
                        nat = getattr(self, "_native", None) or {}
                        for s, h in getattr(self, "_w32_hwnd", {}).items():
                            if nat.get("vis", {}).get(s):
                                refs.append(h)
                        if all((not ref) or self._w32_above(int(dw), int(ref)) for ref in refs if ref):
                            continue
                w.lift()
            except Exception:
                pass

    def _lift_dialog_now(self, win):
        try:
            if win.winfo_exists() and win.winfo_viewable():
                win.lift()
        except Exception:
            pass

    def _on_dialog_map(self, e=None):
        w = getattr(e, "widget", None)
        if not isinstance(w, tk.Toplevel):
            return
        if w in set(getattr(self, "_pane_wins", {}).values()):
            return
        try:
            self.root.after_idle(self._fix_pane_stack)
            w.after(60, lambda: self._fix_pane_stack())
            w.after(180, lambda: self._fix_pane_stack())
        except Exception:
            pass

    def _raise_panes(self):
        """主窗/三栏激活时：三栏用 Win32 z 序压回主窗之上，对话框再压在三栏之上。"""
        self._w32_raise_panes()
        self._lift_dialogs()

    def _on_body_configure(self, e=None):
        # body 尺寸/位置变化：只做去抖同步，避免 Configure 风暴拖慢三栏切换
        self._schedule_pane_sync()
        self._schedule_bg_update()

    def _toggle_pane(self, side):
        if side not in ("left", "center", "right"):
            return
        if side in self.pane_hidden:
            self.pane_hidden.discard(side)
            if side == "right" and not self.wide:
                self._right_pin = True
        else:
            self.pane_hidden.add(side)
            if side == "right":
                self._right_pin = False
        try:
            TS.save_setting("panes_hidden", sorted(self.pane_hidden))
        except Exception:
            pass
        self._apply_pane_layout()
        # 新显示的三栏可能在 Win32 层级上盖过已开的对话框；重排后重压一次层级
        self._fix_pane_stack()

    def _build_tree_panel(self):
        t = self.theme
        h = tk.Frame(self.left, bg=t["panel"])
        h.pack(fill="x", padx=8, pady=(8, 4))
        tk.Label(h, text=self.T("gates"), bg=t["panel"], fg=t["title"], font=(FONT_UI, 10, "bold")).pack(side="left")
        self._btn(h, self.T("collapse"), self.collapse_all, padx=6).pack(side="right")
        sx = tk.Frame(self.left, bg=t["panel"])
        sx.pack(fill="x", padx=8)
        self.search = tk.Entry(sx, bg=t["panel2"], fg=t["txt"], insertbackground=t["txt"],
                               relief="flat", font=(FONT_UI, 9))
        self.search.pack(fill="x", ipady=4)
        self.search.insert(0, self.T("search_hint"))
        self.search.bind("<FocusIn>", lambda e: self.search.delete(0, "end") if self.search.get() == self.T("search_hint") else None)
        self.search.bind("<Return>", lambda e: self._filter_tree())

        st = tk.Frame(self.left, bg=t["panel"])
        st.pack(side="bottom", fill="x", padx=8, pady=(0, 4))
        tk.Label(st, text=self.T("selected"), bg=t["panel"], fg=t["dim"]).pack(side="left")
        self.sel_label = tk.Label(st, text="—", bg=t["panel"], fg=t["txt"])
        self.sel_label.pack(side="left")
        bb = tk.Frame(self.left, bg=t["panel"])
        self.bb = bb
        bb.pack(side="bottom", fill="x", padx=8, pady=(0, 4))
        for _c in range(2):
            bb.columnconfigure(_c, weight=1, uniform="bb")
        self._btn(bb, self.T("select_all"), self.select_all, padx=4, fs=self.font_size).grid(
            row=0, column=0, sticky="ew", padx=2, pady=2)
        self._btn(bb, "○ " + self.T("auto"), lambda: self.set_state("auto"), padx=4, fs=self.font_size).grid(
            row=0, column=1, sticky="ew", padx=2, pady=2)
        self._btn(bb, "● " + self.T("must"), lambda: self.set_state("req"), padx=4, fs=self.font_size).grid(
            row=1, column=0, sticky="ew", padx=2, pady=2)
        self._btn(bb, "✕ " + self.T("forbid"), lambda: self.set_state("forb"), padx=4, fs=self.font_size).grid(
            row=1, column=1, sticky="ew", padx=2, pady=2)
        self._btn(bb, "↺ " + self.T("safe_reset"), self.reset_safe, padx=4, fs=self.font_size).grid(
            row=2, column=0, sticky="ew", padx=2, pady=2)
        # 免责声明按钮去掉；后续「说明」按钮保留在齿轮菜单。
        # ver0.61 批 61B：左栏「说明」按钮直接换成 HOT 热度开关。
        self._hot_btn = self._btn(bb, self.T("hot_btn_on" if self.hot_on else "hot_btn_off"),
                                  self._on_hot, padx=4, fs=self.font_size)
        self._hot_btn.grid(row=2, column=1, sticky="ew", padx=2, pady=2)
        self._refresh_hot_btn()
        # ver0.61 批 9：样式入口拆成「读取 / 保存」两枚直连开关；样式管理器收进左上角齿轮。
        self.style_load_btn = self._btn(bb, self.T("style_load"), self._open_style_load,
                                        padx=4, fs=self.font_size)
        self.style_load_btn.grid(row=3, column=0, sticky="ew", padx=2, pady=2)
        self.style_save_btn = self._btn(bb, self.T("style_save"), self._open_style_save,
                                        padx=4, fs=self.font_size)
        self.style_save_btn.grid(row=3, column=1, sticky="ew", padx=2, pady=2)

        tf = tk.Frame(self.left, bg=t["panel"])
        tf.pack(fill="both", expand=True, padx=6, pady=6)
        self.tree = ttk.Treeview(tf, show="tree", selectmode="extended")
        self.tree.column("#0", width=300, minwidth=80, stretch=False)
        self.tree.bind("<Configure>", self._fit_tree_col, add="+")
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Double-1>", self._on_double)
        self.tree.bind("<Button-3>", self._on_right)
        self.tree.bind("<ButtonPress-1>", self._drag_start, add="+")
        self.tree.bind("<B1-Motion>", self._drag_move, add="+")
        self.tree.bind("<ButtonRelease-1>", self._drag_end, add="+")
        self.tree.bind("<ButtonRelease-1>", self._on_click_release, add="+")

    def _build_center(self):
        t = self.theme
        head = tk.Frame(self.center, bg=t["bg"])
        head.pack(fill="x", padx=14, pady=(10, 6))
        self.res_title = tk.Label(head, text=self.T("results"), bg=t["bg"], fg=t["title"],
                                  font=(FONT_UI, 11, "bold"))
        self.res_title.pack(side="left")
        self.res_count = tk.Label(head, text="", bg=t["bg"], fg=t["dim"],
                                  font=(FONT_UI, 9))
        self.res_count.pack(side="left", padx=(8, 0))
        # ver0.61 批 10：背景图相关设置全部收进左上角齿轮总开关（_open_bg_dialog）；
        # 标题栏不再放背景按钮，只留结果相关按钮。
        # 结果相关按钮从顶栏挪到这里，避免窄窗口下被挤没。
        self._btn(head, self.T("save_jsonl"), self.save_jsonl, padx=7).pack(side="right", padx=(2, 0))
        self._btn(head, self.T("copy_all"), self.copy_all, padx=7).pack(side="right", padx=(2, 0))
        wrap = tk.Frame(self.center, bg=t["bg"])
        wrap.pack(fill="both", expand=True, padx=(10, 6), pady=(0, 8))
        self.canvas = tk.Canvas(wrap, bg=t["bg"], highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview,
                           style="Center.Vertical.TScrollbar")
        self.canvas.configure(yscrollcommand=sb.set)
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        self.canvas.bind("<Configure>", self._on_canvas_resize)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self._card_wins = []
        self._empty_item = None
        self._bg_key = None
        self._bg_scaled = None
        self._load_center_bg()
        self._render_results()

    def _on_wheel(self, e):
        # 滚轮落在结果正文/卡片子控件上也要滚，不只画布空白处。
        steps = -int(e.delta / 120) if e.delta else 0
        if steps == 0:
            steps = -1 if e.delta > 0 else 1
        self.canvas.yview_scroll(steps, "units")
        return "break"

    def _bind_wheel_tree(self, w):
        try:
            w.bind("<MouseWheel>", self._on_wheel)
        except Exception:
            pass
        for c in w.winfo_children():
            self._bind_wheel_tree(c)

    def _on_canvas_resize(self, e):
        # 批 10 性能：Configure 事件会成串到达（三栏切换/拖拽时），去抖 30ms 合并成一次重排。
        self._pending_cw = getattr(e, "width", None)
        if getattr(self, "_card_resize_job", None):
            try:
                self.root.after_cancel(self._card_resize_job)
            except Exception:
                pass
        try:
            self._card_resize_job = self.root.after(30, self._flush_canvas_resize)
        except Exception:
            self._card_resize_job = None

    def _flush_canvas_resize(self):
        self._card_resize_job = None
        cw = getattr(self, "_pending_cw", None)
        self._apply_card_layout(cw)

    # ---- ver0.61 批 5：结果卡可拖选 + 中栏背景图 ----
    def _apply_card_layout(self, cw=None):
        cv = getattr(self, "canvas", None)
        if cv is None:
            return
        if getattr(self, "_in_layout", False):
            self._layout_pending = True
            return
        self._in_layout = True
        try:
            for _pass in range(3):
                if cw is None:
                    _w = cv.winfo_width()
                    cw = _w if _w > 50 else 700
                cw = max(200, int(cw))
                card_w = max(280, cw - 56)
                for wid in getattr(self, "_card_wins", []):
                    try:
                        cv.itemconfigure(wid, width=card_w)
                        cv.coords(wid, cw // 2, 8)
                    except Exception:
                        pass
                emp = getattr(self, "_empty_item", None)
                if emp:
                    try:
                        cv.itemconfigure(emp, width=max(200, cw - 60))
                        cv.coords(emp, 34, 36)
                    except Exception:
                        pass
                try:
                    cv.update_idletasks()
                except Exception:
                    pass
                for body in getattr(self, "_bodies", []):
                    self._fit_body_height(body)
                try:
                    cv.update_idletasks()
                except Exception:
                    pass
                y = 8
                for wid, card in zip(getattr(self, "_card_wins", []), getattr(self, "_cards", [])):
                    try:
                        cv.coords(wid, cw // 2, y)
                        h = card.winfo_reqheight()
                    except Exception:
                        h = 0
                    y += h + 10
                ch = max(1, cv.winfo_height())
                try:
                    cv.configure(scrollregion=(0, 0, cw, max(y, ch)))
                except Exception:
                    pass
                # 几何可能在布局过程中才稳定：宽度变了就按新宽度再来一遍。
                _w2 = cv.winfo_width()
                if _w2 > 50 and abs(_w2 - cw) > 1:
                    cw = _w2
                    continue
                break
        finally:
            self._in_layout = False
        if getattr(self, "_layout_pending", False):
            self._layout_pending = False
            try:
                self.root.after_idle(self._apply_card_layout)
            except Exception:
                pass

    def _fit_body_height(self, body):
        n = 1
        try:
            if body.winfo_width() > 50:
                c = body.count("1.0", "end", "displaylines")
                if isinstance(c, (tuple, list)):
                    c = c[0] if c else 1
                n = int(c or 1)
            else:
                n = int(body.index("end-1c").split(".")[0])
        except Exception:
            n = 1
        try:
            body.configure(height=max(1, n))
        except Exception:
            pass

    def _body_key(self, e):
        """结果正文键拦截：允许选字/复制，禁止编辑（粘贴、剪切、删除等）。"""
        ks = (getattr(e, "keysym", "") or "").lower()
        ctrl = bool(getattr(e, "state", 0) & 0x4)
        if ctrl and ks in ("c", "a", "insert"):
            return None
        if ks in ("left", "right", "up", "down", "home", "end", "prior", "next"):
            return None
        return "break"

    def _copy_selection(self, body):
        try:
            txt = body.get("sel.first", "sel.last")
        except Exception:
            txt = ""
        if txt:
            try:
                self.root.clipboard_clear()
                self.root.clipboard_append(txt)
            except Exception:
                pass
            self.status.configure(text=self.T("copied_one"))
        return "break"

    def _render_results(self):
        t = self.theme
        cv = getattr(self, "canvas", None)
        if cv is None:
            return
        for wid in getattr(self, "_card_wins", []):
            try:
                cv.delete(wid)
            except Exception:
                pass
        for w in getattr(self, "_cards", []):
            try:
                w.destroy()
            except Exception:
                pass
        if getattr(self, "_empty_item", None):
            try:
                cv.delete(self._empty_item)
            except Exception:
                pass
        self._empty_item = None
        self._card_wins = []
        self._cards = []
        self._bodies = []
        self.res_count.configure(text=("%d" % len(self.results)) if self.results else "")
        if not self.results:
            self._empty_item = cv.create_text(
                34, 36, text=self.T("empty"), fill=t["dim"], anchor="nw",
                justify="left", width=max(200, (cv.winfo_width() or 700) - 60),
                font=(FONT_UI, 10))
            self._apply_card_layout()
            self._schedule_bg_update()
            return
        for i, (s, _spec, prompt) in enumerate(self.results):
            prompt = self._card_text(i)
            card = tk.Frame(cv, bg=t["card"], highlightthickness=1,
                            highlightbackground=t["border"], highlightcolor=t["accent"])
            hd = tk.Frame(card, bg=t["card"])
            hd.pack(fill="x", padx=12, pady=(8, 2))
            tk.Label(hd, text=self.T("item_n") % (i + 1), bg=t["card"], fg=t["accent"],
                     font=(FONT_UI, 9, "bold")).pack(side="left")
            tk.Label(hd, text=self.T("seed_n") % s, bg=t["card"], fg=t["dim"],
                     font=(FONT_MONO, 9)).pack(side="left", padx=10)
            self._btn(hd, self.T("copy_one"), lambda i=i: self.copy_one(i), padx=8).pack(side="right")
            self._btn(hd, self.T("check_one"), lambda i=i: self.check_result(i), padx=8
                      ).pack(side="right", padx=4)
            # 正文改用只读式 Text：鼠标可拖选、Ctrl+C 复制选段，但禁止任何编辑。
            body = tk.Text(card, bd=0, relief="flat", bg=t["card"], fg=t["txt"],
                           wrap="word", height=1, width=1, padx=0, pady=0,
                           highlightthickness=0, insertwidth=0, takefocus=0,
                           font=(FONT_MONO, max(9, self.font_size - 2)))
            body.insert("1.0", prompt)
            body.bind("<Key>", self._body_key)
            body.bind("<<Paste>>", lambda e: "break")
            body.bind("<<Cut>>", lambda e: "break")
            body.bind("<<Clear>>", lambda e: "break")
            body.bind("<<PasteSelection>>", lambda e: "break")
            body.bind("<Control-c>", lambda e, b=body: self._copy_selection(b))
            body.bind("<Control-C>", lambda e, b=body: self._copy_selection(b))
            body.pack(anchor="w", fill="x", padx=12, pady=(2, 10))
            self._bodies.append(body)
            for w in (card, hd):
                w.bind("<Button-1>", lambda e, i=i: self.select_result(i))
            body.bind("<Button-1>", lambda e, i=i: self.select_result(i, scroll=False), add="+")
            wid = cv.create_window((0, 0), window=card, anchor="n", tags="result")
            self._card_wins.append(wid)
            self._cards.append(card)
            self._bind_wheel_tree(card)
        self._schedule_bg_update()
        self.select_result(min(self.selected, len(self.results) - 1), scroll=False)
        self._apply_card_layout()
        try:
            self.root.after_idle(self._apply_card_layout)
        except Exception:
            pass

    def select_result(self, i, scroll=True):
        if not self.results:
            return
        i = max(0, min(i, len(self.results) - 1))
        self.selected = i
        for j, card in enumerate(self._cards):
            card.configure(highlightbackground=self.theme["accent"] if j == i else self.theme["border"],
                           highlightthickness=2 if j == i else 1)
        try:
            self._apply_card_layout()
        except Exception:
            pass
        if scroll and i < len(self._card_wins):
            try:
                self.root.update_idletasks()
                coords = self.canvas.coords(self._card_wins[i])
                y = float(coords[1]) if coords else 0.0
                sr = str(self.canvas.cget("scrollregion")).replace(",", " ").split()
                total = float(sr[3]) if len(sr) >= 4 else max(1.0, float(self.canvas.winfo_height()))
                self.canvas.yview_moveto(max(0.0, (y - 8) / max(1.0, total)))
            except Exception:
                pass
        self._refresh_inspector()

    # ---- 中栏背景图 ----
    def _center_bg_dir(self):
        env = os.environ.get("DHZ_BG_DIR", "").strip()
        if env:
            return Path(os.path.abspath(env))
        base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
        return Path(base) / "DHZ" / "backgrounds"

    def _load_center_bg(self):
        self._bg_src = None
        path = getattr(self, "_center_bg_path", "")
        if not path:
            self._apply_pane_alpha()
            return
        try:
            if not os.path.isfile(path):
                self._apply_pane_alpha()
                return
            self._bg_src = tk.PhotoImage(master=self.root, file=path)
        except Exception:
            self._bg_src = None
        self._apply_pane_alpha()

    def _schedule_bg_update(self, delay=120):
        if getattr(self, "_bg_job", None):
            try:
                self.root.after_cancel(self._bg_job)
            except Exception:
                pass
        try:
            self._bg_job = self.root.after(int(delay), self._update_center_bg)
        except Exception:
            self._bg_job = None

    def _update_center_bg(self):
        self._bg_job = None
        self._draw_center_bg()

    def _scale_cover(self, src, cw, ch):
        iw, ih = max(1, src.width()), max(1, src.height())
        cw, ch = max(1, int(cw)), max(1, int(ch))
        target = max(cw / float(iw), ch / float(ih))
        best = None
        for s in range(1, 41):
            z = int(target * s)
            if z < target * s - 1e-9:
                z += 1
            if z < 1:
                z = 1
            if (iw * z) // s >= cw and (ih * z) // s >= ch:
                r = z / float(s)
                if best is None or r < best[0] - 1e-9:
                    best = (r, z, s)
        if best is None:
            z = int(target)
            if z < target - 1e-9:
                z += 1
            best = (target, max(1, z), 1)
        _r, z, s = best
        return self._scale_tcl(src, z, z, s, s)

    def _scale_contain(self, src, cw, ch):
        """适应：整图缩放到画布内（留边、不裁切）。"""
        iw, ih = max(1, src.width()), max(1, src.height())
        cw, ch = max(1, int(cw)), max(1, int(ch))
        target = min(cw / float(iw), ch / float(ih))
        best = None
        for s in range(1, 41):
            z = int(target * s)
            if z < 1:
                continue
            if (iw * z) // s <= cw and (ih * z) // s <= ch:
                r = z / float(s)
                if best is None or r > best[0] + 1e-9:
                    best = (r, z, s)
        if best is None:
            s = max(1, int(math.ceil(max(iw / float(cw), ih / float(ch)))))
            best = (1.0 / s, 1, s)
        _r, z, s = best
        return self._scale_tcl(src, z, z, s, s)

    def _scale_stretch(self, src, cw, ch):
        """拉伸：宽高分别按比例近似缩放（Tk photo copy -zoom/-subsample）。"""
        iw, ih = max(1, src.width()), max(1, src.height())
        cw, ch = max(1, int(cw)), max(1, int(ch))
        zx, sx = self._ratio_pair(cw / float(iw))
        zy, sy = self._ratio_pair(ch / float(ih))
        return self._scale_tcl(src, zx, zy, sx, sy)

    @staticmethod
    def _ratio_pair(t, limit=48):
        best = None
        for s in range(1, limit + 1):
            z = max(1, int(math.ceil(t * s - 1e-9)))
            r = z / float(s)
            err = abs(r - t)
            if best is None or err < best[0] - 1e-12:
                best = (err, z, s)
        if best is None:
            return 1, 1
        return best[1], best[2]

    def _scale_tcl(self, src, zx, zy, sx, sy):
        if (zx, zy, sx, sy) == (1, 1, 1, 1):
            return src
        dst = tk.PhotoImage(master=self.root)
        try:
            self.root.tk.call(dst, "copy", src, "-zoom", int(zx), int(zy),
                              "-subsample", int(sx), int(sy))
        except Exception:
            return src
        return dst

    def _bg_scaled_for(self, cw, ch):
        src = getattr(self, "_bg_src", None)
        if src is None:
            return None
        align = getattr(self, "_bg_align", "fill")
        path = getattr(self, "_center_bg_path", "")
        key = (path, align, int(cw), int(ch))
        cache = getattr(self, "_bg_cache", None)
        if cache is None:
            cache = self._bg_cache = {}
        if key in cache:
            return cache[key]
        try:
            if align == "fit":
                img = self._scale_contain(src, cw, ch)
            elif align == "center":
                img = src
            elif align == "stretch":
                img = self._scale_stretch(src, cw, ch)
            else:
                img = self._scale_cover(src, cw, ch)
        except Exception:
            img = src
        cache[key] = img
        if len(cache) > 8:
            for k in list(cache.keys())[:-6]:
                cache.pop(k, None)
        return img

    def _wallpaper_canvas(self):
        cv = getattr(self, "body", None)
        if cv is None or not hasattr(cv, "create_image"):
            return None
        return cv

    def _bg_center_offset(self, img, cw, ch, full):
        cx, cy = cw // 2, ch // 2
        if img is None or not full:
            return cx, cy
        iw, ih = max(1, img.width()), max(1, img.height())
        ox, oy = getattr(self, "_bg_off", [0, 0])
        try:
            ox, oy = int(ox), int(oy)
        except Exception:
            ox, oy = 0, 0
        max_x = max(0, (iw - cw) // 2)
        max_y = max(0, (ih - ch) // 2)
        ox = max(-max_x, min(max_x, ox))
        oy = max(-max_y, min(max_y, oy))
        self._bg_off = [ox, oy]
        return cx + ox, cy + oy

    def _draw_center_bg(self, cw=None, ch=None):
        # 批 10：壁纸画在 body（整窗工作区）canvas 上，三栏 Toplevel 以 -alpha 叠在上面。
        cv = self._wallpaper_canvas()
        if cv is None:
            return
        try:
            cv.delete("bg")
        except Exception:
            pass
        src = getattr(self, "_bg_src", None)
        if src is None:
            return
        if cw is None:
            cw = cv.winfo_width() or 0
        if ch is None:
            ch = cv.winfo_height() or 0
        if cw < 8 or ch < 8:
            cw, ch = max(cw, 700), max(ch, 500)
        cw, ch = int(cw), int(ch)
        img = self._bg_scaled_for(cw, ch)
        if img is None:
            return
        self._bg_scaled = img
        self._bg_key = (cw, ch, getattr(self, "_center_bg_path", ""), getattr(self, "_bg_align", "fill"))
        full = getattr(self, "_bg_align", "fill") in ("fill", "free")
        x, y = self._bg_center_offset(img, cw, ch, full)
        try:
            cv.create_image(x, y, anchor="center", image=img, tags="bg")
            cv.tag_lower("bg")
        except Exception:
            pass

    def _pick_center_bg(self):
        try:
            path = filedialog.askopenfilename(
                parent=self.root, title=self.T("bg_pick"),
                filetypes=[("PNG/GIF/PPM", "*.png *.gif *.ppm *.pgm"), ("All files", "*.*")])
        except Exception:
            path = ""
        if path:
            self.import_center_bg(path)

    def import_center_bg(self, src):
        try:
            src = str(src or "").strip()
            if not src or not os.path.isfile(src):
                raise ValueError("file not found")
            img = tk.PhotoImage(master=self.root, file=src)
            if img.width() < 1 or img.height() < 1:
                raise ValueError("empty image")
        except Exception as e:
            self.status.configure(text=self.T("bg_import_failed") % e)
            return ""
        try:
            dst_dir = self._center_bg_dir()
            dst_dir.mkdir(parents=True, exist_ok=True)
            if os.path.dirname(os.path.abspath(src)) == os.path.abspath(str(dst_dir)):
                dest = Path(os.path.abspath(src))
            else:
                base = os.path.basename(src)
                stem, ext = os.path.splitext(base)
                dest = dst_dir / base
                i = 1
                while dest.exists():
                    dest = dst_dir / ("%s_%d%s" % (stem, i, ext))
                    i += 1
                shutil.copy2(src, str(dest))
            self._center_bg_path = str(dest)
            TS.save_setting("center_bg_image", self._center_bg_path)
            self._bg_key = None
            self._bg_scaled = None
            self._bg_off = [0, 0]
            self._bg_cache = {}
            self._load_center_bg()
            self._apply_pane_alpha()
            self._schedule_bg_update(60)
            self.status.configure(text=self.T("bg_picked") % self._center_bg_path)
            return self._center_bg_path
        except Exception as e:
            self.status.configure(text=self.T("bg_import_failed") % e)
            return ""

    def clear_center_bg(self):
        old = getattr(self, "_center_bg_path", "")
        try:
            if old and os.path.dirname(os.path.abspath(old)) == os.path.abspath(str(self._center_bg_dir())):
                if os.path.isfile(old):
                    os.remove(old)
        except Exception:
            pass
        self._center_bg_path = ""
        self._bg_src = None
        self._bg_scaled = None
        self._bg_key = None
        self._bg_off = [0, 0]
        self._bg_cache = {}
        try:
            TS.save_setting("center_bg_image", "")
        except Exception:
            pass
        cv = self._wallpaper_canvas()
        if cv is not None:
            for tag in ("bg", "bgscrim"):
                try:
                    cv.delete(tag)
                except Exception:
                    pass
        self._apply_pane_alpha()
        self.status.configure(text=self.T("bg_cleared"))

    # ---- ver0.61 批 10：虚化可见度（三栏 Toplevel 透明度）/ 对齐 / 自由拖动 ----
    def _pane_alpha(self):
        """有壁纸时按 bg_fade（0-100）给三栏 Toplevel 算透明度。"""
        if getattr(self, "_bg_src", None) is None:
            return 1.0
        try:
            f = max(0, min(100, int(getattr(self, "_bg_fade", 40))))
        except Exception:
            f = 40
        return max(0.1, 1.0 - (f / 100.0) * 0.85)

    def _apply_pane_alpha(self):
        a = self._pane_alpha()
        for win in getattr(self, "_pane_wins", {}).values():
            try:
                win.attributes("-alpha", float(a))
            except Exception:
                pass

    def _flush_bg_fade(self):
        self._fade_job = None
        try:
            TS.save_setting("bg_fade", int(getattr(self, "_bg_fade", 40)))
        except Exception:
            pass

    def _set_bg_fade(self, v, persist=False):
        try:
            v = int(round(float(v)))
        except Exception:
            return None
        v = max(0, min(100, v))
        self._bg_fade = v
        self._apply_pane_alpha()
        if persist:
            self._flush_bg_fade()
        else:
            if getattr(self, "_fade_job", None):
                try:
                    self.root.after_cancel(self._fade_job)
                except Exception:
                    pass
            try:
                self._fade_job = self.root.after(250, self._flush_bg_fade)
            except Exception:
                self._fade_job = None
        return v

    def _set_bg_align(self, mode):
        if mode not in WALLPAPER_MODES:
            return False
        self._bg_align = mode
        self._bg_off = [0, 0]
        try:
            TS.save_setting("bg_align", mode)
        except Exception:
            pass
        self._schedule_bg_update(30)
        return True

    def _flush_bg_off(self):
        self._bg_off_job = None
        try:
            TS.save_setting("bg_offset", [int(self._bg_off[0]), int(self._bg_off[1])])
        except Exception:
            pass

    def _bg_drag_start(self, e):
        if getattr(self, "_bg_align", "fill") != "free" or getattr(self, "_bg_src", None) is None:
            return
        self._bg_drag = (int(e.x_root), int(e.y_root),
                         int(getattr(self, "_bg_off", [0, 0])[0]),
                         int(getattr(self, "_bg_off", [0, 0])[1]))

    def _bg_drag_move(self, e):
        d = getattr(self, "_bg_drag", None)
        if not d:
            return
        dx = int(e.x_root) - d[0]
        dy = int(e.y_root) - d[1]
        self._bg_off = [d[2] + dx, d[3] + dy]
        self._schedule_bg_update(16)

    def _bg_drag_end(self, e=None):
        if not getattr(self, "_bg_drag", None):
            return
        self._bg_drag = None
        if getattr(self, "_bg_off_job", None):
            try:
                self.root.after_cancel(self._bg_off_job)
            except Exception:
                pass
        try:
            self._bg_off_job = self.root.after(150, self._flush_bg_off)
        except Exception:
            self._bg_off_job = None

    def check_result(self, i):
        self.select_result(i)
        try:
            self.nb.select(0)
        except Exception:
            pass

    def check_selected(self):
        if not self.results:
            self.status.configure(text=self.T("pick_first"))
            return
        self.check_result(self.selected)
        self.status.configure(text=self.T("checked") % (self.selected + 1))

    def _build_inspector(self, parent):
        t = self.theme
        # 窄右栏时「结构检查 + 下拉 + 检查所选」会被挤掉，
        # 拆两行：标题和按钮一行，下拉单独一行占满宽度。
        head = tk.Frame(parent, bg=t["panel"])
        head.pack(fill="x", padx=10, pady=(10, 4))
        tk.Label(head, text=self.T("tabs_check"), bg=t["panel"], fg=t["title"],
                 font=(FONT_UI, 10, "bold")).pack(side="left")
        self._btn(head, self.T("check"), self.check_selected, padx=8).pack(side="right")
        self.pick_var = tk.StringVar(value=self.T("not_selected"))
        self.pick = ttk.Combobox(parent, textvariable=self.pick_var, state="readonly",
                                 font=(FONT_UI, 9), values=[])
        self.pick.pack(fill="x", padx=10, pady=(0, 6))
        self.pick.bind("<<ComboboxSelected>>", self._pick_changed)
        nb = ttk.Notebook(parent)
        nb.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        tab1 = tk.Frame(nb, bg=t["panel"])
        tab2 = tk.Frame(nb, bg=t["panel"])
        nb.add(tab1, text=self.T("tabs_check"))
        nb.add(tab2, text=self.T("tabs_params"))
        self.nb = nb

        top = tk.Frame(tab1, bg=t["panel"])
        top.pack(fill="x")
        self.insp_title = tk.Label(top, text=self.T("not_selected"), bg=t["panel"], fg=t["dim"])
        self.insp_title.pack(side="left", padx=10, pady=6)
        self.insp = tk.Text(tab1, bg=t["panel"], fg=t["txt"], relief="flat", wrap="word",
                            padx=10, pady=6, font=(FONT_UI, 9))
        self.insp.pack(fill="both", expand=True)
        self.insp.tag_configure("k", foreground="#7fb2ff")
        self.insp.tag_configure("v", foreground=t["txt"])
        self.insp.tag_configure("warn", foreground="#e5c07b")

        self.params = ParamsPanel(self, tab2)
        self.root.bind("<F2>", lambda e: nb.select(1))
        self.root.bind("<F3>", lambda e: nb.select(0))

    # ---------------- tree ----------------
    def _fill_tree(self):
        t = self.theme
        self.tree.tag_configure("gate", foreground="#ffffff",
                                font=(FONT_UI, self.font_size, "bold"))
        self.tree.tag_configure("auto", foreground=t["dim"])
        self.tree.tag_configure("req", foreground=t["blue"])
        self.tree.tag_configure("forb", foreground=t["red"])
        self.nodes.clear()
        self.node_paths.clear()
        self._iid_map = {}
        self.tree.delete(*self.tree.get_children())
        self._gate_disp = {}
        for gname, gkey, children in build_gates():
            self._gate_disp[gkey] = gname
            shown = self.gname(gkey, gname)
            n = len(children)
            gid = self.tree.insert("", "end", text="▸ %s%s" % (shown, " (%d)" % n if self.lang == "en" else "（%d）" % n),
                                   values=(gkey,), open=False, tags=("gate",))
            self.nodes[gid] = ("gate", gkey, gname, len(children))
            self.node_paths[gid] = (gkey,)
            self._add_children(gid, gkey, children, (gkey,))
        # 记录全量节点顺序，供搜索过滤在隐藏后恢复（detach 会断开 get_children 查找）。
        _all, _parents = [], {}
        def _collect(iid):
            _all.append(iid)
            for _ch in self.tree.get_children(iid):
                _parents[_ch] = iid
                _collect(_ch)
        for _gid in self.tree.get_children(""):
            _parents[_gid] = ""
            _collect(_gid)
        self._tree_all, self._tree_parents = _all, _parents
        # 关键联动说明放在首位
        self.tree.selection_set(self.tree.get_children()[0])
        self._on_select()

    def _add_children(self, parent, gkey, children, base=()):
        for cname, val in children:
            if isinstance(val, list):
                shown = self.sname(cname)
                cid = self.tree.insert(parent, "end", text="  ▸ %s%s" % (shown, " (%d)" % len(val) if self.lang == "en" else "（%d）" % len(val)),
                                       open=False)
                self.nodes[cid] = ("sub", gkey, cname, len(val))
                self.node_paths[cid] = tuple(base) + (cname,)
                self._add_children(cid, gkey, val, tuple(base) + (cname,))
            else:
                cid = self.tree.insert(parent, "end",
                                       text="     ○ %s%s" % (self._disp(gkey, cname),
                                                             ("  %s" % val) if val else ""),
                                       tags=("auto",))
                self.nodes[cid] = ("leaf", gkey, cname, val)
                self.node_paths[cid] = tuple(base) + (cname,)
                self._iid_map[(gkey, cname)] = cid

    def _filter_tree(self):
        q = self.search.get().strip().lower()
        if q == self.T("search_hint").lower():
            q = ""
        all_ids = getattr(self, "_tree_all", [])
        parents = getattr(self, "_tree_parents", {})
        if not all_ids:
            return
        kids = {}
        for iid in all_ids:
            p = parents.get(iid, "")
            if p:
                kids.setdefault(p, []).append(iid)
        keep = {}
        if not q:
            keep = {iid: True for iid in all_ids}
        else:
            for iid in reversed(all_ids):
                kind, gkey, name, _v = self.nodes.get(iid, ("", "", "", 0))
                own = False
                if kind == "gate":
                    own = (q in self.gname(gkey, name).lower()) or (q in str(name).lower())
                elif kind == "sub":
                    own = (q in str(name).lower()) or (q in self.sname(name).lower())
                else:
                    own = ((q in str(name).lower()) or (q in self.sname(name).lower())
                           or (q in self._disp(gkey, name).lower()))
                keep[iid] = own or any(keep.get(c) for c in kids.get(iid, ()))
        # 全部先摘除，再按原顺序重挂保留的节点，避免 detach 后丢子节点。
        for iid in all_ids:
            self.tree.detach(iid)
        for iid in all_ids:
            if not keep.get(iid):
                continue
            parent = parents.get(iid, "")
            if parent and not keep.get(parent):
                continue
            self.tree.reattach(iid, parent, "end")
            if q and (iid == parent):
                pass
        if q:
            for iid in all_ids:
                if keep.get(iid) and kids.get(iid):
                    self.tree.item(iid, open=True)

    def collapse_all(self):
        for gid in self.tree.get_children():
            self.tree.item(gid, open=False)

    def _on_select(self, _e=None):
        sel = self.tree.selection()
        if not sel:
            return
        info = self.nodes.get(sel[0])
        if not info:
            return
        kind, gkey, name, val = info
        if kind == "gate":
            self.sel_label.configure(text="%s / %s" % (self.gate_disp(gkey), self.T("all_words")))
        elif kind == "sub":
            self.sel_label.configure(text="%s / %s" % (self.gate_disp(gkey), self.sname(name)))
        else:
            self.sel_label.configure(text="%s / %s" % (self.gate_disp(gkey), self._disp(gkey, name)))
        st = self.state.get((gkey, name) if kind == "leaf" else gkey, "auto")
        self._mark(sel[0], kind, name, st)

    def _on_click_release(self, ev):
        if getattr(self, "_drag_moved", False):
            return
        iid = self.tree.identify_row(ev.y)
        info = self.nodes.get(iid) if iid else None
        if not info or info[0] not in ("gate", "sub"):
            return
        try:
            elem = str(self.tree.identify_element(ev.x, ev.y))
        except Exception:
            elem = ""
        if "indicator" in elem:          # 三角图标交给 ttk 原生，别双触发
            return
        now = time.time()
        if now - getattr(self, "_last_toggle_t", 0) < 0.35:   # 双击只翻一次
            return
        self._last_toggle_t = now
        self.tree.item(iid, open=not self.tree.item(iid, "open"))

    def _mark(self, iid, kind, name, st):
        if kind == "leaf":
            gkey = (self.nodes.get(iid) or ("", "", "", 0))[1]
            txt = "   " + STATE_MARK[st] + " " + self._disp(gkey, name)
            self.tree.item(iid, text=txt, tags=(st,))
        else:
            self.tree.item(iid, tags=("gate",))

    def _on_double(self, _e=None):
        sel = self.tree.selection()
        if not sel:
            return
        info = self.nodes.get(sel[0])
        if not info:
            return
        if info[0] == "leaf":
            self._inline_rename(sel[0])

    def _inline_rename(self, iid):
        info = self.nodes.get(iid)
        path = self.node_paths.get(iid) or ()
        if not info or info[0] != "leaf" or len(path) < 2:
            return
        _, gkey, old, _val = info
        try:
            box = self.tree.bbox(iid, "#0")
        except Exception:
            box = ()
        if not box:
            return
        x, y, w, h = box
        ed = tk.Entry(self.tree, bg=self.theme["panel2"], fg=self.theme["txt"],
                      insertbackground=self.theme["txt"], relief="flat", bd=0,
                      font=(FONT_UI, max(9, self.font_size)))
        ed.place(x=x + 14, y=y, width=max(160, w - 14), height=max(20, h))
        ed.insert(0, old)
        ed.select_range(0, "end")
        ed.focus_set()
        done = {"v": False}

        def commit(_e=None):
            if done["v"]:
                return
            done["v"] = True
            new = ed.get().strip()
            ed.destroy()
            if new and new != old:
                ok, msg = TS.rename_leaf(gkey, tuple(path[1:-1]), old, new)
                if ok:
                    if (gkey, old) in self.state:
                        self.state[(gkey, new)] = self.state.pop((gkey, old))
                    self._reload_tree()
                    self.status.configure(text=msg)
                else:
                    self.status.configure(text=msg)
            else:
                self._reload_tree()

        def cancel(_e=None):
            done["v"] = True
            ed.destroy()

        ed.bind("<Return>", commit)
        ed.bind("<Escape>", cancel)
        ed.bind("<FocusOut>", commit)

    def _reload_tree(self):
        self._fill_tree()

    def _ask_tag(self, gkey, branch_path):
        tag = simpledialog.askstring(self.T("add_tag"), self.T("tag_prompt"), parent=self.root)
        if not tag:
            return
        w = simpledialog.askinteger(self.T("add_tag"), self.T("tag_weight"),
                                    initialvalue=TS.DEFAULT_WEIGHT, minvalue=1, maxvalue=100,
                                    parent=self.root)
        if w is None:
            return
        ok, msg = TS.add_leaf(gkey, tuple(branch_path), tag.strip(), int(w))
        if ok:
            self._reload_tree()
        self.status.configure(text=msg)

    def _ask_branch(self, gkey, parent_path):
        name = simpledialog.askstring(self.T("add_branch"), self.T("branch_prompt"), parent=self.root)
        if not name:
            return
        ok, msg = TS.add_branch(gkey, tuple(parent_path), name.strip())
        if ok:
            self._reload_tree()
        self.status.configure(text=msg)

    def _ask_species(self, gkey, branch_path):
        """物种最小表单：类群 / 体表 / 默认体色；只存词与展示，不改 131 表。"""
        win = tk.Toplevel(self.root)
        win.title(self.T("add_species"))
        win.transient(self.root)
        win.configure(bg=self.theme["panel"])
        vals = {}
        for i, (key, label) in enumerate((("grp", self.T("sp_group")),
                                          ("surface", self.T("sp_surface")),
                                          ("color", self.T("sp_color")))):
            tk.Label(win, text=label, bg=self.theme["panel"], fg=self.theme["txt"]).grid(
                row=i, column=0, sticky="w", padx=10, pady=6)
            e = tk.Entry(win, bg=self.theme["panel2"], fg=self.theme["txt"],
                         insertbackground=self.theme["txt"], width=34, font=(FONT_UI, 9))
            e.grid(row=i, column=1, sticky="we", padx=10, pady=6)
            vals[key] = e
        vals["surface"].insert(0, "fur")
        tk.Label(win, text=self.T("sp_name"), bg=self.theme["panel"], fg=self.theme["dim"]).grid(
            row=3, column=0, sticky="w", padx=10, pady=6)
        nm = tk.Entry(win, bg=self.theme["panel2"], fg=self.theme["txt"],
                      insertbackground=self.theme["txt"], width=34, font=(FONT_UI, 9))
        nm.grid(row=3, column=1, sticky="we", padx=10, pady=6)

        def ok():
            name = nm.get().strip()
            if not name:
                return
            bpath = tuple(branch_path) + (self.T("sp_custom"),)
            TS.add_branch(gkey, tuple(branch_path), self.T("sp_custom"))
            TS.add_leaf(gkey, bpath, name, 100, meta={
                "group": vals["grp"].get().strip(),
                "surface": vals["surface"].get().strip(),
                "color": vals["color"].get().strip(),
            })
            win.destroy()
            self._reload_tree()

        self._btn(win, self.T("save"), ok, bg=self.theme["blue"], fg="#fff",
                  padx=14).grid(row=4, column=1, sticky="e", padx=10, pady=10)
        self._btn(win, self.T("cancel"), win.destroy, bg=self.theme["panel2"],
                  fg=self.theme["txt"], padx=14).grid(row=4, column=0, sticky="w", padx=10, pady=10)
        win.grab_set()

    def _on_right(self, e):
        iid = self.tree.identify_row(e.y)
        if not iid:
            return
        self.tree.selection_set(iid)
        info = self.nodes.get(iid)
        path = self.node_paths.get(iid) or ()
        if not info or not path:
            return
        kind, gkey, name, _val = info
        _t = self.theme
        menu = tk.Menu(self.root, tearoff=0, bg=_t["panel2"], fg=_t["txt"],
                       activebackground=_t["blue"], activeforeground="#ffffff",
                       font=(FONT_UI, 9))
        if kind == "leaf":
            menu.add_command(label=self.T("ctx_rename"), command=lambda: self._inline_rename(iid))
            menu.add_command(label=self.T("ctx_delete_tag"),
                             command=lambda: self._delete_leaf(gkey, name))
            menu.add_separator()
            menu.add_command(label=self.T("ctx_restore_gate"), command=lambda: self._restore_gate(gkey))
        else:
            menu.add_command(label=self.T("ctx_add_tag"),
                             command=lambda: self._ask_tag(gkey, tuple(path[1:])))
            menu.add_command(label=self.T("ctx_add_branch"),
                             command=lambda: self._ask_branch(gkey, tuple(path[1:])))
            if kind == "gate" and gkey == "species":
                menu.add_command(label=self.T("ctx_add_species"),
                                 command=lambda: self._ask_species(gkey, tuple(path[1:])))
            if kind == "sub":
                menu.add_separator()
                menu.add_command(label=self.T("ctx_rename_branch"),
                                 command=lambda: self._rename_branch(gkey, tuple(path[1:])))
                menu.add_command(label=self.T("ctx_delete_branch"),
                                 command=lambda: self._delete_branch(gkey, tuple(path[1:])))
            menu.add_separator()
            menu.add_command(label=self.T("ctx_restore_gate"), command=lambda: self._restore_gate(gkey))
        try:
            menu.tk_popup(e.x_root, e.y_root)
        finally:
            menu.grab_release()

    def _ask(self, title, msg):
        """自绘确认框：按钮跟界面语言走（messagebox 按钮会被系统语言锁死）。"""
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=self.theme["bg"])
        win.transient(self.root)
        win.resizable(False, False)
        tk.Label(win, text=msg, bg=self.theme["bg"], fg=self.theme["txt"],
                 justify="left", wraplength=420).pack(padx=18, pady=(16, 12))
        row = tk.Frame(win, bg=self.theme["bg"])
        row.pack(pady=(0, 14))
        ans = {"v": False}
        def _yes():
            ans["v"] = True
            win.destroy()
        self._btn(row, self.T("yes"), _yes, padx=12).pack(side="left", padx=6)
        self._btn(row, self.T("no"), win.destroy, padx=12).pack(side="left", padx=6)
        win.bind("<Return>", lambda e: _yes())
        win.bind("<Escape>", lambda e: win.destroy())
        win.update_idletasks()
        gx = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_reqwidth()) // 2
        gy = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_reqheight()) // 3
        win.geometry("+%d+%d" % (max(0, gx), max(0, gy)))
        win.grab_set()
        win.wait_window()
        return ans["v"]

    def _delete_leaf(self, gkey, name):
        if not self._ask(self.T("confirm"), self.T("confirm_tag") % name):
            return
        TS.hide_leaf(gkey, name)
        self.state.pop((gkey, name), None)
        self._reload_tree()
        self.status.configure(text=self.T("deleted_tag") % name)

    def _delete_branch(self, gkey, path):
        name = path[-1] if path else ""
        if not self._ask(self.T("confirm"), self.T("confirm_branch") % name):
            return
        TS.hide_branch(gkey, tuple(path))
        self._reload_tree()
        self.status.configure(text=self.T("deleted_branch") % name)

    def _rename_branch(self, gkey, path):
        old = path[-1] if path else ""
        new = simpledialog.askstring(self.T("ctx_rename_branch"), self.T("branch_prompt"),
                                     initialvalue=old, parent=self.root)
        if not new or new.strip() == old:
            return
        ok, msg = TS.rename_branch(gkey, tuple(path), new.strip())
        if ok:
            self._reload_tree()
        self.status.configure(text=msg)

    def _restore_gate(self, gkey):
        TS.restore_gate(gkey)
        self._reload_tree()
        self.status.configure(text=self.T("restored"))

    def _visible_rows(self):
        rows = []

        def walk(parent):
            for iid in self.tree.get_children(parent):
                rows.append(iid)
                if self.tree.item(iid, "open"):
                    walk(iid)

        walk("")
        return rows

    def select_all(self):
        rows = [iid for iid, info in self.nodes.items() if info[0] == "leaf"]
        for iid, info in self.nodes.items():
            if info[0] != "leaf":
                try:
                    self.tree.item(iid, open=True)
                except Exception:
                    pass
        self.tree.selection_remove(self.tree.selection())
        self.tree.selection_set(rows)
        self.status.configure(text=self.T("sel_words") % len(rows))

    def _selftest_drag(self):
        rows = self._visible_rows()
        if len(rows) < 14:
            self._log("selftest rows too few %d" % len(rows))
            return
        try:
            y1 = self.tree.bbox(rows[2], "#0")[1] + 4
            y2 = self.tree.bbox(rows[12], "#0")[1] + 4
        except Exception as e:
            self._log("selftest bbox fail %s" % e)
            return

        class E:
            pass

        e = E(); e.y = y1
        self._drag_start(e)
        e2 = E(); e2.y = y2
        self._drag_move(e2)
        self._drag_end(e2)
        self._log("selftest done sel=%d rows=%d..%d" % (len(self.tree.selection()), 2, 12))
        self.status.configure(text=self.T("drag_sel") % len(self.tree.selection()))

    def _log(self, msg):
        import os, datetime
        if not os.environ.get('DHZ_GUI_LOG'):
            return
        try:
            base = os.environ.get("DHZ_ROOT") or "."
            d = os.path.join(base, "build")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, "gui_drag.log"), "a", encoding="utf-8") as f:
                f.write("%s %s\n" % (datetime.datetime.now().strftime("%H:%M:%S"), msg))
        except Exception:
            pass

    def _drag_start(self, ev):
        self._drag_moved = False
        self._press_xy = (ev.x, ev.y)
        self._press_t = time.time()
        self._press_y = ev.y
        self._drag_anchor = self.tree.identify_row(ev.y)
        self._log('press y=%s iid=%s' % (ev.y, self._drag_anchor))

    def _drag_move(self, ev):
        anchor = getattr(self, "_drag_anchor", "")
        if not anchor:
            return
        if abs(ev.y - getattr(self, "_press_y", ev.y)) < 5:
            return
        cur = self.tree.identify_row(ev.y)
        if not cur:
            return
        rows = self._visible_rows()
        try:
            a = rows.index(anchor)
            b = rows.index(cur)
        except ValueError:
            return
        if a > b:
            a, b = b, a
        self._drag_moved = True
        self.tree.selection_set(rows[a:b + 1])
        self._log("move y=%s cur=%s range=%s..%s n=%d sel=%d" % (ev.y, cur, a, b, b - a + 1, len(self.tree.selection())))
        self.status.configure(text=self.T("drag_box") % (b - a + 1))
        return "break"

    def _drag_end(self, ev):
        self._drag_anchor = ""
        try:
            self.tree.focus_set()
        except Exception:
            pass
        self._log("end y=%s sel=%d" % (getattr(ev, "y", -1), len(self.tree.selection())))
        sel = self.tree.selection()
        if len(sel) > 1:
            self.status.configure(text=self.T("drag_box") % len(sel))

    def _leaves_under(self, iid):
        info = self.nodes.get(iid)
        if info and info[0] == "leaf":
            return [iid]
        out = []
        for ch in self.tree.get_children(iid):
            out.extend(self._leaves_under(ch))
        return out

    def set_state(self, st):
        sel = self.tree.selection()
        if not sel:
            self.status.configure(text=self.T("sel_none"))
            return
        ids = []
        for iid in sel:
            ids.extend(self._leaves_under(iid))
        ids = list(dict.fromkeys(ids))
        if not ids:
            self.status.configure(text=self.T("sel_leaf_none"))
            return
        for iid in ids:
            kind, gkey, name, _val = self.nodes[iid]
            if name == "gigantic/hyper":
                # J：「必须」= 该组至少一个，不再把全部 gigantic_*/hyper_* 批量设为必须。
                # 「禁止」仍批量禁止全部成员（阻止超级词泄漏）。
                if st == "req":
                    self.state[(gkey, name)] = "req"
                    self._mark(iid, kind, name, st)
                    self.status.configure(text="%s → ≥1" % name)
                    continue
                hit = 0
                for jid, (k2, gk2, n2, _v2) in list(self.nodes.items()):
                    if k2 != "leaf" or n2 == name:
                        continue
                    toks = set(re.split(r"[_\-]", str(n2).lower()))
                    if toks & {"gigantic", "hyper"}:
                        self.state[(gk2, n2)] = st
                        self._mark(jid, "leaf", n2, st)
                        hit += 1
                self.state[(gkey, name)] = st
                self._mark(iid, kind, name, st)
                self.status.configure(text="%s → %d" % (name, hit))
                continue
            self.state[(gkey, name)] = st
            self._mark(iid, kind, name, st)
        label = {"auto": self.T("auto"), "req": self.T("must"), "forb": self.T("forbid")}[st]
        self.safe_form = False
        self.status.configure(text=self.T("set_n") % (len(ids), label))

    # 品味批量开关：这些名字只作用于一组叶子/引擎形态，
    # 不进 must/forbid 词表，避免把组名当标签写进提示词。
    TASTE_KEYS = {"gigantic/hyper", "taur", "feral", "serpentine"}
    SAFE_TOKENS = {"taur", "feral", "serpentine", "vore", "tentacle", "tentacles", "goo",
                   "bdsm", "bondage", "collar", "leash", "cuff", "bound",
                   "incest", "incestuous", "mommy", "daddy",
                   "gigantic", "hyper", "bestiality"}

    def _safe_hit(self, name):
        toks = set(re.split(r"[_\-]", str(name).lower()))
        return bool(toks & self.SAFE_TOKENS)

    def reset_safe(self):
        """新安全默认档 —
        画质门、画师门、主题门（除 None 外全部，含 10 个主题与 POV 细支）禁止；
        其余所有树标签默认（auto）。"""
        self.state.clear()
        n = 0
        for iid, (kind, gkey, name, _val) in list(self.nodes.items()):
            if kind != "leaf":
                continue
            if gkey in ("quality", "artist") or (gkey == "theme" and name != ""):
                self.state[(gkey, name)] = "forb"
                self._mark(iid, "leaf", name, "forb")
                n += 1
            else:
                self._mark(iid, "leaf", name, "auto")
        self.safe_form = False
        self.status.configure(text=self.T("safe_done") % n)

    # ---------------- 启用状态单槽存档 ----------------
    def _leaf_iid(self, gkey, name):
        iid = getattr(self, "_iid_map", {}).get((gkey, name))
        if iid in self.nodes:
            return iid
        for iid, (kind, gk, n, _v) in self.nodes.items():
            if kind == "leaf" and gk == gkey and n == name:
                return iid
        return None

    def _reset_all_states(self):
        self.state.clear()
        for iid, (kind, gkey, name, _v) in list(self.nodes.items()):
            if kind == "leaf":
                self._mark(iid, "leaf", name, "auto")

    def _save_state(self):
        n = sum(1 for v in self.state.values() if v in ("req", "forb"))
        if not TS.save_state(self.state):
            self.status.configure(text=self.T("save_state_fail"))
            return
        self.status.configure(text=self.T("saved_state") % n)

    def _load_state(self):
        states, saved_at = TS.load_state()
        if states is None:
            self.status.configure(text=self.T("no_saved_state"))
            return
        self._apply_states(states, saved_at)

    def _apply_states(self, states, saved_at="", merge=False):
        """套用状态行：[(gkey, name, st)] / {gkey:{name:st}} / {(g,n):st}。

        返回 {"hit","skip","skipped"}；当前树里没有的叶子跳过并记入 skipped。
        """
        if isinstance(states, dict) and states and all(
                isinstance(k, tuple) and len(k) == 2 for k in states.keys()):
            rows = [[k[0], k[1], v] for k, v in states.items()]
        else:
            rows = PS.normalize_states(states) if states else []
        if not merge:
            self._reset_all_states()
        rows = PS.normalize_states(rows)
        hit = 0
        skipped = []
        for gkey, name, st in rows:
            if gkey in ("camera_aux", "辅助视角"):
                gkey = "camera"  # 旧样式/旧存档兼容：辅助视角并入机位单槽
            iid = self._leaf_iid(gkey, name)
            if iid is None:
                skipped.append((gkey, name))
                continue
            self.state[(gkey, name)] = st
            self._mark(iid, "leaf", name, st)
            hit += 1
        if not merge:
            self.safe_form = False
        skip = len(skipped)
        msg = self.T("loaded_state") % (hit, skip)
        if saved_at:
            msg += " · " + saved_at
        self.status.configure(text=msg)
        return {"hit": hit, "skip": skip, "skipped": skipped}

    # ---------------- ver0.61 预设存档 / 管理器 ----------------
    def _preset_label(self, src):
        """预设显示名：跟当前语言选 name_en/name，缺失回落另一语言/备注/id。"""
        if isinstance(src, dict) and isinstance(src.get("preset"), dict):
            p = src["preset"]
            entry = src
        elif isinstance(src, dict):
            p = src
            entry = None
        else:
            return ""
        lang = getattr(self, "lang", "en")
        def _txt(key):
            v = p.get(key)
            return v.strip() if isinstance(v, str) else ""
        if lang == "en":
            label = _txt("name_en") or _txt("name")
        else:
            label = _txt("name") or _txt("name_en")
        if not label and entry is not None:
            label = str(entry.get("name_en" if lang == "en" else "name") or "").strip()
            if not label:
                label = str(entry.get("name") or "").strip()
        if not label:
            label = _txt("note").split("：")[0].strip() if _txt("note") else ""
        return label or str(p.get("id") or (entry.get("id") if entry else "") or "?")

    def _current_overlay(self):
        try:
            ov = TS.load_overlay()
            if isinstance(ov, dict):
                return copy.deepcopy(ov)
        except Exception:
            pass
        return {"version": 1, "gates": {}}

    def _switch_snapshot(self):
        vals = {
            "nsfw": bool(getattr(self, "nsfw_on", False)),
            "break": bool(getattr(self, "break_on", True)),
            "furry": bool(getattr(self, "furry_on", True)),
            "human": bool(getattr(self, "human_on", False)),
            "caption": bool(getattr(self, "cap_on", False)),
            "weights": bool(getattr(self, "weights_on", True)),
            "prepend": bool(getattr(self, "prepend_on", False)),
            "hot": bool(getattr(self, "hot_on", False)),
        }
        return {k: vals[k] for k in PS.SWITCH_KEYS if k in vals}

    def _current_prefs(self):
        geom = ""
        try:
            geom = str(self.root.geometry())
        except Exception:
            geom = ""
        if not re.match(r"^\d+x\d+[+-]\d+[+-]\d+$", geom):
            try:
                geom = str(TS.load_setting("win_geom", "") or "")
            except Exception:
                geom = ""
        return {
            "theme": getattr(self, "theme_name", "dark"),
            "lang": getattr(self, "lang", LANG_DEFAULT),
            "font_size_v04": int(getattr(self, "font_size", 10)),
            "pane_left_w": int(getattr(self, "left_w", 340)),
            "pane_right_w": int(getattr(self, "right_w", 380)),
            "win_geom": geom,
        }

    def _params_snapshot(self):
        try:
            pend = getattr(self.params, "pending", None)
            if isinstance(pend, dict) and pend:
                return copy.deepcopy(pend)
        except Exception:
            pass
        return None

    def _current_states_rows(self):
        rows = [[g, n, st] for (g, n), st in self.state.items()
                if st in ("req", "forb")]
        return PS.normalize_states(rows)

    def _current_snapshot(self):
        return {
            "states": self._current_states_rows(),
            "overlay": self._current_overlay(),
            "switches": self._switch_snapshot(),
            "prefs": self._current_prefs(),
            "params": self._params_snapshot(),
        }

    def _apply_overlay_raw(self, overlay):
        """整份写回自定义标签 overlay 并重建树；失败返回 False。"""
        try:
            TS.save_overlay(copy.deepcopy(overlay))
        except Exception:
            return False
        try:
            self._fill_tree()
        except Exception:
            return False
        return True

    def _apply_switches(self, sw):
        if not isinstance(sw, dict):
            return
        changed_caption = False
        for key in PS.SWITCH_KEYS:
            if key not in sw:
                continue
            val = bool(sw.get(key))
            if key == "nsfw":
                self.nsfw_on = val
                if getattr(self, "nsfw_var", None) is not None:
                    self.nsfw_var.set(val)
            elif key == "break":
                self.break_on = val
                if getattr(self, "break_var", None) is not None:
                    self.break_var.set(val)
                A.set_break(val)
            elif key == "furry":
                self.furry_on = val
                if getattr(self, "furry_var", None) is not None:
                    self.furry_var.set(val)
                A.set_furry_enabled(val)
            elif key == "human":
                self.human_on = val
                if getattr(self, "human_var", None) is not None:
                    self.human_var.set(val)
                A.set_human_enabled(val)
            elif key == "caption":
                if bool(getattr(self, "cap_on", False)) != val:
                    changed_caption = True
                self.cap_on = val
                if getattr(self, "cap_var", None) is not None:
                    self.cap_var.set(val)
            elif key == "weights":
                self.weights_on = val
                if getattr(self, "weight_var", None) is not None:
                    self.weight_var.set(val)
                A.set_weights(val)
            elif key == "prepend":
                self.prepend_on = val
                if getattr(self, "prepend_var", None) is not None:
                    self.prepend_var.set(val)
                A.set_prepend(val)
            elif key == "hot":
                self.hot_on = val
                A.set_hot_enabled(val)
                self._refresh_hot_btn()
            try:
                TS.save_setting(key, val)
            except Exception:
                pass
        if changed_caption:
            try:
                self._render_results()
            except Exception:
                pass

    def _apply_prefs(self, prefs):
        """应用主题/语言/字号/栏宽/窗口位置；需要时整体重建界面。"""
        if not isinstance(prefs, dict):
            return
        need_rebuild = False
        need_layout = False
        try:
            theme = prefs.get("theme")
            if isinstance(theme, str) and theme in THEMES and theme != self.theme_name:
                self.theme_name = theme
                self.theme = self._theme_dict(theme)
                TS.save_setting("theme", theme)
                need_rebuild = True
            lang = prefs.get("lang")
            if isinstance(lang, str) and lang in ("zh", "en") and lang != self.lang:
                self.lang = lang
                TS.save_setting("lang", lang)
                need_rebuild = True
            fs = prefs.get("font_size_v04")
            if isinstance(fs, (int, float)) and not isinstance(fs, bool):
                fs = max(8, min(18, int(fs)))
                if fs != int(getattr(self, "font_size", 10)):
                    self.font_size = fs
                    TS.save_setting("font_size_v04", fs)
                    if not need_rebuild:
                        try:
                            de = getattr(self, "fs_var", None)
                            if de is not None:
                                de.set(str(fs))
                        except Exception:
                            pass
                        try:
                            self._apply_fonts()
                        except Exception:
                            pass
            lw = prefs.get("pane_left_w")
            if isinstance(lw, (int, float)) and not isinstance(lw, bool):
                lw = max(330, min(820, int(lw)))
                if lw != int(getattr(self, "left_w", 340)):
                    self.left_w = lw
                    TS.save_setting("pane_left_w", lw)
                    need_layout = True
            rw = prefs.get("pane_right_w")
            if isinstance(rw, (int, float)) and not isinstance(rw, bool):
                rw = max(380, min(860, int(rw)))
                if rw != int(getattr(self, "right_w", 380)):
                    self.right_w = rw
                    TS.save_setting("pane_right_w", rw)
                    need_layout = True
            if need_layout:
                self._apply_pane_layout()
            geom = prefs.get("win_geom")
            if isinstance(geom, str) and re.match(r"^\d+x\d+[+-]\d+[+-]\d+$", geom):
                TS.save_setting("win_geom", geom)
                try:
                    self.root.geometry(geom)
                except Exception:
                    pass
            if need_rebuild:
                self._rebuild_ui()
        except Exception:
            pass

    def _apply_preset(self, preset_or_entry, sections=None, merge=False, save_undo=True):
        """按预设内容应用选定的节；状态节先消费状态，再开关→偏好→参数。

        返回 {name, hit, skip, skipped, req, forb, tree_mismatch, applied, error}。
        """
        if isinstance(preset_or_entry, dict) and isinstance(preset_or_entry.get("preset"), dict):
            src = preset_or_entry["preset"]
            label = self._preset_label(preset_or_entry)
        else:
            src = preset_or_entry
            label = self._preset_label(src) if isinstance(src, dict) else ""
        try:
            preset = PS._as_preset(src)
        except Exception as e:
            return {"name": label, "hit": 0, "skip": 0, "skipped": [], "req": 0,
                    "forb": 0, "tree_mismatch": None, "applied": [], "error": str(e)}
        had_sections = set(preset.get("sections") or ["states"])
        chosen = set(had_sections) if sections is None else set(sections)
        chosen.add("states")
        if save_undo:
            try:
                self._last_snapshot = self._current_snapshot()
            except Exception:
                self._last_snapshot = None
        sig_mis = None
        try:
            sig_mis = PS.tree_sig_mismatch(preset.get("tree_sig"), PS.tree_signature(build_gates()))
        except Exception:
            pass
        applied = []
        if "overlay" in chosen and preset.get("overlay") is not None:
            if self._apply_overlay_raw(preset["overlay"]):
                applied.append("overlay")
        rows = preset.get("states") or []
        rows = [[("camera" if r[0] in ("camera_aux", "辅助视角") else r[0]), r[1], r[2]]
                for r in rows if len(r) >= 3]
        known = [(info[1], info[2]) for info in self.nodes.values() if info[0] == "leaf"]
        kept_rows, unknown_rows = PS.split_states(rows, known)
        req, forb = PS.state_counts(kept_rows)
        res = self._apply_states(kept_rows, merge=merge)
        applied.append("states")
        if "switches" in chosen and preset.get("switches") is not None:
            self._apply_switches(preset["switches"])
            applied.append("switches")
        if "prefs" in chosen and preset.get("prefs") is not None:
            self._apply_prefs(preset["prefs"])
            applied.append("prefs")
        if "params" in chosen and preset.get("params") is not None:
            try:
                self.params.set_pending(preset["params"])
                applied.append("params")
            except Exception:
                pass
        result = {
            "name": label,
            "hit": res["hit"],
            "skip": len(unknown_rows),
            "skipped": [(r[0], r[1]) for r in unknown_rows],
            "req": req,
            "forb": forb,
            "tree_mismatch": sig_mis,
            "applied": applied,
            "error": "",
        }
        self._last_preset_result = result
        try:
            self.status.configure(text=self.T("pm_loaded_short") % (label, res["hit"]))
        except Exception:
            pass
        return result

    def _undo_last_preset(self):
        """撤销上一次读取预设：恢复读取前的状态/标签/开关/偏好/参数。"""
        snap = getattr(self, "_last_snapshot", None)
        if not snap:
            try:
                self.status.configure(text=self.T("pm_undo_none"))
            except Exception:
                pass
            return False
        self._last_snapshot = None
        try:
            ov = snap.get("overlay") or {"version": 1, "gates": {}}
            self._apply_overlay_raw(ov)
        except Exception:
            pass
        try:
            self._apply_states(snap.get("states") or [], merge=False)
        except Exception:
            pass
        try:
            self._apply_switches(snap.get("switches") or {})
        except Exception:
            pass
        try:
            self._apply_prefs(snap.get("prefs") or {})
        except Exception:
            pass
        try:
            self.params.set_pending(snap.get("params") or {})
        except Exception:
            pass
        try:
            self.status.configure(text=self.T("pm_undo_done"))
        except Exception:
            pass
        return True

    def _preset_result_text(self, res):
        if not isinstance(res, dict):
            return ""
        if res.get("error"):
            return self.T("pm_err") % res.get("error")
        lines = [self.T("pm_loaded") % (res.get("name", ""), res.get("hit", 0),
                                        res.get("req", 0), res.get("forb", 0))]
        if res.get("skip"):
            names = ", ".join("%s/%s" % (r[0], r[1]) for r in res.get("skipped") or [])
            if not names:
                names = "…"
            lines.append((self.T("pm_skipped") % res.get("skip", 0)) + (self.T("pm_skipped_list") % names))
        if res.get("tree_mismatch"):
            lines.append(self.T("pm_tree_mismatch") % res["tree_mismatch"])
        return "\n".join(lines)

    def _show_info(self, title, msg, parent=None):
        """自绘单按钮提示框（ok 跟界面语言走）。"""
        win = tk.Toplevel(parent or self.root)
        win.title(title)
        t = self.theme
        win.configure(bg=t["bg"])
        try:
            win.transient(parent or self.root)
        except Exception:
            pass
        win.resizable(False, False)
        tk.Label(win, text=msg, bg=t["bg"], fg=t["txt"], justify="left",
                 wraplength=480).pack(padx=18, pady=(16, 12))
        row = tk.Frame(win, bg=t["bg"])
        row.pack(pady=(0, 14))
        self._btn(row, self.T("ok"), win.destroy, padx=14).pack(side="left", padx=6)
        win.bind("<Return>", lambda e: win.destroy())
        win.bind("<Escape>", lambda e: win.destroy())
        win.update_idletasks()
        try:
            gx = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_reqwidth()) // 2
            gy = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_reqheight()) // 3
            win.geometry("+%d+%d" % (max(0, gx), max(0, gy)))
        except Exception:
            pass
        try:
            win.grab_set()
        except Exception:
            pass
        win.wait_window()

    # ---------------- 预设管理器 UI ----------------
    _PM_COLS = ("name", "source", "counts", "overlay", "switches", "prefs", "params", "updated")

    # ---------------- ver0.61 批 9：safe_default 受保护样式 / 齿轮总开关 / 直连读取保存 ----------------
    def _safe_default_states(self):
        rows = []
        for kind, gkey, name, _val in self.nodes.values():
            if kind != "leaf":
                continue
            if gkey in ("quality", "artist") or (gkey == "theme" and name != ""):
                rows.append([gkey, name, "forb"])
        return sorted(rows)

    def _safe_default_entry(self):
        """受保护的安全默认样式：按当前门树实时生成（虚拟内置，磁盘无文件、用户不可删改）。"""
        try:
            tsig = PS.tree_signature(build_gates())
        except Exception:
            tsig = None
        p = PS.make_preset(
            tr("safe_default_name", "zh"),
            name_en=tr("safe_default_name", "en"),
            note=tr("safe_default_note", "zh"),
            note_en=tr("safe_default_note", "en"),
            states=self._safe_default_states(),
            app_version=VER, tree_sig=tsig,
        )
        return PS.protected_entry(p, PS.SAFE_DEFAULT_ID)

    def _style_entries(self):
        """样式列表：受保护的 safe_default 永远在最前，后面是磁盘上的用户/内置样式。"""
        try:
            entries = PS.list_presets()
        except Exception:
            entries = []
        entries = [e for e in entries if e.get("id") not in PS.PROTECTED_IDS]
        try:
            return [self._safe_default_entry()] + entries
        except Exception:
            return entries

    def _style_source_text(self, entry):
        if entry.get("protected") or entry.get("id") in PS.PROTECTED_IDS:
            return self.T("pm_src_protected")
        if entry.get("source") == "builtin":
            return self.T("pm_src_builtin")
        return self.T("pm_src_user")

    def _style_locked(self, entry):
        """受保护/只读样式不能改删 → 返回提示文本；可写返回空串。"""
        if entry.get("protected") or entry.get("id") in PS.PROTECTED_IDS:
            return self.T("pm_protected") % self._preset_label(entry)
        if entry.get("source") != "user":
            return self.T("pm_builtin_readonly")
        return ""

    def _build_gear_menu(self):
        """左上角齿轮总开关：样式管理器 / 安全默认 / 日夜间主题 / RGB 颜色 / 背景与虚化 / 说明。"""
        _t = self.theme
        menu = tk.Menu(self.root, tearoff=0, bg=_t["panel2"], fg=_t["txt"],
                       activebackground=_t["blue"], activeforeground="#ffffff",
                       font=(FONT_UI, 9))
        menu.add_command(label=self.T("gear_style_manager"), command=self._open_preset_manager)
        menu.add_command(label="↺ " + self.T("safe_reset"), command=self.reset_safe)
        menu.add_separator()
        for _name, _key in (("dark", "theme_dark"), ("light", "theme_light")):
            _mark = "● " if self.theme_name == _name else "○ "
            menu.add_command(label=_mark + self.T(_key),
                             command=lambda n=_name: self._set_theme(n))
        menu.add_command(label=self.T("color_settings"), command=self._open_color_dialog)
        menu.add_command(label=self.T("bg_settings"), command=self._open_bg_dialog)
        menu.add_separator()
        menu.add_command(label=self.T("usage_btn"), command=self._open_guide)
        return menu

    def _open_gear_menu(self):
        menu = self._build_gear_menu()
        try:
            x = self.gear_btn.winfo_rootx()
            y = self.gear_btn.winfo_rooty() + self.gear_btn.winfo_height()
            menu.tk_popup(x, y)
        finally:
            try:
                menu.grab_release()
            except Exception:
                pass

    # ---- ver0.61 批 10：界面颜色（RGB）对话框 / 背景与虚化对话框 ----
    def _open_color_dialog(self):
        t = self.theme
        theme = self.theme_name
        win = tk.Toplevel(self.root)
        win.title(self.T("color_title"))
        win.configure(bg=t["bg"])
        try:
            win.transient(self.root)
        except Exception:
            pass
        win.resizable(False, False)
        work = {k: dict(v) for k, v in getattr(self, "_color_overrides", {}).items()}
        cur = {"role": "title", "guard": False, "h": 0.0, "s": 0.0, "v": 1.0}
        tk.Label(win, text=self.T("color_title"), bg=t["bg"], fg=t["title"],
                 font=(FONT_UI, 10, "bold")).pack(anchor="w", padx=16, pady=(12, 2))
        tk.Label(win, text=self.T("color_hint"), bg=t["bg"], fg=t["dim"],
                 font=(FONT_UI, 9)).pack(anchor="w", padx=16, pady=(0, 6))

        body = tk.Frame(win, bg=t["bg"])
        body.pack(anchor="w", padx=16, pady=(0, 2))
        cx = cy = 125
        ring_mid, ring_w = 108, 28
        ring_r_in = ring_mid - ring_w / 2.0
        ring_r_out = ring_mid + ring_w / 2.0
        sq = 110
        sq_x0, sq_y0 = cx - sq / 2.0, cy - sq / 2.0
        sq_x1, sq_y1 = sq_x0 + sq, sq_y0 + sq
        wheel = tk.Canvas(body, width=250, height=250, bg=t["bg"], highlightthickness=0, bd=0)
        wheel.pack(side="left", anchor="n")
        side = tk.Frame(body, bg=t["bg"])
        side.pack(side="left", anchor="n", padx=(14, 0))
        tk.Label(side, text=self.T("color_role"), bg=t["bg"], fg=t["dim"], anchor="w",
                 font=(FONT_UI, 9)).pack(fill="x", pady=(4, 2))
        role_labels = [self._theme_role_label(r) for r in COLOR_ROLES]
        role_var = tk.StringVar(value=role_labels[0])
        cb = ttk.Combobox(side, textvariable=role_var, values=role_labels, state="readonly",
                          width=24, font=(FONT_UI, 9))
        cb.pack(anchor="w", ipady=2)
        rgb_row = tk.Frame(side, bg=t["bg"])
        rgb_row.pack(anchor="w", pady=(12, 3))
        rgb_vars = [tk.StringVar() for _ in range(3)]
        for lab, var in zip(("R", "G", "B"), rgb_vars):
            tk.Label(rgb_row, text=lab, bg=t["bg"], fg=t["dim"], width=2, anchor="w",
                     font=(FONT_UI, 9)).pack(side="left")
            en = tk.Entry(rgb_row, textvariable=var, width=5, bg=t["panel2"], fg=t["txt"],
                          insertbackground=t["txt"], relief="flat", font=(FONT_UI, 9))
            en.pack(side="left", ipady=3, padx=(0, 8))
        sw = tk.Label(side, text="", bg=t["bg"], fg=t["txt"], font=(FONT_MONO, 9), anchor="w",
                      padx=6, pady=4)
        sw.pack(anchor="w", pady=(10, 2))
        tk.Label(side, text="#RRGGBB / 0-255", bg=t["bg"], fg=t["dim"],
                 font=(FONT_UI, 8)).pack(anchor="w")
        err = tk.Label(win, text="", bg=t["bg"], fg=t["red"], font=(FONT_UI, 9))
        err.pack(anchor="w", padx=16, pady=(2, 0))

        def _hue_hex(h, s=1.0, v=1.0):
            r, g, b = colorsys.hsv_to_rgb(h % 1.0, s, v)
            return _rgb_to_hex(int(round(r * 255)), int(round(g * 255)), int(round(b * 255)))

        def _swatch_fg(hx):
            try:
                r, g, b = _hex_to_rgb(hx)
                lum = 0.299 * r + 0.587 * g + 0.114 * b
            except Exception:
                lum = 128
            return "#000000" if lum > 150 else "#ffffff"

        def _draw_ring():
            wheel.delete("ring")
            seg = 3
            for i in range(0, 360, seg):
                wheel.create_arc(cx - ring_mid, cy - ring_mid, cx + ring_mid, cy + ring_mid,
                                 start=90 - (i + seg) - 0.8, extent=seg + 0.8, style=tk.ARC,
                                 outline=_hue_hex(i / 360.0), width=ring_w, tags="ring")

        def _draw_sv():
            wheel.delete("sv")
            n = 20
            cell = sq / n
            for iy in range(n):
                for ix in range(n):
                    s = (ix + 0.5) / n
                    v = 1.0 - (iy + 0.5) / n
                    col = _hue_hex(cur["h"], s, v)
                    x0 = sq_x0 + ix * cell
                    y0 = sq_y0 + iy * cell
                    wheel.create_rectangle(x0, y0, x0 + cell + 0.6, y0 + cell + 0.6,
                                           fill=col, outline=col, tags="sv")
            wheel.create_rectangle(sq_x0, sq_y0, sq_x1, sq_y1, outline=t["dim"], tags="sv")

        def _draw_markers():
            wheel.delete("mark")
            ang = cur["h"] * 2 * math.pi
            mx = cx + ring_mid * math.sin(ang)
            my = cy - ring_mid * math.cos(ang)
            wheel.create_oval(mx - 8, my - 8, mx + 8, my + 8, outline="#ffffff", width=2,
                              tags="mark")
            wheel.create_oval(mx - 9, my - 9, mx + 9, my + 9, outline="#101010", width=1,
                              tags="mark")
            px = sq_x0 + cur["s"] * sq
            py = sq_y0 + (1.0 - cur["v"]) * sq
            wheel.create_oval(px - 6, py - 6, px + 6, py + 6, outline="#ffffff", width=2,
                              tags="mark")
            wheel.create_oval(px - 7, py - 7, px + 7, py + 7, outline="#101010", width=1,
                              tags="mark")

        def _role():
            i = cb.current()
            return COLOR_ROLES[i] if i is not None and 0 <= i < len(COLOR_ROLES) else "title"

        def _eff(role):
            base = dict(THEMES.get(theme) or THEMES["dark"])
            return (work.get(theme) or {}).get(role) or base.get(role, "#000000")

        def _paint_swatch(hx):
            sw.configure(text="%s  %s" % (self._theme_role_label(cur["role"]), hx),
                         bg=hx, fg=_swatch_fg(hx))

        def _show(role=None):
            role = role or _role()
            cur["role"] = role
            hx = _eff(role)
            r, g, b = _hex_to_rgb(hx)
            cur["guard"] = True
            try:
                rgb_vars[0].set(str(r))
                rgb_vars[1].set(str(g))
                rgb_vars[2].set(str(b))
            finally:
                cur["guard"] = False
            cur["h"], cur["s"], cur["v"] = colorsys.rgb_to_hsv(
                r / 255.0, g / 255.0, b / 255.0)
            _paint_swatch(hx)
            _draw_sv()
            _draw_markers()

        def _apply_hsv(h, s, v):
            h = h % 1.0
            s = max(0.0, min(1.0, s))
            v = max(0.0, min(1.0, v))
            cur["h"], cur["s"], cur["v"] = h, s, v
            r, g, b = [int(round(c * 255)) for c in colorsys.hsv_to_rgb(h, s, v)]
            cur["guard"] = True
            try:
                rgb_vars[0].set(str(r))
                rgb_vars[1].set(str(g))
                rgb_vars[2].set(str(b))
            finally:
                cur["guard"] = False
            hx = _rgb_to_hex(r, g, b)
            work.setdefault(theme, {})[cur["role"]] = hx
            _paint_swatch(hx)
            _draw_markers()

        def _on_edit(*_a):
            if cur["guard"]:
                return
            vals = []
            for v in rgb_vars:
                try:
                    vals.append(int(round(float(v.get()))))
                except Exception:
                    vals.append(None)
            if any(v is None or v < 0 or v > 255 for v in vals):
                return
            hx = _rgb_to_hex(*vals)
            work.setdefault(theme, {})[cur["role"]] = hx
            _paint_swatch(hx)
            old_h = cur["h"]
            cur["h"], cur["s"], cur["v"] = colorsys.rgb_to_hsv(
                vals[0] / 255.0, vals[1] / 255.0, vals[2] / 255.0)
            if abs(cur["h"] - old_h) > 1e-6:
                _draw_sv()
            _draw_markers()

        def _pick(ev):
            x, y = ev.x, ev.y
            dx, dy = x - cx, y - cy
            r = math.hypot(dx, dy)
            if ring_r_in - 4 <= r <= ring_r_out + 8:
                h = (math.atan2(dx, -dy) / (2 * math.pi)) % 1.0
                cur["h"] = h
                _draw_sv()
                _apply_hsv(h, cur["s"], cur["v"])
            elif sq_x0 <= x <= sq_x1 and sq_y0 <= y <= sq_y1:
                s = (x - sq_x0) / sq
                v = 1.0 - (y - sq_y0) / sq
                _apply_hsv(cur["h"], s, v)

        wheel.bind("<ButtonPress-1>", _pick)
        wheel.bind("<B1-Motion>", _pick)
        for var in rgb_vars:
            var.trace_add("write", _on_edit)
        cb.bind("<<ComboboxSelected>>", lambda e: _show())
        btns = tk.Frame(win, bg=t["bg"])
        btns.pack(pady=(8, 12))

        def _save():
            role = cur["role"]
            vals = []
            for v in rgb_vars:
                try:
                    vals.append(int(round(float(v.get()))))
                except Exception:
                    vals.append(None)
            if any(v is None or v < 0 or v > 255 for v in vals):
                err.configure(text=self.T("color_bad"))
                return
            work.setdefault(theme, {})[role] = _rgb_to_hex(*vals)
            win.destroy()
            self._apply_color_overrides(work)

        def _reset():
            work.pop(theme, None)
            _show()

        def _close():
            win.destroy()

        self._btn(btns, self.T("color_apply"), _save, bg=t["blue"], fg="#ffffff", padx=12).pack(
            side="left", padx=4)
        self._btn(btns, self.T("color_reset"), _reset, padx=12).pack(side="left", padx=4)
        self._btn(btns, self.T("close"), _close, padx=12).pack(side="left", padx=4)
        _draw_ring()
        _show()
        win.bind("<Escape>", lambda e: _close())
        win.update_idletasks()
        try:
            gx = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_reqwidth()) // 2
            gy = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_reqheight()) // 3
            win.geometry("+%d+%d" % (max(0, gx), max(0, gy)))
        except Exception:
            pass
        self._color_win = win
        try:
            win._dhz_wheel = wheel
            win._dhz_pick = _pick
            win._dhz_rgb_vars = rgb_vars
        except Exception:
            pass
        try:
            win.lift()
        except Exception:
            pass
        return win

    def _open_bg_dialog(self):
        t = self.theme
        win = tk.Toplevel(self.root)
        win.title(self.T("bg_title"))
        win.configure(bg=t["bg"])
        try:
            win.transient(self.root)
        except Exception:
            pass
        win.resizable(False, False)
        tk.Label(win, text=self.T("bg_title"), bg=t["bg"], fg=t["title"],
                 font=(FONT_UI, 10, "bold")).pack(anchor="w", padx=16, pady=(12, 2))
        path_lab = tk.Label(win, text="", bg=t["bg"], fg=t["dim"], justify="left",
                            wraplength=440, font=(FONT_UI, 9))
        path_lab.pack(anchor="w", padx=16, pady=(0, 4))

        def _refresh_path():
            p = getattr(self, "_center_bg_path", "")
            path_lab.configure(text=self.T("bg_current") % (p if p else self.T("bg_none")))

        _refresh_path()
        prow = tk.Frame(win, bg=t["bg"])
        prow.pack(fill="x", padx=16, pady=(2, 6))

        def _pick():
            self._pick_center_bg()
            _refresh_path()

        def _clear():
            self.clear_center_bg()
            _refresh_path()

        self._btn(prow, self.T("bg_pick"), _pick, padx=9).pack(side="left", padx=(0, 4))
        self._btn(prow, self.T("bg_clear"), _clear, padx=9).pack(side="left")
        arow = tk.Frame(win, bg=t["bg"])
        arow.pack(fill="x", padx=16, pady=3)
        tk.Label(arow, text=self.T("bg_align_label"), bg=t["bg"], fg=t["dim"], width=16,
                 anchor="w", font=(FONT_UI, 9)).pack(side="left")
        modes = list(WALLPAPER_MODES)
        labels = [self.T("bg_align_" + m) for m in modes]
        align_var = tk.StringVar(value=self.T("bg_align_" + getattr(self, "_bg_align", "fill")))
        acb = ttk.Combobox(arow, textvariable=align_var, values=labels, state="readonly",
                           width=14, font=(FONT_UI, 9))
        acb.pack(side="left", fill="x", expand=True, ipady=2)
        tk.Label(win, text=self.T("bg_free_hint"), bg=t["bg"], fg=t["dim"],
                 font=(FONT_UI, 9)).pack(anchor="w", padx=16, pady=(0, 4))
        tk.Label(win, text=self.T("bg_fade_label"), bg=t["bg"], fg=t["dim"],
                 font=(FONT_UI, 9)).pack(anchor="w", padx=16)
        f2 = tk.Frame(win, bg=t["bg"])
        f2.pack(fill="x", padx=16, pady=(0, 2))
        fade_var = tk.DoubleVar(value=float(getattr(self, "_bg_fade", 40)))
        entry_var = tk.StringVar(value=str(int(getattr(self, "_bg_fade", 40))))
        guard = {"on": False}

        def _sync_entry(v):
            guard["on"] = True
            try:
                entry_var.set(str(int(round(float(v)))))
            except Exception:
                pass
            finally:
                guard["on"] = False

        def _on_scale(v):
            val = self._set_bg_fade(v)
            if val is not None:
                _sync_entry(val)

        scale = tk.Scale(f2, from_=0, to=100, orient="horizontal", variable=fade_var,
                         showvalue=0, bg=t["bg"], fg=t["txt"], troughcolor=t["panel2"],
                         highlightthickness=0, bd=0, activebackground=t["blue"],
                         sliderrelief="flat", length=330, command=_on_scale)
        scale.pack(side="left", fill="x", expand=True, padx=(0, 8))
        tk.Label(f2, text="0-100", bg=t["bg"], fg=t["dim"], font=(FONT_UI, 9)).pack(
            side="left", padx=(0, 4))
        fent = tk.Entry(f2, textvariable=entry_var, width=4, bg=t["panel2"], fg=t["txt"],
                        insertbackground=t["txt"], relief="flat", font=(FONT_MONO, 9),
                        justify="center")
        fent.pack(side="left", ipady=3)

        def _apply_entry(_e=None):
            if guard["on"]:
                return
            try:
                val = int(round(float(entry_var.get().strip())))
            except Exception:
                val = int(getattr(self, "_bg_fade", 40))
            val = self._set_bg_fade(val, persist=True)
            if val is not None:
                fade_var.set(float(val))
                _sync_entry(val)

        fent.bind("<Return>", _apply_entry)
        fent.bind("<FocusOut>", _apply_entry)
        entry_var.trace_add("write", lambda *a: _apply_entry())
        tk.Label(win, text=self.T("bg_fade_hint"), bg=t["bg"], fg=t["dim"],
                 font=(FONT_UI, 9)).pack(anchor="w", padx=16, pady=(0, 2))

        def _on_align(_e=None):
            i = acb.current()
            if i is not None and 0 <= i < len(modes):
                self._set_bg_align(modes[i])

        acb.bind("<<ComboboxSelected>>", _on_align)
        btns = tk.Frame(win, bg=t["bg"])
        btns.pack(pady=(6, 12))
        self._btn(btns, self.T("close"), win.destroy, padx=12).pack(side="left")
        win.bind("<Escape>", lambda e: win.destroy())
        win.update_idletasks()
        try:
            gx = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_reqwidth()) // 2
            gy = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_reqheight()) // 3
            win.geometry("+%d+%d" % (max(0, gx), max(0, gy)))
        except Exception:
            pass
        self._bg_win = win
        return win

    def _open_style_load(self):
        """左栏直连读取：选样式（默认safe_default）→ 整档应用（可撤销）。"""
        ans = self._style_load_dialog()
        if not ans:
            return
        entry, merge = ans
        res = self._apply_preset(entry, sections=None, merge=merge)
        if res.get("error"):
            self._show_info(self.T("pm_title"), self._preset_result_text(res))

    def _style_load_dialog(self):
        t = self.theme
        entries = [e for e in self._style_entries() if e.get("preset") and not e.get("error")]
        if not entries:
            try:
                self.status.configure(text=self.T("preset_none"))
            except Exception:
                pass
            return None
        win = tk.Toplevel(self.root)
        win.title(self.T("dlg_load_title"))
        win.configure(bg=t["bg"])
        try:
            win.transient(self.root)
        except Exception:
            pass
        win.resizable(False, False)
        tk.Label(win, text=self.T("style_choose"), bg=t["bg"], fg=t["txt"],
                 font=(FONT_UI, 10, "bold")).pack(anchor="w", padx=16, pady=(12, 4))
        cols = ("name", "source", "counts")
        tree = ttk.Treeview(win, columns=cols, show="headings", selectmode="browse", height=8)
        for c, w in (("name", 280), ("source", 110), ("counts", 80)):
            tree.heading(c, text=self.T("pm_col_" + c))
            tree.column(c, width=w, anchor="w", stretch=(c == "name"))
        for i, e in enumerate(entries):
            nm = self._preset_label(e)
            tree.insert("", "end", iid=str(i), values=(
                nm, self._style_source_text(e),
                "%d-%d" % (e.get("req_count", 0), e.get("forb_count", 0))))
        tree.pack(fill="x", padx=16, pady=(0, 6))
        summary = tk.Label(win, text="", bg=t["bg"], fg=t["dim"], justify="left",
                           wraplength=460, font=(FONT_UI, 9))
        summary.pack(anchor="w", padx=16, pady=(0, 6))

        def _refresh_summary():
            sel = tree.selection()
            if not sel:
                summary.configure(text="")
                return
            try:
                e = entries[int(sel[0])]
            except Exception:
                return
            p = e.get("preset") or {}
            bits = [self.T("pm_col_counts") + _lc(self.lang) + "%d" % e.get("state_count", 0)
                    + _lp(self.lang, "%d-%d" % (e.get("req_count", 0), e.get("forb_count", 0)))]
            note = p.get("note_en") if self.lang == "en" else p.get("note")
            if isinstance(note, str) and note.strip():
                bits.append(self.T("pm_note") + _lc(self.lang) + note.strip())
            if e.get("protected") or e.get("id") in PS.PROTECTED_IDS:
                bits.append(self.T("pm_protected_note"))
            summary.configure(text="\n".join(bits))

        tree.bind("<<TreeviewSelect>>", lambda e: _refresh_summary())
        box = tk.LabelFrame(win, text=self.T("dlg_state_mode"), bg=t["bg"], fg=t["txt"],
                            font=(FONT_UI, 9), padx=8, pady=6)
        box.pack(fill="x", padx=16, pady=(2, 8))
        merge_var = tk.BooleanVar(value=False)
        self._radio(box, self.T("dlg_replace"), merge_var, False, bg=t["bg"], fs=9).pack(anchor="w")
        self._radio(box, self.T("dlg_merge"), merge_var, True, bg=t["bg"], fs=9).pack(anchor="w")
        ans = {"v": None}
        def _ok():
            sel = tree.selection()
            if not sel:
                return
            ans["v"] = (entries[int(sel[0])], bool(merge_var.get()))
            win.destroy()
        def _cancel():
            win.destroy()
        row = tk.Frame(win, bg=t["bg"])
        row.pack(pady=(0, 12))
        self._btn(row, self.T("pm_read"), _ok, padx=12).pack(side="left", padx=6)
        self._btn(row, self.T("cancel"), _cancel, padx=12).pack(side="left", padx=6)
        tree.bind("<Double-1>", lambda e: _ok())
        win.bind("<Return>", lambda e: _ok())
        win.bind("<Escape>", lambda e: _cancel())
        tree.selection_set("0")
        tree.focus("0")
        _refresh_summary()
        win.update_idletasks()
        try:
            gx = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_reqwidth()) // 2
            gy = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_reqheight()) // 3
            win.geometry("+%d+%d" % (max(0, gx), max(0, gy)))
        except Exception:
            pass
        try:
            win.grab_set()
        except Exception:
            pass
        win.wait_window()
        return ans["v"]

    def _update_style_from_fields(self, entry, fields):
        """把保存对话框字段写回一个已有用户样式（保留旧 id/created_at/英文名/未知键）。"""
        old = entry["preset"]
        payload = self._preset_payload(fields, fields["sections"])
        payload["ext"] = copy.deepcopy(old.get("ext") or {})
        payload["id"] = old.get("id") or entry.get("id")
        payload["created_at"] = old.get("created_at") or ""
        payload["name_en"] = old.get("name_en") or ""
        payload["note_en"] = old.get("note_en") or ""
        if payload.get("switches") is not None and isinstance(old.get("switches"), dict):
            for k, v in old["switches"].items():
                if k not in PS.SWITCH_KEYS:
                    payload["switches"][k] = copy.deepcopy(v)
        if payload.get("prefs") is not None and isinstance(old.get("prefs"), dict):
            for k, v in old["prefs"].items():
                if k not in PS.PREF_KEYS:
                    payload["prefs"][k] = copy.deepcopy(v)
        return PS.update_preset(payload, app_version=VER, tree_sig=payload.get("tree_sig"))

    def _open_style_save(self):
        """左栏直连保存：新建样式或覆盖已有用户样式（弹窗选择）。"""
        fields = self._style_save_dialog()
        if not fields:
            return
        target = fields.get("target")
        try:
            if target is not None:
                saved = self._update_style_from_fields(target, fields)
                msg = self.T("pm_updated") % self._preset_label(saved)
            else:
                p = self._preset_payload(fields, fields["sections"])
                saved = PS.save_new_preset(p, app_version=VER, tree_sig=p.get("tree_sig"))
                msg = self.T("pm_saved") % self._preset_label(saved)
            self.status.configure(text=msg)
        except Exception as ex:
            self._show_info(self.T("pm_title"), self.T("pm_err") % ex)

    def _style_save_dialog(self):
        t = self.theme
        users = [e for e in self._style_entries()
                 if e.get("source") == "user" and not e.get("error")
                 and e.get("preset") and not e.get("protected")]
        win = tk.Toplevel(self.root)
        win.title(self.T("pm_update"))
        win.configure(bg=t["bg"])
        try:
            win.transient(self.root)
        except Exception:
            pass
        win.resizable(False, False)
        # 目标样式：新建 or 已作用户样式
        trow = tk.Frame(win, bg=t["bg"])
        trow.pack(fill="x", padx=16, pady=(12, 3))
        tk.Label(trow, text=self.T("style_target"), bg=t["bg"], fg=t["dim"], width=18,
                 anchor="w", font=(FONT_UI, 9)).pack(side="left")
        labels = [self.T("style_new")] + [self._preset_label(e) for e in users]
        target_var = tk.StringVar(value=labels[0])
        cb = ttk.Combobox(trow, textvariable=target_var, values=labels, state="readonly",
                          width=36, font=(FONT_UI, 9))
        cb.pack(side="left", fill="x", expand=True, ipady=2)

        def _current_target():
            idx = cb.current()
            if idx is None or idx <= 0 or idx - 1 >= len(users):
                return None
            return users[idx - 1]

        def _entry(label, initial=""):
            row = tk.Frame(win, bg=t["bg"])
            row.pack(fill="x", padx=16, pady=3)
            tk.Label(row, text=label, bg=t["bg"], fg=t["dim"], width=18, anchor="w",
                     font=(FONT_UI, 9)).pack(side="left")
            en = tk.Entry(row, width=38, bg=t["panel2"], fg=t["txt"], insertbackground=t["txt"],
                          relief="flat", font=(FONT_UI, 9))
            if initial:
                en.insert(0, initial)
            en.pack(side="left", fill="x", expand=True, ipady=3)
            return en

        e_name = _entry(self.T("dlg_name"))
        e_note = _entry(self.T("dlg_note"))
        box = tk.LabelFrame(win, text=self.T("dlg_sections"), bg=t["bg"], fg=t["txt"],
                            font=(FONT_UI, 9), padx=8, pady=6)
        box.pack(fill="x", padx=16, pady=(8, 6))
        tk.Label(box, text="● " + self.T("sec_states"), bg=t["bg"], fg=t["txt"],
                 font=(FONT_UI, 9)).pack(anchor="w")
        vars_ = {}
        for key, tkey, dflt in (("overlay", "sec_overlay", True), ("switches", "sec_switches", True),
                                ("prefs", "sec_prefs", True), ("params", "sec_params", False)):
            v = tk.BooleanVar(value=dflt)
            self._check(box, self.T(tkey), v, bg=t["bg"], fs=9).pack(anchor="w")
            vars_[key] = v
        err = tk.Label(win, text="", bg=t["bg"], fg=t["red"], font=(FONT_UI, 9))
        err.pack(anchor="w", padx=16)

        def _on_target(_ev=None):
            e = _current_target()
            e_name.delete(0, "end")
            e_note.delete(0, "end")
            if e is None:
                for k, v in vars_.items():
                    v.set(k != "params")
                return
            p = e.get("preset") or {}
            e_name.insert(0, p.get("name") or "")
            e_note.insert(0, p.get("note") or "")
            secs = set(p.get("sections") or ["states"])
            for k, v in vars_.items():
                v.set(k in secs)

        cb.bind("<<ComboboxSelected>>", _on_target)
        ans = {"v": None}
        def _ok():
            name = e_name.get().strip()
            if not name:
                err.configure(text=self.T("dlg_name_required"))
                return
            chosen = {"states"} | {k for k, v in vars_.items() if v.get()}
            ans["v"] = {
                "target": _current_target(),
                "name": name,
                "note": e_note.get().strip(),
                "sections": chosen,
                "merge": False,
            }
            win.destroy()
        def _cancel():
            win.destroy()
        row = tk.Frame(win, bg=t["bg"])
        row.pack(pady=(6, 12))
        self._btn(row, self.T("save"), _ok, padx=12).pack(side="left", padx=6)
        self._btn(row, self.T("cancel"), _cancel, padx=12).pack(side="left", padx=6)
        win.bind("<Return>", lambda e: _ok())
        win.bind("<Escape>", lambda e: _cancel())
        e_name.focus_set()
        win.update_idletasks()
        try:
            gx = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_reqwidth()) // 2
            gy = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_reqheight()) // 3
            win.geometry("+%d+%d" % (max(0, gx), max(0, gy)))
        except Exception:
            pass
        try:
            win.grab_set()
        except Exception:
            pass
        win.wait_window()
        return ans["v"]

    def _open_preset_manager(self):
        win = getattr(self, "_preset_win", None)
        try:
            if win is not None and win.winfo_exists():
                win.deiconify()
                win.lift()
                win.focus_force()
                self._pm_refresh()
                return
        except Exception:
            pass
        self._build_preset_manager()

    def _build_preset_manager(self):
        t = self.theme
        win = tk.Toplevel(self.root)
        self._preset_win = win
        win.title(self.T("pm_title"))
        win.configure(bg=t["bg"])
        win.geometry("980x640")
        win.minsize(820, 520)
        try:
            win.transient(self.root)
        except Exception:
            pass
        win.protocol("WM_DELETE_WINDOW", self._pm_close)

        top = tk.Frame(win, bg=t["bg"])
        top.pack(fill="both", expand=True, padx=10, pady=(10, 6))
        cols = self._PM_COLS
        widths = {"name": 230, "source": 110, "counts": 80, "overlay": 80,
                  "switches": 60, "prefs": 60, "params": 60, "updated": 150}
        tree = ttk.Treeview(top, columns=cols, show="headings", selectmode="browse")
        for c in cols:
            tree.heading(c, text=self.T("pm_col_" + c))
            tree.column(c, width=widths.get(c, 80), anchor="w", stretch=(c == "name"))
        sb = ttk.Scrollbar(top, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb.set)
        tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self._pm_tree = tree
        tree.bind("<<TreeviewSelect>>", lambda e: self._pm_preview())
        tree.bind("<Double-1>", lambda e: self._pm_load_selected())
        tree.bind("<Button-3>", self._pm_menu)
        win.bind("<Button-3>", self._pm_bg_menu, add="+")

        info = tk.Text(win, height=9, wrap="word", bg=t["panel2"], fg=t["txt"],
                       relief="flat", font=(FONT_UI, max(8, self.font_size - 1)),
                       padx=8, pady=6)
        info.configure(state="disabled")
        info.pack(fill="x", padx=10)
        self._pm_info = info

        btns = tk.Frame(win, bg=t["bg"])
        btns.pack(fill="x", padx=10, pady=(6, 10))
        fs = self.font_size
        self._btn(btns, self.T("pm_read"), self._pm_load_selected, padx=7, fs=fs).pack(side="left", padx=2)
        self._btn(btns, self.T("pm_update"), self._pm_update_selected, padx=7, fs=fs).pack(side="left", padx=2)
        self._btn(btns, self.T("pm_save_as"), self._pm_save_as, padx=7, fs=fs).pack(side="left", padx=2)
        self._btn(btns, self.T("pm_rename"), self._pm_rename_selected, padx=7, fs=fs).pack(side="left", padx=2)
        self._btn(btns, self.T("pm_delete"), self._pm_delete_selected, padx=7, fs=fs).pack(side="left", padx=2)
        self._btn(btns, self.T("pm_import"), self._pm_import, padx=7, fs=fs).pack(side="left", padx=2)
        self._btn(btns, self.T("pm_export"), self._pm_export_selected, padx=7, fs=fs).pack(side="left", padx=2)
        self._btn(btns, self.T("pm_refresh"), self._pm_refresh, padx=7, fs=fs).pack(side="left", padx=2)
        self._btn(btns, self.T("pm_undo"), self._undo_last_preset, padx=7, fs=fs).pack(side="left", padx=2)
        self._btn(btns, self.T("pm_close"), self._pm_close, padx=7, fs=fs).pack(side="right", padx=2)
        self._pm_entries = []
        self._pm_refresh()

    def _pm_close(self):
        win = getattr(self, "_preset_win", None)
        self._preset_win = None
        try:
            if win is not None and win.winfo_exists():
                win.destroy()
        except Exception:
            pass

    def _pm_refresh(self):
        tree = getattr(self, "_pm_tree", None)
        if tree is None:
            return
        try:
            if not tree.winfo_exists():
                return
        except Exception:
            return
        prev_id = None
        try:
            sel = tree.selection()
            if sel and str(sel[0]).isdigit():
                idx = int(sel[0])
                if 0 <= idx < len(self._pm_entries):
                    prev_id = self._pm_entries[idx].get("id")
        except Exception:
            prev_id = None
        try:
            entries = self._style_entries()
        except Exception:
            entries = []
        self._pm_entries = entries
        try:
            tree.delete(*tree.get_children())
        except Exception:
            pass
        for i, e in enumerate(entries):
            p = e.get("preset") or {}
            name = self._preset_label(e) if not e.get("error") else (e.get("name") or e.get("id") or "?")
            if e.get("error"):
                name = "%s%s" % (name, _lp(self.lang, self.T("pm_error_broken")))
            src = self._style_source_text(e)
            counts = "%d-%d" % (e.get("req_count", 0), e.get("forb_count", 0)) if not e.get("error") else "—"
            sw = p.get("switches")
            if isinstance(sw, dict) and sw:
                on = sum(1 for v in sw.values() if v is True)
                sw_txt = "%d/%d" % (on, len(sw))
            else:
                sw_txt = "—"
            ov_txt = self.T("pm_yes") if p.get("overlay") else "—"
            pf_txt = self.T("pm_yes") if p.get("prefs") else "—"
            pm_txt = self.T("pm_yes") if p.get("params") else "—"
            tree.insert("", "end", iid=str(i), values=(
                name, src, counts, ov_txt, sw_txt, pf_txt, pm_txt, e.get("updated_at", "")))
        if prev_id:
            for i, e in enumerate(entries):
                if e.get("id") == prev_id:
                    try:
                        tree.selection_set(str(i))
                    except Exception:
                        pass
                    break
        self._pm_preview()

    def _pm_selected(self):
        tree = getattr(self, "_pm_tree", None)
        if tree is None:
            return None
        try:
            sel = tree.selection()
            if not sel or not str(sel[0]).isdigit():
                return None
            idx = int(sel[0])
            entries = getattr(self, "_pm_entries", [])
            if 0 <= idx < len(entries):
                return entries[idx]
        except Exception:
            pass
        return None

    def _pm_preview(self):
        info = getattr(self, "_pm_info", None)
        if info is None:
            return
        e = self._pm_selected()
        lines = []
        if e is None:
            lines = [self.T("pm_select_hint"), self.T("pm_blank_hint")]
        elif e.get("error"):
            lines = [self._preset_label(e), "%s%s%s" % (self.T("pm_error_broken"), _lc(self.lang), e.get("error"))]
        else:
            p = e.get("preset") or {}
            label = self._preset_label(e)
            other = ""
            if self.lang == "en" and p.get("name"):
                other = p.get("name")
            elif self.lang != "en" and p.get("name_en"):
                other = p.get("name_en")
            lines.append(label + (_lp(self.lang, other) if other else ""))
            lines.append("%s%s%s" % (self.T("pm_col_source"), _lc(self.lang), self._style_source_text(e)))
            if e.get("protected") or e.get("id") in PS.PROTECTED_IDS:
                lines.append(self.T("pm_protected_note"))
            lines.append(self.T("pm_col_counts") + _lc(self.lang) + "%d" % e.get("state_count", 0)
                         + _lp(self.lang, "%d-%d" % (e.get("req_count", 0), e.get("forb_count", 0))))
            note = p.get("note_en") if self.lang == "en" else p.get("note")
            if isinstance(note, str) and note.strip():
                lines.append("%s%s%s" % (self.T("pm_note"), _lc(self.lang), note.strip()))
            try:
                cur = PS.tree_signature(build_gates())
                mis = PS.tree_sig_mismatch(p.get("tree_sig"), cur)
            except Exception:
                mis = None
            if mis:
                lines.append(self.T("pm_tree_mismatch") % mis)
            try:
                known = [(v[1], v[2]) for v in self.nodes.values() if v[0] == "leaf"]
                _kept, unknown = PS.split_states(p.get("states") or [], known)
            except Exception:
                unknown = []
            if unknown:
                names = ", ".join("%s/%s" % (r[0], r[1]) for r in unknown[:8])
                if len(unknown) > 8:
                    names += " …"
                lines.append("%s%s%s" % (self.T("pm_unknown_title"), _lc(self.lang), names))
            secs = p.get("sections") or []
            lines.append("%s%s%s" % (self.T("pm_preview"), _lc(self.lang),
                                     " / ".join(self.T(k) for k in (
                                         "sec_states", "sec_overlay", "sec_switches",
                                         "sec_prefs", "sec_params") if k[4:] in secs)))
            if e.get("updated_at"):
                lines.append("%s%s%s" % (self.T("pm_col_updated"), _lc(self.lang), e.get("updated_at")))
        try:
            info.configure(state="normal")
            info.delete("1.0", "end")
            info.insert("end", "\n".join(lines))
            info.configure(state="disabled")
        except Exception:
            pass

    def _pm_load_selected(self):
        e = self._pm_selected()
        if not e:
            try:
                self.status.configure(text=self.T("pm_no_sel"))
            except Exception:
                pass
            return
        if e.get("error") or not e.get("preset"):
            self._show_info(self.T("pm_title"), "%s%s%s" % (
                self._preset_label(e), _lc(self.lang), self.T("pm_error_broken")) + "\n" + str(e.get("error") or ""))
            return
        opts = self._preset_load_dialog(e)
        if opts is None:
            return
        res = self._apply_preset(e, sections=opts["sections"], merge=opts["merge"])
        try:
            self._pm_refresh()
        except Exception:
            pass
        self._show_info(self.T("pm_title"), self._preset_result_text(res))

    def _preset_load_dialog(self, entry):
        p = entry.get("preset") or {}
        t = self.theme
        win = tk.Toplevel(self.root)
        win.title(self.T("dlg_load_title"))
        win.configure(bg=t["bg"])
        try:
            win.transient(self.root)
        except Exception:
            pass
        win.resizable(False, False)
        label = self._preset_label(entry)
        tk.Label(win, text=self.T("pm_load_confirm") % label, bg=t["bg"], fg=t["txt"],
                 font=(FONT_UI, 10, "bold"), justify="left",
                 wraplength=460).pack(anchor="w", padx=16, pady=(14, 4))
        summary = [self.T("pm_col_counts") + _lc(self.lang) + "%d" % entry.get("state_count", 0)
                   + _lp(self.lang, "%d-%d" % (entry.get("req_count", 0), entry.get("forb_count", 0)))]
        note = p.get("note_en") if self.lang == "en" else p.get("note")
        if isinstance(note, str) and note.strip():
            summary.append("%s%s%s" % (self.T("pm_note"), _lc(self.lang), note.strip()))
        if entry.get("protected") or entry.get("id") in PS.PROTECTED_IDS:
            summary.append(self.T("pm_protected_note"))
        tk.Label(win, text="\n".join(summary), bg=t["bg"], fg=t["dim"],
                 justify="left", wraplength=460).pack(anchor="w", padx=16, pady=(0, 6))
        try:
            mis = PS.tree_sig_mismatch(p.get("tree_sig"), PS.tree_signature(build_gates()))
        except Exception:
            mis = None
        if mis:
            tk.Label(win, text=self.T("pm_tree_mismatch") % mis, bg=t["bg"], fg=t["gold"],
                     justify="left", wraplength=460).pack(anchor="w", padx=16, pady=(0, 6))
        box = tk.LabelFrame(win, text=self.T("dlg_sections"), bg=t["bg"], fg=t["txt"],
                            font=(FONT_UI, 9), padx=8, pady=6)
        box.pack(fill="x", padx=16, pady=(4, 6))
        tk.Label(box, text="● " + self.T("sec_states"), bg=t["bg"], fg=t["txt"],
                 font=(FONT_UI, 9)).pack(anchor="w")
        vars_ = {}
        secs = set(p.get("sections") or [])
        for key, tkey in (("overlay", "sec_overlay"), ("switches", "sec_switches"),
                          ("prefs", "sec_prefs"), ("params", "sec_params")):
            if key not in secs:
                continue
            v = tk.BooleanVar(value=True)
            self._check(box, self.T(tkey), v, bg=t["bg"], fs=9).pack(anchor="w")
            vars_[key] = v
        mode_box = tk.LabelFrame(win, text=self.T("dlg_state_mode"), bg=t["bg"], fg=t["txt"],
                                 font=(FONT_UI, 9), padx=8, pady=6)
        mode_box.pack(fill="x", padx=16, pady=(2, 8))
        merge_var = tk.BooleanVar(value=False)
        self._radio(mode_box, self.T("dlg_replace"), merge_var, False,
                    bg=t["bg"], fs=9).pack(anchor="w")
        self._radio(mode_box, self.T("dlg_merge"), merge_var, True,
                    bg=t["bg"], fs=9).pack(anchor="w")
        ans = {"v": None}
        def _ok():
            chosen = {"states"} | {k for k, v in vars_.items() if v.get()}
            ans["v"] = {"sections": chosen, "merge": bool(merge_var.get())}
            win.destroy()
        def _cancel():
            win.destroy()
        row = tk.Frame(win, bg=t["bg"])
        row.pack(pady=(0, 12))
        self._btn(row, self.T("ok"), _ok, padx=12).pack(side="left", padx=6)
        self._btn(row, self.T("cancel"), _cancel, padx=12).pack(side="left", padx=6)
        win.bind("<Return>", lambda e: _ok())
        win.bind("<Escape>", lambda e: _cancel())
        win.update_idletasks()
        try:
            gx = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_reqwidth()) // 2
            gy = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_reqheight()) // 3
            win.geometry("+%d+%d" % (max(0, gx), max(0, gy)))
        except Exception:
            pass
        try:
            win.grab_set()
        except Exception:
            pass
        win.wait_window()
        return ans["v"]

    def _preset_save_dialog(self, existing=None):
        """另存/覆盖更新预设：名称必填，勾选保存哪些节。返回字段 dict 或 None。"""
        t = self.theme
        win = tk.Toplevel(self.root)
        is_update = isinstance(existing, dict)
        if is_update:
            win.title(self.T("dlg_update_title") % self._preset_label(existing))
        else:
            win.title(self.T("dlg_save_title"))
        win.configure(bg=t["bg"])
        try:
            win.transient(self.root)
        except Exception:
            pass
        win.resizable(False, False)
        ep = (existing or {}).get("preset") or {} if is_update else {}

        def _entry(label, initial=""):
            row = tk.Frame(win, bg=t["bg"])
            row.pack(fill="x", padx=16, pady=3)
            tk.Label(row, text=label, bg=t["bg"], fg=t["dim"], width=18, anchor="w",
                     font=(FONT_UI, 9)).pack(side="left")
            en = tk.Entry(row, width=38, bg=t["panel2"], fg=t["txt"], insertbackground=t["txt"],
                          relief="flat", font=(FONT_UI, 9))
            if initial:
                en.insert(0, initial)
            en.pack(side="left", fill="x", expand=True, ipady=3)
            return en

        e_name = _entry(self.T("dlg_name"), ep.get("name") or "")
        e_note = _entry(self.T("dlg_note"), ep.get("note") or "")
        box = tk.LabelFrame(win, text=self.T("dlg_sections"), bg=t["bg"], fg=t["txt"],
                            font=(FONT_UI, 9), padx=8, pady=6)
        box.pack(fill="x", padx=16, pady=(8, 6))
        tk.Label(box, text="● " + self.T("sec_states"), bg=t["bg"], fg=t["txt"],
                 font=(FONT_UI, 9)).pack(anchor="w")
        vars_ = {}
        for key, tkey, dflt in (("overlay", "sec_overlay", True), ("switches", "sec_switches", True),
                                ("prefs", "sec_prefs", True), ("params", "sec_params", False)):
            v = tk.BooleanVar(value=dflt)
            self._check(box, self.T(tkey), v, bg=t["bg"], fs=9).pack(anchor="w")
            vars_[key] = v
        err = tk.Label(win, text="", bg=t["bg"], fg=t["red"],
                       font=(FONT_UI, 9))
        err.pack(anchor="w", padx=16)
        ans = {"v": None}
        def _ok():
            name = e_name.get().strip()
            if not name:
                err.configure(text=self.T("dlg_name_required"))
                return
            chosen = {"states"} | {k for k, v in vars_.items() if v.get()}
            ans["v"] = {
                "name": name,
                "note": e_note.get().strip(),
                "sections": chosen,
            }
            win.destroy()
        def _cancel():
            win.destroy()
        row = tk.Frame(win, bg=t["bg"])
        row.pack(pady=(6, 12))
        self._btn(row, self.T("save"), _ok, padx=12).pack(side="left", padx=6)
        self._btn(row, self.T("cancel"), _cancel, padx=12).pack(side="left", padx=6)
        win.bind("<Return>", lambda e: _ok())
        win.bind("<Escape>", lambda e: _cancel())
        e_name.focus_set()
        win.update_idletasks()
        try:
            gx = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_reqwidth()) // 2
            gy = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_reqheight()) // 3
            win.geometry("+%d+%d" % (max(0, gx), max(0, gy)))
        except Exception:
            pass
        try:
            win.grab_set()
        except Exception:
            pass
        win.wait_window()
        return ans["v"]

    def _preset_payload(self, fields, sections):
        snap = self._current_snapshot()
        overlay = PS.normalize_overlay(snap.get("overlay")) if "overlay" in sections else None
        switches = PS.normalize_switches(snap.get("switches")) if "switches" in sections else None
        prefs = PS.normalize_prefs(snap.get("prefs")) if "prefs" in sections else None
        params = PS.normalize_params(snap.get("params")) if "params" in sections else None
        try:
            tsig = PS.tree_signature(build_gates())
        except Exception:
            tsig = None
        return PS.make_preset(
            fields.get("name", ""),
            name_en=fields.get("name_en", ""),
            note=fields.get("note", ""),
            note_en=fields.get("note_en", ""),
            states=snap.get("states") or [],
            overlay=overlay, switches=switches, prefs=prefs, params=params,
            app_version=VER, tree_sig=tsig,
        )

    def _pm_save_as(self):
        fields = self._preset_save_dialog(None)
        if not fields:
            return
        try:
            p = self._preset_payload(fields, fields["sections"])
            saved = PS.save_new_preset(p, app_version=VER, tree_sig=p.get("tree_sig"))
        except Exception as ex:
            self._show_info(self.T("pm_title"), self.T("pm_err") % ex)
            return
        try:
            self._pm_refresh()
            self.status.configure(text=self.T("pm_saved") % self._preset_label(saved))
        except Exception:
            pass

    def _pm_update_selected(self):
        e = self._pm_selected()
        if not e:
            try:
                self.status.configure(text=self.T("pm_no_sel"))
            except Exception:
                pass
            return
        msg = self._style_locked(e)
        if msg:
            self._show_info(self.T("pm_title"), msg)
            return
        if e.get("error") or not e.get("preset"):
            self._show_info(self.T("pm_title"), "%s%s%s" % (
                self._preset_label(e), _lc(self.lang), self.T("pm_error_broken")) + "\n" + str(e.get("error") or ""))
            return
        fields = self._preset_save_dialog(e)
        if not fields:
            return
        if not self._ask(self.T("pm_title"), self.T("pm_confirm_update") % self._preset_label(e)):
            return
        try:
            saved = self._update_style_from_fields(e, fields)
        except Exception as ex:
            self._show_info(self.T("pm_title"), self.T("pm_err") % ex)
            return
        try:
            self._pm_refresh()
            self.status.configure(text=self.T("pm_updated") % self._preset_label(saved))
        except Exception:
            pass

    def _pm_rename_selected(self):
        e = self._pm_selected()
        if not e:
            try:
                self.status.configure(text=self.T("pm_no_sel"))
            except Exception:
                pass
            return
        msg = self._style_locked(e)
        if msg:
            self._show_info(self.T("pm_title"), msg)
            return
        new = simpledialog.askstring(self.T("pm_rename"), self.T("dlg_name"),
                                     initialvalue=e.get("name") or "",
                                     parent=self._preset_win or self.root)
        if new is None or not new.strip():
            return
        try:
            saved = PS.rename_preset(e["id"], new.strip())
        except Exception as ex:
            self._show_info(self.T("pm_title"), self.T("pm_err") % ex)
            return
        try:
            self._pm_refresh()
            self.status.configure(text=self.T("pm_renamed") % self._preset_label(saved))
        except Exception:
            pass

    def _pm_delete_selected(self):
        e = self._pm_selected()
        if not e:
            try:
                self.status.configure(text=self.T("pm_no_sel"))
            except Exception:
                pass
            return
        msg = self._style_locked(e)
        if msg:
            self._show_info(self.T("pm_title"), msg)
            return
        if not self._ask(self.T("pm_title"), self.T("pm_confirm_delete") % self._preset_label(e)):
            return
        try:
            PS.delete_preset(e["id"])
        except Exception as ex:
            self._show_info(self.T("pm_title"), self.T("pm_err") % ex)
            return
        try:
            self._pm_refresh()
            self.status.configure(text=self.T("pm_deleted") % self._preset_label(e))
        except Exception:
            pass

    def _pm_import(self):
        path = filedialog.askopenfilename(
            parent=self._preset_win or self.root, title=self.T("pm_import"),
            filetypes=[("JSON", "*.json"), ("All", "*.*")])
        if not path:
            return
        try:
            saved = PS.import_preset(path, app_version=VER)
        except Exception as ex:
            self._show_info(self.T("pm_title"), self.T("pm_import_fail") % ex)
            return
        try:
            self._pm_refresh()
            self.status.configure(text=self.T("pm_imported") % self._preset_label(saved))
        except Exception:
            pass

    def _pm_export_selected(self):
        e = self._pm_selected()
        if not e:
            try:
                self.status.configure(text=self.T("pm_no_sel"))
            except Exception:
                pass
            return
        if e.get("error") or not e.get("preset"):
            self._show_info(self.T("pm_title"), "%s%s%s" % (
                self._preset_label(e), _lc(self.lang), self.T("pm_error_broken")) + "\n" + str(e.get("error") or ""))
            return
        p = e["preset"]
        try:
            init = PS.safe_filename(self._preset_label(e)) + ".json"
        except Exception:
            init = "preset.json"
        path = filedialog.asksaveasfilename(
            parent=self._preset_win or self.root, title=self.T("pm_export"),
            defaultextension=".json", initialfile=init,
            filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            PS.export_preset(p, path)
        except Exception as ex:
            self._show_info(self.T("pm_title"), self.T("pm_export_fail") % ex)
            return
        try:
            self.status.configure(text=self.T("pm_exported") % path)
        except Exception:
            pass

    def _pm_build_menu(self, entry):
        """右键菜单：entry 为 None 表示列表空白处（新增保存入口）。"""
        _t = self.theme
        menu = tk.Menu(self.root, tearoff=0, bg=_t["panel2"], fg=_t["txt"],
                       activebackground=_t["blue"], activeforeground="#ffffff",
                       font=(FONT_UI, 9))
        if entry is None:
            menu.add_command(label=self.T("pm_new_save"), command=self._pm_save_as)
            menu.add_separator()
            menu.add_command(label=self.T("pm_refresh"), command=self._pm_refresh)
            return menu
        menu.add_command(label=self.T("pm_read"), command=self._pm_load_selected)
        menu.add_command(label=self.T("pm_save_as"), command=self._pm_save_as)
        if entry.get("source") == "user" and not (
                entry.get("protected") or entry.get("id") in PS.PROTECTED_IDS):
            menu.add_command(label=self.T("pm_update"), command=self._pm_update_selected)
            menu.add_command(label=self.T("pm_rename"), command=self._pm_rename_selected)
            menu.add_command(label=self.T("pm_delete"), command=self._pm_delete_selected)
        menu.add_separator()
        menu.add_command(label=self.T("pm_export"), command=self._pm_export_selected)
        return menu

    def _pm_popup_menu(self, menu, x, y):
        try:
            menu.tk_popup(x, y)
        finally:
            try:
                menu.grab_release()
            except Exception:
                pass

    def _pm_menu(self, ev):
        tree = getattr(self, "_pm_tree", None)
        if tree is None:
            return "break"
        try:
            iid = tree.identify_row(ev.y)
        except Exception:
            return "break"
        if not iid:
            try:
                tree.selection_remove(tree.selection())
                self._pm_preview()
            except Exception:
                pass
            self._pm_popup_menu(self._pm_build_menu(None), ev.x_root, ev.y_root)
            return "break"
        try:
            tree.selection_set(iid)
            self._pm_preview()
        except Exception:
            return "break"
        e = self._pm_selected()
        if not e:
            return "break"
        self._pm_popup_menu(self._pm_build_menu(e), ev.x_root, ev.y_root)
        return "break"

    def _pm_bg_menu(self, ev):
        """空白处右键（整个管理器窗口的兜底，列表空白由 _pm_menu 先处理）。"""
        tree = getattr(self, "_pm_tree", None)
        try:
            if tree is not None:
                if ev.widget is tree:
                    return "break"
        except Exception:
            pass
        self._pm_popup_menu(self._pm_build_menu(None), ev.x_root, ev.y_root)
        return "break"

    # ---------------- actions ----------------
    def _on_break(self):
        self.break_on = bool(self.break_var.get())
        A.set_break(self.break_on)
        TS.save_setting("break", self.break_on)
        self.status.configure(text=self.T("break_on" if self.break_on else "break_off"))

    def _on_furry(self):
        self.furry_on = bool(self.furry_var.get())
        A.set_furry_enabled(self.furry_on)
        TS.save_setting("furry", self.furry_on)
        self.status.configure(text=self.T("furry_on" if self.furry_on else "furry_off"))

    def _on_human(self):
        self.human_on = bool(self.human_var.get())
        A.set_human_enabled(self.human_on)
        TS.save_setting("human", self.human_on)
        self.status.configure(text=self.T("human_on" if self.human_on else "human_off"))

    def _on_caption(self):
        self.cap_on = bool(self.cap_var.get())
        TS.save_setting("caption", self.cap_on)
        self._render_results()
        self.status.configure(text=self.T("caption_on" if self.cap_on else "caption_off"))

    def _on_weights(self):
        self.weights_on = bool(self.weight_var.get())
        A.set_weights(self.weights_on)
        TS.save_setting("weights", self.weights_on)
        self.status.configure(text=self.T("weights_on" if self.weights_on else "weights_off"))

    def _on_prepend(self):
        self.prepend_on = bool(self.prepend_var.get())
        A.set_prepend(self.prepend_on)
        TS.save_setting("prepend", self.prepend_on)
        self.status.configure(text=self.T("prepend_on" if self.prepend_on else "prepend_off"))

    def _on_nsfw(self):
        self.nsfw_on = bool(self.nsfw_var.get())
        TS.save_setting("nsfw", self.nsfw_on)
        self.status.configure(text=self.T("nsfw_on" if self.nsfw_on else "nsfw_off"))

    def _refresh_hot_btn(self):
        """按当前 hot_on 刷新左栏 HOT 开关的文字/底色（开＝强调蓝，关＝普通面板色）。"""
        btn = getattr(self, "_hot_btn", None)
        if btn is None:
            return
        t = self.theme
        on = bool(getattr(self, "hot_on", False))
        try:
            btn.configure(text=self.T("hot_btn_on" if on else "hot_btn_off"),
                          bg=(t["blue"] if on else t["panel2"]),
                          fg=("#ffffff" if on else t["txt"]))
        except Exception:
            pass

    def _on_hot(self):
        self.hot_on = not bool(getattr(self, "hot_on", False))
        A.set_hot_enabled(self.hot_on)
        TS.save_setting("hot", self.hot_on)
        self._refresh_hot_btn()
        self.status.configure(text=self.T("hot_on" if self.hot_on else "hot_off"))

    def _card_text(self, i):
        """结果卡片/复制/保存的文本：衔接器开 → caption；否则 tag 提示词。"""
        s, spec, prompt = self.results[i]
        if getattr(self, "cap_on", False):
            try:
                nsfw = bool(self.nsfw_var.get()) if getattr(self, "nsfw_var", None) is not None else False
                return CAP.render_caption(spec or {}, nsfw=nsfw)
            except Exception:
                return prompt
        return prompt

    def _open_guide(self):
        """原「免责声明」按钮改为打开使用说明。

        真正的免责全文在 USAGE.md / NOTICE.md；弹窗既占一个排版位，
        英文界面还弹中文正文。这里直接交给系统默认程序打开文件。
        """
        for p in (os.path.join(DP.ROOT, "USAGE.md"),
                  os.path.join(DP.ROOT, "NOTICE.md")):
            if os.path.exists(p):
                try:
                    os.startfile(p)  # type: ignore[attr-defined]
                    return
                except OSError as exc:
                    self.status.configure(text=self.T("guide_open_fail") % exc)
                    return
        self.status.configure(text=self.T("guide_missing"))

    def _switch_mode(self):
        self.mode = self.mode_var.get()

    def _all_widgets(self, w):
        for ch in w.winfo_children():
            yield ch
            yield from self._all_widgets(ch)

    def _apply_fonts(self):
        fs = self.font_size
        try:
            st = ttk.Style(self.root)
            st.configure("Treeview", font=(FONT_UI, fs), rowheight=self._tree_rowheight(fs))
            if getattr(self, "tree", None) is not None:
                self.tree.tag_configure("gate", foreground="#ffffff",
                                        font=(FONT_UI, fs, "bold"))
        except Exception:
            pass
        if hasattr(self, "insp"):
            self.insp.configure(font=(FONT_UI, max(8, fs - 1)))
        pp = str(self.params.parent) if getattr(self, "params", None) is not None else ""
        tb = str(getattr(self, "_topbar", ""))
        if self._font_targets is None:
            targets = []
            for w in self._all_widgets(self.root):
                if isinstance(w, (tk.Text, ttk.Treeview)):
                    continue
                if pp and (str(w) == pp or str(w).startswith(pp + ".")):
                    continue
                if tb and (str(w) == tb or str(w).startswith(tb + ".")):
                    continue
                try:
                    f = str(w.cget("font"))
                except Exception:
                    continue
                if FONT_MONO in f:
                    continue
                targets.append(w)
            self._font_targets = targets
        for w in list(self._font_targets):
            try:
                if not w.winfo_exists():
                    continue
                w.configure(font=(FONT_UI, fs))
            except Exception:
                pass

    def _font(self, d):
        self.font_size = max(8, min(18, self.font_size + d))
        if getattr(self, "fs_var", None) is not None:
            try:
                self.fs_var.set(str(self.font_size))
            except Exception:
                pass
        TS.save_setting("font_size_v04", self.font_size)
        # 连续点 A-/A+ 时不逐次重排整个 GUI，合并成一次应用。
        try:
            if getattr(self, "_font_job", None):
                self.root.after_cancel(self._font_job)
            self._font_job = self.root.after(80, self._apply_fonts_now)
        except Exception:
            self._apply_fonts_now()

    def _apply_fonts_now(self):
        self._font_job = None
        self._apply_fonts()
        if self.results:
            self._render_results()

    def generate(self):
        if bool(self.rand_var.get()):
            seed0 = random.randint(1, 99999999)
            self.seed_var.set(seed0)
        else:
            seed0 = int(self.seed_var.get())
        n = int(self.count_var.get())
        nsfw = bool(self.nsfw_var.get())
        must = sorted({w for (gk, w), st in self.state.items() if st == "req" and w})
        forb = sorted({w for (gk, w), st in self.state.items() if st == "forb" and w})
        # 品味组名不进词表；组成员已各自进 must/forb。
        must = [w for w in must if w not in self.TASTE_KEYS]
        forb = [w for w in forb if w not in self.TASTE_KEYS]
        # POV 总开关走引擎约束，不能当作普通 token 注入/删除。
        _pov_state = self.state.get(("theme", "POV"), "auto")
        must = [w for w in must if w != "POV"]
        forb = [w for w in forb if w != "POV"]
        # J：「必须」组语义 = 该组至少一个；gigantic/hyper 组来自主题门状态标记。
        _ma = []
        if self.state.get(("theme", "gigantic/hyper"), "auto") == "req":
            _gh_set = set()
            for (_k, _gk, _n, _v) in self.nodes.values():
                if _k == "leaf" and _n != "gigantic/hyper" and (
                        set(re.split(r"[_\-]", str(_n).lower())) & {"gigantic", "hyper"}):
                    _gh_set.add(_n)
            if _gh_set:
                _gh_forb = {n for (_gk2, n), s2 in self.state.items() if s2 == "forb"}
                _gh_pool = sorted(_gh_set - _gh_forb)
                if _gh_pool:
                    _ma.append(_gh_pool)
                # 旧状态批量设过 req 的组成员不再逐个进 must。
                must = [w for w in must if w not in _gh_set]
        cons = {"must": must, "forbid": forb} if (must or forb) else None
        if not self.human_on:
            # 人类总开关关时，即使树上门被点成必须，也不让 human/人种词被硬注入。
            must = [w for w in must if w != "human"
                    and w not in TS.HUMAN_RACE_TAGS and w not in TS.HUMAN_SKIN_TAGS
                    and w not in TS.HUMAN_COUNT_TAGS]
            forb = [w for w in forb if w != "human"]
            cons = {"must": must, "forbid": forb} if (must or forb) else None
        else:
            # 一键人类必须真的强制 human，不能只在树门上等用户点「必须」。
            cons = dict(cons or {})
            cons["human"] = True
            # anthro 在人类模式下属于禁词；树上的手动「必须」也不能把它硬注回来。
            must = [w for w in must if w != "anthro"]
            forb = sorted(set(forb) | {"anthro"})
            cons["must"] = must
            cons["forbid"] = forb
        # taur/feral/serpentine 开关走引擎形态约束（必须=强制该形态，禁止=form_deny）。
        _taste = {w: st for (gk, w), st in self.state.items() if w in self.TASTE_KEYS}
        _forms = ("serpentine", "taur", "feral")
        _fm = [t for t in _forms if _taste.get(t) == "req"]
        _fd = [t for t in _forms if _taste.get(t) == "forb"]
        # 形态互斥（serpentine 优先并必须禁 taur）
        if _fm:
            _keep = _fm[0]
            _fm = [_keep]
            _fd = sorted(set(_fd) | (set(_forms) - {_keep}))
        if _fm or _fd:
            cons = dict(cons or {})
            if _fm:
                cons["form_must"] = sorted(set(cons.get("form_must") or []) | set(_fm))
            if _fd:
                cons["form_deny"] = list(cons.get("form_deny") or []) + [
                    w for w in _fd if w not in (cons.get("form_deny") or [])]
        if not self.furry_on:
            # 总开关关时，树上的 furry/taur/feral 也必须一并失效（含形态强制）。
            must = [w for w in must if w not in ("furry", "taur", "feral")]
            forb = [w for w in forb if w not in ("furry", "taur", "feral")]
            if cons:
                cons = dict(cons)
                cons["must"] = must
                cons["forbid"] = forb
                cons["form_must"] = [w for w in (cons.get("form_must") or [])
                                     if w not in ("taur", "feral")]
                cons["form_deny"] = sorted(set(cons.get("form_deny") or []) | {"taur", "feral"})
        if getattr(self, "safe_form", False):
            cons = dict(cons or {})
            cons["form_deny"] = ["taur", "feral", "serpentine"]
            cons["forbid_tokens"] = ["taur", "feral", "serpentine", "vore", "tentacle", "tentacles", "goo",
                                     "bdsm", "bondage", "collar", "leash", "cuff", "bound",
                                     "incest", "incestuous", "mommy", "daddy",
                                     "gigantic", "hyper", "bestiality"]
        if _pov_state in ("req", "forb"):
            cons = dict(cons or {})
            cons["pov"] = (_pov_state == "req")
        if _ma:
            cons = dict(cons or {})
            cons["must_any"] = _ma
        # X：主题门 gigantic/hyper 组禁止 → 引擎级禁掉所有 gigantic_*/hyper_* 词。
        if self.state.get(("theme", "gigantic/hyper"), "auto") == "forb":
            cons = dict(cons or {})
            cons["forbid_tokens"] = sorted(set(cons.get("forbid_tokens") or []) | {"gigantic", "hyper"})
        out = []
        modes = []
        A.set_furry_enabled(self.furry_on)
        A.set_human_enabled(self.human_on)
        A.set_hot_enabled(bool(getattr(self, "hot_on", False)))
        try:
            for i in range(n):
                s = seed0 + i
                po = self.params.changed()
                if self.mode == "duo":
                    d = A.design_duo(s, verbose=False, nsfw=nsfw, constraints=cons, params=po)
                else:
                    d = A.design(s, verbose=False, nsfw=nsfw, constraints=cons, params=po)
                d = TS.apply_result(d, s, mode=self.mode, states=self.state,
                                    break_enabled=self.break_on,
                                    human_enabled=self.human_on,
                                    weights_enabled=self.weights_on,
                                    prepend_quality=self.prepend_on)
                out.append((s, d.get("spec") or {}, d.get("prompt") or ""))
                c = d.get("constraint") or {}
                modes.append(c.get("mode") or "")
        except Exception as e:
            messagebox.showerror(self.T("gen_fail"), str(e))
            return
        self.results = out
        self.selected = 0
        self._render_results()
        key = "gen_done_rand" if self.rand_var.get() else "gen_done"
        msg = self.T(key) % (n, seed0, seed0 + n - 1)
        if cons:
            nat = sum(1 for m in modes if m == "natural")
            rep = sum(1 for m in modes if m == "repaired")
            if self.lang == "en":
                msg += " · must %d / forbid %d · natural %d / repaired %d" % (len(must), len(forb), nat, rep)
            else:
                msg += " · 约束 必须%d/禁止%d · 自然满足 %d / 补充修正 %d" % (len(must), len(forb), nat, rep)
        self.status.configure(text=msg)

    def _clear_results(self):
        """ver0.61 批 8：清空本次生成结果（不动左侧状态树、开关与参数面板）。"""
        self.results = []
        self.selected = 0
        try:
            self._render_results()
        except Exception:
            pass
        try:
            self._refresh_inspector()
        except Exception:
            pass
        try:
            self.status.configure(text=self.T("results_cleared"))
        except Exception:
            pass

    def copy_all(self):
        if not self.results:
            self.status.configure(text=self.T("no_results"))
            return
        txt = "\n\n".join(self._card_text(i) for i in range(len(self.results)))
        self.root.clipboard_clear()
        self.root.clipboard_append(txt)
        self.status.configure(text=self.T("copied") % len(self.results))

    def copy_one(self, i):
        if not (0 <= i < len(self.results)):
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(self._card_text(i))
        self.status.configure(text=self.T("copied_one"))

    def save_jsonl(self):
        if not self.results:
            return
        p = filedialog.asksaveasfilename(defaultextension=".jsonl", filetypes=[("JSONL", "*.jsonl")])
        if not p:
            return
        _nf = bool(self.nsfw_var.get()) if getattr(self, "nsfw_var", None) is not None else False
        with open(p, "w", encoding="utf-8") as f:
            for s, spec, pr in self.results:
                rec = {"seed": s, "mode": self.mode, "prompt": pr, "spec": spec}
                try:
                    rec["caption"] = CAP.render_caption(spec or {}, nsfw=_nf)
                except Exception:
                    pass
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self.status.configure(text=self.T("saved") % p)

    def open_inspector(self):
        """兼容旧入口：不再开额外窗口，直接检查当前选中结果。"""
        self.check_selected()

    def toggle_lang(self):
        self.lang = "en" if self.lang == "zh" else "zh"
        try:
            TS.save_setting("lang", self.lang)
        except Exception:
            pass
        self._rebuild_ui()
        self.status.configure(text=self.T("lang_switched"))

    def _rebuild_ui(self):
        st = dict(self.state)
        results = self.results
        sel = self.selected
        mode = self.mode
        fs = getattr(self, "font_size", 10)
        sf = bool(getattr(self, "safe_form", False))
        try:
            cnt = int(self.count_var.get())
            seed = int(self.seed_var.get())
            rand = bool(self.rand_var.get())
            nsfw = bool(self.nsfw_var.get())
        except Exception:
            cnt, seed, rand, nsfw = 10, 1, False, False
        pending = dict(self.params.pending) if hasattr(self, "params") else {}
        # ver0.61 批 2：主题/语言变更重建时，预设管理器窗口一并关掉，避免留下
        # 指向已销毁窗口的引用（_preset_win 只认活窗口）。
        if getattr(self, "_preset_win", None) is not None:
            try:
                if self._preset_win.winfo_exists():
                    self._preset_win.destroy()
            except Exception:
                pass
            self._preset_win = None
        self._font_targets = None
        for _job_attr in ("_card_resize_job", "_pane_sync_job", "_bg_job", "_fade_job",
                          "_bg_off_job", "_raise_job"):
            _job = getattr(self, _job_attr, None)
            if _job:
                try:
                    self.root.after_cancel(_job)
                except Exception:
                    pass
            setattr(self, _job_attr, None)
        self._pane_side = None
        self._pane_wins = {}
        self._pane_geom = {}
        self._pane_last_shown = {}
        self._w32_hwnd = {}
        self._w32_rebuild = True
        self._native = None
        self._focus_top = None
        self._bg_key = None
        self._bg_scaled = None
        self._in_layout = False
        self._layout_pending = False
        for w in self.root.winfo_children():
            w.destroy()
        self._build_ui()
        if _w32():
            self._w32_own_panes()
            try:
                self.root.after_idle(self._apply_pane_layout)
            except Exception:
                pass
        self._apply_ttk()
        self._fill_tree()
        self.state = st
        for iid, info in self.nodes.items():
            if info[0] == "leaf":
                s = st.get((info[1], info[2]))
                if s and s != "auto":
                    self._mark(iid, "leaf", info[2], s)
        self.mode = mode
        try:
            self.mode_var.set(mode)
            self.count_var.set(cnt)
            self.seed_var.set(seed)
            self.rand_var.set(rand)
            self.nsfw_var.set(nsfw)
        except Exception:
            pass
        self.results = results
        self.selected = sel
        self.safe_form = sf
        self._render_results()
        if hasattr(self, "params"):
            self.params.set_pending(pending)
        self.font_size = fs
        if getattr(self, "fs_var", None) is not None:
            try:
                self.fs_var.set(str(self.font_size))
            except Exception:
                pass
        self._apply_fonts()

    def _refresh_inspector(self):
        try:
            vals = ["%d · %s" % (i + 1, self.T("seed_n") % s) for i, (s, _sp, _p) in enumerate(self.results)]
            self.pick.configure(values=vals)
        except Exception:
            vals = []
        try:
            if not self.insp.winfo_exists():
                return
        except Exception:
            return
        self.insp.delete("1.0", "end")
        if not self.results:
            self.insp.insert("end", self.T("no_result") + "\n", "warn")
            self.pick_var.set(self.T("not_selected"))
            try:
                self.insp_title.configure(text=self.T("not_selected"))
            except Exception:
                pass
            return
        i = max(0, min(self.selected, len(self.results) - 1))
        self.selected = i
        try:
            self.pick.current(i)
        except Exception:
            pass
        s, spec, _p = self.results[i]
        self.insp_title.configure(text="%s · %s" % (self.T("item_n") % (i + 1), self.T("seed_n") % s))
        self.insp.insert("end", "seed %s\n" % s, "k")
        for k, v in spec.items():
            if isinstance(v, (list, tuple)):
                v = " / ".join(str(x) for x in v) if self.lang == "en" else "、 ".join(str(x) for x in v)
            self.insp.insert("end", "%s: %s\n" % (spec_label(k, self.lang), v), ("k", "v"))

    def _pick_changed(self, _e=None):
        try:
            i = self.pick.current()
        except Exception:
            return
        if 0 <= i < len(self.results):
            self.select_result(i)

    def _on_win_close(self):
        try:
            if getattr(self, "_fade_job", None):
                self._flush_bg_fade()
            if getattr(self, "_bg_off_job", None):
                self._flush_bg_off()
        except Exception:
            pass
        try:
            TS.save_setting("win_geom", self.root.geometry())
        except Exception:
            pass
        self.root.destroy()

    def _on_resize(self, e):
        if e.widget is not self.root:
            return
        # 拖动只改位置不改尺寸：三栏位置由 Win32 回调同步，Tk 这边只处理尺寸变化，
        # 避免每帧重排/重画造成卡顿。
        wh = (int(e.width), int(e.height))
        if wh == getattr(self, "_last_root_wh", None):
            return
        self._last_root_wh = wh
        wide = e.width >= (self.left_w + self.right_w + 400)
        if wide and not self.wide:
            self._right_pin = False
        if wide != self.wide:
            self.wide = wide
            self._apply_pane_layout()
        try:
            self.sel_label.configure(wraplength=max(120, e.width - 260))
        except Exception:
            pass
        # 批 10：主窗移动/缩放时同步三栏 Toplevel 的位置与大小
        self._schedule_pane_sync()


def _cli(argv):
    """命令行模式（打包版无控制台）：--count/--seed/--mode/--nsfw/--out/--selftest。"""
    import argparse, random, datetime
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--count", type=int, default=10)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--mode", choices=["solo", "duo"], default="solo")
    ap.add_argument("--nsfw", action="store_true")
    ap.add_argument("--out", default="")
    ap.add_argument("--selftest", action="store_true")
    a, _ = ap.parse_known_args(argv)
    base = a.seed if a.seed >= 0 else random.randint(1, 2 ** 31 - 1)
    rows = []
    for i in range(max(1, a.count)):
        s = base + i
        d = A.design_duo(s, nsfw=a.nsfw, verbose=False) if a.mode == "duo" else A.design(s, nsfw=a.nsfw, verbose=False)
        rows.append((s, d["prompt"]))
    logdir = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "DHZ")
    if a.selftest:
        ok = all(p.strip() for _s, p in rows)
        try:
            os.makedirs(logdir, exist_ok=True)
            with open(os.path.join(logdir, "startup.log"), "a", encoding="utf-8") as f:
                f.write(("selftest ok seed %d count %d\n" % (base, len(rows))) if ok else "selftest fail\n")
        except Exception:
            pass
        return 0 if ok else 1
    outp = a.out or os.path.join(os.getcwd(), "dhz_prompts.jsonl")
    with open(outp, "w", encoding="utf-8") as f:
        for s, p in rows:
            f.write(json.dumps({"seed": s, "prompt": p}, ensure_ascii=False) + "\n")
    try:
        with open(os.path.join(os.getcwd(), "cli.log"), "a", encoding="utf-8") as f:
            f.write("%s wrote %d prompts to %s\n" % (datetime.datetime.now().isoformat(timespec="seconds"), len(rows), outp))
    except Exception:
        pass
    return 0


def main():
    if len(sys.argv) > 1 and sys.argv[1].startswith("--"):
        raise SystemExit(_cli(sys.argv[1:]))
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()










