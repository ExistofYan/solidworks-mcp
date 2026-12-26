# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【SolidWorks 会话（连接、文档、保存、截图、尺寸……）】外观库、场景、显示画质
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
class _SessionAppearance:  # [模块化]
    """外观库、场景、显示画质"""  # [模块化]

    # ---- V3.3 appearances / display ----
    def _library_roots(self, sub: str) -> list[Path]:
        roots = [Path(d) for d in CFG.appearance_dirs]
        exe = try_call(self.app, "GetExecutablePath") if self.app is not None else None
        if exe:
            roots.append(Path(str(exe)) / "data" / "graphics" / sub)
        for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), r"C:\Program Files",
                     os.environ.get("ProgramData", r"C:\ProgramData")):
            roots.append(Path(base) / "SOLIDWORKS Corp" / "SOLIDWORKS" / "data" / "graphics" / sub)
        seen, out = set(), []
        for r in roots:
            k = str(r).lower()
            if k not in seen:
                seen.add(k)
                out.append(r)
        return out

    def _library(self, sub: str, ext: str) -> list[Path]:
        cache = self.__dict__.setdefault("_lib_cache", {})
        if sub not in cache:
            files = []
            for r in self._library_roots(sub):
                try:
                    if r.is_dir():
                        files += sorted(r.rglob("*" + ext))
                except OSError:
                    pass
            cache[sub] = files
            log.info("外观库 %s：%d 个 %s 文件", sub, len(files), ext)
        return cache[sub]

    def find_appearance_file(self, key: str | None, name: str) -> Path | None:
        p = Path(str(name))
        if p.suffix.lower() == ".p2m" and p.is_file():
            return p
        files = self._library("Materials", ".p2m")
        if not files:
            return None
        kws = list(APPEARANCE_PRESETS[key][8]) if key else [str(name)]
        i = match_library([f.stem for f in files], kws)
        return files[i] if i is not None else None

    def find_scene_file(self, scene: str) -> Path | None:
        p = Path(str(scene))
        if p.suffix.lower() == ".p2s" and p.is_file():
            return p
        files = self._library("scenes", ".p2s")
        kws = SCENE_KEYWORDS.get(str(scene).lower(), [str(scene)])
        i = match_library([f.stem for f in files], kws) if files else None
        return files[i] if i is not None else None

    def texture_file(self, tex: dict, key: str | None, color) -> str:
        base = APPEARANCE_PRESETS[key][1] if key else (200, 200, 200)
        ca = parse_color(color)[0] if color is not None else base
        cb = parse_color(tex["color2"])[0] if tex.get("color2") is not None else tuple(int(c * 0.25) for c in ca)
        kw = {k: tex[k] for k in ("size", "period", "amplitude", "waves", "duty", "angle") if k in tex}
        png = texture_png(tex.get("pattern", "wavy_stripes"), ca, cb, **kw)
        d = CFG.output_dir / "textures"
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"{tex.get('pattern', 'wavy_stripes')}_{zlib.crc32(png) & 0xFFFFFFFF:08x}.png"
        if not f.exists():
            f.write_bytes(png)
        return str(f)

    def apply_render_material(self, model, key, name, op, targets, tex_file=None) -> str | None:
        """SolidWorks appearance (.p2m) via RenderMaterial; None when no library file / API refuses (caller falls back)."""
        path = self.find_appearance_file(key, name)
        if path is None:
            return None
        ext = model.Extension
        rm = try_call(ext, "CreateRenderMaterial", str(path))
        if rm is None:
            return None
        tweaks = []
        if op.get("color") is not None:
            try:
                rm.PrimaryColor = colorref(parse_color(op["color"])[0])
                tweaks.append("颜色")
            except Exception:
                pass
        if tex_file:
            for attr in ("TextureFilename", "BumpTextureFilename"):
                try:
                    setattr(rm, attr, tex_file)
                    tweaks.append(attr)
                except Exception:
                    pass
            if op.get("texture", {}).get("scale_mm"):
                s = float(op["texture"]["scale_mm"]) * MM
                for attr in ("Width", "Height"):
                    try:
                        setattr(rm, attr, s)
                    except Exception:
                        pass
        added = 0
        for kind, obj in targets:
            if try_call(rm, "AddEntity", obj, default=False):
                added += 1
            elif kind == "part":
                for b in _bodies(model):
                    added += 1 if try_call(rm, "AddEntity", b, default=False) else 0
        if not added:
            return None
        ok = try_call(ext, "AddDisplayStateSpecificRenderMaterial", rm, SwConst.get("swAllDisplayState", 2),
                      nothing(), byref_int(), byref_int(), default=False)
        if not ok:
            names = None
            try:
                names = model.ConfigurationManager.ActiveConfiguration.GetDisplayStates()
            except Exception:
                pass
            ok = try_call(ext, "AddDisplayStateSpecificRenderMaterial", rm, SwConst.get("swThisDisplayState", 1),
                          names if names else nothing(), byref_int(), byref_int(), default=False)
        if not ok:
            return None
        if tex_file and not tweaks:
            tweaks.append("纹理未生效")
        return f"外观库 {path.name}" + (f"，{'/'.join(tweaks)}" if tweaks else "")

    def set_display(self, model, realview=True, shadows=None, ambient_occlusion=None, quality="high",
                    scene=None, perspective=None) -> dict:
        applied, skipped = [], []
        q = render_quality_num(quality)
        if q is not None:
            try_call(model, "SetTessellationQuality", q)
            applied.append(f"图像品质 {q}")
        if realview is not None:
            try:
                model.Extension.ViewDisplayRealView = bool(realview)
                applied.append(f"RealView {'开' if realview else '关'}")
            except Exception:
                skipped.append("RealView 无法切换（显卡不支持时 SolidWorks 会禁用 RealView）")
        for cname, val, label in (("swDisplayShadowsInShadedMode", shadows, "阴影"),
                                  ("swDisplayAmbientOcclusionShadows", ambient_occlusion, "环境光遮蔽")):
            if val is None:
                continue
            c = SwConst.get(cname)
            if c is None:
                skipped.append(f"{label}：本机未找到 SolidWorks 常量库，未设置")
                continue
            try_call(self.app, "SetUserPreferenceToggle", c, bool(val))
            applied.append(f"{label} {'开' if val else '关'}")
        if perspective is not None:
            try:
                view = model.ActiveView
            except Exception:
                view = None
            if view is not None and try_call(view, "AddPerspective" if perspective else "RemovePerspective",
                                             default=False) is not False:
                applied.append(f"透视 {'开' if perspective else '关'}")
            else:
                skipped.append("透视切换失败")
        if scene:
            f = self.find_scene_file(scene)
            if f is None:
                skipped.append(f"场景 {scene!r} 在本机场景库中没找到")
            elif try_call(model.Extension, "InsertScene", str(f), default=False):
                applied.append(f"场景 {f.stem}")
            else:
                skipped.append(f"场景 {f.stem} 应用失败")
        try_call(model, "GraphicsRedraw2")
        return {"applied": applied, "skipped": skipped}

    def ensure_preview_quality(self, model):
        """Once per document: fine tessellation + RealView so previews show smooth curves and real reflections."""
        if not CFG.preview_quality:
            return
        done = self.__dict__.setdefault("_pq_done", set())
        k = id(model)
        if k in done:
            return
        done.add(k)
        try:
            self.set_display(model, realview=True, quality=CFG.preview_quality)
        except Exception as e:  # noqa: BLE001
            log.debug("预览画质设置失败：%s", e)
