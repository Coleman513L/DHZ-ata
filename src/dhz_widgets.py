# -*- coding: utf-8 -*-
"""ver0.61 批 6：自绘圆角控件（按钮 / 勾选框 / 单选圈）与跨平台字体解析。

Tk 原生 Button/Checkbutton 在 Windows 下是直角系统控件，很难做出「圆润外框 + 柔边」。
这里用 Canvas 画圆角多边形：
- 外圈叠 3 层由浅到深的描边，靠「边框色 ↔ 背景色」插值模拟虚化（Canvas 无 alpha）；
- 中框一条 1.6px 圆角实线，内填主题色；
- 文字用 tkfont 量宽高，按钮随文字自适应，拉伸（grid sticky=ew）时重绘居中。

字体：优先各平台自带的中英全覆盖字体（雅黑 UI / 苹方 / Noto CJK），
避免 ▢ 方块字；等宽字体同理。`init_fonts(root)` 只在 App 构造时调一次。
"""
import tkinter as tk
import tkinter.font as tkfont

_PREF_UI = ("Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Hiragino Sans GB",
            "Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC", "WenQuanYi Micro Hei",
            "Segoe UI", "DejaVu Sans")
_PREF_MONO = ("Cascadia Mono", "Consolas", "Menlo", "DejaVu Sans Mono",
              "Liberation Mono", "Courier New")

FONT_UI = "Microsoft YaHei"
FONT_MONO = "Consolas"


def init_fonts(root=None):
    """按系统已安装字体选 UI/等宽字体；返回 (ui_family, mono_family)。"""
    global FONT_UI, FONT_MONO
    try:
        fams = set(tkfont.families(root))
    except Exception:
        fams = set()

    def _default(name, fallback):
        try:
            return tkfont.nametofont(name).actual("family") or fallback
        except Exception:
            return fallback

    FONT_UI = next((f for f in _PREF_UI if f in fams), _default("TkDefaultFont", "TkDefaultFont"))
    FONT_MONO = next((f for f in _PREF_MONO if f in fams), _default("TkFixedFont", "Courier"))
    # ver0.61 批 8：把所有 Tk 具名默认字体也指到所选字体族。
    # Windows Tk 自带字形回退，只要族对，中文/日文/韩文/阿拉伯文/天城文等 UTF-8
    # 输入与显示就不会乱码或出方块；simpledialog 等未显式设字体的控件也一并覆盖。
    for _name, _fam in (("TkDefaultFont", FONT_UI), ("TkTextFont", FONT_UI),
                        ("TkMenuFont", FONT_UI), ("TkHeadingFont", FONT_UI),
                        ("TkCaptionFont", FONT_UI), ("TkSmallCaptionFont", FONT_UI),
                        ("TkIconFont", FONT_UI), ("TkTooltipFont", FONT_UI),
                        ("TkFixedFont", FONT_MONO)):
        try:
            tkfont.nametofont(_name).configure(family=_fam)
        except Exception:
            pass
    return FONT_UI, FONT_MONO


def _parse_hex(c):
    c = str(c or "").strip()
    if c.startswith("#"):
        h = c[1:]
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        if len(h) == 6:
            try:
                return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            except Exception:
                pass
    return None


def blend(c1, c2, t):
    """把 c1 向 c2 混合 t（0..1）；不是 #rrggbb 的颜色原样返回 c1。"""
    try:
        t = max(0.0, min(1.0, float(t)))
    except Exception:
        t = 0.5
    p1, p2 = _parse_hex(c1), _parse_hex(c2)
    if p1 is None or p2 is None:
        return c1
    r = int(round(p1[0] + (p2[0] - p1[0]) * t))
    g = int(round(p1[1] + (p2[1] - p1[1]) * t))
    b = int(round(p1[2] + (p2[2] - p1[2]) * t))
    return "#%02x%02x%02x" % (r, g, b)


def round_points(x0, y0, x1, y1, radius):
    """Canvas smooth 多边形用的圆角矩形控制点。"""
    r = max(1.0, min(float(radius), (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    return [x0 + r, y0, x0 + r, y0, x1 - r, y0, x1 - r, y0, x1, y0, x1, y0 + r,
            x1, y0 + r, x1, y1 - r, x1, y1 - r, x1, y1, x1 - r, y1, x1 - r, y1,
            x0 + r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y1 - r, x0, y0 + r,
            x0, y0 + r, x0, y0]


def _round_rect(cv, x0, y0, x1, y1, radius, **kw):
    return cv.create_polygon(*round_points(x0, y0, x1, y1, radius),
                             smooth=True, splinesteps=24, **kw)


class _CanvasBase(tk.Canvas):
    """自绘控件公共部分：字体测量/重绘/选项拦截/cget(configure) 兼容。"""

    def _mkfont(self, font):
        try:
            root = self.winfo_toplevel()
        except Exception:
            root = None
        try:
            return tkfont.Font(root=root, font=font)
        except Exception:
            try:
                return tkfont.Font(root=root, font=("TkDefaultFont", 9))
            except Exception:
                return None

    def _on_configure(self, e):
        if e.width > 1 and e.height > 1:
            self._cw, self._ch = max(int(e.width), 1), max(int(e.height), 1)
            self._draw()


class RoundButton(_CanvasBase):
    """圆角按钮：圆润外框 + 柔边（3 层渐淡描边）+ 悬停/按下/禁用状态。"""

    GLOW = 4  # 柔边占用外边距（像素）

    def __init__(self, parent, text="", command=None, *, fill="#1d222a", fg="#e6ebf3",
                 outline="#4f8cff", surround="#161a20", font=None, padx=10, pady=3,
                 radius=11, state="normal", hover_outline=None):
        self._text = str(text)
        self._command = command
        self._fill = fill
        self._fg = fg
        self._outline = outline
        self._surround = surround
        self._font = font or ("TkDefaultFont", 9)
        self._padx = int(padx)
        self._pady = int(pady)
        self._radius = int(radius)
        self._state = state or "normal"
        self._chover_outline = hover_outline
        self._chover = False
        self._pressed = False
        self._cw = self._ch = 1
        super().__init__(parent, bg=surround, highlightthickness=0, bd=0,
                         cursor="arrow" if self._state == "disabled" else "hand2",
                         takefocus=1)
        self._set_size()
        self._draw()
        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Return>", lambda e: self.invoke())
        self.bind("<space>", lambda e: self.invoke())

    def _set_size(self, preserve=False):
        f = self._mkfont(self._font)
        if f is not None:
            tw = f.measure(self._text)
            th = max(f.metrics("linespace"), 10)
        else:
            tw, th = 8 * len(self._text), 16
        m = self.GLOW
        self._reqw = int(tw + 2 * self._padx + 2 * m)
        self._reqh = int(th + 2 * self._pady + 2 * m)
        tk.Canvas.configure(self, width=self._reqw, height=self._reqh)
        if preserve:
            try:
                aw, ah = self.winfo_width(), self.winfo_height()
            except Exception:
                aw = ah = 1
            self._cw = max(self._reqw, aw if aw > 1 else self._reqw)
            self._ch = max(self._reqh, ah if ah > 1 else self._reqh)
        else:
            self._cw, self._ch = self._reqw, self._reqh

    def _draw(self):
        self.delete("all")
        w, h = max(self._cw, 8), max(self._ch, 8)
        m = self.GLOW
        x0, y0, x1, y1 = m, m, w - m, h - m
        if x1 - x0 < 6 or y1 - y0 < 6:
            return
        fill, fg, outline = self._fill, self._fg, self._outline
        if self._state == "disabled":
            fill = blend(fill, self._surround, 0.55)
            fg = blend(fg, self._surround, 0.55)
            outline = blend(outline, self._surround, 0.6)
        elif self._pressed:
            fill = blend(fill, outline, 0.35)
            if self._chover_outline:
                outline = self._chover_outline
        elif self._chover:
            fill = blend(fill, outline, 0.20)
            if self._chover_outline:
                outline = self._chover_outline
        r = self._radius
        # 柔边三环：由外到内逐渐靠近外框色，模拟虚化
        for e, k in ((3, 0.82), (2, 0.60), (1, 0.36)):
            col = blend(outline, self._surround, k)
            _round_rect(self, x0 - e, y0 - e, x1 + e, y1 + e, r + e,
                        fill="", outline=col, width=1.5)
        _round_rect(self, x0, y0, x1, y1, r, fill=fill, outline=outline, width=1.6)
        self.create_text(w / 2.0, h / 2.0, text=self._text, fill=fg, font=self._font)

    def _on_enter(self, _e=None):
        if self._state == "disabled":
            return
        self._chover = True
        self._draw()

    def _on_leave(self, _e=None):
        self._chover = False
        self._pressed = False
        self._draw()

    def _on_press(self, _e=None):
        if self._state == "disabled":
            return
        self._pressed = True
        self._chover = True
        self._draw()

    def _on_release(self, e=None):
        if self._state == "disabled":
            return
        was = self._pressed
        self._pressed = False
        inside = True
        if e is not None:
            try:
                inside = 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height()
            except Exception:
                inside = True
        self._draw()
        if was and inside:
            self.invoke()

    def invoke(self):
        if self._state == "disabled":
            return None
        if callable(self._command):
            return self._command()
        return None

    def configure(self, cnf=None, **kw):
        if cnf is not None and not isinstance(cnf, dict):
            return tk.Canvas.configure(self, cnf)
        data = {}
        if cnf:
            data.update(cnf)
        data.update(kw)
        changed = False
        for k in list(data.keys()):
            if k == "text":
                self._text = str(data.pop(k))
                changed = True
            elif k == "fg":
                self._fg = data.pop(k)
                changed = True
            elif k == "state":
                self._state = data.pop(k) or "normal"
                changed = True
                try:
                    tk.Canvas.configure(self, cursor="arrow" if self._state == "disabled" else "hand2")
                except Exception:
                    pass
            elif k == "command":
                self._command = data.pop(k)
                changed = True
            elif k == "font":
                self._font = data.pop(k)
                changed = True
            elif k == "bg":
                self._fill = data.pop(k)
                changed = True
            elif k == "hover_outline":
                self._chover_outline = data.pop(k)
                changed = True
        if changed:
            self._set_size(preserve=True)
            self._draw()
        if data:
            return tk.Canvas.configure(self, **data)
        return None

    config = configure

    def cget(self, key):
        if key == "text":
            return self._text
        if key == "font":
            return self._font
        if key == "state":
            return self._state
        if key == "fg":
            return self._fg
        if key == "command":
            return self._command
        return tk.Canvas.cget(self, key)


class RoundCheck(_CanvasBase):
    """自绘圆角勾选框（BooleanVar）；点击切换并调用 command。"""

    BOX = 17
    PAD = 3
    GAP = 7

    def __init__(self, parent, text="", variable=None, command=None, *, fg="#e6ebf3",
                 surround="#161a20", outline="#4f8cff", accent="#4f8cff",
                 font=None, state="normal"):
        self._text = str(text)
        self._var = variable if variable is not None else tk.BooleanVar(value=False)
        self._command = command
        self._fg = fg
        self._surround = surround
        self._outline = outline
        self._accent = accent
        self._font = font or ("TkDefaultFont", 9)
        self._state = state or "normal"
        self._chover = False
        self._trace = None
        self._cw = self._ch = 1
        super().__init__(parent, bg=surround, highlightthickness=0, bd=0,
                         cursor="arrow" if self._state == "disabled" else "hand2",
                         takefocus=1)
        self._set_size()
        self._draw()
        self.bind("<Configure>", self._on_configure)
        self.bind("<Button-1>", self._click)
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<Return>", lambda e: self._click(e))
        self.bind("<space>", lambda e: self._click(e))
        try:
            self._trace = self._var.trace_add("write", self._on_var)
        except Exception:
            self._trace = None

    def _set_size(self):
        f = self._mkfont(self._font)
        tw = f.measure(self._text) if f is not None else 8 * len(self._text)
        th = max(f.metrics("linespace"), 10) if f is not None else 16
        self._reqw = int(self.PAD + self.BOX + self.GAP + tw + self.PAD)
        self._reqh = int(max(self.BOX, th) + 2 * self.PAD)
        tk.Canvas.configure(self, width=self._reqw, height=self._reqh)
        self._cw, self._ch = self._reqw, self._reqh

    def _checked(self):
        try:
            return bool(self._var.get())
        except Exception:
            return False

    def _draw(self):
        try:
            self.delete("all")
        except Exception:
            return
        w, h = max(self._cw, 8), max(self._ch, 8)
        s = self.BOX
        bx = self.PAD
        by = (h - s) / 2.0
        checked = self._checked()
        disabled = self._state == "disabled"
        fg = blend(self._fg, self._surround, 0.55) if disabled else self._fg
        accent = blend(self._accent, self._surround, 0.6) if disabled else self._accent
        boxfill = accent if checked else blend(self._surround, fg, 0.08)
        if checked:
            outcol = accent
        elif self._chover and not disabled:
            outcol = accent
        else:
            outcol = blend(self._outline, self._surround, 0.30)
        _round_rect(self, bx, by, bx + s, by + s, 4,
                    fill=boxfill, outline=outcol, width=1.6)
        if checked:
            self.create_line(bx + s * 0.24, by + s * 0.53,
                             bx + s * 0.44, by + s * 0.71,
                             bx + s * 0.77, by + s * 0.31,
                             fill="#ffffff", width=2.2, capstyle="round",
                             joinstyle="round", smooth=False)
        self.create_text(bx + s + self.GAP, h / 2.0, text=self._text, anchor="w",
                         fill=fg, font=self._font)

    def _set_hover(self, val):
        self._chover = bool(val)
        self._draw()

    def _on_var(self, *_a):
        try:
            if self.winfo_exists():
                self._draw()
        except Exception:
            pass

    def _click(self, _e=None):
        if self._state == "disabled":
            return "break"
        try:
            self._var.set(not bool(self._var.get()))
        except Exception:
            return "break"
        if callable(self._command):
            self._command()
        return "break"

    def configure(self, cnf=None, **kw):
        if cnf is not None and not isinstance(cnf, dict):
            return tk.Canvas.configure(self, cnf)
        data = {}
        if cnf:
            data.update(cnf)
        data.update(kw)
        changed = False
        for k in list(data.keys()):
            if k == "text":
                self._text = str(data.pop(k))
                changed = True
            elif k == "font":
                self._font = data.pop(k)
                changed = True
            elif k == "state":
                self._state = data.pop(k) or "normal"
                changed = True
                try:
                    tk.Canvas.configure(self, cursor="arrow" if self._state == "disabled" else "hand2")
                except Exception:
                    pass
            elif k == "fg":
                self._fg = data.pop(k)
                changed = True
            elif k == "command":
                self._command = data.pop(k)
                changed = True
        if changed:
            self._set_size()
            self._draw()
        if data:
            return tk.Canvas.configure(self, **data)
        return None

    config = configure

    def cget(self, key):
        if key == "text":
            return self._text
        if key == "font":
            return self._font
        if key == "state":
            return self._state
        if key == "fg":
            return self._fg
        if key == "command":
            return self._command
        return tk.Canvas.cget(self, key)


class RoundRadio(_CanvasBase):
    """自绘单选圈（variable + value）；样式与 RoundCheck 统一。"""

    BOX = 17
    PAD = 3
    GAP = 7

    def __init__(self, parent, text="", variable=None, value=None, command=None, *,
                 fg="#e6ebf3", surround="#161a20", outline="#4f8cff", accent="#4f8cff",
                 font=None, state="normal"):
        self._text = str(text)
        self._var = variable if variable is not None else tk.StringVar(value="")
        self._value = value
        self._command = command
        self._fg = fg
        self._surround = surround
        self._outline = outline
        self._accent = accent
        self._font = font or ("TkDefaultFont", 9)
        self._state = state or "normal"
        self._chover = False
        self._trace = None
        self._cw = self._ch = 1
        super().__init__(parent, bg=surround, highlightthickness=0, bd=0,
                         cursor="arrow" if self._state == "disabled" else "hand2",
                         takefocus=1)
        self._set_size()
        self._draw()
        self.bind("<Configure>", self._on_configure)
        self.bind("<Button-1>", self._click)
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<Return>", lambda e: self._click(e))
        self.bind("<space>", lambda e: self._click(e))
        try:
            self._trace = self._var.trace_add("write", self._on_var)
        except Exception:
            self._trace = None

    def _set_size(self):
        f = self._mkfont(self._font)
        tw = f.measure(self._text) if f is not None else 8 * len(self._text)
        th = max(f.metrics("linespace"), 10) if f is not None else 16
        self._reqw = int(self.PAD + self.BOX + self.GAP + tw + self.PAD)
        self._reqh = int(max(self.BOX, th) + 2 * self.PAD)
        tk.Canvas.configure(self, width=self._reqw, height=self._reqh)
        self._cw, self._ch = self._reqw, self._reqh

    def _selected(self):
        try:
            return bool(self._var.get() == self._value)
        except Exception:
            return False

    def _draw(self):
        try:
            self.delete("all")
        except Exception:
            return
        w, h = max(self._cw, 8), max(self._ch, 8)
        s = self.BOX
        bx = self.PAD
        by = (h - s) / 2.0
        sel = self._selected()
        disabled = self._state == "disabled"
        fg = blend(self._fg, self._surround, 0.55) if disabled else self._fg
        accent = blend(self._accent, self._surround, 0.6) if disabled else self._accent
        ring = accent if (sel or (self._chover and not disabled)) else blend(self._outline, self._surround, 0.30)
        fill = blend(self._surround, fg, 0.05)
        self.create_oval(bx + 0.8, by + 0.8, bx + s - 0.8, by + s - 0.8,
                         fill=fill, outline=ring, width=1.7)
        if sel:
            d = s * 0.46
            cx, cy = bx + s / 2.0, by + s / 2.0
            self.create_oval(cx - d / 2, cy - d / 2, cx + d / 2, cy + d / 2,
                             fill=accent, outline="")
        self.create_text(bx + s + self.GAP, h / 2.0, text=self._text, anchor="w",
                         fill=fg, font=self._font)

    def _set_hover(self, val):
        self._chover = bool(val)
        self._draw()

    def _on_var(self, *_a):
        try:
            if self.winfo_exists():
                self._draw()
        except Exception:
            pass

    def _click(self, _e=None):
        if self._state == "disabled":
            return "break"
        try:
            self._var.set(self._value)
        except Exception:
            pass
        if callable(self._command):
            self._command()
        return "break"

    def configure(self, cnf=None, **kw):
        if cnf is not None and not isinstance(cnf, dict):
            return tk.Canvas.configure(self, cnf)
        data = {}
        if cnf:
            data.update(cnf)
        data.update(kw)
        changed = False
        for k in list(data.keys()):
            if k == "text":
                self._text = str(data.pop(k))
                changed = True
            elif k == "font":
                self._font = data.pop(k)
                changed = True
            elif k == "state":
                self._state = data.pop(k) or "normal"
                changed = True
                try:
                    tk.Canvas.configure(self, cursor="arrow" if self._state == "disabled" else "hand2")
                except Exception:
                    pass
            elif k == "fg":
                self._fg = data.pop(k)
                changed = True
            elif k == "command":
                self._command = data.pop(k)
                changed = True
        if changed:
            self._set_size()
            self._draw()
        if data:
            return tk.Canvas.configure(self, **data)
        return None

    config = configure

    def cget(self, key):
        if key == "text":
            return self._text
        if key == "font":
            return self._font
        if key == "state":
            return self._state
        if key == "fg":
            return self._fg
        if key == "command":
            return self._command
        return tk.Canvas.cget(self, key)
