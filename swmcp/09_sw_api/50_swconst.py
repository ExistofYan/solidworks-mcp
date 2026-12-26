# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【SolidWorks 接口底层（COM 调用、特征树、选择器、坐标变换）】从本机 SolidWorks 常量库读取枚举值
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# Builder: executes ops step by step
# --------------------------------------------------------------------------
class SwConst:
    """SolidWorks enum values read from the installed 'SOLIDWORKS Constant type library' (late binding has none).
    Unknown names return the given default (None → the caller skips that optional setting and reports it)."""
    _map: dict | None = None

    @classmethod
    def get(cls, name: str, default=None):
        if cls._map is None:
            cls._map = cls._load()
        return cls._map.get(name, default)

    @staticmethod
    def _load() -> dict:
        out: dict = {}
        try:
            import pythoncom  # type: ignore
            import winreg  # type: ignore
        except Exception:
            return out
        cands = []
        try:
            root = winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "TypeLib")
            i = 0
            while True:
                try:
                    guid = winreg.EnumKey(root, i)
                except OSError:
                    break
                i += 1
                try:
                    k = winreg.OpenKey(root, guid)
                except OSError:
                    continue
                j = 0
                while True:
                    try:
                        ver = winreg.EnumKey(k, j)
                    except OSError:
                        break
                    j += 1
                    try:
                        desc = winreg.QueryValue(k, ver) or ""
                    except OSError:
                        continue
                    d = desc.lower()
                    if "solidworks" in d and "constant" in d:
                        try:
                            maj, mnr = (int(x, 16) for x in ver.split(".")[:2])
                        except ValueError:
                            continue
                        cands.append(((maj, mnr), guid, desc))
        except Exception as e:  # noqa: BLE001
            log.debug("枚举类型库失败：%s", e)
        for (maj, mnr), guid, desc in sorted(cands, reverse=True):
            try:
                tl = pythoncom.LoadRegTypeLib(guid, maj, mnr, 0)
                for idx in range(tl.GetTypeInfoCount()):
                    ti = tl.GetTypeInfo(idx)
                    ta = ti.GetTypeAttr()
                    kind = getattr(ta, "typekind", None)
                    nvars = getattr(ta, "cVars", None)
                    if kind is None:
                        kind, nvars = ta[5], ta[7]
                    if kind != pythoncom.TKIND_ENUM:
                        continue
                    for v in range(nvars):
                        vd = ti.GetVarDesc(v)
                        memid = getattr(vd, "memid", None)
                        value = getattr(vd, "value", None)
                        if memid is None:
                            memid, value = vd[0], vd[1]
                        out.setdefault(ti.GetNames(memid)[0], value)
                log.info("已读取 %s：%d 个常量", desc, len(out))
                break
            except Exception as e:  # noqa: BLE001
                log.debug("读取 %s 失败：%s", desc, e)
        return out
