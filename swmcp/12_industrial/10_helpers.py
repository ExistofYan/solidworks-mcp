# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【工业场景（改已有零件、属性、装配、BOM、工程图、减速机、批量）】工业场景通用函数
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# V3: industrial scenarios (edit existing files / assemblies / drawings / BOM / batch)
# --------------------------------------------------------------------------
def byref_str():
    return VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BSTR, "") if HAVE_COM else None


def byref_bool():
    return VARIANT(pythoncom.VT_BYREF | pythoncom.VT_BOOL, False) if HAVE_COM else None


def prop_get(obj, name, *args):
    """Read a parameterized COM property (e.g. EquationMgr.Equation(i))."""
    if HAVE_COM and hasattr(obj, "_oleobj_"):
        dispid = obj._oleobj_.GetIDsOfNames(name)
        return obj._oleobj_.Invoke(dispid, 0, pythoncom.DISPATCH_PROPERTYGET | pythoncom.DISPATCH_METHOD, True, *args)
    attr = getattr(obj, name)
    return attr(*args) if callable(attr) else attr


def iter_all_features(model):
    """Top-level features plus their sub-features (absorbed sketches etc.), deduped by name."""
    seen = set()
    for f in iter_features(model):
        if fname(f) not in seen:
            seen.add(fname(f))
            yield f
        sub = try_call(f, "GetFirstSubFeature")
        guard = 0
        while sub is not None and guard < 2000:
            if fname(sub) not in seen:
                seen.add(fname(sub))
                yield sub
            sub = try_call(sub, "GetNextSubFeature")
            guard += 1


def dim_record(dd, owner: str) -> dict | None:
    dim = try_call(dd, "GetDimension2", 0) or try_call(dd, "GetDimension")
    if dim is None:
        return None
    t = None
    try:
        t = dd.Type2
    except Exception:
        t = try_call(dd, "GetType")
    kind = DIM_KIND.get(t if isinstance(t, int) else -1, "linear")
    try:
        sv = float(dim.SystemValue)
        full = str(dim.FullName)
    except Exception:
        return None
    k = DEG if kind == "angle" else MM
    return {"name": full, "owner": owner, "kind": kind, "value": round(sv / k, 6),
            "unit": "deg" if kind == "angle" else "mm", "_dim": dim, "_dd": dd}


def dim_public(r: dict) -> dict:
    return {k: v for k, v in r.items() if not k.startswith("_")}


def model_dims(model) -> list[dict]:
    out = []
    for f in iter_all_features(model):
        d = try_call(f, "GetFirstDisplayDimension")
        guard = 0
        while d is not None and guard < 1000:
            guard += 1
            r = dim_record(d, fname(f))
            if r:
                out.append(r)
            d = try_call(f, "GetNextDisplayDimension", d)
    return out


def drawing_dims(drw) -> list[dict]:
    out = []
    v = try_call(drw, "GetFirstView")
    guard = 0
    while v is not None and guard < 500:
        guard += 1
        vname = fname(v)
        dd = try_call(v, "GetFirstDisplayDimension5")
        g2 = 0
        while dd is not None and g2 < 5000:
            g2 += 1
            r = dim_record(dd, vname)
            if r:
                out.append(r)
            dd = try_call(dd, "GetNext5")
        v = try_call(v, "GetNextView")
    return out


def filter_dims(dims, value=None, kind=None, feature=None, name_contains=None, tol=0.01):
    sel = list(dims)
    if value is not None:
        sel = [d for d in sel if abs(d["value"] - float(value)) <= tol]
    if kind:
        kk = {"直径": "diameter", "半径": "radius", "角度": "angle", "线性": "linear", "长度": "linear"}.get(kind, kind)
        sel = [d for d in sel if d["kind"] == kk]
    if feature:
        sel = [d for d in sel if str(feature).lower() in d["owner"].lower()]
    if name_contains:
        sel = [d for d in sel if str(name_contains).lower() in d["name"].lower()]
    return sel


FILE_KINDS = {"part": ".sldprt", "零件": ".sldprt", "assembly": ".sldasm", "装配体": ".sldasm", "drawing": ".slddrw", "工程图": ".slddrw"}
FILTER_KEYS = ("contains", "exclude", "after", "before", "min_kb", "max_kb", "sort", "desc", "limit")
FILE_SCAN_LIMIT = 20000


def parse_when(text, end: bool = False) -> float:
    """"2026-12-01"、"2026-12-01 08:30"、"今天"、"昨天"、"本周"、"本月"、"7天"、"24小时" → 时间戳。end=True 时只写日期表示当天结束。"""
    raw = str(text).strip().lower()
    now = time.localtime()
    day = time.mktime((now.tm_year, now.tm_mon, now.tm_mday, 0, 0, 0, 0, 0, -1))
    m = re.fullmatch(r"(?:最近|近)?\s*(\d+(?:\.\d+)?)\s*(天|日|d|小时|h|周|w)(?:内|以内)?", raw)
    if m:
        return time.time() - float(m[1]) * {"天": 86400, "日": 86400, "d": 86400, "小时": 3600, "h": 3600, "周": 604800, "w": 604800}[m[2]]
    back = {"今天": 0, "today": 0, "昨天": 1, "yesterday": 1, "本周": now.tm_wday, "本月": now.tm_mday - 1}.get(raw)
    if back is not None:
        t = time.mktime((now.tm_year, now.tm_mon, now.tm_mday - back, 0, 0, 0, 0, 0, -1))
        return (t if raw in ("昨天", "yesterday") else day) + 86399 if end else t
    raw = raw.replace("/", "-").replace(".", "-").replace("年", "-").replace("月", "-").replace("日", "").replace("t", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return time.mktime(time.strptime(raw, fmt)) + (86399 if end and fmt == "%Y-%m-%d" else 0)
        except (ValueError, OverflowError):
            continue
    raise SwError(f"看不懂的时间：{text!r}", "INVALID_FILTER", "写 2026-12-01、2026-12-01 08:30、今天、昨天、本周、本月、7天 或 24小时")


def _words(v) -> list[str]:
    return [str(x).strip().lower() for x in (v if isinstance(v, (list, tuple)) else re.split(r"[;；,，]", str(v))) if str(x).strip()] if v not in (None, "") else []


def find_files_py(directory: str | None = None, pattern: str = "*", types=None, recursive: bool = True, limit: int = 2000, filters: dict | None = None):
    """按文件名、类型、时间、大小筛选。返回列表；列表的 matched 属性是符合条件的总数，partial 表示文件太多没有扫完。"""
    root = resolve_folder(directory) if directory and _shortcut(re.split(r"[\\/]", str(directory))[0]) else Path(directory).expanduser() if directory else save_folder()
    if not root.is_dir():
        raise SwError(f"目录不存在：{directory or root}", "FILE_NOT_FOUND", "检查路径；路径是装有 SolidWorks 的那台电脑上的路径")
    f = dict(filters or {})
    bad = [k for k in f if k not in FILTER_KEYS]
    if bad:
        raise SwError(f"filters 里没有这些条件：{bad}", "INVALID_FILTER", f"可用 {', '.join(FILTER_KEYS)}")
    want = {".sldprt", ".sldasm", ".slddrw"}
    if types:
        types = [types] if isinstance(types, str) else types
        want = None if any(str(t).lower() in ("all", "全部") for t in types) else {FILE_KINDS.get(str(t).lower(), t if str(t).startswith(".") else "." + str(t)).lower() for t in types}
        if want and want & {".step", ".stp"}:
            want |= {".step", ".stp"}
        if want and want & {".igs", ".iges"}:
            want |= {".igs", ".iges"}
    pats = [p.strip().lower() for p in str(pattern or "*").split(";") if p.strip()]
    yes, no = _words(f.get("contains")), _words(f.get("exclude"))
    try:
        t0 = parse_when(f["after"]) if f.get("after") not in (None, "") else None
        t1 = parse_when(f["before"], end=True) if f.get("before") not in (None, "") else None
        lo, hi = (float(f[k]) if f.get(k) not in (None, "") else None for k in ("min_kb", "max_kb"))
        limit = max(1, min(int(f.get("limit") or limit), 2000))
    except (TypeError, ValueError) as e:
        raise SwError(f"筛选条件的数字写错了：{e}", "INVALID_FILTER", "min_kb、max_kb、limit 写数字") from e
    order = {"name": "name", "名称": "name", "time": "time", "modified": "time", "时间": "time", "size": "size", "大小": "size"}.get(str(f.get("sort") or "").lower())
    if f.get("sort") and not order:
        raise SwError(f"不能按 {f['sort']!r} 排序", "INVALID_FILTER", "sort 可用 name / time / size")
    hits, partial = [], False
    for p in root.rglob("*") if recursive else root.glob("*"):
        if p.name.startswith("~$") or want is not None and p.suffix.lower() not in want:
            continue
        n, stem = p.name.lower(), p.stem.lower()             # contains 只看名称，不看扩展名
        if not any(fnmatch.fnmatch(n, pt) for pt in pats) or yes and not all(w in stem for w in yes) or any(w in stem for w in no):
            continue
        try:
            if not p.is_file():
                continue
            st = p.stat()
        except OSError:                                      # 扫描时被删掉或没有权限
            continue
        kb = st.st_size / 1024
        if t0 is not None and st.st_mtime < t0 or t1 is not None and st.st_mtime >= t1 + 1 or lo is not None and kb < lo or hi is not None and kb > hi:
            continue
        if len(hits) >= FILE_SCAN_LIMIT:
            partial = True
            break
        hits.append((p, st))
    if order:
        key = {"name": lambda x: x[0].name.lower(), "time": lambda x: x[1].st_mtime, "size": lambda x: x[1].st_size}[order]
        hits.sort(key=key, reverse=bool(f["desc"]) if f.get("desc") is not None else order != "name")
    out = FileList({"path": str(p), "name": p.name, "type": DOC_KINDS.get(DOC_EXT.get(p.suffix.lower()), "中间格式" if p.suffix.lower() in KNOWN_SUFFIXES - {".json"} else "其他"),
                    "size_kb": round(st.st_size / 1024, 1),
                    "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))} for p, st in hits[:limit])
    out.matched, out.partial, out.root = len(hits), partial, str(root)
    return out


class FileList(list):
    matched, partial, root = 0, False, ""
