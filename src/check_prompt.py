"""check_prompt.py —— 自检入口（规则实体在 150_规则表_rules.json，见 rules_loader）。

用法：
    python check_prompt.py "prompt 文本"
    python check_prompt.py --file some.txt
    python check_prompt.py --file styles.csv --row "clean prompt 06"

输出：每条规则一行 [OK]/[WARN]/[ERROR] + 说明；有 ERROR 时退出码 1。
"""
import argparse
import io
import sys

import rules_loader as RL

RULES = RL.RULES
P = RL.P

# 兼容旧引用：词表从规则表取
STYLE_PAIRS = [tuple((n, tuple(p))) for n, p in P["style_pairs"]]
STYLE_TIER = set(P["style_tier"])
QUALITY_IGNORE = set(P["quality_ignore"])
DECOR = set(P["decor"])
LIGHT_SRC = set(P["light_src"])
SCENE = RL.scene_set()
COMPOSE = set(P["compose"])
ORGAN_NOUN = set(P["organ_noun"])
ORGAN_STATE = set(P["organ_state"])
AGE = set(P["age_words"])
GENDER = set(P["gender_words"])

check = RL.check
norm_tokens = RL.norm_tokens
find_bracket_groups = RL.find_bracket_groups
lexicon_state = RL.lexicon_state


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt", nargs="?", default="")
    ap.add_argument("--file")
    ap.add_argument("--row", help="styles.csv 里的 name（配 --file）")
    a = ap.parse_args()

    text = a.prompt
    if a.file:
        if a.file.lower().endswith(".csv") and a.row:
            import csv
            for r in csv.DictReader(io.open(a.file, encoding="utf-8-sig", newline="")):
                if r.get("name", "").strip() == a.row.strip():
                    text = r.get("prompt", "")
                    break
            if not text:
                print(f"[ERROR] 找不到 name={a.row}")
                return 1
        else:
            text = io.open(a.file, encoding="utf-8").read()
    if not text.strip():
        print("用法: python check_prompt.py \"prompt\" | --file foo.txt | --file styles.csv --row \"clean prompt 06\"")
        return 1

    res = check(text)
    order = {"ERROR": 0, "WARN": 1, "OK": 2}
    for level, rule, msg in sorted(res, key=lambda x: order[x[0]]):
        print(f"[{level:5s}] {rule}  {msg}")
    errs = sum(1 for l, _, _ in res if l == "ERROR")
    warns = sum(1 for l, _, _ in res if l == "WARN")
    print(f"\n合计 ERROR {errs} / WARN {warns}")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
