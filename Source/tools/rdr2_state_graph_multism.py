# -*- coding: utf-8 -*-
"""渲染 rdr2-state-graph-multism/v1（多状态机/父子 State Machine）为深色 SVG。"""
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
            if e.get("from") not in nids or e.get("to") not in nids:
                errs.append(f"{m.get('id')} {e.get('id')} 节点引用无效")
        if m.get("parent") and m["parent"] not in ids:
            errs.append(f"{m.get('id')} parent 无效")
        for n in m.get("nodes") or []:
            if not n.get("title"):
                errs.append(f"{m.get('id')}/{n.get('id')} 缺 title")
    for c in data.get("cross_edges") or []:
        if c.get("from", {}).get("machine") not in ids or c.get("to", {}).get("machine") not in ids:
            errs.append(f"{c.get('id')} machine 无效")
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


def _node_svg(box, node, color, theme, open_machine=None):
    x, y, w, h = box
    sem = SEM.get(node.get("kind", "state"), theme["gold"])
    extra = f' data-open="{escape(str(open_machine))}"' if open_machine else ""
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
                   f'font-size="9.5" fill="{theme["solid"]}" text-anchor="middle">M4 嵌套 · 双击进入</text>')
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


def _edge(data, machine, edge, color, theme, cross=False):
    a_box = _box(data, machine, edge["from"])
    b_box = _box(data, machine, edge["to"])
    if edge["from"] == edge["to"]:
        x, y, w, h = a_box
        a = (x + w * 0.72, y)
        b = (x + w, y + h * 0.35)
        pts = [a, (a[0], y - 42), (x + w + 32, y - 42), (x + w + 32, y + h * 0.35), b]
    else:
        ac = _center(a_box)
        bc = _center(b_box)
        dx, dy = bc[0] - ac[0], bc[1] - ac[1]
        if abs(dy) >= abs(dx):
            a = _side(a_box, "bottom" if dy > 0 else "top")
            b = _side(b_box, "top" if dy > 0 else "bottom")
            my = (a[1] + b[1]) / 2
            if abs(a[0] - b[0]) < 2:
                pts = [a, b]
            else:
                pts = [a, (a[0], my), (b[0], my), b]
        else:
            a = _side(a_box, "right" if dx > 0 else "left")
            b = _side(b_box, "left" if dx > 0 else "right")
            mx = (a[0] + b[0]) / 2
            if abs(a[1] - b[1]) < 2:
                pts = [a, b]
            else:
                pts = [a, (mx, a[1]), (mx, b[1]), b]
    style = edge.get("style", "solid")
    dash = ' stroke-dasharray="3 5"' if style == "inferred" else (
        ' stroke-dasharray="10 8"' if style == "write" else "")
    marker = "arrowPurple" if style == "inferred" else ("arrowGold" if style == "write" else "arrow")
    d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    out = [f'<g class="edge" data-edge="{escape(str(edge["id"]))}" data-machine="{machine}">',
           f'<title>{escape(edge.get("condition", ""))} / {escape(edge.get("source", ""))}</title>',
           f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.1" {dash} marker-end="url(#{marker})"/>']
    label = edge.get("label") or edge.get("condition") or ""
    if machine != "M7":
        lx = sum(p[0] for p in pts) / len(pts)
        ly = sum(p[1] for p in pts) / len(pts)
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
    style = c.get("style", "write")
    color = theme["purple"] if style == "inferred" else (theme["solid"] if style == "call" else theme["gold"])
    marker = "arrowPurple" if style == "inferred" else ("arrow" if style == "call" else "arrowGold")
    dash = ' stroke-dasharray="3 5"' if style == "inferred" else ' stroke-dasharray="10 8"'
    d = "M " + " L ".join(f"{x:.1f} {y:.1f}" for x, y in pts)
    out = [f'<g class="cross-edge" data-edge="{escape(str(c["id"]))}">',
           f'<title>{escape(c.get("condition", ""))} / {escape(c.get("source", ""))}</title>',
           f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.3" {dash} marker-end="url(#{marker})"/>']
    out += _label(sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts),
                  c.get("label") or c.get("condition") or "", color, theme)
    out.append("</g>")
    return out


def render(data, theme="dark"):
    T = THEME
    lay = data["layout"]
    W, H = lay["canvas"]["w"], lay["canvas"]["h"]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">']
    out.append(f'''<defs>
<pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse"><path d="M32 0H0V32" fill="none" stroke="{T["grid"]}"/></pattern>
<marker id="arrow" markerWidth="10" markerHeight="10" refX="9" refY="4" orient="auto"><path d="M0,0 L10,4 L0,8 z" fill="{T["solid"]}"/></marker>
<marker id="arrowGold" markerWidth="10" markerHeight="10" refX="9" refY="4" orient="auto"><path d="M0,0 L10,4 L0,8 z" fill="{T["gold"]}"/></marker>
<marker id="arrowPurple" markerWidth="10" markerHeight="10" refX="9" refY="4" orient="auto"><path d="M0,0 L10,4 L0,8 z" fill="{T["purple"]}"/></marker>
</defs>''')
    out.append(f'<rect width="{W}" height="{H}" fill="{T["bg"]}"/><rect width="{W}" height="{H}" fill="url(#grid)" opacity=".5"/>')
    out.append(f'<text x="50" y="46" font-family="Microsoft YaHei" font-size="26" font-weight="700" fill="{T["ink"]}">{escape(data["meta"]["title"])}</text>')
    out.append(f'<text x="50" y="78" font-family="Microsoft YaHei" font-size="13" fill="{T["muted"]}">'
               f'7 个状态变量 = 7 个 State Machine；M4 是 M1.4 的内层状态机；虚线=跨状态机写入，紫点线=推断</text>')
    # frames first
    for m in data["machines"]:
        f = lay["frames"][m["id"]]
        x, y, w, h = f["x"], f["y"], f["w"], f["h"]
        color = m.get("color", T["solid"])
        out.append(f'<g class="machine" data-machine="{m["id"]}">')
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="#0f1a22" fill-opacity=".72" stroke="{color}" stroke-opacity=".55" stroke-width="1.6"/>')
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="46" rx="16" fill="{color}" fill-opacity=".13"/>')
        out.append(f'<text x="{x+20}" y="{y+28}" font-family="Microsoft YaHei" font-size="19" font-weight="700" fill="{color}">{escape(m["name"])}</text>')
        code = m["var"] + " · cases " + m.get("cases", "")
        out.append(f'<text x="{x+w-18}" y="{y+28}" font-family="Consolas,monospace" font-size="11" fill="{T["dim"]}" text-anchor="end">{escape(code)}</text>')
        out.append("</g>")
    # parent marker M1.4 -> M4
    m1 = next(m for m in data["machines"] if m["id"] == "M1")
    m4 = next(m for m in data["machines"] if m["id"] == "M4")
    f1, f4 = lay["frames"]["M1"], lay["frames"]["M4"]
    out.append(f'<text x="80" y="462" font-family="Microsoft YaHei" font-size="12" fill="{T["solid"]}">M4 在 M1.4 内运行 · parent=M1 / parent_state=4</text>')
    # nodes
    for m in data["machines"]:
        for n in m["nodes"]:
            box = _box(data, m["id"], n["id"])
            om = None
            if m["id"] == "M1" and n["id"] == "4":
                om = (m.get("contains") or [{}])[0].get("machine")
            out += _node_svg(box, n, m.get("color", T["solid"]), T, om)
    # internal edges
    for m in data["machines"]:
        for e in m["edges"]:
            style = e.get("style", "solid")
            color = T["solid"] if style != "inferred" else T["purple"]
            out += _edge(data, m["id"], e, color, T)
    # cross edges
    for c in data.get("cross_edges") or []:
        out += _cross(data, c, T)
    # legend
    lx, ly = 2020, 1450
    out.append(f'<rect x="{lx}" y="{ly}" width="700" height="330" rx="12" fill="#0f1a22" stroke="#314553"/>')
    out.append(f'<text x="{lx+18}" y="{ly+28}" font-family="Microsoft YaHei" font-size="15" font-weight="700" fill="{T["ink"]}">读法 / 层级</text>')
    for i, (label, color, dash) in enumerate([
        ("机内顺序：条件满足 → 下一状态", T["solid"], ""),
        ("跨状态机写入（父/其他变量）", T["gold"], ' stroke-dasharray="10 8"'),
        ("人工推断，不是源码赋值", T["purple"], ' stroke-dasharray="3 5"'),
    ]):
        yy = ly + 58 + i * 28
        out.append(f'<path d="M{lx+18} {yy} H{lx+88}" stroke="{color}" stroke-width="2.2" {dash} marker-end="url(#arrow)"/>')
        out.append(f'<text x="{lx+98}" y="{yy+4}" font-family="Microsoft YaHei" font-size="11" fill="{T["muted"]}">{escape(label)}</text>')
    out.append(f'<text x="{lx+18}" y="{ly+154}" font-family="Microsoft YaHei" font-size="11" fill="{T["muted"]}">金边=正常；红边=失败/异常；灰边=清理；绿边=线程结束</text>')
    out.append(f'<text x="{lx+18}" y="{ly+180}" font-family="Microsoft YaHei" font-size="11" fill="{T["gold"]}">节点标题/边标签是玩法话术；源码行号在边表/详情里</text>')
    out.append(f'<text x="{lx+18}" y="{ly+206}" font-family="Microsoft YaHei" font-size="11" fill="{T["gold"]}">8–13 没有出边；14 只由 4/7/EXT 进入</text>')
    out.append(f'<text x="{lx+18}" y="{ly+232}" font-family="Microsoft YaHei" font-size="11" fill="{T["muted"]}">7→7 自环：她被打/套索/捆绑 → 清任务，仍在7</text>')
    out.append(f'<text x="{lx+18}" y="{ly+258}" font-family="Microsoft YaHei" font-size="11" fill="{T["muted"]}">M4 不是独立进程；它在 M1.4 里被调用/推进</text>')
    out.append(f'<text x="{lx+18}" y="{ly+284}" font-family="Microsoft YaHei" font-size="11" fill="{T["muted"]}">nested machine: parent=M1 / parent_state=4</text>')
    out.append("</svg>")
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
        c = data["meta"]["counts"]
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