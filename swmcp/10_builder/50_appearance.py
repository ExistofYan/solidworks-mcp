# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【建模操作执行器 Builder（草图、拉伸、圆角、外观……每类一个文件）】颜色、外观、一键倒圆、显示设置
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
class _BuilderAppearance:  # [模块化]
    """颜色、外观、一键倒圆、显示设置"""  # [模块化]

    # ---- V2: appearance color / V3.3: realistic appearance ----
    def _targets(self, tgt) -> tuple[list[tuple[str, object]], str]:
        m = self.model
        if tgt in (None, "part"):
            return [("part", m)], "整个零件"
        if "feature" in tgt:
            refs = tgt["feature"] if isinstance(tgt["feature"], list) else [tgt["feature"]]
            return [("feature", self._feature_by_id(r)) for r in refs], f"特征 {refs}"
        if "faces" in tgt:
            faces = resolve_faces(m, tgt["faces"])
            return [("face", r["_obj"]) for r in faces], f"{len(faces)} 个面"
        bodies = _bodies(m)
        ref = tgt["body"]
        try:
            body = bodies[-1 if ref == "last" else int(ref)]
        except (IndexError, ValueError):
            raise SwError(f"没有实体 {ref}，共 {len(bodies)} 个", "SELECTOR_EMPTY", "body 用 \"last\" 或从 0 开始的序号")
        return [("body", body)], f"实体 {ref}"

    def _apply_vals(self, targets, vals):
        for kind, obj in targets:
            if kind == "part":
                self._set_mpv(obj, "MaterialPropertyValues", vals)
            elif kind == "feature":
                ok = try_call(obj, "SetMaterialPropertyValues2", arr_r8(vals), 2, nothing(), default=False)
                if not ok:
                    faces = try_call(obj, "GetFaces") or ()
                    if not faces:
                        raise SwError("特征无法上色", "FEATURE_FAILED", "改用 target: {\"faces\": 选择器}")
                    for fc in faces:
                        self._set_mpv(fc, "MaterialPropertyValues", vals)
            elif kind == "face":
                self._set_mpv(obj, "MaterialPropertyValues", vals)
            else:
                try:
                    obj.MaterialPropertyValues2 = arr_r8(vals)
                except Exception:
                    for fc in (try_call(obj, "GetFaces") or ()):
                        self._set_mpv(fc, "MaterialPropertyValues", vals)

    def op_color(self, op):
        vals = color_values(op["color"], op.get("transparency"), op.get("shininess"))
        targets, what = self._targets(op.get("target", "part"))
        self._apply_vals(targets, vals)
        try_call(self.model, "GraphicsRedraw2")
        self.log(f"颜色 {op['color']} → {what}")

    def op_appearance(self, op):
        name = op["name"]
        key = resolve_appearance(name)
        if name == "auto":
            key = material_appearance(getattr(self.ctx, "material", None)) or op.get("fallback") or "satin_steel"
        targets, what = self._targets(op.get("target", "part"))
        tex = op.get("texture")
        tex_file = self.sess.texture_file(tex, key, op.get("color")) if tex else None
        how = self.sess.apply_render_material(self.model, key, name, op, targets, tex_file)
        label = APPEARANCE_PRESETS[key][0] if key else name
        if how is None:
            if key is None:
                raise SwError(f"外观库里找不到 {name!r}", "MATERIAL_NOT_FOUND",
                              f"用预设名（{'、'.join(v[0] for v in APPEARANCE_PRESETS.values())}）"
                              "或 SolidWorks 外观文件（.p2m）完整路径；list_appearances 可搜索本机外观库")
            self._apply_vals(targets, appearance_values(key, op.get("color"), op.get("transparency")))
            how = "颜色+高光参数"
            if tex_file:
                self.warnings.append("纹理需要 SolidWorks 外观库文件（.p2m），本机没找到对应外观，只应用了颜色和高光")
        try_call(self.model, "GraphicsRedraw2")
        self.log(f"外观 {label}{'（' + str(op['color']) + '）' if op.get('color') else ''} → {what}（{how}）")

    def op_smooth(self, op):
        r = float(op.get("radius", 1.0))
        rmin = float(op.get("min_radius", r / 4))
        edges = op.get("edges", "all")
        tried = []
        while r >= rmin - 1e-9:
            try:
                self.op_fillet({"op": "fillet", "radius": r, "edges": edges, "id": op.get("id")})
                if tried:
                    self.warnings.append(f"倒圆 R{tried} 失败，已自动减小到 R{r}")
                return
            except SwError as e:
                tried.append(r)
                try_call(self.model, "ClearSelection2", True)
                last = e
                r = round(r / 2, 4)
        raise SwError(f"倒圆失败（试过 R{tried}）：{last}", "FEATURE_FAILED",
                      "减小 radius，或用 edges 只选外轮廓边（如 {\"of_face\":\"top\"}）")

    def op_render(self, op):
        res = self.sess.set_display(self.model, realview=op.get("realview", True), shadows=op.get("shadows"),
                                    ambient_occlusion=op.get("ambient_occlusion"),
                                    quality=op.get("quality", "high"), scene=op.get("scene"),
                                    perspective=op.get("perspective"))
        self.warnings.extend(res.get("skipped", []))
        self.log(f"显示效果：{res['applied']}")

    @staticmethod
    def _set_mpv(obj, attr, vals):
        try:
            setattr(obj, attr, arr_r8(vals))
        except Exception as e:
            raise SwError(f"设置颜色失败：{err_text(e)}", "FEATURE_FAILED", "颜色属于装饰，可加 optional: true")
