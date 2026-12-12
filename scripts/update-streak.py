#!/usr/bin/env python3
"""Render the streak cards from CIK's public GitHub contribution calendar."""

import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

USERNAME = "cikheo"
JOINED = date(2021, 10, 12)
ONE_DAY = timedelta(days=1)
OUT = Path(__file__).resolve().parents[1] / "assets" / "telemetry"
FONT = "Segoe UI, -apple-system, BlinkMacSystemFont, Ubuntu, Helvetica, Arial, sans-serif"

THEMES = {
    "dark": ("#30363D", "#E6EDF3", "#8B949E", "#FF4D2E", "#FFB347", "#FF6B35"),
    "light": ("#D0D7DE", "#24292F", "#57606A", "#D9381E", "#C81E1E", "#E84A27"),
}


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells = {}
        self.counts = {}
        self.active_tip = None
        self.tip_text = []

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "td" and {"data-date", "data-level", "id"}.issubset(attrs):
            self.cells[attrs["id"]] = (date.fromisoformat(attrs["data-date"]), int(attrs["data-level"]))
        if tag == "tool-tip" and attrs.get("for", "").startswith("contribution-day-component-"):
            self.active_tip = attrs["for"]
            self.tip_text = []

    def handle_data(self, data):
        if self.active_tip:
            self.tip_text.append(data)

    def handle_endtag(self, tag):
        if tag != "tool-tip" or not self.active_tip:
            return
        match = re.match(r"\s*(No|[\d,]+) contributions?\b", "".join(self.tip_text))
        if match:
            raw = match.group(1)
            self.counts[self.active_tip] = 0 if raw == "No" else int(raw.replace(",", ""))
        self.active_tip = None

    def day_counts(self):
        if not self.cells or self.cells.keys() - self.counts.keys():
            raise ValueError("GitHub returned an incomplete contribution calendar")
        return {day: (self.counts[key], level) for key, (day, level) in self.cells.items()}


def fetch_year(year):
    start = date(year, 1, 1)
    end = date(year, 12, 31)
    query = urlencode({"from": start, "to": end})
    request = Request(
        f"https://github.com/users/{USERNAME}/contributions?{query}",
        headers={"User-Agent": "cikheo-profile-telemetry", "Accept-Language": "en-US,en;q=0.9"},
    )
    with urlopen(request, timeout=25) as response:
        parser = Calendar()
        parser.feed(response.read().decode("utf-8"))
    return {day: record for day, record in parser.day_counts().items() if start <= day <= end}


def public_calendar(today):
    years = range(JOINED.year, today.year + 1)
    entries = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for calendar in pool.map(fetch_year, years):
            entries.update(calendar)
    expected = [JOINED + index * ONE_DAY for index in range((today - JOINED).days + 1)]
    if any(day not in entries for day in expected[:-1]):
        raise ValueError("GitHub returned an unexpected gap. The existing cards were kept.")
    return {day: entries.get(day, (0, 0)) for day in expected}


def streaks(contributions, today):
    spans = []
    for day, (count, _) in contributions.items():
        if count == 0:
            continue
        if spans and spans[-1][2] + ONE_DAY == day:
            length, first, _ = spans[-1]
            spans[-1] = (length + 1, first, day)
        else:
            spans.append((1, day, day))
    empty = (0, None, None)
    longest = max(spans, key=lambda span: span[0], default=empty)
    current = spans[-1] if spans and spans[-1][2] >= today - ONE_DAY else empty
    first = spans[0][1] if spans else None
    return sum(count for count, _ in contributions.values()), current, longest, first


def display_day(day, include_year=False):
    short = f"{day:%b} {day.day}"
    return f"{short}, {day.year}" if include_year else short


def display_span(span, year):
    _, start, end = span
    if start is None:
        return "—"
    if start == end:
        return display_day(start, start.year != year)
    show_start_year = start.year != end.year
    show_end_year = show_start_year or end.year != year
    return f"{display_day(start, show_start_year)} - {display_day(end, show_end_year)}"


def render(mode, totals, year):
    border, ink, muted, ring, highlight, flame = THEMES[mode]
    total, current, longest, first = totals
    data = (
        (82.5, f"{total:,}", "Total Contributions", f"{display_day(first, True)} - Present" if first else "—"),
        (412.5, str(longest[0]), "Longest Streak", display_span(longest, year)),
    )
    outer = "\n".join(
        f'''  <g transform="translate({x} 0)">
    <text y="76" fill="{ink}" font-weight="700" font-size="28">{value}</text>
    <text y="114" fill="{ink}" font-size="14">{name}</text>
    <text y="146" fill="{muted}" font-size="12">{dates}</text>
  </g>'''
        for x, value, name, dates in data
    )
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="495" height="195" viewBox="0 0 495 195" role="img">
<title>{USERNAME} GitHub streak stats</title>
<desc>{total} total contributions. {current[0]} days current streak. {longest[0]} days longest streak.</desc>
<g fill="none" stroke="{border}">
  <rect x=".5" y=".5" width="494" height="194" rx="6"/>
  <path d="M165 28v142m165 0V28"/>
</g>
<g font-family="{FONT}" text-anchor="middle">
{outer}
  <g transform="translate(247.5 0)">
    <path d="M13.3 34.4a39 39 0 1 1-26.6 0" fill="none" stroke="{ring}" stroke-width="4.5" stroke-linecap="round"/>
    <path d="M0 19c1 4 6 5.8 6 10.5a6 6 0 0 1-12 0c0-2.5 1.4-4.4 2.7-5.6-.2 2.2.6 3.3 1.7 3.5-1-2.3-.3-5.3 1.6-8.4z" fill="{flame}"/>
    <path d="M.2 27.1c1.7 1.7 2.4 3 2.4 4.2a2.6 2.6 0 0 1-5.2 0c0-1.4 1.6-2.3 2.8-4.2z" fill="{THEMES[mode][1]}" opacity=".55"/>
    <text y="81" fill="{ring}" font-weight="700" font-size="28">{current[0]}</text>
    <text y="143" fill="{highlight}" font-weight="700" font-size="14">Current Streak</text>
    <text y="168" fill="{muted}" font-size="12">{display_span(current, year)}</text>
  </g>
</g>
</svg>
'''


def snake_calendar(contributions, today):
    levels = ("NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE")
    first = today - timedelta(days=364)
    origin = first - timedelta(days=(first.weekday() + 1) % 7)
    weeks = {}
    for day, (count, level) in contributions.items():
        if day < first:
            continue
        week, weekday = divmod((day - origin).days, 7)
        weeks.setdefault(week, []).append({
            "date": day.isoformat(), "weekday": weekday,
            "contributionCount": count, "contributionLevel": levels[level],
        })
    return [{"contributionDays": days} for days in weeks.values()]


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--snake-data", type=Path, help="Export a calendar for an offline snake render.")
    args = options.parse_args()
    today = datetime.now(timezone.utc).date()
    contributions = public_calendar(today)
    stats = streaks(contributions, today)
    OUT.mkdir(parents=True, exist_ok=True)
    for mode in THEMES:
        (OUT / f"github-streak-{mode}.svg").write_text(render(mode, stats, today.year), encoding="utf-8")
    if args.snake_data:
        calendar = {"contributionCalendar": {"weeks": snake_calendar(contributions, today)}}
        args.snake_data.write_text(json.dumps({"data": {"user": {"contributionsCollection": calendar}}}), encoding="utf-8")
    print(f"{USERNAME}: {stats[0]} total contributions, {stats[1][0]} current streak, {stats[2][0]} longest streak")


if __name__ == "__main__":
    main()
