#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import ast
import sys
import typing
from typing import TYPE_CHECKING, Any, List, Optional

from ..i18n import t
from ..textwidth import out_width
from ._vendor import _QRCODE_SRC

if TYPE_CHECKING:  # 仅用于类型注解，避免循环导入
    from ..app import Application

# --------------------------------------------------------------------------
# Python 3.8 兼容：内嵌源码的新式泛型降级
# --------------------------------------------------------------------------
#
# 内嵌的 python-qrcode 用了 PEP 585（``list[...]``）与 PEP 604（``X | Y``）
# 的写法。这两样在 Python 3.8 上都无法求值 ——
# ``from __future__ import annotations`` 只保护**注解**，模块级的类型别名
# 赋值仍然会在导入时真的算一遍，于是 3.8 上 ``import ncm_player`` 即
# TypeError（``unsupported operand type(s) for |: 'type' and 'NoneType'``）。
#
# ``qrcode/_vendor.py`` 必须逐字节保留（见 AGENTS.md §13 第 5 条），
# 所以降级只发生在内存里：exec 之前改写即将编译的那份源码字符串，
# 文件本身一个字节都不动。

#: PEP 585 的内置泛型 → typing 里的等价名字
_PEP585_ALIASES = {
    "list": "List",
    "dict": "Dict",
    "tuple": "Tuple",
    "set": "Set",
    "frozenset": "FrozenSet",
    "type": "Type",
}

#: 内置类型名（小写）—— 判定 ``X | Y`` 是不是「类型之间的 |」要用
_BUILTIN_TYPE_NAMES = frozenset((
    "bool", "int", "float", "complex", "str", "bytes", "bytearray",
    "object", "type", "list", "dict", "tuple", "set", "frozenset",
))

#: 降级后的源码可能用到这些 typing 名字，exec 前要注入模块命名空间
_TYPING_NAMESPACE = (
    "List", "Dict", "Tuple", "Set", "FrozenSet", "Type",
    "Optional", "Union",
)


def _is_none_literal(node: ast.AST) -> bool:
    """是不是字面量 ``None``。"""
    return isinstance(node, ast.Constant) and node.value is None


def _is_type_expr(node: ast.AST) -> bool:
    """粗判一个表达式是不是「类型」—— 用来区分类型联合与整数位运算。"""
    if isinstance(node, ast.Name):
        return node.id in _BUILTIN_TYPE_NAMES or node.id[:1].isupper()
    if isinstance(node, ast.Attribute):
        return True
    if isinstance(node, ast.Subscript):
        return True
    return _is_none_literal(node)


def _subscript_slice(node: ast.Subscript) -> ast.expr:
    """取下标表达式。

    Python 3.8 的 ``Subscript.slice`` 是 ``ast.Index`` 包装，3.9+ 是裸表达式；
    3.9 起 ``ast.Index`` 已废弃、3.12 起被移除，所以按类名判断而不是引用它。
    """
    sl = node.slice
    if sl.__class__.__name__ == "Index":
        return sl.value            # type: ignore[attr-defined]
    return sl


def _uses_new_typing(node: ast.AST) -> bool:
    """表达式里有没有「运行时求值会炸」的新式泛型写法。"""
    for sub in ast.walk(node):
        if isinstance(sub, ast.Subscript):
            base = sub.value
            if isinstance(base, ast.Name) and base.id in _PEP585_ALIASES:
                return True
        # PEP 604 的类型联合；整数位运算（``a << 3 | b``）不算
        elif (isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.BitOr)
                and (_is_type_expr(sub.left) or _is_type_expr(sub.right))):
            return True
    return False


def _uses_zip_strict(node: ast.AST) -> bool:
    """有没有 ``zip(..., strict=...)`` —— ``strict`` 是 Python 3.10 才有的参数。"""
    for sub in ast.walk(node):
        if not isinstance(sub, ast.Call):
            continue
        func = sub.func
        if not (isinstance(func, ast.Name) and func.id == "zip"):
            continue
        for kw in sub.keywords:
            if kw.arg == "strict":
                return True
    return False


def _covers(outer: List[Any], inner: ast.expr) -> bool:
    """已记录的编辑区间 ``outer`` 是否覆盖了 ``inner``。"""
    lineno, col, end_lineno, end_col = outer[0], outer[1], outer[2], outer[3]
    if inner.lineno is None or inner.end_lineno is None:
        return False
    if inner.lineno < lineno or inner.end_lineno > end_lineno:
        return False
    if inner.lineno == lineno and inner.col_offset < col:
        return False
    return not (inner.end_lineno == end_lineno
                and inner.end_col_offset > end_col)


def _py38_expr(node: ast.expr, src: str) -> str:
    """把表达式改写成 Python 3.8 可求值的等价源码片段。"""
    if isinstance(node, ast.Subscript):
        base = node.value
        if isinstance(base, ast.Name) and base.id in _PEP585_ALIASES:
            inner = _py38_expr(_subscript_slice(node), src)
            return "%s[%s]" % (_PEP585_ALIASES[base.id], inner)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        left = _py38_expr(node.left, src)
        right = _py38_expr(node.right, src)
        if _is_none_literal(node.right):
            return "Optional[%s]" % left
        if _is_none_literal(node.left):
            return "Optional[%s]" % right
        return "Union[%s, %s]" % (left, right)
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Name) and func.id == "zip":
            # 去掉 strict= 关键字：3.8/3.9 的 zip 不认它。
            # 上游用它只是想在长度不等时抛错，去掉后行为退化为
            # 「按最短序列截断」—— 对二维码渲染没有任何影响。
            pieces = [_py38_expr(a, src) for a in node.args]
            pieces += [_py38_expr(k.value, src) for k in node.keywords
                       if k.arg != "strict"]
            return "zip(%s)" % ", ".join(pieces)
        # 其它调用：参数里可能藏着要改写的东西（如推导式里的 zip）
        pieces = [_py38_expr(a, src) for a in node.args]
        pieces += ["%s=%s" % (k.arg, _py38_expr(k.value, src))
                   if k.arg else "**" + _py38_expr(k.value, src)
                   for k in node.keywords]
        return "%s(%s)" % (_py38_expr(func, src), ", ".join(pieces))
    if isinstance(node, ast.ListComp):
        # 推导式：逐个子句递归，for 子句里的 zip(..., strict=) 也要改
        parts = [_py38_expr(node.elt, src)]
        for gen in node.generators:
            parts.append("for %s in %s" % (
                _py38_expr(gen.target, src),
                _py38_expr(gen.iter, src)))
            for cond in gen.ifs:
                parts.append("if %s" % _py38_expr(cond, src))
        return "[%s]" % " ".join(parts)
    if isinstance(node, (ast.Name, ast.Attribute, ast.Constant)):
        return ast.get_source_segment(src, node) or ""
    return ast.get_source_segment(src, node) or ""


def _py38_patch_source(src: str) -> str:
    """把内嵌源码里「运行时求值的新式写法」改写成 3.8 兼容形式。

    扫描**所有**表达式位置（不只赋值右侧）：``zip(..., strict=)`` 这种
    出现在推导式 ``for`` 子句里的写法，只看赋值是抓不到的。

    纯注解（``x: list[int]``）在 ``from __future__ import annotations``
    下不会被求值，保持原样 —— 改了反而会让上游 diff 变大。
    """
    tree = ast.parse(src)
    edits: List[Any] = []
    for node in ast.walk(tree):
        candidates: List[ast.expr] = []
        if isinstance(node, ast.Assign):
            candidates.append(node.value)
        elif isinstance(node, ast.AnnAssign):
            if node.value is not None:
                candidates.append(node.value)
        elif isinstance(node, ast.arguments):
            candidates.extend(node.defaults)
            candidates.extend([d for d in node.kw_defaults if d is not None])
        elif isinstance(node, ast.Call):
            candidates.append(node)
        for value in candidates:
            if not (_uses_new_typing(value) or _uses_zip_strict(value)):
                continue
            # 外层表达式已经包含内层时，只保留外层那一条 ——
            # 否则两处区间重叠，替换会互相踩。
            if any(_covers(e, value) for e in edits):
                continue
            edits.append((
                value.lineno, value.col_offset,
                value.end_lineno, value.end_col_offset,
                _py38_expr(value, src),
            ))
    if not edits:
        return src

    # ast 的行列偏移是 UTF-8 字节偏移，所以整篇按字节定位再替换，
    # 这样跨行表达式也能处理。
    raw = src.encode("utf-8")
    lines = src.splitlines(keepends=True)
    # 行首字节偏移表
    starts: List[int] = []
    pos = 0
    for line in lines:
        starts.append(pos)
        pos += len(line.encode("utf-8"))

    def _offset(lineno: int, col: int) -> int:
        return starts[lineno - 1] + col

    # 倒序替换，避免前面的改动影响后面的偏移
    for lineno, col, end_lineno, end_col, text in sorted(
            edits, key=lambda e: (-e[0], -e[1])):
        start = _offset(lineno, col)
        end = _offset(end_lineno, end_col)
        raw = raw[:start] + text.encode("utf-8") + raw[end:]
        # 偏移表随字节长度变化而失效，逐个替换后重新计算
        lines = raw.decode("utf-8").splitlines(keepends=True)
        starts = []
        p = 0
        for line in lines:
            starts.append(p)
            p += len(line.encode("utf-8"))
    return raw.decode("utf-8")


# --------------------------------------------------------------------------
# 二维码渲染（内嵌 python-qrcode）
# --------------------------------------------------------------------------

def _qrcode_install() -> Any:
    """惰性装载内嵌的 python-qrcode（或环境里已安装的同名库）。"""
    import types as _types

    existing = sys.modules.get("qrcode")
    if existing is not None and hasattr(existing, "QRCode"):
        return existing                      # 环境自带 python-qrcode

    pkg = _types.ModuleType("qrcode")
    pkg.__path__ = []                        # type: ignore[attr-defined]
    pkg.__package__ = "qrcode"
    pkg._ncm_embedded = True                 # type: ignore[attr-defined]
    sys.modules["qrcode"] = pkg

    def _load(name: str) -> Any:
        mod = _types.ModuleType(f"qrcode.{name}")
        mod.__package__ = "qrcode"
        sys.modules[mod.__name__] = mod
        src = _QRCODE_SRC[name]
        if sys.version_info < (3, 10):
            # 3.8/3.9 上没法求值 PEP 585 / PEP 604 —— 内存里降级后再编译
            src = _py38_patch_source(src)
            for alias in _TYPING_NAMESPACE:
                mod.__dict__.setdefault(alias, getattr(typing, alias))
        exec(compile(src, f"<qrcode.{name}>", "exec"), mod.__dict__)
        setattr(pkg, name, mod)
        return mod

    # image 子包：仅满足 main.py 的类型引用，不做真实图像渲染
    img_pkg = _types.ModuleType("qrcode.image")
    img_pkg.__path__ = []                    # type: ignore[attr-defined]
    sys.modules["qrcode.image"] = img_pkg
    pkg.image = img_pkg                      # type: ignore[attr-defined]
    for sub in ("base", "pure"):
        sub_mod = _types.ModuleType(f"qrcode.image.{sub}")
        sub_mod.__package__ = "qrcode.image"
        sys.modules[sub_mod.__name__] = sub_mod
        setattr(img_pkg, sub, sub_mod)

        class _Stub:                         # noqa: N801
            def __init__(self, *a: Any, **kw: Any) -> None:
                raise RuntimeError(t('内嵌二维码库不需要图像渲染'))

        setattr(sub_mod, "BaseImage" if sub == "base" else "PyPNGImage", _Stub)

    _load("constants")
    _load("exceptions")
    _load("LUT")
    _load("base")
    _load("util")
    main_mod = _load("main")
    pkg.QRCode = main_mod.QRCode             # type: ignore[attr-defined]
    return pkg


def qr_matrix(data: str, ec_level: str = "M") -> List[List[bool]]:
    """生成 QR 矩阵（含 quiet zone），True 表示深色模块。"""
    pkg = _qrcode_install()
    ec_map = {
        "L": pkg.constants.ERROR_CORRECT_L,
        "M": pkg.constants.ERROR_CORRECT_M,
        "Q": pkg.constants.ERROR_CORRECT_Q,
        "H": pkg.constants.ERROR_CORRECT_H,
    }
    qr = pkg.QRCode(error_correction=ec_map.get(ec_level, ec_map["M"]),
                    box_size=1, border=2)
    qr.add_data(data)
    qr.make(fit=True)
    matrix = qr.get_matrix()
    return [[bool(c) for c in row] for row in matrix]


def qr_terminal_lines(url: str, app: Application) -> Optional[List[str]]:
    """
    把二维码渲染成终端行（半块字符 + 黑白底色，两行模块合一字符）。
    终端太窄时返回 None，由调用方退化为打印链接。
    """
    theme = app.theme
    # 主题只在这里取一次：``enabled`` 与 ``spec`` 必须看到**同一份**主题，
    # 否则会出现「先按有颜色画、回头再把颜色剥掉」的自相矛盾
    # （打包版漏带主题文件时，主题会回退成单色，就会踩到这个坑）。
    spec = theme.spec
    if not theme.enabled:
        # 二维码靠黑白底色区分深浅，无彩色时打印出来无法识别 → 交给调用方输出链接
        return None
    if spec.mono or spec.is_light:
        # 单色主题没有黑白底色；浅色终端上「白块」会看不见 → 同样退回打印链接
        return None
    width = out_width(app)
    matrix: Optional[List[List[bool]]] = None
    # L 级纠错体积最小（更易放进屏幕），放不下再逐级加冗余
    for level in ("L", "M", "Q", "H"):
        try:
            cand = qr_matrix(url, level)
        except Exception:
            continue
        if len(cand[0]) <= max(18, width - 2):
            matrix = cand
            break
    if matrix is None:
        return None
    rows, cols = len(matrix), len(matrix[0])
    lines: List[str] = []
    for y in range(0, rows, 2):
        chars: List[str] = []
        for x in range(cols):
            top = matrix[y][x]
            bot = matrix[y + 1][x] if y + 1 < rows else top
            # fg 控制上半块颜色，bg 控制下半块颜色（30 黑 / 37 白）
            if top and bot:
                seq = "30;40"
            elif not top and not bot:
                seq = "37;47"
            elif top and not bot:
                seq = "30;47"      # 上黑下白
            else:
                seq = "37;40"      # 上白下黑（bg 40=黑，30 是前景色不可用作背景）
            chars.append(f"\x1b[{seq}m▀")
        lines.append("".join(chars) + "\x1b[0m")
    return lines
