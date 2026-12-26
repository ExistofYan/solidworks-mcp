# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【运行时：弹窗守护、COM 工作线程】弹窗守护
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# V3.1 dialog guard: auto-handle SolidWorks dialogs on the whitelist only, so nobody has to click OK by hand
# --------------------------------------------------------------------------
DIALOG_RULES = [
    ("欢迎使用 SOLIDWORKS", "close"), ("Welcome to SOLIDWORKS", "close"),
    ("单位和尺寸标准", "ok"), ("Units and Dimension Standard", "ok"),
]
OK_TEXTS = {"确定", "ok", "&ok", "确定(&o)", "确定(o)"}


def parse_dismiss_rules(spec: str) -> list[tuple[str, str]]:
    """'标题A=ok;标题B=close' -> [(title, action)]"""
    out = []
    for part in str(spec or "").split(";"):
        if not part.strip():
            continue
        title, _, act = part.partition("=")
        act = (act or "ok").strip().lower()
        if act not in ("ok", "close"):
            raise ValueError(f"--auto-dismiss 动作只能是 ok 或 close：{part}")
        out.append((title.strip(), act))
    return out


def window_process(hwnd) -> str:
    """[V3.8 修正] 窗口所属程序的完整路径。以前用 win32process，但打包好的 exe 里没有这个模块，守护一直不起作用；改用系统自带接口。"""
    import ctypes
    from ctypes import wintypes
    user, kern = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    kern.OpenProcess.argtypes, kern.OpenProcess.restype = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE
    kern.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kern.CloseHandle.argtypes = [wintypes.HANDLE]
    pid = wintypes.DWORD()
    user.GetWindowThreadProcessId(int(hwnd), ctypes.byref(pid))
    h = kern.OpenProcess(0x1000, False, pid.value)           # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        raise OSError(ctypes.get_last_error(), "OpenProcess 失败")
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if not kern.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            raise OSError(ctypes.get_last_error(), "QueryFullProcessImageName 失败")
        return buf.value
    finally:
        kern.CloseHandle(h)


def main_window_state(app) -> dict:
    """[V3.8] 拿 SolidWorks 主窗口试一次：守护能不能认出它。"""
    try:
        h = int(call(call(app, "Frame"), "GetHWnd"))
        return {"recognizes_solidworks": "sldworks" in os.path.basename(window_process(h)).lower()}
    except Exception as e:  # noqa: BLE001
        return {"recognizes_solidworks": False, "problem": err_text(e)[:160]}


def sw_dialogs(is_sw=None) -> list[dict]:
    """[V3.8] SolidWorks 当前弹出的对话框：标题和正文。只读，不点任何按钮。"""
    import win32gui
    if is_sw is None:
        is_sw = lambda h: "sldworks" in os.path.basename(window_process(h)).lower()
    tops, out = [], []

    def cb(hwnd, _):
        try:
            if win32gui.IsWindowVisible(hwnd) and win32gui.GetClassName(hwnd) == "#32770":
                tops.append(hwnd)
        except Exception:
            pass
        return True
    win32gui.EnumWindows(cb, None)
    for hwnd in tops:
        try:
            if not is_sw(hwnd):
                continue
            texts = []

            def child(c, _):
                try:
                    t = win32gui.GetWindowText(c).strip()
                    if t and t not in texts:
                        texts.append(t)
                except Exception:
                    pass
                return True
            try:
                win32gui.EnumChildWindows(hwnd, child, None)
            except Exception:
                pass
            out.append({"title": win32gui.GetWindowText(hwnd), "text": " | ".join(texts)[:400]})
        except Exception:
            continue
    return out


class DialogGuard(threading.Thread):
    def __init__(self, rules):
        super().__init__(name="sw-dialog-guard", daemon=True)
        self.rules = [(t.lower(), a) for t, a in rules if a in ("ok", "close")]
        self.events: list[dict] = []
        self.handled: dict[int, float] = {}
        self.stop_flag = False
        self.problem: str | None = None      # [V3.8] 守护自己出错时写在这里，server_status 会显示

    def _is_sw(self, hwnd) -> bool:
        try:
            return "sldworks" in os.path.basename(window_process(hwnd)).lower()
        except Exception as e:  # noqa: BLE001
            self.problem = f"读不到窗口所属程序：{err_text(e)[:120]}"
            return False

    def _press_ok(self, hwnd) -> bool:
        import win32con
        import win32gui
        buttons = []

        def cb(child, _):
            try:
                if win32gui.GetClassName(child).lower() == "button" and \
                        win32gui.GetWindowText(child).replace(" ", "").lower() in OK_TEXTS:
                    buttons.append(child)
            except Exception:
                pass
            return True
        try:
            win32gui.EnumChildWindows(hwnd, cb, None)
        except Exception:
            pass
        if buttons:
            win32gui.PostMessage(buttons[0], win32con.BM_CLICK, 0, 0)
            return True
        win32gui.PostMessage(hwnd, win32con.WM_COMMAND, win32con.IDOK, 0)
        return True

    def scan_once(self):
        import win32con
        import win32gui
        found = []

        def cb(hwnd, _):
            try:
                if win32gui.IsWindowVisible(hwnd):
                    title = win32gui.GetWindowText(hwnd)
                    if title:
                        found.append((hwnd, title))
            except Exception:
                pass
            return True
        win32gui.EnumWindows(cb, None)
        now = time.time()
        for hwnd, title in found:
            tl = title.lower()
            action = next((a for t, a in self.rules if t and t in tl), None)
            if not action or now - self.handled.get(hwnd, 0) < 3 or not self._is_sw(hwnd):
                continue
            if action == "close_if_sw_main":
                continue
            self.handled[hwnd] = now
            if action == "ok":
                self._press_ok(hwnd)
            else:
                win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            ev = {"time": time.strftime("%H:%M:%S"), "title": title, "action": action}
            self.events = (self.events + [ev])[-20:]
            log.info("对话框守护：%s → %s", title, action)

    def run(self):
        while not self.stop_flag:
            try:
                self.scan_once()
            except Exception as e:  # noqa: BLE001
                self.problem = f"扫描窗口出错：{err_text(e)[:120]}"
                log.debug("对话框守护扫描出错：%s", e)
            time.sleep(1.0)


GUARD: DialogGuard | None = None
