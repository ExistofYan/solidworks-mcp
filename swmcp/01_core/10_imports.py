# -*- coding: utf-8 -*-
# pyright: reportUndefinedVariable=false, reportAttributeAccessIssue=false
# ruff: noqa: F821, E402
# 【基础：导入、可选依赖、常量、配置、错误码、数学工具、插件接口】标准库导入与版本号
# 本文件由入口 sw_mcp_server.py 按“文件夹序号 → 文件名”顺序加载，所有文件共用同一个命名空间，
# 所以可以直接使用其他文件里定义的函数和常量（编辑器提示“未定义”属正常，不影响运行）。
# ---- 以上为模块说明 ----
from __future__ import annotations

import argparse
import asyncio
import concurrent.futures as cf
import copy
import csv
import fnmatch
import hashlib
import hmac
import ipaddress
import json
import logging
import logging.handlers
import math
import os
import queue
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import traceback
import zlib
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable

__version__ = "3.16.0"
