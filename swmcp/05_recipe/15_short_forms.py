# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【配方（Recipe）校验】配方的短写法：草图直接写在拉伸、切除、旋转那一步里；一组相同的圆只写圆心（V3.11）
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
#
# AI 写配方的时间和字数成正比，所以让它少写：
#   {"op":"extrude","id":"板","entities":[…],"depth":10}      不写 sketch，就在这一步里画。on 默认 Top
#   {"op":"cut","id":"孔","entities":[…],"end":"through_all"}   on 默认实体顶面
# 展开后和原来分两步写完全一样；自动生成的草图叫“<id>的草图”。
INLINE_OPS = ("extrude", "cut", "revolve", "rib", "base_flange", "sketched_bend")
_INLINE_KEYS = ("on", "origin", "entities", "edits", "relations", "dims", "fully_define", "auto_relations")
_INLINE_SUFFIX = "的草图"
_SOLID_OPS = {"extrude", "revolve", "loft", "sweep", "base_flange", "balls", "crossed_rollers", "template"}


def is_inline(op) -> bool:
    return isinstance(op, dict) and op.get("op") in INLINE_OPS and "entities" in op


def split_inline(op: dict, where: str, has_solid: bool) -> tuple:
    """带 entities 的拉伸、切除、旋转 → (草图, 原来的步骤)。"""
    if "sketch" in op:
        raise ValueError("sketch 和 entities 只能写一个：引用已有草图写 sketch，直接画写 entities")
    on = op.get("on")
    if on is None:
        on = {"face": "top"} if op["op"] == "cut" else "Front" if op["op"] == "revolve" else "Top"
    elif isinstance(on, str) and has_solid and on in ("top", "bottom", "front", "back", "left", "right"):
        on = {"face": on}                                    # 小写是实体的面，大写开头是基准面
    sk = {"op": "sketch", "id": str(op.get("id") or where) + _INLINE_SUFFIX, "on": on}
    sk.update({k: op[k] for k in _INLINE_KEYS if k in op and k != "on"})
    for k in ("allow_edge", "allow_overlap"):
        if k in op:
            sk[k] = op[k]
    return sk, {**{k: v for k, v in op.items() if k not in _INLINE_KEYS}, "sketch": sk["id"]}


def spread_circles(op: dict) -> None:
    """{"type":"circle","centers":[[..],[..]],"diameter":6} → 多个圆。"""
    out = []
    for k, e in enumerate(op.get("entities") or []):
        if isinstance(e, dict) and e.get("type") == "circle" and "centers" in e:
            cs = e["centers"]
            if not isinstance(cs, list) or not cs or "center" in e:
                raise ValueError(f"entities[{k}]: circle.centers 应为圆心数组 [[a,b],…]，并且不和 center 同时写")
            rest = {a: b for a, b in e.items() if a not in ("centers", "id")}
            out += [{**rest, "center": c, **({"id": f"{e['id']}{i + 1}"} if e.get("id") else {})} for i, c in enumerate(cs)]
        else:
            out.append(e)
    if op.get("entities"):
        op["entities"] = out


def inline_owner(sketch_id) -> str | None:
    """自动生成的草图名 → 写着这个草图的那一步（步骤 id，或 ops[n]）。"""
    s = str(sketch_id or "")
    return s[:-len(_INLINE_SUFFIX)] if s.endswith(_INLINE_SUFFIX) and len(s) > len(_INLINE_SUFFIX) else None
