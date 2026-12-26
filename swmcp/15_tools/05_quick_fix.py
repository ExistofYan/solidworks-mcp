# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【MCP 工具】省时间的几件事：只发改动、返回精简、AI 用时和 SolidWorks 用时分开记（V3.10）
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
LAST_BUILD: dict = {"recipe": None, "failed_doc": None}      # 上一次 build_part 的原始配方（没展开），给 patch 用
CALL_CLOCK: dict = {"end": None, "gap": None, "gaps": 0.0, "busy": 0.0, "n": 0}
RECENT: dict = {}                                            # [V3.11] 最近几个零件的配方，按零件名存，一次提交多个零件时用
PARTS_LEFT: dict = {"parts": [], "opts": {}}                 # [V3.11] 一次提交的零件里还没建的
PARTS_BUDGET = 45.0                                          # 一次调用最多建这么久就先返回，免得客户端等超时
GAP_LIMIT = 600.0                                            # 两次调用隔得更久，多半是人离开了，不算 AI 用时


# ---------------- 只发改动 ----------------
def patch_recipe(rec: dict) -> dict:
    """{"patch":{"ops[3]":{…},"h1":{…},"ops[5]":null}}：在上一份配方上改。键是第几步（从 0 数）或这一步的 id。
    值带 op 就整步替换；不带 op 只改写到的那几个字段；null 删除；数组替换成多步。同层还可以改 name、material 等顶层内容。"""
    old = LAST_BUILD["recipe"]
    if rec.get("part") is not None:                          # [V3.11] 指明改哪个零件
        old = RECENT.get(str(rec["part"]))
        if not old:
            raise SwError(f"没有零件 {rec['part']!r} 的配方", "NO_LAST_RECIPE", f"最近建过的零件：{list(RECENT)}")
    if not old:
        raise SwError("没有上一份配方可以改", "NO_LAST_RECIPE", "服务重启过，或还没有建过零件。用 get_part_recipe 取回配方，或发完整配方")
    ch = rec["patch"]
    if not isinstance(ch, dict) or not ch:
        raise RecipeError(['patch 应为对象，如 {"ops[3]":{"depth":8}}，键是第几步或步骤 id'])
    new, bad, at = copy.deepcopy(old), [], {}
    ops = new.get("ops") or []
    for k in ch:
        k0, k = k, inline_owner(k) or k                      # [V3.11] 草图写在拉伸、切除那一步里时，改的就是那一步
        m = re.fullmatch(r"(?:ops)?\[?(\d+)\]?", str(k).strip())
        hit = [int(m.group(1))] if m else [i for i, o in enumerate(ops) if isinstance(o, dict) and o.get("id") == k]
        if len(hit) != 1 or hit[0] >= len(ops):
            bad.append(f"patch 的 {k0!r} 找不到对应的步骤，共 {len(ops)} 步，id 有 {[o.get('id') for o in ops if isinstance(o, dict) and o.get('id')][:40]}")
        elif hit[0] in at:
            bad.append(f"patch 里 {k!r} 和 {at[hit[0]]!r} 是同一步")
        else:
            at[hit[0]] = k0
    if bad:
        raise RecipeError(bad)
    out = []
    for i, o in enumerate(ops):
        if i not in at:
            out.append(o)
            continue
        v = ch[at[i]]
        if v is None:
            continue
        if isinstance(v, list):
            out.extend(v)
        elif isinstance(v, dict) and "op" not in v:
            out.append({**{a: b for a, b in o.items() if v.get(a, 0) is not None}, **{a: b for a, b in v.items() if b is not None}})
        else:
            out.append(v)
    new["ops"] = out
    new.update({k: v for k, v in rec.items() if k not in ("patch", "ops", "part", "overwrite")})
    if rec.get("overwrite"):                                 # [V3.11] 改好后覆盖自己刚存的那个文件
        new["ops"] = [{**o, "overwrite": True} if isinstance(o, dict) and o.get("op") == "save" else o for o in new["ops"]]
    return new


def remember_recipe(rec: dict) -> None:
    LAST_BUILD["recipe"] = copy.deepcopy(rec)
    name = str(rec.get("name") or "")
    if name:
        RECENT.pop(name, None)
        RECENT[name] = LAST_BUILD["recipe"]
        while len(RECENT) > 40:
            RECENT.pop(next(iter(RECENT)))


def patch_hint(err: dict, rec=None) -> dict:
    """失败时告诉 AI：只发改的那一步。rec 是出错的那份配方，不写就是最近一份。"""
    rec = rec or LAST_BUILD["recipe"]
    if rec and err.get("code") not in ("SW_CONNECT_FAILED", "TIMEOUT", "NO_LAST_RECIPE"):
        first = str((err.get("problems") or [err.get("step") or ""])[0])
        w = err.get("sketch") or (re.search(r"要改的是草图 (.+?)\)", first) or [None, None])[1] or (re.match(r"ops\[\d+\]", first) or ["ops[第几步]"])[0]
        w = inline_owner(w) or w
        ids = [o.get("id") for o in rec.get("ops") or [] if isinstance(o, dict)]
        if not w.startswith("ops[") and w not in ids:        # 模板里面的草图：要改的是模板那一步
            w = (re.match(r"ops\[\d+\]", str(err.get("step") or first)) or ["ops[第几步]"])[0]
        if isinstance(err.get("logs"), list):
            err["logs"] = err["logs"][-6:]
        who = f"\"part\":\"{rec['name']}\"," if rec.get("name") and len(RECENT) > 1 else ""
        err["hint"] = (str(err.get("hint") or "").rstrip("。") + f"。不用重发整份配方：build_part(recipe={{{who}\"patch\":{{\"{w}\":{{要改的字段}}}}}})，"
                       "键也可以写步骤 id，会按改好的配方重建并关掉这次没建成的零件。").lstrip("。")
    return err


# ---------------- 一次提交多个零件 ----------------
def split_parts(rec: dict) -> list:
    """{"parts":[配方,…]} → 配方列表。没写 save 的自动按零件名保存，后面装配要用文件。"""
    ps = rec["parts"]
    if not isinstance(ps, list) or not ps or not all(isinstance(p, dict) and (p.get("ops") or "patch" in p) for p in ps):
        raise RecipeError(['parts 应为配方数组 [{"name":…,"material":…,"ops":[…]},…]'])
    names = [str(p.get("name") or p.get("part") or "") for p in ps]
    if not all(names) or len(set(names)) != len(names):
        raise RecipeError(["parts 里每个零件都要有 name，并且不能重名"])
    out = []
    for p in ps:
        p = patch_recipe({**({"folder": rec["folder"]} if rec.get("folder") else {}), **p}) if "patch" in p else {**{k: v for k, v in rec.items() if k not in ("parts", "ops", "name")}, **p}
        if not any(isinstance(o, dict) and o.get("op") == "save" for o in p["ops"]):
            p = {**p, "ops": [*p["ops"], {"op": "save", "filename": p["name"], **({"overwrite": True} if p.get("overwrite") else {})}]}
        out.append(p)
    return out


def part_brief(rec: dict, res: dict) -> dict:
    """多个零件一起返回时，每个只留要用的几项。"""
    if not res.get("success"):
        return patch_hint({k: v for k, v in res.items() if k in ("success", "code", "error", "hint", "problems", "step", "sketch", "bad_holes")} | {"name": rec.get("name")}, rec)
    m = res.get("model") or {}
    r = {"name": rec.get("name"), "success": True, "size_mm": m.get("size_mm"), "mass_kg": m.get("mass_kg"),
         "files": [f for s in res.get("saved") or [] for f in (s.get("files") or [])], "seconds": round((res.get("timing_ms") or {}).get("total", 0) / 1000, 1)}
    r.update({k: v for k, v in (("warnings", res.get("warnings")), ("ask_engineer", res.get("ask_engineer")), ("feature_errors", m.get("feature_errors"))) if v})
    return r


# ---------------- 用时 ----------------
def clock_start() -> None:
    """一次要操作 SolidWorks 的调用开始：距上一次结束的时间，就是 AI 思考和写内容（加网络）的时间。"""
    c = CALL_CLOCK
    gap = time.time() - c["end"] if c["end"] else None
    c["gap"] = round(gap, 1) if gap is not None and gap < GAP_LIMIT else None
    c["gaps"] += c["gap"] or 0.0


def clock_stop(name: str, seconds: float) -> None:
    c = CALL_CLOCK
    c["end"] = time.time()
    c["busy"] += seconds
    c["n"] += 1
    log.info("用时 %s：SolidWorks %.1f s，这次调用之前 AI 用了 %s s；累计 SolidWorks %.0f s，AI %.0f s", name, seconds,
             c["gap"] if c["gap"] is not None else "-", c["busy"], c["gaps"])


def time_split() -> dict:
    c = CALL_CLOCK
    t = c["busy"] + c["gaps"]
    return {"solidworks_s": round(c["busy"], 1), "ai_s": round(c["gaps"], 1), "ai_share": f"{100 * c['gaps'] / t:.0f}%" if t else None, "calls": c["n"],
            "note": "ai_s 是两次调用之间的时间：AI 思考、写配方、网络。超过 10 分钟的间隔按人离开处理，不计入"}


# ---------------- 精简返回 ----------------
_INNER_NAME = re.compile(r"_牙\d+|_轴截面|_牙型|装饰螺纹线")


def slim_result(res: dict) -> dict:
    """成功的建模结果去掉重复内容：逐步日志在 logs 文件夹里已经有，特征只留名字，螺纹内部的特征不列。AI 要读的字少了，下一步就快。"""
    if CFG.full_results or not isinstance(res, dict) or not res.get("success") or "timing_ms" not in res:
        return res
    r = {k: v for k, v in res.items() if k not in ("logs", "steps")}
    if isinstance(res.get("steps"), list):
        r["steps_done"] = len(res["steps"])
    m = r.get("model")
    if isinstance(m, dict) and isinstance(m.get("features"), list):
        names = [f["name"] for f in m["features"] if isinstance(f, dict) and not _INNER_NAME.search(f.get("name", ""))]
        r["model"] = {**m, "features": names[:60]}
    t = dict(res["timing_ms"])
    steps = t.pop("steps", None) or []
    if steps:
        t["slowest"] = [f"{s['op']} {s['ms']}" for s in sorted(steps, key=lambda s: -s["ms"])[:3]]
    if CALL_CLOCK["gap"] is not None:
        t["ai_before_this_call"] = int(CALL_CLOCK["gap"] * 1000)
    r["timing_ms"] = t
    return r
