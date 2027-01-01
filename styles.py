#!/usr/bin/env python3
"""Cricvana pro shorts: cut a moment (or a player montage) into core.mp4, then render 3 looks:
  classic  - the original bordered Cricvana template (no LIKE/FOLLOW)
  full     - full-screen 9:16, punch-in zoom on the moment, boxed hook, progress bar
  trend    - today's experimental style (rotates: meme / split / cinematic / neon / blurfill)
No fixed duration: the cut follows the moment."""
import os, re, subprocess, random
from pathlib import Path
HERE = Path(__file__).parent; FD = HERE / "fonts"
def font(n):
    p = FD / n
    if not p.exists():
        try:
            FD.mkdir(exist_ok=True); src = {"Anton-Regular.ttf": "ofl/anton/Anton-Regular.ttf", "BebasNeue-Regular.ttf": "ofl/bebasneue/BebasNeue-Regular.ttf",
                   "Poppins-Black.ttf": "ofl/poppins/Poppins-Black.ttf", "Poppins-ExtraBold.ttf": "ofl/poppins/Poppins-ExtraBold.ttf"}[n]
            subprocess.run(["curl", "-sL", "-o", str(p), f"https://github.com/google/fonts/raw/main/{src}"], timeout=60)
        except Exception: pass
    return str(p) if p.exists() and p.stat().st_size > 10000 else "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
ANTON, BEBAS, PBLACK, PXB = (font(x) for x in ["Anton-Regular.ttf", "BebasNeue-Regular.ttf", "Poppins-Black.ttf", "Poppins-ExtraBold.ttf"])
W, H = 1080, 1920
PALETTES = [("0x0b1d3a", "0xff7a00", "0xffb066"), ("0x0a0a0a", "0xffc400", "0xffe08a"), ("0x062a5c", "0xff9933", "0x7fd17f"), ("0x1a0b2e", "0x00d4ff", "0x9be7ff")]
TRENDS = ["meme", "split", "cinematic", "neon", "blurfill", "vhs", "ticker", "polaroid", "duotone", "reflect", "filmstrip"]

def run(c, t=1800):
    r = subprocess.run(c, capture_output=True, text=True, timeout=t)
    if r.returncode: raise RuntimeError(r.stderr[-2500:])
    return r
def dur(p): return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p]).stdout.strip())
def esc(t):
    t = re.sub(r"[^\u0000-\u24ff]", "", str(t)).strip()
    return t.replace("\\", "\\\\").replace("'", "\u2019").replace(":", "\\:").replace("%", "\\%").replace(",", "\\,")
def wrap(t, w, k=3):
    out, cur = [], ""
    for word in str(t).split():
        if len(cur) + len(word) + 1 > w and cur: out.append(cur); cur = word
        else: cur = (cur + " " + word).strip()
    out.append(cur); return [x for x in out if x][:k]
def txt(t, f, size, y, color="white", box=None, border=0, anim=True, x="(w-tw)/2", extra=""):
    if not esc(t): return "null"
    a = f"drawtext=fontfile={f}:text='{esc(t)}':fontsize={size}:fontcolor={color}:x={x}"
    a += f":y='{y}+(36*max(0\\,1-t/0.35))'" if anim else f":y={y}"
    if anim: a += ":alpha='min(1\\,t/0.3)'"
    if box: a += f":box=1:boxcolor={box}:boxborderw=22"
    if border: a += f":borderw={border}:bordercolor=black"
    else: a += ":shadowcolor=black@0.55:shadowx=3:shadowy=3"
    return a + extra
def lines(t, f, size, y0, w, gap=12, **kw):
    ls = wrap(t.upper(), w); return [txt(l, f, size, y0 + i * (size + gap), **kw) for i, l in enumerate(ls)], y0 + len(ls) * (size + gap)
def pbar(d, color, y=0, h=10): return f"drawbox=x=0:y={y}:w='iw*t/{d:.2f}':h={h}:color={color}:t=fill"
def wm(color="white@0.85", y=H - 120, f=None): return txt("@cricvana", f or PXB, 40, y, color=color, anim=False)

# ---------- cutting ----------
def loud(path):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-vn", "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True, timeout=1500)
    return [(float(a), float(b)) for a, b in re.findall(r"t:\s*([\d.]+).*?M:\s*(-?[\d.]+)", r.stderr)]
def window(L, t1, pre=8.0, post=7.0, maxpost=14.0):
    """Shot happens just before the scorebug changes (t1). Centre on the crowd roar near it, then
    let the clip run while the roar lasts (flexible length)."""
    near = [p for p in L if t1 - 9 <= p[0] <= t1 + 3]
    pk = max(near, key=lambda p: p[1])[0] if near else t1 - 2
    base = sorted(x[1] for x in L)[len(L) // 2] if L else -30
    end = pk + post
    for t, mval in L:
        if pk + post < t <= pk + maxpost:
            if mval > base + 4: end = t
            else: break
    return max(0, pk - pre), end
def cut(src, segs, out):
    """segs = [(start,end)...] -> one 1920x1080 clip with quick flashes between segments."""
    parts = []
    for i, (a, b) in enumerate(segs):
        p = f"{out}.seg{i}.mp4"
        d = b - a
        run(["ffmpeg", "-y", "-v", "error", "-ss", f"{a:.2f}", "-t", f"{d:.2f}", "-i", src, "-vf",
             f"scale=1920:1080,setsar=1,fps=30,fade=t=in:d=0.2:color=white,fade=t=out:st={d-0.2:.2f}:d=0.2", "-af", f"afade=t=in:d=0.15,afade=t=out:st={d-0.25:.2f}:d=0.25",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-c:a", "aac", "-ar", "48000", "-ac", "2", p])
        parts.append(p)
    lst = f"{out}.txt"; Path(lst).write_text("".join(f"file '{os.path.abspath(p)}'\n" for p in parts))
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out])
    for p in parts: os.unlink(p)
    os.unlink(lst); return out

# ---------- intro title (motion graphic, gone after ~1.5s) ----------
INTRO = None   # (title, small line) set by pro_shorts before rendering
def intro_fx():
    if not INTRO or not esc(INTRO[0]): return ""
    big, small = INTRO
    slide = "(w-tw)/2-(1-min(1\\,t/0.18))*w+max(0\\,(t-1.25)/0.25)*w"
    a = (f"drawtext=fontfile={ANTON}:text='{esc(big.upper())}':fontsize=104:fontcolor=black:box=1:boxcolor=0xffd400:boxborderw=26"
         f":x='{slide}':y=(h/2)-150:enable='lt(t\\,1.5)'")
    b = (f"drawtext=fontfile={PXB}:text='{esc(small.upper())}':fontsize=44:fontcolor=white:box=1:boxcolor=black@0.75:boxborderw=18"
         f":x='(w-tw)/2+(1-min(1\\,max(0\\,t-0.08)/0.18))*w-max(0\\,(t-1.2)/0.25)*w':y=(h/2)+10:enable='lt(t\\,1.5)'")
    flash = "drawbox=x=0:y=0:w=iw:h=ih:color=white@0.35:t=fill:enable='lt(t\\,0.08)'"
    return ",".join([flash, a, b])

# ---------- looks ----------
def enc(core, out, fc, d):
    fx = intro_fx()
    if fx and fc.endswith("[o]"): fc = fc[:-3] + "," + fx + "[o]"
    run(["ffmpeg", "-y", "-v", "error", "-i", core, "-filter_complex", fc + f";[0:a]volume=0.9,afade=t=out:st={max(0, d-0.5):.2f}:d=0.5[a]",
         "-map", "[o]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out])
    return out

def classic(core, out, hook, sub, cap, pal=None):
    BG, ACC, SUB = pal or random.choice(PALETTES); d = dur(core)
    h1, y = lines(hook, PBLACK, 66, 330, 22, color="0xffd400")
    s1, _ = lines(sub, PXB, 32, y + 14, 50, color=SUB, anim=False)
    c1, _ = lines(cap, PXB, 46, 1440, 32, anim=False)
    fc = (f"color=c={BG}:s={W}x{H}:d={d:.2f}[bg];[0:v]scale=1010:-2,setsar=1[v];[bg][v]overlay=(W-w)/2:(H-h)/2[b];"
          f"[b]drawbox=x=0:y=560:w={W}:h=6:color={ACC}:t=fill,drawbox=x=0:y=1354:w={W}:h=6:color={ACC}:t=fill," + ",".join(h1 + s1 + c1 + [wm(ACC, 1760, PXB)]) + "[o]")
    return enc(core, out, fc, d)

def full(core, out, hook, sub, punch=None, pal=None):
    BG, ACC, SUB = pal or random.choice(PALETTES); d = dur(core); pt = punch if punch else d * 0.45
    words = hook.upper().split() or [""]; a, b = " ".join(words[:max(1, len(words) // 2)]), " ".join(words[max(1, len(words) // 2):])
    z = f"(1+0.10*between(t\\,{pt-0.2:.2f}\\,{pt+1.6:.2f}))"
    f = [txt(a, ANTON, 92, 250, border=6), txt(b or " ", ANTON, 92, 362, color="black", box="0xffd400")] if b else [txt(a, ANTON, 96, 300, border=6)]
    f += [txt(sub.upper(), PXB, 34, 500, color="white", box="black@0.55", anim=False), pbar(d, ACC), wm("white@0.8", H - 150)]
    fc = (f"[0:v]scale=w='trunc(3982*{z}/2)*2':h='trunc(2240*{z}/2)*2':eval=frame,crop={W}:{H}:(iw-{W})/2:20*{z},setsar=1,"
          f"eq=contrast=1.06:saturation=1.15," + ",".join(f) + "[o]")
    return enc(core, out, fc, d)

def trend(core, out, hook, sub, cap, style, pal=None):
    BG, ACC, SUB = pal or random.choice(PALETTES); d = dur(core); HK = hook.upper()
    if style == "meme":      # white caption bars, black heavy text (classic viral meme format)
        h1, _ = lines(HK, PBLACK, 74, 300, 20, color="black", anim=False)
        c1, _ = lines(cap, PXB, 44, 1390, 34, color="black", anim=False)
        fc = (f"color=c=white:s={W}x{H}:d={d:.2f}[bg];[0:v]scale={W}:-2,setsar=1[v];[bg][v]overlay=0:(H-h)/2,"
              + ",".join(h1 + c1 + [txt(sub.upper(), PXB, 30, 1290, color="0x555555", anim=False), wm("0x222222", H - 140)]) + "[o]")
    elif style == "split":   # wide shot on top, zoomed action below
        h1, _ = lines(HK, ANTON, 84, 110, 20, border=5)
        fc = (f"[0:v]split[a][b];[a]scale={W}:608,setsar=1[top];[b]crop=ih*0.9:ih*0.9,scale={W}:{W},setsar=1[bot];"
              f"color=c={BG}:s={W}x{H}:d={d:.2f}[bg];[bg][top]overlay=0:330[t1];[t1][bot]overlay=0:{330+608+16},"
              f"drawbox=x=0:y={330+608}:w={W}:h=16:color={ACC}:t=fill," + ",".join(h1 + [txt(sub.upper(), PXB, 30, 280 if len(wrap(HK, 20)) < 2 else 300, color=SUB, anim=False), pbar(d, ACC, y=H - 10), wm()]) + "[o]")
    elif style == "cinematic":  # black, wide letterbox, graded, film vignette, spaced Bebas type
        h1, _ = lines(HK, BEBAS, 120, 470, 16, color="white")
        fc = (f"color=c=black:s={W}x{H}:d={d:.2f}[bg];[0:v]scale={W}:-2,eq=contrast=1.12:saturation=0.9:gamma=0.95,vignette=PI/4,setsar=1[v];[bg][v]overlay=0:(H-h)/2,"
              + ",".join(h1 + [txt(sub.upper(), BEBAS, 44, 1330, color="0xd4af37", anim=False), txt(cap, PXB, 38, 1420, color="white@0.9", anim=False), wm("0xd4af37", H - 160, BEBAS)]) + "[o]")
    elif style == "neon":    # dark, glowing neon frame around the clip
        h1, _ = lines(HK, PBLACK, 72, 330, 22, color="white", extra=f":shadowcolor={ACC}:shadowx=0:shadowy=0:borderw=3:bordercolor={ACC}")
        fc = (f"color=c=0x05060f:s={W}x{H}:d={d:.2f}[bg];[0:v]scale=1000:-2,setsar=1[v];[bg][v]overlay=(W-w)/2:(H-h)/2,"
              f"drawbox=x=30:y=(ih-562)/2-10:w=1020:h=582:color={ACC}@0.35:t=18,drawbox=x=36:y=(ih-562)/2-4:w=1008:h=570:color={ACC}:t=4,"
              + ",".join(h1 + [txt(sub.upper(), PXB, 32, 1340, color=SUB, anim=False), txt(cap, PXB, 44, 1420, anim=False), wm(ACC, H - 170)]) + "[o]")
    elif style == "vhs":     # retro VHS/glitch: RGB split flicker, grain, REC tag, tinted hook
        h1, _ = lines(HK, ANTON, 88, 260, 20, color="white", border=5)
        fc = (f"color=c=0x080808:s={W}x{H}:d={d:.2f}[bg];[0:v]scale={W}:-2,setsar=1,"
              f"rgbashift=rh=-7:bh=7:enable='lt(mod(t\\,2.5)\\,0.25)',noise=alls=14:allf=t,eq=saturation=1.25:contrast=1.08[g];"
              f"[bg][g]overlay=0:(H-h)/2,"
              + ",".join(h1 + [txt("REC", PXB, 40, 150, color="0xff2020", anim=False), txt(sub.upper(), PXB, 32, 1330, color=SUB, anim=False), txt(cap, PXB, 44, 1420, anim=False), wm("white@0.8", H - 170)]) + "[o]")
    elif style == "ticker":  # TV broadcast: LIVE badge, lower-third hook, scrolling news ticker
        h1, _ = lines(HK, ANTON, 78, 1300, 22, color="white", anim=False, box="0xc8102e@0.92")
        tk = txt("   " + sub.upper() + "   \u2022   " + cap.upper() + "   \u2022   FOLLOW @CRICVANA   \u2022   ", PXB, 34, 1790, color="black", anim=False, x="w-mod(t*230\\,w+tw)")
        fc = (f"color=c=0x0a1428:s={W}x{H}:d={d:.2f}[bg];[0:v]scale={W}:-2,setsar=1,eq=contrast=1.08:saturation=1.12[v];[bg][v]overlay=0:(H-h)/2,"
              f"drawbox=x=0:y=1770:w={W}:h=84:color=0xffd400:t=fill,"
              + ",".join([txt("LIVE REPLAY", PXB, 38, 190, color="white", box="0xc8102e", anim=False, x="60")] + h1 + [tk, pbar(d, "0xc8102e", y=1854), wm("white@0.85", 120)]) + "[o]")
    elif style == "polaroid":  # cream table, tilted white instant-print with clip + caption in the thick bottom border
        fc = (f"color=c=0xe9dcc3:s={W}x{H}:d={d:.2f}[bg];[0:v]scale=900:-2,setsar=1,eq=saturation=1.1:gamma=1.03,"
              f"pad=iw+60:ih+60+230:30:30:color=white,format=rgba,rotate=-3*PI/180:ow=rotw(-3*PI/180):oh=roth(-3*PI/180):c=none[p];"
              f"[bg][p]overlay=(W-w)/2:(H-h)/2-40:shortest=1,"
              + ",".join([txt(HK, ANTON, 70, 190, color="0x222222", anim=False)] + [txt(cap, PXB, 42, 1120, color="0x333333", anim=False), txt(sub.upper(), PXB, 30, 1205, color="0x7a6a50", anim=False), pbar(d, "0x7a6a50", y=H - 10), wm("0x5a4a30", H - 120)]) + "[o]")
    elif style == "duotone":  # pop-art duotone (magenta/cyan) clip, bold hook above, color slab behind
        h1, _ = lines(HK, ANTON, 92, 250, 20, color="white", border=6)
        fc = (f"color=c=0x1a0b2e:s={W}x{H}:d={d:.2f}[bg];[0:v]scale={W}:-2,setsar=1,format=gray,format=rgb24,"
              f"colorchannelmixer=rr=0.95:rg=0.55:rb=0.2:gr=0.05:gg=0.35:gb=0.2:br=0.6:bg=0.7:bb=0.55,eq=contrast=1.15[v];"
              f"[bg][v]overlay=0:(H-h)/2,drawbox=x=0:y=1340:w=1080:h=8:color=0xff2d95:t=fill,"
              + ",".join(h1 + [txt(sub.upper(), PXB, 32, 1370, color="0x00e5ff", anim=False), txt(cap, PXB, 44, 1450, anim=False), wm("0x00e5ff", H - 170)]) + "[o]")
    elif style == "reflect":  # glossy floor: clip on top, mirrored fading reflection below, hook above
        h1, _ = lines(HK, ANTON, 86, 250, 20, color="white", border=5)
        fc = (f"color=c={BG}:s={W}x{H}:d={d:.2f}[bg];[0:v]scale={W}:-2,setsar=1,split[a][b];"
              f"[b]vflip,crop=iw:ih*0.5:0:0,format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='110*(1-Y/H)'[r];"
              f"[bg][a]overlay=0:520[t1];[t1][r]overlay=0:520+{608}[t2];[t2]format=yuv420p,"
              f"drawbox=x=0:y={520+608}:w={W}:h=4:color={ACC}:t=fill,"
              + ",".join(h1 + [txt(sub.upper(), PXB, 32, 1560, color=SUB, anim=False), txt(cap, PXB, 44, 1640, anim=False), wm(y=H - 120)]) + "[o]")
    elif style == "filmstrip":  # 35mm film strip: black band with sprocket holes, sepia-warm clip, frame number, hook above
        h1, _ = lines(HK, ANTON, 86, 250, 20, color="white", border=5)
        y0 = (H - 608) // 2 - 70
        holes = ",".join(f"drawbox=x={x}:y={yy}:w=34:h=40:color=0xe9dcc3:t=fill" for x in range(20, W, 70) for yy in (y0 + 15, y0 + 608 + 140 - 55))
        fc = (f"color=c=0x0c0a08:s={W}x{H}:d={d:.2f}[bg];[0:v]scale={W}:-2,setsar=1,eq=contrast=1.1:saturation=0.85,noise=alls=8:allf=t[v];"
              f"[bg][v]overlay=0:(H-h)/2,drawbox=x=0:y={y0}:w={W}:h=70:color=0x1a1612:t=fill,drawbox=x=0:y={y0 + 608 + 70}:w={W}:h=70:color=0x1a1612:t=fill,{holes},"
              + ",".join(h1 + [txt(sub.upper(), PXB, 32, y0 + 608 + 170, color="0xe9dcc3", anim=False), txt(cap, PXB, 44, y0 + 608 + 250, anim=False), wm("0xe9dcc3", H - 170)]) + "[o]")
    else:                    # blurfill: blurred zoomed background + big clip + hook box
        h1, _ = lines(HK, ANTON, 90, 260, 20, color="black", box="0xffd400", anim=True)
        fc = (f"[0:v]split[a][b];[a]scale=-2:{H},crop={W}:{H},boxblur=28:2,eq=brightness=-0.12[bg];[b]scale={W}:-2,setsar=1[v];[bg][v]overlay=0:(H-h)/2,"
              + ",".join(h1 + [txt(sub.upper(), PXB, 34, 1360, color="white", box="black@0.5", anim=False), txt(cap, PXB, 44, 1460, border=3, anim=False), pbar(d, ACC), wm()]) + "[o]")
    return enc(core, out, fc, d)
