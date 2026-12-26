# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【建模操作执行器 Builder（草图、拉伸、圆角、外观……每类一个文件）】Builder 核心：逐步执行与计时
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
class _BuilderCore:  # [模块化]
    """Builder 核心：初始化、逐步执行、日志"""  # [模块化]

    def __init__(self, sess: "SwSession", model, ctx: PartCtx, logs: list[str]):
        self.sess, self.model, self.ctx, self.logs = sess, model, ctx, logs
        self.app = sess.app
        self.saved: list[dict] = []
        self.warnings: list[str] = []
        self.timing: list[dict] = []

    def log(self, msg):
        self.logs.append(msg)
        log.info(msg)

    def run(self, ops: list[dict]):
        done = []
        for i, op in enumerate(ops):
            t0 = time.time()
            where = (getattr(ops, "where", None) or [None] * len(ops))[i]   # [V3.10] 用户配方里的第几步
            try:
                getattr(self, "op_" + op["op"])(op)
            except Exception as e:
                ms = int((time.time() - t0) * 1000)
                msg = str(e) if isinstance(e, SwError) else err_text(e)
                if op.get("optional"):
                    try_call(self.model, "ClearSelection2", True)
                    self.warnings.append(f"#{i} {op['op']} {op.get('id', '')} 已跳过：{msg}")
                    self.log(f"[{i + 1}/{len(ops)}] {op['op']} 失败，optional 已跳过：{msg}")
                    self.timing.append({"step": i, "op": op["op"], "ms": ms, "skipped": True})
                    continue
                if isinstance(e, SwError):
                    e.extra.update(failed_step=i, step=where, failed_op=op, completed_steps=done, logs=self.logs,
                                   warnings=self.warnings)
                    raise
                raise SwError(f"第 {i} 步 {op['op']} 出错：{msg}", "COM_ERROR",
                              "查看 failed_op 与日志；必要时调整参数后重试",
                              failed_step=i, step=where, failed_op=op, completed_steps=done, logs=self.logs,
                              trace=traceback.format_exc()[-1500:]) from e
            ms = int((time.time() - t0) * 1000)
            self.timing.append({"step": i, "op": op["op"], "ms": ms})
            if op["op"] != "save":
                self.ctx.ops.append(op)
                if op.get("id"):
                    self.ctx.ids.add(op["id"])
            done.append(f"#{i} {op['op']} {op.get('id', '')}".strip())
            self.log(f"[{i + 1}/{len(ops)}] {op['op']} {op.get('id', '')} 完成 ({ms} ms)")
        return done

    def _name(self, f, op) -> str:
        name = rename_feature(f, op.get("id") or "")
        if op.get("id"):
            self.ctx.features[op["id"]] = name
        return name

    def _feature_by_id(self, ref):
        ref = str(ref)
        return find_feature(self.model, self.ctx.features.get(ref) or self.ctx.sketches.get(ref) or ref)
