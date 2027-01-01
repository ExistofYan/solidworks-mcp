# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【服务：HTTP 鉴权、日志、自测、main 入口】HTTP：口令与 IP 白名单、建服务
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# HTTP: auth + IP allowlist
# --------------------------------------------------------------------------
def _is_loopback(host: str) -> bool:
    if host in ("localhost",):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class Guard:
    """ASGI middleware: Bearer token (or X-API-Key) + IP allowlist; /health needs no auth."""

    def __init__(self, app, token: str | None, nets: list):
        self.app, self.token, self.nets = app, token, nets

    async def _deny(self, send, status, body, headers=()):
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"text/plain; charset=utf-8"), *headers]})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            ip = (scope.get("client") or ("", 0))[0]
            if scope.get("path") == "/health":
                return await self._deny(send, 200, b"ok")
            if self.nets:
                try:
                    allowed = any(ipaddress.ip_address(ip) in n for n in self.nets)
                except ValueError:
                    allowed = False
                if not allowed:
                    log.warning("拒绝来自 %s 的请求（不在白名单）", ip)
                    return await self._deny(send, 403, b"forbidden")
            if self.token:
                hdrs = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
                auth = hdrs.get("authorization", "")
                key = hdrs.get("x-api-key", "")
                ok = hmac.compare_digest(auth.encode(), f"Bearer {self.token}".encode()) or \
                    (key and hmac.compare_digest(key.encode(), self.token.encode()))
                if not ok:
                    log.warning("拒绝来自 %s 的请求（Token 不正确）", ip)
                    return await self._deny(send, 401, b"unauthorized", [(b"www-authenticate", b"Bearer")])
        await self.app(scope, receive, send)


def _local_ipv4s() -> list[str]:
    import socket
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:   # the address used for outbound traffic (no packet is sent for UDP connect)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sk:
            sk.connect(("192.168.1.1", 9))
            ips.add(sk.getsockname()[0])
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith(("127.", "169.254.")))


def _transport_security(host: str, extra_hosts: list[str]):
    try:
        from mcp.server.transport_security import TransportSecuritySettings
    except Exception:
        return None
    if host in ("0.0.0.0", "::"):
        return TransportSecuritySettings(enable_dns_rebinding_protection=False)
    hosts = ["127.0.0.1:*", "localhost:*", "[::1]:*", f"{host}:*"] + [f"{h}:*" for h in extra_hosts]
    hosts = list(dict.fromkeys(hosts))
    return TransportSecuritySettings(enable_dns_rebinding_protection=True, allowed_hosts=hosts,
                                     allowed_origins=[f"http://{h}" for h in hosts])


def make_server(host: str, port: int, ts):
    kwargs = {"instructions": INSTRUCTIONS}
    if SDK_FLAVOR == "v1":
        for extra in ({"host": host, "port": port, "transport_security": ts}, {"host": host, "port": port}, {}):
            try:
                return MCPServerCls("SolidWorks2024", **kwargs, **{k: v for k, v in extra.items() if v is not None})
            except TypeError:
                continue
    try:
        return MCPServerCls("SolidWorks2024", **kwargs)
    except TypeError:
        return MCPServerCls("SolidWorks2024")


def register_tools(mcp):
    for fn in TOOLS:
        mcp.tool()(lean_tool(fn))                             # [V3.16] 短说明、不带缩进的返回
    slim_schemas(mcp)


def serve_http(mcp, args, ts, token, nets):
    import uvicorn
    path = "/mcp"
    if SDK_FLAVOR == "v2":
        if args.transport == "sse":
            app = mcp.sse_app(transport_security=ts, host=args.host)
            path = "/sse"
        else:
            # [V3.6.1] 无会话模式：每个请求独立处理，不认会话号。
            # 有会话时，服务重启或闲置 30 分钟后旧会话号失效，客户端会一直报 “Session not found”。
            app = mcp.streamable_http_app(streamable_http_path=path, transport_security=ts, host=args.host,
                                          stateless_http=True)
    else:
        if args.transport == "sse":
            app = mcp.sse_app()
            path = "/sse"
        else:
            try:
                mcp.settings.stateless_http = True   # [V3.6.1] 同上，旧版 SDK 的写法
            except Exception as e:  # noqa: BLE001
                log.warning("当前 SDK 不支持无会话模式，服务重启后客户端需要重新连接：%s", e)
            app = mcp.streamable_http_app()
    log.info("MCP 服务地址：http://%s:%d%s  （Token：%s，IP 白名单：%s）", args.host, args.port, path,
             "已启用" if token else "未启用", ", ".join(map(str, nets)) or "不限")
    uvicorn.run(Guard(app, token, nets), host=args.host, port=args.port, log_level="info")
