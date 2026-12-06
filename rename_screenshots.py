#!/usr/bin/env python3
"""
rename_screenshots.py - rename Elite Dangerous screenshots after the star system
you were in when they were taken, using the game's journal files.

Default is a dry run: it only shows what it would do. Add --apply to rename.

    python rename_screenshots.py "D:\\Pictures\\Elite"
    python rename_screenshots.py "D:\\Pictures\\Elite" --apply
    python rename_screenshots.py "D:\\Pictures\\Elite" --pattern "{system}({body})_{datetime}" --apply
    python rename_screenshots.py --undo "D:\\Pictures\\Elite\\rename_log.csv"

How the time of a picture is determined (first match wins):
    1. EXIF DateTimeOriginal (JPEG, needs Pillow; offset honoured if present)
    2. the older of the file's creation and modification time

How the system is determined:
    1. a journal "Screenshot" event within --tolerance seconds of that time
       (gives system and body)
    2. otherwise the last location event (Location, FSDJump, CarrierJump, ...)
       before that time, as long as the time lies inside a journal session
"""
import argparse
import bisect
import csv
import glob
import json
import os
import re
import sys
from datetime import datetime, timezone

IMAGE_EXT = (".bmp", ".jpg", ".jpeg", ".png")
LOCATION_EVENTS = ("Location", "FSDJump", "CarrierJump")
BODY_EVENTS = ("ApproachBody", "Touchdown", "SupercruiseExit")
SESSION_SLACK = 5 * 60  # seconds a picture may lie after the last journal line of a session
LOG_NAME = "rename_log.csv"


def default_journal_dir():
    return os.path.join(
        os.path.expanduser("~"), "Saved Games", "Frontier Developments", "Elite Dangerous"
    )


def parse_ts(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()


def read_journals(journal_dir):
    """Return (location timeline, screenshot events, sessions) from all journal files."""
    timeline = []  # (t, system, body)
    shots = []  # (t, system, body)
    sessions = []  # (start, end)
    files = sorted(glob.glob(os.path.join(journal_dir, "Journal.*.log")))
    if not files:
        sys.exit("No journal files found in {}".format(journal_dir))
    for path in files:
        first = last = None
        system = body = None
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    e = json.loads(line)
                    t = parse_ts(e["timestamp"])
                except (ValueError, KeyError):
                    continue
                first = t if first is None else first
                last = t
                ev = e.get("event")
                if ev in LOCATION_EVENTS:
                    system = e.get("StarSystem", system)
                    body = e.get("Body") if e.get("BodyType") not in (None, "Star") else None
                    timeline.append((t, system, body))
                elif ev in BODY_EVENTS and e.get("Body") and system:
                    body = e.get("Body")
                    timeline.append((t, system, body))
                elif ev == "LeaveBody" and system:
                    body = None
                    timeline.append((t, system, body))
                elif ev == "Screenshot":
                    shots.append((t, e.get("System") or system, e.get("Body") or body))
        if first is not None:
            sessions.append((first, last + SESSION_SLACK))
    # sort by time only: entries with equal timestamps may hold None, which is not comparable
    timeline.sort(key=lambda e: e[0])
    shots.sort(key=lambda e: e[0])
    sessions.sort()
    return timeline, shots, sessions


def picture_time(path):
    """Capture time as UTC epoch seconds."""
    try:
        from PIL import Image

        with Image.open(path) as im:
            exif = im.getexif().get_ifd(0x8769)
            stamp, offset = exif.get(0x9003), exif.get(0x9011)
        if stamp:
            if offset:
                return datetime.strptime(stamp + offset.replace(":", ""), "%Y:%m:%d %H:%M:%S%z").timestamp()
            return datetime.strptime(stamp, "%Y:%m:%d %H:%M:%S").timestamp()  # local time
    except Exception:
        pass
    st = os.stat(path)
    created = getattr(st, "st_birthtime", st.st_ctime if os.name == "nt" else st.st_mtime)
    return min(created, st.st_mtime)


def lookup(t, timeline, shots, sessions, tolerance):
    """Return (system, body, source) or None."""
    if shots:
        i = bisect.bisect_left([s[0] for s in shots], t)
        near = [shots[j] for j in (i - 1, i) if 0 <= j < len(shots)]
        near = [s for s in near if abs(s[0] - t) <= tolerance]
        if near:
            best = min(near, key=lambda s: abs(s[0] - t))
            if best[1]:
                return best[1], best[2], "screenshot event"
    i = bisect.bisect_right(sessions, (t, float("inf"))) - 1
    if i < 0 or not (sessions[i][0] <= t <= sessions[i][1]):
        return None
    j = bisect.bisect_right([e[0] for e in timeline], t) - 1
    if j < 0:
        return None
    return timeline[j][1], timeline[j][2], "journal timeline"


def safe(text):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", text).strip(" .")


def target_name(pattern, path, t, system, body):
    local = datetime.fromtimestamp(t)
    name = pattern.format(
        system=system,
        body=(body or "").replace(system, "").strip() or "Unknown",
        date=local.strftime("%Y-%m-%d"),
        time=local.strftime("%H-%M-%S"),
        datetime=local.strftime("%Y-%m-%d_%H-%M-%S"),
        orig=os.path.splitext(os.path.basename(path))[0],
    )
    return safe(name) + os.path.splitext(path)[1].lower()


def unique(directory, name, taken):
    base, ext = os.path.splitext(name)
    candidate, n = name, 2
    while candidate.lower() in taken or os.path.exists(os.path.join(directory, candidate)):
        candidate = "{}_{}{}".format(base, n, ext)
        n += 1
    taken.add(candidate.lower())
    return candidate


def undo(log_path):
    directory = os.path.dirname(os.path.abspath(log_path))
    with open(log_path, newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))[1:]
    for old, new in reversed(rows):
        src, dst = os.path.join(directory, new), os.path.join(directory, old)
        if os.path.exists(src) and not os.path.exists(dst):
            os.rename(src, dst)
            print("{}  ->  {}".format(new, old))
        else:
            print("skipped {} (missing or target exists)".format(new))
    os.replace(log_path, log_path + ".undone")


def main():
    ap = argparse.ArgumentParser(description="Rename Elite Dangerous screenshots after the system they were taken in.")
    ap.add_argument("directory", nargs="?", help="screenshot directory")
    ap.add_argument("--journal", default=default_journal_dir(), help="journal directory (default: %(default)s)")
    ap.add_argument("--pattern", default="{system}_{datetime}",
                    help="new name without extension; fields: {system} {body} {date} {time} {datetime} {orig} (default: %(default)s)")
    ap.add_argument("--tolerance", type=int, default=10, help="seconds for matching a Screenshot event (default: %(default)s)")
    ap.add_argument("-r", "--recursive", action="store_true", help="include subdirectories")
    ap.add_argument("--apply", action="store_true", help="really rename (default: dry run)")
    ap.add_argument("--undo", metavar="LOG", help="revert the renames recorded in a rename_log.csv")
    args = ap.parse_args()

    if args.undo:
        return undo(args.undo)
    if not args.directory:
        ap.error("directory is required")

    timeline, shots, sessions = read_journals(args.journal)
    print("Journal: {} location entries, {} screenshot events, {} sessions\n".format(
        len(timeline), len(shots), len(sessions)))

    walker = os.walk(args.directory) if args.recursive else [(args.directory, [], os.listdir(args.directory))]
    plan, unmatched = [], []
    for directory, _, files in walker:
        taken = set()
        for fname in sorted(files):
            path = os.path.join(directory, fname)
            if not fname.lower().endswith(IMAGE_EXT) or not os.path.isfile(path):
                continue
            t = picture_time(path)
            hit = lookup(t, timeline, shots, sessions, args.tolerance)
            if not hit:
                unmatched.append(path)
                continue
            system, body, source = hit
            new = target_name(args.pattern, path, t, system, body)
            if new.lower() == fname.lower():
                continue
            new = unique(directory, new, taken)
            plan.append((directory, fname, new, source))

    for directory, old, new, source in plan:
        print("{}  ->  {}   [{}]".format(old, new, source))
    for path in unmatched:
        print("no match (outside journal sessions): {}".format(os.path.basename(path)))
    print("\n{} to rename, {} without match".format(len(plan), len(unmatched)))

    if not args.apply:
        print("Dry run - nothing renamed. Add --apply to rename.")
        return

    logs = {}
    for directory, old, new, _ in plan:
        os.rename(os.path.join(directory, old), os.path.join(directory, new))
        logs.setdefault(directory, []).append((old, new))
    for directory, rows in logs.items():
        log_path = os.path.join(directory, LOG_NAME)
        exists = os.path.exists(log_path)
        with open(log_path, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if not exists:
                w.writerow(["old", "new"])
            w.writerows(rows)
        print("Undo log: {}".format(log_path))


if __name__ == "__main__":
    main()
