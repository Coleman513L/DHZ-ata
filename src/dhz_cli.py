# -*- coding: utf-8 -*-
"""dhz_cli.py —— 组装器的命令行入口（exe 前置）：不联网、不碰 WebUI。

用法：
    python dhz_cli.py --count 20 --seed 1
    python dhz_cli.py --count 50 --seed 1000 --nsfw --out prompts.jsonl
    python dhz_cli.py --count 10 --mode duo --nsfw
    python dhz_cli.py --selftest
"""
import argparse
import io
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assemble_random as A
import assemble_caption as CAP


def _utf8_console():
    """Windows 控制台默认 cp932/cp936，中文会糊；切到 UTF-8 输出。"""
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
    except Exception:
        pass
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _p(s):
    """控制台编码不一定是 UTF-8（Windows cp932/cp936）；打印失败就降级替换，不崩。
    打包成 windowed exe 时 sys.stdout 是 None——写根目录 cli.log，不静默吞掉。"""
    if sys.stdout is None:
        try:
            import dhz_paths
            with io.open(os.path.join(dhz_paths.ROOT, "cli.log"), "a", encoding="utf-8") as f:
                f.write(s + "\n")
        except Exception:
            pass
        return
    try:
        print(s)
    except UnicodeEncodeError:
        enc = sys.stdout.encoding or "utf-8"
        print(s.encode(enc, "replace").decode(enc, "replace"))


def _emit(d, nsfw, caption=False):
    rec = {
        "seed": d.get("seed"),
        "mode": d.get("mode", "solo"),
        "nsfw": nsfw,
        "prompt": d["prompt"],
        "spec": d.get("spec", {}),
        "warnings": d.get("warnings") or [],
    }
    if caption:
        try:
            rec["caption"] = CAP.render_caption(d.get("spec") or {}, nsfw=nsfw)
        except Exception:
            rec["caption"] = ""
    return rec


def main(argv=None):
    _utf8_console()
    ap = argparse.ArgumentParser(description="DHZ 组装器（本地离线）")
    ap.add_argument("--count", type=int, default=10, help="生成条数")
    ap.add_argument("--seed", type=int, default=1, help="起始 seed；-1 = 随机起步（会打印实际值）")
    ap.add_argument("--mode", choices=("solo", "duo"), default="solo")
    ap.add_argument("--nsfw", action="store_true", help="NSFW 分支")
    ap.add_argument("--out", default="", help="输出 JSONL 路径（默认打印到 stdout）")
    ap.add_argument("--caption", action="store_true", help="ver0.60：附加 caption 字段（衔接器渲染，80–200 词英文段落）")
    ap.add_argument("--no-weights", action="store_true", help="ver0.60 r7：去掉光位/限时的括号权重语法")
    ap.add_argument("--prepend", action="store_true", help="ver0.60 r7：把质量/画师/画风三块前置到主体之前")
    ap.add_argument("--selftest", action="store_true", help="自检：跑 3 条并打印警告")
    a = ap.parse_args(argv)
    A.set_weights(not a.no_weights)
    A.set_prepend(a.prepend)

    # windowed exe 没有 stdout：默认落到当前目录的 jsonl，避免静默丢结果
    if not a.out and sys.stdout is None:
        a.out = os.path.join(os.getcwd(), "dhz_prompts.jsonl")

    if a.selftest:
        bad = 0
        for s in (1, 2, 3):
            d = (A.design_duo(s, verbose=False, nsfw=False) if a.mode == "duo"
                 else A.design(s, verbose=False, nsfw=False))
            w = d.get("warnings") or []
            bad += len(w)
            _p("seed %d  %s  warnings=%d" % (s, d.get("mode", "solo"), len(w)))
        _p("selftest: %s" % ("OK" if not bad else "%d 条警告" % bad))
        return 0 if not bad else 1

    rows = []
    if a.seed == -1:
        a.seed = random.randint(0, 99999999)
        _p("起始 seed: %d" % a.seed)
    for s in range(a.seed, a.seed + a.count):
        d = (A.design_duo(s, verbose=False, nsfw=a.nsfw) if a.mode == "duo"
             else A.design(s, verbose=False, nsfw=a.nsfw))
        rows.append(_emit(d, a.nsfw, caption=a.caption))

    if a.out:
        out = os.path.abspath(a.out)
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        with io.open(out, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        _p("写入 %s（%d 条）" % (out, len(rows)))
    else:
        for r in rows:
            _p(json.dumps(r, ensure_ascii=False))

    warn = sum(len(r["warnings"]) for r in rows)
    if warn:
        _p("警告 %d 条（看 warnings 字段）" % warn)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
