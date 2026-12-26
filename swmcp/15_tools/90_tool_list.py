# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【MCP 工具（44 个）】工具清单 TOOLS
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
TOOLS = [server_status, open_solidworks, restart_solidworks, new_part, build_part, apply_operations,
         create_standard_part, get_recipe_reference, get_model_info, query_geometry, list_dimensions,
         set_dimension, set_material, undo, delete_feature, screenshot, save_part, export_part,
         get_part_recipe, list_documents, close_document,
         tolerance_lookup, open_document, find_dimensions, set_dimensions, equations, configurations,
         suppress_features, properties, save_document, create_assembly, add_mates, list_components,
         check_interference, create_drawing, set_tolerances, export_bom, find_files, batch_process,
         reducer_design, build_reducer, set_appearance, render_view, list_appearances]
