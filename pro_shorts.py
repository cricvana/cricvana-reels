#!/usr/bin/env python3
"""Cricvana PRO shorts (GitHub Actions, 11:00 / 14:00 / 19:00 IST).
Each run: find ONE real key moment (scorebug-proven SIX / FOUR / WICKET, or a player's boundaries montage),
render it in 3 looks (classic template, full 9:16, today's trend style) and send all 3 to the Telegram DM.
Hook/title say exactly what happens - built only from facts the scorebug proves.
env: TG_TOKEN, TG_CHAT, CF_ACCOUNT, CF_TOKEN, SLOT (optional: 11/14/19)"""
import os, re, json, random, datetime, html, time, traceback, requests
from pathlib import Path
import make_reels as m, events as E, styles as S

TG = f"https://api.telegram.org/bot{os.environ['TG_TOKEN']}"
CHAT = os.environ.get("TG_CHAT", "8820031174")
CF_ACC, CF_TOK = os.environ.get("CF_ACCOUNT"), os.environ.get("CF_TOKEN")
OLD_YEARS = ["2007", "2011", "2013", "2016", "2017", "2018", "2019", "2021", "2022", "2023", "2024"]
SKIP = m.SKIP + ["ind a ", "india a "]          # BCCI permission = senior Team India only
TAGS = ["#TeamIndia", "#IndianCricket", "#Cricket", "#Cricvana", "#BleedBlue", "#CricketReels"]
NOW = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=5, minutes=30)
SLOT = int(os.environ.get("SLOT") or min([11, 14, 19], key=lambda h: abs(h - (NOW.hour + NOW.minute / 60))))
TREND_NAMES = {"meme": "Meme caption", "split": "Split screen zoom", "cinematic": "Cinematic", "neon": "Neon frame", "blurfill": "Blur fill"}

def esc(s): return html.escape(str(s), quote=False)
def tg(method, data, files=None):
    for _ in range(3):
        try:
            r = requests.post(f"{TG}/{method}", data=data, files=files, timeout=300).json()
            if r.get("ok"): return r
            print("TG", r)
        except Exception as e: print("TG exc", e)
        time.sleep(5)

def nice(n): return n.title() if n else None
HOOKS = {
    "SIX":    ["{B} KA SIX", "{B} NE MAARA SIX", "SIX! {B} KA JALWA", "{B} KA ZORDAR SIX", "{B} KA LAMBA SIX"],
    "SIX0":   ["TEAM INDIA KA SIX", "INDIA KA ZORDAR SIX", "SIX! INDIA KA JAWAB", "YE RAHA INDIA KA SIX"],
    "FOUR":   ["{B} KA CHAUKA", "{B} NE MAARA FOUR", "{B} KA SHAANDAR CHAUKA", "FOUR! {B} KA CLASS"],
    "FOUR0":  ["TEAM INDIA KA CHAUKA", "INDIA KA SHAANDAR FOUR", "FOUR! INDIA KA DUM"],
    "WICKET": ["{W} KA WICKET", "{W} NE UDAYA WICKET", "WICKET! {W} KA KAMAAL", "{W} NE TODI PARTNERSHIP"],
    "WICKET0":["INDIA KO MILA WICKET", "WICKET! INDIA KA DHAMAKA", "TEAM INDIA KA WICKET"],
    "MONTAGE":["{B} KE SAARE BOUNDARIES", "{B} KI TOOFANI BATTING", "{B} KA SHOW", "{B} KE CHAUKE-CHHAKKE"],
}
def hook_for(mo, recent):
    if mo["kind"] == "MONTAGE": key = "MONTAGE"
    elif mo["kind"] == "WICKET": key = "WICKET" if mo.get("bowler") else "WICKET0"
    else: key = mo["kind"] + ("" if mo.get("batter") else "0")
    opts = [h.format(B=(mo.get("batter") or ""), W=(mo.get("bowler") or "")) for h in HOOKS[key]]
    fresh = [h for h in opts if h not in recent and len(h) <= 30]
    return random.choice(fresh or opts)

def facts(mo, mt, sub):
    who = nice(mo.get("batter") or mo.get("bowler"))
    k = {"SIX": "six", "FOUR": "four (chauka)", "WICKET": "wicket taken by India", "MONTAGE": f"all boundaries of {who} shown in these highlights"}[mo["kind"]]
    return f"Match: {sub} ({mt}). Event shown: {k}" + (f" by {who}" if who and mo['kind'] != 'MONTAGE' else "") + (f". Score after: {mo['score_after']}" if mo.get("score_after") else "")

def ai_lines(fact, title_hint):
    if CF_ACC and CF_TOK:
        prompt = (f"You write captions for 'Cricvana', an Indian cricket fan Facebook page. Proven facts: {fact}. "
                  "Write natural Hinglish (Roman Hindi) like a real Indian fan, no cringe, no over-hype, no emojis spam (max 1). Use ONLY these facts, invent nothing else "
                  "(no other players, no result, no records). Return ONLY JSON: "
                  '{"title": "clear title that says exactly what happens, max 60 chars", "line1": "one line, max 60 chars", "line2": "one line asking fans a question, max 60 chars", "tags": ["3 hashtags incl. player and series"]}')
        try:
            r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{CF_ACC}/ai/run/@cf/meta/llama-3.3-70b-instruct-fp8-fast",
                              headers={"Authorization": f"Bearer {CF_TOK}"}, json={"messages": [{"role": "user", "content": prompt}], "max_tokens": 250, "temperature": 0.7}, timeout=60).json()
            res = r.get("result") or {}; txt = res.get("response") or res["choices"][0]["message"]["content"]
            j = txt if isinstance(txt, dict) else json.loads(re.search(r"\{.*\}", str(txt), re.S).group(0))
            if j.get("title") and j.get("line1"): return j
        except Exception as e: print("AI fallback", e)
    return {"title": title_hint, "line1": "Ye pal baar baar dekhne layak hai", "line2": "Comment karo, aapko kaisa laga?", "tags": []}

def candidates(s, old):
    qs = [f"tags=men,season:{y}" for y in random.sample(OLD_YEARS, 3)] if old else ["tags=men,season:2026", "tags=men,season:2025"]
    out = []
    for q in qs:
        try: out += m.listing(q)[0]
        except Exception as e: print("listing", q, e)
    used = set(s.get("pro_done", []))
    ok = [v for v in out if v.get("playbackUrl") and v["slug"] not in used and "highlight" in v["title"].lower()
          and not any(k in v["title"].lower() + " " for k in SKIP)]
    if old: random.shuffle(ok)
    return ok

def rank(e): return {"SIX": 3, "WICKET": 2, "FOUR": 1}[e["kind"]] * 10 + (5 if (e.get("batter") or e.get("bowler")) else 0) + random.random()

def find_moment(v, s):
    src = str(m.SRC / f"{v['slug'][:50]}.mp4")
    m.run(["ffmpeg", "-y", "-v", "error", "-i", v["playbackUrl"], "-c", "copy", src], 1500)
    tl, total = E.timeline(src)
    ev = E.india_events(E.events(tl)); print(v["title"], len(tl), "readings", len(ev), "events")
    if not ev: Path(src).unlink(missing_ok=True); return None, None
    ev = E.enrich(src, ev); L = S.loud(src)
    for e in ev:
        gap = e["t1"] - e["t0"]
        if gap > 8:   # scorebug hidden (replays): moment is just after t0
            near = [p for p in L if e["t0"] <= p[0] <= min(e["t1"], e["t0"] + 25)]
            pk = max(near, key=lambda p: p[1])[0] if near else e["t0"] + 6
            e["seg"] = (max(0, pk - 8), pk + 7)
        else: e["seg"] = S.window(L, e["t1"])
    bats = {}
    for e in ev:
        if e["kind"] in ("SIX", "FOUR") and e.get("batter"): bats.setdefault(e["batter"], []).append(e)
    star = max(bats.items(), key=lambda kv: len(kv[1]), default=(None, []))
    if SLOT == 19 and len(star[1]) >= 3:
        segs = [(max(0, e["seg"][0] + 2), e["seg"][0] + 2 + min(10, e["seg"][1] - e["seg"][0] - 2)) for e in star[1][:8]]
        return src, {"kind": "MONTAGE", "batter": star[0], "segs": segs, "n": len(star[1])}
    done = set(s.get("moments", []))
    ev = [e for e in ev if f"{v['slug']}@{int(e['t1'])}" not in done]
    if not ev: Path(src).unlink(missing_ok=True); return None, None
    best = max(ev, key=rank); best["segs"] = [best["seg"]]
    return src, best

def main():
    s = m.st(); s.setdefault("pro_done", []); s.setdefault("moments", []); s.setdefault("hooks", [])
    old = SLOT == 14
    tried, src, mo, v = 0, None, None, None
    for pool_old in ([old, not old] if old else [False, True]):
        for v in candidates(s, pool_old)[:3]:
            tried += 1
            try:
                src, mo = find_moment(v, s)
                if mo: break
                s["pro_done"].append(v["slug"])     # no readable scorebug / no India moment
            except Exception: traceback.print_exc()
        if mo: break
    if not mo:
        tg("sendMessage", {"chat_id": CHAT, "text": f"⚠️ {SLOT}:00 batch: koi pakka key moment nahi mila ({tried} match check kiye). Agle slot me phir try hoga.", "disable_notification": "true"})
        m.save(s); return
    mt, sub = m.titles(v["title"]); yr = re.search(r"20\d\d", v["title"]); is_old = bool(yr) and int(yr.group(0)) < 2025
    subline = ("THROWBACK • " if is_old else "") + f"{sub} | {mt}"
    hook = hook_for(mo, s["hooks"][-25:]); s["hooks"] = (s["hooks"] + [hook])[-60:]
    title_hint = f"{hook.title()} | {sub} {mt}"
    j = ai_lines(facts(mo, mt, sub), title_hint)
    title = f"{hook.title()} | {sub} {mt}"[:100]      # clear + factual (user 2026-11-30)
    core = f"/tmp/core_{SLOT}.mp4"; S.cut(src, mo["segs"], core)
    pal = random.choice(S.PALETTES)
    day = NOW.timetuple().tm_yday; style = S.TRENDS[(day * 3 + [11, 14, 19].index(SLOT)) % len(S.TRENDS)]
    # user 2026-11-30 08:03: no hook/caption text on the video - he adds his own title; only the match line stays
    vh, cap = "", ""
    outs = [(S.classic(core, f"/tmp/c_{SLOT}.mp4", vh, subline, cap, pal), "1/3 • Classic template"),
            (S.full(core, f"/tmp/f_{SLOT}.mp4", vh, subline, None, pal), "2/3 • Full 9:16"),
            (S.trend(core, f"/tmp/t_{SLOT}.mp4", vh, subline, cap, style, pal), f"3/3 • Naya style: {TREND_NAMES[style]}")]
    tags = [t for t in (j.get("tags") or []) if str(t).startswith("#") and len(t) < 30][:3]
    tags += [t for t in TAGS if t not in tags][:8 - len(tags)]
    caption = f"{title}\n{j['line1']}\n{j['line2']}\n\n{' '.join(tags)}\n\n🎥 Video credit: BCCI (bcci.tv) – original match highlights"
    tg("sendMessage", {"chat_id": CHAT, "parse_mode": "HTML", "disable_notification": "true",
                       "text": f"🎬 <b>{SLOT}:00 batch</b> – ek moment, 3 style\n<b>Title (video pe khud lagao):</b>\n<code>{esc(title)}</code>\nJo pasand aaye wahi daalna 👇"})
    sent = 0
    for path, label in outs:
        with open(path, "rb") as f:
            if tg("sendVideo", {"chat_id": CHAT, "caption": label, "supports_streaming": "true", "disable_notification": "true"}, {"video": f}): sent += 1
        Path(path).unlink(missing_ok=True)
    tg("sendMessage", {"chat_id": CHAT, "parse_mode": "HTML", "disable_notification": "true", "text": f"<b>Caption (copy karo):</b>\n<code>{esc(caption)}</code>"})
    for a, b in mo["segs"]: s["moments"].append(f"{v['slug']}@{int(b)}")
    s["moments"] = s["moments"][-500:]
    s["reels"].append({"title": v["title"], "short_title": title, "hook": hook, "kind": mo["kind"], "style": style, "sent": NOW.strftime("%Y-%m-%d %H:%M"), "by": "gh-pro", "videos": sent})
    s["pro_done"].append(v["slug"])
    s.setdefault("runs", []).append({"ist": NOW.strftime("%Y-%m-%d %H:%M"), "slot": SLOT, "sent": sent}); s["runs"] = s["runs"][-200:]
    m.save(s); Path(src).unlink(missing_ok=True); Path(core).unlink(missing_ok=True)
    print("SENT", sent, title)

if __name__ == "__main__": main()
