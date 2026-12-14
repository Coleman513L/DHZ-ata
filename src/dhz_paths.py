# -*- coding: utf-8 -*-
"""路径单一出口：默认按本文件位置推导项目根，可用环境变量覆盖（exe 前置）。

冻结成 exe 后（PyInstaller one-folder），ROOT = exe 所在目录，数据放在 exe 旁边。
"""
import os
import sys

_ENV_ROOT = os.environ.get("DHZ_ROOT", "").strip()


def _root():
    if _ENV_ROOT:
        return os.path.abspath(_ENV_ROOT)
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    here = os.path.dirname(os.path.abspath(__file__))   # <root>/学习/tools
    return os.path.dirname(os.path.dirname(here))


ROOT = _root()
ARCH = os.path.join(ROOT, "data")
TOOLS = os.path.join(ROOT, "学习", "tools")
DATA = os.path.join(ROOT, "学习", "data")
CORPUS_DIR = os.environ.get("DHZ_CORPUS", "").strip() or os.path.join(
    ROOT, "corpus", "clean", "net", "unique")
LEX_DB = os.environ.get("DHZ_LEX", "").strip() or os.path.join(
    ROOT, "corpus", "lexicon", "e621.sqlite")
WIKI = os.path.join(DATA, "wiki_known.txt")
