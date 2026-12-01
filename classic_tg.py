#!/usr/bin/env python3
"""Daily Cricvana Classic backup (GitHub Actions, 17:00 IST): renders today's classic (same queue Hark uses,
classics.json[days since start]) with the make_long.py edit (intro card, CRICVANA CLASSICS bug, lower-third, outro),
fits it under Telegram's 50 MB bot limit, sends it to the DM with title + description and PINS it (user 2026-12-01)."""
import os, json, datetime, html, math, subprocess, time, requests
from pathlib import Path
import make_reels as m, make_long as L
TG = f"https://api.telegram.org/bot{os.environ['TG_TOKEN']}"; CHAT = os.environ.get("TG_CHAT", "8820031174")
NOW = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=5, minutes=30)
LIMIT = 48 * 1024 * 1024
def esc(s): return html.escape(str(s), quote=False)
def tg(method, data, files=None):
    for _ in range(3):
        try:
            r = requests.post(f"{TG}/{method}", data=data, files=files, timeout=600).json()
            if r.get("ok"): return r
            print("TG", r)
        except Exception as e: print("TG exc", e)
        time.sleep(5)
def today():
    q = json.load(open(m.ROOT / "classics.json"))
    i = (NOW.date() - datetime.date.fromisoformat(q["start"])).days
    return q["queue"][i % len(q["queue"])]
def fit(src, base, d):
    """720p, 2-pass to fit <48 MB; if the bitrate would get too low, split into 2 halves."""
    parts = 1 if (LIMIT * 8 / d - 128000) >= 650000 else 2
    outs = []
    for k in range(parts):
        a, b = d * k / parts, d / parts
        vb = int((LIMIT * 8 * 0.95) / b - 128000)
        o = f"{base}_{k+1}.mp4"
        common = ["-ss", f"{a:.2f}", "-t", f"{b:.2f}", "-i", src, "-vf", "scale=1280:720", "-c:v", "libx264", "-preset", "medium", "-b:v", str(vb)]
        m.run(["ffmpeg", "-y", "-v", "error", *common, "-pass", "1", "-passlogfile", "/tmp/p2", "-an", "-f", "mp4", "/dev/null"], 3000)
        m.run(["ffmpeg", "-y", "-v", "error", *common, "-pass", "2", "-passlogfile", "/tmp/p2", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", o], 3000)
        outs.append(o)
    return outs
def main():
    c = today(); stage, matchup = m.titles(c["title"]); yr = c["year"]
    title = f"{matchup} | {stage} {yr} | Full Highlights | Cricvana Classics".replace(f"{yr} {yr}", yr)
    v = next((x for x in m.listing(f"tags=men,season:{yr}")[0] if x["slug"] == c["slug"]), None)
    if not v or not v.get("playbackUrl"):
        tg("sendMessage", {"chat_id": CHAT, "text": f"⚠️ Aaj ka classic ({c['title']}) BCCI pe nahi mila. Hark dekh lega.", "disable_notification": "true"}); return
    src = str(m.SRC / "classic_src.mp4"); m.run(["ffmpeg", "-y", "-v", "error", "-i", v["playbackUrl"], "-c", "copy", src], 3000)
    full = "/tmp/classic_full.mp4"; L.render(src, full, yr, matchup.upper(), stage.upper())
    outs = fit(full, "/tmp/classic_tg", L.dur(full))
    desc = (f"{title}\n\nTeam India ki yaadgaar match – {matchup}, {stage} {yr}. Poori highlights, original commentary ke saath.\n"
            "Aapko is match ka kaunsa pal sabse yaad hai? Comment karo 👇\n\n#TeamIndia #CricvanaClassics #Cricket #IndianCricket #Throwback\n\n"
            "🎥 Video credit: BCCI (bcci.tv) – original match highlights")
    first = None
    for k, o in enumerate(outs):
        cap = f"📌 <b>Aaj ka Classic (7 baje wala)</b>{f' – Part {k+1}/{len(outs)}' if len(outs) > 1 else ''}\nPage pe Hark ne daal diya ho to kuch mat karna; nahi dikhe to ye upload kar dena."
        with open(o, "rb") as f:
            r = tg("sendVideo", {"chat_id": CHAT, "parse_mode": "HTML", "caption": cap, "supports_streaming": "true"}, {"video": f})
        first = first or r
    tg("sendMessage", {"chat_id": CHAT, "parse_mode": "HTML", "disable_notification": "true", "text": f"<b>Title:</b>\n<code>{esc(title)}</code>\n\n<b>Description:</b>\n<code>{esc(desc)}</code>"})
    if first: tg("pinChatMessage", {"chat_id": CHAT, "message_id": first["result"]["message_id"], "disable_notification": "true"})
    print("CLASSIC SENT", title, len(outs))
if __name__ == "__main__": main()
