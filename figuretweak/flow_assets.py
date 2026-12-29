"""Pictures for Figure-Best flowcharts: icons and images a flowchart shows.

A flowchart keeps its pictures in `assets` (flow.json): an SVG icon as cleaned markup inside the JSON, an image as a file
in `<stem>_assets/` beside the flow file. Rendering inlines both, so the generated page stays one file.

Sources: a local file, a pasted image, an image URL, a figure of the paper (its PNG, scaled down), an online icon
search (Iconify, free, no key), and an icon drawn by a language model through any OpenAI-compatible endpoint (for
example a local gateway), configured in %LOCALAPPDATA%\\figure_hub\\config.json under "ai".
"""
import base64
import hashlib
import io
import json
import os
import re
import time
import xml.etree.ElementTree as ET
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

SVG_NS = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK)
SAFE_TAGS = {"svg", "g", "path", "circle", "ellipse", "rect", "line", "polyline", "polygon", "defs", "lineargradient",
             "radialgradient", "stop", "clippath", "mask", "title", "desc", "use", "symbol", "text", "tspan", "pattern"}
IMAGE_TYPES = {b"\x89PNG": "image/png", b"\xff\xd8\xff": "image/jpeg", b"GIF8": "image/gif", b"RIFF": "image/webp"}
EXT = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp"}
MAX_BYTES = 12 * 1024 * 1024
MAX_SIDE = 2000                       # images are scaled down to this many pixels on the long side
UA = "Figure-Best (flowchart editor)"
ICONIFY = "https://api.iconify.design"
_cache = {}


# ---- SVG ----------------------------------------------------------------------------------------------------------
def clean_svg(text):
    """Safe inline SVG: known drawing elements only, no scripts, event handlers or outside references. Raises
    ValueError when the text is not an SVG."""
    m = re.search(r"<svg[\s\S]*</svg>", text or "", re.I)
    if not m:
        raise ValueError("不是 SVG")
    try:
        root = ET.fromstring(re.sub(r"<!DOCTYPE[^>]*>", "", m.group(0)))
    except ET.ParseError as e:
        raise ValueError("SVG 读不了：%s" % e)

    def local(tag):
        return tag.split("}", 1)[-1].lower()

    def scrub(el):
        for child in list(el):
            if not isinstance(child.tag, str) or local(child.tag) not in SAFE_TAGS:
                el.remove(child)
                continue
            scrub(child)
        for k in list(el.attrib):
            name, v = local(k), el.attrib[k]
            if name.startswith("on") or "javascript:" in v.lower() or (name == "href" and not v.startswith("#")) \
                    or (name == "style" and "url(" in v.lower() and "url(#" not in v.lower()):
                del el.attrib[k]
    if local(root.tag) != "svg":
        raise ValueError("不是 SVG")
    scrub(root)
    for k in ("width", "height"):                     # the page sizes the icon
        root.attrib.pop(k, None)
    if "viewBox" not in root.attrib:
        root.set("viewBox", "0 0 24 24")
    out = ET.tostring(root, encoding="unicode")
    if len(out) > 200000:
        raise ValueError("SVG 太大（%d 字）" % len(out))
    return out


# ---- images -------------------------------------------------------------------------------------------------------
def sniff(data):
    for magic, mime in IMAGE_TYPES.items():
        if data.startswith(magic):
            return mime
    head = data[:400].decode("utf-8", "ignore").lower()
    return "image/svg+xml" if "<svg" in head else None


def shrink(data, mime):
    """Scale a large raster down so the page stays light; returns (bytes, mime)."""
    try:
        from PIL import Image
    except ImportError:
        return data, mime
    try:
        with Image.open(io.BytesIO(data)) as im:
            if max(im.size) <= MAX_SIDE and len(data) < 1.5e6:
                return data, mime
            im.thumbnail((MAX_SIDE, MAX_SIDE))
            out = io.BytesIO()
            if mime == "image/jpeg" or (im.mode == "RGB" and len(data) > 3e6):
                im.convert("RGB").save(out, "JPEG", quality=88)
                return out.getvalue(), "image/jpeg"
            im.save(out, "PNG", optimize=True)
            return out.getvalue(), "image/png"
    except Exception:
        return data, mime


def add_asset(flow_path, d, data, name="", source=""):
    """Store picture bytes for flowchart d (kept in flow_path's folder); returns (asset id, entry, data URI)."""
    if len(data) > MAX_BYTES:
        raise ValueError("文件太大（%.1f MB，上限 12 MB）" % (len(data) / 1e6))
    mime = sniff(data)
    if not mime:
        raise ValueError("只能导入 PNG、JPG、GIF、WEBP 或 SVG")
    assets = d.setdefault("assets", {})
    digest = hashlib.sha1(data).hexdigest()[:10]
    aid = "a" + digest
    if mime == "image/svg+xml":
        svg = clean_svg(data.decode("utf-8", "ignore"))
        entry = {"kind": "svg", "svg": svg, "name": name, "source": source}
        uri = "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode()
    else:
        data, mime = shrink(data, mime)
        stem = os.path.basename(flow_path)[: -len(".flow.json")] if flow_path.endswith(".flow.json") else "flow"
        rel = "%s_assets/%s%s" % (stem, aid, EXT[mime])
        full = os.path.join(os.path.dirname(os.path.abspath(flow_path)), rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        if not os.path.exists(full):
            with open(full, "wb") as f:
                f.write(data)
        entry = {"kind": "image", "file": rel, "mime": mime, "name": name, "source": source}
        uri = "data:%s;base64,%s" % (mime, base64.b64encode(data).decode())
    assets[aid] = entry
    return aid, entry, uri


def inline_map(flow_path, d):
    """{asset id: data URI} for the images of flowchart d (SVG icons are drawn from their markup)."""
    out = {}
    base = os.path.dirname(os.path.abspath(flow_path)) if flow_path else ""
    for aid, a in (d.get("assets") or {}).items():
        if a.get("kind") == "image" and base:
            p = os.path.join(base, a.get("file", ""))
            if os.path.exists(p):
                with open(p, "rb") as f:
                    data = f.read()
                out[aid] = "data:%s;base64,%s" % (a.get("mime") or sniff(data) or "image/png", base64.b64encode(data).decode())
    return out


def fetch(url, limit=MAX_BYTES, timeout=20):
    """Bytes at an http(s) URL, at most limit bytes."""
    u = urlsplit(url)
    if u.scheme not in ("http", "https"):
        raise ValueError("只支持 http / https 网址")
    with urlopen(Request(url, headers={"User-Agent": UA}), timeout=timeout) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("文件太大（上限 %d MB）" % (limit // 1024 // 1024))
    return data


# ---- online icons (Iconify) -----------------------------------------------------------------------------------------
def icon_search(q, limit=64):
    """[icon name 'prefix:name'] for a search word (English works best)."""
    key = ("s", q, limit)
    if key not in _cache:
        data = json.loads(fetch("%s/search?query=%s&limit=%d" % (ICONIFY, quote(q), limit), 2_000_000, 15))
        _cache[key] = data.get("icons", [])
    return _cache[key]


def icon_svg(name):
    """Cleaned SVG of an Iconify icon 'prefix:name'."""
    if not re.fullmatch(r"[a-z0-9-]+:[a-z0-9-]+", name or ""):
        raise ValueError("图标名不对：%s" % name)
    key = ("i", name)
    if key not in _cache:
        prefix, icon = name.split(":")
        _cache[key] = clean_svg(fetch("%s/%s/%s.svg" % (ICONIFY, prefix, icon), 300_000, 15).decode("utf-8"))
    return _cache[key]


# ---- icons drawn by a language model --------------------------------------------------------------------------------
AI_PROMPT = """Draw ONE flat line icon for a scientific flowchart: {what}

Rules: output only SVG code, nothing else. viewBox="0 0 24 24", fill="none", stroke="currentColor", stroke-width="1.8",
stroke-linecap="round", stroke-linejoin="round". At most 14 shapes. No text, no gradients, no images, no colours other
than currentColor. Plain and readable at 24 px, like a good icon set; no 3D, no decoration."""


def ai_config(cfg):
    """The 'ai' block of the user's config with defaults: an OpenAI-compatible endpoint and models to try."""
    ai = dict(cfg.get("ai") or {})
    ai.setdefault("base_url", "http://127.0.0.1:8788/v1")
    ai.setdefault("models", ["gpt-5.6-sol"])
    ai.setdefault("gateway_config", os.path.join(os.environ.get("APPDATA", ""), "api-yes", "api-yes.json"))
    return ai


def _keys(ai, model):
    """API keys to try, in order: an environment variable named in the config, then the local gateway's enabled
    proxies (those of the listed credentials first) that serve the model. Keys are never returned to the page."""
    keys = []
    if ai.get("key_env") and os.environ.get(ai["key_env"]):
        keys.append(os.environ[ai["key_env"]])
    try:
        proxies = json.load(open(ai["gateway_config"], encoding="utf-8")).get("proxies", [])
    except (OSError, ValueError):
        proxies = []
    order = ai.get("credentials") or []
    proxies = [p for p in proxies if p.get("enabled") and p.get("key")]
    proxies.sort(key=lambda p: order.index(p.get("credentialId")) if p.get("credentialId") in order else len(order))
    for p in proxies:
        try:
            req = Request(ai["base_url"] + "/models", headers={"Authorization": "Bearer " + p["key"]})
            with urlopen(req, timeout=10) as r:
                if model in {m.get("id") for m in json.load(r).get("data", [])}:
                    keys.append(p["key"])
        except (OSError, ValueError):
            continue
    return keys


def ai_icon(what, cfg):
    """(svg, model) for an icon described in words. Raises ValueError with a readable reason."""
    what = (what or "").strip()[:300]
    if not what:
        raise ValueError("先写要画什么，例如“甲烷化反应器”")
    ai = ai_config(cfg)
    errors = []
    for model in ai["models"]:
        for key in _keys(ai, model):
            # streamed and not stored: account-backed gateways accept only this form of the Responses API
            body = json.dumps({"model": model, "instructions": "You draw icons. Reply with SVG code only.",
                               "input": [{"role": "user", "content": [{"type": "input_text", "text": AI_PROMPT.format(what=what)}]}],
                               "store": False, "stream": True}).encode("utf-8")
            req = Request(ai["base_url"] + "/responses", data=body, method="POST",
                          headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                                   "Accept": "text/event-stream"})
            pieces = []
            try:
                with urlopen(req, timeout=180) as r:
                    for raw in r:
                        line = raw.decode("utf-8", "ignore").strip()
                        if not line.startswith("data:") or line == "data: [DONE]":
                            continue
                        try:
                            ev = json.loads(line[5:])
                        except ValueError:
                            continue
                        if ev.get("type") == "response.output_text.delta":
                            pieces.append(ev.get("delta", ""))
                        elif ev.get("type") in ("response.failed", "error"):
                            raise OSError(json.dumps(ev.get("response", ev), ensure_ascii=False)[:200])
            except OSError as e:
                detail = ""
                if hasattr(e, "read"):
                    try:
                        detail = e.read().decode("utf-8", "ignore")[:160]
                    except OSError:
                        pass
                errors.append("%s：%s %s" % (model, getattr(e, "code", "") or e, detail))
                continue
            text = "".join(pieces)
            try:
                return clean_svg(text), model
            except ValueError as e:
                errors.append("%s 没画出 SVG（%s）" % (model, e))
    if not errors:
        raise ValueError("没有可用的 AI 接口：在 config.json 的 \"ai\" 里设置 base_url、models 和 key_env，"
                         "或启动本机的 OpenAI 兼容网关")
    raise ValueError("；".join(errors[:3]))


def figure_png(png_path):
    """Bytes of a paper figure scaled for a flowchart (long side 1600 px, white background)."""
    try:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        with Image.open(png_path) as im:
            im.thumbnail((1600, 1600))
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.split()[-1])
            out = io.BytesIO()
            bg.save(out, "PNG", optimize=True)
            return out.getvalue()
    except ImportError:
        return open(png_path, "rb").read()


def stamp():
    return time.strftime("%Y-%m-%d %H:%M")
