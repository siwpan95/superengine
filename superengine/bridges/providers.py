# -*- coding: utf-8 -*-
"""三仓 provider 的取用口（**必须放在 bridges/ 之内**）。

为什么单独一个文件：门禁④（``visualgate``）需要在**不装配 cordis** 的前提下
拿到 worldbuilder 的 ``bridge`` 模块——门禁要能在干净 CI 上单独跑，不能为了
一个哈希校验就把整棵装配树拉起来。

但「只有 ``bridges/`` 可以 import 三仓」是本仓的硬纪律（``tests/test_no_cross_import``
连运行期 ``import_bridge`` 一起扫）。所以把 ``import_bridge`` 的调用收在这里，
``visualgate`` 只 import 本模块 —— 纪律与可测性都不破。

本模块**不 import cordis**：取的是各仓的 ``bridge`` 友好接口模块，不是 Service。
要挂到 cordis 上的那份在 ``worldbuilder_bridge.py`` 里。
"""

from __future__ import annotations

from .._locate import import_bridge

__all__ = ["worldbuilder", "tdworld", "anengine"]

#: 函数名 → ``_locate.REPO_PACKAGES`` 里的仓名（仓名含连字符，做函数名不合适）
def worldbuilder():
    """worldbuilder 的 ``bridge`` 模块（纯 numpy，无 GL）。"""
    return import_bridge("worldbuilder")


def tdworld():
    """3dworld（仓名 ``3dworld``）的 ``bridge`` 模块。"""
    return import_bridge("3dworld")


def anengine():
    """an-engine（仓名 ``an-engine``）的 ``bridge`` 模块。"""
    return import_bridge("an-engine")
