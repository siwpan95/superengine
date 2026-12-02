# -*- coding: utf-8 -*-
"""门禁④：**视觉基线** —— 「同一 seed 必须渲染出同一份数据层像素」。

为什么需要第四道门禁
--------------------
前三道门禁（entry 白名单 / 装配前手工 import / 终态 ACTIVE）治的都是
**装配期**的静默失败。它们管不到另一种更常见的情况：

    worldbuilder 改了水文阈值 → 河流少了两条 → worldspec 目录仍然合法 →
    3dworld 照单收下 → an-engine 的 MapGraph 少了几条边 → 没人报错。

`validate(worldspec)` 只能证明"文件齐、形状对"，证明不了"画出来还是原来那个样子"。
本模块把后者变成一条可判的断言：拿基线签名（由 ``worldbuilder`` 的
``visual_snapshot`` 产出）与**现场重算**的签名逐字段比对。

三条纪律（都来自实测）
----------------------
1. **只比数据层**。像素哈希不得包含图例/文字——字体栅格化跨机器不一致，
   并进去会让基线换台机器就全线飘红。
2. **raster 与 vectors 分开报**。``raster`` 变 = 配色/分类变了；
   ``vectors`` 变 = 河流/路网/POI 挪了。混成一个哈希只能告诉你"变了"，说不出"变了什么"。
3. **失败绝不自动更新基线**。``--record`` 必须由人显式触发；自动回写等于
   把"回归"变成"期望值跟着实现走"，门禁就废了。

本模块**不需要装配**：只走 ``worldbuilder.bridge`` 的纯 numpy 签名路径，
无 GL、无 Pillow、无 cordis，CI 上直接可跑。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .bridges.providers import worldbuilder as _worldbuilder_provider

__all__ = ["world_from_spec", "load_baseline", "pick_entry",
           "visual_signature_of", "check_spec", "record_spec"]

#: 参与比对的字段（顺序即报错顺序）
_FIELDS = ("raster", "vectors", "cell", "kind")


def world_from_spec(loaded: Dict[str, Any]) -> Dict[str, Any]:
    """``worldspec`` 读回的 dict → ``view`` 认得的 world dict。

    唯一的坑是键名不一致：worldspec 的路网叫 ``graph``（与它落盘的文件名
    ``graph.json`` 对齐），而表现层沿用地形生成时的 ``roads``。这里做一次
    改名，**不改任何一方的既有契约**。
    """
    world = dict(loaded)
    if "graph" in world and "roads" not in world:
        world["roads"] = world.pop("graph")
    return world


def load_baseline(path) -> Dict[str, Any]:
    """读基线 JSON（``{"raster":...}`` 单条，或 ``{"7": {...}}`` 按 seed 索引）。"""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"基线文件不存在：{p}")
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data:
        raise ValueError(f"基线文件为空或不是对象：{p}")
    return data


def pick_entry(baseline: Dict[str, Any], seed: Any) -> Dict[str, Any]:
    """从基线里取出与 ``seed`` 对应的那一条。

    支持两种形态：单条签名（整份基线就是一条，``record_spec`` 会带 ``_seed``），
    或 ``{seed: 签名}`` 的映射。两种都认不出来就报错——不做"随便挑一条"的兜底，
    那会让错 seed 静默通过。

    **单条形态也要校验 ``_seed``**：基线是为 seed=7 录的，拿 seed=8 来比，
    因为两者本来就不同，差异会被误读成"算法回归"。老基线没有 ``_seed`` 时
    只能放行（无据可查），这是唯一的例外。
    """
    if "raster" in baseline:
        recorded = baseline.get("_seed")
        if recorded is not None and str(recorded) != str(seed):
            raise KeyError(
                f"基线是为 seed={recorded!r} 录的，现场是 seed={seed!r}——"
                f"请用对应 seed 的基线，或 --record 重新录"
            )
        return baseline
    key = str(seed)
    if key in baseline:
        return baseline[key]
    raise KeyError(
        f"基线里没有 seed={key!r} 的记录（现有：{', '.join(sorted(baseline)[:8])}）"
    )


def visual_signature_of(spec_dir, *, provider: Optional[Any] = None,
                        kind: Optional[str] = None,
                        cell: Optional[int] = None) -> Dict[str, Any]:
    """读 worldspec 目录 → 现场重算的签名。"""
    mod = provider if provider is not None else _worldbuilder_provider()
    loaded = mod.load(spec_dir)
    world = world_from_spec(loaded)
    kw = {}
    if kind is not None:
        kw["kind"] = kind
    if cell is not None:
        kw["cell"] = cell
    return mod.visual_signature(world, **kw)


def check_spec(spec_dir, baseline_path, *, provider: Optional[Any] = None,
               kind: Optional[str] = None, cell: Optional[int] = None) -> List[str]:
    """比对一份 worldspec 目录与基线；返回问题清单（空 = 通过）。

    ``kind``/``cell`` 缺省时取基线里记录的值——这样"改渲染参数"也会被当成
    变更报出来，而不是静默套用新默认值。
    """
    baseline = load_baseline(baseline_path)
    mod = provider if provider is not None else _worldbuilder_provider()
    meta = mod.meta(spec_dir)
    expected = pick_entry(baseline, meta.get("seed"))

    kind = kind if kind is not None else expected.get("kind", "climate")
    cell = cell if cell is not None else expected.get("cell")
    actual = visual_signature_of(spec_dir, provider=mod, kind=kind, cell=cell)

    problems: List[str] = []
    for field in _FIELDS:
        want, got = expected.get(field), actual.get(field)
        if want != got:
            problems.append(f"{field} 变了：基线 {want!r} → 现场 {got!r}")
    if problems:
        problems.insert(0, f"{Path(spec_dir)}（seed={meta.get('seed')}）视觉签名不一致")
    return problems


def record_spec(spec_dir, baseline_path, *, provider: Optional[Any] = None,
                kind: Optional[str] = None, cell: Optional[int] = None) -> Dict[str, Any]:
    """**显式**把当前签名写成基线（bootstrap；绝不自动调用）。"""
    mod = provider if provider is not None else _worldbuilder_provider()
    meta = mod.meta(spec_dir)
    payload = visual_signature_of(spec_dir, provider=mod, kind=kind, cell=cell)
    payload["_seed"] = meta.get("seed")      # 只为人看；比对只认 _FIELDS
    p = Path(baseline_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                 encoding="utf-8")
    return payload
