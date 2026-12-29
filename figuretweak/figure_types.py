"""Figure types (图型) for Figure-Best: what each editable figure shows, read from its <stem>.tweak_keys.json, and the
house rules for each type, so a paper's figures can be filtered by type and a new figure can be chosen by example.

classify(keys_path) -> {"type": id, "panels": [[letter, id], ...]}; TYPES lists the types with their rules and the
chart-template purposes (templates/catalog.json) that make a new figure of that type.
"""
import json
import os

# id, 名称, 什么时候用, 数据长什么样, 作图规则, 对应的图表模板用途 (catalog.json "purpose")
TYPES = [
    ("bar", "柱状图", "几个类别（催化剂、条件、方案）的一个量对比，或排序。",
     "一列类别、一列数值，可带误差。",
     ["纵轴从 0 开始；误差棒写明是 s.d. 还是 95% CI，并给 n。",
      "类别多于 8 个时横放或排序；要强调的一类用红色，其余用中性色。",
      "数值标在柱顶时只标需要读的，不要每根都标。"], ["compare", "rank"]),
    ("line", "折线与趋势", "一个量随连续变量（温度、压力、时间、价格）变化。",
     "x 为连续变量，每条线一列 y。",
     ["线不超过 5 条，多了分面板；线型和颜色同时区分，黑白打印也能看。",
      "参考值（目标、阈值、盈亏平衡点）用细虚线并直接标注，不放进图例。",
      "图例放在不挡数据的位置，能直接标在线尾就不用图例。"], ["trend"]),
    ("scatter", "散点与相关", "两个量之间的关系、模型与实测对比（parity）、排名一致性。",
     "每个点一行：x、y，可带分组和点的大小。",
     ["parity 图两轴同范围、画 y = x 和容差带，并写出 R² 或 MAE。",
      "点多时用半透明或空心，分组用颜色加形状。",
      "相关系数写在图内角落，注明是 Pearson 还是 Spearman。"], ["relation"]),
    ("dist", "分布与不确定性", "一组数的分布、蒙特卡洛结果、多次运行的离散程度。",
     "每次抽样或每次运行一行。",
     ["箱线图和小提琴图叠上原始点；注明箱体和须的定义。",
      "区间用阴影带时写明是哪个分位数。"], ["distribution", "uncertainty"]),
    ("heat", "热图与矩阵", "两个因素交叉下的一个量（相图、敏感性网格、相关矩阵）。",
     "行 × 列的网格，或 x、y、值三列。",
     ["用感知均匀的色图（viridis 类）；有正负时用发散色图并以 0 为中心。",
      "色标写单位；格子少时把数值写进格子。",
      "等高线或边界线标出关键阈值。"], ["multivar"]),
    ("compose", "组成与占比", "总量由哪几部分构成（成本构成、能耗构成）。",
     "每个部分一行：名称、数值。",
     ["优先用堆叠柱或瀑布图，少用饼图；部分不超过 6 个，其余并为“其他”。",
      "各部分颜色在全稿保持一致（同一成本项同一颜色）。"], ["compose"]),
    ("schematic", "示意图", "流程、机理、装置、概念，没有数据轴。",
     "不来自数据表；元素、文字和箭头。",
     ["一张图讲一件事；从左到右或从上到下的阅读顺序。",
      "实物用真实照片或简洁平面图，不用 3D 卡通图标；文字直接标在元素旁。",
      "能点开看细节的流程图用「新建流程图」，静态版本从工作台导出。"], ["catalysis"]),
    ("combo", "组合图", "一张图里几个分图，从不同角度支撑同一个结论。",
     "各分图各自的数据。",
     ["分图字母大小、坐标轴字号在全稿一致（编辑器的「全稿一致性」可一次统一）。",
      "共用的图例和色标只放一次；分图之间对齐边线。",
      "先放结论性的分图（a），细节和验证放后面。"], []),
    ("other", "其他", "以上都不是（表格、集合图、三元图等）。", "", ["按期刊要求和本稿的样式文件出图。"], ["sets"]),
]
NAMES = {t[0]: t[1] for t in TYPES}
GENERAL_RULES = [
    "表格：白底、看得见的格线；不用灰色条纹，不用整列着色。",
    "不用浅灰小字：说明和标注都用深色；正文字号不小于期刊要求（本稿 Page 的字号表）。",
    "一张图只突出一个数，用红色；其他用中性色。",
    "同一个量在全稿用同一个颜色、同一个单位和同样的小数位。",
    "图里的每个数都能追到数据文件；脚本是唯一的来源，手动调整只放在 *.tweaks.json。",
]


def _panel_type(series):
    """Type of one chart from the plotted series the keys file lists for it."""
    kinds = {}
    for s in series or []:
        k = s.get("kind")
        n = len(s.get("rows") or [])
        if k == "line" and n <= 2:                    # two-point lines: rules, guides, schematic strokes
            continue
        kinds[k] = kinds.get(k, 0) + 1
    if not kinds:
        return None
    if "image" in kinds:
        return "heat"
    if "bars" in kinds:
        return "bar"
    if "scatter" in kinds:
        return "scatter"
    if "errorbar" in kinds and "line" not in kinds:
        return "dist"
    if "line" in kinds or "errorbar" in kinds:
        return "line"
    return "other"


def _guess_panel(kinds):
    """Type of a chart from its keyed objects alone (keys files written before tweak.py 1.3 list no series)."""
    if kinds.get("image"):
        return "heat"
    if kinds.get("scatter") or kinds.get("collection"):
        return "scatter"
    if kinds.get("patch", 0) >= 3:
        return "bar"
    if kinds.get("line"):
        return "line"
    return None


def classify(keys_path):
    """{"type", "panels", "guess"} for the figure whose keys file is keys_path. One type when every chart shows the
    same kind of data, "combo" when they differ, "schematic" when no chart plots data. guess is true when the keys
    file predates tweak.py 1.3 and the type comes from the kinds of objects only."""
    try:
        with open(keys_path, encoding="utf-8") as f:
            ids = json.load(f).get("ids", {})
    except (OSError, ValueError):
        return {"type": "other", "panels": [], "guess": True}
    ids = ids if isinstance(ids, dict) else {}
    axes = [v for v in ids.values() if v.get("kind") == "axes"]
    has_series = any("series" in v for v in axes)
    seen, panels = set(), []
    for v in axes:
        if has_series:
            t = _panel_type(v.get("series"))
        else:
            ak = v.get("key", "")[: -len("/axes")]
            kinds = {}
            for o in ids.values():
                if o.get("key", "").startswith(ak + "/") and o is not v:
                    kinds[o.get("kind")] = kinds.get(o.get("kind"), 0) + 1
            t = _guess_panel(kinds)
        letter = v.get("panel") or ""
        if t and (letter, t) not in seen:              # twin axes and stacked charts of one panel count once
            seen.add((letter, t))
            panels.append([letter, t])
    panels.sort(key=lambda p: p[0])
    kinds = {t for _, t in panels}
    if not panels:
        ftype = "schematic"
    elif len(kinds) > 1:
        ftype = "combo"
    else:
        ftype = panels[0][1]
    return {"type": ftype, "panels": panels, "guess": not has_series}


def rules():
    """The rules as JSON for the start page."""
    return {"types": [{"id": i, "name": n, "when": w, "data": d, "rules": r, "purposes": p} for i, n, w, d, r, p in TYPES],
            "general": GENERAL_RULES}


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        c = classify(p)
        print("%-8s %-24s %s" % (NAMES[c["type"]], os.path.basename(p), " ".join("%s:%s" % (a, NAMES[t]) for a, t in c["panels"])))
