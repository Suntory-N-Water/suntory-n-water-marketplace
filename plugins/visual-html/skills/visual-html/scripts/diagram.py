"""diagram ブロックの配置計算。ノードと矢印の一覧から、座標を持つ HTML と SVG を組み立てる。

ノードを SVG の <text> ではなく HTML で出すのは、次の 2 つのため。
- 文字の折り返しをブラウザに任せ、文字幅の見積もりがずれても箱からはみ出さないようにする
- コメント機能が選択範囲を <mark> で囲んでも表示が崩れない(SVG の <text> 内の <mark> は描画されない)

座標は「流れの方向(main)」と「それに直交する方向(cross)」で計算し、最後に x と y へ変換する。
"""

import html
import re
import unicodedata

TITLE_SIZE, TEXT_SIZE = 15, 14
LINE_HEIGHT = 1.5
NODE_PAD_X, NODE_PAD_Y = 12, 10
FIELD_HEIGHT, FIELD_TITLE_HEIGHT = 28, 36
TRACK_GAP = 14
LABEL_MAX = 150
LANE_TITLE = 32
LANE_PAD = 16
KINDS = {"success", "info", "warning", "error", "gray"}


def esc(value):
    return html.escape(str(value), quote=True)


def char_width(c):
    # Hiragino Sans の太字を Chrome で測った平均の幅(文字サイズに対する比)。和文フォントの中では欧文が広めなので、他のフォントでも収まる
    if unicodedata.east_asian_width(c) in "WFA":
        return 1.025
    if c in "mwMW@%":
        return 1.0
    if c.isupper() or c.isdigit():
        return 0.79
    return 0.45 if c in "-_/.:, ()" else 0.69


def text_width(value, size):
    plain = re.sub(r"\[\[\w+\|([^\]]+)\]\]", r"\1", str(value))
    code_padding = 12 * (plain.count("`") // 2)
    plain = plain.replace("`", "").replace("**", "")
    return sum(char_width(c) for c in plain) * size + code_padding


def line_count(value, size, width):
    natural = text_width(value, size)
    if natural <= width:
        return 1
    # 語の途中を避けて折り返すと行末が空くため、1 行に入る量を少なめに見積もる
    return int(-(-natural // (width * 0.88)))


class Node:
    def __init__(
        self, key, title="", text="", kind="gray", fields=None, lane=None, dummy=False
    ):
        self.key, self.title, self.text, self.kind = key, title, text, kind
        self.fields, self.lane, self.dummy = fields or [], lane, dummy
        self.layer = 0
        self.main = self.cross = 0.0
        self.size_main = self.size_cross = 0.0
        self.width = self.height = 0.0

    def natural_width(self):
        widest = text_width(self.title, TITLE_SIZE)
        if self.text:
            widest = max(widest, text_width(self.text, TEXT_SIZE))
        return widest + NODE_PAD_X * 2 + 6

    def fields_width(self):
        columns = max(len(f) for f in self.fields)
        cells = [
            max(text_width(f[i], TEXT_SIZE) if i < len(f) else 0 for f in self.fields)
            for i in range(columns)
        ]
        return (
            max(sum(cells) + 16 * (columns - 1), text_width(self.title, TITLE_SIZE))
            + NODE_PAD_X * 2
            + 6
        )

    def measure(self, width):
        self.width = max(width, self.fields_width()) if self.fields else width
        inner = self.width - NODE_PAD_X * 2 - 4
        if self.fields:
            self.height = FIELD_TITLE_HEIGHT + FIELD_HEIGHT * len(self.fields) + 4
            return
        height = line_count(self.title, TITLE_SIZE, inner) * TITLE_SIZE * LINE_HEIGHT
        if self.text:
            height += line_count(self.text, TEXT_SIZE, inner) * TEXT_SIZE * LINE_HEIGHT
        self.height = max(48.0, height + NODE_PAD_Y * 2 + 4)


class Edge:
    def __init__(
        self, index, source, target, label="", dashed=False, both=False, kind=""
    ):
        self.index, self.source, self.target = index, source, target
        self.label, self.dashed, self.both, self.kind = label, dashed, both, kind
        self.back = False
        self.chain = []
        self.label_at = "target"

    def label_size(self):
        width = min(text_width(self.label, TEXT_SIZE) + 10, LABEL_MAX)
        return width, line_count(self.label, TEXT_SIZE, width - 8) * TEXT_SIZE * 1.4


def parse(block, where, warn):
    nodes, edges = {}, []
    has_explicit_id = False
    raw_nodes = block.get("nodes") or []
    for raw in raw_nodes if isinstance(raw_nodes, list) else [raw_nodes]:
        n = raw if isinstance(raw, dict) else {"title": raw}
        title = str(n.get("title", n.get("id", "")))
        key = str(n.get("id", title))
        has_explicit_id = has_explicit_id or "id" in n
        kind = n.get("kind", "gray")
        if kind not in KINDS:
            warn(f"{where}: diagram の kind '{kind}' は未対応です。gray として扱います")
            kind = "gray"
        fields = [
            [str(c) for c in f] if isinstance(f, list) else [str(f)]
            for f in n.get("fields") or []
        ]
        nodes[key] = Node(
            key,
            title,
            str(n.get("text", "")),
            kind,
            [f for f in fields if f],
            n.get("lane"),
        )
    for raw in block.get("edges") or []:
        if isinstance(raw, dict):
            e = raw
        elif isinstance(raw, (list, tuple)) and len(raw) >= 2:
            e = {"from": raw[0], "to": raw[1], "label": raw[2] if len(raw) > 2 else ""}
        else:
            warn(
                f"{where}: diagram の edges は [from, to, label] の配列で書いてください。省略します: {raw}"
            )
            continue
        source, target = str(e.get("from", "")), str(e.get("to", ""))
        if not source or not target or source == target:
            warn(f"{where}: diagram の矢印の始点と終点が不正なため省略します: {raw}")
            continue
        for key in (source, target):
            if key not in nodes:
                if has_explicit_id:
                    warn(
                        f"{where}: diagram の edges にある '{key}' が nodes の id にありません。新しい箱として表示します"
                    )
                nodes[key] = Node(key, key)
        kind = e.get("kind", "")
        edges.append(
            Edge(
                len(edges),
                source,
                target,
                str(e.get("label") or ""),
                bool(e.get("dashed")),
                bool(e.get("both")),
                kind if kind in KINDS else "",
            )
        )
    # 箱の並び順は、矢印に出てくる順を優先する。edges だけに書かれた箱も、書いた順に並ぶようにするため
    mentioned = list(dict.fromkeys(key for e in edges for key in (e.source, e.target)))
    nodes = {
        key: nodes[key] for key in mentioned + [k for k in nodes if k not in mentioned]
    }
    lanes = []
    for n in nodes.values():
        if n.lane is not None and n.lane not in lanes:
            lanes.append(n.lane)
    if lanes:
        for n in nodes.values():
            if n.lane is None:
                warn(
                    f"{where}: diagram の '{n.title}' に lane がないため、'{lanes[0]}' に入れます"
                )
                n.lane = lanes[0]
    return nodes, edges, lanes


def assign_layers(nodes, edges):
    out = {k: [] for k in nodes}
    for e in edges:
        out[e.source].append(e)
    # 循環があると層を決められないため、戻る矢印を見つけて向きを逆にして扱う
    state = {}

    def visit(key):
        state[key] = 1
        for e in out[key]:
            if state.get(e.target) == 1:
                e.back = True
            elif e.target not in state:
                visit(e.target)
        state[key] = 2

    targets = {e.target for e in edges}
    for key in [k for k in nodes if k not in targets] + list(nodes):
        if key not in state:
            visit(key)
    links = [(e.target, e.source) if e.back else (e.source, e.target) for e in edges]
    for _ in nodes:
        changed = False
        for a, b in links:
            if nodes[b].layer < nodes[a].layer + 1:
                nodes[b].layer = nodes[a].layer + 1
                changed = True
        if not changed:
            break
    # 入力側のない箱は、接続先のすぐ手前に寄せて矢印を短くする
    for key, n in nodes.items():
        following = [nodes[b].layer for a, b in links if a == key]
        if following and not any(b == key for _, b in links):
            n.layer = min(following) - 1
    lowest = min(n.layer for n in nodes.values())
    for n in nodes.values():
        n.layer -= lowest


def build_layers(nodes, edges):
    layers = [[] for _ in range(max(n.layer for n in nodes.values()) + 1)]
    for n in nodes.values():
        layers[n.layer].append(n)
    for e in edges:
        a, b = (e.target, e.source) if e.back else (e.source, e.target)
        start, end = nodes[a], nodes[b]
        e.chain = [start]
        for layer in range(start.layer + 1, end.layer):
            d = Node(f"_d{e.index}_{layer}", dummy=True, lane=start.lane)
            d.layer = layer
            layers[layer].append(d)
            e.chain.append(d)
        e.chain.append(end)
    return layers


def segments(edges):
    for e in edges:
        for i in range(len(e.chain) - 1):
            yield e, i, e.chain[i], e.chain[i + 1]


def crossings(layers, edges):
    pos = {n.key: i for layer in layers for i, n in enumerate(layer)}
    total = 0
    by_layer = {}
    for _, _, a, b in segments(edges):
        by_layer.setdefault(a.layer, []).append((pos[a.key], pos[b.key]))
    for pairs in by_layer.values():
        for i, (a1, b1) in enumerate(pairs):
            total += sum(1 for a2, b2 in pairs[i + 1 :] if (a1 - a2) * (b1 - b2) < 0)
    return total


def order_layers(layers, edges, lanes):
    rank = {lane: i for i, lane in enumerate(lanes)}
    before, after = {}, {}
    for _, _, a, b in segments(edges):
        after.setdefault(a.key, []).append(b.key)
        before.setdefault(b.key, []).append(a.key)
    for layer in layers:
        layer.sort(key=lambda n: rank.get(n.lane, 0))
    written = {n.key: i for layer in layers for i, n in enumerate(layer)}

    def cost(candidate):
        # 交差の少なさを優先し、同じなら書かれた順からの入れ替わりが少ない並びを選ぶ
        swaps = sum(
            1
            for lay in candidate
            for i, a in enumerate(lay)
            for b in lay[i + 1 :]
            if written[a.key] > written[b.key]
        )
        return crossings(candidate, edges), swaps

    def improve(candidate):
        candidate = [list(lay) for lay in candidate]
        current, changed = cost(candidate), True
        while changed:
            changed = False
            for lay in candidate:
                for i in range(len(lay) - 1):
                    if rank.get(lay[i].lane, 0) != rank.get(lay[i + 1].lane, 0):
                        continue
                    lay[i], lay[i + 1] = lay[i + 1], lay[i]
                    trial = cost(candidate)
                    if trial < current:
                        current, changed = trial, True
                    else:
                        lay[i], lay[i + 1] = lay[i + 1], lay[i]
        return candidate, current

    best, best_cost = improve(layers)
    for sweep in range(8):
        if best_cost[0] == 0:
            break
        down = sweep % 2 == 0
        for layer in layers if down else reversed(layers):
            pos = {n.key: i for lay in layers for i, n in enumerate(lay)}
            near = before if down else after

            def weight(n):
                linked = [pos[k] for k in near.get(n.key, [])]
                return (
                    rank.get(n.lane, 0),
                    sum(linked) / len(linked) if linked else pos[n.key],
                )

            layer.sort(key=weight)
        candidate, candidate_cost = improve(layers)
        if candidate_cost < best_cost:
            best, best_cost = candidate, candidate_cost
    return best


def place(desired, sizes, gap, low=None, high=None):
    """並び順と最小間隔を守りながら、希望位置からのずれの 2 乗和が最小になる中心座標を返す。"""
    offsets = [0.0]
    for i in range(1, len(sizes)):
        offsets.append(offsets[-1] + (sizes[i - 1] + sizes[i]) / 2 + gap)
    blocks = []
    for value, offset in zip(desired, offsets):
        blocks.append([value - offset, 1])
        while len(blocks) > 1 and blocks[-2][0] > blocks[-1][0]:
            mean, count = blocks.pop()
            blocks[-1] = [
                (blocks[-1][0] * blocks[-1][1] + mean * count)
                / (blocks[-1][1] + count),
                blocks[-1][1] + count,
            ]
    flat = [mean for mean, count in blocks for _ in range(count)]
    if low is not None:
        floor, ceiling = low + sizes[0] / 2, high - sizes[-1] / 2 - offsets[-1]
        flat = [min(max(v, floor), max(floor, ceiling)) for v in flat]
    return [v + o for v, o in zip(flat, offsets)]


def assign_cross(layers, edges, lanes, gap, lane_title):
    before, after = {}, {}
    for _, _, a, b in segments(edges):
        after.setdefault(a.key, []).append(b)
        before.setdefault(b.key, []).append(a)
    bands = {}
    top = 0.0
    for lane in lanes or [None]:
        extent = 0.0
        for layer in layers:
            sizes = [n.size_cross for n in layer if not lanes or n.lane == lane]
            extent = max(extent, sum(sizes) + gap * max(0, len(sizes) - 1))
        if lanes:
            bands[lane] = (top, top + lane_title + LANE_PAD * 2 + extent)
            top = bands[lane][1]
    groups = []
    for layer in layers:
        for lane in lanes or [None]:
            members = [n for n in layer if not lanes or n.lane == lane]
            if members:
                low, high = (
                    (bands[lane][0] + lane_title + LANE_PAD, bands[lane][1] - LANE_PAD)
                    if lanes
                    else (None, None)
                )
                groups.append((members, low, high))
                middle = (low + high) / 2 if lanes else 0.0
                for n, c in zip(
                    members,
                    place(
                        [middle] * len(members),
                        [m.size_cross for m in members],
                        gap,
                        low,
                        high,
                    ),
                ):
                    n.cross = c
    for sweep in range(24):
        # 最後を入力側の基準で終えると、一直線の流れがまっすぐ並ぶ
        near = before if sweep % 2 else after
        for members, low, high in groups if sweep % 2 else reversed(groups):
            desired = []
            for n in members:
                linked = near.get(n.key)
                desired.append(
                    sum(m.cross for m in linked) / len(linked) if linked else n.cross
                )
            for n, c in zip(
                members, place(desired, [m.size_cross for m in members], gap, low, high)
            ):
                n.cross = c
    return bands


def port_groups(edges):
    """箱の同じ辺から出入りする矢印を、1 本にまとめてよいものごとに分ける。"""
    outgoing, incoming = {}, {}
    for e in edges:
        outgoing.setdefault(e.chain[0].key, []).append(e)
        incoming.setdefault(e.chain[-1].key, []).append(e)
    for e in edges:
        single_in = len(incoming[e.chain[-1].key]) == 1
        e.label_at = (
            "target" if len(outgoing[e.chain[0].key]) > 1 or single_in else "source"
        )
    ports = {}
    for side, table in (("out", outgoing), ("in", incoming)):
        for key, linked in table.items():
            labelled = (
                [e for e in linked if e.label and e.label_at == "target"]
                if side == "in"
                else []
            )
            for e in linked:
                if e.back or e.both or (len(labelled) > 1 and e in labelled):
                    group = ("single", e.index)
                else:
                    group = ("shared", e.dashed, e.kind)
                ports.setdefault((key, side), {}).setdefault(group, []).append(e)
    return ports


def port_spacing(count, extent=None):
    spacing = 20.0 if count == 2 else 30.0
    if extent is not None and count > 1:
        spacing = min(spacing, (extent - 16) / (count - 1))
    return spacing


def port_offsets(ports, nodes):
    offsets, below = {}, set()
    for (key, side), groups in ports.items():

        def far(item):
            others = [e.chain[1] if side == "out" else e.chain[-2] for e in item[1]]
            return (
                round(sum(n.cross for n in others) / len(others)),
                min(e.index for e in item[1]),
            )

        ordered = sorted(groups.items(), key=far)
        spacing = port_spacing(len(ordered), nodes[key].size_cross)
        for i, (group, linked) in enumerate(ordered):
            for e in linked:
                offsets[(e.index, side)] = (
                    (i - (len(ordered) - 1) / 2) * spacing,
                    (key, side, group),
                )
                if len(ordered) == 2 and i == 1:
                    below.add((e.index, side))
    return offsets, below


def straighten(edges, ports, offsets):
    """数 px だけ段差のある線は、出入りする位置を少しずらしてまっすぐにする。"""
    for e in edges:
        for side, own, other in (
            ("out", e.chain[0], e.chain[1]),
            ("in", e.chain[-1], e.chain[-2]),
        ):
            offset, port = offsets[(e.index, side)]
            if len(ports[(own.key, side)][port[2]]) > 1:
                continue
            opposite = (
                offsets[(e.index, "in" if side == "out" else "out")][0]
                if len(e.chain) == 2
                else 0.0
            )
            shift = other.cross + opposite - (own.cross + offset)
            if (
                0.5 <= abs(shift) <= 12
                and abs(offset + shift) < own.size_cross / 2 - 10
            ):
                offsets[(e.index, side)] = (offset + shift, port)


def assign_tracks(segs):
    """層の間で折れ曲がる線に、互いに重ならない縦線の位置(track)を割り当てる。"""
    sources, targets = {}, {}
    for s in segs:
        sources.setdefault(s["from_port"], []).append(s)
        targets.setdefault(s["to_port"], []).append(s)
    bundles = {}
    for s in segs:
        if len(sources[s["from_port"]]) > 1:
            key = ("from", s["from_port"])
        elif len(targets[s["to_port"]]) > 1:
            key = ("to", s["to_port"])
        else:
            key = ("one", s["edge"].index)
        bundles.setdefault(key, []).append(s)
    bent = [
        b for b in bundles.values() if any(abs(s["c1"] - s["c2"]) >= 0.5 for s in b)
    ]
    spans = [
        (min(min(s["c1"], s["c2"]) for s in b), max(max(s["c1"], s["c2"]) for s in b))
        for b in bent
    ]
    count = len(bent)
    # 線 i の始点側と線 j の終点側が同じ高さなら、i を手前で曲げないと横線どうしが重なる
    must_precede = {
        j: {
            i
            for i in range(count)
            if i != j
            and any(abs(a["c1"] - b["c2"]) < 8 for a in bent[i] for b in bent[j])
        }
        for j in range(count)
    }
    tracks, remaining = {}, sorted(range(count), key=lambda i: spans[i])
    while remaining:
        ready = [i for i in remaining if not (must_precede[i] & set(remaining) - {i})]
        i = (ready or remaining)[0]
        remaining.remove(i)
        track = max([tracks[p] + 1 for p in must_precede[i] if p in tracks], default=0)
        while any(
            t == track
            and spans[i][0] < spans[k][1] + 10
            and spans[k][0] < spans[i][1] + 10
            for k, t in tracks.items()
        ):
            track += 1
        tracks[i] = track
    for i, b in enumerate(bent):
        for s in b:
            s["track"] = tracks[i]
    return max(tracks.values()) + 1 if tracks else 0


def compute(nodes, edges, lanes, layers, down, cap):
    real = list(nodes.values())
    if down:
        shared = (
            min(cap, max(max(n.natural_width() for n in real if not n.fields), 120))
            if any(not n.fields for n in real)
            else cap
        )
        for n in real:
            n.measure(shared)
    else:
        for layer in layers:
            plain = [n.natural_width() for n in layer if not n.dummy and not n.fields]
            width = min(cap, max(plain + [104]))
            for n in layer:
                if not n.dummy:
                    n.measure(width)
    ports = port_groups(edges)
    for n in real:
        n.size_main, n.size_cross = (n.height, n.width) if down else (n.width, n.height)
        for side in ("out", "in"):
            groups = len(ports.get((n.key, side), {}))
            if groups > 1 and not down:
                n.size_cross = max(
                    n.size_cross, port_spacing(groups) * (groups - 1) + 28
                )
                n.height = n.size_cross
    for layer in layers:
        for n in layer:
            if n.dummy:
                n.size_cross = 16.0

    bands = assign_cross(
        layers, edges, lanes, 32 if down else 24, 0 if down else LANE_TITLE
    )
    offsets, below = port_offsets(ports, nodes)
    straighten(edges, ports, offsets)
    # 右向きの図はラベルを線の上、下向きの図は線の右に置く。2 本並ぶときだけ片方を反対側に置いて重なりを避ける
    paired = {
        (e.index, side)
        for (key, side), groups in ports.items()
        if len(groups) == 2
        for g in groups.values()
        for e in g
    }

    def label_left(cross, width, port):
        return cross - 8 - width if port in paired and port not in below else cross + 8

    gaps = [[] for _ in range(len(layers))]
    for e, i, a, b in segments(edges):
        first, last = i == 0, i == len(e.chain) - 2
        out_offset, out_port = (
            offsets[(e.index, "out")] if first else (0.0, (a.key, "pass"))
        )
        in_offset, in_port = (
            offsets[(e.index, "in")] if last else (0.0, (b.key, "pass"))
        )
        gaps[a.layer].append(
            {
                "edge": e,
                "first": first,
                "last": last,
                "track": None,
                "c1": a.cross + out_offset,
                "c2": b.cross + in_offset,
                "from_port": out_port,
                "to_port": in_port,
            }
        )

    position = LANE_TITLE + LANE_PAD if lanes and down else (LANE_PAD if lanes else 0.0)
    labels = []
    for index, layer in enumerate(layers):
        extent = max([n.size_main for n in layer if not n.dummy] + [0.0])
        for n in layer:
            n.main = position + extent / 2
        position += extent
        segs = gaps[index]
        if not segs:
            continue
        tracks = assign_tracks(segs)
        near, far = 16.0, 28.0
        rows = {"target": [], "source": []}
        for s in segs:
            e = s["edge"]
            s["labelled"] = bool(e.label) and (
                (e.label_at == "target" and s["last"])
                or (e.label_at == "source" and s["first"])
            )
        for s in sorted(
            (s for s in segs if s["labelled"]),
            key=lambda s: s["c2"] if s["edge"].label_at == "target" else s["c1"],
        ):
            e = s["edge"]
            width, height = e.label_size()
            if not down:
                if e.label_at == "target":
                    far = max(far, width + 26)
                else:
                    near = max(near, width + 14)
                continue
            # 下向きの図は線が横に並ぶため、横幅が重なるラベルは段を分けて縦にずらす
            port = (e.index, "in" if e.label_at == "target" else "out")
            left = label_left(
                s["c2"] if e.label_at == "target" else s["c1"], width, port
            )
            stack = rows[e.label_at]
            for row in stack:
                if all(
                    left >= end + 6 or left + width + 6 <= start
                    for start, end in row["spans"]
                ):
                    break
            else:
                row = {"spans": [], "height": 0.0}
                stack.append(row)
            row["spans"].append((left, left + width))
            row["height"] = max(row["height"], height)
            s["row"] = row
        if down:
            for name, stack in rows.items():
                top = 6.0
                for row in stack:
                    row["middle"] = top + row["height"] / 2
                    top += row["height"] + 4
                if stack and name == "target":
                    far = max(far, top + 16)
                elif stack:
                    near = max(near, top + 6)
        gap = max(48.0, near + max(0, tracks - 1) * TRACK_GAP + far)
        for s in segs:
            if s["track"] is not None:
                s["at"] = position + near + s["track"] * TRACK_GAP
            if s["labelled"]:
                e = s["edge"]
                if down and len(rows["target"]) + len(rows["source"]) > 1:
                    base = (
                        near + max(0, tracks - 1) * TRACK_GAP
                        if e.label_at == "target"
                        else 0.0
                    )
                    middle = position + base + s["row"]["middle"]
                elif not tracks:
                    middle = position + gap / 2
                elif e.label_at == "target":
                    middle = (
                        position
                        + near
                        + (tracks - 1) * TRACK_GAP
                        + (gap - near - (tracks - 1) * TRACK_GAP) / 2
                    )
                else:
                    middle = position + near / 2
                side = "in" if e.label_at == "target" else "out"
                labels.append(
                    (
                        e,
                        middle,
                        s["c2"] if side == "in" else s["c1"],
                        (e.index, side) in below,
                        (e.index, side),
                    )
                )
        position += gap

    paths = []
    for e in edges:
        start, end = e.chain[0], e.chain[-1]
        points = [
            (
                start.main + start.size_main / 2,
                start.cross + offsets[(e.index, "out")][0],
            )
        ]
        for segs in gaps:
            for s in segs:
                if s["edge"] is e and s["track"] is not None:
                    points += [(s["at"], s["c1"]), (s["at"], s["c2"])]
        points.append(
            (end.main - end.size_main / 2, end.cross + offsets[(e.index, "in")][0])
        )
        paths.append((e, points))

    boxes = []
    for e, middle, cross, is_second, port in labels:
        width, height = e.label_size()
        if down:
            left = label_left(cross, width, port)
            boxes.append(
                (
                    e,
                    left,
                    middle - height / 2,
                    width,
                    height,
                    "end" if left < cross else "start",
                )
            )
        else:
            top = cross + 5 if is_second else cross - 5 - height
            boxes.append((e, middle - width / 2, top, width, height, "center"))

    margin = LANE_PAD if lanes else 0
    low = min(
        [n.cross - n.size_cross / 2 for n in real]
        + [band[0] for band in bands.values()]
    )
    high = max(
        [n.cross + n.size_cross / 2 for n in real]
        + [band[1] for band in bands.values()]
    )
    for _, points in paths:
        low = min([low] + [c for _, c in points])
        high = max([high] + [c for _, c in points])
    for _, left, top, width, height, _ in boxes:
        low = min(low, left if down else top)
        high = max(high, left + width if down else top + height)
    return {
        "paths": paths,
        "boxes": boxes,
        "bands": bands,
        "low": low,
        "cross": high - low,
        "main": position + margin,
    }


def choose(nodes, edges, lanes, layers, direction, available):
    plans = {
        "right": [(False, c) for c in (208, 196, 184, 172, 160, 148)],
        "down": [(True, c) for c in (240, 208, 176, 144)],
    }
    if direction in plans:
        # 指定した向きで収まらないときは、横スクロールにする前にもう一方の向きを試す
        order = plans[direction] + plans["down" if direction == "right" else "right"]
    else:
        order = plans["right"] + plans["down"] + [(False, 120), (True, 120)]
    for down, cap in order:
        result = compute(nodes, edges, lanes, layers, down, cap)
        width = result["cross"] if down else result["main"]
        if width <= available:
            return down, result, True
    return down, result, False


def rounded_path(points):
    clean = [points[0]]
    for p in points[1:]:
        if abs(p[0] - clean[-1][0]) < 0.5 and abs(p[1] - clean[-1][1]) < 0.5:
            continue
        if len(clean) > 1:
            (ax, ay), (bx, by) = clean[-2], clean[-1]
            if (abs(ax - bx) < 0.5 and abs(bx - p[0]) < 0.5) or (
                abs(ay - by) < 0.5 and abs(by - p[1]) < 0.5
            ):
                clean[-1] = p
                continue
        clean.append(p)
    parts = [f"M{clean[0][0]:.1f} {clean[0][1]:.1f}"]
    for before, corner, after in zip(clean, clean[1:], clean[2:]):
        first = abs(corner[0] - before[0]) + abs(corner[1] - before[1])
        second = abs(after[0] - corner[0]) + abs(after[1] - corner[1])
        r = min(8.0, first / 2, second / 2)
        x1, y1 = (
            corner[0] - (corner[0] - before[0]) / first * r,
            corner[1] - (corner[1] - before[1]) / first * r,
        )
        x2, y2 = (
            corner[0] + (after[0] - corner[0]) / second * r,
            corner[1] + (after[1] - corner[1]) / second * r,
        )
        parts.append(
            f"L{x1:.1f} {y1:.1f}Q{corner[0]:.1f} {corner[1]:.1f} {x2:.1f} {y2:.1f}"
        )
    parts.append(f"L{clean[-1][0]:.1f} {clean[-1][1]:.1f}")
    return "".join(parts)


def arrow_head(tip, down, toward_end):
    x, y = tip
    d = -10 if toward_end else 10
    if down:
        return f"M{x:.1f} {y:.1f}L{x - 5:.1f} {y + d:.1f}H{x + 5:.1f}Z"
    return f"M{x:.1f} {y:.1f}L{x + d:.1f} {y - 5:.1f}V{y + 5:.1f}Z"


def render_node(n, x, y, inline):
    style = (
        f"left:{x:.0f}px;top:{y:.0f}px;width:{n.width:.0f}px;height:{n.height:.0f}px"
    )
    if n.fields:
        rows = "".join(
            "<tr>" + "".join(f"<td>{inline(c)}</td>" for c in f) + "</tr>"
            for f in n.fields
        )
        return (
            f'<div class="diagram__node diagram__node--{n.kind} diagram__node--fields" style="{style}">'
            f'<p class="diagram__title">{inline(n.title)}</p><table><tbody>{rows}</tbody></table></div>'
        )
    text = f'<p class="diagram__text">{inline(n.text)}</p>' if n.text else ""
    return f'<div class="diagram__node diagram__node--{n.kind}" style="{style}"><p class="diagram__title">{inline(n.title)}</p>{text}</div>'


def render_diagram(block, where, inline, warn, available):
    nodes, edges, lanes = parse(block, where, warn)
    if not nodes:
        warn(f"{where}: diagram に nodes も edges もないため省略します")
        return ""
    direction = block.get("direction")
    if direction not in (None, "right", "down"):
        warn(
            f"{where}: diagram の direction '{direction}' は未対応です。自動で決めます"
        )
        direction = None
    assign_layers(nodes, edges)
    layers = order_layers(build_layers(nodes, edges), edges, lanes)
    down, result, fits = choose(nodes, edges, lanes, layers, direction, available)
    if not fits:
        warn(
            f"{where}: diagram が本文の幅に収まらず横スクロールになります。箱を減らすか、図を分けてください"
        )

    shift = 1 - result["low"]
    width, height = (
        (result["cross"], result["main"]) if down else (result["main"], result["cross"])
    )
    width, height = width + 2, height + 2

    def xy(main, cross):
        return (cross + shift, main + 1) if down else (main + 1, cross + shift)

    parts = []
    for i, (lane, (start, end)) in enumerate(result["bands"].items()):
        x, y = xy(0, start)
        # 隣のレーンと枠線を重ねるため、並ぶ方向だけ 1px 広げる
        w, h = (
            (end - start + 1, result["main"])
            if down
            else (result["main"], end - start + 1)
        )
        parts.append(
            f'<div class="diagram__lane" style="left:{x:.0f}px;top:{y:.0f}px;width:{w:.0f}px;height:{h:.0f}px">'
            f'<p class="diagram__lane-title">{inline(lane)}</p></div>'
        )
    lines = []
    for e, points in result["paths"]:
        at_start, at_end = e.back or e.both, not e.back or e.both
        tips = [xy(*points[0]), xy(*points[-1])]
        # 線の端が矢じりの先から出ないよう、矢じりの分だけ短くする
        trimmed = list(points)
        if at_start:
            trimmed[0] = (points[0][0] + 8, points[0][1])
        if at_end:
            trimmed[-1] = (points[-1][0] - 8, points[-1][1])
        kind = f" diagram__edge--{e.kind}" if e.kind else ""
        dashed = ' stroke-dasharray="6 5"' if e.dashed else ""
        heads = (arrow_head(tips[0], down, False) if at_start else "") + (
            arrow_head(tips[1], down, True) if at_end else ""
        )
        lines.append(
            f'<g class="diagram__edge{kind}"><path class="diagram__line" d="{rounded_path([xy(*p) for p in trimmed])}"{dashed}/>'
            f'<path class="diagram__head" d="{heads}"/></g>'
        )
    parts.append(
        f'<svg class="diagram__edges" width="{width:.0f}" height="{height:.0f}" viewBox="0 0 {width:.0f} {height:.0f}" aria-hidden="true">{"".join(lines)}</svg>'
    )
    for layer in layers:
        for n in layer:
            if n.dummy:
                continue
            x, y = xy(n.main, n.cross)
            parts.append(render_node(n, x - n.width / 2, y - n.height / 2, inline))
    for e, left, top, w, h, align in result["boxes"]:
        x, y = (left + shift, top + 1) if down else (left + 1, top + shift)
        parts.append(
            f'<span class="diagram__label" style="left:{x:.0f}px;top:{y:.0f}px;width:{w:.0f}px;height:{h:.0f}px;text-align:{align}">{inline(e.label)}</span>'
        )

    # 線の図はスクリーンリーダーで読めないため、つながりを文章でも出す
    relations = []
    for e in edges:
        joint = "と" if e.both else "から"
        label = f": {inline(e.label)}" if e.label else ""
        relations.append(
            f"<li>{inline(nodes[e.source].title)}{joint}{inline(nodes[e.target].title)}{'の双方向' if e.both else 'へ'}{label}</li>"
        )
    alt = (
        f'<ul class="dads-u-visually-hidden">{"".join(relations)}</ul>'
        if relations
        else ""
    )
    return f'<div class="diagram-wrap"><div class="diagram" style="--_width:{width:.0f}px;width:{width:.0f}px;height:{height:.0f}px">{"".join(parts)}</div></div>{alt}'
