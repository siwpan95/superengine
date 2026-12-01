# -*- coding: utf-8 -*-
"""3dworld 桥接：把表现层能力挂到 cordis 上（提供 `terrain_sink` + `render_sink` 契约）。

**这一条就是三仓流水线此前断掉的一腿**：worldbuilder 早已产出 worldspec、
an-engine 早已消费，唯独表现层没接。本桥接把「高程 → 网格」的接缝暴露出来，
且全程 headless / 零 GL，可在 CI 直接断言。
"""
from __future__ import annotations

from typing import Any, Callable, Dict, Tuple

from .._locate import ensure_cordis

ensure_cordis()
from cordis import Service  # noqa: E402

from .._locate import import_bridge  # noqa: E402
from ..contracts import CONTRACT_VERSIONS, check_provider  # noqa: E402

#: GL 工厂表键名 —— 与 backroom ``ENGINE_SURFACE['world'+'app']`` 一一对应，
#: M3 拔除 backroom/engine.py 时逐个对照（CI 断言此元组 == gl_factories() 的键集）
ENGINE_GL_FACTORIES: Tuple[str, ...] = (
    "EngineApp", "app_run",
    "Renderer", "FlyCamera", "Scene", "Node",
    "Mesh", "InstancedMesh", "MeshData", "box", "layer_mesh",
    "material_from", "PostSettings", "standard_3d_plan",
    "LightEnvironment", "shader_get",
)

#: GL 工厂名 → world3d.engine 子模块路径（惰性 import，构造桥接时不开窗）
_GL_FACTORY_PATHS: Dict[str, Tuple[str, str]] = {
    "EngineApp": ("world3d.engine.app", "EngineApp"),
    "app_run": ("world3d.engine.app", "run"),
    "Renderer": ("world3d.engine.renderer", "Renderer"),
    "FlyCamera": ("world3d.engine.camera", "FlyCamera"),
    "Scene": ("world3d.engine.scene", "Scene"),
    "Node": ("world3d.engine.scene", "Node"),
    "Mesh": ("world3d.engine.mesh", "Mesh"),
    "InstancedMesh": ("world3d.engine.mesh", "InstancedMesh"),
    "MeshData": ("world3d.engine.geometry", "MeshData"),
    "box": ("world3d.engine.geometry", "box"),
    "layer_mesh": ("world3d.engine.greedy_mesh", "layer_mesh"),
    "material_from": ("world3d.engine.proctex", "material_from"),
    "PostSettings": ("world3d.engine.postfx", "PostSettings"),
    "standard_3d_plan": ("world3d.engine.framegraph", "standard_3d_plan"),
    "LightEnvironment": ("world3d.engine.env", "LightEnvironment"),
    "shader_get": ("world3d.engine.shaders", "get"),
}


class TdworldBridge(Service):
    """满足契约 ``terrain_sink`` + ``render_sink``。"""

    provide = "tdworld"
    #: 依赖上游的世界/高程服务（装配顺序由 cordis 依 inject 图决定，与 yml 书写顺序无关）
    inject: Dict[str, None] = {"worldbuilder": None}

    def __init__(self, ctx, config):
        super().__init__(ctx, "tdworld")
        cfg = config or {}
        self.config = cfg
        self._mod = import_bridge("3dworld")
        self.supported: Dict[str, str] = dict(self._mod.SUPPORTED_CONTRACTS)
        # engine_core_source：3dworld 源码仓已声明（>=1.0,<2.0）；这里的
        # setdefault 仅兜底「旧 3dworld wheel 尚未带声明」的 wheel-only 环境。
        self.supported.setdefault("engine_core_source", ">=1.0,<2.0")
        check_provider(self, self.supported)

    # ---- terrain_sink ----
    def clipmap_config(self, levels: int = 5, grid: int = 32, base_cell: float = 1.0) -> Any:
        return self._mod.clipmap_config(levels=levels, grid=grid, base_cell=base_cell)

    def terrain_mesh(self, height_fn: Callable[[float, float], float],
                     camera: Tuple[float, float] = (0.0, 0.0),
                     config: Any = None, world_size: float = None) -> Dict[str, Any]:
        return self._mod.terrain_mesh(height_fn, camera=camera, config=config,
                                      world_size=world_size)

    # ---- render_sink ----
    def terrain_from_heightfield(self, hm, tile_m: float = 1.0,
                                 camera: Tuple[float, float] = (0.0, 0.0),
                                 config: Any = None,
                                 height_scale: float = 1.0) -> Dict[str, Any]:
        return self._mod.terrain_from_heightfield(
            hm, tile_m=tile_m, camera=camera, config=config, height_scale=height_scale)

    # ---- 组合语义：直接吃上游服务，产出网格（M1 的主路径）----
    def terrain_from_world(self, worldbuilder, source, tile_m: float = 1.0,
                           camera: Tuple[float, float] = (0.0, 0.0),
                           config: Any = None) -> Dict[str, Any]:
        """worldbuilder 的世界 → 3dworld 地形网格（**M1 主路径**）。

        `source` 可以是 world dict 或 worldspec 目录。走的是真正的跨仓接缝：
        ``worldbuilder.heightfield`` → ``worldbuilder.make_height_sampler``
        → ``3dworld.terrain_mesh`` —— 坐标解释权归产出方（worldbuilder），
        表现层只消费 ``f(x, z) -> h``。

        全程同进程、不落盘；需要存档/跨进程时才走 worldspec 文件契约
        （两条路径并存，见 docs/architecture/ADR-003-文件契约与服务契约并存.md
        与 docs/design/契约体系设计.md §2）。
        """
        hm = worldbuilder.heightfield(source)
        sampler = worldbuilder.make_height_sampler(hm, tile_m=tile_m)
        return self.terrain_mesh(sampler, camera=camera, config=config)

    # ---- engine_core_source（v0.1.2 新增：backroom 底座迁移接缝）----
    # headless 直接转发：无 GL，CI 可直接断言（零算法，纯转发）
    def make_machine(self, *a: Any, **kw) -> Any:
        from world3d.engine import fsm
        return fsm.Machine(*a, **kw)

    def make_bus(self, *a: Any, **kw) -> Any:
        from world3d.engine import orchestration
        return orchestration.Bus(*a, **kw)

    def make_aabb(self, *a: Any, **kw) -> Any:
        from world3d.engine import frustum
        return frustum.AABB(*a, **kw)

    def resolve_axis(self, *a: Any, **kw) -> Any:
        from world3d.engine import physics
        return physics.resolve_axis(*a, **kw)

    def gl_factories(self) -> Dict[str, Callable[..., Any]]:
        """GL 件工厂表：构造本表**不开窗、不建 GL 上下文**。

        返回的是类与函数本体（可调用工厂），真正的 GL 对象延迟到 app
        主循环里创建 —— headless 装配门禁（fiber ACTIVE）不受影响。
        """
        import importlib
        out: Dict[str, Callable[..., Any]] = {}
        for name, (mod_path, attr) in _GL_FACTORY_PATHS.items():
            out[name] = getattr(importlib.import_module(mod_path), attr)
        assert tuple(sorted(out)) == tuple(sorted(ENGINE_GL_FACTORIES)), \
            "gl_factories 键集与 ENGINE_GL_FACTORIES 漂移（两处必须同步改）"
        return out

    def contract_report(self) -> Dict[str, str]:
        return {k: f"{CONTRACT_VERSIONS[k]} in {v}" for k, v in self.supported.items()}

    def __cordis_init__(self):
        return None


#: cordis Loader 按 entry ``name`` import 模块后取其 ``default``（Service 类）
default = TdworldBridge
