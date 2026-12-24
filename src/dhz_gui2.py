# -*- coding: utf-8 -*-
"""DHZ 组装器 ver0.5 —— 类别树 / 标签编辑 / 结果 / 结构检查（自适应三栏）。

ver0.4 改动：
- 左栏全部叶子可双击改名、右键增删；场景/物种分支可加分类；删除先确认。
- 自定义标签写 %APPDATA%\\DHZ\\tag_tree.json，不改包内数据；生成时按权重进词池。
- BREAK 分段可关（ComfyUI 不认 A1111 的 BREAK）。
"""
import csv
import json
import os
import random
import re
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
from dhz_i18n import tr, gate_label, sub_label, cat_label, param_label, spec_label, LANG_DEFAULT  # noqa: E402

APP = "DHZ 组装器"
VER = "ver0.60"

DISCLAIMER = ("本工具仅为提示词分类与拼装工具，不内置任何画师标签，也不包含任何图片或模型。"
              "左栏全部词条可由使用者自行添加、改名、删除；使用者录入的内容、生成的提示词及由此产生的图片，"
              "由使用者自行负责。使用者应自行确认所用模型、平台与素材的许可与使用条款。"
              "本工具不收集、不上传任何数据。")
THEMES = {
    "dark": {"bg": "#0f1115", "panel": "#161a20", "panel2": "#1d222a", "line": "#2a3240",
             "txt": "#e6ebf3", "dim": "#8a94a6", "blue": "#4f8cff", "red": "#e06a75",
             "green": "#4cc38a", "gold": "#d9b45c", "sel": "#1e2a3a",
             "card": "#141922", "border": "#2b3442", "accent": "#58a0ff"},
    "light": {"bg": "#f4f6fa", "panel": "#ffffff", "panel2": "#eef2f7", "line": "#d8dfe8",
              "txt": "#1b222b", "dim": "#5f6a78", "blue": "#2f6fd0", "red": "#b23b46",
              "green": "#1f8a5a", "gold": "#a8791f", "sel": "#e3edfd",
              "card": "#fbfcfe", "border": "#dde4ee", "accent": "#2f6fd0"},
}
STATE_MARK = {"auto": "○", "req": "●", "forb": "✕"}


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
    # 空分支骨架：保留门/科/属（细支槽位），不预置叶子；可右键添加标签。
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

    cloth_gate = [
        ("上装", _axis_words("cloth_top_subcats", "clothes_top")),
        ("下装", _axis_words("cloth_bottom_subcats", "clothes_bottom")),
        ("连体", _axis_words("cloth_fullbody_subcats", "clothes_onepiece")),
        ("外搭", _axis_words("cloth_outer_subcats", "clothes_outer")),
        ("配饰", _axis_words("cloth_accessory_subcats", "")),
        ("效果", _uniq([(k, 0) for k in dkeys("cloth_effect_weights") if k])),
        ("状态", _uniq([(k, 0) for k in list(dkeys("nsfw_cloth_weights")) + ["crossdressing"]])),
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
        ]),
        ("性别", "gender", [(k, pct(v)) for k, v in (P.get("solo_gender_weights") or {}).items()]),
        ("体型", "body", [
            ("体质基底", _uniq([(k, 0) for k in (
                dkeys("body_build_male") + dkeys("body_build_female") + dkeys("body_build_intersex"))])),
            ("肌肉量", _uniq([(k, 0) for k in dkeys("muscle_grades")])),
            ("脂肪量", _uniq([(k.rstrip("_"), 0) for k in dkeys("fat_grades")])),
            ("体型档", _uniq([(k, 0) for k in dkeys("body_silhouette_weights") if k])),
            ("形状", _uniq([(k, 0) for k in dkeys("body_shape_weights") if k])),
            ("肌肉细节", _uniq([(k, 0) for k in dkeys("muscle_detail_weights")])),
            ("脂肪细节", _uniq([(k, 0) for k in dkeys("fat_detail_weights")])),
            ("胸肌", _uniq([(k, 0) for k in dkeys("pecs_weights")]
                        + [(k, 0) for k in dkeys("moobs_weights")])),
            ("腹", _uniq([(k, 0) for k in (dkeys("belly_size_weights") + dkeys("belly_detail_weights"))])),
            ("臀", _uniq([(k, 0) for k in (dkeys("butt_size_weights") + dkeys("butt_detail_weights"))])),
            ("胯", _uniq([(k, 0) for k in (dkeys("hips_size_weights") + dkeys("hips_detail_weights"))])),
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
            ("行为之后·SFW", _uniq([(w, 0) for w in (P.get("state_ok") or [])
                if str(w).startswith("after_") and w not in (P.get("state_nsfw_only") or ())])),
            ("行为之后·NSFW", _uniq([(w, 0) for w in (P.get("state_ok") or [])
                if str(w).startswith("after_") and w in (P.get("state_nsfw_only") or ())])),
        ]),
        ("机位", "camera", _uniq([(w, 0) for w in dkeys("camera")])),
        ("景别", "shot", _uniq([(w, 0) for w in ckeys("shot")])),
        ("辅助视角", "camera_aux", _uniq([(w, 0) for w in dkeys("camera_aux")])),
        ("眼神", "gaze", _uniq([(w, 0) for w in dkeys("gaze_tags") if w != "eye_contact"])),
        ("眼部", "eye", _uniq([(w, 0) for w in ckeys("eye_tags")])),
        ("嘴部", "mouth", [
            ("嘴部·SFW", _uniq([(w, 0) for w in ckeys("mouth_sfw")]) or _uniq([(w, 0) for w in mouth_words])),
            ("嘴部·NSFW", _uniq([(w, 0) for w in ckeys("mouth_nsfw")])),
        ]),
        ("表情", "expression", [
            ("表情·SFW", _uniq([(w, 0) for w in ckeys("expression_sfw")])),
            ("表情·NSFW", _uniq([(w, 0) for w in ckeys("expression_nsfw")])
             or _uniq([(w, 0) for w in dkeys("expression_tags")])),
        ]),
        ("气体", "gas", _uniq([(w, 0) for w in dkeys("gas_tags")])),
        ("液体", "fluids", [
            ("生殖液体", _uniq([(w, 0) for w in dkeys("fluids_genital_weights")])
             or _uniq([(w, 0) for w in ckeys("fluids")])),
            ("身体液体", _uniq([(w, 0) for w in dkeys("fluids_bodily_weights")])),
        ]),
        ("场景", "scene", []),
        ("光位", "light_pos", [(k, pct(v)) for k, v in (P.get("light_positions") or {}).items()]),
        ("光", "light", _uniq([(w, 0) for w in (dkeys("light_sources") + dkeys("light_intensities")
                                               + dkeys("light_qualities") + dkeys("light_directions")
                                               + dkeys("light_occluders")
                                               + ["overcast", "daylight", "god rays"])])),

        ("媒介", "media", [(str(k), 0) for k in ckeys("media_only_words")]),
        ("画质", "quality", [(str(p[0]), 0) for p in (P.get("style_pairs") or []) if isinstance(p, (list, tuple)) and p]),
        ("画师", "artist", artist_rows),
    ]
    try:
        sc = json.loads((ROOT / "data" / "168_scene_dlc.json").read_text(encoding="utf-8"))
        cats = sc.get("categories") or {}
        scene_gate = []
        for cat, d in cats.items():
            if isinstance(d, dict) and d.get("spaces"):
                scene_gate.append((cat, [(t, 0) for t in d["spaces"][:14]]))
        for i, (_gn, _gk, _gc) in enumerate(gates):
            if _gk == "scene":
                gates[i] = ("场景", "scene", scene_gate)
                break
    except Exception:
        pass
    return TS.apply_tree(gates)



PARAM_ORDER = ["solo_extra", "solo_bdsm", "solo_incest", "solo_gender", "duo_theme",
               "duo_incest", "species", "gender",
               "body_build", "body_shape", "body_scale", "muscle", "fat", "breast",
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
    "body_shape_weights": "体型形状",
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
    # —— 补齐剩余参数的中文名 ——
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
    "camera_aux": "辅助视角",
    "camera_aux_prob": "辅助视角概率",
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
                 font=("Microsoft YaHei", 8)).pack(side="left", padx=8, pady=4)
        for text, cmd in ((self.app.T("reset"), self.reset), (self.app.T("save"), self.save),
                          (self.app.T("load"), self.load)):
            tk.Button(bar, text=text, command=cmd, bg=t["panel2"], fg=t["txt"],
                      relief="flat", padx=8, pady=1,
                      font=("Microsoft YaHei", 8)).pack(side="right", padx=4, pady=3)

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
                               fg="#9fc1ff", anchor="w", font=("Microsoft YaHei", 9, "bold"))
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
                 font=("Microsoft YaHei", 8)).pack(side="left")
        var = tk.DoubleVar(value=float(v))
        lab = tk.Label(head, text=_fmt(v, self.app.lang), bg=t["panel"], fg="#9fc1ff", width=7, anchor="e",
                       font=("Consolas", 8))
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
        cb = tk.Checkbutton(self.inner, text=self.app.plabel(key), variable=var, command=on,
                            bg=t["panel"], fg=t["txt"], selectcolor=t["panel2"],
                            activebackground=t["panel"], activeforeground=t["txt"],
                            anchor="w", font=("Microsoft YaHei", 8))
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
        path = os.path.join(str(ROOT), "data", "gui_params.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.pending, f, ensure_ascii=False, indent=1)
        self.app.status.configure(text=self.app.T("param_saved"))

    def load(self):
        path = os.path.join(str(ROOT), "data", "gui_params.json")
        if not os.path.exists(path):
            self.app.status.configure(text=self.app.T("param_none"))
            return
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        for kind, key, sub, var, lab, orig in self.rows:
            if sub is None:
                if key in data:
                    var.set(data[key]); lab and lab.configure(text=_fmt(data[key], self.app.lang))
            elif isinstance(data.get(key), dict) and sub in data[key]:
                var.set(data[key][sub]); lab and lab.configure(text=_fmt(data[key][sub], self.app.lang))
        self.pending = data
        self.app.status.configure(text=self.app.T("param_loaded"))

    def set_pending(self, data):
        """语言切换重建后恢复未保存的改动。"""
        if not data:
            return
        self.pending = data
        for kind, key, sub, var, lab, orig in self.rows:
            if sub is None and key in data:
                var.set(data[key]); lab and lab.configure(text=_fmt(data[key], self.app.lang))
            elif sub is not None and isinstance(data.get(key), dict) and sub in data[key]:
                var.set(data[key][sub]); lab and lab.configure(text=_fmt(data[key][sub], self.app.lang))


class App:
    def __init__(self, root, theme="dark"):
        self.root = root
        self.theme = THEMES[theme]
        self.lang = LANG_DEFAULT
        self.nodes = {}      # item_id -> (kind, gkey, name, val)
        self.node_paths = {}  # item_id -> 路径元组（父分支名）
        self.state = {}      # (gkey, name) -> 'auto'|'req'|'forb'
        self.break_on = bool(TS.load_setting("break", True))
        A.set_break(self.break_on)
        self.cap_on = bool(TS.load_setting("caption", False))  # ver0.60：衔接器（caption 渲染）
        # ver0.60 r7：权重开关（默认开）/ 前置开关（默认关）
        self.weights_on = bool(TS.load_setting("weights", True))
        self.prepend_on = bool(TS.load_setting("prepend", False))
        A.set_weights(self.weights_on)
        A.set_prepend(self.prepend_on)
        # 默认一键 furry（人类关）。老配置只迁移一次，
        # 迁移后手动改的开关照旧保存、不被覆盖。
        if TS.load_setting("defaults_v051", None) != 1:
            TS.save_setting("furry", True)
            TS.save_setting("human", False)
            TS.save_setting("defaults_v051", 1)
        self.furry_on = bool(TS.load_setting("furry", True))
        self.human_on = bool(TS.load_setting("human", False))
        A.set_furry_enabled(self.furry_on)
        A.set_human_enabled(self.human_on)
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
        self._cards = []
        try:
            self.font_size = int(TS.load_setting("font_size_v04", 10))
        except Exception:
            self.font_size = 10
        self.font_size = max(8, min(18, self.font_size))
        self._font_job = None
        self._font_targets = None
        self._apply_ttk()
        self._build_ui()
        self._fill_tree()
        # 启动默认套用安全基线（主题门 10 项禁用），不是空白树。
        # 手动「加载上次启用」可以覆盖它。
        self.reset_safe()
        root.bind("<Configure>", self._on_resize)
        root.protocol("WM_DELETE_WINDOW", self._on_win_close)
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

    # ---------------- UI ----------------
    def _apply_ttk(self):
        t = self.theme
        try:
            st = ttk.Style(self.root)
            st.theme_use("clam")
            st.configure("Treeview", background=t["panel"], fieldbackground=t["panel"],
                         foreground=t["txt"], borderwidth=0, rowheight=self._tree_rowheight())
            st.map("Treeview", background=[("selected", "#2f6fd0")],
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
                   foreground=[("selected", "#e8eef8")])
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
            f1 = tkfont.Font(root=self.root, family="Microsoft YaHei", size=fs)
            f2 = tkfont.Font(root=self.root, family="Microsoft YaHei", size=fs, weight="bold")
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

    def _btn(self, parent, text, cmd, bg=None, fg=None, padx=10, bold=False, fs=None):
        t = self.theme
        b = tk.Button(parent, text=text, command=cmd, bg=bg or t["panel2"], fg=fg or t["txt"],
                      relief="flat", padx=padx, pady=3, bd=0, cursor="hand2",
                      font=("Microsoft YaHei", fs or 9, "bold" if bold else "normal"),
                      activebackground=t["line"], activeforeground=t["txt"])
        b.bind("<Enter>", lambda e, b=b: b.configure(bg=t["line"]))
        b.bind("<Leave>", lambda e, b=b, bg=bg: b.configure(bg=bg or t["panel2"]))
        return b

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

        self._btn(row1, self.T("generate"), self.generate, bg=t["blue"], fg="#ffffff", padx=16, bold=True
                  ).pack(side="right", padx=(8, 10), pady=6)

        self.fs_var = tk.StringVar(value=str(self.font_size))

        tk.Frame(row1, bg=t["accent"], width=4).pack(side="left", fill="y", padx=(0, 10))
        tk.Label(row1, text=self.T("app"), bg=t["panel"], fg="#ffffff",
                 font=("Microsoft YaHei", 12, "bold")).pack(side="left")
        tk.Label(row1, text=" " + self.T("ver"), bg=t["panel"], fg=t["green"],
                 font=("Microsoft YaHei", 9)).pack(side="left", padx=(2, 12))

        self.mode_var = tk.StringVar(value="solo")
        for txt, val in ((self.T("solo"), "solo"), (self.T("duo"), "duo")):
            tk.Radiobutton(row1, text=txt, value=val, variable=self.mode_var, command=self._switch_mode,
                           bg=t["panel"], fg=t["txt"], selectcolor=t["panel2"],
                           activebackground=t["panel"], activeforeground=t["txt"],
                           font=("Microsoft YaHei", 9)).pack(side="left", padx=(4, 0))
        tk.Frame(row1, bg=t["line"], width=1, height=22).pack(side="left", padx=10)
        tk.Label(row1, text=self.T("seeds"), bg=t["panel"], fg=t["dim"],
                 font=("Microsoft YaHei", 9)).pack(side="left", padx=(0, 4))
        self.seed_var = tk.IntVar(value=1)
        tk.Spinbox(row1, from_=1, to=99999999, width=9, textvariable=self.seed_var, bg=t["panel2"],
                   fg=t["txt"], insertbackground=t["txt"], relief="flat", bd=0,
                   buttonbackground=t["panel2"], font=("Consolas", 9)).pack(side="left", ipady=3)
        self.rand_var = tk.BooleanVar(value=False)
        tk.Checkbutton(row1, text=self.T("rand"), variable=self.rand_var, bg=t["panel"], fg=t["txt"],
                       selectcolor=t["panel2"], activebackground=t["panel"], activeforeground=t["txt"],
                       font=("Microsoft YaHei", 9)).pack(side="left", padx=(8, 0))
        tk.Label(row1, text=self.T("count"), bg=t["panel"], fg=t["dim"],
                 font=("Microsoft YaHei", 9)).pack(side="left", padx=(12, 4))
        self.count_var = tk.IntVar(value=10)
        tk.Spinbox(row1, from_=1, to=200, width=5, textvariable=self.count_var, bg=t["panel2"],
                   fg=t["txt"], insertbackground=t["txt"], relief="flat", bd=0,
                   buttonbackground=t["panel2"], font=("Consolas", 9)).pack(side="left", ipady=3)

        self.nsfw_var = tk.BooleanVar(value=False)
        tk.Checkbutton(row2, text=self.T("nsfw"), variable=self.nsfw_var, bg=t["panel"], fg=t["txt"],
                       selectcolor=t["panel2"], activebackground=t["panel"], activeforeground=t["txt"],
                       font=("Microsoft YaHei", 9)).pack(side="left", padx=(18, 10))
        self.break_var = tk.BooleanVar(value=self.break_on)
        tk.Checkbutton(row2, text=self.T("break_seg"), variable=self.break_var, command=self._on_break,
                       bg=t["panel"], fg=t["txt"], selectcolor=t["panel2"],
                       activebackground=t["panel"], activeforeground=t["txt"],
                       font=("Microsoft YaHei", 9)).pack(side="left", padx=(0, 10))
        self.furry_var = tk.BooleanVar(value=self.furry_on)
        tk.Checkbutton(row2, text=self.T("oneclick_furry"), variable=self.furry_var, command=self._on_furry,
                       bg=t["panel"], fg=t["txt"], selectcolor=t["panel2"],
                       activebackground=t["panel"], activeforeground=t["txt"],
                       font=("Microsoft YaHei", 9)).pack(side="left", padx=(0, 6))
        self.human_var = tk.BooleanVar(value=self.human_on)
        tk.Checkbutton(row2, text=self.T("oneclick_human"), variable=self.human_var, command=self._on_human,
                       bg=t["panel"], fg=t["txt"], selectcolor=t["panel2"],
                       activebackground=t["panel"], activeforeground=t["txt"],
                       font=("Microsoft YaHei", 9)).pack(side="left", padx=(0, 10))
        self.cap_var = tk.BooleanVar(value=self.cap_on)
        tk.Checkbutton(row2, text=self.T("caption_mode"), variable=self.cap_var, command=self._on_caption,
                       bg=t["panel"], fg=t["txt"], selectcolor=t["panel2"],
                       activebackground=t["panel"], activeforeground=t["txt"],
                       font=("Microsoft YaHei", 9)).pack(side="left", padx=(0, 10))
        self.weight_var = tk.BooleanVar(value=self.weights_on)
        tk.Checkbutton(row2, text=self.T("weights_mode"), variable=self.weight_var, command=self._on_weights,
                       bg=t["panel"], fg=t["txt"], selectcolor=t["panel2"],
                       activebackground=t["panel"], activeforeground=t["txt"],
                       font=("Microsoft YaHei", 9)).pack(side="left", padx=(0, 10))
        self.prepend_var = tk.BooleanVar(value=self.prepend_on)
        tk.Checkbutton(row2, text=self.T("prepend_mode"), variable=self.prepend_var, command=self._on_prepend,
                       bg=t["panel"], fg=t["txt"], selectcolor=t["panel2"],
                       activebackground=t["panel"], activeforeground=t["txt"],
                       font=("Microsoft YaHei", 9)).pack(side="left", padx=(0, 10))

        body = tk.Frame(self.root, bg=t["bg"])
        body.pack(side="top", fill="both", expand=True)
        self.body = body
        # 三栏改 5 列网格（左栏｜拖条｜中栏｜拖条｜右栏）。
        # 左右拖条可拖动改宽并落盘，中栏吃掉剩余宽度。
        self.left = tk.Frame(body, bg=t["panel"], width=self.left_w)
        self.left.grid(row=0, column=0, sticky="ns")
        self.left.grid_propagate(False)
        self.left.pack_propagate(False)
        self.split_l = tk.Frame(body, bg=t["line"], width=8, cursor="sb_h_double_arrow")
        self.split_l.grid(row=0, column=1, sticky="ns")
        self.center = tk.Frame(body, bg=t["bg"])
        self.center.grid(row=0, column=2, sticky="nsew")
        self.split_r = tk.Frame(body, bg=t["line"], width=8, cursor="sb_h_double_arrow")
        self.split_r.grid(row=0, column=3, sticky="ns")
        self.right = tk.Frame(body, bg=t["panel"], width=self.right_w)
        self.right.grid(row=0, column=4, sticky="ns")
        self.right.grid_propagate(False)
        self.right.pack_propagate(False)
        body.rowconfigure(0, weight=1)
        for _c, _w in ((0, self.left_w), (4, self.right_w)):
            body.columnconfigure(_c, minsize=_w, weight=0)
        body.columnconfigure(2, weight=1, minsize=380)
        self.split_l.bind("<ButtonPress-1>", lambda e: self._pane_begin("left", e))
        self.split_l.bind("<B1-Motion>", self._pane_move)
        self.split_l.bind("<ButtonRelease-1>", self._pane_end)
        self.split_r.bind("<ButtonPress-1>", lambda e: self._pane_begin("right", e))
        self.split_r.bind("<B1-Motion>", self._pane_move)
        self.split_r.bind("<ButtonRelease-1>", self._pane_end)

        self._build_tree_panel()
        self._build_inspector(self.right)
        self._build_center()

        sb = tk.Frame(self.root, bg=t["panel"])
        sb.pack(side="bottom", fill="x")
        self.status = tk.Label(sb, text=self.T("ready"), anchor="w", bg=t["panel"], fg=t["dim"],
                               padx=12, pady=4, font=("Microsoft YaHei", 9))
        self.status.pack(side="left", fill="x", expand=True)
        self._btn(sb, "A+", lambda: self._font(1), padx=6, fs=9).pack(side="right", padx=(2, 8))
        self._btn(sb, "A-", lambda: self._font(-1), padx=6, fs=9).pack(side="right", padx=2)
        tk.Label(sb, textvariable=self.fs_var, bg=t["panel"], fg=t["dim"], width=3,
                 anchor="center", font=("Consolas", 9)).pack(side="right", padx=(0, 2))
        self._btn(sb, self.T("lang"), self.toggle_lang, padx=10, fs=9,
                  fg=t["accent"], bold=True).pack(side="right", padx=(2, 8))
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
            self.left.configure(width=w)
            self.body.columnconfigure(0, minsize=w)
        else:
            w = self._pane_w0 - (e.x_root - self._pane_x0)
            hi = max(380, body_w - self.left_w - 400)
            w = max(380, min(w, hi))
            self.right_w = w
            self.right.configure(width=w)
            self.body.columnconfigure(4, minsize=w)

    def _pane_end(self, _e=None):
        side, self._pane_side = self._pane_side, None
        self.split_l.configure(bg=self.theme["line"])
        self.split_r.configure(bg=self.theme["line"])
        if side == "left":
            TS.save_setting("pane_left_w", int(self.left.winfo_width() or self.left_w))
        elif side == "right":
            TS.save_setting("pane_right_w", int(self.right.winfo_width() or self.right_w))

    def _build_tree_panel(self):
        t = self.theme
        h = tk.Frame(self.left, bg=t["panel"])
        h.pack(fill="x", padx=8, pady=(8, 4))
        tk.Label(h, text=self.T("gates"), bg=t["panel"], fg="#fff", font=("Microsoft YaHei", 10, "bold")).pack(side="left")
        self._btn(h, self.T("collapse"), self.collapse_all, padx=6).pack(side="right")
        sx = tk.Frame(self.left, bg=t["panel"])
        sx.pack(fill="x", padx=8)
        self.search = tk.Entry(sx, bg=t["panel2"], fg=t["txt"], insertbackground=t["txt"], relief="flat")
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
        self._btn(bb, "💾 " + self.T("save_short"), self._save_state, padx=4, fs=self.font_size).grid(
            row=2, column=1, sticky="ew", padx=2, pady=2)
        self._btn(bb, "📂 " + self.T("load_short"), self._load_state, padx=4, fs=self.font_size).grid(
            row=3, column=0, sticky="ew", padx=2, pady=2)
        # 免责声明按钮去掉（弹窗占位、正文已在 USAGE.md/NOTICE.md），
        # 换成直接打开使用说明的按钮。
        self._btn(bb, "📖 " + self.T("usage_btn"), self._open_guide, padx=4, fs=self.font_size).grid(
            row=3, column=1, sticky="ew", padx=2, pady=2)
        # 预置档：data\presets\*.json（内置预置档），一键加载，不改变默认。
        self._btn(bb, "🎛 " + self.T("preset_btn"), self._load_preset, padx=4, fs=self.font_size).grid(
            row=4, column=0, columnspan=2, sticky="ew", padx=2, pady=2)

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
        self.res_title = tk.Label(head, text=self.T("results"), bg=t["bg"], fg=t["txt"],
                                  font=("Microsoft YaHei", 11, "bold"))
        self.res_title.pack(side="left")
        self.res_count = tk.Label(head, text="", bg=t["bg"], fg=t["dim"],
                                  font=("Microsoft YaHei", 9))
        self.res_count.pack(side="left", padx=(8, 0))
        # 结果相关按钮从顶栏挪到这里，避免窄窗口下被挤没。
        self._btn(head, self.T("save_jsonl"), self.save_jsonl, padx=7).pack(side="right", padx=(2, 0))
        self._btn(head, self.T("copy_all"), self.copy_all, padx=7).pack(side="right", padx=(2, 0))
        wrap = tk.Frame(self.center, bg=t["bg"])
        wrap.pack(fill="both", expand=True, padx=(10, 6), pady=(0, 8))
        self.canvas = tk.Canvas(wrap, bg=t["bg"], highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview,
                           style="Center.Vertical.TScrollbar")
        self.cards = tk.Frame(self.canvas, bg=t["bg"])
        self._win = self.canvas.create_window((0, 0), window=self.cards, anchor="nw")
        self.canvas.configure(yscrollcommand=sb.set)
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        self.cards.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self._on_canvas_resize)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.cards.bind("<MouseWheel>", self._on_wheel)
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
        self.canvas.itemconfigure(self._win, width=e.width)
        wl = max(280, e.width - 64)
        for lab in getattr(self, "_bodies", []):
            try:
                lab.configure(wraplength=wl)
            except Exception:
                pass

    def _render_results(self):
        t = self.theme
        for w in self.cards.winfo_children():
            w.destroy()
        self._cards = []
        self._bodies = []
        wl = max(280, (self.canvas.winfo_width() or 700) - 64)
        self.res_count.configure(text=("%d" % len(self.results)) if self.results else "")
        if not self.results:
            tk.Label(self.cards, text=self.T("empty"), bg=t["bg"], fg=t["dim"], anchor="w",
                     justify="left", wraplength=wl, font=("Microsoft YaHei", 10)
                     ).pack(fill="x", padx=10, pady=36)
            self._bind_wheel_tree(self.cards)
            return
        for i, (s, _spec, prompt) in enumerate(self.results):
            prompt = self._card_text(i)
            card = tk.Frame(self.cards, bg=t["card"], highlightthickness=1,
                            highlightbackground=t["border"], highlightcolor=t["accent"])
            card.pack(fill="x", padx=6, pady=5)
            hd = tk.Frame(card, bg=t["card"])
            hd.pack(fill="x", padx=12, pady=(8, 2))
            tk.Label(hd, text=self.T("item_n") % (i + 1), bg=t["card"], fg=t["accent"],
                     font=("Microsoft YaHei", 9, "bold")).pack(side="left")
            tk.Label(hd, text=self.T("seed_n") % s, bg=t["card"], fg=t["dim"],
                     font=("Consolas", 9)).pack(side="left", padx=10)
            self._btn(hd, self.T("copy_one"), lambda i=i: self.copy_one(i), padx=8).pack(side="right")
            self._btn(hd, self.T("check_one"), lambda i=i: self.check_result(i), padx=8
                      ).pack(side="right", padx=4)
            body = tk.Label(card, text=prompt, bg=t["card"], fg=t["txt"], anchor="w", justify="left",
                            wraplength=wl, font=("Consolas", max(9, self.font_size - 2)))
            body.pack(fill="x", padx=12, pady=(2, 10))
            self._bodies.append(body)
            for w in (card, hd, body):
                w.bind("<Button-1>", lambda e, i=i: self.select_result(i))
            self._cards.append(card)
        self._bind_wheel_tree(self.cards)
        self.select_result(min(self.selected, len(self.results) - 1), scroll=False)

    def select_result(self, i, scroll=True):
        if not self.results:
            return
        i = max(0, min(i, len(self.results) - 1))
        self.selected = i
        for j, card in enumerate(self._cards):
            card.configure(highlightbackground=self.theme["accent"] if j == i else self.theme["border"],
                           highlightthickness=2 if j == i else 1)
        if scroll and i < len(self._cards):
            try:
                self.root.update_idletasks()
                y = self._cards[i].winfo_y()
                total = max(1, self.cards.winfo_height())
                self.canvas.yview_moveto(max(0.0, (y - 8) / total))
            except Exception:
                pass
        self._refresh_inspector()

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
        tk.Label(head, text=self.T("tabs_check"), bg=t["panel"], fg=t["txt"],
                 font=("Microsoft YaHei", 10, "bold")).pack(side="left")
        self._btn(head, self.T("check"), self.check_selected, padx=8).pack(side="right")
        self.pick_var = tk.StringVar(value=self.T("not_selected"))
        self.pick = ttk.Combobox(parent, textvariable=self.pick_var, state="readonly",
                                 font=("Microsoft YaHei", 9), values=[])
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
                            padx=10, pady=6, font=("Microsoft YaHei", 9))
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
                                font=("Microsoft YaHei", self.font_size, "bold"))
        self.tree.tag_configure("auto", foreground=t["dim"])
        self.tree.tag_configure("req", foreground=t["blue"])
        self.tree.tag_configure("forb", foreground=t["red"])
        self.nodes.clear()
        self.node_paths.clear()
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
                      font=("Microsoft YaHei", max(9, self.font_size)))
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
                         insertbackground=self.theme["txt"], width=34)
            e.grid(row=i, column=1, sticky="we", padx=10, pady=6)
            vals[key] = e
        vals["surface"].insert(0, "fur")
        tk.Label(win, text=self.T("sp_name"), bg=self.theme["panel"], fg=self.theme["dim"]).grid(
            row=3, column=0, sticky="w", padx=10, pady=6)
        nm = tk.Entry(win, bg=self.theme["panel2"], fg=self.theme["txt"],
                      insertbackground=self.theme["txt"], width=34)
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

        tk.Button(win, text=self.T("save"), command=ok, bg=self.theme["blue"], fg="#fff",
                  relief="flat", padx=14, pady=4).grid(row=4, column=1, sticky="e", padx=10, pady=10)
        tk.Button(win, text=self.T("cancel"), command=win.destroy, bg=self.theme["panel2"],
                  fg=self.theme["txt"], relief="flat", padx=14, pady=4).grid(
            row=4, column=0, sticky="w", padx=10, pady=10)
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
        menu = tk.Menu(self.root, tearoff=0)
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
        if not merge:
            self._reset_all_states()
        hit = skip = 0
        for (gkey, name), st in states.items():
            iid = self._leaf_iid(gkey, name)
            if iid is None:
                skip += 1
                continue
            self.state[(gkey, name)] = st
            self._mark(iid, "leaf", name, st)
            hit += 1
        if not merge:
            self.safe_form = False
        msg = self.T("loaded_state") % (hit, skip)
        if saved_at:
            msg += " · " + saved_at
        self.status.configure(text=msg)

    def _load_preset(self):
        """加载 data\\presets 下的预置档（内置预置）。"""
        import glob
        paths = sorted(glob.glob(os.path.join(DP.ROOT, "data", "presets", "*.json")))
        if not paths:
            self.status.configure(text=self.T("preset_none"))
            return
        path = paths[0]
        states, _saved_at, note = TS.load_state_file(path)
        if not states:
            self.status.configure(text=self.T("preset_fail"))
            return
        try:
            meta = json.loads(Path(path).read_text(encoding="utf-8"))
        except Exception:
            meta = {}
        lang = getattr(self, "lang", "en")
        label = str(meta.get("name_en" if lang == "en" else "name") or "").strip()
        label = label or str(meta.get("name") or "").strip() or note.split("：")[0] or os.path.splitext(os.path.basename(path))[0]
        if not self._ask(self.T("preset_btn"), self.T("preset_confirm") % label):
            return
        # 预置档是完整基线（重置后套用）；：加载时按 preset 的 ui 字段
        # 关闭 一键人类 / 一键 furry / BREAK 分段 三个开关（缺省均关）。
        self._apply_states(states, "", merge=False)
        ui = meta.get("ui") or {}
        _ff = bool(ui.get("furry", False))
        self.furry_on = _ff
        if getattr(self, "furry_var", None) is not None:
            self.furry_var.set(_ff)
        A.set_furry_enabled(_ff)
        TS.save_setting("furry", _ff)
        _hf = bool(ui.get("human", False))
        self.human_on = _hf
        if getattr(self, "human_var", None) is not None:
            self.human_var.set(_hf)
        A.set_human_enabled(_hf)
        TS.save_setting("human", _hf)
        _bf = bool(ui.get("break", False))
        self.break_on = _bf
        if getattr(self, "break_var", None) is not None:
            self.break_var.set(_bf)
        A.set_break(_bf)
        TS.save_setting("break", _bf)
        self.status.configure(text=self.T("preset_loaded") % (label, len(states)))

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
            st.configure("Treeview", font=("Microsoft YaHei", fs), rowheight=self._tree_rowheight(fs))
            if getattr(self, "tree", None) is not None:
                self.tree.tag_configure("gate", foreground="#ffffff",
                                        font=("Microsoft YaHei", fs, "bold"))
        except Exception:
            pass
        if hasattr(self, "insp"):
            self.insp.configure(font=("Microsoft YaHei", max(8, fs - 1)))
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
                if "Consolas" in f:
                    continue
                targets.append(w)
            self._font_targets = targets
        for w in list(self._font_targets):
            try:
                if not w.winfo_exists():
                    continue
                w.configure(font=("Microsoft YaHei", fs))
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
            # 一键人类必须真的强制 human，不能只在树门上等手动点「必须」。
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
        for w in self.root.winfo_children():
            w.destroy()
        self._build_ui()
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
            TS.save_setting("win_geom", self.root.geometry())
        except Exception:
            pass
        self.root.destroy()

    def _on_resize(self, e):
        if e.widget is not self.root:
            return
        wide = e.width >= (self.left_w + self.right_w + 400)
        if wide != self.wide:
            self.wide = wide
            if wide:
                self.right.grid(row=0, column=4, sticky="ns")
                self.split_r.grid(row=0, column=3, sticky="ns")
                self.body.columnconfigure(4, weight=0, minsize=self.right_w)
            else:
                self.right.grid_remove()
                self.split_r.grid_remove()
        self.sel_label.configure(wraplength=max(120, e.width - 260))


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










