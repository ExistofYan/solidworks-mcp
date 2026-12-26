# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【基础】存放文件夹：指定存到哪里、新建文件夹、存盘前的检查
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
#
# CFG.output_dir 是默认输出目录（日志、备份、截图、任务文件始终在这里）。
# SAVE["folder"] 是用户指定的存放文件夹，没指定就用默认输出目录。
# 零件、装配体、工程图、导出文件都经过 SwSession.out_path，由它调用这里的函数算出完整路径。

SAVE: dict = {"folder": None, "backups": []}
WRITTEN: set = set()                                         # 这次启动后由本服务写出的文件，覆盖它们不用备份
_SETTINGS_NAME = "存放文件夹.json"
_BAD_CHARS = re.compile(r'[<>:"|?*\x00-\x1f]')
_RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.I)
_SHORTCUTS = {"桌面": 0x10, "desktop": 0x10, "我的文档": 5, "下载": None, "downloads": None}


def save_folder() -> Path:
    """现在新文件存到哪里。"""
    return SAVE["folder"] or CFG.output_dir


def _shortcut(name: str) -> Path | None:
    """“桌面”“我的文档”“下载” → 实际路径（桌面可能被移到别的盘或 OneDrive，要问系统）。"""
    key = name.strip().lower()
    if key not in _SHORTCUTS:
        return None
    if _SHORTCUTS[key] is None:
        return Path.home() / "Downloads"
    if os.name == "nt":
        try:
            import ctypes
            buf = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, _SHORTCUTS[key], None, 0, buf) == 0 and buf.value:
                return Path(buf.value)
        except Exception:  # noqa: BLE001
            pass
    return Path.home() / ("Desktop" if _SHORTCUTS[key] == 0x10 else "Documents")


def _clean_path_text(text) -> str:
    raw = str(text or "").strip().strip("\"'“”‘’").strip()
    return raw if os.name == "nt" else raw.replace("\\", "/")


def resolve_folder(text, base: Path | None = None, shortcuts: bool = True) -> Path:
    """文件夹写法 → 完整路径。可以写完整路径、相对现在存放文件夹的子文件夹，或以“桌面”开头。只算路径，不新建。"""
    raw = _clean_path_text(text)
    if not raw:
        raise SwError("没有写文件夹路径", "INVALID_PATH", "例如 D:\\项目\\减速机")
    parts = re.split(r"[\\/]+", raw)
    short = _shortcut(parts[0]) if shortcuts else None
    p = short.joinpath(*[x for x in parts[1:] if x]) if short else Path(raw).expanduser() if re.match(r"~([\\/]|$)", raw) else Path(raw)
    if p.drive.startswith("\\\\") and not CFG.allow_any_path:
        raise SwError(f"不能直接存到网络路径 {raw}", "PATH_NOT_ALLOWED", "在 SolidWorks 那台电脑上把它映射成盘符（例如 Z:），再写 Z:\\…")
    if not p.is_absolute():
        if p.drive or p.root:
            raise SwError(f"路径不完整：{raw}", "INVALID_PATH", "写上盘符和反斜杠，例如 D:\\项目\\减速机")
        p = (base or save_folder()) / p
    bad = [x for x in p.parts[1:] if x == ".." or _BAD_CHARS.search(x) or x != x.rstrip(" .") or _RESERVED.fullmatch(x)]
    if bad:
        raise SwError(f"文件夹名不能用：{bad}", "INVALID_PATH", "名称里不能有 < > : \" | ? *，不能以空格或点结尾，也不能写 ..")
    return p


def _protected_roots() -> list[Path]:
    env = ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData", "APPDATA", "LOCALAPPDATA")
    roots = [Path(os.environ[k]) for k in env if os.environ.get(k)] if os.name == "nt" else [Path(x) for x in ("/etc", "/usr", "/bin", "/sbin", "/boot")]
    return roots + ([_swmcp_root()] if "_swmcp_root" in globals() else [])


def check_folder_allowed(p: Path) -> None:
    """系统和软件的文件夹里不放零件；默认输出目录总是可以。"""
    if CFG.allow_any_path:
        return
    real = p.resolve()
    if real.is_relative_to(CFG.output_dir.resolve()):
        return
    if CFG.output_dir_only:
        raise SwError("这台电脑的服务设置成只能存到默认输出目录", "PATH_NOT_ALLOWED", f"存到 {CFG.output_dir}，或去掉启动命令里的 --output-dir-only")
    hit = next((r for r in _protected_roots() if real.is_relative_to(r.resolve())), None)
    if hit:
        raise SwError(f"不能存到系统或软件的文件夹：{hit}", "PATH_NOT_ALLOWED", "换一个自己的文件夹，例如 D:\\项目\\减速机")


def ensure_folder(p: Path, probe: bool = False) -> bool:
    """文件夹没有就新建，返回是不是新建的。probe=True 时再试写一个小文件，确认真的能存。"""
    check_folder_allowed(p)
    if p.is_dir():
        made = False
    else:
        if p.exists():
            raise SwError(f"已经有同名的文件，不能建文件夹：{p}", "INVALID_PATH", "换一个文件夹名")
        if p.anchor and not Path(p.anchor).exists():
            raise SwError(f"SolidWorks 那台电脑上没有 {p.anchor}", "FOLDER_NOT_FOUND", "路径是装有 SolidWorks 那台电脑上的，检查盘符或移动硬盘")
        try:
            p.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise SwError(f"建不了文件夹：{p}（{e.strerror or e}）", "FOLDER_NOT_WRITABLE", "换一个文件夹，或检查权限") from e
        made = True
    if probe:
        t = p / f"~swmcp_{os.getpid()}_{time.time_ns()}.tmp"
        try:
            t.write_bytes(b"")
            t.unlink()
        except OSError as e:
            raise SwError(f"文件夹不能写入：{p}（{e.strerror or e}）", "FOLDER_NOT_WRITABLE", "换一个文件夹，或检查权限") from e
    return made


def split_target(filename) -> tuple[str, str]:
    """"D:\\件\\轴.SLDPRT" → ("D:\\件\\", "轴")；"轴" → ("", "轴")。已知的扩展名去掉。"""
    raw = _clean_path_text(filename)
    cut = max(raw.rfind("/"), raw.rfind("\\")) + 1
    folder, leaf = raw[:cut], raw[cut:]
    if re.match(r"[A-Za-z]:", leaf):
        raise SwError(f"路径不完整：{raw}", "INVALID_PATH", "盘符后面要有反斜杠，例如 D:\\项目\\轴")
    if folder and not leaf:
        raise SwError(f"只有文件夹，没有文件名：{raw}", "INVALID_PATH", "后面加上文件名，例如 D:\\项目\\轴")
    q = Path(leaf)
    return folder, q.stem if q.suffix.lower() in KNOWN_SUFFIXES or q.suffix.lower() in (".sldasm", ".slddrw", ".pdf", ".dwg", ".dxf", ".csv") else leaf


def with_folder(rec: dict) -> dict:
    """配方最外层写 "folder"：这个零件存到那个文件夹。没写 save 的自动加上。"""
    if not isinstance(rec, dict) or rec.get("folder") in (None, "") or not isinstance(rec.get("ops"), list):
        return rec
    f, found, ops = str(rec["folder"]), False, []
    for o in rec["ops"]:
        if isinstance(o, dict) and o.get("op") == "save":
            o, found = {**o, "folder": f}, True
        ops.append(o)
    if not found:
        ops.append({"op": "save", "filename": split_target(rec.get("name") or "part")[1], "folder": f, **({"overwrite": True} if rec.get("overwrite") else {})})
    return {**rec, "ops": ops}


def join_save_folder(op: dict) -> None:
    """save 步骤里的 folder 并进 filename。"""
    f = op.pop("folder", None)
    if f not in (None, ""):
        folder, leaf = split_target(op["filename"])
        base = resolve_folder(f)
        op["filename"] = str((resolve_folder(folder, base) if folder else base) / leaf)


def keep_old_copy(path: Path) -> None:
    """要覆盖默认输出目录以外的文件，而且不是这次启动后自己写的：先备份一份。"""
    key = os.path.normcase(str(path))
    if key in WRITTEN or not path.is_file() or path.resolve().is_relative_to(CFG.output_dir.resolve()):
        return
    d = CFG.output_dir / "backups"
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"{path.stem}_{time.strftime('%Y%m%d_%H%M%S')}{path.suffix}"
    shutil.copyfile(path, dst)
    shutil.copystat(path, dst)
    SAVE["backups"].append(str(dst))


def set_save_folder(p: Path | None, remember: bool = False) -> None:
    """改存放文件夹；p=None 恢复默认。remember=True 时服务重启后仍然有效。"""
    SAVE["folder"] = p
    f = CFG.output_dir / _SETTINGS_NAME
    if remember and p is not None:
        f.write_text(json.dumps({"folder": str(p)}, ensure_ascii=False), encoding="utf-8")
    elif f.is_file():                                        # 换了或恢复默认，旧的记录不能留着
        f.unlink()


def load_save_folder() -> str | None:
    """启动时读回上次记住的文件夹；读不到或已经不在就用默认，返回说明。"""
    f = CFG.output_dir / _SETTINGS_NAME
    if not f.is_file():
        return None
    try:
        p = resolve_folder(json.loads(f.read_text(encoding="utf-8"))["folder"])
        check_folder_allowed(p)
        if not p.is_dir():
            return f"上次记住的存放文件夹不在了：{p}，先存到默认位置"
        SAVE["folder"] = p
        return f"新文件存到：{p}"
    except Exception as e:  # noqa: BLE001
        return f"上次记住的存放文件夹读不出来：{e}"
