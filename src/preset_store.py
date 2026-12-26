# -*- coding: utf-8 -*-
"""DHZ 预设存档纯逻辑层（ver0.61 起，不依赖 Tk）。

职责
----
- 用户预设目录读写（v2，一档一文件 ``<id>.json``）；内置预置目录只读。
- v1 兼容：旧 ``state_last.json``（仅 states）与旧内置预置（带 ``ui``）。
- 未知字段落 ``preset["ext"]`` 原样保留；未知状态条目原样留在 ``states``。
- 列表 / 新建 / 更新 / 改名 / 删除 / 导入 / 导出 / 旧槽迁移 / 树签名。
- 写入用临时文件 + ``os.replace`` 原子替换。
- 路径可注入（``DHZ_PRESETS`` / ``DHZ_STATE`` / ``DHZ_ROOT`` / 显式参数），
  单测不触碰真实 ``%APPDATA%``。

数据模型（内存里的 preset 字典）
--------------------------------


    {
      "format": "dhz-preset", "version": 2,
      "id": "", "source": "user|builtin", "path": "",   # 内存元数据，不写进文件
      "name": "", "name_en": "", "note": "", "note_en": "",
      "created_at": "", "updated_at": "", "app_version": "",
      "tree_sig": None | {"gates": 23, "subgroups": 305, "leaves": 1483, "sha1": "..."},
      "sections": ["states", ...],                       # 由实际存在的节推导
      "states": [["gate", "name", "req|forb"], ...],     # 始终存在，稀疏、排序
      "overlay": None | {...},
      "switches": None | {...},
      "prefs": None | {...},
      "params": None | {...},
      "ext": {...},                                      # 未识别字段原样保留
    }

分节为 ``states / overlay / switches / prefs / params``。除 ``states`` 外，
``None`` 表示「此档不含该节」；空 overlay（无 gates）、空 dict 的其它节在
规范化时收成 ``None``。
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path

__all__ = [
    "PRESET_FORMAT", "PRESET_VERSION", "SECTIONS", "SWITCH_KEYS", "PREF_KEYS",
    "LEGACY_SWITCH_KEYS", "SAFE_DEFAULT_ID", "PROTECTED_IDS", "PresetError", "protected_entry",
    "default_presets_dir", "default_state_last_path", "default_builtin_dir",
    "default_params_path", "default_legacy_params_path",
    "normalize_states", "states_to_dict", "state_counts", "split_states",
    "normalize_overlay", "normalize_switches", "normalize_prefs", "normalize_params",
    "normalize_tree_sig", "normalize_preset", "make_preset", "preset_to_dict",
    "read_preset", "list_presets", "get_preset", "save_new_preset", "update_preset",
    "rename_preset", "delete_preset", "import_preset", "export_preset",
    "migrate_legacy_slot", "safe_filename", "derive_sections",
    "tree_signature", "tree_sig_mismatch",
]

PRESET_FORMAT = "dhz-preset"
PRESET_VERSION = 2

SECTIONS = ("states", "overlay", "switches", "prefs", "params")

# 生成开关（七个全进预设）。显示顺序同评估文档。
SWITCH_KEYS = ("nsfw", "break", "furry", "human", "caption", "weights", "prepend", "hot")

# ver0.61 批 9：受保护的虚拟内置样式 id（磁盘上不留文件、用户不可删改/遮蔽）。
# ``safe_default`` 由 GUI 按当前门树实时生成（见 dhz_gui2._safe_default_entry）。
SAFE_DEFAULT_ID = "safe_default"
PROTECTED_IDS = (SAFE_DEFAULT_ID,)

# 应用偏好节允许的已知键（未知键仍原样保留在预置文件里）。
PREF_KEYS = ("theme", "lang", "font_size_v04", "pane_left_w", "pane_right_w", "win_geom")

# v1 内置预置 `ui` 里可映射到 switches 的三个键。
LEGACY_SWITCH_KEYS = ("break", "furry", "human")

_V2_KNOWN_KEYS = frozenset({
    "format", "version", "name", "name_en", "note", "note_en",
    "created_at", "updated_at", "saved_at",
    "app_version", "tree_sig", "sections",
    "states", "overlay", "switches", "prefs", "params",
    "ui", "ext",
})
_MEMORY_ONLY_KEYS = frozenset({"id", "source", "path"})

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_FILENAME_BAD_RE = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_WIN_RESERVED = frozenset(
    ["CON", "PRN", "AUX", "NUL"]
    + ["COM%d" % i for i in range(1, 10)]
    + ["LPT%d" % i for i in range(1, 10)]
)


class PresetError(Exception):
    """预设读写/校验失败的统一异常。"""


# ---------------------------------------------------------------------------
# 路径
# ---------------------------------------------------------------------------

def _default_appdata():
    for var in ("APPDATA", "XDG_CONFIG_HOME"):
        val = os.environ.get(var)
        if val and val.strip():
            return Path(val)
    return Path.home() / ".config"


def default_presets_dir():
    """用户预设目录：``DHZ_PRESETS`` 优先，否则 ``%APPDATA%/DHZ/presets``。"""
    env = os.environ.get("DHZ_PRESETS", "").strip()
    if env:
        return Path(os.path.abspath(env))
    return _default_appdata() / "DHZ" / "presets"


def default_state_last_path():
    """旧 v1 单槽存档路径（迁移来源 / 兼容读）：``DHZ_STATE`` 优先。"""
    env = os.environ.get("DHZ_STATE", "").strip()
    if env:
        return Path(os.path.abspath(env))
    return _default_appdata() / "DHZ" / "state_last.json"


def default_params_path():
    """参数面板快照的新位置：``DHZ_PARAMS`` 优先，否则 ``%APPDATA%/DHZ/gui_params.json``。"""
    env = os.environ.get("DHZ_PARAMS", "").strip()
    if env:
        return Path(os.path.abspath(env))
    return _default_appdata() / "DHZ" / "gui_params.json"


def default_legacy_params_path():
    """参数面板快照的旧位置：``DHZ_PARAMS_LEGACY`` 优先，否则 ``<root>/data/gui_params.json``。"""
    env = os.environ.get("DHZ_PARAMS_LEGACY", "").strip()
    if env:
        return Path(os.path.abspath(env))
    return _default_root() / "data" / "gui_params.json"


def _default_root():
    env = os.environ.get("DHZ_ROOT", "").strip()
    if env:
        return Path(os.path.abspath(env))
    if getattr(sys, "frozen", False):
        return Path(os.path.dirname(os.path.abspath(sys.executable)))
    return Path(__file__).resolve().parent.parent


def default_builtin_dir(root=None):
    """内置预置目录：``<root>/data/presets``（root 缺省按 DHZ_ROOT / frozen / 源码位置推）。"""
    if root is not None:
        return Path(root) / "data" / "presets"
    return _default_root() / "data" / "presets"


def safe_filename(name, fallback="preset", max_len=80):
    """把显示名转成可用的导出文件名（不含扩展名）。"""
    s = _FILENAME_BAD_RE.sub("_", str(name or ""))
    s = re.sub(r"\s+", " ", s).strip().strip(" .")
    if len(s) > max_len:
        s = s[:max_len].rstrip(" .")
    if not s:
        return fallback
    if s.split(".")[0].upper() in _WIN_RESERVED:
        s = "_" + s
    return s


def _now():
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


# ---------------------------------------------------------------------------
# 规范化
# ---------------------------------------------------------------------------

def _str(v):
    return v.strip() if isinstance(v, str) else ""


def _state_value(v):
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("req", "forb"):
            return s
    return None


def normalize_states(states):
    """接受 ``[[gate, name, "req"|"forb"], ...]`` 或 ``{gate: {name: value}}``。

    返回按 ``(gate, name)`` 排序、去重（后者覆盖前者）的列表；非法行丢弃。
    """
    merged = {}
    if isinstance(states, dict):
        for gate, leaves in states.items():
            if not isinstance(gate, str) or not isinstance(leaves, dict):
                continue
            for name, val in leaves.items():
                if not isinstance(name, str):
                    continue
                sv = _state_value(val)
                if sv:
                    merged[(gate, name)] = sv
    elif isinstance(states, (list, tuple)):
        for row in states:
            if not isinstance(row, (list, tuple)) or len(row) < 3:
                continue
            gate, name, val = row[0], row[1], row[2]
            if not isinstance(gate, str) or not isinstance(name, str):
                continue
            sv = _state_value(val)
            if sv:
                merged[(gate, name)] = sv
    return [[g, n, merged[(g, n)]] for g, n in sorted(merged)]


def states_to_dict(states):
    """状态列表 → ``{gate: {name: "req"|"forb"}}``（与旧 GUI 内存结构兼容）。"""
    out = {}
    for gate, name, val in normalize_states(states):
        out.setdefault(gate, {})[name] = val
    return out


def state_counts(states):
    """返回 ``(req 数, forb 数)``。"""
    req = forb = 0
    for _gate, _name, val in normalize_states(states):
        if val == "req":
            req += 1
        else:
            forb += 1
    return req, forb


def split_states(states, known):
    """按当前树已知叶子拆成 ``(known_rows, unknown_rows)``（排序同 normalize_states）。"""
    known_set = set()
    for row in known or ():
        if isinstance(row, (list, tuple)) and len(row) >= 2:
            known_set.add((row[0], row[1]))
    kept, unknown = [], []
    for row in normalize_states(states):
        (kept if (row[0], row[1]) in known_set else unknown).append(row)
    return kept, unknown


def normalize_overlay(overlay):
    """自定义标签 overlay：保留未知子键；无 gates 视为不含该节。"""
    if not isinstance(overlay, dict):
        return None
    gates = overlay.get("gates")
    if not isinstance(gates, dict) or not gates:
        return None
    out = {k: copy.deepcopy(v) for k, v in overlay.items() if k != "gates"}
    ver = overlay.get("version")
    out["version"] = ver if isinstance(ver, int) and not isinstance(ver, bool) else 1
    out["gates"] = copy.deepcopy(gates)
    return out


def normalize_switches(switches):
    """生成开关节：已知七键收成 bool；未知键原样保留（向前兼容）。"""
    if not isinstance(switches, dict):
        return None
    out = {}
    for key, val in switches.items():
        if not isinstance(key, str):
            continue
        if key in SWITCH_KEYS:
            if isinstance(val, bool):
                out[key] = val
            elif isinstance(val, int) and val in (0, 1):
                out[key] = bool(val)
        else:
            out[key] = copy.deepcopy(val)
    return out or None


def normalize_prefs(prefs):
    """应用偏好节：原样保留（未知键也保留），空 dict 视为不含该节。"""
    if not isinstance(prefs, dict):
        return None
    out = {}
    for key, val in prefs.items():
        if isinstance(key, str):
            out[key] = copy.deepcopy(val)
    return out or None


def normalize_params(params):
    """参数面板快照节：非空 dict 原样保留。"""
    if not isinstance(params, dict) or not params:
        return None
    return copy.deepcopy(params)


def normalize_tree_sig(sig):
    if not isinstance(sig, dict):
        return None
    out = copy.deepcopy(sig)
    for key in ("gates", "subgroups", "leaves"):
        if key in out and not isinstance(out[key], bool):
            try:
                out[key] = int(out[key])
            except (TypeError, ValueError):
                out.pop(key, None)
    if "sha1" in out and not isinstance(out["sha1"], str):
        out.pop("sha1", None)
    return out or None


def derive_sections(preset):
    """按实际存在的节推导 ``sections``（顺序固定为 SECTIONS）。"""
    out = ["states"]
    for key in ("overlay", "switches", "prefs", "params"):
        if preset.get(key) is not None:
            out.append(key)
    return out


def _parse_version(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, str) and v.strip().isdigit():
        return int(v.strip())
    return None


def normalize_preset(data, *, source="user", preset_id="", path=None):
    """把落盘 JSON 或内存 preset 规范化成统一内存结构（不丢未知字段）。"""
    if not isinstance(data, dict):
        raise PresetError("预设内容不是 JSON 对象")
    fmt = data.get("format")
    if fmt is not None and fmt != PRESET_FORMAT:
        raise PresetError("不是 DHZ 预设文件（format=%r）" % (fmt,))
    ver_num = _parse_version(data.get("version"))
    if fmt == PRESET_FORMAT or ver_num == PRESET_VERSION:
        if fmt != PRESET_FORMAT:
            raise PresetError("预设缺少 format=%s" % PRESET_FORMAT)
        if ver_num not in (None, PRESET_VERSION):
            raise PresetError("不支持的预设版本：%r（本程序支持 version=%d）"
                              % (data.get("version"), PRESET_VERSION))
        is_v2 = True
    else:
        if ver_num not in (None, 1):
            raise PresetError("不支持的预设版本：%r" % (data.get("version"),))
        if "states" not in data and "ui" not in data:
            raise PresetError("缺少 states，无法识别为预设")
        is_v2 = False

    ext = {}
    raw_ext = data.get("ext")
    if isinstance(raw_ext, dict):
        ext.update(copy.deepcopy(raw_ext))
    for key, val in data.items():
        if key in _MEMORY_ONLY_KEYS or key in _V2_KNOWN_KEYS:
            continue
        ext[key] = copy.deepcopy(val)

    saved_at = _str(data.get("saved_at"))
    created_at = _str(data.get("created_at")) or saved_at
    updated_at = _str(data.get("updated_at")) or saved_at

    states = normalize_states(data.get("states"))

    overlay = normalize_overlay(data.get("overlay")) if is_v2 else None
    switches = normalize_switches(data.get("switches")) if is_v2 else None
    if not is_v2 and isinstance(data.get("ui"), dict):
        ui = data["ui"]
        ui_sw = {}
        for key in LEGACY_SWITCH_KEYS:
            if isinstance(ui.get(key), bool):
                ui_sw[key] = ui[key]
        if ui_sw:
            switches = dict(ui_sw)
        left = {k: copy.deepcopy(v) for k, v in ui.items() if k not in LEGACY_SWITCH_KEYS}
        if left:
            ext.setdefault("ui", {}).update(left)
    prefs = normalize_prefs(data.get("prefs")) if is_v2 else None
    params = normalize_params(data.get("params")) if is_v2 else None

    preset = {
        "format": PRESET_FORMAT,
        "version": PRESET_VERSION,
        "id": preset_id if isinstance(preset_id, str) else "",
        "source": source if isinstance(source, str) and source else "user",
        "path": str(path) if path is not None else "",
        "name": _str(data.get("name")),
        "name_en": _str(data.get("name_en")),
        "note": _str(data.get("note")),
        "note_en": _str(data.get("note_en")),
        "created_at": created_at,
        "updated_at": updated_at,
        "app_version": _str(data.get("app_version")),
        "tree_sig": normalize_tree_sig(data.get("tree_sig")),
        "sections": [],
        "states": states,
        "overlay": overlay,
        "switches": switches,
        "prefs": prefs,
        "params": params,
        "ext": ext,
    }
    preset["sections"] = derive_sections(preset)
    return preset


def make_preset(name, *, name_en="", note="", note_en="", states=None, overlay=None,
                switches=None, prefs=None, params=None, app_version="", tree_sig=None,
                ext=None, now=None):
    """构造一份新预设（内存形式，未分配 id，未落盘）。"""
    stamp = now or _now()
    data = {
        "format": PRESET_FORMAT,
        "version": PRESET_VERSION,
        "name": name if isinstance(name, str) else "",
        "name_en": name_en if isinstance(name_en, str) else "",
        "note": note if isinstance(note, str) else "",
        "note_en": note_en if isinstance(note_en, str) else "",
        "created_at": stamp,
        "updated_at": stamp,
        "app_version": app_version if isinstance(app_version, str) else "",
        "tree_sig": tree_sig,
        "states": states if states is not None else [],
        "overlay": overlay,
        "switches": switches,
        "prefs": prefs,
        "params": params,
        "ext": ext if isinstance(ext, dict) else {},
    }
    return normalize_preset(data, source="user", preset_id="", path=None)


def _as_preset(preset):
    """接受内存 preset、落盘 v2 dict 或裸规格 dict，统一成内存 preset。"""
    if not isinstance(preset, dict):
        raise PresetError("预设内容不是 JSON 对象")
    if preset.get("format") == PRESET_FORMAT and preset.get("version") == PRESET_VERSION:
        return normalize_preset(
            preset,
            source=preset.get("source") or "user",
            preset_id=preset.get("id") or "",
            path=preset.get("path") or None,
        )
    if ("format" not in preset and "version" not in preset
            and any(k in preset for k in ("overlay", "switches", "prefs", "params"))):
        data = dict(preset)
        data["format"] = PRESET_FORMAT
        data["version"] = PRESET_VERSION
        return normalize_preset(data, source="user")
    return normalize_preset(preset, source="user")


def preset_to_dict(preset):
    """内存 preset → 落盘 v2 dict（去掉 id/source/path，未知字段收进 ext）。"""
    p = _as_preset(preset)
    out = {
        "format": PRESET_FORMAT,
        "version": PRESET_VERSION,
        "name": p["name"],
        "name_en": p["name_en"],
        "note": p["note"],
        "note_en": p["note_en"],
        "created_at": p["created_at"],
        "updated_at": p["updated_at"],
        "app_version": p["app_version"],
    }
    if p.get("tree_sig") is not None:
        out["tree_sig"] = copy.deepcopy(p["tree_sig"])
    out["sections"] = derive_sections(p)
    out["states"] = [list(row) for row in p["states"]]
    for key in ("overlay", "switches", "prefs", "params"):
        if p.get(key) is not None:
            out[key] = copy.deepcopy(p[key])
    if p.get("ext"):
        out["ext"] = copy.deepcopy(p["ext"])
    return out


# ---------------------------------------------------------------------------
# 读写
# ---------------------------------------------------------------------------

def _write_json_atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("%s.tmp-%d-%s" % (path.name, os.getpid(), uuid.uuid4().hex[:6]))
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def read_preset(path, *, source="user"):
    """读一个预设文件（v1 或 v2 均可），返回规范化内存 preset。"""
    path = Path(path)
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
    except OSError as e:
        raise PresetError("读取预设失败：%s（%s）" % (path.name, e)) from e
    except ValueError as e:
        raise PresetError("预设文件不是合法 JSON：%s（%s）" % (path.name, e)) from e
    try:
        return normalize_preset(data, source=source, preset_id=path.stem, path=path)
    except PresetError as e:
        raise PresetError("%s：%s" % (path.name, e)) from e


def _safe_id(preset_id):
    if not isinstance(preset_id, str) or not _ID_RE.match(preset_id):
        raise PresetError("非法的预设 id：%r" % (preset_id,))
    return preset_id


def _user_dir(dir_path):
    return Path(dir_path) if dir_path is not None else default_presets_dir()


def _builtin_dir(builtin_dir):
    return Path(builtin_dir) if builtin_dir is not None else default_builtin_dir()


def _json_files(dir_path):
    d = Path(dir_path)
    if not d.is_dir():
        return []
    try:
        files = [p for p in d.iterdir() if p.is_file() and p.suffix.lower() == ".json"]
    except OSError:
        return []
    files.sort(key=lambda p: p.name.lower())
    return files


def _new_id():
    return datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:4]


def _unique_id(dir_path):
    d = Path(dir_path)
    for _ in range(50):
        pid = _new_id()
        if not (d / (pid + ".json")).exists():
            return pid
    return _new_id() + "-" + uuid.uuid4().hex[:8]


def protected_entry(preset, preset_id=SAFE_DEFAULT_ID):
    """构造受保护内置样式的列表条目（虚拟项：不落盘，GUI 注入管理器/读取框）。"""
    pid = _safe_id(preset_id)
    p = _as_preset(preset)
    p["id"] = pid
    p["source"] = "builtin"
    p["path"] = ""
    p["sections"] = derive_sections(p)
    entry = _entry_from_preset(p)
    entry["protected"] = True
    return entry


def _entry_from_preset(p):
    req, forb = state_counts(p.get("states") or [])
    return {
        "id": p.get("id", ""),
        "source": p.get("source", "user"),
        "path": p.get("path", ""),
        "name": p.get("name", ""),
        "name_en": p.get("name_en", ""),
        "note": p.get("note", ""),
        "state_count": len(p.get("states") or []),
        "req_count": req,
        "forb_count": forb,
        "sections": list(p.get("sections") or []),
        "updated_at": p.get("updated_at", ""),
        "protected": p.get("id") in PROTECTED_IDS,
        "error": "",
        "preset": p,
    }


def _error_entry(path, source, err):
    return {
        "id": path.stem,
        "source": source,
        "path": str(path),
        "name": path.stem,
        "name_en": "",
        "note": "",
        "state_count": 0,
        "req_count": 0,
        "forb_count": 0,
        "sections": [],
        "updated_at": "",
        "protected": False,
        "error": str(err),
        "preset": None,
    }


def _scan_dir(dir_path, source):
    out = []
    for f in _json_files(dir_path):
        # 受保护 id 不在磁盘上：同名文件（用户或内置）一律忽略，防止遮蔽虚拟 safe_default。
        if f.stem in PROTECTED_IDS:
            continue
        try:
            out.append(_entry_from_preset(read_preset(f, source=source)))
        except PresetError as e:
            out.append(_error_entry(f, source, e))
    return out


def list_presets(dir_path=None, builtin_dir=None):
    """列出用户预设（前）与内置预置（后）；同 id 用户档遮蔽内置；坏档带 ``error``。"""
    d = _user_dir(dir_path)
    b = _builtin_dir(builtin_dir)
    user = _scan_dir(d, "user")
    user.sort(key=lambda e: e["id"])
    user.sort(key=lambda e: e["updated_at"], reverse=True)
    seen = {e["id"] for e in user}
    builtin = [e for e in _scan_dir(b, "builtin") if e["id"] not in seen]
    return user + builtin


def get_preset(preset_id, *, dir_path=None, builtin_dir=None, source=None):
    """按 id 取预设（默认先用户后内置）；支持显式 source=\"user\"|\"builtin\"。"""
    pid = _safe_id(preset_id)
    if pid in PROTECTED_IDS:
        raise PresetError("受保护样式不可从磁盘读取：%s" % pid)
    d = _user_dir(dir_path)
    b = _builtin_dir(builtin_dir)
    if source not in (None, "user", "builtin"):
        raise PresetError("未知预设来源：%r" % (source,))
    if source in (None, "user"):
        f = d / (pid + ".json")
        if f.is_file():
            return read_preset(f, source="user")
    if source in (None, "builtin"):
        f = b / (pid + ".json")
        if f.is_file():
            return read_preset(f, source="builtin")
    raise PresetError("预设不存在：%s" % pid)


# ---------------------------------------------------------------------------
# 写操作
# ---------------------------------------------------------------------------

def save_new_preset(preset, *, dir_path=None, now=None, app_version=None, tree_sig=None):
    """另存为新预设（总分配新 id，忽略传入的 id）；返回落盘后的内存 preset。"""
    d = _user_dir(dir_path)
    p = _as_preset(preset)
    stamp = now or _now()
    if app_version is not None:
        p["app_version"] = str(app_version)
    if tree_sig is not None:
        p["tree_sig"] = normalize_tree_sig(tree_sig)
    p["created_at"] = p.get("created_at") or stamp
    p["updated_at"] = stamp
    p["id"] = _unique_id(d)
    p["source"] = "user"
    p["path"] = str(d / (p["id"] + ".json"))
    p["sections"] = derive_sections(p)
    _write_json_atomic(Path(p["path"]), preset_to_dict(p))
    return p


def update_preset(preset, *, dir_path=None, now=None, app_version=None, tree_sig=None):
    """盖写已有用户预设（保留原 created_at，刷新 updated_at）。"""
    d = _user_dir(dir_path)
    p = _as_preset(preset)
    pid = _safe_id(p.get("id") or "")
    if pid in PROTECTED_IDS:
        raise PresetError("受保护样式不可修改：%s" % pid)
    path = d / (pid + ".json")
    if not path.is_file():
        raise PresetError("预设不存在：%s" % pid)
    stamp = now or _now()
    old_created = ""
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            old = json.load(f)
        if isinstance(old, dict):
            old_created = _str(old.get("created_at")) or _str(old.get("saved_at"))
    except (OSError, ValueError):
        old_created = ""
    p["created_at"] = old_created or p.get("created_at") or stamp
    p["updated_at"] = stamp
    if app_version is not None:
        p["app_version"] = str(app_version)
    if tree_sig is not None:
        p["tree_sig"] = normalize_tree_sig(tree_sig)
    p["source"] = "user"
    p["path"] = str(path)
    p["sections"] = derive_sections(p)
    _write_json_atomic(path, preset_to_dict(p))
    return p


def rename_preset(preset_id, new_name, new_name_en=None, *, dir_path=None, now=None):
    """改名（只改显示名，文件名/ id 不变）；内置预设不可改名。"""
    d = _user_dir(dir_path)
    _pid = _safe_id(preset_id)
    if _pid in PROTECTED_IDS:
        raise PresetError("受保护样式不可改名：%s" % _pid)
    p = get_preset(_pid, dir_path=d, builtin_dir=d, source="user")
    name = new_name.strip() if isinstance(new_name, str) else ""
    if not name:
        raise PresetError("预设名称不能为空")
    p["name"] = name
    if new_name_en is not None:
        p["name_en"] = new_name_en.strip() if isinstance(new_name_en, str) else ""
    return update_preset(p, dir_path=d, now=now)


def delete_preset(preset_id, *, dir_path=None):
    """删除用户目录下的预设文件；内置/不存在/非法 id 一律报错。"""
    d = _user_dir(dir_path)
    pid = _safe_id(preset_id)
    if pid in PROTECTED_IDS:
        raise PresetError("受保护样式不可删除：%s" % pid)
    path = d / (pid + ".json")
    if not path.is_file():
        raise PresetError("预设不存在：%s" % pid)
    path.unlink()
    return True


def _unique_display_name(base, names):
    base = (base or "").strip() if isinstance(base, str) else ""
    base = base or "未命名预设"
    if base not in names:
        return base
    i = 2
    while "%s (%d)" % (base, i) in names:
        i += 1
    return "%s (%d)" % (base, i)


def import_preset(src_path, *, dir_path=None, new_name=None, new_name_en=None,
                  now=None, app_version=None, tree_sig=None):
    """导入外部预设文件（v1/v2 均可）为用户预设：新 id、重名自动加 `` (2)`` 后缀。"""
    d = _user_dir(dir_path)
    src = Path(src_path)
    p = read_preset(src, source="user")
    names = {e["name"] for e in _scan_dir(d, "user")
             if not e.get("error") and e.get("name")}
    base = new_name.strip() if isinstance(new_name, str) and new_name.strip() else (
        p.get("name") or src.stem)
    p["name"] = _unique_display_name(base, names)
    if new_name_en is not None:
        p["name_en"] = new_name_en.strip() if isinstance(new_name_en, str) else ""
    stamp = now or _now()
    p["created_at"] = stamp
    p["updated_at"] = stamp
    p["id"] = ""
    if app_version is not None:
        p["app_version"] = str(app_version)
    if tree_sig is not None:
        p["tree_sig"] = normalize_tree_sig(tree_sig)
    return save_new_preset(p, dir_path=d, now=stamp)


def export_preset(preset, dest):
    """把预设导出成 v2 JSON。``dest`` 是目录时用安全化的显示名 + ``.json``。"""
    p = _as_preset(preset)
    dest = Path(dest)
    if dest.is_dir():
        base = p.get("name") or p.get("name_en") or "preset"
        dest = dest / (safe_filename(base) + ".json")
    _write_json_atomic(dest, preset_to_dict(p))
    return dest


def migrate_legacy_slot(*, state_last_path=None, dir_path=None, now=None):
    """把旧 v1 快捷档 ``state_last.json`` 迁移成一条用户预设（幂等）。

    - 无旧档 / 已迁移过 → 返回 ``None``；
    - 迁移后 ``ext.legacy_source = "state_last"`` 作为已迁移标记；原文件不删不改；
    - 旧档损坏 → 抛 ``PresetError``（由 GUI 决定只提示不崩）。
    """
    d = _user_dir(dir_path)
    for entry in _scan_dir(d, "user"):
        p = entry.get("preset")
        if p and (p.get("ext") or {}).get("legacy_source") == "state_last":
            return None
    src = Path(state_last_path) if state_last_path is not None else default_state_last_path()
    if not src.is_file():
        return None
    legacy = read_preset(src, source="legacy")
    names = {e["name"] for e in _scan_dir(d, "user") if not e.get("error")}
    name = _unique_display_name("旧快捷档（ver0.60 迁移）", names)
    note = legacy.get("note") or "由旧版 state_last.json 自动迁移（快捷档）"
    p = make_preset(
        name,
        name_en="Legacy quick save (v0.60)",
        note=note,
        states=legacy.get("states") or [],
        app_version=legacy.get("app_version") or "",
        now=now or _now(),
        ext={"legacy_source": "state_last"},
    )
    return save_new_preset(p, dir_path=d, now=now or _now())


# ---------------------------------------------------------------------------
# 树签名
# ---------------------------------------------------------------------------

def tree_signature(gates):
    """对 ``build_gates()`` 形态的树算签名。

    ``gates = [(gname, gkey, children), ...]``，``children`` 每项 ``(name, val)``；
    ``val`` 为 list 表示子组（递归），否则为叶子。统计全树门/子组/叶子数，
    并按排序后的节点路径算 sha1（与节点顺序无关，改名/增删会变）。
    签名统计的是**窗口当前有效树**（含已应用 overlay）。
    """
    lines = []
    gate_count = 0
    sub_count = 0
    leaf_count = 0

    def walk(gkey, prefix, children):
        nonlocal sub_count, leaf_count
        if not isinstance(children, (list, tuple)):
            return
        for item in children:
            if not isinstance(item, (list, tuple)) or len(item) < 2:
                continue
            name = item[0]
            val = item[1]
            path = prefix + (str(name),)
            if isinstance(val, list):
                sub_count += 1
                lines.append("B\t%s\t%s" % (gkey, "/".join(path)))
                walk(gkey, path, val)
            else:
                leaf_count += 1
                lines.append("L\t%s\t%s" % (gkey, "/".join(path)))

    for gate in gates or ():
        if not isinstance(gate, (list, tuple)) or len(gate) < 3:
            continue
        gate_count += 1
        walk(str(gate[1]), (), gate[2])
    blob = "\n".join(sorted(lines)).encode("utf-8")
    return {
        "gates": gate_count,
        "subgroups": sub_count,
        "leaves": leaf_count,
        "sha1": hashlib.sha1(blob).hexdigest(),
    }


def tree_sig_mismatch(preset_sig, current_sig):
    """比对预设签名与当前树签名；一致或无法比较返回 ``None``，否则返回提示句。"""
    a = normalize_tree_sig(preset_sig)
    b = normalize_tree_sig(current_sig)
    if not a or not b:
        return None
    diffs = []
    for key, label in (("gates", "门"), ("subgroups", "子组"), ("leaves", "叶子")):
        if key in a and key in b and a[key] != b[key]:
            diffs.append("%s：预设 %s，当前 %s" % (label, a[key], b[key]))
    if a.get("sha1") and b.get("sha1") and a["sha1"] != b["sha1"]:
        diffs.append("叶子结构指纹不同")
    return "；".join(diffs) if diffs else None
