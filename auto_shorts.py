#!/usr/bin/env python3
"""Cricvana auto shorts (GitHub Actions): BCCI Team India highlights -> N v1 shorts -> Telegram DM for manual upload.
env: TG_TOKEN, TG_CHAT, CF_ACCOUNT, CF_TOKEN (optional), N (default 5)"""
import os, json, re, random, subprocess, time, html, datetime, traceback, requests
from pathlib import Path
import make_reels as m

N = int(os.environ.get("N", "5"))
TG = f"https://api.telegram.org/bot{os.environ['TG_TOKEN']}"
CHAT = os.environ.get("TG_CHAT", "8820031174")
CF_ACC, CF_TOK = os.environ.get("CF_ACCOUNT"), os.environ.get("CF_TOKEN")
OLD_YEARS = ["2003", "2007", "2011", "2012", "2013", "2014", "2015", "2016", "2017", "2018", "2019", "2021", "2022", "2023", "2024"]
TAGS = ["#TeamIndia", "#IndianCricket", "#Cricket", "#Cricvana", "#BleedBlue", "#CricketReels", "#CricketLovers"]

def esc(s): return html.escape(str(s), quote=False)
def tg(method, data, files=None):
    for i in range(3):
        try:
            r = requests.post(f"{TG}/{method}", data=data, files=files, timeout=300).json()
            if r.get("ok"): return r
            print("TG error", r)
        except Exception as e: print("TG exc", e)
        time.sleep(5)
    return None

def ai_text(bcci_title, old):
    """Title + caption via Cloudflare Workers AI; falls back to template. Never invent facts."""
    if CF_ACC and CF_TOK:
        prompt = (f"BCCI video title: '{bcci_title}'. Write for an Indian cricket fan Facebook page 'Cricvana' in Hinglish (Roman Hindi). "
                  f"{'This is an old throwback match. ' if old else ''}Return ONLY JSON: "
                  '{"title": "max 60 chars, exciting India-fan title", "line1": "short Hinglish line", "line2": "short Hinglish line", "tags": ["#..",5 relevant hashtags]}. '
                  "Do NOT mention any player name, over, score or result unless it is in the BCCI title. No emojis spam.")
        try:
            r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{CF_ACC}/ai/run/@cf/meta/llama-3.1-8b-instruct",
                              headers={"Authorization": f"Bearer {CF_TOK}"}, json={"messages": [{"role": "user", "content": prompt}], "max_tokens": 300}, timeout=60).json()
            txt = r["result"]["response"]; j = json.loads(re.search(r"\{.*\}", txt, re.S).group(0))
            if j.get("title") and j.get("line1"): return j
        except Exception as e: print("AI fallback", e)
    mt, sub = m.titles(bcci_title)
    return {"title": f"{'THROWBACK: ' if old else ''}{sub} | {mt} ka jalwa", "line1": random.choice(m.CAPS), "line2": "Aisi aur clips ke liye Cricvana follow karo", "tags": []}

def caption(bcci_title, j):
    mt, sub = m.titles(bcci_title)
    tags = [t for t in (j.get("tags") or []) if t.startswith("#") and len(t) < 30][:4]
    for t in TAGS:
        if len(tags) >= 8: break
        if t not in tags: tags.append(t)
    return f"{sub} {mt} highlights\n{j['line1']}\n{j['line2']}\n\n{' '.join(tags)}"

def candidates(s):
    new, old = [], []
    for q in ["tags=men,season:2026", "tags=men,season:2025"]:
        try: new += m.listing(q)[0]
        except Exception as e: print("listing", q, e)
    for y in random.sample(OLD_YEARS, 4):
        try: old += m.listing(f"tags=men,season:{y}")[0]
        except Exception as e: print("listing", y, e)
    ok = lambda v: v.get("playbackUrl") and v["slug"] not in s["done"] and not any(k in v["title"].lower() for k in m.SKIP) and "highlight" in v["title"].lower()
    random.shuffle(old)
    return [v for v in new if ok(v)], [v for v in old if ok(v)]

def make(v, per, s, sent):
    src = str(m.SRC / f"{v['slug'][:50]}.mp4")
    m.run(["ffmpeg", "-y", "-v", "error", "-i", v["playbackUrl"], "-c", "copy", src])
    yr = re.search(r"20\d\d", v["title"]); old = bool(yr) and int(yr.group(0)) < 2025
    mt, sub = m.titles(v["title"]); sub = ("THROWBACK • " if old else "") + f"{sub} | {mt}"
    ps, total = m.peaks(src, per)
    for i, p in enumerate(ps):
        if len(sent) >= N: break
        start = max(0, min(p - 17, total - m.LEN)); top = random.choice(m.HOOKS_OLD if old else m.HOOKS_NEW)
        j = ai_text(v["title"], old); cap = j["line1"][:60]
        out = str(m.OUT / f"{v['slug'][:40]}_{i+1}.mp4"); m.render(src, out, start, top, sub, cap)
        head = f"📤 <b>Short {len(sent)+1}/{N}</b> (FB + IG Reel, aapki marzi)\n<b>Title:</b> {esc(j['title'])}"
        with open(out, "rb") as f: r = tg("sendVideo", {"chat_id": CHAT, "caption": head, "parse_mode": "HTML", "supports_streaming": "true", "disable_notification": "true"}, {"video": f})
        if r:
            tg("sendMessage", {"chat_id": CHAT, "text": f"<b>Caption (copy karo):</b>\n<code>{esc(caption(v['title'], j))}</code>", "parse_mode": "HTML", "disable_notification": "true"})
            sent.append(j["title"]); s["reels"].append({"title": v["title"], "short_title": j["title"], "start": round(start, 1), "sent": datetime.date.today().isoformat(), "by": "gh"})
        Path(out).unlink(missing_ok=True)
    s["done"].append(v["slug"]); m.save(s); Path(src).unlink(missing_ok=True)

def main():
    s = m.st(); sent = []
    new, old = candidates(s)
    plan = [(v, 2) for v in new[:2]] + [(v, 1) for v in old]
    for v, per in plan:
        if len(sent) >= N: break
        try: make(v, per, s, sent)
        except Exception: traceback.print_exc()
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=5, minutes=30)
    s.setdefault("runs", []).append({"ist": now.strftime("%Y-%m-%d %H:%M"), "sent": len(sent)}); s["runs"] = s["runs"][-60:]; m.save(s)
    if sent: tg("sendMessage", {"chat_id": CHAT, "text": f"✅ <b>Auto batch {now:%d %b %H:%M}</b>: {len(sent)} shorts bheje (GitHub).", "parse_mode": "HTML", "disable_notification": "true"})
    else: tg("sendMessage", {"chat_id": CHAT, "text": "⚠️ Auto batch: is baar koi short nahi bana. Hark backup bhejega.", "parse_mode": "HTML"})
    print("SENT", len(sent))

if __name__ == "__main__": main()
