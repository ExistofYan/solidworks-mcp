# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【基础：导入、可选依赖、常量、配置、错误码、数学工具、插件接口】BMP 转 PNG（截图用）
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
# --------------------------------------------------------------------------
# BMP -> PNG (pure Python, no Pillow)
# --------------------------------------------------------------------------
def bmp_to_png(data: bytes) -> bytes:
    if data[:2] != b"BM":
        raise ValueError("不是 BMP 文件")
    off = struct.unpack_from("<I", data, 10)[0]
    w, h = struct.unpack_from("<ii", data, 18)
    bpp = struct.unpack_from("<H", data, 28)[0]
    comp = struct.unpack_from("<I", data, 30)[0]
    if bpp not in (24, 32) or comp not in (0, 3):
        raise ValueError(f"不支持的 BMP 格式 bpp={bpp} comp={comp}")
    top_down = h < 0
    h = abs(h)
    bpr = bpp // 8
    stride = (w * bpr + 3) & ~3
    rows = []
    for y in range(h):
        sy = y if top_down else h - 1 - y
        start = off + sy * stride
        row = data[start:start + w * bpr]
        rgb = bytearray(w * 3)
        rgb[0::3] = row[2::bpr]
        rgb[1::3] = row[1::bpr]
        rgb[2::3] = row[0::bpr]
        rows.append(b"\x00" + bytes(rgb))

    def chunk(tag, payload):
        c = struct.pack(">I", len(payload)) + tag + payload
        return c + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 6))
            + chunk(b"IEND", b""))
