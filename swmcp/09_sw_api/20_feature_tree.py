# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【SolidWorks 接口底层（COM 调用、特征树、选择器、坐标变换）】特征树遍历
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# Feature tree
# --------------------------------------------------------------------------
def iter_features(model):
    f = call(model, "FirstFeature")
    guard = 0
    while f is not None and guard < 100000:
        yield f
        f = call(f, "GetNextFeature")
        guard += 1


def feature_count(model) -> int:
    n = try_call(model.FeatureManager, "GetFeatureCount", False)
    if isinstance(n, int) and not isinstance(n, bool) and n > 0:
        return n
    return sum(1 for _ in iter_features(model))


def last_feature(model):
    f = try_call(model, "FeatureByPositionReverse", 0)      # [V3.7 提速] 直接取最后一个，不从头走一遍特征树
    if f is not None:
        return f
    last = None
    for f in iter_features(model):
        last = f
    return last


def user_features(model) -> list:
    out, started = [], False
    for f in iter_features(model):
        t = call(f, "GetTypeName2")
        if started:
            out.append(f)
        if t == "OriginProfileFeature":
            started = True
    return out


def std_planes(model) -> list:
    planes = []
    for f in iter_features(model):
        if call(f, "GetTypeName2") == "RefPlane":
            planes.append(f)
            if len(planes) == 3:
                return planes
    raise SwError("零件中找不到三个默认基准面", "COM_ERROR", "确认零件模板正常")


def find_feature(model, name: str):
    f = try_call(model, "FeatureByName", name)
    if f is not None:
        return f
    for f in iter_features(model):
        if fname(f) == name:
            return f
    raise SwError(f"找不到特征 {name!r}", "COM_ERROR", "用 get_model_info 查看特征列表")


def rename_feature(f, wanted: str) -> str:
    if wanted:
        try:
            f.Name = wanted
        except Exception:
            pass
    return fname(f)


def sub_features(f) -> list:
    """特征自带的下级特征（吸收的草图等）。"""
    out, s = [], try_call(f, "GetFirstSubFeature")
    while s is not None and len(out) < 2000:
        out.append(s)
        s = try_call(s, "GetNextSubFeature")
    return out


def feature_children(f) -> list[str]:
    """依赖这个特征的其他特征名。"""
    return list(dict.fromkeys(fname(c) for c in (try_call(f, "GetChildren") or ()) if c is not None))


def delete_feature_obj(model, f, absorbed: bool, children: bool = False) -> bool:
    model.ClearSelection2(True)
    if not call(f, "Select2", False, 0):
        return False
    ok = try_call(model.Extension, "DeleteSelection2", (SW_DELETE_ABSORBED if absorbed else 0) | (SW_DELETE_CHILDREN if children else 0))
    if not ok:
        ok = try_call(model, "EditDelete")
    model.ClearSelection2(True)
    return bool(ok) or True


def part_box(model):
    b = try_call(model, "GetPartBox", True)
    return floats(b) if b else None


def mass_props(model) -> dict | None:
    mp = try_call(model.Extension, "CreateMassProperty")
    if mp is None:
        return None
    try:
        r = {"volume": float(mp.Volume), "mass": float(mp.Mass), "area": float(mp.SurfaceArea),
             "com": floats(mp.CenterOfMass), "density": float(getattr(mp, "Density", 0) or 0)}
    except Exception:
        return None
    if r["volume"] > 0 and r["mass"] < MIN_DENSITY * r["volume"] and not getattr(mp, "OverrideMass", False):
        _repair_mass(model, r)
    return r


MIN_DENSITY = 20.0          # kg/m³。比这还轻的不是真实材料，说明 SolidWorks 没把材料密度算进去（质量数值等于体积）


def _repair_mass(model, r: dict) -> None:
    """[V3.14] 质量接口返回的数等于体积时，依次改用另一个接口、材料库里的密度重算；都读不到就如实标出来。"""
    a = floats(try_call(model.Extension, "GetMassProperties2", 1, byref_int(), False)) or []
    if len(a) >= 6 and a[3] > 0 and a[5] >= MIN_DENSITY * a[3]:
        r.update(mass=a[5] / a[3] * r["volume"], density=a[5] / a[3], mass_source="GetMassProperties2")
        return
    den = library_density(model)
    if den:
        r.update(mass=den * r["volume"], density=den, mass_source="材料库密度 × 体积")
        return
    r["mass_invalid"] = "SolidWorks 返回的质量没有乘密度，材料库里也查不到这个材料的密度"


_DENSITY: dict = {}


def library_density(model) -> float | None:
    """按零件的材料名到 .sldmat 材料库里查密度（kg/m³）。"""
    try:
        mid = str(model.MaterialIdName or "")
    except Exception:
        return None
    name = (mid.split("|")[1] if "|" in mid else mid).strip()
    if not name:
        return None
    if name not in _DENSITY:
        _DENSITY[name] = None
        for db in (try_call(SESSION.app, "GetMaterialDatabases") or ()):
            try:
                raw = Path(str(db)).read_bytes()
            except OSError:
                continue
            v = sldmat_density(raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "replace"), name)
            if v:
                _DENSITY[name] = v
                break
    return _DENSITY[name]


def sldmat_density(text: str, name: str) -> float | None:
    for m in re.finditer(r"<material\b[^>]*?\bname\s*=\s*(\"[^\"]*\"|'[^']*')[^>]*>(.*?)</material>", text, re.S):
        got = m.group(1)[1:-1]
        for a, b in (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'"), ("&amp;", "&")):
            got = got.replace(a, b)
        if got.strip() == name:
            d = re.search(r"<DENS\b[^>]*?\bvalue\s*=\s*[\"']([0-9.eE+]+)[\"']", m.group(2))
            return float(d.group(1)) if d and float(d.group(1)) >= MIN_DENSITY else None
    return None


def volume(model) -> float:
    mp = try_call(model.Extension, "CreateMassProperty")
    try:
        return float(prop(mp, "Volume")) if mp is not None else 0.0     # [V3.7 提速] 只读体积，不顺带算质量和面积
    except Exception:
        return 0.0


def select_feature(model, name, append=False, mark=0):
    f = find_feature(model, name)
    if not append:
        model.ClearSelection2(True)
    if not call(f, "Select2", append, mark):
        raise SwError(f"无法选中特征 {name}", "COM_ERROR")
    return f
