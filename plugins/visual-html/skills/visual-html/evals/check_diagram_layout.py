#!/usr/bin/env python3
"""scripts/diagram.py の配置を、乱数で作った図で検査する。

使い方: python3 evals/check_diagram_layout.py [件数]

例外、箱どうしの重なり、線が無関係な箱を通る箇所、線どうしの重なり、ラベルの重なりを数える。
"""

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import diagram as d  # noqa: E402

AVAILABLE = 982
WORDS = [
    "申請を作成",
    "API Gateway",
    "確認",
    "決済プロバイダーへの請求処理",
    "worker",
    "DB",
    "requires_action",
    "通知サービス",
]


def make_block(r):
    ids = [f"{r.choice(WORDS)}{i}" for i in range(r.randint(2, 10))]
    edges = [
        [
            ids[r.randrange(max(0, i - 3), i)],
            ids[i],
            r.choice(["", "", "一致", "失敗したら再試行"]),
        ]
        for i in range(1, len(ids))
    ]
    for _ in range(r.randint(0, 3)):
        a, b = r.sample(ids, 2)
        edges.append([a, b, r.choice(["", "戻る"])])
    nodes = [{"title": t, "text": r.choice(["", "補足の説明文"])} for t in ids]
    if r.random() < 0.3:
        for node in nodes:
            node["lane"] = r.choice(["利用者", "システム", "外部"])
    return {"nodes": nodes, "edges": edges}


def hit(a, b):
    return (
        a[0] < b[2] - 1 and b[0] < a[2] - 1 and a[1] < b[3] - 1 and b[1] < a[3] - 1
    )


def lines_overlap(paths):
    flat = [(e, a, b) for e, pts in paths for a, b in zip(pts, pts[1:])]
    for i, (e, a, b) in enumerate(flat):
        for f, c, g in flat[i + 1 :]:
            # 同じ箱から出入りする矢印は、1 本にまとめて描くことがある
            shared = {e.source, e.target} & {f.source, f.target}
            if e is f or (shared and not (e.back or f.back or e.both or f.both)):
                continue
            for k in (0, 1):
                o = 1 - k
                parallel = abs(a[k] - b[k]) < 0.1 and abs(c[k] - g[k]) < 0.1
                if parallel and abs(a[k] - c[k]) < 3:
                    start = max(min(a[o], b[o]), min(c[o], g[o]))
                    end = min(max(a[o], b[o]), max(c[o], g[o]))
                    if end - start > 4:
                        return True
    return False


def check(block, direction):
    nodes, edges, lanes = d.parse(block, "check", lambda message: None)
    d.assign_layers(nodes, edges)
    layers = d.order_layers(d.build_layers(nodes, edges), edges, lanes)
    down, result, fits = d.choose(nodes, edges, lanes, layers, direction, AVAILABLE)
    boxes = {
        key: (
            n.main - n.size_main / 2,
            n.cross - n.size_cross / 2,
            n.main + n.size_main / 2,
            n.cross + n.size_cross / 2,
        )
        for key, n in nodes.items()
    }
    values = list(boxes.values())
    pierced = False
    for e, points in result["paths"]:
        for (m1, c1), (m2, c2) in zip(points, points[1:]):
            line = (
                min(m1, m2),
                min(c1, c2) - 1.5,
                max(m1, m2) + 0.1,
                max(c1, c2) + 1.5,
            )
            pierced |= any(
                hit(line, box)
                for key, box in boxes.items()
                if key not in (e.source, e.target)
            )
    labels = [
        (top, left, top + h, left + w) if down else (left, top, left + w, top + h)
        for _, left, top, w, h, _ in result["boxes"]
    ]
    return {
        "箱どうしの重なり": any(
            hit(a, b) for i, a in enumerate(values) for b in values[i + 1 :]
        ),
        "線が無関係な箱を通る": pierced,
        "線どうしの重なり": lines_overlap(result["paths"]),
        "ラベルの重なり": any(hit(a, b) for a in labels for b in values)
        or any(hit(a, b) for i, a in enumerate(labels) for b in labels[i + 1 :]),
        "横スクロール": not fits,
    }


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 600
    totals = {}
    for seed in range(count):
        r = random.Random(seed)
        block = make_block(r)
        direction = r.choice([None, "right", "down"])
        try:
            found = check(block, direction)
            d.render_diagram(block, "check", str, lambda message: None, AVAILABLE)
        except Exception as error:
            print(f"seed {seed}: {type(error).__name__}: {error}")
            found = {"例外": True}
        for name, bad in found.items():
            totals[name] = totals.get(name, 0) + bool(bad)
            if bad:
                print(f"seed {seed}: {name}")
    totals.setdefault("例外", 0)
    print(f"{count}件: " + " / ".join(f"{k} {v}" for k, v in totals.items()))


if __name__ == "__main__":
    main()
