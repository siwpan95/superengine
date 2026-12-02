# -*- coding: utf-8 -*-
"""视觉基线门禁（门禁④）测试：契约注册 / 目录适配 / 比对语义 / 失败不自动回写。

这一层的价值在于**能否真的抓住"算法悄悄改了样子"**，所以断言都围绕
「变了必须报、没变必须静默」这两条，而不是"函数返回了个 dict"。
"""

from __future__ import annotations

import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from superengine._locate import import_bridge                      # noqa: E402
from superengine.contracts import (CONTRACT_VERSIONS, CONTRACTS,  # noqa: E402
                                   VisualBaselineSource)
from superengine.visualgate import (check_spec, load_baseline,    # noqa: E402
                                    pick_entry, record_spec,
                                    world_from_spec)


def _wb():
    return import_bridge("worldbuilder")


def _make_spec(tmpdir, seed=7, size=32):
    wb = _wb()
    world = wb.generate(size, size, seed=seed, falloff=0.35)
    spec = os.path.join(tmpdir, f"seed{seed}")
    wb.save(world, spec)
    return spec, world


# ---------------------------------------------------------------- 契约注册
def test_contract_registered_and_versioned():
    assert "visual_baseline" in CONTRACTS, "契约未注册进 CONTRACTS"
    assert CONTRACT_VERSIONS["visual_baseline"] == "1.0.0"


def test_bridge_declares_support():
    wb = _wb()
    assert "visual_baseline" in wb.SUPPORTED_CONTRACTS, (
        "worldbuilder.bridge 未声明 visual_baseline，装配期会被判为「默默没有」"
    )
    lo, hi = wb.SUPPORTED_CONTRACTS["visual_baseline"].split(",")
    assert lo.startswith(">=") and hi.startswith("<"), wb.SUPPORTED_CONTRACTS


def test_bridge_module_satisfies_protocol():
    """结构校验：模块对象本身就该满足 Protocol（只有方法，无属性）。"""
    assert isinstance(_wb(), VisualBaselineSource)


# ---------------------------------------------------------------- 目录适配
def test_world_from_spec_renames_graph_to_roads():
    loaded = {"biomes": None, "graph": {"edges": [1, 2]}, "rivers": []}
    world = world_from_spec(loaded)
    assert "graph" not in world
    assert world["roads"] == {"edges": [1, 2]}
    # 已有 roads 时不被覆盖
    world2 = world_from_spec({"graph": {"edges": [1]}, "roads": {"edges": [9]}})
    assert world2["roads"] == {"edges": [9]}


def test_world_from_spec_does_not_mutate_input():
    loaded = {"graph": {"edges": []}}
    world_from_spec(loaded)
    assert "graph" in loaded, "不得就地修改调用方传入的 dict"


# ---------------------------------------------------------------- 比对面
def test_record_then_check_is_clean():
    with tempfile.TemporaryDirectory() as tmp:
        spec, _ = _make_spec(tmp)
        base = os.path.join(tmp, "base.json")
        rec = record_spec(spec, base, cell=2)
        assert rec["raster"] and rec["vectors"]
        assert os.path.exists(base)
        assert check_spec(spec, base) == [], "同目录重算必须与刚写的基线一致"


def test_changed_world_reports_raster_drift():
    with tempfile.TemporaryDirectory() as tmp:
        spec_a, world = _make_spec(tmp)
        base = os.path.join(tmp, "base.json")
        record_spec(spec_a, base, cell=2)

        # 同一 seed，但把群系整体挪一格 —— 模拟"分类算法悄悄改了"
        wb = _wb()
        world2 = dict(world)
        world2["biomes"] = (world["biomes"] + 1) % 12
        spec_b = os.path.join(tmp, "tampered")
        wb.save(world2, spec_b)

        problems = check_spec(spec_b, base)
        assert problems, "群系变了却没报"
        assert any("raster" in p for p in problems), problems


def test_cell_change_is_reported():
    """渲染参数变了也算变更（否则改默认缩放会静默通过）。"""
    with tempfile.TemporaryDirectory() as tmp:
        spec, _ = _make_spec(tmp)
        base = os.path.join(tmp, "base.json")
        record_spec(spec, base, cell=2)
        problems = check_spec(spec, base, cell=3)
        assert any("cell" in p for p in problems), problems


def test_missing_seed_raises_instead_of_guessing():
    with tempfile.TemporaryDirectory() as tmp:
        spec, _ = _make_spec(tmp, seed=7)
        base = os.path.join(tmp, "base.json")
        record_spec(spec, base, cell=2)
        try:
            pick_entry(load_baseline(base), 999)
        except KeyError as exc:
            assert "999" in str(exc)
        else:
            raise AssertionError("基线里没有该 seed 时必须报错，不能随便挑一条")


def test_baseline_supports_seed_map_form():
    baseline = {"7": {"raster": "a", "vectors": "b", "cell": 2, "kind": "climate"}}
    assert pick_entry(baseline, 7)["raster"] == "a"


def test_missing_baseline_file_raises():
    try:
        load_baseline("不存在的基线.json")
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("基线缺失应当报错")


def test_failed_check_does_not_touch_baseline():
    """最关键的一条：比对失败绝不能回写基线。"""
    with tempfile.TemporaryDirectory() as tmp:
        spec, world = _make_spec(tmp)
        base = os.path.join(tmp, "base.json")
        record_spec(spec, base, cell=2)
        before = open(base, encoding="utf-8").read()

        wb = _wb()
        world2 = dict(world)
        world2["biomes"] = (world["biomes"] + 3) % 12
        spec_b = os.path.join(tmp, "tampered")
        wb.save(world2, spec_b)

        assert check_spec(spec_b, base), "应当报出差异"
        after = open(base, encoding="utf-8").read()
        assert before == after, "比对失败后基线被改写了——门禁会退化成橡皮图章"


def main() -> int:
    tests = [
        ('contract_registered_and_versioned', test_contract_registered_and_versioned),
        ('bridge_declares_support', test_bridge_declares_support),
        ('bridge_module_satisfies_protocol', test_bridge_module_satisfies_protocol),
        ('world_from_spec_renames_graph', test_world_from_spec_renames_graph_to_roads),
        ('world_from_spec_no_mutation', test_world_from_spec_does_not_mutate_input),
        ('record_then_check_clean', test_record_then_check_is_clean),
        ('changed_world_reports_raster', test_changed_world_reports_raster_drift),
        ('cell_change_reported', test_cell_change_is_reported),
        ('missing_seed_raises', test_missing_seed_raises_instead_of_guessing),
        ('seed_map_form', test_baseline_supports_seed_map_form),
        ('missing_baseline_raises', test_missing_baseline_file_raises),
        ('no_auto_rewrite_on_fail', test_failed_check_does_not_touch_baseline),
    ]
    failed = []
    for name, fn in tests:
        try:
            fn()
            print(f'  ok: {name}')
        except AssertionError as exc:
            failed.append((name, exc))
            print(f'  FAIL: {name}: {exc}')
        except Exception as exc:                            # noqa: BLE001
            failed.append((name, exc))
            print(f'  ERROR: {name}: {type(exc).__name__}: {exc}')
    print('=' * 60)
    print(f'[test_visual_baseline] {len(tests) - len(failed)}/{len(tests)} 通过')
    if failed:
        for name, exc in failed:
            print(f'  failed: {name}: {exc}')
        return 1
    print('ALL_VISUAL_BASELINE_TESTS_PASSED')
    return 0


if __name__ == '__main__':
    sys.exit(main())
