# -*- coding: utf-8 -*-
"""视觉基线门禁（headless，无需装配三仓）。

    python -m superengine.cli.visual --spec worlds/seed7 --baseline base.json
    python -m superengine.cli.visual --spec worlds/seed7 --baseline base.json --record

``--record`` 是**显式 bootstrap**：只在人确认"这次的变化就是要的"之后才跑。
失败时绝不自动回写基线——自动回写等于让期望值跟着实现走，门禁就失去意义了。
"""

from __future__ import annotations

import argparse
import sys

from ..visualgate import check_spec, record_spec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="视觉基线门禁：worldspec 目录 vs 基线签名")
    ap.add_argument("--spec", required=True, help="worldspec 目录")
    ap.add_argument("--baseline", required=True, help="基线 JSON 路径")
    ap.add_argument("--record", action="store_true",
                    help="把当前签名写成基线（显式 bootstrap；不要在失败后自动跑）")
    ap.add_argument("--kind", default=None, help="底图类型（默认取基线里记录的）")
    ap.add_argument("--cell", type=int, default=None, help="格宽（默认取基线里记录的）")
    args = ap.parse_args(argv)

    try:
        if args.record:
            payload = record_spec(args.spec, args.baseline, kind=args.kind,
                                  cell=args.cell)
            print(f"[visual] 已写基线 {args.baseline}："
                  f"raster={payload['raster'][:16]} vectors={payload['vectors'][:16]} "
                  f"cell={payload['cell']} kind={payload['kind']}")
            print("SUPERENGINE_VISUAL_RECORDED")
            return 0

        problems = check_spec(args.spec, args.baseline, kind=args.kind, cell=args.cell)
    except Exception as exc:                                   # noqa: BLE001
        print(f"[visual] 校验失败: {type(exc).__name__}: {exc}")
        print("SUPERENGINE_VISUAL_FAILED")
        return 1

    if problems:
        print("[visual] 视觉签名与基线不一致：")
        for p in problems:
            print(f"  - {p}")
        print("  提示：确认这是预期变化后用 --record 更新基线；"
              "若是回归请修代码，别改基线。")
        print("SUPERENGINE_VISUAL_FAILED")
        return 1

    print("[visual] 视觉签名与基线一致")
    print("SUPERENGINE_VISUAL_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
