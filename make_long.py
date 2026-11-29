#!/usr/bin/env python3
"""Cricvana Classics: one long-form (16:9) full-highlights video of an old Team India match per day.
usage: make_long.py            -> picks the next unused classic from BCCI API, renders out/long_<slug>.mp4
Design: 4s branded intro card (year + matchup + stage, whoosh), the full highlights with a corner
'CRICVANA CLASSICS' bug and a 6s lower-third, 4s outro card (impact). Original commentary kept (long-form)."""
import json, re, sys, subprocess
from pathlib import Path
import make_reels as m
ROOT = m.ROOT; OUT = m.OUT; SRC = m.SRC; FONT = m.FONT
STATE = ROOT / "long_state.json"
NAVY, ORANGE, GOLD = "0x0b1d3a", "0xff7a00", "0xffd400"
SEASONS = ["2003", "2007", "2011", "2012", "2013", "2014", "2015", "2016", "2017", "2018", "2019"]
W, H, IN, OUTRO = 1920, 1080, 4, 4

def st(): return json.loads(STATE.read_text()) if STATE.exists() else {"done": [], "videos": []}
def save(s): STATE.write_text(json.dumps(s, indent=1, ensure_ascii=False))
def dur(p): return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p], capture_output=True, text=True).stdout.strip())
def t(s): return m.esc(re.sub(r"[^\u0000-\u24ff]", "", s).strip())

def fmt(title):
    tl = title.lower()
    return "WC" if "world cup" in tl or "champions trophy" in tl else "T20I" if "t20" in tl else "TEST" if "test" in tl else "ODI"

def pick():
    """Oldest seasons first, but rotate formats (World Cup / ODI series / T20I series / Test) so
    consecutive days don't repeat the same kind of match (user 2026-11-28: series ke T20, ODI bhi)."""
    s = st(); last = s["videos"][-1]["format"] if s["videos"] and "format" in s["videos"][-1] else None
    fallback = None
    for yr in SEASONS:
        try: vids, _ = m.listing(f"tags=men,season:{yr}")
        except Exception: continue
        for v in vids:
            if v["slug"] in s["done"] or not v.get("playbackUrl"): continue
            if any(k in v["title"].lower() for k in m.SKIP): continue
            if fmt(v["title"]) != last: return yr, v
            fallback = fallback or (yr, v)
    return fallback or (None, None)

def render(src, out, year, matchup, stage, outro=("FOLLOW CRICVANA", "Daily Team India highlights and classics")):
    D = dur(src); T = IN + D + OUTRO
    card = lambda big, small, d: (f"color=c={NAVY}:s={W}x{H}:d={d},"
        f"drawbox=x=0:y=700:w={W}:h=8:color={ORANGE}:t=fill,"
        f"drawtext=fontfile={FONT}:text='{t(big)}':fontcolor={GOLD}:fontsize=150:x=(w-tw)/2-max(0\\,(0.4-t))*4000:y=330,"
        f"drawtext=fontfile={FONT}:text='{t(small)}':fontcolor=white:fontsize=60:x=(w-tw)/2:y=540:alpha='min(1\\,t/0.6)',"
        f"drawtext=fontfile={FONT}:text='CRICVANA CLASSICS':fontcolor={ORANGE}:fontsize=44:x=(w-tw)/2:y=760,fps=30,format=yuv420p")
    vf = (card(year, matchup, IN) + "[a];"
          f"[0:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color={NAVY},setsar=1,fps=30,format=yuv420p,"
          f"drawbox=x=40:y=36:w=430:h=64:color={NAVY}@0.85:t=fill,drawbox=x=40:y=96:w=430:h=4:color={ORANGE}:t=fill,"
          f"drawtext=fontfile={FONT}:text='CRICVANA CLASSICS':fontcolor=white:fontsize=34:x=62:y=52,"
          f"drawbox=x=0:y=880:w=1200:h=120:color={NAVY}@0.9:t=fill:enable='between(t,1,7)',"
          f"drawbox=x=0:y=880:w=12:h=120:color={ORANGE}:t=fill:enable='between(t,1,7)',"
          f"drawtext=fontfile={FONT}:text='{t(matchup + '  |  ' + year)}':fontcolor={GOLD}:fontsize=46:x=40:y=898:enable='between(t,1,7)',"
          f"drawtext=fontfile={FONT}:text='{t(stage)}':fontcolor=white:fontsize=32:x=40:y=956:enable='between(t,1,7)'[b];"
          + card(outro[0], outro[1], OUTRO) + "[c];[a][b][c]concat=n=3:v=1:a=0[v]")
    af = (f"anullsrc=r=48000:cl=stereo,atrim=duration={IN}[s1];[1:a]aresample=48000,apad=whole_dur={IN}[w];[s1][w]amix=inputs=2:normalize=0,atrim=duration={IN}[ia];"
          f"[0:a]aresample=48000,aformat=channel_layouts=stereo,afade=t=in:d=0.5,afade=t=out:st={D-1}:d=1[ma];"
          f"anullsrc=r=48000:cl=stereo,atrim=duration={OUTRO}[s2];[2:a]aresample=48000,aformat=channel_layouts=stereo,apad=whole_dur={OUTRO}[im];[s2][im]amix=inputs=2:normalize=0,atrim=duration={OUTRO}[oa];"
          f"[ia][ma][oa]concat=n=3:v=0:a=1,alimiter=limit=0.95[ao]")
    m.run(["ffmpeg", "-y", "-v", "error", "-i", src, "-i", str(ROOT / "sfx/whoosh.wav"), "-i", str(ROOT / "sfx/impact.wav"),
           "-filter_complex", vf + ";" + af, "-map", "[v]", "-map", "[ao]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out], t=3000)
    return T

def fetch():
    """Step 1: download the next classic; prints FETCHED <src> <duration> | title (agent then finds the innings break from frames)."""
    yr, v = pick()
    if not v: print("NO_MORE_CLASSICS"); return None
    src = str(SRC / f"long_{v['slug'][:50]}.mp4")
    if not Path(src).exists(): m.run(["ffmpeg", "-y", "-v", "error", "-i", v["playbackUrl"], "-c", "copy", src], t=3000)
    s = st(); s["pending"] = {"slug": v["slug"], "title": v["title"], "year": yr, "src": src}; save(s)
    print("FETCHED", src, round(dur(src)), "|", v["title"]); return s["pending"]

def finish(split=None):
    """Step 2: render. split=<seconds at innings break> -> two parts (user 2026-11-28: ek ek inning ka part, Part 2 turant mile)."""
    s = st(); p = s.get("pending") or fetch()
    if not p: return
    stage, matchup = m.titles(p["title"]); yr, src, slug = p["year"], p["src"], p["slug"][:50]
    M, S = matchup.upper(), stage.upper(); outs = []
    if split:
        a, b = str(SRC / f"p1_{slug}.mp4"), str(SRC / f"p2_{slug}.mp4")
        m.run(["ffmpeg", "-y", "-v", "error", "-i", src, "-t", str(split), "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-c:a", "aac", a], t=3000)
        m.run(["ffmpeg", "-y", "-v", "error", "-ss", str(split), "-i", src, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-c:a", "aac", b], t=3000)
        o1, o2 = f"/tmp/long_{slug}_part1.mp4", f"/tmp/long_{slug}_part2.mp4"
        render(a, o1, yr, M, S + "  |  PART 1: 1ST INNINGS", ("PART 2 IS LIVE", "2nd innings highlights: Cricvana page pe dekhiye"))
        render(b, o2, yr, M, S + "  |  PART 2: 2ND INNINGS")
        outs = [(o1, 1), (o2, 2)]
    else:
        o = str(OUT / f"long_{slug}.mp4"); render(src, o, yr, M, S); outs = [(o, 0)]
    s["done"].append(p["slug"]); s.pop("pending", None)
    for o, part in outs:
        s["videos"].append({"file": o, "title": p["title"], "year": yr, "src": src, "part": part, "duration": round(dur(o)), "format": fmt(p["title"]), "posted": False})
    save(s)
    for o, part in outs: print("LONG", o, round(dur(o)), "| part", part, "|", p["title"])

if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--fetch"]: fetch()
    elif a[:1] == ["--split"]: finish(float(a[1]))
    else: finish()
