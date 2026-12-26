# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【配方（Recipe）校验】配方校验与模板展开
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
def plane_is_ext(op) -> bool:
    """[V3.6] 占位：正式版本在 90_plugins/86_part_features.py。那个文件停用时，扩展写法直接报错，普通写法照常。"""
    if "angle" in op or isinstance(op.get("base"), dict):
        raise ValueError("斜基准面、实体面基准面需要 90_plugins/86_part_features.py，这个文件现在没有启用")
    return False


def sketch_needs_tools(op) -> bool:
    """[V3.6] 占位：正式版本在 90_plugins/85_sketch_tools.py。"""
    if any(op.get(k) for k in ("edits", "relations", "dims", "fully_define", "auto_relations")):
        raise SwError("草图约束、尺寸和编辑需要 90_plugins/85_sketch_tools.py，这个文件现在没有启用", "INVALID_RECIPE", "启用该文件并重启服务")
    return False


# --------------------------------------------------------------------------
# Recipe validation (pure, unit tested)
# --------------------------------------------------------------------------
OP_NAMES = {"sketch", "extrude", "cut", "revolve", "fillet", "chamfer", "shell",
            "plane", "material", "save", "template",
            "color", "mirror", "dome", "loft", "sweep", "appearance", "smooth", "render"}


def _plane_known(name, planes: set) -> bool:
    if not isinstance(name, str):
        return False
    return name in planes or _plane_index(name) is not None


def _plane_index(name: str):
    k = name.strip().lower()
    if k in PLANE_ALIASES:
        return PLANE_ALIASES[k]
    return None


def validate_face_spec(spec, where="face"):
    if isinstance(spec, list):
        if not spec:
            raise ValueError(f"{where} 列表为空")
        for s in spec:
            validate_face_spec(s, where)
        return
    if isinstance(spec, str):
        if spec.strip().lower() not in FACE_ALIASES and spec.strip() not in FACE_ALIASES:
            raise ValueError(f"{where} 无法识别 {spec!r}，可用 top/bottom/front/back/left/right 或对象选择器")
        return
    if not isinstance(spec, dict) or not spec:
        raise ValueError(f"{where} 应为字符串或对象")
    bad = set(spec) - FACE_KEYS
    if bad:
        raise ValueError(f"{where} 有未知键 {sorted(bad)}，可用 {sorted(FACE_KEYS)}")
    if "normal" in spec:
        parse_axis(spec["normal"])
    if "type" in spec and spec["type"] not in FACE_TYPES:
        raise ValueError(f"{where}.type 应为 {sorted(FACE_TYPES)}")
    if "pick" in spec and spec["pick"] not in ("extreme", "all", "largest", "smallest"):
        raise ValueError(f"{where}.pick 应为 extreme/all/largest/smallest")
    if "near" in spec:
        _pt(spec["near"], f"{where}.near")
    if "radius" in spec and not _num(spec["radius"]):
        raise ValueError(f"{where}.radius 应为数字")


def validate_edge_spec(spec, where="edges"):
    if spec == "all":
        return
    if isinstance(spec, list):
        if not spec:
            raise ValueError(f"{where} 列表为空")
        for s in spec:
            validate_edge_spec(s, where)
        return
    if not isinstance(spec, dict) or not spec:
        raise ValueError(f"{where} 应为 \"all\" 或对象选择器")
    bad = set(spec) - EDGE_KEYS
    if bad:
        raise ValueError(f"{where} 有未知键 {sorted(bad)}，可用 {sorted(EDGE_KEYS)}")
    if "of_face" in spec:
        validate_face_spec(spec["of_face"], f"{where}.of_face")
    if "type" in spec and spec["type"] not in EDGE_TYPES:
        raise ValueError(f"{where}.type 应为 line/circle")
    if "parallel" in spec:
        parse_axis(spec["parallel"])
    if "near" in spec:
        _pt(spec["near"], f"{where}.near")


def _check_target(op: dict, ids: set, label: str):
    tgt = op.get("target", "part")
    if tgt == "part":
        return
    if not isinstance(tgt, dict) or len(tgt) != 1 or next(iter(tgt)) not in ("feature", "faces", "body"):
        raise ValueError(f"{label}.target 应为 \"part\" 或 {{\"feature\": id}} / {{\"faces\": 选择器}} / {{\"body\": \"last\"|序号}}")
    if "feature" in tgt:
        refs = tgt["feature"] if isinstance(tgt["feature"], list) else [tgt["feature"]]
        for ref in refs:
            if ref not in ids:
                raise ValueError(f"{label} 引用了不存在的特征 id {ref!r}")
    if "faces" in tgt:
        validate_face_spec(tgt["faces"], "target.faces")


def _check_op(op: dict, sketches: set, planes: set, ids: set):
    kind = op["op"]
    oid = op.get("id")
    if oid is not None:
        if not isinstance(oid, str) or not oid.strip():
            raise ValueError("id 必须是非空字符串")
        if oid in ids:
            raise ValueError(f"id {oid!r} 重复")
    if kind in OP_CHECKS:  # [插件钩子]
        OP_CHECKS[kind](op, sketches, planes, ids)  # [插件钩子]
    if kind == "sketch":
        if not oid:
            raise ValueError("sketch 需要 id")
        on = op.get("on")
        if isinstance(on, dict):
            if set(on) != {"face"}:
                raise ValueError("on 为对象时只能是 {\"face\": 选择器}")
            validate_face_spec(on["face"], "on.face")
        elif not _plane_known(on, planes):
            raise ValueError(f"on={on!r} 不是基准面（Front/Top/Right/XY/XZ/YZ/前视/上视/右视或自建面 id）；"
                             "在实体面上画请写 {\"face\": \"top\"}")
        if op.get("origin") not in (None, "part", "center", "corner"):
            raise ValueError("sketch.origin 应为 part（零件坐标，默认）、center（从面中心算）或 corner（从面的左下角算，即两个坐标都最小的角）")
        ents = op.get("entities")
        if (not isinstance(ents, list) or not ents) and not op.get("edits"):   # [V3.6] 只用 edits（如转换实体引用）也可以
            raise ValueError("entities 不能为空")
        for k, e in enumerate(ents or []):
            try:
                expand_entity(e)
            except ValueError as ex:
                raise ValueError(f"entities[{k}]: {ex}")
        sketches.add(oid)
    elif kind in ("extrude", "cut", "revolve"):
        sk = op.get("sketch", "last")
        if sk == "last":
            if not sketches:
                raise ValueError("前面没有草图")
        elif sk not in sketches:
            raise ValueError(f"引用了不存在的草图 {sk!r}，已有 {sorted(sketches)}")
        if kind == "revolve":
            ang = op.get("angle", 360)
            if not _num(ang) or not 0 < ang <= 360:
                raise ValueError("revolve.angle 必须在 (0, 360]")
        else:
            end = op.get("end", "blind")
            allowed = CUT_ENDS if kind == "cut" else EXTRUDE_ENDS
            if end not in allowed:
                raise ValueError(f"end 应为 {sorted(allowed)}")
            if end in ("blind", "midplane"):
                _posnum(op, "depth")
    elif kind == "fillet":
        _posnum(op, "radius")
        validate_edge_spec(op.get("edges"), "edges")
    elif kind == "chamfer":
        _posnum(op, "distance")
        ang = op.get("angle", 45)
        if not _num(ang) or not 0 < ang < 90:
            raise ValueError("chamfer.angle 必须在 (0, 90)")
        validate_edge_spec(op.get("edges"), "edges")
    elif kind == "shell":
        _posnum(op, "thickness")
        validate_face_spec(op.get("remove_faces"), "remove_faces")
    elif kind == "plane":
        if not oid:
            raise ValueError("plane 需要 id")
        if plane_is_ext(op):   # [V3.6] 角度基准面、实体面上的基准面
            check_plane_ext(op, planes, ids)
        elif not _plane_known(op.get("base", "Top"), planes):
            raise ValueError(f"base={op.get('base')!r} 不是已知基准面")
        elif not _num(op.get("offset")) or op["offset"] == 0:
            raise ValueError("plane.offset 必须是非零数字（可为负）")
        planes.add(oid)
    elif kind == "color":
        parse_color(op.get("color"))
        _check_target(op, ids, "color")
    elif kind == "appearance":
        nm = op.get("name")
        if not isinstance(nm, str) or not nm.strip():
            raise ValueError("appearance.name 必须是外观预设名（如 抛光金/拉丝不锈钢/镜面铬/阳极氧化/钢琴黑）、\"auto\" 或 .p2m 路径")
        if op.get("color") is not None:
            parse_color(op["color"])
        t = op.get("transparency")
        if t is not None and (not _num(t) or not 0 <= t <= 1):
            raise ValueError("appearance.transparency 取 0~1")
        tex = op.get("texture")
        if tex is not None:
            if not isinstance(tex, dict):
                raise ValueError("appearance.texture 应为对象 {pattern, period, amplitude, waves, angle, color2, scale_mm}")
            if tex.get("pattern", "wavy_stripes") not in TEXTURE_PATTERNS:
                raise ValueError(f"texture.pattern 可选 {TEXTURE_PATTERNS}")
            if tex.get("color2") is not None:
                parse_color(tex["color2"])
            for k in ("period", "amplitude", "waves", "angle", "scale_mm", "size", "duty"):
                if k in tex and not _num(tex[k]):
                    raise ValueError(f"texture.{k} 必须是数字")
        _check_target(op, ids, "appearance")
    elif kind == "smooth":
        r = op.get("radius", 1.0)
        if not _num(r) or r <= 0:
            raise ValueError("smooth.radius 必须是正数（mm）")
        if "min_radius" in op and (not _num(op["min_radius"]) or not 0 < op["min_radius"] <= r):
            raise ValueError("smooth.min_radius 必须是 0~radius 之间的正数")
        validate_edge_spec(op.get("edges", "all"), "smooth.edges")
    elif kind == "render":
        render_quality_num(op.get("quality", "high"))
        for k in ("realview", "shadows", "ambient_occlusion", "perspective"):
            if k in op and op[k] is not None and not isinstance(op[k], bool):
                raise ValueError(f"render.{k} 必须是 true/false")
        if op.get("scene") is not None and not isinstance(op["scene"], str):
            raise ValueError("render.scene 必须是场景名（studio/white/reflective/dark/factory/outdoor 或中文）或 .p2s 路径")
    elif kind == "mirror":
        plane = op.get("plane", "Right")
        if isinstance(plane, dict):
            if set(plane) != {"face"}:
                raise ValueError("mirror.plane 为对象时只能是 {\"face\": 选择器}")
            validate_face_spec(plane["face"], "plane.face")
        elif not _plane_known(plane, planes):
            raise ValueError(f"mirror.plane={plane!r} 不是已知基准面")
        if not op.get("body"):
            feats = op.get("features")
            if not isinstance(feats, list) or not feats:
                raise ValueError("mirror 需要 features: [特征 id, ...] 或 body: true")
            for ref in feats:
                if ref not in ids:
                    raise ValueError(f"mirror 引用了不存在的特征 id {ref!r}")
    elif kind == "dome":
        _posnum(op, "height")
        validate_face_spec(op.get("face"), "face")
    elif kind == "loft":
        profs = op.get("profiles")
        if not isinstance(profs, list) or len(profs) < 2:
            raise ValueError("loft.profiles 至少需要 2 个草图 id")
        for sid in profs:
            if sid not in sketches:
                raise ValueError(f"loft 引用了不存在的草图 {sid!r}")
    elif kind == "sweep":
        if "sweep" not in OP_CHECKS:   # [V3.9] 圆形截面和三维路径的校验在 90_plugins/97_path_loft_revolve.py
            for k in ("profile", "path"):
                if op.get(k) not in sketches:
                    raise ValueError(f"sweep.{k} 必须是已有草图 id")
    elif kind == "material":
        if not isinstance(op.get("name"), str) or not op["name"].strip():
            raise ValueError("material.name 必须是字符串")
    elif kind == "save":
        if not isinstance(op.get("filename"), str) or not op["filename"].strip():
            raise ValueError("save.filename 必须是字符串")
        try:                                                 # [V3.12] 路径写错在开工前就说
            join_save_folder(op)
            folder, _ = split_target(op["filename"])
            check_folder_allowed(resolve_folder(folder) if folder else save_folder())
        except SwError as e:
            raise ValueError(f"{e}。{e.hint}") from e
        for f in op.get("export", []) or []:
            if str(f).lower() not in EXPORT_EXT:
                raise ValueError(f"不支持导出格式 {f!r}，可用 {sorted(set(EXPORT_EXT))}")
    if oid:
        ids.add(oid)


def normalize_ops(ops, known_sketches=(), known_planes=(), known_ids=(), history=(), known=True, labels=None) -> list[dict]:
    """Validate and expand templates. Raises RecipeError on any problem (never touches SolidWorks).
    [V3.10] history：这个零件已经执行过的步骤；known=False：零件里有配方之外的内容；labels：每一步在用户配方里的叫法。"""
    if not isinstance(ops, list) or not ops:
        raise RecipeError(["ops 必须是非空数组"])
    problems: list[str] = []
    out: list[dict] = []
    sketches, planes, ids = set(known_sketches), set(known_planes), set(known_ids)
    tcount, cuts, skmap = [0], [0], {}
    threaded: set = set()
    src: dict = {}                                          # [V3.10] 展开后的每一步来自用户配方的哪一步
    twins: list = []

    has_solid = [bool(known_ids) or bool(history)]

    def walk(lst, path, same=False):                        # same：一步拆成的两步，叫法不变
        threaded.update(o.get("of") for o in lst if isinstance(o, dict) and o.get("op") == "thread")   # 已经写了攻丝步骤的孔不重复加
        for i, op in enumerate(lst):
            where = path if same else labels[i] if labels and path == "ops" else f"{path}[{i}]"
            if not isinstance(op, dict) or "op" not in op:
                problems.append(f"{where}: 每一步必须是带 op 字段的对象")
                continue
            kind = op["op"]
            if kind not in OP_NAMES:
                problems.append(f"{where}: 未知操作 {kind!r}，可用 {sorted(OP_NAMES)}")
                continue
            if kind == "template":
                has_solid[0] = True
                tname = op.get("name")
                tcount[0] += 1
                prefix = str(op.get("id") or f"{tname}{tcount[0]}") + "_"
                params = {k: v for k, v in op.items() if k not in ("op", "name", "id")}
                try:
                    sub = expand_template(tname, params, prefix)
                except ValueError as ex:
                    problems.append(f"{where} (template {tname}): {ex}")
                    continue
                walk(sub, f"{where}<{tname}>")
                continue
            if is_inline(op):                               # [V3.11] 草图直接写在这一步里
                try:
                    pair = split_inline(op, where, has_solid[0])
                except ValueError as ex:
                    problems.append(f"{where} ({kind}): {ex}")
                    continue
                n = len(problems)
                walk(pair, where, same=True)
                if len(problems) > n:                       # 草图写错时，只报草图的错
                    problems[n:] = [p for p in problems[n:] if "引用了不存在的草图" not in p]
                continue
            has_solid[0] |= kind in _SOLID_OPS
            op, follow = copy.deepcopy(op), []
            if kind in ("cut", "hole_wizard") and not op.get("id"):     # [V3.7] 攻丝要引用这一步，没写 id 就补一个
                cuts[0] += 1
                while f"孔{cuts[0]}" in ids:
                    cuts[0] += 1
                op["id"] = f"孔{cuts[0]}"
            try:
                if kind == "sketch":
                    spread_circles(op)
                _check_op(op, sketches, planes, ids)
                if kind == "sketch":
                    n = drop_twins(op)
                    if n:
                        twins.append(f"{where}：草图里有 {n} 个完全重合的圆，已去掉")
                    skmap[op["id"]] = skmap["last"] = op
                elif kind in ("cut", "hole_wizard") and op["id"] not in threaded:
                    follow = thread_followup(op, skmap.get(op.get("sketch", "last")))
                    if kind == "cut" and not follow and op.pop("thread", None) != "none":
                        hints = {plain_hole_hint(round(_dia(e), 3)) for e in _sketch_circles(skmap.get(op.get("sketch", "last")))} - {None}
                        if hints:
                            op["hint"] = "；".join(sorted(hints))
                for t in follow:
                    _check_op(t, sketches, planes, ids)
            except ValueError as ex:
                problems.append(f"{where} ({kind}): {ex}")
                continue
            out.append(op)
            out.extend(follow)
            src.update({id(o): where for o in (op, *follow)})

    walk(ops, "ops")
    if problems:
        raise RecipeError(problems)
    res = OpList(defer_threads(out))
    res.where = [src.get(id(o), "ops") for o in res]
    problems, res.notes = check_hole_positions(res, res.where, history, known)
    if problems:
        raise RecipeError(problems)
    res.notes = twins + res.notes
    return res


def normalize_recipe(rec) -> tuple[dict, list[dict]]:
    rec = parse_json_arg(rec, "recipe")
    if not isinstance(rec, dict):
        raise RecipeError(["recipe 必须是对象 {name, material?, ops}"])
    ops = list(rec.get("ops") or [])
    raw = [id(o) for o in ops]                              # [V3.10] 自动插入的步骤不占用户的编号
    mat = rec.get("material")

    def first(kinds):
        return next((i for i, o in enumerate(ops) if isinstance(o, dict) and o.get("op") in kinds), len(ops))
    if mat:
        # material before any colour/appearance so "auto" appearances can follow it
        ops.insert(first(("appearance", "color", "template", "save")), {"op": "material", "name": mat})
    look = rec.get("appearance")
    if look:
        spec = look if isinstance(look, dict) else {"name": look}
        # whole-part look is the base layer: before any feature/face colours so those stay on top
        ops.insert(first(("appearance", "color", "save")), {"op": "appearance", "target": "part", **spec})
    elif mat and CFG.auto_appearance and not any(
            isinstance(o, dict) and (o.get("op") == "template"
                                     or o.get("op") in ("color", "appearance") and o.get("target", "part") == "part")
            for o in ops):   # templates bring their own finish (metal ones follow the material via "auto")
        ops.insert(first(("appearance", "color", "save")),
                   {"op": "appearance", "name": "auto", "target": "part", "optional": True})
    if rec.get("smooth"):
        r = rec["smooth"]
        spec = r if isinstance(r, dict) else {"radius": r}
        ops.insert(first(("appearance", "color", "save")), {"op": "smooth", "optional": True, **spec})
    if rec.get("render"):
        r = rec["render"]
        ops.insert(first(("save",)), {"op": "render", "optional": True, **(r if isinstance(r, dict) else {})})
    return rec, normalize_ops(ops, labels=[f"ops[{raw.index(id(o))}]" if id(o) in raw else f"自动加的 {o['op']}" for o in ops])


def parse_json_arg(v, name):
    if isinstance(v, str):
        try:
            return json.loads(v)
        except json.JSONDecodeError as e:
            raise RecipeError([f"{name} 不是合法 JSON：{e}"])
    return v


def safe_name(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(name)).strip(" .")
    return (name or "part")[:120]
