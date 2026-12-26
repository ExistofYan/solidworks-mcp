# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【运行时：弹窗守护、COM 工作线程】COM 工作线程与全局会话
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# COM worker thread: every SolidWorks call runs serially on one STA thread
# --------------------------------------------------------------------------
class ComWorker:
    def __init__(self):
        self.q: queue.Queue | None = None
        self.thread: threading.Thread | None = None
        self.current: tuple[str, float] | None = None
        self.lock = threading.Lock()

    def start(self):
        with self.lock:
            self.q = queue.Queue()
            q = self.q
            self.thread = threading.Thread(target=self._loop, args=(q,), name="sw-com-worker", daemon=True)
            self.thread.start()

    def _loop(self, q: queue.Queue):
        if HAVE_COM:
            pythoncom.CoInitialize()
        try:
            while True:
                item = q.get()
                if item is None:
                    break
                fn, fut, name = item
                if not fut.set_running_or_notify_cancel():
                    continue
                self.current = (name, time.time())
                try:
                    fut.set_result(fn())
                except BaseException as e:  # noqa: BLE001
                    fut.set_exception(e)
                finally:
                    self.current = None
        finally:
            if HAVE_COM:
                pythoncom.CoUninitialize()

    def _check_stuck(self, timeout: float):
        cur = self.current
        if cur and time.time() - cur[1] > 2 * timeout:
            log.error("任务 %s 已运行 %.0fs，判定卡死，启用新的工作线程", cur[0], time.time() - cur[1])
            old = self.q
            SESSION.app = None  # COM objects from the old apartment are unusable
            self.start()
            if old is not None:
                old.put(None)

    async def run(self, fn: Callable, name: str, timeout: float):
        if self.thread is None:
            self.start()
        self._check_stuck(timeout)
        fut: cf.Future = cf.Future()
        self.q.put((fn, fut, name))
        w = asyncio.wrap_future(fut)
        t0 = time.time()                                    # [V3.11] AI 同时发来几个调用时会排队：排队的时间不算超时
        while not (fut.running() or fut.done()) and time.time() - t0 < 3 * timeout:
            await asyncio.wait({w}, timeout=0.2)
        return await asyncio.wait_for(w, timeout)

    def submit_bg(self, fn: Callable, name: str):
        if self.thread is None:
            self.start()
        fut: cf.Future = cf.Future()

        def done(f):
            if f.exception() is not None:
                log.warning("后台任务 %s 失败：%s", name, f.exception())
        fut.add_done_callback(done)
        self.q.put((fn, fut, name))
        return fut

    def status(self) -> dict:
        cur = self.current
        return {"busy": bool(cur), "job": cur[0] if cur else None,
                "elapsed_s": round(time.time() - cur[1], 1) if cur else None,
                "queued": self.q.qsize() if self.q else 0}


WORKER = ComWorker()
SESSION = SwSessionV3()


async def _job(name: str, fn: Callable, timeout: float | None = None):
    if onsite_running() and threading.current_thread() is not ONSITE["thread"] and name != "server_status":
        return onsite_busy()                                 # [V3.14] 现场验证时别的调用会换掉当前文档，先挡住
    t0 = time.time()
    clock_start()                                           # [V3.10] AI 用时和 SolidWorks 用时分开记
    r = await _run_job(name, fn, timeout)
    clock_stop(name, time.time() - t0)
    note_tool(name, time.time() - t0, r)                    # [V3.9] 会话统计，见 server_status(detail=true)
    return r


async def _run_job(name: str, fn: Callable, timeout: float | None = None):
    t = timeout or CFG.job_timeout
    try:
        return await WORKER.run(fn, name, t)
    except asyncio.TimeoutError:
        try:
            dlg = sw_dialogs() if HAVE_COM and os.name == "nt" else []
        except Exception:  # noqa: BLE001
            dlg = []
        return {"success": False, "code": "TIMEOUT", "error": f"任务 {name} 超过 {t:.0f}s 未完成", "open_dialogs": dlg,
                "hint": "SolidWorks 可能弹出了对话框或卡死：请查看 SolidWorks 窗口；必要时经用户同意后调用 restart_solidworks(confirm=true)"}
    except SwError as e:
        return e.to_dict()
    except Exception as e:  # noqa: BLE001
        log.exception("工具 %s 出错", name)
        return {"success": False, "code": "COM_ERROR", "error": err_text(e),
                "hint": "查看服务端日志；若反复出现可重启 SolidWorks", "trace": traceback.format_exc()[-1500:]}
