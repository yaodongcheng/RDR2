# -*- coding: utf-8 -*-
"""渲染 rdr2-state-graph-multism/v1（多状态机/父子 State Machine）为深色 SVG。

机内边走正交避障路由：候选路径只走机框内通道、边框外圈和拐角。
端口按角色固定：**出边只从右/下中点离开，入边只进左/上中点**——
从结构上杜绝“同一边又入又出”，端口冲突恒为 0；直连（0 折）优先，
同角色端口复用时再按 `拐弯*100 + 长度*0.01` 取舍。
并行边分道：通道取**自由缝隙的中心**（不再贴着方框 24px 走），
通道坐标额外生成 ±7px（竖）/±5px（横）车道，并按与已选路径的
共线重叠长度计罚；最后再对仍重叠的内部线段平移一个车道（端口/拐折数不变）。
`--check` 拒绝仍会穿过非端点节点的边（fallback=0）并打印端口冲突数。
跨机边（cross_edges）仍画进 SVG 并保留在 JSON/边表，但工作台的聚焦视图
（根机/主事件机）会隐藏它们；只有「全部机」库存视图显示，避免长线穿过节点。
"""
import argparse
import json
import math
from html import escape
from pathlib import Path

THEME = {
    "bg": "#0a1118",
    "grid": "#16232d",
    "ink": "#e8eef3",
    "muted": "#9fb0bd",
    "dim": "#6f8493",
    "gold": "#e8b45a",
    "purple": "#c58cff",
    "red": "#d86b6b",
    "gray": "#8a9aa8",
    "green": "#6fbf8f",
    "solid": "#9fc0d6",
}
SEM = {"state": THEME["gold"], "failure": THEME["red"], "cleanup": THEME["gray"],
       "end": THEME["green"], "external": THEME["gray"]}


def validate(data):
    errs = []
    if data.get("schema") != "rdr2-state-graph-multism/v1":
        errs.append("schema 不是 rdr2-state-graph-multism/v1")
    machines = data.get("machines") or []
    ids = {m.get("id") for m in machines}
    if len(ids) != len(machines):
        errs.append("machine id 重复")
    for m in machines:
        nids = {n.get("id") for n in m.get("nodes") or []}
        for e in m.get("edges") or []:
            from_ok = e.get("from") in nids or (e.get("kind") == "initialization" and e.get("from") == "INIT")
            if not from_ok or e.get("to") not in nids:
                errs.append(f"{m.get('id')} {e.get('id')} 节点引用无效")
        if m.get("parent") and m["parent"] not in ids:
            errs.append(f"{m.get('id')} parent 无效")
        for n in m.get("nodes") or []:
            if not n.get("title"):
                errs.append(f"{m.get('id')}/{n.get('id')} 缺 title")
    by_id = {m['id']: m for m in machines}
    for m in machines:
        nids = [n.get('id') for n in m.get('nodes', [])]
        if len(nids) != len(set(nids)): errs.append(f"{m['id']} node id 重复")
        eids = [e.get('id') for e in m.get('edges', [])]
        if len(eids) != len(set(eids)): errs.append(f"{m['id']} edge id 重复")
        if m.get('entry') not in nids: errs.append(f"{m['id']} entry 无效")
        if m.get('parent') in by_id:
            p = by_id[m['parent']]
            if m.get('parent_state') not in {n['id'] for n in p['nodes']}:
                errs.append(f"{m['id']} parent_state 无效")
            if {'machine':m['id'], 'at_state':m.get('parent_state')} not in p.get('contains', []):
                errs.append(f"{m['id']} parent/contains 不对称")
    cross_ids = [c.get('id') for c in data.get('cross_edges', [])]
    if len(cross_ids) != len(set(cross_ids)): errs.append('cross edge id 重复')
    for c in data.get("cross_edges") or []:
        for endpoint in ('from', 'to'):
            ref = c.get(endpoint, {})
            m = by_id.get(ref.get('machine'))
            if not m or ref.get('node') not in {n['id'] for n in m['nodes']}:
                errs.append(f"{c.get('id')} {endpoint} machine/node 无效")
    counts = data.get('meta', {}).get('counts', {})
    actual = {'machines':len(machines), 'nodes':sum(len(m.get('nodes',[])) for m in machines),
              'edges':sum(len(m.get('edges',[])) for m in machines), 'cross_edges':len(data.get('cross_edges',[]))}
    for k,v in actual.items():
        if counts.get(k) != v: errs.append(f'count {k} 不符：{counts.get(k)} != {v}')
    lay = data.get("layout") or {}
    for m in machines:
        if m["id"] not in (lay.get("frames") or {}):
            errs.append(f"{m['id']} 缺 frame 布局")
        for n in m.get("nodes") or []:
            if n["id"] not in (lay.get("nodes", {}).get(m["id"], {})):
                errs.append(f"{m['id']}/{n['id']} 缺节点布局")
    return errs


def _box(data, machine, node):
    x, y, w, h = data["layout"]["nodes"][machine][node]
    return float(x), float(y), float(w), float(h)


def _center(box):
    x, y, w, h = box
    return x + w / 2, y + h / 2


def _side(box, side):
    x, y, w, h = box
    return {"top": (x + w / 2, y), "bottom": (x + w / 2, y + h),
            "left": (x, y + h / 2), "right": (x + w, y + h / 2)}[side]


def _wrap(text, n):
    text = str(text)
    if len(text) <= n:
        return [text]
    return [text[i:i + n] for i in range(0, len(text), n)]


def _node_svg(box, node, color, theme, open_machine=None, machine=None):
    x, y, w, h = box
    sem = SEM.get(node.get("kind", "state"), theme["gold"])
    extra = f' data-open="{escape(str(open_machine))}"' if open_machine else ""
    extra += f' data-machine="{escape(str(machine))}"' if machine else ""
    out = [f'<g class="node" data-node="{escape(str(node["id"]))}"{extra}>',
           f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="12" '
           f'fill="#101c25" stroke="{sem}" stroke-width="2.2"/>',
           f'<rect x="{x:.1f}" y="{y + 12:.1f}" width="6" height="{h - 24:.1f}" rx="3" fill="{color}"/>']
    if node.get("terminal"):
        badge = "FAIL" if node.get("kind") == "failure" else "END"
        out.append(f'<rect x="{x + w - 62:.1f}" y="{y + 10:.1f}" width="52" height="18" rx="9" '
                   f'fill="{sem}" fill-opacity=".2" stroke="{sem}"/>')
        out.append(f'<text x="{x + w - 36:.1f}" y="{y + 23:.1f}" font-family="Microsoft YaHei" '
                   f'font-size="10" font-weight="700" fill="{sem}" text-anchor="middle">{badge}</text>')
    ty = y + 24
    for line in _wrap(node["title"], 11 if w >= 200 else 6):
        out.append(f'<text x="{x + w / 2:.1f}" y="{ty:.1f}" font-family="Microsoft YaHei" '
                   f'font-size="14" font-weight="700" fill="{theme["ink"]}" text-anchor="middle">{escape(line)}</text>')
        ty += 17
    ty += 4
    for d in node.get("details") or []:
        for line in _wrap(d, 16 if w >= 200 else 9):
            out.append(f'<text x="{x + w / 2:.1f}" y="{ty:.1f}" font-family="Microsoft YaHei" '
                       f'font-size="10.5" fill="{theme["muted"]}" text-anchor="middle">{escape(line)}</text>')
            ty += 15
    if open_machine:
        out.append(f'<rect x="{x + w - 118:.1f}" y="{y + h - 24:.1f}" width="110" height="17" rx="8" '
                   f'fill="{theme["solid"]}" fill-opacity=".14" stroke="{theme["solid"]}" stroke-opacity=".55"/>')
        out.append(f'<text x="{x + w - 63:.1f}" y="{y + h - 12:.1f}" font-family="Microsoft YaHei" '
                   f'font-size="9.5" fill="{theme["solid"]}" text-anchor="middle">{escape(str(open_machine))} 嵌套 · 双击进入</text>')
    out.append("</g>")
    return out


def _label(x, y, text, color, theme, size=11.5):
    text = str(text)
    lines = text.split("\n")
    w = max(len(s) for s in lines) * size * 1.0 + 14
    h = len(lines) * (size + 5) + 6
    out = [f'<rect x="{x - w / 2:.1f}" y="{y - h / 2:.1f}" width="{w:.1f}" height="{h:.1f}" rx="5" '
           f'fill="{theme["bg"]}" fill-opacity=".96" stroke="{color}" stroke-opacity=".32"/>']
    for i, s in enumerate(lines):
        out.append(f'<text x="{x:.1f}" y="{y - h / 2 + size + 2 + i * (size + 5):.1f}" '
                   f'font-family="Microsoft YaHei" font-size="{size}" fill="{color}" '
                   f'text-anchor="middle">{escape(s)}</text>')
    return out


def _side_of(box, pt):
    x, y, w, h = box
    if abs(pt[0] - x) < 0.6: return "left"
    if abs(pt[0] - (x + w)) < 0.6: return "right"
    if abs(pt[1] - y) < 0.6: return "top"
    if abs(pt[1] - (y + h)) < 0.6: return "bottom"
    return None


def _node_boxes(data, machine):
    m = next(x for x in data["machines"] if x["id"] == machine)
    return {n["id"]: _box(data, machine, n["id"]) for n in m["nodes"]}


def _seg_clear(p, q, boxes, skip, margin=4.0):
    """Axis-aligned segment must not enter any non-endpoint node rect."""
    x1, y1 = p
    x2, y2 = q
    if abs(x1 - x2) > 0.5 and abs(y1 - y2) > 0.5:
        return False
    lox, hix = sorted((x1, x2))
    loy, hiy = sorted((y1, y2))
    for key, (x, y, w, h) in boxes.items():
        if key in skip:
            continue
        if hix < x - margin or lox > x + w + margin:
            continue
        if hiy < y - margin or loy > y + h + margin:
            continue
        if abs(y1 - y2) <= 0.5:
            if y - margin <= y1 <= y + h + margin:
                return False
        else:
            if x - margin <= x1 <= x + w + margin:
                return False
    return True


def _border_hit(pts, boxes):
    """A segment collinear with, and alongside, any node border is forbidden.

    This includes the edge's own endpoints: leaving a port must go outward,
    not run down along the box side.
    """
    for p, q in zip(pts, pts[1:]):
        x1, y1 = p
        x2, y2 = q
        for x, y, w, h in boxes.values():
            if abs(x1 - x2) <= 0.5:
                if (abs(x1 - x) <= 2.0 or abs(x1 - (x + w)) <= 2.0) and \
                        max(y1, y2) > y + 2 and min(y1, y2) < y + h - 2:
                    return True
            elif abs(y1 - y2) <= 0.5:
                if (abs(y1 - y) <= 2.0 or abs(y1 - (y + h)) <= 2.0) and \
                        max(x1, x2) > x + 2 and min(x1, x2) < x + w - 2:
                    return True
    return False


def _perpendicular_exit(pts, side, at_start=True):
    """First/last segment must leave/enter the box perpendicular to that side."""
    if len(pts) < 2:
        return False
    p, q = (pts[0], pts[1]) if at_start else (pts[-1], pts[-2])
    if side in ("left", "right"):
        if abs(p[1] - q[1]) > 0.5:
            return False
        dx = q[0] - p[0]
        return dx < -0.5 if side == "left" else dx > 0.5
    if abs(p[0] - q[0]) > 0.5:
        return False
    dy = q[1] - p[1]
    return dy < -0.5 if side == "top" else dy > 0.5


def _path_clear(pts, boxes, skip):
    if _border_hit(pts, boxes):
        return False
    return all(_seg_clear(p, q, boxes, skip) for p, q in zip(pts, pts[1:]))


def _dedupe(pts):
    out = []
    for p in pts:
        if not out or abs(p[0] - out[-1][0]) > 0.5 or abs(p[1] - out[-1][1]) > 0.5:
            out.append(p)
    if len(out) <= 2:
        return out
    res = [out[0]]
    for i in range(1, len(out) - 1):
        a, b, c = res[-1], out[i], out[i + 1]
        if (abs(a[0] - b[0]) < 0.5 and abs(b[0] - c[0]) < 0.5) or (
                abs(a[1] - b[1]) < 0.5 and abs(b[1] - c[1]) < 0.5):
            continue
        res.append(b)
    res.append(out[-1])
    return res


def _parallel_taken(others, orient, coord, lo, hi, tol=10):
    for pts in others:
        for p, q in zip(pts, pts[1:]):
            if orient == "v" and abs(p[0] - q[0]) < 0.5 and abs(p[0] - coord) <= tol:
                if min(max(p[1], q[1]), hi) - max(min(p[1], q[1]), lo) > 5:
                    return True
            if orient == "h" and abs(p[1] - q[1]) < 0.5 and abs(p[1] - coord) <= tol:
                if min(max(p[0], q[0]), hi) - max(min(p[0], q[0]), lo) > 5:
                    return True
    return False


def _snap_path(pts, boxes, skip, others, frame):
    """If a segment is alone in its gutter, snap it to the gutter centre."""
    pts = [tuple(p) for p in pts]
    base = pts
    base_ov = _overlap_len(base, others)
    cx = _gap_centers([(x, x + w) for x, y, w, h in boxes.values()],
                      frame["x"] + 10, frame["x"] + frame["w"] - 10)
    cy = _gap_centers([(y, y + h) for x, y, w, h in boxes.values()],
                      frame["y"] + 50, frame["y"] + frame["h"] - 10)
    for i in range(1, len(pts) - 2):
        p, q = pts[i], pts[i + 1]
        if abs(p[0] - q[0]) < 0.5 and cx:
            c = min(cx, key=lambda v: abs(p[0] - v))
            lo, hi = min(p[1], q[1]), max(p[1], q[1])
            if abs(p[0] - c) <= 20 and not _parallel_taken(others, "v", c, lo, hi):
                cand = list(pts)
                cand[i], cand[i + 1] = (c, p[1]), (c, q[1])
                if _path_clear(cand, boxes, skip):
                    pts = cand
        elif abs(p[1] - q[1]) < 0.5 and cy:
            c = min(cy, key=lambda v: abs(p[1] - v))
            lo, hi = min(p[0], q[0]), max(p[0], q[0])
            if abs(p[1] - c) <= 16 and not _parallel_taken(others, "h", c, lo, hi):
                cand = list(pts)
                cand[i], cand[i + 1] = (p[0], c), (q[0], c)
                if _path_clear(cand, boxes, skip):
                    pts = cand
    # A centred vertical may push a horizontal onto another edge's lane; slide
    # the horizontals first, and only revert the snap if overlap still grows.
    for _ in range(4):
        ov = _overlap_len(pts, others)
        if ov <= base_ov + 5:
            break
        improved = False
        for i in range(1, len(pts) - 2):
            p, q = pts[i], pts[i + 1]
            if abs(p[1] - q[1]) > 0.5:
                continue
            for dy in (6, -6, 12, -12):
                cand = list(pts)
                cand[i], cand[i + 1] = (p[0], p[1] + dy), (q[0], q[1] + dy)
                cand = _dedupe(cand)
                if len(cand) < 2 or not _path_clear(cand, boxes, skip):
                    continue
                if _overlap_len(cand, others) < ov - 1:
                    pts = cand
                    improved = True
                    break
            if improved:
                break
        if not improved:
            break
    if _overlap_len(pts, others) > base_ov + 5:
        return base
    return pts


def _shift_segments(pts, boxes, skip, placed):
    """Slide at most ONE interior segment by one lane to remove overlap.

    The plan already puts the segment on a centred channel or a +/-7 lane; a
    single 8px step keeps that centring. Repeated steps are forbidden: they
    would walk the line toward a node and destroy the gutter symmetry.
    """
    pts = [tuple(p) for p in pts]
    best = _overlap_len(pts, placed)
    if best <= 0 or len(pts) < 4:
        return pts
    for i in range(1, len(pts) - 2):
        p, q = pts[i], pts[i + 1]
        if abs(p[0] - q[0]) < 0.5:
            deltas = ((10, 0), (-10, 0))
        elif abs(p[1] - q[1]) < 0.5:
            deltas = ((0, 12), (0, -12))
        else:
            continue
        for dx, dy in deltas:
            cand = list(pts)
            cand[i] = (p[0] + dx, p[1] + dy)
            cand[i + 1] = (q[0] + dx, q[1] + dy)
            cand = _dedupe(cand)
            if len(cand) < 2 or not _path_clear(cand, boxes, skip):
                continue
            if _overlap_len(cand, placed) < best - 1:
                return cand
    return pts
    """Slide interior segments onto a free parallel lane to remove overlap.

    Ports and bend counts are unchanged: only a middle segment's two vertices
    move perpendicular to the segment.
    """
    pts = [tuple(p) for p in pts]
    best = _overlap_len(pts, placed)
    if best <= 0 or len(pts) < 4:
        return pts
    for _ in range(8):
        improved = False
        for i in range(1, len(pts) - 2):
            p, q = pts[i], pts[i + 1]
            if abs(p[0] - q[0]) < 0.5:
                deltas = ((10, 0), (-10, 0))
            elif abs(p[1] - q[1]) < 0.5:
                deltas = ((0, 12), (0, -12))
            else:
                continue
            for dx, dy in deltas:
                cand = list(pts)
                cand[i] = (p[0] + dx, p[1] + dy)
                cand[i + 1] = (q[0] + dx, q[1] + dy)
                cand = _dedupe(cand)
                if len(cand) < 2 or not _path_clear(cand, boxes, skip):
                    continue
                ov = _overlap_len(cand, placed)
                if ov < best - 1:
                    pts, best = cand, ov
                    improved = True
                    break
            if improved:
                break
        if not improved:
            break
    return pts


def _gap_centers(intervals, lo, hi):
    """Centres of the free gaps between merged box intervals."""
    iv = sorted(intervals)
    out = set()
    prev = None
    for a, b in iv:
        if prev is None:
            prev = [a, b]
        elif a <= prev[1] + 1:
            prev[1] = max(prev[1], b)
        else:
            if a - prev[1] > 36:
                out.add(round((prev[1] + a) / 2.0, 1))
            prev = [a, b]
    if prev is not None:
        if prev[0] - lo > 36:
            out.add(round((lo + prev[0]) / 2.0, 1))
        if hi - prev[1] > 36:
            out.add(round((prev[1] + hi) / 2.0, 1))
    return out


def _route_context(data, machine, edge):
    boxes = _node_boxes(data, machine)
    skip = {edge["from"], edge["to"]}
    frame = data["layout"]["frames"][machine]
    # Channels are the CENTRES of free gaps, not 24px beside a box: a lone edge
    # in a 100px gutter should sit in the middle, not hug one node.
    def centers(intervals, lo, hi):
        iv = sorted(intervals)
        out = set()
        prev = None
        for a, b in iv:
            if prev is None:
                prev = [a, b]
            elif a <= prev[1] + 1:
                prev[1] = max(prev[1], b)
            else:
                if a - prev[1] > 36:
                    out.add(round((prev[1] + a) / 2.0, 1))
                prev = [a, b]
        if prev is not None:
            if prev[0] - lo > 36:
                out.add(round((lo + prev[0]) / 2.0, 1))
            if hi - prev[1] > 36:
                out.add(round((prev[1] + hi) / 2.0, 1))
        return out

    xs = centers([(x, x + w) for x, y, w, h in boxes.values()],
                 frame["x"] + 10, frame["x"] + frame["w"] - 10)
    ys = centers([(y, y + h) for x, y, w, h in boxes.values()],
                 frame["y"] + 50, frame["y"] + frame["h"] - 10)
    # Outer margins are also centred between the frame edge and the outer nodes.
    minx = min(x for x, y, w, h in boxes.values())
    maxx = max(x + w for x, y, w, h in boxes.values())
    miny = min(y for x, y, w, h in boxes.values())
    maxy = max(y + h for x, y, w, h in boxes.values())
    xs.add(round((frame["x"] + minx) / 2.0, 1))
    xs.add(round((maxx + frame["x"] + frame["w"]) / 2.0, 1))
    ys.add(round((frame["y"] + 46 + miny) / 2.0, 1))
    ys.add(round((maxy + frame["y"] + frame["h"]) / 2.0, 1))
    # Perimeter channels: last resort that is clear of every node in this frame.
    top, bot = frame["y"] - 18, frame["y"] + frame["h"] + 18
    left, right = frame["x"] - 18, frame["x"] + frame["w"] + 18
    xs.update((left, right))
    ys.update((top, bot))
    return boxes, skip, xs, ys


def _overlap_len(pts, placed):
    """Collinear overlap length against already placed routes (edge separation)."""
    total = 0.0
    for p, q in zip(pts, pts[1:]):
        for other in placed:
            for r, s in zip(other, other[1:]):
                if abs(p[0] - q[0]) <= 0.5 and abs(r[0] - s[0]) <= 0.5 and abs(p[0] - r[0]) < 5:
                    lo = max(min(p[1], q[1]), min(r[1], s[1]))
                    hi = min(max(p[1], q[1]), max(r[1], s[1]))
                    if hi > lo:
                        total += hi - lo
                elif abs(p[1] - q[1]) <= 0.5 and abs(r[1] - s[1]) <= 0.5 and abs(p[1] - r[1]) < 5:
                    lo = max(min(p[0], q[0]), min(r[0], s[0]))
                    hi = min(max(p[0], q[0]), max(r[0], s[0]))
                    if hi > lo:
                        total += hi - lo
    return total


def _route_side_paths(data, machine, edge):
    """Best clear path for every (source side, target side) port pair.

    Each state box has four side-midpoint ports; the caller picks the pair that
    minimises shared ports first, then bends, then length.
    """
    a_box = _box(data, machine, edge["from"])
    b_box = _box(data, machine, edge["to"])
    boxes, skip, xs, ys = _route_context(data, machine, edge)
    # Lane variants: parallel edges can spread across the gutter instead of
    # stacking on the centreline. Horizontal gaps get wider lanes (12/24px)
    # because a bundle of dashed edges is hardest to read there.
    xs = {v for x in xs for v in (x - 12.0, x, x + 12.0)}
    ys = {v for y in ys for v in (y - 24.0, y - 12.0, y, y + 12.0, y + 24.0)}
    # Role-based ports: outgoing edges leave from right/bottom, incoming edges
    # enter left/top. This makes "same side in and out" impossible by design and
    # keeps the left-to-right / top-to-bottom reading direction.
    sides_out = ("right", "bottom")
    sides_in = ("left", "top")
    paths = {}
    for sa in sides_out:
        a = _side(a_box, sa)
        for sb in sides_in:
            b = _side(b_box, sb)
            best = None

            def consider(pts):
                nonlocal best
                pts = _dedupe(pts)
                if len(pts) < 2:
                    return
                if not _perpendicular_exit(pts, sa) or not _perpendicular_exit(pts, sb, at_start=False):
                    return
                if not _path_clear(pts, boxes, skip):
                    return
                bends = len(pts) - 2
                length = sum(abs(p[0] - q[0]) + abs(p[1] - q[1]) for p, q in zip(pts, pts[1:]))
                key = (bends, round(length, 1))
                if best is None or key < best[0]:
                    best = (key, pts)

            if abs(a[0] - b[0]) < 0.5 or abs(a[1] - b[1]) < 0.5:
                consider([a, b])
            consider([a, (b[0], a[1]), b])
            consider([a, (a[0], b[1]), b])
            for y in ys:
                consider([a, (a[0], y), (b[0], y), b])
            for x in xs:
                consider([a, (x, a[1]), (x, b[1]), b])
            if best is None:
                # Corner routes for edge-of-grid INIT/EXT nodes.
                for y in ys:
                    for x in xs:
                        consider([a, (a[0], y), (x, y), (x, b[1]), b])
                        consider([a, (x, a[1]), (x, y), (b[0], y), b])
            if best is not None:
                paths[(sa, sb)] = (best[0][0], best[0][1], best[1])
    return paths


def _route_in_machine(data, machine, edge, a_box=None, b_box=None):
    """Clearest shortest route with midpoint ports; used as a fallback."""
    paths = _route_side_paths(data, machine, edge)
    if not paths:
        return None
    return min(paths.values(), key=lambda v: (v[0], v[1]))[2]


def _label_point(pts):
    """Midpoint along the route (not the vertex average, which can sit in a node)."""
    segs = []
    total = 0.0
    for p, q in zip(pts, pts[1:]):
        d = abs(p[0] - q[0]) + abs(p[1] - q[1])
        segs.append((p, q, d))
        total += d
    if total <= 0:
        return pts[0]
    want = total / 2.0
    for p, q, d in segs:
        if want <= d:
            r = want / d if d else 0
            x = p[0] + (q[0] - p[0]) * r
            y = p[1] + (q[1] - p[1]) * r
            if abs(p[1] - q[1]) < 0.5:
                y -= 11
            else:
                x += 18
            return x, y
        want -= d
    return pts[-1]


_ROUTE_STATS = {"clear": 0, "fallback": 0}
_PORT_STATS = {"ports": 0, "shared_edges": 0}
_PORT_PLAN = {}


def _edge(data, machine, edge, color, theme, cross=False):
    init = edge.get("kind") == "initialization"
    # INIT has no box of its own: the initial value is a local badge on the target.
    a_box = None if init else _box(data, machine, edge["from"])
    b_box = _box(data, machine, edge["to"])
    routed = None
    if init:
        # Declaration write: a local "初值" badge above the target, not a long
        # route from the INIT grid cell (which reads as a false backward edge).
        x, y, w, h = b_box
        a = (x + 76, y - 28)
        b = (x + 76, y)
        pts = [a, b]
        _ROUTE_STATS["clear"] += 1
    elif edge["from"] == edge["to"]:
        x, y, w, h = a_box
        a = (x + w * 0.72, y)
        b = (x + w, y + h * 0.35)
        pts = [a, (a[0], y - 42), (x + w + 32, y - 42), (x + w + 32, y + h * 0.35), b]
    else:
        routed = _PORT_PLAN.get(edge["id"]) or _route_in_machine(data, machine, edge, a_box, b_box)
        if routed is not None:
            _ROUTE_STATS["clear"] += 1
            pts = routed
        else:
            _ROUTE_STATS["fallback"] += 1
            ac = _center(a_box)
            bc = _center(b_box)
            dx, dy = bc[0] - ac[0], bc[1] - ac[1]
            if abs(dy) >= abs(dx):
                a = _side(a_box, "bottom" if dy > 0 else "top")
                b = _side(b_box, "top" if dy > 0 else "bottom")
                my = (a[1] + b[1]) / 2
                pts = [a, b] if abs(a[0] - b[0]) < 2 else [a, (a[0], my), (b[0], my), b]
            else:
                a = _side(a_box, "right" if dx > 0 else "left")
                b = _side(b_box, "left" if dx > 0 else "right")
                mx = (a[0] + b[0]) / 2
                pts = [a, b] if abs(a[1] - b[1]) < 2 else [a, (mx, a[1]), (mx, b[1]), b]
    style = 'inferred' if edge.get('source_case_status') == 'reconstructed_missing_case' else edge.get("style", "solid")
    dash = ' stroke-dasharray="3 5"' if style == "inferred" else (
        ' stroke-dasharray="10 8"' if style == "write" else "")
    marker = "arrowPurple" if style == "inferred" else ("arrowGold" if style == "write" else "arrow")
    d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    route_attr = ' data-route="fallback"' if (routed is None and edge["from"] != edge["to"] and not init) else ""
    out = [f'<g class="edge" data-edge="{escape(str(edge["id"]))}" data-machine="{machine}"{route_attr}>',
           f'<title>{escape(edge.get("condition", ""))} / {escape(edge.get("source", ""))}</title>',
           f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.1" {dash} marker-end="url(#{marker})"/>']
    label = ("初值 " + str(edge.get("source", ""))) if init else (edge.get("label") or edge.get("condition") or "")
    if machine != "M7":
        lx, ly = _label_point(pts)
        out += _label(lx, ly, label, color, theme)
    out.append("</g>")
    return out


def _cross(data, c, theme):
    a_box = _box(data, c["from"]["machine"], c["from"]["node"])
    b_box = _box(data, c["to"]["machine"], c["to"]["node"])
    ac, bc = _center(a_box), _center(b_box)
    dx, dy = bc[0] - ac[0], bc[1] - ac[1]
    if abs(dx) >= abs(dy):
        a = _side(a_box, "right" if dx > 0 else "left")
        b = _side(b_box, "left" if dx > 0 else "right")
        mx = (a[0] + b[0]) / 2
        pts = [a, (mx, a[1]), (mx, b[1]), b]
    else:
        a = _side(a_box, "bottom" if dy > 0 else "top")
        b = _side(b_box, "top" if dy > 0 else "bottom")
        my = (a[1] + b[1]) / 2
        pts = [a, (a[0], my), (b[0], my), b]
    style = 'inferred' if c.get('source_case_status') == 'reconstructed_missing_case' else c.get("style", "write")
    color = theme["purple"] if style == "inferred" else (theme["solid"] if style == "call" else theme["gold"])
    marker = "arrowPurple" if style == "inferred" else ("arrow" if style == "call" else "arrowGold")
    dash = ' stroke-dasharray="3 5"' if style == "inferred" else ' stroke-dasharray="10 8"'
    d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    out = [f'<g class="cross-edge" data-edge="{escape(str(c["id"]))}" data-cross="1">',
           f'<title>{escape(c.get("condition", ""))} / {escape(c.get("source", ""))}</title>',
           f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.3" {dash} marker-end="url(#{marker})"/>']
    out += _label(sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts),
                  c.get("label") or c.get("condition") or "", color, theme)
    out.append("</g>")
    return out


def render(data, theme="dark"):
    T = THEME
    lay = data["layout"]
    W, H = lay["canvas"]["w"], lay["canvas"]["h"] + 380
    _ROUTE_STATS["clear"] = 0
    _ROUTE_STATS["fallback"] = 0
    _PORT_PLAN.clear()
    _PORT_STATS["ports"] = 0
    _PORT_STATS["shared_edges"] = 0
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">']
    out.append(f'''<defs>
<pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse"><path d="M32 0H0V32" fill="none" stroke="{T["grid"]}"/></pattern>
<marker id="arrow" markerWidth="10" markerHeight="10" refX="9" refY="4" orient="auto"><path d="M0,0 L10,4 L0,8 z" fill="{T["solid"]}"/></marker>
<marker id="arrowGold" markerWidth="10" markerHeight="10" refX="9" refY="4" orient="auto"><path d="M0,0 L10,4 L0,8 z" fill="{T["gold"]}"/></marker>
<marker id="arrowPurple" markerWidth="10" markerHeight="10" refX="9" refY="4" orient="auto"><path d="M0,0 L10,4 L0,8 z" fill="{T["purple"]}"/></marker>
</defs>''')
    out.append(f'<rect width="{W}" height="{H}" fill="{T["bg"]}"/><rect width="{W}" height="{H}" fill="url(#grid)" opacity=".5"/>')
    out.append(f'<text x="50" y="46" font-family="Microsoft YaHei" font-size="26" font-weight="700" fill="{T["ink"]}">{escape(data["meta"]["title"])}</text>')
    _machines = data.get('machines') or []
    _root = (data.get('meta') or {}).get('root_machine') or (_machines[0]['id'] if _machines else '')
    _links = [(m['id'], c['at_state'], c['machine']) for m in _machines for c in (m.get('contains') or [])]
    _caption = f'{len(_machines)} 个状态变量 = {len(_machines)} 个 State Machine；根机 {_root}'
    if _links:
        _caption += '；' + '；'.join(f'{p}.{at} 是 {ch} 的内层状态机' for p, at, ch in _links[:2])
    out.append(f'<text x="50" y="78" font-family="Microsoft YaHei" font-size="13" fill="{T["muted"]}">{escape(_caption)}；虚线=跨状态机写入，紫点线=推断</text>')
    # frames first
    for m in data["machines"]:
        f = lay["frames"][m["id"]]
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        color = m.get("color", T["solid"])
        out.append(f'<g class="machine" data-machine="{m["id"]}">')
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="#0f1a22" fill-opacity=".72" stroke="{color}" stroke-opacity=".55" stroke-width="1.6"/>')
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="46" rx="16" fill="{color}" fill-opacity=".13"/>')
        out.append(f'<text x="{x+20}" y="{y+28}" font-family="Microsoft YaHei" font-size="19" font-weight="700" fill="{color}">{escape(m["id"] + " · " + m["name"])}</text>')
        code = m["var"] + " · cases " + m.get("cases", "")
        out.append(f'<text x="{x+w-18}" y="{y+28}" font-family="Consolas,monospace" font-size="11" fill="{T["dim"]}" text-anchor="end">{escape(code)}</text>')
        if m.get("init_note"):
            out.append(f'<text x="{x+20}" y="{y+h-14}" font-family="Microsoft YaHei" font-size="11" fill="{T["dim"]}">{escape(m["init_note"])}</text>')
        if m.get("machine_note"):
            out.append(f'<text x="{x+20}" y="{y+h-30}" font-family="Microsoft YaHei" font-size="11" fill="{T["muted"]}">{escape(m["machine_note"])}</text>')
        out.append("</g>")
    # Parent captions come from source-backed metadata, not a hard-coded M1.4/M4 pair.
    for child in data['machines']:
        if not child.get('parent'): continue
        frame=lay['frames'][child['id']]
        caption=f"{child['id']} 在 {child['parent']}.{child.get('parent_state')} 内执行（源码调用关系）"
        out.append(f'<g class="anno" data-anno="{child["id"]}"><text x="{frame["x"]+20}" y="{frame["y"]+56}" font-family="Microsoft YaHei" font-size="12" fill="{T["solid"]}">{escape(caption)}</text></g>')
    # nodes
    for m in data["machines"]:
        for n in m["nodes"]:
            if n.get("hidden"):
                continue
            box = _box(data, m["id"], n["id"])
            choices=[c['machine'] for c in m.get('contains',[]) if c.get('at_state')==n['id']]
            inner={x['id'] for x in data['machines'] if x.get('role')=='inner'}
            om=next((x for x in choices if x in inner),choices[0] if choices else None)
            out += _node_svg(box, n, m.get("color", T["solid"]), T, om, m["id"])
    # Port plan: per machine, pick the least-shared side-midpoint pair first,
    # then fewest bends, then shortest path. Every edge keeps its chosen path.
    _PORT_PLAN.clear()
    path_cache = {}
    for m in data["machines"]:
        used_in = {}
        used_out = {}
        work = []
        for e in m["edges"]:
            if e["from"] == e["to"] or e.get("kind") == "initialization" or e.get("hidden"):
                continue
            paths = path_cache.get(e["id"])
            if paths is None:
                paths = _route_side_paths(data, m["id"], e)
                path_cache[e["id"]] = paths
            if paths:
                work.append((len(paths), e["id"], e, paths))
        # Most constrained edges pick first, so they are not starved of free ports.
        placed = []
        for _, _, e, paths in sorted(work, key=lambda x: (x[0], x[1])):
            scored = []
            for (sa, sb), (bends, length, pts) in paths.items():
                share = used_out.get((e["from"], sa), 0) + used_in.get((e["to"], sb), 0)
                cross = (used_in.get((e["from"], sa), 0) > 0) or (used_out.get((e["to"], sb), 0) > 0)
                scored.append((bends, share, length, cross, sa, sb, pts, _overlap_len(pts, placed)))
            if not scored:
                continue
            # Soft trade-off instead of a hard cross-role pool: an in/out side
            # reuse costs 40, but a long collinear overlap costs 0.6/px, so the
            # router may choose a 1-bend cross-role path over a 2-bend overlap.
            bends, share, length, cross, sa, sb, pts, overlap = min(
                scored,
                key=lambda s: (s[0] * 100.0 + s[3] * 120.0 + s[1] * 12.0 + s[7] * 1.0 + s[2] * 0.01,
                               s[1], s[2]))
            _PORT_PLAN[e["id"]] = pts
            placed.append(pts)
            _PORT_STATS["ports"] += 2
            if share > 0:
                _PORT_STATS["shared_edges"] += 1
            used_out[(e["from"], sa)] = used_out.get((e["from"], sa), 0) + 1
            used_in[(e["to"], sb)] = used_in.get((e["to"], sb), 0) + 1
    # Lane de-overlap: slide a later edge's interior segment by one lane when
    # it collides with an earlier route (ports and bends stay unchanged).
    shifted = []
    for m in data["machines"]:
        boxes = _node_boxes(data, m["id"])
        for e in m["edges"]:
            pts = _PORT_PLAN.get(e["id"])
            if not pts:
                continue
            skip = {e["from"], e["to"]}
            new_pts = _shift_segments(pts, boxes, skip, shifted)
            new_pts = _snap_path(new_pts, boxes, skip, shifted, data["layout"]["frames"][m["id"]])
            _PORT_PLAN[e["id"]] = new_pts
            shifted.append(new_pts)
    # No post-hoc repair: sequential repair can flip two edges between each
    # other's corridors and end up adding a bend. The weighted score above is
    # applied once, most-constrained edge first.
    # Recompute the shared-port metric from the final plan.
    used_in, used_out = {}, {}
    for m in data["machines"]:
        for e in m["edges"]:
            if e["from"] == e["to"] or e.get("kind") == "initialization" or e.get("hidden"):
                continue
            pts = _PORT_PLAN.get(e["id"])
            if not pts:
                continue
            sa = _side_of(_box(data, m["id"], e["from"]), pts[0])
            sb = _side_of(_box(data, m["id"], e["to"]), pts[-1])
            if sa is not None:
                used_out[(e["from"], sa)] = used_out.get((e["from"], sa), 0) + 1
            if sb is not None:
                used_in[(e["to"], sb)] = used_in.get((e["to"], sb), 0) + 1
    _PORT_STATS["shared_edges"] = 0
    for m in data["machines"]:
        for e in m["edges"]:
            if e["from"] == e["to"] or e.get("kind") == "initialization" or e.get("hidden"):
                continue
            pts = _PORT_PLAN.get(e["id"])
            if not pts:
                continue
            sa = _side_of(_box(data, m["id"], e["from"]), pts[0])
            sb = _side_of(_box(data, m["id"], e["to"]), pts[-1])
            # Only IN/OUT on the same side is counted as a conflict; several
            # edges of the same direction may fan out from one side.
            if (sa is not None and used_in.get((e["from"], sa), 0) > 0) or \
                    (sb is not None and used_out.get((e["to"], sb), 0) > 0):
                _PORT_STATS["shared_edges"] += 1
    # internal edges
    for m in data["machines"]:
        for e in m["edges"]:
            if e.get("hidden"):
                continue
            style = e.get("style", "solid")
            color = T["solid"] if style != "inferred" else T["purple"]
            out += _edge(data, m["id"], e, color, T)
    # cross edges
    for c in data.get("cross_edges") or []:
        out += _cross(data, c, T)
    # legend: always below all machine frames (avoids overlapping tall canvases)
    lx, ly = 60, lay["canvas"]["h"] + 20
    out.append(f'<rect x="{lx}" y="{ly}" width="700" height="330" rx="12" fill="#0f1a22" stroke="#314553"/>')
    out.append(f'<text x="{lx+18}" y="{ly+28}" font-family="Microsoft YaHei" font-size="15" font-weight="700" fill="{T["ink"]}">读法 / 层级</text>')
    for i, (label, color, dash) in enumerate([
        ("机内顺序：条件满足 → 下一状态", T["solid"], ""),
        ("跨状态机写入（父/其他变量）", T["gold"], ' stroke-dasharray="10 8"'),
        ("待核/人工推断的来源关系（非确定迁移）", T["purple"], ' stroke-dasharray="3 5"'),
    ]):
        yy = ly + 58 + i * 28
        out.append(f'<path d="M{lx+18} {yy} H{lx+88}" stroke="{color}" stroke-width="2.2" {dash} marker-end="url(#arrow)"/>')
        out.append(f'<text x="{lx+98}" y="{yy+4}" font-family="Microsoft YaHei" font-size="11" fill="{T["muted"]}">{escape(label)}</text>')
    out.append(f'<text x="{lx+18}" y="{ly+154}" font-family="Microsoft YaHei" font-size="11" fill="{T["muted"]}">金边=源码步骤；红边=失败/异常；灰边=清理；绿边=返回完成（不自动等于线程结束）</text>')
    out.append(f'<text x="{lx+18}" y="{ly+180}" font-family="Microsoft YaHei" font-size="11" fill="{T["gold"]}">节点标题/边标签是玩法话术；源码行号在边表/详情里</text>')
    event = (data.get('meta') or {}).get('event')
    _inner = next((m for m in _machines if m.get('role') == 'inner'), None)
    out.append(f'<text x="{lx+18}" y="{ly+206}" font-family="Microsoft YaHei" font-size="11" fill="{T["gold"]}">{escape(_root)} 是根机；{len(_machines)} 个账本分组，跨机调用/写入见 cross_edges 与边表</text>')
    if _inner:
        out.append(f'<text x="{lx+18}" y="{ly+232}" font-family="Microsoft YaHei" font-size="11" fill="{T["muted"]}">内层 {_inner["id"]} = {_inner["var"]}；分组不是独立进程</text>')
    else:
        out.append(f'<text x="{lx+18}" y="{ly+232}" font-family="Microsoft YaHei" font-size="11" fill="{T["muted"]}">分组不是独立进程；节点/边标题是分析标签</text>')
    if event == 'beat_dark_alley_stabber':
        out.append(f'<text x="{lx+18}" y="{ly+258}" font-family="Microsoft YaHei" font-size="11" fill="{T["gold"]}">8–13 没有出边；14 只由 4/7/EXT 进入</text>')
        out.append(f'<text x="{lx+18}" y="{ly+284}" font-family="Microsoft YaHei" font-size="11" fill="{T["muted"]}">7→7 自环：她被打/套索/捆绑 → 清任务，仍在7</text>')
    else:
        out.append(f'<text x="{lx+18}" y="{ly+258}" font-family="Microsoft YaHei" font-size="11" fill="{T["muted"]}">源码行号在来源列；节点/边标题是分析标签</text>')
    out.append(f'<text x="{lx+18}" y="{ly+310}" font-family="Microsoft YaHei" font-size="11" fill="{T["muted"]}">初值：目标节点上方的小标记“初值 Lxxx”，不从 INIT 格拉长线</text>')
    out.append("</svg>")
    out[0] = out[0].replace(
        "<svg ",
        f'<svg data-route-clear="{_ROUTE_STATS["clear"]}" data-route-fallback="{_ROUTE_STATS["fallback"]}" '
        f'data-port-shared="{_PORT_STATS["shared_edges"]}" ',
        1)
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=str(Path(r"D:\BrainMaker\大镖客2解包分析\export\story\state_graph_023_multism.json")))
    ap.add_argument("--out", default="")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    data = json.loads(Path(args.json).read_text(encoding="utf-8"))
    errs = validate(data)
    if errs:
        print("[check] FAIL")
        for e in errs:
            print(" -", e)
        return 1
    if args.check:
        render(data)  # route pass: every internal edge must have a node-free orthogonal path
        c = data["meta"]["counts"]
        print(f"[check] routes {_ROUTE_STATS['clear']} clear / {_ROUTE_STATS['fallback']} fallback · "
              f"ports {_PORT_STATS['ports']} / shared-port edges {_PORT_STATS['shared_edges']}")
        if _ROUTE_STATS["fallback"]:
            print(f"[check] FAIL {c['machines']} machines: {_ROUTE_STATS['fallback']} edges have no node-free route")
            return 1
        print(f"[check] PASS {c['machines']} machines / {c['nodes']} nodes / {c['edges']} edges / {c['cross_edges']} cross_edges")
        return 0
    svg = render(data)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(svg, encoding="utf-8")
        print("[render]", args.out)
    else:
        print(svg[:200])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())