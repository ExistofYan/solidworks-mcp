# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【SolidWorks 接口底层（COM 调用、特征树、选择器、坐标变换）】COM 调用辅助
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# COM call helpers
# --------------------------------------------------------------------------
# [V3.7 提速] 每次跨进程访问 SolidWorks 都有固定开销。pywin32 的默认写法每调用一次方法，要先查一次方法编号、
# 临时编译一段代码、再取一次返回对象的类型信息，一次调用实际往返 4~6 次。这里改成：
#   1. 方法编号查过就记住；边、面、特征这类同一种对象共用一份编号；
#   2. 返回的对象先不取类型信息，真的读写属性时才取（那时的行为和 pywin32 原来完全一样）。
# 参数、返回值和调用方式都没变。
_IDS_BY_KIND: dict[str, dict] = {}
_KIND_OF_RESULT = {"GetEdges": "edge", "GetFaces": "face", "GetCurve": "curve", "GetSurface": "surface", "GetBodies2": "body",
                   "FirstFeature": "feature", "GetNextFeature": "feature", "FeatureByName": "feature",
                   "FeatureByPositionReverse": "feature", "GetLastFeatureAdded": "feature", "CreateMassProperty": "mass"}
_E_MEMBER_NOT_FOUND = -2147352573

if HAVE_COM:
    class FastDispatch(dynamic.CDispatch):
        """和 dynamic.CDispatch 一样用，只是类型信息推迟到第一次读写属性时才取。"""

        def __init__(self, ole, ids=None):
            self.__dict__.update(_oleobj_=ole, _username_="<sw>", _mapCachedItems_={}, _builtMethods_={}, _enum_=None,
                                 _unicode_to_string_=None, _ids_={} if ids is None else ids)

        def _load_type_(self):
            info = lazy = None
            try:
                info = self._oleobj_.GetTypeInfo()
                if info is not None:
                    try:
                        lazy = info, info.GetTypeComp()
                    except pythoncom.com_error:
                        pass
            except pythoncom.com_error:
                info = None
            self.__dict__["_lazydata_"] = lazy
            self.__dict__["_olerepr_"] = dynamic.MakeOleRepr(self._oleobj_, info, lazy)

        def __getattr__(self, attr):
            if attr in ("_olerepr_", "_lazydata_"):
                self._load_type_()
                return self.__dict__[attr]
            return dynamic.CDispatch.__getattr__(self, attr)

        def _wrap_dispatch_(self, ob, userName=None, returnCLSID=None):
            return FastDispatch(ob)

    _PyIDispatch = pythoncom.TypeIIDs[pythoncom.IID_IDispatch]
    _PyIUnknown = pythoncom.TypeIIDs[pythoncom.IID_IUnknown]


def _wrap_result(ob, ids=None):
    if ob is None:
        return None
    if isinstance(ob, tuple):
        return tuple(_wrap_result(x, ids) for x in ob)
    if isinstance(ob, _PyIDispatch):
        return FastDispatch(ob, ids)
    if isinstance(ob, _PyIUnknown):
        try:
            return FastDispatch(ob.QueryInterface(pythoncom.IID_IDispatch), ids)
        except pythoncom.com_error:
            return ob
    return ob


def fast_obj(obj):
    """把连接时拿到的顶层对象换成快速版本；不是 COM 对象就原样返回。"""
    return FastDispatch(obj._oleobj_) if HAVE_COM and hasattr(obj, "_oleobj_") and not isinstance(obj, FastDispatch) else obj


def _invoke(obj, name, flags, args):
    ole = obj._oleobj_
    ids = obj.__dict__.get("_ids_")
    if ids is None:
        ids = obj.__dict__["_ids_"] = {}
    did = ids.get(name)
    known = did is not None
    if not known:
        did = ids[name] = ole.GetIDsOfNames(0, name)
    try:
        r = ole.Invoke(did, 0, flags, 1, *args)
    except pythoncom.com_error as e:
        if not known or e.hresult != _E_MEMBER_NOT_FOUND:
            raise
        did = ids[name] = ole.GetIDsOfNames(0, name)     # 记住的编号不对（不应发生）：重查一次再调
        r = ole.Invoke(did, 0, flags, 1, *args)
    kind = _KIND_OF_RESULT.get(name)
    return _wrap_result(r, None if kind is None else _IDS_BY_KIND.setdefault(kind, {}))


def call(obj, name, *args):
    """Force a method call. pywin32 late binding sometimes treats no-arg methods
    (FirstFeature, GetTitle...) as properties, so always invoke the name as a method."""
    if obj is None:
        raise SwError(f"对象为空，无法调用 {name}", "COM_ERROR")
    if HAVE_COM and hasattr(obj, "_oleobj_"):
        return _invoke(obj, name, pythoncom.DISPATCH_METHOD, args)
    return getattr(obj, name)(*args)


def prop(obj, name):
    """读属性的快速写法（大量边、面、特征逐个读时用）；失败就退回普通读法。"""
    if HAVE_COM and hasattr(obj, "_oleobj_"):
        try:
            return _invoke(obj, name, pythoncom.DISPATCH_PROPERTYGET, ())
        except pythoncom.com_error:
            pass
    return getattr(obj, name)


def try_call(obj, name, *args, default=None):
    try:
        return call(obj, name, *args)
    except Exception:
        return default


def nothing():
    return VARIANT(pythoncom.VT_DISPATCH, None) if HAVE_COM else None


def empty():
    return pythoncom.Empty if HAVE_COM else None


def arr_r8(vals):
    vals = [float(v) for v in vals]
    return VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, vals) if HAVE_COM else vals


def arr_disp(objs):
    objs = list(objs)
    return VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_DISPATCH, objs) if HAVE_COM else objs


def arr_bstr(texts):
    texts = [str(t) for t in texts]
    return VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_BSTR, texts) if HAVE_COM else texts


def byref_int():
    return VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0) if HAVE_COM else None


def floats(v):
    return [float(x) for x in v] if v is not None else None


def fname(f) -> str:
    try:
        return str(prop(f, "Name"))
    except Exception:
        return "?"
