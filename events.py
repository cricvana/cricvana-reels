#!/usr/bin/env python3
"""Read the TV scorebug (OCR) through a highlights video and find REAL events:
SIX / FOUR (with the batter whose score jumped) and WICKETS. Nothing is guessed:
an event exists only when two clean scorebug readings prove it.
usage: python events.py video.mp4"""
import re, subprocess, sys, json, os, tempfile
from concurrent.futures import ThreadPoolExecutor

TEAMS = "IND|AUS|SA|ENG|NZ|PAK|SL|BAN|WI|AFG|ZIM|IRE|NED|SCO|UAE|NEP|OMA|USA|HK|NAM"
RX_TEAM = re.compile(rf"\b({TEAMS})\b")
RX_SC = re.compile(r"(?<![\d.:])(\d{1,3})\s?-\s?(\d{1,2})(?![\d.:])")
RX_OVERS = re.compile(r"\b(\d{1,2})\.([0-5])\s*(?:ov|0v|OV)")
RX_BAT = re.compile(r"\b([A-Z]{3,14})\s+\(?(\d{1,3})(?![-\d])")
RX_BOWL = re.compile(r"\b([A-Z]{3,14})\s+(\d{1,2})-(\d{1,3})\b")
NOT_NAMES = set(TEAMS.split("|")) | {"LAST", "AVG", "SPEED", "KPH", "RUN", "RATE", "TOSS", "SOUTH", "AFRICA", "INDIA", "TARGET", "NEED", "REQ", "CRR", "RRR",
             "OVER", "OVERS", "BALLS", "INNS", "PARTNERSHIP", "WON", "CHOSE", "BOWL", "BAT", "THE", "FROM", "THIS", "PROJECTED", "SCORE", "AUSTRALIA", "ENGLAND",
             "ZEALAND", "PAKISTAN", "LANKA", "WEST", "INDIES", "EXTRAS", "TEST", "ODI", "DAY", "SESSION", "LEAD", "TRAIL", "FOURS", "SIXES", "DOTS"}

def duration(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p], capture_output=True, text=True).stdout.strip())

def ocr_white(path, t, tmp):
    """Second pass that keeps only bright white text: reads player names + their figures."""
    png = os.path.join(tmp, f"w{t:07.1f}.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", path, "-frames:v", "1", "-vf",
                    "crop=iw:ih*0.13:0:ih*0.85,scale=iw*2:-1,format=gray,lutyuv=y='if(gt(val\\,165)\\,0\\,255)'", png], capture_output=True)
    if not os.path.exists(png): return {}, {}
    x = subprocess.run(["tesseract", png, "-", "--psm", "11"], capture_output=True, text=True).stdout.replace("\n", " "); os.unlink(png)
    bats = {n: int(r) for n, r in RX_BAT.findall(x) if n not in NOT_NAMES and int(r) < 250}
    bowl = {n: int(w) for n, w, r in RX_BOWL.findall(x) if n not in NOT_NAMES and int(w) <= 10}
    return bats, bowl

def enrich(path, ev):
    """Name the batter (runs jumped by exactly 4/6) or the bowler (wickets +1). Only when OCR proves it."""
    with tempfile.TemporaryDirectory() as tmp:
        for e in ev:
            before = [ocr_white(path, t, tmp) for t in (e["t0"] - 8, e["t0"] - 6, e["t0"] - 4, e["t0"] - 2, e["t0"])]
            after = [ocr_white(path, t, tmp) for t in (e["t1"], e["t1"] + 2, e["t1"] + 4, e["t1"] + 6, e["t1"] + 8)]
            if e["kind"] in ("SIX", "FOUR"):
                dr = 6 if e["kind"] == "SIX" else 4
                for bb, _ in before:
                    for ab, _ in after:
                        for n, r in ab.items():
                            if n in bb and r - bb[n] == dr: e["batter"] = n
            else:
                for _, bw in before:
                    for _, aw in after:
                        for n, w in aw.items():
                            if n in bw and w - bw[n] == 1: e["bowler"] = n
    return ev

def ocr_at(path, t, tmp):
    png = os.path.join(tmp, f"f{t:07.1f}.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", path, "-frames:v", "1", "-vf",
                    "crop=iw:ih*0.13:0:ih*0.85,scale=iw*2:-1,format=gray", png], capture_output=True)
    if not os.path.exists(png): return t, ""
    r = subprocess.run(["tesseract", png, "-", "--psm", "11"], capture_output=True, text=True)
    os.unlink(png)
    return t, r.stdout.replace("\n", " ")

def parse(txt):
    tm = RX_TEAM.search(txt); o = RX_OVERS.search(txt)
    if not tm or "AT THIS STAGE" in txt: return None
    sc = [x for x in RX_SC.finditer(txt) if int(x.group(2)) <= 10]
    if not sc: return None
    s = sc[0]
    d = {"team": tm.group(1), "runs": int(s.group(1)), "wkts": int(s.group(2)), "overs": None, "bats": {}}
    if o: d["overs"] = int(o.group(1)) + int(o.group(2)) / 10
    if d["wkts"] > 10: return None
    for name, n in RX_BAT.findall(txt):
        if name not in NOT_NAMES and int(n) < 250: d["bats"].setdefault(name, int(n))
    return d

def timeline(path, step=2.0, workers=8):
    total = duration(path); ts = [round(x * step, 1) for x in range(int(8 / step), int((total - 3) / step))]
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(workers) as ex:
        res = list(ex.map(lambda t: ocr_at(path, t, tmp), ts))
    out = []
    for t, txt in res:
        d = parse(txt)
        if d: d["t"] = t; out.append(d)
    return out, total

def stable(tl):
    """Keep readings confirmed by a neighbour (same team/runs/wkts within 12s) to kill OCR noise."""
    keep = []
    for i, d in enumerate(tl):
        nb = [e for e in tl[max(0, i - 4):i + 5] if e is not d and abs(e["t"] - d["t"]) <= 12]
        if any(e["team"] == d["team"] and e["runs"] == d["runs"] and e["wkts"] == d["wkts"] for e in nb): keep.append(d)
    return keep

def events(tl):
    """Changes between consecutive stable readings of the same innings."""
    ev = []; tl = stable(tl)
    for a, b in zip(tl, tl[1:]):
        if a["team"] != b["team"] or b["t"] - a["t"] > 60: continue
        dr, dw = b["runs"] - a["runs"], b["wkts"] - a["wkts"]
        if dr < 0 or dw < 0 or dw > 1: continue
        if a["overs"] is not None and b["overs"] is not None and not (0 <= b["overs"] - a["overs"] <= 0.6): continue
        kind = None
        if dw == 1: kind = "WICKET"
        elif dr == 6: kind = "SIX"
        elif dr == 4: kind = "FOUR"
        if not kind: continue
        bat = None
        if kind in ("SIX", "FOUR"):
            for n, x in b["bats"].items():
                if n in a["bats"] and x - a["bats"][n] == dr: bat = n
        out_bat = None
        if kind == "WICKET":
            gone = [n for n in a["bats"] if n not in b["bats"]]
            out_bat = gone[0] if len(gone) == 1 and b["bats"] else None
        ev.append({"kind": kind, "team": a["team"], "t0": a["t"], "t1": b["t"], "batter": bat, "out": out_bat,
                   "score_after": f"{b['team']} {b['runs']}-{b['wkts']}", "overs_after": b["overs"]})
    return ev

def india_events(ev):
    """Moments Indian fans celebrate: India's sixes/fours, and wickets India takes."""
    return [e for e in ev if (e["team"] == "IND" and e["kind"] in ("SIX", "FOUR")) or (e["team"] != "IND" and e["kind"] == "WICKET")]

if __name__ == "__main__":
    tl, total = timeline(sys.argv[1])
    print(len(tl), "readings /", total)
    for e in enrich(sys.argv[1], india_events(events(tl))): print(json.dumps(e))
