# 流程图（Figure-Best 2.0）

能点开看细节的流程图：泳道、站点、方框、形状、图标、图片、便签和分组框画在一张网页上，点任一节点，右边打开它的细节（默认三个标签页：工具细则、功能解释、实例）；切到「总览」或缩小，只剩主流程。

## 一份数据文件，两种改法

流程图只有一个源头：`<名称>.flow.json`。旁边的 `<名称>.html` 是生成的网页，单个文件（图片也内嵌在里面），可以直接发给别人或发布；`<名称>_assets/` 放导入的图片。

- **人改：流程图工作台**。起始页的「流程图」一栏里点一张图，打开像 PPT 一样的工作台：
  - 顶部功能区：开始（撤销、重做、复制、粘贴、再制、删除、连线、整张图、泳道）、插入（站点、终点、方框、表格、各种形状、文字、便签、分组框、图标、图片、论文图）、排列（置顶置底、六种对齐、横纵等距、吸附开关）、视图（总览/细节、网格、素材栏、缩放、画布贴合内容）。
  - 左边素材栏：**形状**（流程元素和 9 种流程图形状，点一下放到画布中间，或拖到想放的位置）；**图标**（这张图已用的、40 个内置线条图标、在线搜索 Iconify 的 20 万个开源图标、让 AI 画一个）；**图片**（从电脑选、拖进画布、Ctrl+V 粘贴、从网址导入）；**论文图**（这篇论文的图，插入 PNG 副本）。图标可以插成独立节点，也可以设为选中的站点、方框、形状或分组的图标。
  - 画布：拖动移动，Shift 点选或空白处拖框多选，选中方框类节点后拖右下角改大小，双击空白加站点；Ctrl+C / Ctrl+V / Ctrl+D / Ctrl+A / Delete / 方向键（Shift 加速）。
  - 右边属性：改字、颜色、形状、字号、位置大小、泳道，以及点开后的一句话和各标签页内容。「预览」切到读者看到的样子。
  - Ctrl+S 保存：旧文件留成 `.flow.json.bak`，网页同时重写；「打开网页」用浏览器看生成的页面。
- **AI 助手改**：直接改 JSON，然后

  ```
  python flow.py check  <名称>.flow.json     # 有 ERROR 时退出码 1
  python flow.py render <名称>.flow.json     # 先检查，再写 <名称>.html
  python flow.py new    <名称>.flow.json --title 标题   # 起步模板
  ```

两边改的是同一个文件，所以人在工作台里挪过的位置，助手再改内容也不会丢；反过来也一样。

新建：论文页右上角「新建流程图」，选一个模板起步（泳道流程、判断流程、系统架构、时间线、空白），文件放在该版本图文件夹下的 `flows/`；命令行 `flow.py new … --template decision`。

## 连线、演示、导出、草稿、链接

- **拖出连线**：鼠标移到节点上，边上出现蓝色圆点，按住拖到另一个节点上松开即可连线（也可用功能区「连线」点两下）。
- **拐点**：选中一条连线，线上出现圆点，拖动它就加一个拐点；拐点是小方块，拖动移动，双击删除；属性栏「清除拐点」恢复自动走线。数据里是 `"via": [[x, y], …]`。
- **演示**：阅读页和工作台都有「演示」。按步骤号 1、2、3… 逐个点亮站点、自动展开右边的细节，没讲到的变暗；←/→、空格或底部按钮翻页，Esc 退出。没有步骤号时按站点顺序。
- **导出**：工作台「开始 → 导出」生成 PNG（3 倍）、SVG、PDF，放在流程图旁边（`<名称>.png` 等；总览模式下导出为 `<名称>_overview.*`）。图由网页自己画，和网页完全一致，白底、浅色配色，可直接放进论文和 PPT。命令行：`flow.py export <名称>.flow.json [--formats svg,png,pdf] [--overview]`（用本机的 Edge 或 Chrome，无窗口）。
- **自动草稿**：有未保存的改动时，每分钟存一份 `<名称>.flow.draft.json`；下次打开如果草稿比文件新，顶部提示「恢复草稿 / 丢弃」；保存后草稿自动删除。
- **链接**：每个节点可填一个链接（文件、文件夹或网址，相对路径从流程图所在文件夹算起）。工作台和起始页打开的阅读视图里点「打开」直接打开；发布出去的网页里显示路径，网址可点。

## 数据格式（`"flow": 1`）

```json
{
 "flow": 1, "title": "标题", "subtitle": "一句说明", "size": [1350, 700],
 "tabs": [["tools", "工具细则"], ["what", "功能解释"], ["ex", "实例"]],
 "lanes": [{"id": "ai", "name": "AI", "role": "选择和拼装", "color": "#467238", "y": 16, "h": 196}],
 "nodes": [
  {"id": "lit", "lane": "ai", "kind": "stop", "x": 300, "y": 110, "step": 1, "icon": "i1",
   "title": "查文献", "note": "抽出每个数据\n记下出处", "chips": ["search", "ocr"],
   "one": "点开后的一句话", "detail": {"tools": "<ul><li>…</li></ul>", "what": "<p>…</p>", "ex": "<table>…</table>"}},
  {"id": "lib", "lane": "pr", "kind": "box", "x": 180, "y": 252, "w": 420, "h": 190, "title": "模块库", "rows": "可用 <br> <em> <table>"},
  {"id": "q", "kind": "shape", "shape": "diamond", "x": 600, "y": 500, "w": 150, "h": 100, "text": "通过？", "fill": "#FFFFFF", "stroke": "#304C86"},
  {"id": "ic", "kind": "icon", "asset": "i1", "x": 820, "y": 520, "w": 56, "h": 56, "title": "反应器", "color": "#304C86"},
  {"id": "pic", "kind": "image", "asset": "a1", "x": 900, "y": 480, "w": 300, "h": 200, "fit": "contain", "title": "Fig. 2"},
  {"id": "memo", "kind": "note", "x": 60, "y": 520, "w": 200, "h": 110, "text": "便签文字", "fill": "#FFF1B8"},
  {"id": "g1", "kind": "group", "x": 560, "y": 470, "w": 680, "h": 220, "title": "复核", "color": "#6B7A8F"},
  {"id": "report", "lane": "hu", "kind": "end", "x": 1268, "y": 585, "title": "人工审核", "note": "看过才出报告"}],
 "edges": [
  {"from": "lit", "to": "route", "style": "main"},
  {"from": "review", "to": "report", "style": "main", "route": "elbow"},
  {"from": "check", "to": "build", "style": "loop", "bend": 220, "label": "不过关就退回改模型"},
  {"from": "approve", "to": "lib", "style": "dash", "label": "通过后才进模块库"}],
 "labels": [{"id": "t1", "x": 170, "y": 494, "text": "说明文字", "style": "note", "size": 13, "bold": false, "color": "#6A707A"}],
 "assets": {"i1": {"kind": "svg", "svg": "<svg …>…</svg>", "name": "反应器"},
            "a1": {"kind": "image", "file": "名称_assets/a1.png", "mime": "image/png"}},
 "legend": [{"style": "main", "text": "主流程"}, {"style": "loop", "text": "检查不过时退回"}]
}
```

- `kind`：`stop` 站点、`end` 终点（x, y 是圆点中心）；`box` 方框、`shape` 形状、`icon` 图标、`image` 图片、`note` 便签、`group` 分组框（x, y 是左上角，另给 w, h）。分组框画在连线下面。
- `shape`：`rect` 矩形、`round` 圆角、`pill` 胶囊、`diamond` 判断、`circle` 圆、`hex` 准备、`cylinder` 数据库、`doc` 文档、`para` 输入输出。
- 连线 `style`：`main` 主线（目标泳道的颜色，带描边，像地铁线）、`loop` 回路（红色，先竖直到 `bend` 的高度，横过去，再进目标；从站点出发时自动错开标题，`out` 可改）、`dash` 虚线。`route: "elbow"` 先沿线走、再一个圆角拐进目标。`arrow` 控制箭头，`color` 覆盖颜色。
- 细节是 HTML：`<ul>`、`<table>`、`<code>`、`<b>`；表格里 `class="ok"` 绿色、`class="bad"` 红色，`<p class="src">` 写来源。
- 图标是 SVG：保存和出网页时会清理（只留绘图元素，去掉脚本、事件和外部链接），颜色用 `currentColor` 时跟随节点颜色。图片超过 2000 像素会缩小。
- 颜色只写一份：深色模式由网页自动换算。

## AI 画图标的设置

工作台「图标 → 让 AI 画一个」走任何 OpenAI 兼容的接口（Responses API，流式）。在 `%LOCALAPPDATA%\figure_hub\config.json` 里写：

```json
"ai": {"base_url": "http://127.0.0.1:8788/v1", "models": ["gpt-5.6-sol"], "key_env": "OPENAI_API_KEY",
       "gateway_config": "…/api-yes.json", "credentials": ["先用的凭据 id", "其次"]}
```

密钥从 `key_env` 指定的环境变量读，或从本机网关配置里找能提供该模型的代理；密钥不会传到页面。

## 检查

`flow.py check` 报 ERROR（文件读不了、id 重复、节点缺坐标或尺寸、形状名写错、图片不在 `assets` 里、SVG 读不了、连线指向不存在的节点、样式写错）和 WARN（泳道不存在、没有标题、图标不在 `assets` 里、细节的键不在 `tabs` 里、节点在画布外）。工作台保存时同样检查，有 ERROR 不写文件。
