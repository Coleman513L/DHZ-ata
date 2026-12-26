# -*- coding: utf-8 -*-
"""tag_sources.py —— ver0.4 标签树叠加层 / 生效数据。

设计原则：
- 包内 CSV/JSON 不改；所有编辑写 %APPDATA%\\DHZ\\tag_tree.json（可用 DHZ_TAGS 指定）。
- GUI 树和生成结果读同一份叠加层：改名=显示名与输出词一起换；删除=从树和输出里去掉；
  新增=进入该门词池（生成时按权重出现，权重 100 即每次）。
- 场景/画师/物种/动作等新增词通过 spec 注入；其余门同名处理。复杂结构词（主题/画质）
  只保留在树里，是否参与生成由结构决定。
"""
import copy
import io
import json
import os
import random
import re
from datetime import datetime
from pathlib import Path

SCHEMA = 1
DEFAULT_WEIGHT = 25

# 门 → 装配 spec 槽。None 表示结构词，不参与随机注入。
GATE_SLOT = {
    "body": "体型", "organs": "器官", "clothes": "服装", "action": "动作",
    "camera": "机位", "shot": "景别", "camera_aux": "辅助视角", "gaze": "视线",
    "eye": "发/眼", "mouth": "表情", "expression": "表情",
    "gas": "气液", "fluids": "气液",
    "scene": "场景", "light_pos": "光位", "light": "光", "media": "限时",
    "artist": "画师", "species": "物种", "human": "物种",
}

# 人类门的标签分派到三个已有槽，不新增槽位。
HUMAN_RACE_TAGS = {
    "asian", "black", "caucasian", "latino", "arab", "indian",
    "native_american", "mixed_race",
}
HUMAN_SKIN_TAGS = {"light_skin", "tan_skin", "brown_skin", "dark_skin", "pale_skin"}
HUMAN_COUNT_TAGS = {"1boy", "1girl", "2boys", "2girls"}
HUMAN_HAIR_TAGS = {
    "bob_cut", "pixie_cut", "buzz_cut", "undercut", "braid", "twin_tails",
    "curly_hair", "wavy_hair", "straight_hair", "ponytail", "bun", "messy_hair",
}


def overlay_path():
    p = os.environ.get("DHZ_TAGS")
    if p:
        return Path(p)
    base = os.environ.get("APPDATA")
    if not base:
        base = str(Path.home() / ".config")
    return Path(base) / "DHZ" / "tag_tree.json"


def _default():
    return {"version": SCHEMA, "gates": {}}


def load_overlay():
    p = overlay_path()
    try:
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, dict) and isinstance(d.get("gates"), dict):
                d["version"] = SCHEMA
                return d
    except Exception:
        pass
    return _default()


def save_overlay(d):
    p = overlay_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, p)
        return True
    except Exception:
        return False


def _ops(d, gate):
    g = d.setdefault("gates", {}).setdefault(gate, {})
    for k, v in (("leaf_renames", {}), ("leaf_hidden", []),
                 ("branch_renames", {}), ("branch_hidden", []),
                 ("added", {}), ("added_branches", [])):
        g.setdefault(k, copy.deepcopy(v))
    return g


def _rn(m, name, limit=8):
    """链式改名：a->b, b->c 连续应用到稳定为止。"""
    seen = set()
    out = str(name)
    for _ in range(limit):
        nxt = m.get(out)
        if not nxt or nxt in seen or nxt == out:
            break
        seen.add(out)
        out = nxt
    return out


def _join(path):
    return "|".join(str(x) for x in path)


def _tags_for(ops, dpath):
    out = []
    for a in (ops["added"].get(_join(dpath)) or []):
        tag = str(a.get("tag") or "").strip()
        if tag and tag not in ops["leaf_hidden"]:
            out.append((tag, 0))
    return out


def _find_parent(nodes, parent_path):
    """在 children 结构里按显示路径找父节点；返回子列表或 None。"""
    if not parent_path:
        return nodes
    head = parent_path[0]
    for name, val in nodes:
        if name == head and isinstance(val, list):
            return _find_parent(val, parent_path[1:])
    return None


def _walk(children, path, dpath, ops):
    out = []
    for name, val in children:
        if isinstance(val, list):
            disp = _rn(ops["branch_renames"], name)
            bpath = path + (name,)
            dpath2 = dpath + (disp,)
            if name in ops["branch_hidden"] or disp in ops["branch_hidden"]:
                continue
            kids = _walk(val, bpath, dpath2, ops)
            # 本分支下新增标签
            for a in (ops["added"].get(_join(dpath2)) or []):
                tag = str(a.get("tag") or "").strip()
                if tag and tag not in ops["leaf_hidden"]:
                    kids.append((tag, 0))
            # 本分支下新增子分类（带自己的标签）
            out.append((disp, kids))
            for b in ops["added_branches"]:
                if str(b.get("parent") or "") != _join(dpath2):
                    continue
                bname = str(b.get("name") or "").strip()
                if not bname or bname in ops["branch_hidden"]:
                    continue
                tags = []
                for t in (b.get("tags") or []):
                    t = str(t).strip()
                    if t and t not in ops["leaf_hidden"]:
                        tags.append((t, 0))
                tags += _tags_for(ops, dpath2 + (bname,))
                out.append((bname, tags))
        else:
            disp = _rn(ops["leaf_renames"], name)
            if name in ops["leaf_hidden"] or disp in ops["leaf_hidden"]:
                continue
            out.append((disp, val))
    return out


def apply_tree(gates, d=None):
    """把叠加层叠到 build_gates() 的 [(gate_name, gate_key, children), ...]。"""
    d = d or load_overlay()
    out = []
    for gname, gkey, children in gates:
        ops = (d.get("gates") or {}).get(gkey) or {}
        if ops:
            ops = _ops(copy.deepcopy(d), gkey)
            children = _walk(children, (), (), ops)
            # 顶层新增标签 / 分支
            extras = []
            for a in (ops["added"].get("") or []):
                tag = str(a.get("tag") or "").strip()
                if tag and tag not in ops["leaf_hidden"]:
                    extras.append((tag, 0))
            for b in ops["added_branches"]:
                if str(b.get("parent") or "") != "":
                    continue
                bname = str(b.get("name") or "").strip()
                if bname and bname not in ops["branch_hidden"]:
                    tags = [(str(t).strip(), 0) for t in (b.get("tags") or [])
                            if str(t).strip() and str(t).strip() not in ops["leaf_hidden"]]
                    tags += _tags_for(ops, (bname,))
                    extras.append((bname, tags))
            if extras:
                children = list(children) + extras
        out.append((gname, gkey, list(children)))
    return out


def all_additions(d=None):
    d = d or load_overlay()
    out = []
    for gate, g in (d.get("gates") or {}).items():
        for bpath, items in ((g or {}).get("added") or {}).items():
            for a in items or []:
                tag = str(a.get("tag") or "").strip()
                if not tag:
                    continue
                out.append({"gate": gate, "branch": bpath, "tag": tag,
                            "weight": int(a.get("weight") or DEFAULT_WEIGHT)})
    return out


def additions_for(gate, d=None):
    d = d or load_overlay()
    g = ((d.get("gates") or {}).get(gate) or {})
    out = []
    for bpath, items in (g.get("added") or {}).items():
        for a in items or []:
            tag = str(a.get("tag") or "").strip()
            if tag:
                out.append({"branch": bpath, "tag": tag,
                            "weight": int(a.get("weight") or DEFAULT_WEIGHT)})
    return out


# ---------------- 编辑 ----------------
def rename_leaf(gate, path, old, new):
    """path 是分支路径（叶子父路径）；old 为当前显示名。"""
    old, new = str(old).strip(), str(new).strip()
    if not old or not new or old == new:
        return False, "名称不能为空或相同"
    if re.search(r"[,\n]", new):
        return False, "标签不能包含逗号或换行"
    d = load_overlay()
    g = _ops(d, gate)
    bpath = _join(path)
    # 新增词里的改名：直接改 added 里的 tag
    hit = False
    for a in (g["added"].get(bpath) or []):
        if str(a.get("tag") or "") == old:
            a["tag"] = new
            hit = True
    if not hit:
        g["leaf_renames"][old] = new
    if old in g["leaf_hidden"]:
        g["leaf_hidden"] = [x for x in g["leaf_hidden"] if x != old]
    save_overlay(d)
    return True, "已改名"


def hide_leaf(gate, leaf):
    leaf = str(leaf).strip()
    if not leaf:
        return False, "空标签"
    d = load_overlay()
    g = _ops(d, gate)
    if leaf not in g["leaf_hidden"]:
        g["leaf_hidden"].append(leaf)
    save_overlay(d)
    return True, "已删除（可恢复）"


def unhide_leaf(gate, leaf):
    d = load_overlay()
    g = _ops(d, gate)
    g["leaf_hidden"] = [x for x in g["leaf_hidden"] if x != str(leaf)]
    save_overlay(d)
    return True, "已恢复"


def add_leaf(gate, branch_path, tag, weight=DEFAULT_WEIGHT, meta=None):
    tag = str(tag).strip()
    if not tag:
        return False, "标签不能为空"
    if re.search(r"[,\n]", tag):
        return False, "标签不能包含逗号或换行"
    d = load_overlay()
    g = _ops(d, gate)
    bpath = _join(branch_path)
    items = g["added"].setdefault(bpath, [])
    for a in items:
        if str(a.get("tag") or "") == tag:
            a["weight"] = int(max(1, min(100, int(weight))))
            if meta:
                a["meta"] = dict(meta)
            save_overlay(d)
            return True, "已更新权重"
    rec = {"tag": tag, "weight": int(max(1, min(100, int(weight))))}
    if meta:
        rec["meta"] = dict(meta)
    items.append(rec)
    save_overlay(d)
    return True, "已添加"


def rename_branch(gate, path, new):
    new = str(new).strip()
    if not new or re.search(r"[,\n|]", new):
        return False, "分支名不能为空或含逗号/竖线"
    d = load_overlay()
    g = _ops(d, gate)
    old = str(path[-1]) if path else ""
    if not old:
        return False, "根节点不能改名"
    g["branch_renames"][old] = new
    # 迁移新增标签/子分支的路径段
    def mig(s):
        parts = str(s).split("|") if s else []
        return "|".join(new if p == old else p for p in parts)
    g["added"] = {mig(k): v for k, v in g["added"].items()}
    for b in g["added_branches"]:
        b["parent"] = mig(b.get("parent") or "")
    save_overlay(d)
    return True, "已改名"


def hide_branch(gate, path):
    name = str(path[-1]) if path else ""
    if not name:
        return False, "根节点不能删除"
    d = load_overlay()
    g = _ops(d, gate)
    if name not in g["branch_hidden"]:
        g["branch_hidden"].append(name)
    # 新增分支直接删掉
    g["added_branches"] = [b for b in g["added_branches"] if str(b.get("name") or "") != name]
    save_overlay(d)
    return True, "已删除分支（可恢复）"


def unhide_branch(gate, path):
    name = str(path[-1]) if path else ""
    d = load_overlay()
    g = _ops(d, gate)
    g["branch_hidden"] = [x for x in g["branch_hidden"] if x != name]
    save_overlay(d)
    return True, "已恢复"


def add_branch(gate, parent_path, name):
    name = str(name).strip()
    if not name or re.search(r"[,\n|]", name):
        return False, "分支名不能为空或含逗号/竖线"
    d = load_overlay()
    g = _ops(d, gate)
    parent = _join(parent_path)
    for b in g["added_branches"]:
        if str(b.get("name") or "") == name and str(b.get("parent") or "") == parent:
            return False, "分支已存在"
    g["added_branches"].append({"parent": parent, "name": name, "tags": []})
    save_overlay(d)
    return True, "已添加分支"


def restore_gate(gate):
    d = load_overlay()
    g = _ops(d, gate)
    g["leaf_hidden"] = []
    g["branch_hidden"] = []
    save_overlay(d)
    return True, "已恢复本门隐藏项"


def reset_all():
    save_overlay(_default())
    return True, "已清空自定义"


# ---------------- 生效到生成结果 ----------------
def _hidden_and_renames(d):
    hidden, renames = set(), {}
    for gate, g in (d.get("gates") or {}).items():
        hidden.update(str(x) for x in (g.get("leaf_hidden") or []))
        for k, v in (g.get("leaf_renames") or {}).items():
            renames[str(k)] = str(v)
    return hidden, renames


def _rn_chain(renames, t):
    return _rn(renames, t)


def _text_apply(text, hidden, renames):
    if not text:
        return text
    for old, new in renames.items():
        if old and old != new:
            text = re.sub(r"(?<![A-Za-z0-9_])" + re.escape(old) + r"(?![A-Za-z0-9_])", new, text)
    for h in sorted(hidden, key=len, reverse=True):
        if not h:
            continue
        text = re.sub(r"(?<![A-Za-z0-9_])" + re.escape(h) + r"(?![A-Za-z0-9_])", "", text)
    text = re.sub(r",\s*,", ",", text)
    text = re.sub(r",\s*\n", ",\n", text)
    text = re.sub(r"\[\s*,", "[", text)
    text = re.sub(r",\s*\]", "]", text)
    return text


def apply_result(d, seed, mode="solo", states=None, break_enabled=True,
                 overlay=None, human_enabled=False,
                 weights_enabled=None, prepend_quality=None):
    """把改名/删除/新增落到一条生成结果；solo 重装配，duo 只做文本层。"""
    if not isinstance(d, dict):
        return d
    ov = overlay or load_overlay()
    hidden, renames = _hidden_and_renames(ov)
    hidden = set(hidden)
    if not human_enabled:
        hidden |= HUMAN_RACE_TAGS | HUMAN_SKIN_TAGS | HUMAN_COUNT_TAGS | {"human"}
    if not hidden and not renames and not all_additions(ov):
        return d
    states = states or {}
    rng = random.Random(int(seed) ^ 0x5A17)
    if mode == "solo":
        spec = copy.deepcopy(d.get("spec") or {})
        for k, vs in list(spec.items()):
            if not isinstance(vs, list):
                continue
            if k == "画师":
                keep = []
                for raw in vs:
                    for part in str(raw).split(","):
                        part = part.strip()
                        if not part:
                            continue
                        name = part[3:].strip() if part.lower().startswith("by ") else part
                        name = _rn_chain(renames, name)
                        if name and name not in hidden:
                            keep.append("by " + name)
                spec[k] = [", ".join(keep)] if keep else []
                continue
            keep = []
            for v in vs:
                nv = _rn_chain(renames, v)
                if nv in hidden:
                    continue
                keep.append(nv)
            spec[k] = keep
        # 新增词：按权重注入槽；req 必进，forb 不进
        existing = set()
        for _slot, vs in spec.items():
            if isinstance(vs, list):
                for v in vs:
                    if _slot != "画师":
                        existing.add(str(v))
        for raw in (spec.get("画师") or []):
            for part in str(raw).split(","):
                part = part.strip()
                if part.lower().startswith("by "):
                    existing.add(part[3:].strip())
        for a in all_additions(ov):
            gate, tag, w = a["gate"], a["tag"], a["weight"]
            if gate == "human" and not human_enabled:
                continue
            if gate == "human":
                slot = ("物种" if tag in HUMAN_RACE_TAGS
                        else "数量" if tag in HUMAN_COUNT_TAGS
                        else "特征" if tag in HUMAN_SKIN_TAGS
                        else "发/眼")
            else:
                slot = GATE_SLOT.get(gate)
                if gate == "eye" and str(tag).strip().lower() == "eye_roll":
                    # ver0.57：eye_roll 并入视线池后走视线槽。
                    slot = "视线"
            if not slot:
                continue
            st = states.get((gate, tag), "auto")
            if st == "forb" or tag in hidden:
                continue
            if tag in existing:
                continue
            if st != "req" and rng.random() >= max(0.0, min(1.0, w / 100.0)):
                continue
            if slot == "画师":
                cur = (spec.get("画师") or [""])[0]
                # 画师保持 2–3 个上限——overlay 新增画师不得把总数推过 3。
                if len([p for p in cur.split(",") if p.strip()]) >= 3:
                    continue
                cur = cur + (", " if cur else "") + "by " + tag
                spec["画师"] = [cur]
            else:
                if gate == "human" and "human" not in (spec.get("物种") or []):
                    spec.setdefault("物种", []).insert(0, "human")
                spec.setdefault(slot, [])
                spec[slot].append(tag)
            existing.add(tag)
        try:
            import assemble as _as
            old_break = getattr(_as, "BREAK_ENABLED", True)
            old_w = getattr(_as, "WEIGHTS_ENABLED", True)
            old_p = getattr(_as, "PREPEND_QUALITY", False)
            _as.BREAK_ENABLED = bool(break_enabled)
            if weights_enabled is not None:
                _as.WEIGHTS_ENABLED = bool(weights_enabled)
            if prepend_quality is not None:
                _as.PREPEND_QUALITY = bool(prepend_quality)
            try:
                idx = _as.load_pools()
                prompt, _used = _as.assemble(spec, idx)
            finally:
                _as.BREAK_ENABLED = old_break
                _as.WEIGHTS_ENABLED = old_w
                _as.PREPEND_QUALITY = old_p
            d["spec"] = spec
            d["prompt"] = prompt
            try:
                d["prov"] = _as.provenance(_used, idx, _as.load_corpus_index())
            except Exception:
                pass
            try:
                import check_prompt as _cp
                res = _cp.check(prompt, break_required=break_enabled)
                d["errors"] = [r for r in res if r[0] == "ERROR"]
                d["warns"] = [r for r in res if r[0] == "WARN"]
            except Exception:
                pass
        except Exception:
            pass
    else:
        if d.get("prompt"):
            d["prompt"] = _text_apply(d["prompt"], hidden, renames)
    return d


def display_name(gate, name, overlay=None):
    ov = overlay or load_overlay()
    g = (ov.get("gates") or {}).get(gate) or {}
    return _rn(g.get("leaf_renames") or {}, name)


def settings_path():
    p = os.environ.get("DHZ_SETTINGS")
    if p:
        return Path(p)
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / "DHZ" / "settings.json"


def load_setting(key, default=None):
    try:
        p = settings_path()
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, dict) and key in d:
                return d[key]
    except Exception:
        pass
    return default


def save_setting(key, value):
    try:
        p = settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        d = {}
        if p.exists():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                d = {}
        if not isinstance(d, dict):
            d = {}
        d[key] = value
        p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return True
    except Exception:
        return False


# ---------------- 启用状态存档（单槽） ----------------
# 只存「自动/必须/禁止」里非 auto 的项；tag_tree 的增删/改名另存，不混在一起。
# 单槽：保存覆盖上一次，加载恢复上一次；不做命名列表、不自动加载。

def state_path():
    p = os.environ.get("DHZ_STATE")
    if p:
        return Path(p)
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / "DHZ" / "state_last.json"


def save_state(states):
    """states: {(gate, name): 'auto'|'req'|'forb'}；只落非 auto。"""
    try:
        items = []
        for (g, n), v in (states or {}).items():
            if v not in ("req", "forb"):
                continue
            if not isinstance(g, str) or not isinstance(n, str) or not n:
                continue
            items.append([g, n, v])
        items.sort()
        d = {
            "version": 1,
            "saved_at": datetime.now().isoformat(timespec="seconds"),
            "states": items,
        }
        p = state_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, p)
        return True
    except Exception:
        return False


def load_state_file(path):
    """从任意状态档读取 ({(gate, name): state}, saved_at, note)；坏文件返回 (None, '', '')。"""
    try:
        p = Path(path)
        if not p.exists():
            return None, "", ""
        d = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(d, dict):
            return None, "", ""
        out = {}
        for row in d.get("states") or []:
            if not isinstance(row, list) or len(row) != 3:
                continue
            g, n, v = row
            if isinstance(g, str) and isinstance(n, str) and n and v in ("req", "forb"):
                out[(g, n)] = v
        return out, str(d.get("saved_at") or ""), str(d.get("note") or "")
    except Exception:
        return None, "", ""


def load_state():
    """返回 ({(gate, name): state}, saved_at)；没存过或坏文件返回 (None, '')。"""
    out, saved_at, _note = load_state_file(state_path())
    return out, saved_at
