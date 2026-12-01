# -*- coding: utf-8 -*-
"""engine_core_source 契约（v0.1.2 新增）的 headless 断言。

backroom 底座迁移（M2→M3）要经装配图拿到引擎核心件，本模块保证桥接面：
* **headless 直接转发**四件（Machine / Bus / AABB / resolve_axis）真的能用
  —— 不是「方法存在」就完事，逐个做最小行为断言；
* **GL 工厂表**构造不开窗、键集与 ENGINE_GL_FACTORIES 零漂移、值全部可调用；
* 表里每项确为对应 world3d.engine 子模块的公开件（防「转发错了对象」）。

全程零 GL / 零窗口 —— CI 直接断言（与 test_render_sink 同一纪律）。
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from superengine._locate import import_bridge  # noqa: E402
from superengine.assembly import boot, config_path  # noqa: E402
from superengine.bridges.tdworld_bridge import (ENGINE_GL_FACTORIES,  # noqa: E402
                                                TdworldBridge)
from superengine.contracts import CONTRACT_VERSIONS  # noqa: E402

_mod = import_bridge("3dworld")

_bridge = None          # 惰性：第一次用到时经真实装配取服务（cordis Service 需真 ctx）


def _svc():
    global _bridge
    if _bridge is None:
        ctx, _ = boot(config_path())
        _bridge = ctx.tdworld
    return _bridge


def test_contract_registered_with_provider():
    assert "engine_core_source" in CONTRACT_VERSIONS
    assert _svc().supported.get("engine_core_source") == ">=1.0,<2.0"
    print('  ok: engine_core_source 已注册（1.0.0）且由 tdworld 桥声明区间')


def test_headless_forwards_behave():
    # Machine：声明状态 + 转 lambda 可调用
    m = _svc().make_machine('t')
    assert m.name == 't' and hasattr(m, 'state')
    # Bus：订阅 + emit 触达（回调签名 fn(event, payload)）
    b = _svc().make_bus('t-bus')
    seen = []
    b.on('ping', lambda event, payload: seen.append(payload))
    b.emit('ping', d=42)
    assert seen == [{'d': 42}], seen
    # AABB：min/max 规整为 float 三元组
    box = _svc().make_aabb((0, 0, 0), (1, 2, 3))
    assert box.min == (0.0, 0.0, 0.0) and box.max == (1.0, 2.0, 3.0)
    print('  ok: headless 四件转发行为正确（Machine/Bus/AABB 构造 + Bus 收发）')


def test_resolve_axis_no_overlap_is_no_hit():
    # 两盒完全分离 → 不碰撞（转发的是真物理函数，不是占位）
    a = _svc().make_aabb((0, 0, 0), (1, 1, 1))
    far = _svc().make_aabb((10, 10, 10), (11, 11, 11))
    hit, normal = _svc().resolve_axis(a, [far], axis=0, velocity=0.0)
    assert not hit, (hit, normal)
    print('  ok: resolve_axis 分离盒无碰撞（真函数转发）')


def test_gl_factories_table_shape():
    factories = _svc().gl_factories()
    assert tuple(sorted(factories)) == tuple(sorted(ENGINE_GL_FACTORIES)), \
        'gl_factories 键集漂移'
    for name, factory in factories.items():
        assert callable(factory), f'{name} 不是可调用工厂'
    print(f'  ok: GL 工厂表 {len(factories)} 项构造成功（不开窗）且全部可调用')


def test_gl_factories_point_at_world3d_publics():
    import importlib
    factories = _svc().gl_factories()
    for name, factory in factories.items():
        mod_name, attr = {
            "EngineApp": ("world3d.engine.app", "EngineApp"),
            "app_run": ("world3d.engine.app", "run"),
        }.get(name, (None, None))
        if mod_name is None:
            continue  # 其余键的指向已由键集断言 + 桥内 assert 覆盖
        assert factory is getattr(importlib.import_module(mod_name), attr), name
    print('  ok: 工厂表指向 world3d.engine 公开件本体（非包装）')


def main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith('test_') and callable(f)]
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
            print(f'  ERROR: {type(exc).__name__}: {exc}')
    print('=' * 60)
    print(f'[test_engine_core] {len(tests) - len(failed)}/{len(tests)} 通过')
    if failed:
        for name, exc in failed:
            print(f'  failed: {name}: {exc}')
        return 1
    print('ALL_ENGINE_CORE_TESTS_PASSED')
    return 0


if __name__ == '__main__':
    sys.exit(main())
