# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821
# 【V3.5 计时与缓存依据】COM 调用计数、分类耗时、零件文件是否可复用的判断
# 只统计离线机这一侧；AI 规划和跨机网络往返要在上网机那边看，这里标为“未测”。
ENGINE_CACHE_VERSION = "3.7.0"      # 几何配方或内核代码有不兼容变化时改这个，旧缓存自动失效


def engine_tag() -> str:
    """缓存键里的引擎标记。螺纹画法会改变零件几何，所以也算在内。"""
    return ENGINE_CACHE_VERSION if CFG.thread_style == "auto" else f"{ENGINE_CACHE_VERSION}/{CFG.thread_style}"
PERF = {"com": 0, "failed": 0, "cat": {}, "stack": []}
_raw_call = call


def call(obj, name, *args):  # noqa: F811
    """覆盖 09_sw_api 里的同名函数：行为不变，只多计数。所有文件共用一个命名空间，所以全部调用都会经过这里。"""
    PERF["com"] += 1
    try:
        return _raw_call(obj, name, *args)
    except Exception:
        PERF["failed"] += 1
        raise


def timed(cat: str):
    """给函数加分类计时。嵌套时只把自己的净时间记到本类，避免重复累计。"""
    def deco(fn):
        def wrapper(*a, **k):
            t0, c0 = time.time(), PERF["com"]
            PERF["stack"].append([0.0, 0])
            try:
                return fn(*a, **k)
            finally:
                dt, dc = time.time() - t0, PERF["com"] - c0
                inner = PERF["stack"].pop()
                r = PERF["cat"].setdefault(cat, {"s": 0.0, "calls": 0, "com": 0})
                r["s"] += dt - inner[0]
                r["com"] += dc - inner[1]
                r["calls"] += 1
                if PERF["stack"]:
                    PERF["stack"][-1][0] += dt
                    PERF["stack"][-1][1] += dc
        wrapper.__name__, wrapper.__doc__ = fn.__name__, fn.__doc__
        return wrapper
    return deco


def perf_mark() -> dict:
    return {"t": time.time(), "com": PERF["com"], "failed": PERF["failed"], "cat": {k: dict(v) for k, v in PERF["cat"].items()}}


def perf_since(m: dict) -> dict:
    cat = {}
    for k, v in PERF["cat"].items():
        o = m["cat"].get(k, {"s": 0, "calls": 0, "com": 0})
        d = {"s": round(v["s"] - o["s"], 2), "calls": v["calls"] - o["calls"], "com": v["com"] - o["com"]}
        if d["calls"]:
            cat[k] = d
    return {"total_s": round(time.time() - m["t"], 2), "com_calls": PERF["com"] - m["com"], "com_failed": PERF["failed"] - m["failed"], "by_category": cat}


for _n, _c in (("_save_as", "保存导出"), ("rebuild", "重建"), ("open_doc", "打开文件")):
    setattr(SwSessionV3, _n, timed(_c)(getattr(SwSessionV3, _n)))


# ---------------- 缓存判断 ----------------
def sidecar(path) -> Path:
    return Path(path).with_suffix(".json")


def sw_major() -> str | None:
    """SolidWorks 主版本号（2024 = 32）。没连上时返回 None。"""
    app = SESSION.app
    if app is None:
        return None
    v = try_call(app, "RevisionNumber")
    return str(v).split(".")[0] if v else None


def part_cache_state(path, ops_h: str) -> tuple[bool, str]:
    """零件文件能不能直接复用：文件在、伴随记录在、配方指纹一致、引擎版本一致、当时验证通过、文件之后没被改过。"""
    path = Path(path)
    if not path.is_file():
        return False, "没有文件"
    s = _jread(sidecar(path))
    if not s:
        return False, "没有验证记录"
    if s.get("hash") != ops_h:
        return False, "配方变了"
    if s.get("engine") != engine_tag():
        return False, "引擎版本变了"
    if not (s.get("validation") or {}).get("ok"):
        return False, "上次验证没通过"
    if s.get("sha") != file_sha(path):
        return False, "文件在验证之后被改过"
    now = sw_major()
    if now and s.get("sw") and s["sw"] != now:
        return False, f"SolidWorks 版本不同（{s['sw']} → {now}）"
    return True, "命中"


def write_sidecar(path, ops_h: str, validation, **kw) -> None:
    _jwrite(sidecar(path), {"hash": ops_h, "engine": engine_tag(), "sw": sw_major(), "sha": file_sha(path),
                            "created": time.strftime("%Y-%m-%d %H:%M:%S"), "validation": validation, **kw})


def sidecars_clean(paths) -> list:
    """当前指纹仍然一致的零件；保存装配体之后用 sidecars_refresh 更新（SolidWorks 可能顺带重写零件文件）。"""
    return [p for p in paths if (_jread(sidecar(p)) or {}).get("sha") == file_sha(p)]


def sidecars_refresh(paths) -> None:
    for p in paths:
        s = _jread(sidecar(p))
        if s and s.get("sha") != file_sha(p):
            _jwrite(sidecar(p), dict(s, sha=file_sha(p)))
