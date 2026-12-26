# -*- coding: utf-8 -*-
# 【基础】检查 swmcp 里有没有混进旧版本的文件
# 新旧文件混在一起会重复加载，功能会乱，所以发现后直接停下并写明怎么处理。
OLD_MODULE_FILES = (
    "12_industrial/90_session_v3_class.py",
    "90_plugins/89_v36_reference.py",
    "90_plugins/90_v38_assembly.py",
    "90_plugins/91_v38_modeling.py",
    "90_plugins/92_v38_inspect.py",
    "90_plugins/93_v38_files.py",
    "90_plugins/95_v38_verify.py",
    "90_plugins/96_v38_reference.py",
    "90_plugins/97_v39_modeling.py",
    "90_plugins/98_v39_inspect.py",
    "90_plugins/99_v39_verify.py",
    "90_plugins/9A_v310_verify.py",
)


def leftover_files(root) -> list:
    return [f for f in OLD_MODULE_FILES if (root / f).is_file()]


if "_swmcp_root" in globals():          # 合并成单文件时没有 swmcp 文件夹，不用查
    _left = leftover_files(_swmcp_root())
    if _left:
        raise SystemExit("swmcp 文件夹里混有旧版本的文件，服务没有启动。\n"
                         "请先删除整个 swmcp 文件夹，再放入新的 swmcp 文件夹。\n多余的旧文件：\n  " + "\n  ".join(_left))
