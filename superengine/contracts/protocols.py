# -*- coding: utf-8 -*-
"""跨仓契约（**只含方法**的 ``typing.Protocol``，零依赖、零 import 三仓）。

设计约束
--------
* **零依赖**：只 import ``typing``。三仓都不 import 本模块之外的东西 ——
  契约必须能被任何一侧独立引用而不触发对另两仓的依赖。
* **只含方法**：``@runtime_checkable`` 的 Protocol 若带非方法成员，`issubclass()`
  会直接抛错。契约的版本号放在 `contracts/__init__.py` 的 `CONTRACT_VERSIONS` 注册表里，
  与 Protocol 本体分离 —— 这样结构校验（`isinstance`）与版本校验互不干扰。
* **上提而非新建**：`render/terrain/entity` 等能力 3dworld 已有自己的契约
  （`world3d.core.contracts`，15 个 Protocol）。本模块只定义**跨仓**接缝，
  表现层内部契约仍由 3dworld 自己管，避免两套契约漂移。

契约版本是**独立版本号**（不跟随任何一仓的发版节奏），各仓用兼容区间声明支持范围。
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Optional, Protocol, Tuple, runtime_checkable

__all__ = [
    "WorldSpecSource",
    "TerrainSource",
    "MapGraphSource",
    "GameplayWorld",
    "TerrainSink",
    "RenderSink",
    "DungeonSource",
    "RulesKernel",
    "EngineCoreSource",
    "VisualBaselineSource",
    "CONTRACTS",
]


@runtime_checkable
class WorldSpecSource(Protocol):
    """世界数据的产出/存取（worldspec v1 文件契约的生产者侧）。"""

    def generate(self, width: int, height: int, seed: int, **kw) -> dict: ...
    def save(self, world: dict, out_dir, *, tile_m: float, generator: str) -> dict: ...
    def load(self, spec_dir, *, layers: Optional[Iterable[str]] = None) -> dict: ...
    def validate_spec(self, spec_dir) -> List[str]: ...
    def meta(self, spec_dir) -> dict: ...


@runtime_checkable
class TerrainSource(Protocol):
    """高程数据与其采样器（喂给表现层的 ``HeightFn``）。"""

    def heightfield(self, source: Any): ...
    def make_height_sampler(self, hm, tile_m: float = 1.0,
                            height_scale: float = 1.0) -> Callable[[float, float], float]: ...


@runtime_checkable
class MapGraphSource(Protocol):
    """玩法侧的世界图（节点/边/寻路）。"""

    def mapgraph_from_worldspec(self, spec_dir, *, strict: bool = False) -> Any: ...
    def route(self, graph: Any, start: str, goal: str, **kw) -> List[str]: ...
    def nearest(self, graph: Any, x: float, z: float, **kw) -> Any: ...


@runtime_checkable
class GameplayWorld(Protocol):
    """玩法内核的托管容器（an-engine 侧：托管而非替换其 Context）。"""

    def new_context(self) -> Any: ...
    def provide_mapgraph(self, ctx: Any, graph: Any, key: str = "mapgraph") -> Any: ...


@runtime_checkable
class TerrainSink(Protocol):
    """表现层消费高程 → 网格（headless，零 GL）。"""

    def clipmap_config(self, levels: int = 5, grid: int = 32, base_cell: float = 1.0) -> Any: ...
    def terrain_mesh(self, height_fn: Callable[[float, float], float],
                     camera: Tuple[float, float] = (0.0, 0.0),
                     config: Any = None, world_size: float = None) -> Dict[str, Any]: ...


@runtime_checkable
class RenderSink(Protocol):
    """表现层直接吃高程阵列的入口（无需外部采样器时的路径）。"""

    def terrain_from_heightfield(self, hm, tile_m: float = 1.0,
                                 camera: Tuple[float, float] = (0.0, 0.0),
                                 config: Any = None,
                                 height_scale: float = 1.0) -> Dict[str, Any]: ...


@runtime_checkable
class DungeonSource(Protocol):
    """地牢生成（房间/走廊）与其**可解关卡图**。

    `dungeon_graph` 的产物与 worldspec 的 `graph.json` **同形**，
    所以下游 an-engine 的 ``MapGraph`` 能直接吃它 —— 生成 → 玩法共用一套形状。
    """

    def generate_dungeon(self, width: int, height: int, rooms: int, seed: int) -> dict: ...
    def dungeon_graph(self, grid, *, locks: int, loops: int, seed: int) -> dict: ...
    def grammar_names(self, grammar: dict, n: int, *, seed: int) -> list: ...


@runtime_checkable
class RulesKernel(Protocol):
    """数值规则内核（骰系）。

    数值来源见提供方仓库的许可声明（an-engine：SRD 5.1 / CC-BY-4.0，随 NOTICE 分发）。
    """

    def roll_dice(self, count: int, size: int) -> int: ...
    def roll_d20(self) -> int: ...
    def roll_3d6(self): ...
    def success_chance(self, skill_level: int) -> int: ...


@runtime_checkable
class EngineCoreSource(Protocol):
    """引擎核心件接缝（v0.1.2 新增，backroom 底座迁移专用）。

    分两层，都保持**零算法纯转发**（与 terrain_sink/render_sink 同一纪律）：
    * **headless 直接转发**：``make_machine`` / ``make_bus`` / ``make_aabb`` /
      ``resolve_axis`` —— FSM、事件总线、物理扫掠、AABB，全部无 GL，CI 可直接断言；
    * **GL 工厂表**：``gl_factories()`` 返回 ``{名字: 可调用工厂}``（Renderer /
      EngineApp / 材质 / 场景件……）。构造本表**不开窗、不建 GL 上下文**，
      真正的 GL 对象延迟到 app 主循环里由工厂创建 —— 门禁③（fiber ACTIVE）
      依然可在无显示环境断言。

    为什么不在 world3d.core.contracts 里找：那 15 个 Protocol 是**玩法域**
    （Economy / Loot / Skills...），覆盖不到引擎内核件；本契约是**跨仓接缝**，
    归本模块管（见模块 docstring「上提而非新建」的边界）。
    """

    def make_machine(self, *a: Any, **kw) -> Any: ...
    def make_bus(self, *a: Any, **kw) -> Any: ...
    def make_aabb(self, *a: Any, **kw) -> Any: ...
    def resolve_axis(self, *a: Any, **kw) -> Any: ...
    def gl_factories(self) -> Dict[str, Callable[..., Any]]: ...


@runtime_checkable
class VisualBaselineSource(Protocol):
    """视觉基线接缝（v0.1.3 新增）：把「生成器这次交出来的世界变了没有」变成可判定的。

    为什么归组合仓管而不归表现层：它不是渲染能力，是**验收口径**。
    三仓流水线里，worldbuilder 每次改算法都可能悄悄改掉地形/水文/路网的样子，
    而下游 3dworld / an-engine 只会"照单收下"——没有任何东西会报错。本契约把
    「同一 seed 必须渲染出同一份数据层像素」写成装配期可校验的断言。

    实现方必须做到两点（否则门禁无意义）：

    * ``visual_signature`` 只走**纯 numpy**路径，不建图、不需要 Pillow
      —— 否则 CI（无 PIL/无 GL）跑不了，门禁形同虚设；
    * 像素哈希只覆盖**数据层**（地形/水体/矢量坐标），**不得**把图例、文字
      并进去——字体栅格化跨机器不一致，会让基线每天误报。
    """

    def visual_signature(self, world: dict, *, kind: str = "climate",
                         cell: Optional[int] = None, **kw) -> dict: ...
    def visual_snapshot(self, worlds, *, kind: str = "climate",
                        cell: Optional[int] = None, **kw) -> Dict[str, dict]: ...
    def visual_diff(self, baseline: Dict[str, dict],
                    current: Dict[str, dict]) -> List[str]: ...


#: 契约名 → Protocol（供结构校验与文档生成）
CONTRACTS = {
    "worldspec_source": WorldSpecSource,
    "terrain_source": TerrainSource,
    "mapgraph_source": MapGraphSource,
    "gameplay_world": GameplayWorld,
    "terrain_sink": TerrainSink,
    "render_sink": RenderSink,
    "dungeon_source": DungeonSource,
    "rules_kernel": RulesKernel,
    "engine_core_source": EngineCoreSource,
    "visual_baseline": VisualBaselineSource,
}
