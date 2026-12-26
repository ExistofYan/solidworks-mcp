# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【服务：HTTP 鉴权、日志、自测、main 入口】命令行入口 main
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description="SolidWorks 自然语言建模 MCP 服务")
    ap.add_argument("--transport", choices=["stdio", "streamable-http", "sse"], default="streamable-http")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--lan-test", action="store_true", help="等价于 --host 192.168.1.10")
    ap.add_argument("--token", default=None, help="可选访问密码；不设则不校验")
    ap.add_argument("--allow-ip", action="append", default=[], help="允许的来源 IP 或网段，可多次指定")
    ap.add_argument("--allowed-host", action="append", default=[], help="额外允许的 Host 头（如机器名）")
    ap.add_argument("--output-dir", default=None)
    ap.add_argument("--template", default=None, help="零件模板 .prtdot 路径")
    ap.add_argument("--job-timeout", type=float, default=300.0)
    ap.add_argument("--allow-any-path", action="store_true", help="系统文件夹和网络路径（\\\\服务器\\共享）也允许保存")
    ap.add_argument("--output-dir-only", action="store_true", help="只允许保存到默认输出目录，不能指定别的文件夹")
    ap.add_argument("--no-prestart", action="store_true", help="启动时不预热 SolidWorks")
    ap.add_argument("--no-fast-mode", action="store_true", help="建模时不关闭界面刷新（排查问题用）")
    ap.add_argument("--no-dialog-guard", action="store_true", help="不自动处理 SolidWorks 启动/新建时的对话框")
    ap.add_argument("--sheet-format-dir", default=None, help="公司图纸格式（.slddrt）目录，出图时优先使用")
    ap.add_argument("--appearance-dir", action="append", default=[],
                    help="额外的外观（.p2m）/场景（.p2s）库目录，可多次指定，优先于 SolidWorks 自带库")
    ap.add_argument("--no-auto-appearance", action="store_true", help="有材料时不自动配外观")
    ap.add_argument("--preview-quality", default="normal", choices=["off", "draft", "normal", "high", "ultra"],
                    help="预览截图前的曲面显示精度（同时打开 RealView），off 为不改")
    ap.add_argument("--thread-style", default="auto", choices=["auto", "ring", "cosmetic", "none"],
                    help="螺纹默认画法：auto 环槽牙+装饰螺纹线；cosmetic 只画装饰螺纹线（最快）；none 光孔")
    ap.add_argument("--auto-dismiss", default="", help="追加自动处理的对话框，如 \"标题A=ok;标题B=close\"")
    ap.add_argument("--full-results", action="store_true", help="返回完整的步骤记录和特征清单（默认精简，省 AI 阅读时间）")
    ap.add_argument("--log-level", default="INFO")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--acceptance", action="store_true", help="现场一键验收：两个夹具、基准整机、重复/局部修改/中断恢复、DETAIL、反例，结果自动打包")
    ap.add_argument("--acceptance-repeat", type=int, default=1, help="重复生成和局部修改各跑几次（1~3，取中位数）")
    ap.add_argument("--acceptance-params", default=None, help="基准参数 .json 文件，例如 基准样机参数_CSF-20-100-2UH.json")
    ap.add_argument("--acceptance-regress", action="store_true", help="再加跑一个不同速比和一个不同尺寸")
    ap.add_argument("--verify", action="store_true", help="现场验证：用自建的小零件逐项调用工具，和算好的答案比较，结果写到输出目录 verify 文件夹")
    ap.add_argument("--verify-only", default=None, help="只跑指定项目，逗号分隔，例如 dimension,assembly")
    args = ap.parse_args(argv)
    try:                                  # [V3.8 修正] 输出重定向到文件时按系统编码写，遇到写不出的字符用 ? 代替，不要中断
        sys.stdout.reconfigure(errors="replace")
    except Exception:  # noqa: BLE001
        pass

    if args.selftest:
        sys.exit(selftest())

    if args.output_dir:
        CFG.output_dir = Path(args.output_dir).expanduser()
    CFG.template = args.template
    CFG.job_timeout = args.job_timeout
    CFG.allow_any_path = args.allow_any_path
    CFG.output_dir_only = args.output_dir_only
    CFG.transport = args.transport
    CFG.fast_mode = not args.no_fast_mode
    CFG.sheet_format_dir = args.sheet_format_dir
    CFG.appearance_dirs = list(args.appearance_dir or [])
    CFG.thread_style = args.thread_style
    CFG.full_results = args.full_results
    CFG.auto_appearance = not args.no_auto_appearance
    CFG.preview_quality = None if args.preview_quality == "off" else args.preview_quality
    if args.lan_test:
        args.host = "192.168.1.10"
    CFG.output_dir.mkdir(parents=True, exist_ok=True)
    setup_logging(args.log_level.upper())

    if MCPServerCls is None:
        log.error("未安装 mcp：pip install \"mcp[cli]\"")
        sys.exit(2)
    if not HAVE_COM:
        log.warning("未检测到 pywin32/Windows：服务可启动，但所有建模工具都会返回 SW_CONNECT_FAILED")

    token = args.token or os.environ.get("SW_MCP_TOKEN")
    nets = []
    for s in args.allow_ip:
        try:
            nets.append(ipaddress.ip_network(s, strict=False))
        except ValueError:
            log.error("无效的 --allow-ip：%s", s)
            sys.exit(2)
    if args.transport != "stdio" and not _is_loopback(args.host) and not token:
        log.warning("正在无密码监听 %s：同一局域网内的电脑都可以调用本服务", args.host)
    if args.transport != "stdio" and args.host in ("0.0.0.0", "::"):
        ips = _local_ipv4s()
        log.info("其他电脑可用以下地址连接：%s",
                 "  ".join(f"http://{ip}:{args.port}/mcp" for ip in ips) or "（未检测到局域网 IP，请用 ipconfig 查看）")
    if getattr(sys, "frozen", False):
        log.info("SolidWorks MCP 服务 %s（exe 版）输出目录：%s", __version__, CFG.output_dir)

    ts = _transport_security(args.host, args.allowed_host) if args.transport != "stdio" else None
    mcp = make_server(args.host, args.port, ts)
    register_tools(mcp)
    WORKER.start()
    global GUARD
    if HAVE_COM and os.name == "nt" and not args.no_dialog_guard:
        try:
            GUARD = DialogGuard(DIALOG_RULES + parse_dismiss_rules(args.auto_dismiss))
            GUARD.start()
            log.info("对话框守护已启动（白名单 %d 条）", len(GUARD.rules))
        except Exception as e:  # noqa: BLE001
            log.warning("对话框守护启动失败：%s", e)
    if args.verify or args.verify_only:
        sys.exit(verify_cli(args.verify_only))
    if args.acceptance:
        sys.exit(acceptance_cli(args.acceptance_params, args.acceptance_repeat, args.acceptance_regress))
    if HAVE_COM and not args.no_prestart:
        WORKER.submit_bg(SESSION.prewarm, "prewarm")
    note = load_save_folder()                               # [V3.12]
    if note:
        log.info(note)
    log.info("sw_mcp_server %s 启动（SDK %s，传输 %s，输出目录 %s）", __version__, SDK_FLAVOR,
             args.transport, CFG.output_dir)
    if args.transport == "stdio":
        mcp.run(transport="stdio")
    else:
        try:
            serve_http(mcp, args, ts, token, nets)
        except ImportError:
            log.warning("缺少 uvicorn，改用 SDK 自带的 HTTP 启动（无 Token 校验）")
            if token or nets:
                log.error("需要 Token/白名单时必须安装 uvicorn：pip install uvicorn")
                sys.exit(2)
            mcp.run(transport=args.transport)
