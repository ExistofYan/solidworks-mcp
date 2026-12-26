# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【插件】[V3.12] folder_tools：指定存放文件夹、新建文件夹、看文件夹里有什么；以及现场验证和自测
# 路径规则在 01_core/55_folders.py，按条件筛选文件在 12_industrial/10_helpers.py 的 find_files_py。
# ---- 以上为模块说明 ----
import tempfile

FOLDER_ACTIONS = ("info", "set", "create", "list", "copy")
COPY_LIMIT = (500, 8 * 1024 ** 3)                            # 一次最多多少个文件、多少字节


def folder_info() -> dict:
    p = save_folder()
    r = {"save_folder": str(p), "is_default": SAVE["folder"] is None, "default_folder": str(CFG.output_dir), "remembered": (CFG.output_dir / _SETTINGS_NAME).is_file()}
    try:
        r["free_gb"] = round(shutil.disk_usage(p if p.is_dir() else CFG.output_dir).free / 1024 ** 3, 1)
    except OSError:
        pass
    return r


def folder_listing(p: Path, limit: int = 200) -> dict:
    """只看这一层：子文件夹（各有多少个 SolidWorks 文件）和按类型统计的文件数。"""
    if not p.is_dir():
        raise SwError(f"目录不存在：{p}", "FILE_NOT_FOUND", "检查路径，或用 action=\"create\" 新建")
    subs, kinds = [], {}
    try:
        items = sorted(p.iterdir(), key=lambda x: x.name.lower())
    except OSError as e:
        raise SwError(f"打不开文件夹：{p}（{e.strerror or e}）", "FOLDER_NOT_READABLE", "检查权限") from e
    for x in items:
        if x.name.startswith("~$"):
            continue
        if x.is_dir():
            if len(subs) < limit:
                try:
                    n = sum(1 for y in x.iterdir() if y.suffix.lower() in DOC_EXT and not y.name.startswith("~$"))
                except OSError:
                    n = None
                subs.append({"name": x.name, "sw_files": n})
        else:
            k = DOC_KINDS.get(DOC_EXT.get(x.suffix.lower())) or x.suffix.lower() or "无扩展名"
            kinds[k] = kinds.get(k, 0) + 1
    return {"folder": str(p), "folders": subs, "files": kinds}


def copy_sources(files) -> list[Path]:
    """要复制的文件：完整路径、通配符 D:\\..\\*.png，或只写文件名（依次在存放文件夹、默认输出目录、截图文件夹里找）。"""
    out: list[Path] = []
    for raw in [files] if isinstance(files, str) else list(files or []):
        t = _clean_path_text(raw)
        if not t:
            continue
        folder, leaf = t[:max(t.rfind("/"), t.rfind("\\")) + 1], t[max(t.rfind("/"), t.rfind("\\")) + 1:]
        if not leaf or leaf in ("*", "*.*") or ".." in re.split(r"[\\/]", t):
            raise SwError(f"要写到文件，不能是整个文件夹：{raw}", "INVALID_PATH", "例如 D:\\任务\\report.md 或 D:\\任务\\*.png")
        dirs = [resolve_folder(folder)] if folder else [save_folder(), CFG.output_dir, CFG.output_dir / "snapshots"]
        hit: list[Path] = []
        for d in dirs:
            if d.is_dir():
                hit = sorted(x for x in d.iterdir() if x.is_file() and not x.name.startswith("~$") and fnmatch.fnmatchcase(x.name.lower(), leaf.lower())) \
                    if set(leaf) & set("*?") else [d / leaf] if (d / leaf).is_file() else []
            if hit:
                break
        if not hit:
            raise SwError(f"找不到文件：{raw}", "FILE_NOT_FOUND", "写完整路径；任务的 report.md、bom.csv 在 job_status 返回的 folder 里，截图在 file 里")
        out += [x for x in hit if x not in out]
    if not out:
        raise SwError("copy 需要 files", "INVALID_PATH", '例如 files=["D:\\\\任务\\\\report.md","总装效果图.png"]')
    for p in out:
        real = p.resolve()
        if not CFG.allow_any_path and not real.is_relative_to(CFG.output_dir.resolve()) and any(real.is_relative_to(r.resolve()) for r in _protected_roots()):
            raise SwError(f"不能从系统或软件的文件夹里复制：{p}", "PATH_NOT_ALLOWED", "")
    if len(out) > COPY_LIMIT[0] or sum(p.stat().st_size for p in out) > COPY_LIMIT[1]:
        raise SwError(f"一次复制太多（{len(out)} 个）", "INVALID_PATH", f"最多 {COPY_LIMIT[0]} 个文件、8 GB，分几次复制")
    return out


def folder_copy(files, path, overwrite: bool) -> dict:
    """[V3.14] 复制到交付文件夹。原件不动；先查完重名再动手，不会只复制一半。"""
    src, dst = copy_sources(files), resolve_folder(path) if path else save_folder()
    names = [p.name.lower() for p in src]
    twice = sorted({p.name for p in src if names.count(p.name.lower()) > 1})
    if twice:
        raise SwError(f"来自不同文件夹的同名文件：{twice}", "FILE_EXISTS", "分开复制到不同的子文件夹")
    todo = [(p, dst / p.name) for p in src if p.resolve() != (dst / p.name).resolve()]
    have = [t.name for _p, t in todo if t.exists()]
    if have and not overwrite:
        raise SwError(f"目标文件夹里已经有：{have[:20]}", "FILE_EXISTS", "换一个文件夹，或用户同意后 overwrite=true（旧的会先备份）")
    made = ensure_folder(dst, probe=True)
    SAVE["backups"].clear()
    for p, t in todo:
        keep_old_copy(t)
        shutil.copyfile(p, t)
        shutil.copystat(p, t)
        if t.stat().st_size != p.stat().st_size:
            raise SwError(f"没有复制完整：{t}", "SAVE_FAILED", "检查磁盘空间")
        WRITTEN.add(os.path.normcase(str(t)))
    r = {"success": True, "folder": str(dst), "folder_created": made, "copied": [t.name for _p, t in todo], "already_there": [p.name for p in src if p not in [q for q, _t in todo]]}
    if SAVE["backups"]:
        r["replaced_backup"] = list(SAVE["backups"])
    if any(p.suffix.lower() in (".sldasm", ".slddrw") for p in src):
        r["warnings"] = ["装配体和工程图还要用到零件文件，只复制它们打开会找不到零件。交付整台装配体用 document_tools(action=\"pack\")"]
    return r


def folder_action(action: str, path: str | None, subfolders, use: bool, remember: bool, files=None, overwrite: bool = False) -> dict:
    if action not in FOLDER_ACTIONS:
        raise SwError(f"没有 action={action!r}", "INVALID_ACTION", " / ".join(FOLDER_ACTIONS))
    if action == "info":
        return {"success": True, **folder_info()}
    if action == "copy":
        return folder_copy(files, path, overwrite)
    if action == "list":
        return {"success": True, **folder_listing(resolve_folder(path) if path else save_folder())}
    if action == "set" and str(path or "").strip().lower() in ("", "default", "默认"):
        set_save_folder(None)
        return {"success": True, "note": "已恢复默认存放位置", **folder_info()}
    p = resolve_folder(path)
    subs = [subfolders] if isinstance(subfolders, str) else list(subfolders or [])
    todo = [resolve_folder(x, p, shortcuts=False) for x in subs]
    if any(not t.is_relative_to(p) for t in todo):
        raise SwError("subfolders 只写子文件夹的名称", "INVALID_PATH", '例如 ["零件","装配","工程图"]')
    made = [str(p)] if ensure_folder(p, probe=True) else []
    made += [str(t) for t in todo if ensure_folder(t)]
    if action == "set" or use or remember:
        set_save_folder(p, remember)
    return {"success": True, "folder": str(p), "created": made, **({} if made else {"note": "文件夹本来就有，里面的文件没有动"}), **folder_info()}


@mcp_tool
async def folder_tools(action: str = "info", path: str | None = None, subfolders: list[str] | None = None, use: bool = False, remember: bool = False,
                       files: list[str] | str | None = None, overwrite: bool = False) -> dict:
    """存放文件夹（都是装有 SolidWorks 那台电脑上的路径），action：
    set 以后新建的零件、装配体、工程图、导出文件都存到 path，没有就新建；path 不写恢复默认。只对这次启动有效，用户说“以后都存这里”才加 remember=true；
    create 新建文件夹 path，subfolders 可同时建 ["零件","装配","工程图"]；加 use=true 就同时设为存放位置；
    copy 把 files 里的文件复制到 path（原件不动）：效果图、report.md、bom.csv 和 CAD 文件放到同一个交付文件夹，可写完整路径、D:\\\\任务\\\\*.png 或只写文件名；
    list 看文件夹里有哪些子文件夹、各类文件有几个；info 现在存到哪里、剩余空间。
    path 可写完整路径 D:\\\\项目\\\\减速机、"桌面\\\\减速机"，或只写子文件夹名（在现在的存放文件夹下）。不会删除或移动文件。按条件筛选文件用 find_files。"""
    try:
        if action in ("set", "create"):                      # 排在前面的建模做完再改，不会把正在建的零件存错地方
            return await _job("folder_tools", lambda: folder_action(action, path, subfolders, use, remember), 120)
        if action == "copy":
            return await _job("folder_tools", lambda: folder_copy(files, path, overwrite), 900)
        return await asyncio.to_thread(folder_action, action, path, subfolders, use, remember)
    except SwError as e:
        return e.to_dict()


# ---------------- 现场验证 ----------------
@verify_case("folders", "指定文件夹存零件、换文件夹、按条件找回来；不覆盖别处的同名文件", ("folder_tools", "find_files.filters", "build_part.folder"))
def _vc_folders(v):
    root = Path(tempfile.mkdtemp(prefix="文件夹_", dir=str(CFG.output_dir)))
    plate = {"op": "extrude", "id": "板", "entities": [_vrect(0, 0, 60, 40)], "depth": 15}
    try:
        r = v.do("folder_tools", action="create", path=str(root / "项目 A"), subfolders=["零件", "工程图"], use=True)
        v.true("建好文件夹和两个子文件夹", len(r["created"]) == 3 and (root / "项目 A" / "工程图").is_dir(), r)
        v.do("build_part", recipe={"name": "V_甲", "ops": [plate, {"op": "save", "filename": "V_甲"}]}, preview=False)
        v.true("只写文件名，存到设置的文件夹", (root / "项目 A" / "V_甲.SLDPRT").is_file())
        v.shut()
        v.do("build_part", recipe={"name": "V_乙", "folder": str(root / "项目 B"), "ops": [plate]}, preview=False)
        v.true("配方里写 folder，新建文件夹并存进去", (root / "项目 B" / "V_乙.SLDPRT").is_file())
        v.shut()
        r = v.raw("build_part", recipe={"name": "V_乙", "folder": str(root / "项目 B"), "ops": [plate]}, preview=False)
        v.true("已有同名文件时不覆盖", r.get("code") == "FILE_EXISTS", r)
        r = v.do("find_files", directory=str(root), filters={"contains": "v_", "after": "今天", "sort": "name"})
        v.true("按名称和时间找到两个零件", [f["name"] for f in r["files"]] == sorted(["V_甲.SLDPRT", "V_乙.SLDPRT"]), r)
    finally:
        v.raw("folder_tools", action="set")
        v.shut()


# ---------------- 自测 ----------------
@selftest_case
def _st_folders(check):
    def code(fn):
        try:
            fn()
            return ""
        except SwError as e:
            return e.code
    keep, keep_dir, keep_only = SAVE["folder"], CFG.output_dir, CFG.output_dir_only
    tmp = Path(tempfile.mkdtemp())
    try:
        CFG.output_dir = tmp / "默认"
        CFG.output_dir.mkdir()
        SAVE["folder"] = None
        sess = SwSession.__new__(SwSession)
        a = tmp / "项目 一" / "轴"
        check("文件夹：只写文件名存默认位置", sess.out_path("轴.SLDPRT", ".SLDPRT") == CFG.output_dir / "轴.SLDPRT")
        check("文件夹：完整路径，没有就新建", sess.out_path(str(a / "输出轴.sldasm"), ".SLDASM") == a / "输出轴.SLDASM" and a.is_dir())
        r = folder_action("create", str(tmp / "项目 二"), ["零件", "工程图"], True, True)
        check("文件夹：新建、子文件夹、设为存放位置", len(r["created"]) == 3 and sess.out_path("轴", ".STEP") == tmp / "项目 二" / "轴.STEP" and sess.out_path("零件/轴", ".STEP").parent == tmp / "项目 二" / "零件")
        SAVE["folder"] = None
        load_save_folder()
        check("文件夹：记住后重启仍有效", save_folder() == tmp / "项目 二")
        folder_action("set", None, None, False, False)
        check("文件夹：恢复默认，记录也清掉", save_folder() == CFG.output_dir and load_save_folder() is None)
        check("文件夹：写错的路径会说明", all(code(lambda x=x: resolve_folder(x)) == "INVALID_PATH" for x in ("", "../外面", "甲/乙?", "甲/con", "甲./乙")) and code(lambda: split_target("D:轴")) == "INVALID_PATH")
        check("文件夹：系统文件夹不让存", code(lambda: ensure_folder(_protected_roots()[0] / "x")) == "PATH_NOT_ALLOWED")
        if os.name == "nt":
            free = next((f"{c}:\\" for c in "QRSTUVW" if not Path(f"{c}:\\").exists()), None)
            check("文件夹：盘符、网络路径、桌面", code(lambda: resolve_folder("\\\\服务器\\共享")) == "PATH_NOT_ALLOWED" and code(lambda: resolve_folder("\\项目")) == "INVALID_PATH"
                  and code(lambda: ensure_folder(Path(os.environ["SystemRoot"].lower()) / "x")) == "PATH_NOT_ALLOWED" and (free is None or code(lambda: ensure_folder(Path(free) / "x")) == "FOLDER_NOT_FOUND")
                  and resolve_folder("桌面\\减速机").is_absolute() and resolve_folder("桌面\\减速机").name == "减速机" and resolve_folder("d:/甲/乙") == Path("D:\\甲\\乙"))
        CFG.output_dir_only = True
        check("文件夹：可以锁定只存默认位置", code(lambda: ensure_folder(a)) == "PATH_NOT_ALLOWED" and not ensure_folder(CFG.output_dir))
        CFG.output_dir_only = False
        w = with_folder({"name": "轴", "folder": str(a), "ops": [{"op": "dome"}]})["ops"][-1]
        join_save_folder(w)
        check("文件夹：配方写 folder 自动保存", w == {"op": "save", "filename": str(a / "轴")})
        for n, days, kb in (("输出轴.SLDPRT", 0, 30), ("输入轴_旧.SLDPRT", 40, 5), ("总装.SLDASM", 3, 80), ("输出轴.STEP", 0, 9)):
            (a / n).write_bytes(b"0" * kb * 1024)
            os.utime(a / n, (time.time() - days * 86400,) * 2)

        def names(types=None, **f):
            return [x["name"] for x in find_files_py(str(tmp), "*", types, filters=f)]
        check("筛选：名称、排除、时间、大小", names(contains="轴", exclude="旧") == ["输出轴.SLDPRT"] and names(before="30天") == ["输入轴_旧.SLDPRT"] and names(after="7天", min_kb=50) == ["总装.SLDASM"])
        check("筛选：排序和数量", names(sort="size") == ["总装.SLDASM", "输出轴.SLDPRT", "输入轴_旧.SLDPRT"] and names(sort="time", desc=False, limit=1) == ["输入轴_旧.SLDPRT"])
        check("筛选：类型", names(["step"]) == ["输出轴.STEP"] and len(names(["all"])) == 4)
        check("筛选：条件写错会说明", code(lambda: names(big=1)) == code(lambda: names(after="前阵子")) == code(lambda: names(sort="颜色")) == "INVALID_FILTER")
        (a / "输出轴.SLDPRT").write_bytes(b"user")
        SAVE["backups"].clear()
        keep_old_copy(a / "输出轴.SLDPRT")
        check("覆盖别处的文件前先备份", len(SAVE["backups"]) == 1 and Path(SAVE["backups"][0]).read_bytes() == b"user")
    finally:
        SAVE["folder"], CFG.output_dir, CFG.output_dir_only = keep, keep_dir, keep_only
        SAVE["backups"].clear()
        shutil.rmtree(tmp, ignore_errors=True)
