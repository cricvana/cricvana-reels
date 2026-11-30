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
HOOK_BANK = ["YE DEKH KE CHUP MAT RAHNA", "BHAI YE KYA HO GAYA", "STADIUM KI CHEEKH SUNO", "DIL THAAM KE DEKHNA", "YE MOMENT MISS KIYA?",
 "INDIA WALON KE LIYE", "SABSE KHATARNAK PAL", "YE BANDA ALAG HAI", "GALI CRICKET YAAD AAYI?", "ISKE BAAD SANNATA",
 "COMMENTATOR BHI CHAUNK GAYE", "BLUE ARMY KA JALWA", "TIRANGA OOPAR", "AISA KAUN KARTA HAI", "SAANS ROK LO",
 "YE DEKHA KISI NE?", "PAKKA DOBARA DEKHOGE", "INDIA KA JAWAB NAHI", "MOOD BANA DIYA", "BHAI KAMAAL KAR DIYA"]
PALETTES = [("0x0b1d3a", "0xff7a00", "0xffb066"), ("0x0a0a0a", "0xffc400", "0xffe08a"), ("0x062a5c", "0xff9933", "0x7fd17f"), ("0x1a0b2e", "0x00d4ff", "0x9be7ff")]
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

def ai_text(bcci_title, old, recent=()):
    """Title + caption via Cloudflare Workers AI; falls back to template. Never invent facts."""
    if CF_ACC and CF_TOK:
        recent = ", ".join(recent) or "none"
        prompt = (f"You write for 'Cricvana', an Indian cricket fan Facebook page. Video: BCCI highlight clip from '{bcci_title}'. "
                  f"{'It is an old throwback match. ' if old else ''}Write in natural, catchy Hinglish (Roman Hindi, like Indian fans talk on social media). "
                  "STRICT: do NOT state who won, any score, player name, over or result, and do not say shot, six, four, wicket or catch (we do not know what happens in the clip). Hype the moment and Team India spirit only. "
                  f'Also write an on-screen HOOK: 2-5 words, max 24 characters, spoken Hinglish like a real fan shouting, curiosity or emotion, NOT generic (never "replay pe replay", "kya baat hai", "dekh lo", "kya hoga", "maidan mein magic"). Good examples of the style: "BHAI YE KYA HO GAYA", "STADIUM KI CHEEKH SUNO", "ISKE BAAD SANNATA", "COMMENTATOR BHI CHAUNK GAYE". Avoid these recent hooks: {recent}. '
                  'Return ONLY JSON: {"hook": "...", "title": "punchy title, max 55 chars", "line1": "one hype line, max 60 chars", "line2": "one line asking fans to comment or share, max 60 chars", "tags": ["5 relevant hashtags incl. match/series tag"]}')
        try:
            r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{CF_ACC}/ai/run/@cf/meta/llama-3.3-70b-instruct-fp8-fast",
                              headers={"Authorization": f"Bearer {CF_TOK}"}, json={"messages": [{"role": "user", "content": prompt}], "max_tokens": 300, "temperature": 0.95}, timeout=60).json()
            res = r.get("result") or {}
            if not res: raise RuntimeError(str(r.get("errors"))[:200])
            txt = res.get("response") or res["choices"][0]["message"]["content"]
            j = txt if isinstance(txt, dict) else json.loads(re.search(r"\{.*\}", str(txt), re.S).group(0))
            if j.get("title") and j.get("line1"):
                mt, sub = m.titles(bcci_title); j["title"] = f"{j['title']} | {sub} {mt}"[:95]; return j
        except Exception as e: print("AI fallback", e)
    mt, sub = m.titles(bcci_title)
    return {"title": f"{'THROWBACK: ' if old else ''}{sub} | {mt} ka jalwa", "line1": random.choice(m.CAPS), "line2": "Aisi aur clips ke liye Cricvana follow karo", "tags": []}

def caption(bcci_title, j):
    mt, sub = m.titles(bcci_title)
    tags = [t for t in (j.get("tags") or []) if t.startswith("#") and len(t) < 30][:4]
    for t in TAGS:
        if len(tags) >= 8: break
        if t not in tags: tags.append(t)
    return f"{sub} {mt} highlights\n{j['line1']}\n{j['line2']}\n\n{' '.join(tags)}\n\n🎥 Video credit: BCCI (bcci.tv)"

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
        start = max(0, min(p - 17, total - m.LEN))
        recent = s.setdefault("hooks", [])[-25:]
        j = ai_text(v["title"], old, recent); cap = j["line1"][:60]
        h = str(j.get("hook") or "").strip().strip('"')
        top = h if 3 < len(h) <= 26 and h.upper() not in [x.upper() for x in recent] else random.choice([x for x in HOOK_BANK + (m.HOOKS_OLD if old else []) if x not in recent] or HOOK_BANK)
        if random.random() < 0.35: top = random.choice([x for x in HOOK_BANK if x not in recent] or HOOK_BANK)
        m.BG, m.ACC, m.SUB = random.choice(PALETTES)
        s["hooks"].append(top.upper()); s["hooks"] = s["hooks"][-60:]
        out = str(m.OUT / f"{v['slug'][:40]}_{i+1}.mp4"); m.render(src, out, start, top, sub, cap)
        head = f"📤 <b>Naya Short</b> (FB + IG Reel)\n<b>Title:</b> {esc(j['title'])}"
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
    s.setdefault("runs", []).append({"ist": now.strftime("%Y-%m-%d %H:%M"), "sent": len(sent)}); s["runs"] = s["runs"][-200:]; m.save(s)
    if not sent: tg("sendMessage", {"chat_id": CHAT, "text": "⚠️ Is ghante short nahi bana, agle ghante phir try hoga.", "parse_mode": "HTML", "disable_notification": "true"})
    print("SENT", len(sent))

if __name__ == "__main__": main()
