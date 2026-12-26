# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【工业场景（改已有零件、属性、装配、BOM、工程图、减速机、批量）】BOM 导出
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
class _V3Bom:  # [模块化]
    """BOM 导出"""  # [模块化]

    # ---- E: BOM ----
    def export_bom(self, filename, top: bool, columns, target: Path | None = None):
        asm, ctx, t = self.active_doc((SW_DOC_ASM,))
        cols = list(columns or ["代号", "名称", "规格", "备注"])
        groups: dict[tuple, dict] = {}
        notes: list = []
        for c in (try_call(asm, "GetComponents", bool(top)) or ()):
            sup = try_call(c, "GetSuppression2")
            if sup == 0:
                continue
            path = try_call(c, "GetPathName") or ""
            cfg = str(getattr(c, "ReferencedConfiguration", "") or "")
            key = (path.lower(), cfg)
            if key in groups:
                groups[key]["数量"] += 1
                continue
            md = try_call(c, "GetModelDoc2")
            props, mat, mass = {}, "", None
            if md is not None:
                try:
                    props = self.props_get(md)
                    props.update({k: v for k, v in self.props_get(md, cfg).items() if v})
                except Exception:
                    props = {}
                try:
                    mid = str(md.MaterialIdName or "")
                    mat = mid.split("|")[1] if "|" in mid else mid
                except Exception:
                    mat = ""
                mass, why = component_mass(c, md, cfg)
                if why:
                    notes.append(f"{Path(path).stem}：{why}")
                elif not mat and try_call(md, "GetType") == SW_DOC_PART:
                    notes.append(f"{Path(path).stem}：没有设材料，单重按 SolidWorks 默认密度算，不准")
            else:
                notes.append(f"{Path(path).stem}：轻化或没有打开，读不到重量")
            row = {"文件名": Path(path).name, "配置": cfg, "数量": 1, "材料": props.get("材料") or mat,
                   "单重_kg": mass}
            for col in cols:
                row[col] = props.get(col, "")
            if not row.get("名称"):
                row["名称"] = Path(path).stem
            groups[key] = row
        rows = list(groups.values())
        for i, r in enumerate(rows, 1):
            r["序号"] = i
            r["总重_kg"] = round(r["单重_kg"] * r["数量"], 6) if r["单重_kg"] is not None else None
        header = ["序号"] + [c for c in cols if c not in ("序号",)] + ["文件名", "配置", "材料", "数量", "单重_kg", "总重_kg"]
        header = list(dict.fromkeys(header))
        target = target or self.out_path(filename or f"{ctx.name}_BOM", ".csv")
        with open(target, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=header, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
        full = [r["总重_kg"] for r in rows]
        return {"success": True, "file": str(target), "rows": len(rows), "total_quantity": sum(r["数量"] for r in rows),
                "total_mass_kg": round(sum(v for v in full if v is not None), 4), "mass_missing": sum(v is None for v in full),
                "bom": rows[:200], **({"warnings": notes[:60]} if notes else {})}


def component_mass(comp, model, cfg: str) -> tuple[float | None, str | None]:
    """[V3.14] 一个零部件的单重 kg，(重量, 读不到的原因)。零部件用的配置和零件当前配置不同时，体积从装配体里的实体读。"""
    mp = mass_props(model)
    if not mp or not mp["volume"]:
        return None, "没有实体，读不到重量"
    if mp.get("mass_invalid"):
        return None, mp["mass_invalid"]
    mass = mp["mass"]
    try:
        active = str(model.ConfigurationManager.ActiveConfiguration.Name)
    except Exception:
        active = cfg
    if cfg and active != cfg and try_call(model, "GetType") == SW_DOC_PART:
        vol = 0.0
        for b in try_call(comp, "GetBodies3", 0, byref_int()) or try_call(comp, "GetBodies2", 0) or ():
            q = floats(try_call(b, "GetMassProperties", 1.0)) or []
            vol += q[3] if len(q) > 3 else 0.0
        if vol <= 0:
            return None, f"配置 {cfg} 不是零件当前的配置，读不到它的重量"
        mass = mp["mass"] / mp["volume"] * vol
    return round(mass, 6), None
