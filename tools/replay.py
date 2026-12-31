"""Build the offline replay and README figure from recorded target evidence."""

import argparse
from collections import defaultdict
from html import escape
from itertools import product
import json
import math
from pathlib import Path
import re
import sys

RECORDING = Path("evidence/demo.json")
HTML = Path("dist/RadarCore_Replay.html")
OVERVIEW = Path("evidence/overview.svg")
INK, MUTED, GRID = "#eff6ff", "#a5bad2", "#38506a"
MINT, GOLD, CORAL = "#72ffdc", "#ffaf45", "#ff9986"
# Equal 10 dB intervals on a fixed scale across the entire recording.
RAMP = ["0a1226", "112043", "203e70", "276da4", "28b5c7", "c5f7e1", "fff4b8"]


def require(condition, field):
    if not condition:
        raise ValueError(f"invalid or missing {field}")


def finite(n):
    return type(n) in (int, float) and math.isfinite(n)


def validate_frames(frames, targets, name):
    require(isinstance(frames, list) and len(frames) == 40, name + " frames (need 40)")
    previous = -1
    seen = set()
    for frame in frames:
        require(type(frame.get("id")) is int and frame["id"] not in seen, "frame id")
        seen.add(frame["id"])
        require(finite(frame.get("ms")) and frame["ms"] > previous, "frame ms")
        previous = frame["ms"]
        require(isinstance(frame.get("raw"), str) and frame["raw"].strip(), "frame raw")
        power = frame.get("power", [])
        require(len(power) == 64 and all(len(row) == 32 and
                all(finite(p) and p >= 0 for p in row) for row in power), "power")
        for key in ("truth", "peaks"):
            size = len(frame.get(key, []))
            require((size == targets if key == "truth" else key in frame and size <= 16)
                    and all(len(pos) == 2 and all(map(finite, pos)) for pos in frame[key]), key)
        tracks = frame.get("tracks")
        require(isinstance(tracks, list) and len(tracks) <= 4 and
                all(type(t.get('id')) is int and all(finite(t.get(k)) for k in ("r", "v"))
                    and type(t.get("miss")) is int and t["miss"] >= 0 for t in tracks)
                and len({t['id'] for t in tracks}) == len(tracks), "tracks")


def validate_comparison(pair, dr, dv):
    require(isinstance(pair, dict), "comparison")
    require(isinstance(pair.get("description"), str) and pair["description"].strip(), "description")
    for key in ("baseline_ram", "ram"):
        require(type(pair.get(key)) is int and pair[key] > 0, key)
    for side in ("before", "after"):
        validate_frames(pair.get(side), 1, side)
    for before, after in zip(pair["before"], pair["after"], strict=True):
        for key in ("id", "ms", "digest", "truth", "interference"):
            require(before.get(key) == after.get(key), f"comparison {key} alignment")
        for frame in (before, after):
            require(isinstance(frame.get("digest"), str) and
                    re.fullmatch(r"[0-9a-fA-F]{64}", frame["digest"]), "digest")
            if "interference" in frame:
                require(type(frame["interference"]) is bool, "interference")
            require(finite(frame.get("latency_us")) and frame["latency_us"] >= 0, "latency_us")
            require(type(frame.get("os")) is int and frame["os"] in (0, 1), "os")
            require(type(frame.get("mitigated")) is int and 0 <= frame["mitigated"] <= 4096,
                    "mitigated")
            matches = match(frame["truth"], frame["tracks"], dr, dv)
            require(type(frame.get("false_tracks")) is int and
                    frame["false_tracks"] == matches.count(None), "false_tracks")


def validate(data):
    for key in ("dr", "dv"):
        require(finite(data.get(key)) and data[key] > 0, key)
    validate_frames(data.get("frames"), 2, "scene")
    if "comparison" in data:
        validate_comparison(data["comparison"], data["dr"], data["dv"])
    for trial in ("truncated", "overload", "stall"):
        events = data.get("faults", {}).get(trial)
        require(isinstance(events, list) and events, "faults." + trial)
        previous = -1
        for event in events:
            require(finite(event.get("ms")) and event["ms"] >= previous, "faults ms")
            previous = event["ms"]
            for key in ("event", "raw"):
                require(isinstance(event.get(key), str) and event[key].strip(), "faults " + key)
            for key in ("rejected", "dropped", "cancelled", "watchdogs", "gen"):
                if key in event:
                    require(type(event[key]) is int and event[key] >= 0, "faults " + key)
            if "valid" in event:
                require(event["valid"] in (0, 1), "faults valid")


def match(truth, tracks, dr, dv):
    """Maximize one-to-one matches within one bin, then minimize squared bin error."""
    costs = []
    for track in tracks:
        row = {None: 0}
        for i, (r, v) in enumerate(truth):
            x, y = (track['r'] - r) / dr, (track['v'] - v) / dv
            if max(abs(x), abs(y)) <= 1 + 1e-12:
                row[i] = x*x + y*y
        costs.append(row)
    # At most four tracks and two targets. Enumerating includes incomplete matches.
    def score(indices):
        return indices.count(None), sum(row[i] for row, i in zip(costs, indices))

    valid = (a for a in product(*costs) if len(set(a) - {None}) == len(a) - a.count(None))
    return list(min(valid, key=score))


def format_si(value, places=2):
    s = format(value, f".{places}f")
    if s.startswith('-') and float(s) == 0:
        return s[1:]
    return s.replace('-', '−')


def colors():
    anchors = [bytes.fromhex(rgb) for rgb in RAMP]
    scale = []
    for low, high in zip(anchors, anchors[1:]):
        for step in range(10):
            scale.append(bytes(round(a + (b-a)*step/10) for a, b in zip(low, high)).hex())
    return scale + [RAMP[-1]]


def heatmap(frame, peak):
    """Group equal 1 dB levels as vector paths. Zero power uses the floor."""
    levels = defaultdict(list)
    for i, row in enumerate(frame["power"]):
        for j, p in enumerate(row):
            db = 10 * math.log10(p / peak) if p else -60
            levels[max(-60, round(db))].append(f'M{i},{31-j}h1v1h-1Z')
    palette = colors()
    content = ''.join(f'<path fill="#{palette[60+db]}" d="{"".join(cells)}"/>'
                      for db, cells in sorted(levels.items()))
    return f'<g transform="translate(66 14) scale(12)" shape-rendering="crispEdges">{content}</g>'


def label(x, y, text, size=15, color=MUTED, anchor="start", bold=False):
    weight = ' font-weight="bold"' if bold else ''
    return (f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
            f'text-anchor="{anchor}"{weight}>{text}</text>')


def line(x, y, x2, y2, color=GRID, style=""):
    return f'<path d="M{x},{y}L{x2},{y2}" stroke="{color}" {style}/>'


def axes(dr, dv, compact=False):
    parts = []
    size = 19 if compact else 15
    for i in range(0, 64, 16 if compact else 8):
        x = 72 + i * 12
        parts += [line(x, 14, x, 398, "#b1caee", 'opacity=".19"'),
                  label(x, 421, format_si(i*dr, 0), size, anchor="middle")]
    for j in range(-16, 16, 8 if compact else 4):
        y = 200 - j * 12
        opacity = ".56" if j == 0 else ".19"
        parts += [line(66, y, 834, y, "#b1caee", f'opacity="{opacity}"'),
                  label(59, y+5, format_si(j*dv, 1) if j else "0", size, anchor="end")]
    parts.append('<g transform="translate(13 206) rotate(-90)">' +
                 label(0, 0, 'Radial velocity (m/s)', size, anchor='middle') + '</g>')
    parts.append(label(450, 446, 'Range (m)', size, anchor='middle'))
    return ''.join(parts)


def markers(frame, dr, dv, classification=None):
    def group(key, points, symbol):
        def draw(r, v):
            return f'<g transform="translate({72 + 12*r/dr:.2f} {200 - 12*v/dv:.2f})">{symbol}</g>'
        return f'<g class="{key}">' + ''.join(draw(r, v) for r, v in points) + '</g>'

    truth = '<path d="M0,-10L10,0L0,10L-10,0Z" fill="none" stroke="white" stroke-width="2"/>'
    truth = truth.replace('stroke="white" stroke-width="2"', 'stroke="#13283e" stroke-width="4"') + truth
    peak = f'<circle r="4.5" fill="{GOLD}" stroke="#172241" stroke-width="1.5"/>'
    track = (f'<path d="M-18,-9v-9h9M9,-18h9v9M18,9v9h-9M-9,18h-9v-9" '
             f'fill="none" stroke="{MINT}" stroke-width="2.6"/>')
    track = track.replace(MINT, "#102544").replace("2.6", "5") + track
    parts = [group("truth", frame["truth"], truth), group("peaks", frame["peaks"], peak)]
    for i, t in enumerate(frame["tracks"]):
        if classification is not None:
            color = CORAL if classification[i] is None else MINT
            x = 23 if t["r"] / dr < 57 else -76
            y = -29 if t["v"] / dv < 13 else 3
            tag = (f'<rect x="{x}" y="{y}" width="53" height="28" rx="4" fill="#081626"/>'
                   + label(x + 26, y + 21, f'T{t["id"]}', 20, color, 'middle', True))
            parts.append(group("tracks", [(t["r"], t["v"])], track.replace(MINT, color) + tag))
            continue
        x = 26 if t["r"] / dr < 52 else -139
        y = -40 if t["v"] / dv < 11 else 24
        tag = (f'<rect x="{x}" y="{y}" width="118" height="50" rx="5" fill="#081626" opacity=".94"/>'
               + label(x+10, y+20, f'Track {t["id"]}', 15, MINT, bold=True)
               + label(x+10, y+39, f'{format_si(t["r"])} m', 16, INK))
        parts.append(group("tracks", [(t["r"], t["v"])], track + tag))
    return ''.join(parts)


def comparison_plots(data):
    """Keep the same dB reference on both sides, even during quiet frames."""
    pair, dr, dv = data["comparison"], data["dr"], data["dv"]
    peak = max(max(row) for f in pair["before"] + pair["after"] for row in f["power"])
    plots = {"peak": peak, "totals": {}}
    for key in ("before", "after"):
        charts = []
        for frame in pair[key]:
            hits = match(frame["truth"], frame["tracks"], dr, dv)
            r0, v0 = frame["truth"][0]
            detected = any(max(abs((r - r0)/dr), abs((v - v0)/dv)) <= 1 + 1e-12
                           for r, v in frame["peaks"])
            charts.append(dict(map=heatmap(frame, peak), markers=markers(frame, dr, dv, hits),
                               matches=hits, detected=detected))
        plots[key] = charts
        plots["totals"][key] = dict(
            detected=sum(chart["detected"] for chart in charts),
            tracked=sum(0 in chart["matches"] for chart in charts),
            false_tracks=sum(f["false_tracks"] for f in pair[key]),
            max_us=max(f["latency_us"] for f in pair[key]))
    return plots


def trajectory(frames):
    """Full recording with breaks at missing track confirmations."""
    start, end = frames[0]["ms"], frames[-1]["ms"]
    parts = []
    for m in (10, 20, 30, 40):
        y = 210 - m * 5
        parts.extend([line(38, y, 430, y), label(29, y+5, m, 14, anchor="end")])
    for ms in (0, 500, 1000, 1500, end-start):
        x = round(38 + ms / (end-start) * 392, 2)
        parts.append(label(x, 210, format_si(ms/1000, 2), 14, anchor="middle"))
    parts += [label(225, 234, "Elapsed time (s)", 14, anchor="middle")]
    for key in ("tracks", "truth"):
        paths = defaultdict(list)
        previous = {}
        for n, frame in enumerate(frames):
            positions = ([(t["id"], t["r"]) for t in frame[key]] if key == "tracks"
                         else [(i, p[0]) for i, p in enumerate(frame[key])])
            for index, r in positions:
                x = 38 + (frame["ms"] - start) / (end - start) * 392
                cmd = 'L' if previous.get(index) == n-1 else 'M'
                paths[index].append(f'{cmd}{x:.2f},{210-r*5:.2f}')
                previous[index] = n
        stroke = (f'stroke="{MINT}" stroke-width="4"' if key == "tracks" else
                  'stroke="white" stroke-width="1.6" stroke-dasharray="5 5"')
        parts.append(f'<g class="{key}" fill="none" {stroke}>')
        parts += [f'<path d="{"".join(path)}"/>' for path in paths.values()]
        parts.append('</g>')
    return ''.join(parts)


def overview(data, peak, index=39):
    frame = data["frames"][index]
    frames = data["frames"]
    elapsed = frame["ms"] - frames[0]["ms"]
    x = 953 + 392 * elapsed / (frames[-1]["ms"] - frames[0]["ms"])
    dr, dv = data["dr"], data["dv"]
    chart = heatmap(frame, peak) + axes(dr, dv) + markers(frame, dr, dv)
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1400 718" '
             'width="1400" height="718" font-family="Helvetica Neue,Helvetica,Arial,sans-serif">',
             '<title>RadarCore • Recorded two-target scene</title>',
             '<desc>Range–Doppler frame and range history from a simulated Cortex-M4.</desc>',
             '<rect width="1400" height="718" fill="#0b1626"/>',
             label(35, 55, "RadarCore", 33, INK, bold=True),
             label(224, 53, "FMCW radar  /  Cortex-M4  /  FreeRTOS", 19),
             label(1360, 53, f'Recorded in QEMU   •   {frame["ms"]} ms', 18, MINT, "end"),
             line(35, 80, 1365, 80),
             label(35, 126, "Range–Doppler power", 24, INK, bold=True),
             label(510, 126, "◇  Truth", 19, INK),
             label(627, 126, "●  Peak", 19, GOLD),
             label(741, 126, "[ ]  Track", 19, MINT),
             '<g transform="translate(30 144)">' + chart + '</g>',
             label(941, 126, "Range history (m)", 24, INK, bold=True),
             f'<g transform="translate(915 154)">{trajectory(data["frames"])}</g>',
             line(x, 164, x, 335, MUTED, 'stroke-dasharray="3 4"'),
             line(940, 420, 1365, 420),
             label(940, 456, 'Confirmed tracks', 21, INK, bold=True),
             label(1210, 456, 'Range', 17, MUTED, 'end'),
             label(1362, 456, 'Velocity', 17, MUTED, 'end')]
    if not frame['tracks']:
        parts.append(label(940, 500, 'No confirmed tracks yet', 19))
    for i, t in enumerate(frame['tracks']):
        parts.append(f'<circle cx="{x}" cy="{364-t["r"]*5}" r="5" stroke="#102544" fill="{MINT}"/>')
        y = 498 + i*38
        parts.extend([label(940, y, f'Track {t["id"]}', 20, MINT),
                      label(1210, y, format_si(t['r']) + ' m', 20, INK, 'end'),
                      label(1362, y, format_si(t['v']) + ' m/s', 20, INK, 'end')])
    parts.extend([label(95, 628, '≤ −60', 15, MUTED)])
    for i, color in enumerate(colors()):
        parts.append(f'<rect x="{143+i*6}" y="616" width="6" height="13" fill="#{color}"/>')
    parts += [label(519, 628, '0 dB relative to scene maximum', 15),
              line(35, 652, 1365, 652),
              label(35, 692, 'Synthetic I/Q input   /   Q15 FFTs   /   CA-CFAR   /   Kalman tracking', 17),
              label(1360, 692, 'Negative velocity means approaching', 17, MUTED, 'end'), '</svg>']
    return '\n'.join(parts) + '\n'


def event_name(event):
    name = event["event"]
    if name == "Completed" and "valid" in event:
        name += " · valid" if event["valid"] else " · held"
    return escape(name)


def fault_slide(trial, events, index):
    """Compose a frame around a selected firmware event from a separate trial."""
    title = {"overload": "Overload", "truncated": "Truncated input", "stall": "Blocked worker"}
    selected = events[index]
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1400" height="718" '
             'viewBox="0 0 1400 718" font-family="Helvetica Neue,Helvetica,Arial,sans-serif">',
             '<rect width="1400" height="718" fill="#0b1626"/>',
             label(35, 55, "RadarCore", 33, INK, bold=True),
             label(240, 53, "Fault replay   /   " + title[trial], 20),
             label(1360, 53, f'Recorded in QEMU   •   {selected["ms"]} ms', 18, MINT, 'end'),
             line(35, 80, 1365, 80),
             label(45, 142, "Event timeline", 24, INK, bold=True),
             label(675, 142, "Selected event", 24, INK, bold=True)]
    start = max(0, min(index - 4, len(events) - 9))
    for i in range(start, min(len(events), start + 9)):
        event = events[i]
        y = 205 + (i - start)*51
        selected_color = GOLD if i == index else MUTED
        if i > start:
            parts.append(line(180, y-59, 180, y-8))
        parts.extend([label(150, y, f'{event["ms"]} ms', 21, selected_color, 'end'),
                      f'<circle cx="180" cy="{y-8}" r="6" fill="{selected_color}"/>',
                      label(205, y, event_name(event), 21, selected_color)])
    if "gen" in selected:
        parts.append(label(1360, 214, f'Generation {selected["gen"]}', 19, MINT, 'end'))
    for i, (key, name) in enumerate([("rejected", "Rejected"), ("dropped", "Dropped"),
                                     ("cancelled", "Cancelled"), ("watchdogs", "Watchdogs")]):
        if key in selected:
            parts.append(label(675+i*175, 273, f'{name} {selected[key]}', 19, INK))
    parts.extend([label(675, 219, event_name(selected), 36, GOLD, bold=True),
                  label(675, 338, 'Raw UART record', 20),
                  '<g font-family="Menlo,Courier,monospace">'])
    raw = selected["raw"].replace("\n", "  ")
    for i in range(0, min(len(raw), 540), 60):
        chunk = raw[i:i+60]
        if i == 480 and len(raw) > 540:
            chunk += '…'
        parts.append(label(675, 376 + i//60*30, escape(chunk), 18, INK))
    parts += ['</g>', line(35, 652, 1365, 652),
              label(35, 692, 'Independent trial   /   Virtual timestamps   /   See the replay for full logs', 17),
              '</svg>']
    return '\n'.join(parts)


def comparison_slide(data, plots, index):
    pair = data["comparison"]
    frame = pair["before"][index]
    phase = "Identical synthetic I/Q"
    if "interference" in frame:
        phase += "   /   " + ("Interference on" if frame["interference"] else "Interference off")
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="1400" height="718" '
             'viewBox="0 0 1400 718" font-family="Helvetica Neue,Helvetica,Arial,sans-serif">',
             '<title>RadarCore • Interference comparison</title>',
             '<rect width="1400" height="718" fill="#0b1626"/>',
             label(35, 55, "RadarCore", 33, INK, bold=True),
             label(233, 53, phase, 20, GOLD if frame.get("interference") else MUTED),
             label(1360, 53, f'QEMU recording   •   Frame {index + 1}/40   •   {frame["ms"]} ms',
                   18, MINT, 'end'),
             line(35, 80, 1365, 80), line(700, 102, 700, 582),
             label(40, 628, "◇  Truth", 18, INK), label(150, 628, "●  Peak", 18, GOLD),
             label(258, 628, "[ ]  Matched", 18, MINT), label(400, 628, "[ ]  False track", 18, CORAL),
             label(737, 628, "≤ −60", 17), label(1360, 628, "0 dB relative to both runs", 17, MUTED, 'end')]
    for i, color in enumerate(colors()):
        parts.append(f'<rect x="{796+i*6}" y="616" width="6" height="13" fill="#{color}"/>')
    for key, name, left in [("before", "Baseline", 35), ("after", "Mitigation", 725)]:
        chart, point = plots[key][index], pair[key][index]
        false_count = point["false_tracks"]
        false_label = f'{false_count} false track' + ('' if false_count == 1 else 's')
        detected = "Target detected" if chart["detected"] else "Target missed"
        detector = "OS-CFAR" if point["os"] else "CA-CFAR"
        latency = point["latency_us"] / 1000
        totals = plots["totals"][key]
        parts += [label(left, 129, name, 27, INK, bold=True),
                  label(left + 350, 128, detected, 19, MINT if chart["detected"] else CORAL, 'end'),
                  label(left + 636, 128, false_label, 23, CORAL if false_count else MINT, 'end', True),
                  f'<g transform="translate({left-9},148) scale(.77)">' + chart["map"] +
                  axes(data["dr"], data["dv"], compact=True) + chart["markers"] + '</g>',
                  label(left, 534, f'{detector}    /    {point["mitigated"]} samples treated', 18),
                  label(left+636, 534, f'{latency:.3f} ms virtual', 18, INK, 'end'),
                  label(left, 577, f'Full run     {totals["detected"]}/40 target detections     •     '
                        f'{totals["false_tracks"]} false track reports', 20, INK)]
    parts += [line(35, 652, 1365, 652),
              label(35, 692, 'One target   /   ±1 bin per axis   /   Diagnostic timing in virtual time', 17),
              label(1360, 692, f'Both modes use {pair["ram"]:,} bytes of static RAM', 17, MUTED, 'end'),
              '</svg>']
    return '\n'.join(parts)


def clip_frames(directory, data, peak):
    directory.mkdir(parents=True, exist_ok=True)
    count = 0
    if "comparison" in data:
        plots = comparison_plots(data)
        for i in range(40):
            (directory / f'{i:02}.svg').write_text(comparison_slide(data, plots, i), encoding="utf-8")
        count = 40
    for i in range(40):
        (directory / f'{count+i:02}.svg').write_text(overview(data, peak, i), encoding="utf-8")
    count += 40
    keys = [('truncated', 'reject'), ('overload', 'drop'), ('stall', 'watchdog'),
            ('stall', 'stale'), ('stall', 'recover')]
    for trial, key in keys:
        events = data["faults"][trial]
        index = next((i for i, e in enumerate(events) if key in e['event'].lower()), None)
        if index is None:
            if key == 'stale':
                continue
            index = len(events)-1
        slide = fault_slide(trial, events, index)
        (directory / f'{count:02}.svg').write_text(slide, encoding='utf-8')
        count += 1


def safe_json(data):
    return json.dumps(data, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--clip-frames', type=Path, help='render only video stills into this directory')
    args = parser.parse_args()
    data = json.loads(RECORDING.read_text(encoding="utf-8"))
    validate(data)
    dr, dv, frames = data['dr'], data['dv'], data['frames']
    peak = max(max(row) for frame in frames for row in frame['power'])
    if args.clip_frames:
        clip_frames(args.clip_frames, data, peak)
        return
    template = Path(__file__).with_name('replay_template.html').read_text(encoding='utf-8')
    values = {
        "AXES": axes(dr, dv), "TRAJECTORY": trajectory(frames),
        "COMPACT_AXES": axes(dr, dv, compact=True),
        "COMPARISON_PLOTS": safe_json(comparison_plots(data) if "comparison" in data else None),
        "SCALE": ','.join('#' + color for color in RAMP),
        "PLOTS": safe_json([{"map": heatmap(f, peak), "markers": markers(f, dr, dv),
                             "matches": match(f['truth'], f['tracks'], dr, dv)} for f in frames]),
        "RECORDING": safe_json(data)
    }
    for key, value in values.items():
        template = template.replace('@@' + key + '@@', value)
    image = overview(data, peak)
    HTML.parent.mkdir(exist_ok=True)
    HTML.write_text(template, encoding="utf-8")
    OVERVIEW.write_text(image, encoding="utf-8")
    print(f"Recorded offline replay: {HTML}\nREADME figure: {OVERVIEW}")


if __name__ == '__main__':
    try:
        main()
    except (ValueError, TypeError, AttributeError, OSError) as exc:
        sys.exit(f"Replay build failed: {exc}")
