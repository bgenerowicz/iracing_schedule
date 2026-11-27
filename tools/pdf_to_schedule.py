"""Convert iRacing's season schedule PDF into data/schedule.json.

Usage (from the project root):
    python tools/pdf_to_schedule.py data/source/2026s4.pdf --season "2026 Season 4"

Needs `pdftotext` (Poppler; ships with Git for Windows) on PATH. No Python packages.

How the PDF is read:
  * The page is a table: week label | track cell | settings | length. pdftotext's
    layout keeps the left edge of each column but not which line a cell lands on:
    long track names and page breaks make labels and track cells drift apart, and the
    settings column of one series can share lines with the next series' header.
  * So only the left part of each line is used. The table of contents lists every
    series name verbatim; a line that starts with one of those names starts that
    series. Category ("SPORTS CAR") and licence group ("C Class Series (SPORTS CAR)")
    headings set the series' category and licence.
  * Lines between the series name and its licence line ("Class C 4.0 --> ...") are
    the car list (comma-separated, wrapped mid-name).
  * Week labels "Week N (YYYY-MM-DD)" are collected in order. Track-column text is
    collected in order too; each track cell ends with its in-sim date line
    "(YYYY-MM-DD HH:MM 1x)". The Nth label is paired with the Nth cell.
  * Rounds are placed in season weeks by date, so year-long series that number their
    rounds differently still land in the right column.

Free (base) content is not marked in the PDF. It is inferred: every car and track used
by a ranked Rookie (R class) series is treated as free. data/overrides.json can correct
that, and also holds short display names for tracks.
"""

import argparse
import collections
import datetime as dt
import json
import os
import re
import subprocess
import sys
import unicodedata

CATEGORY_IDS = collections.OrderedDict([
    ('OVAL', 'oval'),
    ('SPORTS CAR', 'sports'),
    ('FORMULA CAR', 'formula'),
    ('DIRT OVAL', 'dirt-oval'),
    ('DIRT ROAD', 'dirt-road'),
    ('UNRANKED', 'unranked'),
])

TOC_LINE = re.compile(r'^\s*(?P<text>.+?)\s*(?:\.\s?){3,}\s*\d+\s*$')
CLASS_HEADING = re.compile(r'^([RDCBA]) Class Series \((.+)\)$')
LICENCE_LINE = re.compile(r'^(Rookie|Class [DCBA]|Pro)\b.*-->')
WEEK_LINE = re.compile(r'^Week (\d+) \((\d{4}-\d{2}-\d{2})\)')
WEATHER = re.compile(r'-?\d+°F/-?\d+°C|Rain possible|Constant weather|All dry events|Rain chance')
SETTINGS_START = re.compile(
    r'\s(?:Cautions disabled|Qual scrutiny|Local (?:enforced|advisory)|Rolling start|Standing start'
    r'|Detached qual|qual,|cautions,)')
SIM_DATE = re.compile(r'^\(\d{4}-\d{2}-\d{2}[^)]*\)$')
PAGE_NO = re.compile(r'^\s*\d+\s*$')
WEEKLY_CARS = 'See race week for cars'
SEASON_WORDS = re.compile(r'\s*-?\s*\b20\d\d\b(?:\s+Season(?:\s+\d)?)?\s*', re.I)
FIXED_WORD = re.compile(r'\s*-?\s*\bFixed\b\s*', re.I)


def slug(text):
    text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode()
    text = re.sub(r'[^a-zA-Z0-9]+', '-', text.lower()).strip('-')
    return text


def pdf_to_lines(pdf_path):
    out = subprocess.run(
        ['pdftotext', '-layout', '-enc', 'UTF-8', pdf_path, '-'],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
    ).stdout.decode('utf-8')
    return [ln.replace('\x0c', '').rstrip() for ln in out.split('\n')]


def read_toc(lines):
    """Return (series names in order, index of the first body line)."""
    names = []
    last_toc = 0
    for i, ln in enumerate(lines):
        m = TOC_LINE.match(ln)
        if not m:
            continue
        last_toc = i
        text = m.group('text').strip()
        if text in CATEGORY_IDS or CLASS_HEADING.match(text):
            continue
        names.append(text)
    return names, last_toc + 1


def clean_series_name(raw):
    name = SEASON_WORDS.sub(' ', raw)
    name = FIXED_WORD.sub(' ', name)
    name = re.sub(r'\s+-\s*$', '', name)
    name = re.sub(r'^\s*-\s*', '', name)
    return re.sub(r'\s{2,}', ' ', name).strip(' -')


def split_cars(text):
    return [c.strip() for c in re.split(r',\s*', text) if c.strip()]


def split_track(full):
    """'Charlotte Motor Speedway - Oval' -> ('Charlotte Motor Speedway', 'Oval')."""
    full = re.sub(r'\s+-$', '', full.strip())
    parts = full.split(' - ', 1)
    base = parts[0].strip()
    config = parts[1].strip() if len(parts) > 1 else ''
    return base, config


SHORT_DROP = {'speedway', 'superspeedway', 'raceway', 'international', 'circuit', 'motor', 'motorsports',
              'park', 'racing', 'course', 'motorsenter', 'sports', 'car'}


def short_track_name(name):
    """'Charlotte Motor Speedway' -> 'Charlotte'. Only trailing generic words are dropped."""
    words = name.split()
    while len(words) > 1 and words[-1].lower() in SHORT_DROP:
        words.pop()
    short = ' '.join(words)
    return short if short != name else None


TRACK_COL_MIN = 12   # track-column text starts around column 19-22
TRACK_COL_MAX = 50   # the settings column starts around column 60+
SEGMENT = re.compile(r'\S+(?: \S+)*')


def first_segment(line):
    """Text at column 0 up to the first run of 2+ spaces ('' if the line is indented)."""
    m = SEGMENT.match(line)
    return m.group(0) if m else ''


def track_column_text(line):
    """Segments of a body line that sit in the track column (label stripped first)."""
    wm = WEEK_LINE.match(line)
    start = wm.end() if wm else 0
    out = []
    for m in SEGMENT.finditer(line, start):
        if m.start() >= TRACK_COL_MAX:
            continue
        text = m.group(0)
        # Column-0 text is header material, except a date line pushed left by a long track name.
        if m.start() < TRACK_COL_MIN and not SIM_DATE.match(text):
            continue
        # A long track or car name can run into the settings text with a single space.
        for pattern in (WEATHER, SETTINGS_START):
            hit = pattern.search(text)
            if hit:
                text = text[:hit.start()].strip()
        # Page numbers (1-3 digits) can land anywhere; a 4-digit year ("2009") wrapped from a name is kept.
        if text and not re.match(r'^\d{1,3}$', text):
            out.append(text)
    return out


def cells_from_text(parts, weekly_cars):
    """Group track-column text into cells, each closed by an in-sim date line."""
    cells, pending = [], []
    for part in parts:
        if SIM_DATE.match(part):
            cells.append(pending)
            pending = []
        else:
            pending.append(part)
    rounds = []
    for cell in cells:
        if weekly_cars and len(cell) >= 2:
            # Weekly-car series print the track on one line and the week's car(s) under it.
            rounds.append((cell[0], ' '.join(cell[1:])))
        else:
            rounds.append((' '.join(cell), None))
    return rounds, pending


def parse(lines):
    toc_names, body_start = read_toc(lines)
    toc_set = set(toc_names)
    problems = []
    series = []
    category = licence = None
    cur = None
    i = body_start
    n = len(lines)

    def close(s):
        if s is None:
            return
        cells, leftover = cells_from_text(s.pop('track_text'), s['weekly_cars'])
        labels = s.pop('labels')
        if len(cells) != len(labels):
            problems.append('{}: {} week labels but {} track cells'.format(s['raw_name'], len(labels), len(cells)))
        if leftover:
            problems.append('{}: track text without a date line: {}'.format(s['raw_name'], ' / '.join(leftover)))
        for (week_no, date), (track, car) in zip(labels, cells):
            if not track:
                problems.append('{}: empty track in week {}'.format(s['raw_name'], week_no))
                continue
            s['rounds'].append((week_no, date, re.sub(r'\s{2,}', ' ', track), car))

    while i < n:
        ln = lines[i]
        head = first_segment(ln)

        if head in CATEGORY_IDS:
            category = CATEGORY_IDS[head]
            i += 1
            continue
        cm = CLASS_HEADING.match(head)
        if cm:
            licence = cm.group(1)
            i += 1
            continue

        if head in toc_set:
            # Series header: name, optional blank, car lines, licence line.
            close(cur)
            j = i + 1
            car_lines = []
            while j < n and not LICENCE_LINE.match(first_segment(lines[j])):
                seg = first_segment(lines[j])
                if WEEK_LINE.match(lines[j]) or seg in toc_set:
                    break
                if seg:
                    car_lines.append(seg)
                j += 1
            if j >= n or not LICENCE_LINE.match(first_segment(lines[j])):
                problems.append('no licence line after series: ' + head)
                j -= 1
            cars_text = ' '.join(car_lines)
            weekly = cars_text.startswith(WEEKLY_CARS)
            cur = {
                'raw_name': head,
                'category': category,
                'license': licence,
                'fixed': bool(re.search(r'\bFixed\b', head)),
                'cars': [] if weekly else split_cars(cars_text),
                'weekly_cars': weekly,
                'rounds': [],
                'labels': [],
                'track_text': [],
            }
            series.append(cur)
            i = j + 1
            continue

        if cur is not None:
            wm = WEEK_LINE.match(ln)
            if wm:
                cur['labels'].append((int(wm.group(1)), wm.group(2)))
            cur['track_text'].extend(track_column_text(ln))
        i += 1

    close(cur)
    found = {s['raw_name'] for s in series}
    for name in toc_names:
        if name not in found:
            problems.append('in contents but not found in body: ' + name)
    return series, problems


def build(series, season_name, overrides):
    week1_dates = collections.Counter(r[1] for s in series for r in s['rounds'] if r[0] == 1)
    start = dt.datetime.strptime(week1_dates.most_common(1)[0][0], '%Y-%m-%d')
    weeks = 12

    tracks = {}
    cars = {}
    out_series = []
    used_ids = set()
    rookie_tracks, rookie_cars = set(), set()
    skipped = []

    def car_id(name):
        cid = slug(name)
        cars.setdefault(cid, {'name': name})
        return cid

    for s in series:
        name = clean_series_name(s['raw_name'])
        sid = slug(name) + ('-fixed' if s['fixed'] else '')
        base_sid, n = sid, 2
        while sid in used_ids:
            sid = '{}-{}'.format(base_sid, n)
            n += 1
        used_ids.add(sid)

        week_slots = [None] * weeks
        series_cars = [car_id(c) for c in s['cars']]
        for week_no, date, track_full, car in s['rounds']:
            idx = (dt.datetime.strptime(date, '%Y-%m-%d') - start).days // 7
            if not 0 <= idx < weeks:
                continue  # year-long series: rounds outside this season
            if week_slots[idx] is not None:
                skipped.append('{} has two rounds in week {}; kept the first'.format(name, idx + 1))
                continue
            base, config = split_track(track_full)
            tid = slug(base)
            tracks.setdefault(tid, {'name': base})
            entry = collections.OrderedDict([('track', tid), ('config', config)])
            if car:
                week_car_ids = [car_id(c) for c in split_cars(car)]
                entry['cars'] = week_car_ids
                for c in week_car_ids:
                    if c not in series_cars:
                        series_cars.append(c)
            week_slots[idx] = entry

        if all(w is None for w in week_slots):
            skipped.append('{}: no rounds in this season, left out'.format(name))
            continue

        if s['license'] == 'R' and s['category'] != 'unranked':
            rookie_cars.update(series_cars)
            rookie_tracks.update(w['track'] for w in week_slots if w)

        out_series.append(collections.OrderedDict([
            ('id', sid),
            ('name', name),
            ('category', s['category']),
            ('license', s['license']),
            ('fixed', s['fixed']),
            ('cars', series_cars),
            ('weeks', week_slots),
        ]))

    free_tracks = (rookie_tracks | set(overrides.get('free_tracks', []))) - set(overrides.get('not_free_tracks', []))
    free_cars = (rookie_cars | set(overrides.get('free_cars', []))) - set(overrides.get('not_free_cars', []))
    shorts = overrides.get('track_short', {})

    def finish(items, free, short=None):
        result = collections.OrderedDict()
        for key in sorted(items, key=lambda k: items[k]['name'].lower()):
            item = collections.OrderedDict([('name', items[key]['name'])])
            if short is not None:
                s = short.get(key) or short_track_name(items[key]['name'])
                if s:
                    item['short'] = s
            if key in free:
                item['free'] = True
            result[key] = item
        return result

    data = collections.OrderedDict([
        ('season', collections.OrderedDict([
            ('name', season_name),
            ('start', start.strftime('%Y-%m-%dT00:00:00Z')),
            ('weeks', weeks),
            ('source', 'iRacing season schedule PDF'),
            ('generated', dt.datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ')),
        ])),
        ('tracks', finish(tracks, free_tracks, shorts)),
        ('cars', finish(cars, free_cars)),
        ('series', out_series),
    ])
    return data, skipped


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('pdf')
    ap.add_argument('--season', required=True, help='Display name, e.g. "2026 Season 4"')
    ap.add_argument('--out', default=os.path.join('data', 'schedule.json'))
    ap.add_argument('--overrides', default=os.path.join('data', 'overrides.json'))
    args = ap.parse_args()

    overrides = {}
    if os.path.exists(args.overrides):
        with open(args.overrides, encoding='utf-8') as f:
            overrides = json.load(f)

    series, problems = parse(pdf_to_lines(args.pdf))
    data, skipped = build(series, args.season, overrides)

    with open(args.out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write('\n')

    counts = collections.Counter(s['category'] for s in data['series'])
    print('Wrote {}: {} series, {} tracks, {} cars'.format(
        args.out, len(data['series']), len(data['tracks']), len(data['cars'])))
    print('  by category: ' + ', '.join('{} {}'.format(k, v) for k, v in counts.items()))
    print('  season start: {}'.format(data['season']['start']))
    for msg in skipped:
        print('  note: ' + msg)
    print('problems: {}'.format(len(problems)))
    for p in problems:
        print('  ' + p)
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
