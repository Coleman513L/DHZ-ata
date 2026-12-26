"""assemble.py —— 按 06 骨架组装 prompt，并给出每个词的出处 + 自检结果。

用法：
    python assemble.py --demo
    python assemble.py --spec my.txt
    python assemble.py --spec my.txt --json   # 只输出 JSON

spec 文件格式（一行一个槽，`槽: 词, 词`，# 开头是注释）：
    数量: solo
    物种: anthro, female, squirrel
    特征: white fur, amber eyes
    体型: chubby
    服装: sweater, jeans, white apron
    动作: holding, smiling
    机位: from side
    景别: cowboy shot
    视线: looking at viewer
    画风: 厚涂
    光位: on
    限时: dappled sunlight
    场景: cafe, table, window
    光: daylight
    前景: depth of field

池子：96 服装 / 97 配件总表 / 101 动作池；查不到的词标「池外」，仍然可用，只是没有出处。
"""
import argparse
import csv
import functools
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_prompt as CP
import dhz_paths

ARCH = dhz_paths.ARCH
# (池名, 路径, 词列名)；全部指向 _v2（按官方词库重建后的可写版本）
POOLS = [
    ("96 服装池", os.path.join(ARCH, "96_服装池_v2.csv"), "tag"),
    ("97 配件总表", os.path.join(ARCH, "97_配件总表_v2.csv"), "tag"),
    ("101 动作池", os.path.join(ARCH, "101_动作池_v2.csv"), "tag"),
    ("131 物种池", os.path.join(ARCH, "131_species_pool_v2.csv"), "物种"),
    ("133 品种层", os.path.join(ARCH, "133_品种层_v2.csv"), "品种"),
    ("139 基础词池", os.path.join(ARCH, "139_base_tags.csv"), "词"),
]

# 性别槽移到体型前（不再紧跟物种，避免性别词与物种特征打架）。
# （2026-12-25）：机位与视角合并为单槽（角度词与主朝向互斥二选一），
# 机位在表情/视线之后、景别前；最终每条只有 1 个机位词 + 至多 1 个景别词。
SLOT_ORDER = ["数量", "物种", "特征", "发/眼", "性别", "年龄", "体型",
              "服装", "器官", "POV", "动作", "表情", "视线", "机位", "景别",
              "状态", "气液"]

QUALITY = "masterpiece,best quality,highres,very aesthetic"
# BREAK 是 A1111 分段符，ComfyUI 不认。GUI 可关；关时装配阶段就不发。
BREAK_ENABLED = True

# ver0.60 r7：两项输出开关（默认与旧版一致）——
# WEIGHTS_ENABLED=False：光位/限时不带权重语法，变成 "shaded,x" 与 "a,b"（逗号后不留空格）。
# PREPEND_QUALITY=True：[质量][画师][画风] 三块按原顺序前置到主体槽（solo/duo）之前；
# 尾部块（光位/限时/场景/光/前景）继续留在末尾（BREAK 之后）。
WEIGHTS_ENABLED = True
PREPEND_QUALITY = False

STYLE_PAIRS = {
    "2D": ("flat colors", "anime coloring"),
    "厚涂": ("impasto", "painterly"),
    "3D": ("3d (artwork)", "3d animation"),
    "写实": ("realistic", "photorealism"),
}

LIGHT_POSITION_TAG = "backlighting"
LIGHT_POSITION = "(shaded, backlighting:0.55)"

DEMO_SPEC = """\
# 演示：女版咖啡店
数量: solo
物种: anthro, female, squirrel
特征: white fur, amber eyes
体型: chubby
服装: sweater, jeans
动作: holding, smiling
机位: from side
景别: cowboy shot
视线: looking at viewer
画风: 厚涂
光位: on
限时: dappled sunlight
场景: cafe, table, window
光: daylight
前景: depth of field
"""


@functools.lru_cache(maxsize=1)
def load_pools():
    """tag -> 出处。死标签仍登记（状态=死标签），组装时只提示不阻断。"""
    idx = {}
    for name, path, keycol in POOLS:
        if not os.path.exists(path):
            continue
        with io.open(path, encoding="utf-8-sig", newline="") as f:
            for ln, r in enumerate(csv.DictReader(f), start=2):
                tag = (r.get(keycol) or "").strip().lower()
                if not tag:
                    continue
                idx.setdefault(tag, {
                    "pool": name,
                    "row": ln,
                    "path": os.path.basename(path),
                    "槽": r.get("槽", ""),
                    "一级": r.get("一级", ""),
                    "二级": r.get("二级", ""),
                    "次数": r.get("语料次数") or r.get("docs") or "",
                    "词库": r.get("词库", ""),
                    "正名": (r.get("正名") or "").strip().lower(),
                    "状态": (r.get("状态") or "").strip(),
                })
    return idx


CORPUS_DIR = dhz_paths.CORPUS_DIR


@functools.lru_cache(maxsize=1)
def load_corpus_index():
    """tag -> 出现条数（14 位作者净语料）；池子查不到时兜底，保证每个词都有出处。"""
    import glob
    from collections import Counter
    cnt = Counter()
    for f in glob.glob(os.path.join(CORPUS_DIR, "*.json")):
        d = json.load(io.open(f, encoding="utf-8"))
        rows = d if isinstance(d, list) else d.get("images", [])
        for r in rows:
            p = r.get("prompt")
            if not p:
                continue
            seen = set()
            for seg in p.split("BREAK"):
                for raw in seg.split(","):
                    t = raw.strip().lower()
                    for _ in range(4):
                        t2 = t.strip().strip("([").strip(")]").strip()
                        if t2 == t:
                            break
                        t = t2
                    t = t.rsplit(":", 1)[0].strip() if t.rsplit(":", 1)[-1].replace(".", "").isdigit() else t
                    if t:
                        seen.add(t)
            for t in seen:
                cnt[t] += 1
    return cnt


def parse_spec(text):
    spec = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        for sep in (":", "："):
            if sep in line:
                k, v = line.split(sep, 1)
                break
        else:
            continue
        tags = [t.strip().lower() for t in v.replace("，", ",").split(",") if t.strip()]
        spec[k.strip()] = tags
    return spec


def assemble(spec, idx):
    seg1 = []
    used = []
    for slot in SLOT_ORDER:
        for t in spec.get(slot, []):
            seg1.append(t)
            used.append((slot, t))

    blocks = [QUALITY]
    _ar = spec.get("画师") or []
    if _ar:
        blocks.append(_ar[0])
        used.append(("画师", _ar[0]))

    style = spec.get("画风", [])
    if style:
        key = style[0]
        if key in STYLE_PAIRS:
            pair = STYLE_PAIRS[key]
            blocks.append(",".join(pair))
            used.append(("画风", pair[0]))
            used.append(("画风", pair[1]))
        else:
            blocks.append(",".join(style))
            for t in style:
                used.append(("画风", t))

    # 光位、限时/媒介与场景、光、前景同属尾部紧凑块：
    # 不再按 seg2 下标分组，画师在不在都不会改变分组。
    rest = []
    lp = spec.get("光位", ["on"])[0]
    if lp not in ("off", "关", "关闭", "0", "no"):
        tag = LIGHT_POSITION_TAG if lp in ("on", "开") else lp
        if WEIGHTS_ENABLED:
            rest.append("(shaded, %s:0.55)" % tag)
            used.append(("光位", "shaded + %s:0.55" % tag))
        else:
            rest.append("shaded,%s" % tag)
            used.append(("光位", "shaded + %s" % tag))

    deco = spec.get("限时", [])
    if deco:
        if WEIGHTS_ENABLED:
            rest.append("[" + ", ".join(deco) + ",::0.35]")
        else:
            rest.append(",".join(deco))
        for t in deco:
            used.append(("限时", t))
    for slot in ("场景", "光", "前景"):
        for t in spec.get(slot, []):
            rest.append(t)
            used.append((slot, t))
    rest_block = ",".join(rest) if rest else ""
    if PREPEND_QUALITY:
        # ver0.60 r7：画质/画师/画风三块前置到主体之前；尾部块留在 BREAK 之后。
        seq = [b for b in blocks if b]
        body = ",".join(seg1) if seg1 else ""
        if body:
            seq.append(body)
        if BREAK_ENABLED:
            seq.append("BREAK")
        if rest_block:
            seq.append(rest_block)
        prompt = ",\n".join(seq) + ","
    else:
        if rest_block:
            blocks.append(rest_block)
        tail = ",\n".join([b for b in blocks if b])
        head = (",".join(seg1) + ",\n") if seg1 else ""
        sep = "BREAK,\n" if BREAK_ENABLED else ""
        prompt = head + sep + tail + ","
    return prompt, used


def provenance(used, idx, corpus):
    rows = []
    for slot, tag in used:
        hit = idx.get(tag)
        if hit:
            rows.append((slot, tag, hit["pool"], hit["row"], hit["次数"],
                         hit["词库"], hit["状态"]))
        elif tag in corpus:
            rows.append((slot, tag, "corpus", 0, str(corpus[tag]), "未归类", "corpus"))
        else:
            rows.append((slot, tag, "池外", 0, "-", "-", "池外"))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    if a.demo:
        spec_text = DEMO_SPEC
    elif a.spec:
        spec_text = io.open(a.spec, encoding="utf-8").read()
    else:
        print(__doc__)
        return 1

    idx = load_pools()
    corpus = load_corpus_index()
    spec = parse_spec(spec_text)
    prompt, used = assemble(spec, idx)
    prov = provenance(used, idx, corpus)
    checks = CP.check(prompt, break_required=BREAK_ENABLED)

    if a.json:
        print(json.dumps({
            "prompt": prompt,
            "provenance": [dict(slot=s, tag=t, pool=p, row=r, hits=h, lex=l, state=st)
                           for s, t, p, r, h, l, st in prov],
            "checks": [dict(level=l, rule=r, msg=m) for l, r, m in checks],
        }, ensure_ascii=False, indent=2))
        return 0

    print("=== 组装结果 ===")
    print(prompt)
    print("\n=== 出处 ===")
    inpool = sum(1 for r in prov if r[2] != "池外")
    bad = [r for r in prov if r[6] == "死标签"]
    for slot, tag, pool, row, hits, lex, st in prov:
        loc = f"{pool}:{row}" if row else pool
        print(f"  {slot:6s} {tag:28s} {loc:22s} 次数={hits:>5s} {lex:12s} {st}")
    print(f"\n  {len(prov)} 个词，池内 {inpool}、池外 {len(prov)-inpool}"
          + (f"，死标签 {len(bad)}" if bad else ""))
    for slot, tag, pool, row, hits, lex, st in bad:
        print(f"  [WARN] {slot} 用了死标签「{tag}」（{pool}:{row}，posts=0），建议换掉")

    print("\n=== 自检 ===")
    order = {"ERROR": 0, "WARN": 1, "OK": 2}
    for level, rule, msg in sorted(checks, key=lambda x: order[x[0]]):
        print(f"  [{level:5s}] {rule}  {msg}")
    errs = sum(1 for l, _, _ in checks if l == "ERROR")
    print(f"\n  ERROR {errs}")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
