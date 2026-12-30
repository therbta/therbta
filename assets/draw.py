"""Draws the README artwork.

Terrain: USGS elevation, served as AWS Terrain Tiles (Terrarium PNGs).
Bus routes: Green Mountain Transit's public GTFS feed.
Fonts: Schibsted Grotesk, Source Serif 4 and Mukta, converted to outlines.

    pip install numpy scipy scikit-image contourpy pillow fonttools brotli uharfbuzz
    npm install --no-save @fontsource/schibsted-grotesk @fontsource/source-serif-4 @fontsource/mukta
    python assets/draw.py          # everything
    python assets/draw.py buses    # only today's bus map, run daily by .github/workflows/buses.yml
"""

import csv
import io
import math
import sys
import urllib.request
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import contourpy
import numpy as np
import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
from skimage.measure import approximate_polygon

OUT = Path(__file__).resolve().parent
FONTS = OUT.parent / "node_modules" / "@fontsource"
TILES = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
GTFS = "https://data.trilliumtransit.com/gtfs/ccta-vt-us/ccta-vt-us.zip"
ZOOM = 12

SOUTH_BURLINGTON = (44.4669, -73.171)
MANSFIELD = (44.5439, -72.8143)
CAMELS_HUMP = (44.3195, -72.8863)
LAKE_SHORE_M = 30.6  # Champlain's surface sits at about 29 m

THEMES = {
    "light": dict(line="#2f6b4f", minor=0.34, index=0.75, water="#e6eef0", shore="#7f9aa3",
                  lake_label="#56737e", ink="#17211c", label="#4d5b54", dot="#d4470f"),
    "dark": dict(line="#6fae8e", minor=0.34, index=0.80, water="#14212a", shore="#4f6b78",
                 lake_label="#8aa9b7", ink="#eef3f0", label="#a3b2ab", dot="#ff7a45"),
}

DESKTOP = dict(suffix="", width=846, height=236, lon=(-73.42, -72.745), lat=44.4965, interval=60)
MOBILE = dict(suffix="-mobile", width=360, height=220, lon=(-73.44, -72.72), lat=44.437, interval=90)


# Elevation

def tile_position(lat, lon):
    n = 2 ** ZOOM
    x = (lon + 180) / 360 * n
    y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def load_elevation(west=-73.45, east=-72.70, south=44.25, north=44.66):
    left, top = (int(v) for v in tile_position(north, west))
    right, bottom = (int(v) for v in tile_position(south, east))
    rows = []

    for y in range(top, bottom + 1):
        row = []
        for x in range(left, right + 1):
            with urllib.request.urlopen(TILES.format(z=ZOOM, x=x, y=y), timeout=30) as response:
                rgb = np.asarray(Image.open(io.BytesIO(response.read())).convert("RGB"), np.float32)
            row.append(rgb[..., 0] * 256 + rgb[..., 1] + rgb[..., 2] / 256 - 32768)
        rows.append(np.hstack(row))

    return np.vstack(rows), left, top


ELEVATION, TILE_LEFT, TILE_TOP = load_elevation()


def pixel(lat, lon):
    x, y = tile_position(lat, lon)
    return (x - TILE_LEFT) * 256, (y - TILE_TOP) * 256


def kilometres(a, b):
    north = (b[0] - a[0]) * 111.2
    east = (b[1] - a[1]) * 111.32 * math.cos(math.radians(a[0]))
    return math.hypot(north, east)


# SVG helpers

def fmt(value, digits=1):
    text = f"{value:.{digits}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def to_path(points, closed=False):
    """Relative line segments at 0.1px precision, which keeps the files small."""
    snapped = [(round(x * 10), round(y * 10)) for x, y in points]
    steps = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(snapped, snapped[1:]) if a != b]
    if not steps:
        return ""

    start = f"M{fmt(snapped[0][0] / 10)} {fmt(snapped[0][1] / 10)}l"
    body = " ".join(f"{fmt(dx / 10)} {fmt(dy / 10)}" for dx, dy in steps).replace(" -", "-")
    return start + body + ("z" if closed else "")


def load_font(family, weight, style="normal"):
    subsets = ("latin", "latin-ext")  # ş is in latin-ext
    return [TTFont(FONTS / family / "files" / f"{family}-{s}-{weight}-{style}.woff2") for s in subsets]


BOLD = load_font("schibsted-grotesk", 700)
MEDIUM = load_font("schibsted-grotesk", 500)
ITALIC = load_font("source-serif-4", 400, "italic")
SERIF = load_font("source-serif-4", 600)


def outline(text, x, y, size, font, anchor="start", tracking=0):
    """Returns the text as path data, plus its bounding box."""
    glyphs, width = [], 0
    for char in text:
        face = next(f for f in font if ord(char) in f.getBestCmap())
        name = face.getBestCmap()[ord(char)]
        scale = size / face["head"].unitsPerEm
        glyphs.append((face, name, scale, width))
        width += face["hmtx"][name][0] * scale + tracking

    width -= tracking
    x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
    data = ""
    for face, name, scale, offset in glyphs:
        glyph_set = face.getGlyphSet()
        pen = SVGPathPen(glyph_set, ntos=lambda v: fmt(v, 2))
        glyph_set[name].draw(TransformPen(pen, (scale, 0, 0, -scale, x + offset, y)))
        data += pen.getCommands()

    return data, (x, y - size * 0.8, x + width, y + size * 0.25)


def triangle(x, y, r):
    return f"M{fmt(x)} {fmt(y - r)}l{fmt(r * 0.95)} {fmt(r * 1.6)}h{fmt(-r * 1.9)}z"


# Map

def draw_map(theme_name, layout):
    theme = THEMES[theme_name]
    width, height, interval = layout["width"], layout["height"], layout["interval"]
    mobile = layout is MOBILE

    left, centre = pixel(layout["lat"], layout["lon"][0])
    right, _ = pixel(layout["lat"], layout["lon"][1])
    scale = (right - left) / width
    top = centre - height / 2 * scale

    def place(point):
        x, y = pixel(*point)
        return (x - left) / scale, (y - top) / scale

    margin = 6
    xs = np.arange(-margin, width + margin + 1, 1.0)
    ys = np.arange(-margin, height + margin + 1, 1.0)
    grid_x, grid_y = np.meshgrid(left + xs * scale, top + ys * scale)
    smooth = gaussian_filter(ELEVATION, scale / 2)
    ground = gaussian_filter(map_coordinates(smooth, [grid_y, grid_x], order=1, mode="nearest"), 1.1)

    # Contours: every fifth line is heavier, as on a USGS quad.
    lines = contourpy.contour_generator(xs, ys, ground)
    minor = index = ""
    for step in range(2, int(ELEVATION.max() // interval) + 1):
        for line in lines.lines(step * interval):
            if np.hypot(*np.diff(line, axis=0).T).sum() < 9:
                continue
            data = to_path(approximate_polygon(line, 0.25), np.allclose(line[0], line[-1]))
            if step % 5:
                minor += data
            else:
                index += data

    # The lake runs off the map, so pad the grid to close its outline.
    padded = np.pad(ground, 1, constant_values=999)
    padded_x = np.r_[xs[0] - 1, xs, xs[-1] + 1]
    padded_y = np.r_[ys[0] - 1, ys, ys[-1] + 1]
    lake = ""
    for line in contourpy.contour_generator(padded_x, padded_y, padded).lines(LAKE_SHORE_M):
        x, y = line.T
        area = abs((x[:-1] * y[1:] - x[1:] * y[:-1]).sum()) / 2
        if area > 12:
            lake += to_path(approximate_polygon(line, 0.25), True)

    # Labels, each with a soft gap cut out of the lines behind it.
    labels, gaps = [], []

    def label(text, x, y, size, font=MEDIUM, colour="label", anchor="start", tracking=0, pad=4):
        data, box = outline(text, x, y, size, font, anchor, tracking)
        labels.append(f'<path fill="{theme[colour]}" d="{data}"/>')
        gaps.append(
            f'<rect x="{fmt(box[0] - pad)}" y="{fmt(box[1] - pad * 0.6)}" '
            f'width="{fmt(box[2] - box[0] + pad * 2)}" height="{fmt(box[3] - box[1] + pad * 1.2)}" rx="5"/>'
        )

    home_x, home_y = place(SOUTH_BURLINGTON)
    peak_x, peak_y = place(MANSFIELD)
    peaks = triangle(peak_x, peak_y, 4 if mobile else 5)

    if mobile:
        hump_x, hump_y = place(CAMELS_HUMP)
        peaks += triangle(hump_x, hump_y, 4)
        label("Barış Taşkıran", 14, height - 36, 32, BOLD, "ink", tracking=-0.7, pad=6)
        label("44.47° N  73.17° W", 15, height - 15, 13)
        label("South Burlington", home_x + 13, home_y + 4, 13)
        label("Mt. Mansfield", peak_x - 9, peak_y - 6, 13, anchor="end")
        label("Camel’s", hump_x + 10, hump_y - 1, 13)
        label("Hump", hump_x + 10, hump_y + 13, 13)
        lake_x, lake_y = place((44.452, -73.338))
        lake_size, lake_angle = 13, -80
    else:
        label("Barış Taşkıran", home_x + 22, home_y + 6, 46, BOLD, "ink", tracking=-1.1, pad=8)
        label("South Burlington, Vermont   44.47° N  73.17° W", home_x + 24, home_y + 35, 15)
        label("Mt. Mansfield", peak_x - 12, peak_y - 6, 15, anchor="end")
        lake_x, lake_y = place((44.452, -73.305))
        lake_size, lake_angle = 17, -80

    lake_label, _ = outline("Lake Champlain", 0, 0, lake_size, ITALIC)
    stroke = 0.7 if mobile else 0.8
    dot = 4 if mobile else 5

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img">
<title>Barış Taşkıran. Contour map from Lake Champlain to Mount Mansfield, with South Burlington, Vermont marked.</title>
<!-- {interval} m contours from USGS elevation data. Generated by assets/draw.py -->
<defs>
<clipPath id="frame"><rect width="{width}" height="{height}" rx="6"/></clipPath>
<filter id="soften" x="-5%" y="-20%" width="110%" height="140%"><feGaussianBlur stdDeviation="{3 if mobile else 5}"/></filter>
<mask id="gaps"><rect width="{width}" height="{height}" fill="#fff"/><g filter="url(#soften)">{"".join(gaps)}</g></mask>
</defs>
<g clip-path="url(#frame)">
<path fill="{theme["water"]}" d="{lake}"/>
<g mask="url(#gaps)" fill="none" stroke-linejoin="round">
<path stroke="{theme["shore"]}" stroke-width=".8" d="{lake}"/>
<path stroke="{theme["line"]}" stroke-width="{stroke}" stroke-opacity="{theme["minor"]}" d="{minor}"/>
<path stroke="{theme["line"]}" stroke-width="{fmt(stroke + 0.35, 2)}" stroke-opacity="{theme["index"]}" d="{index}"/>
</g>
</g>
<path fill="{theme["lake_label"]}" transform="translate({fmt(lake_x)} {fmt(lake_y)}) rotate({lake_angle})" d="{lake_label}"/>
<path fill="{theme["line"]}" d="{peaks}"/>
<circle cx="{fmt(home_x)}" cy="{fmt(home_y)}" r="{dot}" fill="{theme["dot"]}"/>
<circle cx="{fmt(home_x)}" cy="{fmt(home_y)}" r="{dot + 4}" fill="none" stroke="{theme["dot"]}" stroke-opacity=".45"/>
{chr(10).join(labels)}
</svg>
"""
    (OUT / f"map{layout['suffix']}-{theme_name}.svg").write_text(svg, encoding="utf-8")


# Elevation profile

def draw_profile(theme_name, layout):
    theme = THEMES[theme_name]
    mobile = layout is MOBILE
    width, height = layout["width"], 92 if mobile else 112
    base, top = height - 22, 22
    size = 12 if mobile else 14

    # A straight line through both points, extended west to the lake and east past the summit.
    before, after = 0.42, 0.16
    home, summit = np.array(SOUTH_BURLINGTON), np.array(MANSFIELD)
    start = home - (summit - home) * before
    end = summit + (summit - home) * after

    t = np.linspace(0, 1, width * 2)
    track = np.array([pixel(*(start + (end - start) * step)) for step in t])
    ground = map_coordinates(gaussian_filter(ELEVATION, 2), [track[:, 1], track[:, 0]], order=1)
    ground = gaussian_filter(ground, 1.2)

    x = t * width
    y = base - (ground - ground.min()) / (ground.max() - ground.min()) * (base - top)
    profile = to_path(approximate_polygon(np.c_[x, y], 0.15))

    home_i = int(np.argmin(abs(t - before / (1 + before + after))))
    peak_i = int(np.argmax(ground))
    water = np.flatnonzero(ground[:home_i] < LAKE_SHORE_M)
    shore_x = x[water[-1]]
    miles = round(kilometres(SOUTH_BURLINGTON, MANSFIELD) * 0.62137)

    labels = []

    def label(text, at_x, at_y, font=MEDIUM, colour="label", anchor="middle"):
        data, box = outline(text, at_x, at_y, size, font, anchor)
        labels.append(f'<path fill="{theme[colour]}" d="{data}"/>')
        return box

    ruler_y = base + 12
    label("Lake Champlain", 0, base + 16, ITALIC, "lake_label", "start")
    label("South Burlington", x[home_i], y[home_i] - 13)
    label("Mt. Mansfield", x[peak_i] - 14, y[peak_i] + 3, anchor="end")
    box = label(f"{miles} miles", (x[home_i] + x[peak_i]) / 2, ruler_y + 4)
    ruler = (
        f"M{fmt(x[home_i])} {ruler_y - 4}v8m0-4H{fmt(box[0] - 8)}"
        f"M{fmt(box[2] + 8)} {ruler_y}H{fmt(x[peak_i])}m0-4v8"
    )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img">
<title>Elevation profile from Lake Champlain through South Burlington to the summit of Mount Mansfield, {miles} miles away.</title>
<!-- USGS elevation data, vertical scale exaggerated. Generated by assets/draw.py -->
<path fill="{theme["line"]}" fill-opacity=".1" d="{profile}V{base}H0z"/>
<path fill="none" stroke="{theme["line"]}" stroke-width="1.3" stroke-linejoin="round" d="{profile}"/>
<path stroke="{theme["shore"]}" stroke-width="2.5" d="M0 {base}H{fmt(shore_x)}"/>
<path fill="none" stroke="{theme["label"]}" stroke-opacity=".6" d="{ruler}"/>
<circle cx="{fmt(x[home_i])}" cy="{fmt(y[home_i])}" r="4" fill="{theme["dot"]}"/>
{chr(10).join(labels)}
</svg>
"""
    (OUT / f"profile{layout['suffix']}-{theme_name}.svg").write_text(svg, encoding="utf-8")


# Bus routes

def is_city_route(row):
    """Local routes and the Sunday circulators, without school runs or long-distance commuters."""
    number = row["route_short_name"]
    return number.isdigit() and (int(number) <= 20 or number in ("756", "778"))


def load_routes(today):
    """The most-travelled shape in each direction, for the routes that run today."""
    with urllib.request.urlopen(GTFS, timeout=60) as response:
        feed = zipfile.ZipFile(io.BytesIO(response.read()))

    def rows(name):
        return csv.DictReader(io.TextIOWrapper(feed.open(name), "utf-8-sig"))

    date, weekday = today.strftime("%Y%m%d"), today.strftime("%A").lower()
    services = {
        row["service_id"]
        for row in rows("calendar.txt")
        if row[weekday] == "1" and row["start_date"] <= date <= row["end_date"]
    }
    for row in rows("calendar_dates.txt"):
        if row["date"] == date:
            (services.add if row["exception_type"] == "1" else services.discard)(row["service_id"])

    routes = {row["route_id"]: row["route_color"] for row in rows("routes.txt") if is_city_route(row)}
    trips = defaultdict(Counter)
    for row in rows("trips.txt"):
        if row["service_id"] in services and row["route_id"] in routes and row["shape_id"]:
            trips[row["route_id"], row["direction_id"]][row["shape_id"]] += 1

    colours = {count.most_common(1)[0][0]: routes[key[0]] for key, count in trips.items()}
    points = defaultdict(list)
    for row in rows("shapes.txt"):
        if row["shape_id"] in colours:
            order = int(row["shape_pt_sequence"])
            points[row["shape_id"]].append((order, float(row["shape_pt_lat"]), float(row["shape_pt_lon"])))

    stops = [(float(row["stop_lat"]), float(row["stop_lon"])) for row in rows("stops.txt") if row["stop_lat"]]
    return [(colours[key], sorted(line)) for key, line in points.items()], stops


def draw_buses(theme_name, mobile, routes, stops, today):
    theme = THEMES[theme_name]
    width, height = (360, 230) if mobile else (846, 260)
    west, east, lat = (-73.285, -73.065, 44.478) if mobile else (-73.318, -73.030, 44.479)

    left, centre = pixel(lat, west)
    scale = (pixel(lat, east)[0] - left) / width
    top = centre - height / 2 * scale

    def place(point):
        x, y = pixel(*point)
        return (x - left) / scale, (y - top) / scale

    xs, ys = np.arange(-8.0, width + 9), np.arange(-8.0, height + 9)
    grid_x, grid_y = np.meshgrid(left + xs * scale, top + ys * scale)
    ground = map_coordinates(gaussian_filter(ELEVATION, 1), [grid_y, grid_x], order=1, mode="nearest")
    padded = np.pad(ground, 1, constant_values=999)
    lake = "".join(
        to_path(approximate_polygon(line, 0.25), True)
        for line in contourpy.contour_generator(
            np.r_[xs[0] - 1, xs, xs[-1] + 1], np.r_[ys[0] - 1, ys, ys[-1] + 1], padded
        ).lines(LAKE_SHORE_M)
        if len(line) > 60
    )

    lines, near = [], []
    for colour, shape in routes:
        track = np.array([place((lat_, lon)) for _, lat_, lon in shape])
        near.append(track)
        data = to_path(approximate_polygon(track, 0.35))
        lines.append(f'<path stroke="#{colour}" d="{data}"/>')

    # Only the stops that sit on a route we drew.
    track = np.vstack(near) if near else np.empty((0, 2))
    dots = set()
    for stop in stops if near else ():
        x, y = place(stop)
        if 0 < x < width and 0 < y < height and np.min(np.hypot(*(track - (x, y)).T)) < 1.5:
            dots.add((round(x), round(y)))
    dots = "".join(f"M{x} {y}h0" for x, y in sorted(dots))

    # The date sits in the lake, so a map that stops updating can't pass for today's.
    size = 13 if mobile else 18
    left_edge, bottom = (12, height - 14) if mobile else (24, height - 22)
    captions = [today.strftime("%A"), f"{today:%B} {today.day}"]
    if not routes:
        captions.append("No buses today")
    date_label = "".join(
        outline(text, left_edge, bottom - (len(captions) - 1 - i) * size * 1.3, size, ITALIC)[0]
        for i, text in enumerate(captions)
    )

    ground_fill = "#f3f6f4" if theme_name == "light" else "#121a18"
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img">
<title>Green Mountain Transit bus routes around Burlington, Vermont, running on {today:%A}, {today:%B} {today.day}.</title>
<!-- Routes from the public GTFS feed. Generated by assets/draw.py -->
<defs><clipPath id="frame"><rect width="{width}" height="{height}" rx="6"/></clipPath></defs>
<g clip-path="url(#frame)">
<rect width="{width}" height="{height}" fill="{ground_fill}"/>
<path fill="{theme["water"]}" stroke="{theme["shore"]}" stroke-width=".8" d="{lake}"/>
<g fill="none" stroke-width="{2.6 if mobile else 3.2}" stroke-linejoin="round" stroke-linecap="round">{"".join(lines)}</g>
<path stroke="{ground_fill}" stroke-width="{1.2 if mobile else 1.5}" stroke-linecap="round" d="{dots}"/>
<path fill="{theme["lake_label"]}" d="{date_label}"/>
</g>
</svg>
"""
    (OUT / f"buses{'-mobile' if mobile else ''}-{theme_name}.svg").write_text(svg, encoding="utf-8")


# Lettering panels. Solid backgrounds, so one file works in both themes.

def panel(name, width, height, background, title, body):
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img">
<title>{title}</title>
<rect width="{width}" height="{height}" rx="6" fill="{background}"/>
{chr(10).join(body)}
</svg>
"""
    (OUT / f"{name}.svg").write_text(svg, encoding="utf-8")


def draw_headline(mobile):
    """A made-up headline marked up the way the VT Scout checks would mark it."""
    width, height = (360, 190) if mobile else (846, 210)
    size, margin = (36, 24) if mobile else (76, 44)
    first, second = (88, 148) if mobile else (92, 166)
    paper, mark = "#f4f7f5", "#ff8a5c"
    body = []

    bar = 150 if mobile else 320
    body.append(f'<rect x="{margin}" y="{fmt(first - size * 0.72)}" width="{bar}" height="{fmt(size * 0.84)}" fill="{mark}"/>')
    data, _ = outline("of Barre", margin + bar + size * 0.28, first, size, SERIF)
    body.append(f'<path fill="{paper}" d="{data}"/>')

    data, box = outline("was", margin, second, size, SERIF)
    body.append(f'<path fill="{paper}" d="{data}"/>')
    data, struck = outline("arrested", box[2] + size * 0.28, second, size, SERIF)
    body.append(f'<path fill="{paper}" fill-opacity=".45" d="{data}"/>')
    line_y = second - size * 0.24
    body.append(f'<path stroke="{mark}" stroke-width="{size * 0.07:.1f}" stroke-linecap="round" d="M{fmt(struck[0] - 5)} {fmt(line_y + 3)}L{fmt(struck[2] + 5)} {fmt(line_y - 3)}"/>')
    data, _ = outline("cited", struck[2] + size * 0.3, second, size, ITALIC)
    body.append(f'<path fill="{mark}" d="{data}"/>')

    title = "A headline being corrected: the name is blocked out, and the word arrested is struck through and replaced with cited."
    panel(f"headline{'-mobile' if mobile else ''}", width, height, "#0d3b2a", title, body)


def shape_devanagari(text, x, y, size):
    """Devanagari needs real shaping, so this goes through HarfBuzz."""
    face = TTFont(FONTS / "mukta" / "files" / "mukta-devanagari-700-normal.woff2")
    face.flavor = None
    raw = io.BytesIO()
    face.save(raw)
    font = hb.Font(hb.Face(raw.getvalue()))
    buffer = hb.Buffer()
    buffer.add_str(text)
    buffer.guess_segment_properties()
    hb.shape(font, buffer)

    scale = size / face["head"].unitsPerEm
    glyph_set, order, data = face.getGlyphSet(), face.getGlyphOrder(), ""
    for info, position in zip(buffer.glyph_infos, buffer.glyph_positions):
        pen = SVGPathPen(glyph_set, ntos=lambda v: fmt(v, 2))
        offset = (scale, 0, 0, -scale, x + position.x_offset * scale, y - position.y_offset * scale)
        glyph_set[order[info.codepoint]].draw(TransformPen(pen, offset))
        data += pen.getCommands()
        x += position.x_advance * scale
    return data, x


def draw_languages(mobile):
    width, height = (360, 190) if mobile else (846, 210)
    size, margin = (36, 24) if mobile else (62, 44)
    rows = [["English", "Español"], ["Français", "नेपाली"], ["Kreyòl Ayisyen"]] if mobile else [
        ["English", "Español", "नेपाली"], ["Français", "Kreyòl Ayisyen"]]
    first = 62 if mobile else 90
    leading = 48 if mobile else 76
    body = []

    for i, row in enumerate(rows):
        x = margin
        for word in row:
            y = first + i * leading
            if word == "नेपाली":
                data, end = shape_devanagari(word, x, y, size * 1.12)
            else:
                data, box = outline(word, x, y, size, BOLD, tracking=-size * 0.022)
                end = box[2]
            body.append(f'<path fill="#fff" d="{data}"/>')
            x = end + size * 0.42

    title = "The five languages in the VEA employee app: English, Spanish, French, Haitian Creole and Nepali."
    panel(f"languages{'-mobile' if mobile else ''}", width, height, "#c8430e", title, body)


def main():
    if "buses" not in sys.argv[1:]:
        for name in THEMES:
            for page_layout in (DESKTOP, MOBILE):
                draw_map(name, page_layout)
                draw_profile(name, page_layout)
        for mobile in (False, True):
            draw_headline(mobile)
            draw_languages(mobile)

    today = datetime.now(ZoneInfo("America/New_York"))
    routes, stops = load_routes(today)
    for name in THEMES:
        for mobile in (False, True):
            draw_buses(name, mobile, routes, stops, today)


if __name__ == "__main__":
    main()
