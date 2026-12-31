"""Draws the terminal card in the README. Runs nightly from .github/workflows/card.yml.

    pip install numpy pillow scikit-image
    git clone https://github.com/therbta/devplusbar
    GITHUB_TOKEN=... python assets/card.py devplusbar
"""

import colorsys
import json
import os
import random
import re
import subprocess
import sys
import urllib.request
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from skimage.exposure import equalize_adapthist

LOGIN = "therbta"
ASSETS = Path(__file__).resolve().parent
YEARS = ASSETS.parent / "years"
README = ASSETS.parent / "README.md"
FIRST_YEAR = 2026
LOG_START = "59ee21c"  # commit messages are in English from here on
FONT = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,'DejaVu Sans Mono','Liberation Mono',monospace"

BACKGROUND, RULE = "#0d1117", "#30363d"
TEXT, MUTED, DIM = "#e6edf3", "#8b949e", "#6e7681"
GREEN, BLUE, ORANGE = "#8be32d", "#3ba3ff", "#ff9a3c"
BARS = ("#0e4429", "#006d32", "#26a641", "#39d353", GREEN)

ABOUT = [
    ("Languages", "TypeScript, Swift, JavaScript"),
    ("Human", "Turkish, English"),
    ("Stack", "React, Expo, Node, Postgres"),
    ("Agent", "Claude Code"),
    ("Side quests", "drones, Euro Truck Simulator 2"),
]

# Outline of the head and shoulders in avatar.png. Outside it, only the paint is drawn.
SILHOUETTE = [
    (105, 460), (118, 378), (150, 330), (147, 290), (122, 245), (106, 205), (95, 150), (108, 100),
    (150, 52), (200, 24), (245, 11), (292, 28), (316, 75), (302, 110), (313, 135), (322, 155),
    (352, 163), (350, 208), (328, 215), (336, 245), (336, 300), (326, 326), (286, 336), (284, 362),
    (318, 398), (326, 430), (372, 460),
]


# Data

def github(query):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query}).encode(),
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.load(response)

    if body.get("errors"):
        raise SystemExit(body["errors"])
    return body["data"]


def load_stats(last_day):
    data = github(f"""{{
      user(login: "{LOGIN}") {{
        repositories(privacy: PUBLIC, ownerAffiliations: OWNER) {{ totalCount }}
        contributionsCollection(from: "{last_day.year}-01-01T00:00:00Z", to: "{last_day}T23:59:59Z") {{
          contributionCalendar {{ weeks {{ contributionDays {{ date contributionCount }} }} }}
        }}
      }}
    }}""")["user"]

    weeks = data["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = {
        date.fromisoformat(day["date"]): day["contributionCount"]
        for week in weeks
        for day in week["contributionDays"]
    }
    days = {day: count for day, count in sorted(days.items()) if day.year == last_day.year and day <= last_day}
    return days, data["repositories"]["totalCount"]


def pick_commits(repo, count=5, longest=56):
    log = subprocess.run(
        ["git", "-C", repo, "log", "--oneline", "--no-merges", "--abbrev=7", f"{LOG_START}..HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    commits = [line.split(" ", 1) for line in log]
    return random.sample([c for c in commits if len(c[1]) <= longest], count)


def release_file(repo):
    """The app source file that changed most in the newest release, as it was in that release."""
    def git(*args):
        return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, check=True).stdout

    tags = git("tag", "--list", "v*", "--sort=-version:refname").split()
    for tag, previous in zip(tags, tags[1:]):
        changes = []
        diff = git("diff", "--numstat", "--no-renames", "--diff-filter=AM", previous, tag, "--", "Sources/*.swift")
        for line in diff.splitlines():
            added, removed, path = line.split("\t")
            changes.append((int(added) + int(removed), path))
        if changes:
            path = max(changes)[1]
            return Path(path).name, tag.removeprefix("v"), git("show", f"{tag}:{path}")
    raise SystemExit("No release with a changed Swift file")


def short(day):
    return f"{day:%b} {day.day}"


def longest_streak(days):
    best, run = [], []
    for day, count in days.items():
        run = run + [day] if count else []
        if len(run) > len(best):
            best = run
    return best


def year_lines(days, public_repos):
    busiest = max(days, key=days.get)
    streak = longest_streak(days)
    quiet = sum(1 for day, count in days.items() if not count)
    named = {(12, 24): "Christmas Eve", (12, 25): "Christmas Day", (1, 1): "New Year's Day"}
    when = named.get((busiest.month, busiest.day), short(busiest))

    if len(streak) > 1:
        streak_text = f"{len(streak)} days, {short(streak[0])} to {short(streak[-1])}"
    else:
        streak_text = f"{len(streak)} day{'' if len(streak) == 1 else 's'}"

    return [
        ("Contributions", f"{sum(days.values()):,}"),
        ("Busiest day", f"{days[busiest]:,}, on {when}" if days[busiest] else "not yet"),
        ("Streak", streak_text),
        ("Days off", str(quiet)),
        ("Repos", f"{public_repos} public, the rest private"),
    ]


# Drawing

def text(x, y, size, *parts, extra=""):
    spans = "".join(f'<tspan fill="{colour}">{escape(value)}</tspan>' for value, colour in parts)
    return f'<text x="{x}" y="{y:.0f}" font-size="{size}" xml:space="preserve"{extra}>{spans}</text>'


def rule(x, y, width):
    return f'<path d="M{x} {y:.0f}h{width:.0f}" stroke="{RULE}"/>'


def draw_portrait(source, x0, y0, columns=108, rows=58, cell=4.08, leading=7.35, size=7):
    """Each letter is the next character of the source file. The colour carries the picture."""
    source = re.sub(r"[^!-~]+", "", re.sub(r"//.*", "", source))

    photo = Image.open(ASSETS / "avatar.png").convert("RGB")
    mask = Image.new("L", photo.size, 0)
    ImageDraw.Draw(mask).polygon(SILHOUETTE, fill=255)
    grey = equalize_adapthist(np.asarray(photo.convert("L")), kernel_size=150, clip_limit=0.008)
    grey = Image.fromarray((grey * 255).astype("uint8")).filter(ImageFilter.UnsharpMask(3, 110, 2))
    photo, mask, grey = (image.resize((columns, rows), Image.LANCZOS) for image in (photo, mask, grey))

    def colour_at(x, y):
        hue, saturation, value = colorsys.rgb_to_hsv(*(c / 255 for c in photo.getpixel((x, y))))
        if saturation > 0.40 and value > 0.30:
            rgb = colorsys.hsv_to_rgb(
                round(hue * 24) / 24,
                min(1, round(saturation * 4) / 4 + 0.1),
                max(0.35, round(min(1, value * 1.15) * 5) / 5),
            )
            return "#%02x%02x%02x" % tuple(int(c * 255) for c in rgb)
        if mask.getpixel((x, y)) > 110:
            light = min(1, max(0, (grey.getpixel((x, y)) / 255 - 0.07) / 0.76)) ** 0.95
            level = int(42 + round(light * 8) / 8 * 207)
            return "#%02x%02x%02x" % (level, min(255, level + 4), min(255, level + 10))
        return None

    out, position = [], 0
    for y in range(rows):
        runs = []
        for x in range(columns):
            colour = colour_at(x, y)
            letter = " "
            if colour:
                letter = source[position % len(source)]
                position += 1
            if runs and runs[-1][1] == colour:
                runs[-1][0] += letter
            else:
                runs.append([letter, colour])

        if any(colour for _, colour in runs):
            spans = "".join(
                f'<tspan fill="{colour}">{escape(value)}</tspan>' if colour else value
                for value, colour in runs
            )
            out.append(
                f'<text x="{x0}" y="{y0 + y * leading:.1f}" font-size="{size}" font-weight="700" '
                f'textLength="{columns * cell:.1f}" lengthAdjust="spacing" xml:space="preserve">{spans}</text>'
            )
    return "".join(out)


def draw_info(x, y, width, size, leading, indent, year, lines):
    out = [
        text(x, y, size + 2, ("baris", GREEN), ("@", MUTED), (LOGIN, BLUE), extra=' font-weight="700"'),
        rule(x, y + leading * 0.5, width),
    ]
    y += leading * 1.45

    def rows(items, y):
        for label, value in items:
            out.append(text(x, y, size, (label, ORANGE)))
            out.append(text(x + indent, y, size, (value, TEXT)))
            y += leading
        return y

    y = rows(ABOUT, y) + leading * 0.35
    out.append(text(x, y, size, (str(year), GREEN), extra=' font-weight="700"'))
    out.append(rule(x + size * 3.2, y - size * 0.33, width - size * 3.2))
    y = rows(lines, y + leading * 1.1)
    return "".join(out), y


def draw_year(x, y, width, height, size, days, year):
    """One bar per week, with the biggest week labelled."""
    first = date(year, 1, 1)
    offset = first.weekday()
    slots = (date(year, 12, 31) - first).days + offset
    totals = [0] * (slots // 7 + 1)
    for day, count in days.items():
        totals[((day - first).days + offset) // 7] += count

    step, peak = width / len(totals), max(max(totals), 1)
    out = []
    for i, total in enumerate(totals):
        share = (total / peak) ** 0.6
        bar = max(2, height * share)
        colour = BARS[min(4, int(share * 5))]
        out.append(
            f'<rect x="{x + i * step:.1f}" y="{y + height - bar:.1f}" width="{step - 2:.1f}" '
            f'height="{bar:.1f}" rx="1" fill="{colour}"/>'
        )

    top = totals.index(max(totals))
    if totals[top]:
        monday = first + timedelta(days=top * 7 - offset)
        christmas = monday <= date(year, 12, 24) <= monday + timedelta(days=6)
        label = "Christmas week" if christmas else f"week of {short(max(monday, first))}"
        late = top > len(totals) / 2
        at = x + top * step - 4 if late else x + (top + 1) * step + 4
        anchor = "end" if late else "start"
        out.append(text(round(at), y + size * 0.9, size, (label, MUTED), extra=f' text-anchor="{anchor}"'))

    base = y + height + size + 5
    out.append(text(x, base, size, ("Jan", MUTED)))
    out.append(text(x + width, base, size, ("Dec", MUTED), extra=' text-anchor="end"'))
    return "".join(out)


def draw_log(x, y, width, size, leading, commits):
    prompt = (("~/devplusbar", GREEN), (" $ ", MUTED))
    out = [rule(x, y, width)]
    y += leading * 1.35
    out.append(text(x, y, size, *prompt, ("git log --oneline | shuf -n 5", TEXT)))
    y += leading * 1.15
    for commit, message in commits:
        out.append(text(x, y, size, (commit, ORANGE), (" " + message, "#c9d1d9")))
        y += leading
    y += leading * 0.15
    out.append(text(x, y, size, *prompt))
    cursor = x + size * 0.602 * 15
    out.append(f'<rect class="cursor" x="{cursor:.1f}" y="{y - size * 0.85:.1f}" width="{size * 0.6:.1f}" height="{size * 1.1:.1f}" fill="{TEXT}"/>')
    return "".join(out), y + leading * 0.8


def save(path, width, height, body):
    path.write_text(f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" font-family="{FONT}">
<title>Terminal card for {LOGIN}</title>
<style>.cursor{{animation:blink 1.2s steps(1) infinite}}@keyframes blink{{50%{{opacity:0}}}}@media(prefers-reduced-motion:reduce){{.cursor{{animation:none}}}}</style>
<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="8" fill="{BACKGROUND}" stroke="{RULE}"/>
{body}
</svg>
""", encoding="utf-8")


def draw_cards(desktop, mobile, release, days, public_repos, commits, last_day):
    lines = year_lines(days, public_repos)
    name, version, source = release
    note = (f"// me, typeset in {name}, {version}", DIM)

    info, y = draw_info(478, 46, 428, 14.5, 23, 138, last_day.year, lines)
    log, bottom = draw_log(24, 474, 882, 13.5, 21, commits)
    save(desktop, 930, int(bottom), "\n".join([
        draw_portrait(source, 12, 22), text(24, 457, 11.5, note), info,
        draw_year(478, y + 2, 428, 70, 11, days, last_day.year), log,
    ]))

    info, y = draw_info(24, 500, 432, 16, 26, 148, last_day.year, lines)
    log, bottom = draw_log(24, y + 100, 432, 11.3, 21, commits)
    save(mobile, 480, int(bottom), "\n".join([
        draw_portrait(source, 20, 24), text(24, 461, 13, note), info,
        draw_year(24, y, 432, 64, 13, days, last_day.year), log,
    ]))


def archive_year(year, release, commits):
    """Keeps the final card of a finished year on its own page."""
    page = YEARS / f"{year}.md"
    if year < FIRST_YEAR or page.exists():
        return

    YEARS.mkdir(exist_ok=True)
    last_day = date(year, 12, 31)
    days, public_repos = load_stats(last_day)
    draw_cards(YEARS / f"{year}.svg", YEARS / f"{year}-mobile.svg", release, days, public_repos, commits, last_day)

    summary = escape(". ".join(f"{label}: {value}" for label, value in year_lines(days, public_repos)))
    page.write_text(f"""# {year}

<p>
<picture>
<source media="(max-width: 600px)" srcset="{year}-mobile.svg">
<img src="{year}.svg" width="100%" alt="The final terminal card of {year}. {summary}.">
</picture>
</p>

[Back to the current card](https://github.com/{LOGIN})
""", encoding="utf-8")


def link_years():
    years = sorted((page.stem for page in YEARS.glob("*.md")), reverse=True)
    if not years:
        return
    links = " · ".join(f"[{year}](years/{year}.md)" for year in years)
    readme = README.read_text(encoding="utf-8")
    readme, found = re.subn(
        r"<!-- years -->.*?<!-- /years -->",
        f"<!-- years -->\n\nEarlier: {links}\n\n<!-- /years -->",
        readme, flags=re.S,
    )
    if not found:
        raise SystemExit("README.md has lost its years markers")
    README.write_text(readme, encoding="utf-8")


def main():
    repo = sys.argv[1]
    # Full days only, so the run just after midnight on January 1 shows the finished year.
    last_day = datetime.now(ZoneInfo("America/New_York")).date() - timedelta(days=1)
    days, public_repos = load_stats(last_day)
    release, commits = release_file(repo), pick_commits(repo)
    draw_cards(ASSETS / "card.svg", ASSETS / "card-mobile.svg", release, days, public_repos, commits, last_day)

    archive_year(last_day.year - 1, release, commits)
    link_years()


if __name__ == "__main__":
    main()
