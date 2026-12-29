"""Round-trip synthetic figures through the public tweak.apply entry point."""

import io
import json

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.colors import to_rgba
from matplotlib.patches import ArrowStyle, ConnectionStyle
from matplotlib.ticker import FixedLocator, FixedFormatter, MultipleLocator, ScalarFormatter
import numpy as np
from PIL import Image
import pytest

from figuretweak import tweak


def example():
    fig, ((ax, data), (other, spare)) = plt.subplots(2, 2, figsize=(3.6, 2.8))
    ax.set(xlim=(0, 2), ylim=(0, 4), xlabel="Horizontal", ylabel="Vertical")
    ax.xaxis.set_major_locator(FixedLocator([.25, 1.5]))
    ax.xaxis.set_major_formatter(FixedFormatter(["A", "B"]))
    ax.yaxis.set_major_locator(FixedLocator([0, 2, 4]))
    a = ax.plot([.25, 1.5], [1, 2], "o-", label="Alpha")[0]
    b = ax.plot([.25, 1.5], [2, 3], "s-", label="Beta")[0]
    ax.plot([.25, 1.5], [3, 1], "^-", label="Gamma")
    lg = ax.legend()
    text = ax.annotate("Two\nlines", (1.5, 2), xytext=(.3, 2.6), arrowprops={"arrowstyle": "->"})
    bar = data.bar([0, 1], [1, 3], width=.6)[0]
    horiz = spare.barh([0, 1], [3, 2], height=.8)[0]
    error = data.errorbar([0, 1], [2, 3], yerr=.3, fmt="o", capsize=2)
    capless = spare.errorbar([2], [.8], xerr=.3, fmt="none", capsize=0)
    dots = other.scatter([0, 1], [0, 1], s=[20, 30], c=[0, 1])
    cb = fig.colorbar(dots, ax=other, orientation="horizontal")
    return fig, locals()


def key_for(fig, artist):
    return next(it["key"] for it in tweak._items(fig) if it["artist"] is artist)


def round_trip(tmp_path, edits, check, problems=()):
    with plt.rc_context({"svg.fonttype": "none", "svg.hashsalt": "figure-best-test"}):
        fig, context = example()
        payload = {key_for(fig, get(context)): values for get, values in edits}
        plt.close(fig)
        (tmp_path / "sample.tweaks.json").write_text(json.dumps(payload), encoding="utf-8")
        renders = []
        for _ in range(2):
            fig, context = example()
            tweak.apply(fig, tmp_path, "sample", [])
            meta = json.loads((tmp_path / "sample.tweak_keys.json").read_text(encoding="utf-8"))
            assert meta["meta"]["tweak_version"] == "2.0"
            assert all(key in {item["key"] for item in meta["ids"].values()} for key in payload)
            got = meta["meta"].get("problems", [])
            assert len(got) == len(problems), got
            assert all(any(name in problem for problem in got) for name in problems)
            check(context, meta)
            svg, png = io.BytesIO(), io.BytesIO()
            fig.savefig(svg, format="svg", metadata={"Date": None})
            fig.savefig(png, format="png")
            assert b"<text" in svg.getvalue()
            renders.append((svg.getvalue(), png.getvalue()))
            plt.close(fig)
        assert renders[0] == renders[1]


def named(name):
    return lambda context: context[name]


def test_text_and_global_font(tmp_path):
    def check(c, _):
        text = c["text"]
        assert text.get_fontfamily()[0] == "Times New Roman"
        assert c["ax"].xaxis.label.get_fontfamily()[0] == "DejaVu Sans"
        assert c["lg"].get_texts()[0].get_fontfamily()[0] == "DejaVu Sans"
        assert text.get_fontstyle() == "italic"
        assert to_rgba(text.get_color()) == to_rgba("#234567")
        assert text._linespacing == 1.45
        box = text.get_bbox_patch()
        assert type(box.get_boxstyle()).__name__ == "Round"
        assert box.get_boxstyle().pad == .55
        assert box.get_facecolor() == to_rgba("linen")
        assert box.get_edgecolor() == to_rgba("navy")

    round_trip(tmp_path, [(named("text"), {"font_family": "Times New Roman", "style": "italic",
                "text_color": "#234567", "line_spacing": 1.45, "box_style": "round", "box_pad": .55,
                "box_fill": "linen", "box_edge": "navy"}), (named("fig"), {"figure_font": "DejaVu Sans"})], check)


@pytest.mark.parametrize("mode,expected", [
    ("auto", None), ("fixed0", "0"), ("fixed1", "0.2"), ("fixed2", "0.25"),
    ("fixed3", "0.250"), ("fixed4", "0.2500"), ("percent", "25%"),
    ("scientific", None), ("thousands", "12,345.625"),
])
def test_tick_formats(tmp_path, mode, expected):
    def check(c, _):
        axis = c["ax"].xaxis
        formatter = axis.get_major_formatter()
        if mode in ("auto", "scientific"):
            assert isinstance(formatter, ScalarFormatter)
            if mode == "scientific":
                axis.set_view_interval(1000, 3000, ignore=True)
                formatter.format_ticks([1000, 2000, 3000])
                assert r"\times\mathdefault{10^{3}}" in formatter.get_offset()
        else:
            x = 12345.625 if mode == "thousands" else .25
            assert formatter(x) == expected

    round_trip(tmp_path, [(lambda c: c["ax"].xaxis, {"tick_format": mode})], check)


def test_ticks_and_axes(tmp_path):
    values = {"x_invert": True, "y_invert": True, "aspect": "equal", "x_labelpad": 8, "y_labelpad": 9,
              "x_side": "top", "y_side": "right", "spine_width_all": 2, "spine_color_all": "green"}
    for i, side in enumerate(tweak.SPINES):
        values["spine_width_" + side] = i + 3
        values["spine_color_" + side] = ("red", "blue", "orange", "teal")[i]

    def check(c, meta):
        ax = c["ax"]
        assert ax.xaxis_inverted() and ax.yaxis_inverted()
        assert ax.get_aspect() == 1
        assert (ax.xaxis.labelpad, ax.yaxis.labelpad) == (8, 9)
        assert (ax.xaxis.get_label_position(), ax.yaxis.get_label_position()) == ("top", "right")
        for side in tweak.SPINES:
            assert ax.spines[side].get_linewidth() == values["spine_width_" + side]
            assert ax.spines[side].get_edgecolor() == to_rgba(values["spine_color_" + side])
        assert c["data"].spines["right"].get_linewidth() == 4
        assert c["data"].spines["top"].get_edgecolor() == to_rgba("purple")
        tick = ax.xaxis.get_major_ticks()[0]
        assert (tick.get_pad(), tick.tick2line.get_markersize(), tick.tick2line.get_markeredgewidth()) == (7, 8, 1.75)
        assert (tick.label2.get_fontsize(), tick.label2.get_rotation()) == (13, 30)
        assert tick.label2.get_visible() and not tick.label1.get_visible()
        assert tick.label2.get_text() == "Edited A"
        assert all(not (t.label1.get_visible() or t.label2.get_visible()) for t in ax.yaxis.get_major_ticks())
        assert any(i.get("kind") == "ticks" and i.get("side") == 2 and i.get("member") == "A"
                   for i in meta["ids"].values())

    round_trip(tmp_path, [(named("ax"), values), (named("data"), {"spine_width_all": 4, "spine_color_all": "purple"}),
               (lambda c: c["ax"].xaxis, {"tick_pad": 7, "tick_labelsize": 13, "tick_length": 8,
                                         "tick_width": 1.75, "rotation": 30, "tick_labels": True,
                                         "rename": {"A": "Edited A"}}),
               (lambda c: c["ax"].yaxis, {"tick_labels": False})], check)


def test_legend(tmp_path):
    def check(c, _):
        legend = c["lg"]
        assert legend._ncols == 2
        assert len(legend._legend_handle_box.get_children()) == 2
        assert legend.get_title().get_text() == "Edited"
        assert legend.get_frame().get_alpha() == .35
        assert legend.markerscale == 2
        assert [t.get_text() for t in legend.get_texts()] == ["Gamma", "Alpha"]
        assert [t.get_fontsize() for t in legend.get_texts()] == [11, 11]
        assert legend.legend_handles[1].get_markersize() == c["a"].get_markersize() * 2

    round_trip(tmp_path, [(named("lg"), {"legend_columns": 2, "legend_title": "Edited", "legend_fontsize": 11,
                "legend_markerscale": 2, "legend_alpha": .35, "legend_order": [2, 1, 0], "legend_hidden": [1]})], check)


def test_bars_scatter_errorbars_lines_and_colorbar(tmp_path):
    def check(c, _):
        bar = c["bar"]
        assert bar.get_width() == pytest.approx(.3)
        assert bar.get_x() + bar.get_width() / 2 == pytest.approx(0)
        assert c["horiz"].get_height() == pytest.approx(.4)
        assert c["horiz"].get_y() + c["horiz"].get_height() / 2 == pytest.approx(0)
        assert bar.get_hatch() == "\\"
        assert bar.get_linewidth() == 1.8
        assert bar.get_edgecolor() == to_rgba("green")
        assert list(c["dots"].get_sizes()) == [42, 42]
        assert tuple(c["dots"].get_edgecolors()[0]) == to_rgba("navy")
        _, caps, ranges = c["error"].lines
        assert all(a.get_markersize() == 10 and a.get_markeredgewidth() == 1.7 for a in caps)
        assert ranges[0].get_linewidths()[0] == 1.7
        assert tuple(ranges[0].get_colors()[0]) == to_rgba("purple")
        cap = c["spare"].lines[-1]
        assert cap.get_marker() == "|" and cap.get_markersize() == 6
        assert c["a"].get_drawstyle() == "steps-post"
        assert c["a"].get_zorder() > c["b"].get_zorder()
        assert c["b"].get_zorder() < c["ax"].patch.get_zorder()
        cb = c["cb"]
        assert cb.ax.xaxis.label.get_text() == "Intensity"
        assert cb.ax.xaxis.label.get_fontsize() == 12
        assert isinstance(cb.locator, MultipleLocator)
        assert np.diff(cb.get_ticks()) == pytest.approx(.25)

    round_trip(tmp_path, [
        (named("bar"), {"bar_width": .5, "edge_color": "green", "edge_width": 1.8, "hatch": "\\"}),
        (named("horiz"), {"bar_width": .5}),
        (named("dots"), {"scatter_size": 42, "edge_color": "navy"}),
        (lambda c: c["error"].lines[2][0], {"error_cap": 5, "error_width": 1.7, "error_color": "purple"}),
        (lambda c: c["capless"].lines[2][0], {"error_cap": 3}),
        (named("a"), {"draw_style": "steps-post", "zorder": "front"}), (named("b"), {"zorder": "back"}),
        (lambda c: c["cb"].ax, {"cb_label": "Intensity", "cb_step": .25, "cb_labelsize": 12}),
    ], check)


@pytest.mark.parametrize("style,connection,rad,shape,conn", [
    ("->", "angle", None, ArrowStyle.CurveB, ConnectionStyle.Angle),
    ("-|>", "straight", None, ArrowStyle.CurveFilledB, ConnectionStyle.Arc3),
    ("-[", "arc3", .25, ArrowStyle.BracketB, ConnectionStyle.Arc3),
    ("fancy", "arc3", -.2, ArrowStyle.Fancy, ConnectionStyle.Arc3),
    ("simple", "straight", None, ArrowStyle.Simple, ConnectionStyle.Arc3),
    ("wedge", "straight", None, ArrowStyle.Wedge, ConnectionStyle.Arc3),
])
def test_arrows(tmp_path, style, connection, rad, shape, conn):
    def check(c, _):
        arrow = c["text"].arrow_patch
        assert isinstance(arrow.get_arrowstyle(), shape)
        assert isinstance(arrow.get_connectionstyle(), conn)
        assert arrow.get_mutation_scale() == 18
        if rad is not None:
            assert arrow.get_connectionstyle().rad == rad

    settings = {"arrow_style": style, "arrow_head": 18, "arrow_connection": connection}
    if rad is not None:
        settings["arrow_rad"] = rad
    round_trip(tmp_path, [(named("text"), settings)], check)


def test_figure_spacing_size_and_exports(tmp_path):
    def check(c, _):
        fig = c["fig"]
        assert fig.get_size_inches() * 25.4 == pytest.approx([70, 50])
        gs = c["ax"].get_subplotspec().get_gridspec()
        assert (gs.wspace, gs.hspace) == (.4, .6)
        assert c["ax"].get_position().bounds == pytest.approx(c["ax"].get_subplotspec().get_position(fig).bounds)
        for dpi in (300, 600, 1200):
            with Image.open(tmp_path / ("sample_%ddpi.png" % dpi)) as png:
                assert png.size == (int(70 / 25.4 * dpi), int(50 / 25.4 * dpi))
                assert png.info["dpi"] == pytest.approx((dpi, dpi), abs=.01)
        with Image.open(tmp_path / "sample.tiff") as tiff:
            assert tiff.info["compression"] == "tiff_lzw"
        assert (tmp_path / "sample.pdf").read_bytes().startswith(b"%PDF")
        assert b"<svg" in (tmp_path / "sample.svg").read_bytes()
        assert (tmp_path / "sample.eps").read_bytes().startswith(b"%!PS")

    round_trip(tmp_path, [(named("fig"), {"figure_width": 70, "figure_height": 50, "wspace": .4, "hspace": .6,
                "export": list(tweak.EXPORTS)})], check)


def test_invalid_properties_are_isolated(tmp_path):
    def check(c, _):
        assert c["text"].get_color() == to_rgba("red")
        assert c["a"].get_drawstyle() == "default"

    round_trip(tmp_path, [(named("text"), {"font_family": "Invalid", "text_color": "red"}),
                (named("a"), {"draw_style": "whatever", "bar_width": .5})], check,
               ("font_family", "draw_style", "bar_width"))


def test_spacing_skip_on_manual_axes(tmp_path):
    fig = plt.figure()
    ax = fig.add_axes([.1, .1, .8, .8])
    original = ax.get_position().bounds
    (tmp_path / "sample.tweaks.json").write_text('{"fig/figure":{"wspace":0.4,"hspace":0.5}}', encoding="utf-8")
    tweak.apply(fig, tmp_path, "sample")
    assert ax.get_position().bounds == original
    meta = json.loads((tmp_path / "sample.tweak_keys.json").read_text(encoding="utf-8"))["meta"]
    assert len(meta["problems"]) == 2
    assert all("GridSpec" in message for message in meta["problems"])
    plt.close(fig)
