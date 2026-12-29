"""Clickable flowcharts (流程图) for Figure-Best.

A flowchart is one data file, `<stem>.flow.json`: swim lanes, nodes (stations on a line, boxes, the end point, shapes,
icons, images, notes, group frames), edges, free labels and pictures (`assets`), and for every node the detail a reader
opens by clicking it (a one-line summary and tabs such as 工具细则 / 功能解释 / 实例). `render` turns it into
`<stem>.html` next to it: one self-contained page whose nodes open their details, and which shows only the high-level
pipeline when zoomed out or switched to 总览.

The data file is the single source. The hub's flowchart studio (drag, retype, insert shapes, icons and images,
connect) writes it and re-renders the page; an agent edits the JSON and runs

    python flow.py render <file.flow.json>        # write <stem>.html (and check first)
    python flow.py check  <file.flow.json>        # report problems; exit 1 on an ERROR
    python flow.py new    <file.flow.json> [--template lanes|decision|arch|timeline|blank]
    python flow.py export <file.flow.json> [--formats svg,png,pdf] [--overview]   # static figures (headless Edge)

Schema (FLOW_VERSION 1): see SCHEMA below and docs/flowchart.md.
"""
import argparse
import base64
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import flow_assets as fa  # noqa: E402

FLOW_VERSION = 1
SUFFIX = ".flow.json"

SCHEMA = """
{"flow": 1, "title": str, "subtitle": str, "size": [w, h],
 "tabs": [[key, 名称], ...],                       # detail tabs, e.g. [["tools","工具细则"],["what","功能解释"],["ex","实例"]]
 "lanes": [{"id", "name", "role", "color": "#hex", "y", "h"}],
 "nodes": [{"id", "lane", "kind", "x", "y", "w", "h",
            # stop / end: x, y is the dot; every other kind: x, y is the top-left corner and w, h its size
            # box: title, rows (HTML);  shape: shape (rect|round|pill|diamond|circle|hex|cylinder|doc|para), text,
            # fill, stroke, color, size;  icon: asset, color;  image: asset, fit (contain|cover);  note: text, fill;
            # group: title, color (a frame drawn behind the lines)
            "step": int, "title", "note", "chips": [str], "icon": asset id,
            "one": str, "detail": {tab key: html}}],
 "edges": [{"from", "to", "style": "main"|"loop"|"dash", "label", "bend": y, "arrow": bool, "color": "#hex",
             "route": "curve"|"elbow", "out": px}],   # loop: bend = height of its top, out = start offset
 "labels": [{"id", "x", "y", "text", "style": "note"|"alert"|"plain", "size", "bold", "color"}],
 "assets": {id: {"kind": "svg", "svg"} | {"kind": "image", "file", "mime"}},
 "legend": [{"style", "text", "color"}]}
"""

POINTS = ("stop", "end")                       # placed by their dot
AREAS = ("box", "shape", "icon", "image", "note", "group")     # placed by their top-left corner and size
KINDS = POINTS + AREAS
SHAPES = ("rect", "round", "pill", "diamond", "circle", "hex", "cylinder", "doc", "para")
STYLES = ("main", "loop", "dash")


def _read(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return f.read()


def flow_stem(path):
    b = os.path.basename(path)
    return b[: -len(SUFFIX)] if b.endswith(SUFFIX) else os.path.splitext(b)[0]


def html_path(path):
    return os.path.join(os.path.dirname(os.path.abspath(path)), flow_stem(path) + ".html")


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def check(d):
    """[(level, message)] for a flowchart; level is ERROR (cannot render) or WARN."""
    out = []
    if not isinstance(d, dict) or d.get("flow") != FLOW_VERSION:
        return [("ERROR", "不是流程图文件（缺少 \"flow\": %d）" % FLOW_VERSION)]
    lanes = {l.get("id") for l in d.get("lanes", [])}
    assets = d.get("assets") or {}
    seen = set()
    for n in d.get("nodes", []):
        i = n.get("id")
        if not i:
            out.append(("ERROR", "有节点没有 id"))
        elif i in seen:
            out.append(("ERROR", "节点 id 重复：%s" % i))
        seen.add(i)
    tabs = [t[0] for t in d.get("tabs", [])]
    for n in d.get("nodes", []):
        k, i = n.get("kind", "stop"), n.get("id")
        if k not in KINDS:
            out.append(("ERROR", "节点 %s 的 kind 只能是 %s" % (i, "/".join(KINDS))))
            continue
        if not isinstance(n.get("x"), (int, float)) or not isinstance(n.get("y"), (int, float)):
            out.append(("ERROR", "节点 %s 缺少坐标 x, y" % i))
        if k in AREAS and not (n.get("w") and n.get("h")):
            out.append(("ERROR", "节点 %s（%s）缺少 w, h" % (i, k)))
        if k == "shape" and n.get("shape", "round") not in SHAPES:
            out.append(("ERROR", "形状 %s 只能是 %s" % (i, "/".join(SHAPES))))
        if k in ("icon", "image") and n.get("asset") not in assets:
            out.append(("ERROR", "节点 %s 用的图片 %r 不在 assets 里" % (i, n.get("asset"))))
        if n.get("icon") and n["icon"] not in assets:
            out.append(("WARN", "节点 %s 的图标 %r 不在 assets 里，不会显示" % (i, n["icon"])))
        if k in POINTS + ("box",) and n.get("lane") not in lanes:
            out.append(("WARN", "节点 %s 的泳道 %r 不存在" % (i, n.get("lane"))))
        if k in POINTS + ("box", "group") and not n.get("title"):
            out.append(("WARN", "节点 %s 没有标题" % i))
        for key in (n.get("detail") or {}):
            if key not in tabs:
                out.append(("WARN", "节点 %s 的细节 %r 不在 tabs 里，不会显示" % (i, key)))
    for e in d.get("edges", []):
        for end in ("from", "to"):
            if e.get(end) not in seen:
                out.append(("ERROR", "连线 %s→%s：节点 %r 不存在" % (e.get("from"), e.get("to"), e.get(end))))
        if e.get("style", "main") not in STYLES:
            out.append(("ERROR", "连线 %s→%s 的 style 只能是 %s" % (e.get("from"), e.get("to"), "/".join(STYLES))))
    for aid, a in assets.items():
        if a.get("kind") == "svg":
            try:
                fa.clean_svg(a.get("svg", ""))
            except ValueError as e:
                out.append(("ERROR", "图标 %s：%s" % (aid, e)))
        elif a.get("kind") != "image":
            out.append(("ERROR", "图片 %s 的 kind 只能是 svg 或 image" % aid))
    w, h = (d.get("size") or [0, 0])[:2]
    for n in d.get("nodes", []):
        x, y = n.get("x", 0), n.get("y", 0)
        if isinstance(x, (int, float)) and isinstance(y, (int, float)) and not (0 <= x <= w and 0 <= y <= h):
            out.append(("WARN", "节点 %s 在画布外（%s, %s；画布 %s×%s）" % (n.get("id"), x, y, w, h)))
    return out


def clean(d):
    """d with every SVG icon cleaned (scripts, handlers and outside references removed) before it reaches a page."""
    for a in (d.get("assets") or {}).values():
        if a.get("kind") == "svg":
            a["svg"] = fa.clean_svg(a.get("svg", ""))
    return d


def _json(o):
    return json.dumps(o, ensure_ascii=False).replace("</", "<\\/")


def page(d, flow_path=None):
    """The reader's page for flowchart d: one file with the drawing core, the data and the pictures inlined."""
    tpl = _read("flow_template.html")
    return (tpl.replace("%%TITLE%%", html.escape(d.get("title") or "流程图"))
            .replace("%%CORE_CSS%%", _read("flow_core.css"))
            .replace("%%CORE_JS%%", _read("flow_core.js").replace("</script", "<\\/script"))
            .replace("%%INLINE%%", _json(fa.inline_map(flow_path, d)))
            .replace("%%DATA%%", _json(d)))


def studio(flow_id):
    """The editing studio for one flowchart (served by the hub; the data comes from /hub/flow/data)."""
    return _read("flow_studio.html").replace("%%ID%%", json.dumps(flow_id))


def render(path, d=None):
    """Write <stem>.html beside the flow file; returns (html path, problems). Raises ValueError on an ERROR."""
    d = load(path) if d is None else d
    probs = check(d)
    errs = [m for lv, m in probs if lv == "ERROR"]
    if errs:
        raise ValueError("；".join(errs))
    d = clean(d)
    out = html_path(path)
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(page(d, path))
    os.replace(tmp, out)
    return out, probs


def save(path, d):
    """Write the flow file (the previous one kept as .bak) and re-render its page."""
    probs = [m for lv, m in check(d) if lv == "ERROR"]
    if probs:
        raise ValueError("；".join(probs))
    d = clean(d)
    if os.path.exists(path):
        shutil.copyfile(path, path + ".bak")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)
    if os.path.exists(draft_path(path)):
        os.remove(draft_path(path))
    return render(path, d)


def starter(title="新流程图", template="lanes"):
    """A small flowchart to start from (see TEMPLATES): lanes, a decision flow, a system architecture, a timeline or
    an empty canvas."""
    if template != "lanes":
        return _template(title, template)
    tabs = [["tools", "工具细则"], ["what", "功能解释"], ["ex", "实例"]]
    det = lambda a, b, c: {"tools": "<ul><li>%s</li></ul>" % a, "what": "<p>%s</p>" % b, "ex": "<p>%s</p>" % c}  # noqa: E731
    return {
        "flow": FLOW_VERSION, "title": title, "subtitle": "点节点看细节；切到“总览”或缩小，只剩主流程。",
        "size": [1000, 440], "tabs": tabs,
        "lanes": [{"id": "a", "name": "AI", "role": "选择", "color": "#467238", "y": 16, "h": 190},
                  {"id": "b", "name": "程序", "role": "计算和检查", "color": "#304C86", "y": 222, "h": 200}],
        "nodes": [
            {"id": "n1", "lane": "a", "kind": "stop", "x": 250, "y": 110, "step": 1, "title": "第一步", "note": "一句说明",
             "chips": ["tool_a"], "one": "这一步做什么。", "detail": det("用到的工具和规则", "为什么这样设计", "一次真实运行里的数")},
            {"id": "n2", "lane": "a", "kind": "stop", "x": 450, "y": 110, "step": 2, "title": "第二步", "note": "一句说明",
             "chips": [], "one": "这一步做什么。", "detail": det("…", "…", "…")},
            {"id": "n3", "lane": "b", "kind": "stop", "x": 650, "y": 320, "step": 3, "title": "检查", "note": "不过就退回",
             "chips": ["check"], "one": "这一步做什么。", "detail": det("…", "…", "…")},
            {"id": "end", "lane": "b", "kind": "end", "x": 880, "y": 320, "title": "完成", "note": "", "chips": [],
             "one": "结束条件。", "detail": det("…", "…", "…")},
            {"id": "lib", "lane": "b", "kind": "box", "x": 170, "y": 250, "w": 320, "h": 140, "title": "模块库",
             "rows": "事先写好、逐个测过的计算", "one": "方框也能点开。", "detail": det("…", "…", "…")}],
        "edges": [{"from": "n1", "to": "n2", "style": "main"}, {"from": "n2", "to": "n3", "style": "main"},
                  {"from": "n3", "to": "end", "style": "main"},
                  {"from": "n3", "to": "n2", "style": "loop", "bend": 214, "label": "不过关就退回"}],
        "labels": [], "assets": {}, "legend": []}


TEMPLATES = [("lanes", "泳道流程", "谁做什么：两条泳道、三个站点、一条退回的回路、一个方框"),
             ("decision", "判断流程", "开始 → 步骤 → 判断（是/否）→ 结束，带退回"),
             ("arch", "系统架构", "输入、处理、输出三个分组框，里面放模块"),
             ("timeline", "时间线", "一条主线上的阶段，下面写说明"),
             ("blank", "空白", "只有标题和画布")]


def _template(title, kind):
    tabs = [["tools", "工具细则"], ["what", "功能解释"], ["ex", "实例"]]
    blank = {"tools": "", "what": "", "ex": ""}
    d = {"flow": FLOW_VERSION, "title": title, "subtitle": "点节点看细节；切到“总览”或缩小，只剩主流程。", "size": [1200, 560],
         "tabs": tabs, "lanes": [], "nodes": [], "edges": [], "labels": [], "assets": {}, "legend": []}

    def shp(i, s, x, y, w, h, text, **k):
        d["nodes"].append(dict({"id": i, "kind": "shape", "shape": s, "x": x, "y": y, "w": w, "h": h, "text": text, "lane": "",
                                "one": "", "detail": dict(blank)}, **k))
    if kind == "decision":
        d["size"] = [1200, 330]
        shp("s0", "pill", 40, 70, 140, 60, "开始", fill="#E9F0E4", stroke="#467238")
        shp("s1", "round", 250, 65, 170, 70, "处理一步")
        shp("s2", "diamond", 490, 50, 170, 100, "通过检查？", stroke="#304C86")
        shp("s3", "round", 740, 65, 170, 70, "下一步")
        shp("s4", "pill", 990, 70, 140, 60, "结束", fill="#F6ECDD", stroke="#8A5638")
        d["edges"] = [{"from": "s0", "to": "s1", "style": "dash", "color": "#454B55"},
                      {"from": "s1", "to": "s2", "style": "dash", "color": "#454B55"},
                      {"from": "s2", "to": "s3", "style": "dash", "color": "#454B55", "label": "是"},
                      {"from": "s3", "to": "s4", "style": "dash", "color": "#454B55"},
                      {"from": "s2", "to": "s1", "style": "loop", "bend": 230, "out": 0, "label": "否：退回修改"}]
    elif kind == "arch":
        d["size"] = [1200, 520]
        for i, (t, x) in enumerate((("输入", 30), ("处理", 410), ("输出", 820))):
            d["nodes"].append({"id": "g%d" % i, "kind": "group", "title": t, "x": x, "y": 40, "w": 350, "h": 440,
                               "color": ("#467238", "#304C86", "#8A5638")[i], "lane": "", "one": "", "detail": dict(blank)})
        shp("a1", "doc", 80, 110, 250, 80, "文献与数据")
        shp("a2", "cylinder", 80, 260, 250, 110, "数据库")
        shp("b1", "round", 460, 110, 250, 80, "模型")
        shp("b2", "round", 460, 260, 250, 80, "检查与优化")
        shp("c1", "round", 870, 110, 250, 80, "报告")
        shp("c2", "round", 870, 260, 250, 80, "图和表")
        d["edges"] = [{"from": "a1", "to": "b1", "style": "dash", "color": "#454B55"},
                      {"from": "a2", "to": "b1", "style": "dash", "color": "#454B55"},
                      {"from": "b1", "to": "b2", "style": "dash", "color": "#454B55"},
                      {"from": "b2", "to": "c1", "style": "dash", "color": "#454B55"},
                      {"from": "b2", "to": "c2", "style": "dash", "color": "#454B55"}]
    elif kind == "timeline":
        d["size"] = [1200, 320]
        d["lanes"] = [{"id": "t", "name": "进度", "role": "", "color": "#304C86", "y": 16, "h": 280}]
        names = ["立项", "数据", "建模", "验证", "成稿"]
        for i, t in enumerate(names):
            d["nodes"].append({"id": "p%d" % i, "lane": "t", "kind": "end" if i == len(names) - 1 else "stop",
                               "x": 260 + i * 200, "y": 150, "step": i + 1, "title": t, "note": "时间\n一句说明", "chips": [],
                               "one": "", "detail": dict(blank)})
        d["edges"] = [{"from": "p%d" % i, "to": "p%d" % (i + 1), "style": "main"} for i in range(len(names) - 1)]
    elif kind != "blank":
        raise ValueError("模板只能是 " + "/".join(t[0] for t in TEMPLATES))
    return d


# ---- static export (headless Edge or Chrome) -----------------------------------------------------------------------
BROWSERS = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe"]


def _browser():
    for b in BROWSERS:
        if os.path.exists(b):
            return b
    raise ValueError("没找到 Edge 或 Chrome，无法在命令行导出（在工作台里导出不需要它）")


def _headless(args, timeout=90):
    prof = tempfile.mkdtemp(prefix="fb_headless_")
    try:
        return subprocess.run([_browser(), "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars",
                               "--user-data-dir=" + prof] + args, capture_output=True, text=True, encoding="utf-8",
                              errors="ignore", timeout=timeout,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    finally:
        shutil.rmtree(prof, ignore_errors=True)


def svg_size(svg):
    m = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
    return (float(m.group(1)), float(m.group(2))) if m else (1200.0, 700.0)


def svg_to_pdf(svg, out):
    """One-page PDF of an SVG at its own size."""
    w, h = svg_size(svg)
    d = tempfile.mkdtemp(prefix="fb_pdf_")
    try:
        page = os.path.join(d, "p.html")
        with open(page, "w", encoding="utf-8") as f:
            f.write('<!doctype html><meta charset="utf-8"><style>@page{size:%spx %spx;margin:0}html,body{margin:0}'
                    'svg{display:block}</style>%s' % (w, h, svg))
        _headless(["--no-pdf-header-footer", "--print-to-pdf=" + out, "file:///" + page.replace("\\", "/")])
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if not os.path.exists(out):
        raise ValueError("PDF 没有生成")
    return out


def svg_to_png(svg, out, k=3):
    w, h = svg_size(svg)
    d = tempfile.mkdtemp(prefix="fb_png_")
    try:
        page = os.path.join(d, "p.html")
        with open(page, "w", encoding="utf-8") as f:
            f.write('<!doctype html><meta charset="utf-8"><style>html,body{margin:0}svg{display:block}</style>%s' % svg)
        _headless(["--force-device-scale-factor=%d" % k, "--window-size=%d,%d" % (w, h), "--screenshot=" + out,
                   "file:///" + page.replace("\\", "/")])
    finally:
        shutil.rmtree(d, ignore_errors=True)
    if not os.path.exists(out):
        raise ValueError("PNG 没有生成")
    return out


def export_name(path, ext, overview=False):
    return os.path.join(os.path.dirname(os.path.abspath(path)), flow_stem(path) + ("_overview" if overview else "") + "." + ext)


def export(path, formats=("svg", "png", "pdf"), overview=False):
    """Static figures of a flowchart, drawn by its own page (so they match it exactly): <stem>[_overview].svg/png/pdf."""
    html_out, _ = render(path)
    dom = _headless(["--virtual-time-budget=4000", "--dump-dom",
                     "file:///" + html_out.replace("\\", "/") + ("#export-over" if overview else "#export")])
    m = re.search(r'<pre id="svgout">([\s\S]*?)</pre>', dom)
    if not m:
        raise ValueError("网页没有交出 SVG（headless 浏览器输出为空）")
    svg = html.unescape(m.group(1))
    outs = []
    if "svg" in formats:
        with open(export_name(path, "svg", overview), "w", encoding="utf-8") as f:
            f.write(svg)
        outs.append(export_name(path, "svg", overview))
    if "png" in formats:
        outs.append(svg_to_png(svg, export_name(path, "png", overview)))
    if "pdf" in formats:
        outs.append(svg_to_pdf(svg, export_name(path, "pdf", overview)))
    return outs


# ---- drafts (autosave from the studio) -----------------------------------------------------------------------------
def draft_path(path):
    return path[: -len(SUFFIX)] + ".flow.draft.json" if path.endswith(SUFFIX) else path + ".draft.json"


def draft_of(path):
    """{data, time} of a draft newer than the flow file, else None."""
    dp = draft_path(path)
    if not os.path.exists(dp) or (os.path.exists(path) and os.path.getmtime(dp) <= os.path.getmtime(path)):
        return None
    try:
        return {"data": load(dp), "time": time.strftime("%m-%d %H:%M", time.localtime(os.path.getmtime(dp)))}
    except ValueError:
        return None


THUMB_W = 320


def thumb_svg(d):
    """A small SVG preview for the hub's card: lanes, groups, edges and nodes as plain shapes."""
    w, h = (d.get("size") or [1000, 600])[:2]
    s = THUMB_W / float(w)
    lanes = {l["id"]: l for l in d.get("lanes", [])}
    nodes = {n["id"]: n for n in d.get("nodes", [])}
    col = lambda n: n.get("stroke") or n.get("color") or (lanes.get(n.get("lane")) or {}).get("color", "#667")  # noqa: E731
    p = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d">' % (w, h, THUMB_W, int(h * s)),
         '<rect width="%d" height="%d" fill="#fff"/>' % (w, h)]
    for l in d.get("lanes", []):
        p.append('<rect x="12" y="%s" width="%s" height="%s" rx="14" fill="%s" fill-opacity=".13"/>'
                 % (l["y"], w - 24, l["h"], html.escape(l["color"])))

    def c(n):
        return (n["x"] + n["w"] / 2.0, n["y"] + n["h"] / 2.0) if n.get("kind") in AREAS else (n["x"], n["y"])
    for n in d.get("nodes", []):
        if n.get("kind") == "group":
            p.append('<rect x="%s" y="%s" width="%s" height="%s" rx="14" fill="none" stroke="%s" stroke-width="3" '
                     'stroke-dasharray="10 8"/>' % (n["x"], n["y"], n["w"], n["h"], html.escape(col(n))))
    for e in d.get("edges", []):
        a, b = nodes.get(e.get("from")), nodes.get(e.get("to"))
        if not a or not b:
            continue
        (x1, y1), (x2, y2) = c(a), c(b)
        st = e.get("style", "main")
        color = "#C8333C" if st == "loop" else "#7A808A" if st == "dash" else col(b)
        p.append('<path d="M%s %s C%s %s %s %s %s %s" stroke="%s" stroke-width="%s" fill="none"%s/>'
                 % (x1, y1, (x1 + x2) / 2.0, y1, (x1 + x2) / 2.0, y2, x2, y2, html.escape(color), 3 if st == "loop" else 7,
                    ' stroke-dasharray="12 9"' if st == "dash" else ""))
    for n in d.get("nodes", []):
        k = n.get("kind", "stop")
        if k == "group":
            continue
        if k in AREAS:
            fill = n.get("fill") or ("#FFE9A8" if k == "note" else "#fff")
            p.append('<rect x="%s" y="%s" width="%s" height="%s" rx="12" fill="%s" stroke="%s" stroke-width="3"/>'
                     % (n["x"], n["y"], n["w"], n["h"], html.escape(fill), html.escape(col(n))))
        else:
            p.append('<circle cx="%s" cy="%s" r="14" fill="%s" stroke="%s" stroke-width="6"/>'
                     % (n["x"], n["y"], html.escape(col(n)) if k == "end" else "#fff", html.escape(col(n))))
    p.append("</svg>")
    return "".join(p)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Figure-Best flowcharts: render, check or start a <stem>.flow.json")
    ap.add_argument("cmd", choices=["render", "check", "new", "export"])
    ap.add_argument("path")
    ap.add_argument("--title", default="新流程图")
    ap.add_argument("--template", default="lanes", choices=[t[0] for t in TEMPLATES])
    ap.add_argument("--formats", default="svg,png,pdf")
    ap.add_argument("--overview", action="store_true", help="export the high-level view (no notes, chips or box text)")
    a = ap.parse_args(argv)
    if a.cmd == "new":
        if os.path.exists(a.path):
            sys.exit("已存在：" + a.path)
        os.makedirs(os.path.dirname(os.path.abspath(a.path)), exist_ok=True)
        out, _ = save(a.path, starter(a.title, a.template))
        print("wrote", a.path, "and", out)
        return 0
    d = load(a.path)
    probs = check(d)
    for lv, m in probs:
        print("%s  %s" % (lv, m))
    if any(lv == "ERROR" for lv, _ in probs):
        return 1
    if a.cmd == "render":
        out, _ = render(a.path, d)
        print("wrote", out)
    elif a.cmd == "export":
        for o in export(a.path, [f.strip() for f in a.formats.split(",")], a.overview):
            print("wrote", o)
    elif not probs:
        print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
