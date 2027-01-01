#!/usr/bin/env python3
"""Cricvana shorts (GitHub Actions, every hour 07:00-23:00 IST): up to 4 different matches per batch (new + old mixed), 1 best moment each, 1st (classic) template.
Each run: find ONE real key moment (scorebug-proven SIX / FOUR / WICKET, or a player's boundaries montage),
render it in 3 looks (classic template, full 9:16, today's trend style) and send all 3 to the Telegram DM.
Hook/title say exactly what happens - built only from facts the scorebug proves.
env: TG_TOKEN, TG_CHAT, CF_ACCOUNT, CF_TOKEN, SLOT (optional: 11/14/19)"""
import os, re, json, random, datetime, html, time, traceback, signal, requests
from pathlib import Path
import make_reels as m, events as E, styles as S

TG = f"https://api.telegram.org/bot{os.environ['TG_TOKEN']}"
CHAT = os.environ.get("TG_CHAT", "8820031174")
CF_ACC, CF_TOK = os.environ.get("CF_ACCOUNT"), os.environ.get("CF_TOKEN")
OLD_YEARS = ["2007", "2011", "2013", "2016", "2017", "2018", "2019", "2021", "2022", "2023", "2024"]
SKIP = m.SKIP + ["ind a ", "india a "]          # BCCI permission = senior Team India only
TAGS = ["#TeamIndia", "#IndianCricket", "#Cricket", "#Cricvana", "#BleedBlue", "#CricketReels"]
NOW = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) + datetime.timedelta(hours=5, minutes=30)
SLOT = int(os.environ.get("SLOT") or NOW.hour)
TREND_NAMES = {"meme": "Meme caption", "split": "Split screen zoom", "cinematic": "Cinematic", "neon": "Neon frame", "blurfill": "Blur fill", "vhs": "Retro VHS glitch", "ticker": "TV news ticker", "polaroid": "Polaroid print", "duotone": "Pop-art duotone", "reflect": "Glossy floor reflection", "filmstrip": "35mm film strip"}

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
HOOKS = {   # plain + factual (user 2026-11-30): says exactly what the clip shows
    "SIX":    ["{B} KA SIX", "{B} NE MAARA SIX"],
    "SIX0":   ["INDIA KA SIX", "TEAM INDIA KA SIX"],
    "FOUR":   ["{B} KA CHAUKA", "{B} NE MAARA FOUR"],
    "FOUR0":  ["INDIA KA CHAUKA", "TEAM INDIA KA FOUR"],
    "WICKET": ["{W} KA WICKET", "{W} NE LIYA WICKET"],
    "WICKET0":["INDIA KO WICKET", "TEAM INDIA KA WICKET"],
    "MONTAGE":["{B} KE SAARE BOUNDARIES", "{B} KI BATTING"],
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
    used = set(s.get("pro_done", [])) if old else set()   # new matches can give more moments; dedup by moment
    ok = [v for v in out if v.get("playbackUrl") and v["slug"] not in used and "highlight" in v["title"].lower()
          and not any(k in v["title"].lower() + " " for k in SKIP)]
    if old: random.shuffle(ok)
    return ok

def rank(e): return {"SIX": 3, "WICKET": 2, "FOUR": 1}[e["kind"]] * 10 + (5 if (e.get("batter") or e.get("bowler")) else 0) + random.random()

def find_moments(v, s, k=1):
    print("match:", v["slug"], flush=True)
    """Up to k best India moments of one match (different kinds first). Each gets 'sure' = scorebug was on screen
    right at the moment, so the clip window is reliable -> only then a title goes on the video (user 2026-12-01)."""
    src = str(m.SRC / f"{v['slug'][:50]}.mp4")
    m.run(["ffmpeg", "-y", "-v", "error", "-rw_timeout", "20000000", "-i", v["playbackUrl"], "-c", "copy", src], 600)
    d = E.duration(src)
    if d > 2700:   # 45 min+: too heavy for the hourly runner
        Path(src).unlink(missing_ok=True); print("skip long:", v["slug"], round(d), flush=True); return None, []
    step = 3.0 if d <= 900 else (5.0 if d <= 1800 else 8.0)
    print("dur", round(d), "step", step, flush=True)
    tl, total = E.timeline(src, step=step)
    ev = E.india_events(E.events(tl)); print(v["title"], len(tl), "readings", len(ev), "events", flush=True)
    done = set(s.get("moments", []))
    ev = [e for e in ev if f"{v['slug']}@{int(e['t1'])}" not in done]
    ev = sorted(ev, key=rank, reverse=True)[:6]   # enrich only the best few: OCR is serial and slow
    print("enriching", len(ev), flush=True)
    if not ev: Path(src).unlink(missing_ok=True); return None, []
    ev = E.enrich(src, ev); L = S.loud(src)
    for e in ev:
        gap = e["t1"] - e["t0"]; e["sure"] = gap <= 8
        if gap > 8:   # scorebug hidden (replays): moment is just after t0
            near = [p for p in L if e["t0"] <= p[0] <= min(e["t1"], e["t0"] + 25)]
            pk = max(near, key=lambda p: p[1])[0] if near else e["t0"] + 6
            e["seg"] = (max(0, pk - 8), pk + 7)
        else: e["seg"] = S.window(L, e["t1"])
        e["segs"] = [e["seg"]]
    out, kinds = [], set()
    for e in sorted(ev, key=rank, reverse=True):
        if len(out) >= k: break
        if e["kind"] in kinds and len(ev) > k: continue
        if any(abs(e["t1"] - o["t1"]) < 20 for o in out): continue
        out.append(e); kinds.add(e["kind"])
    return src, out

BATCH_MAX = int(os.environ.get("BATCH_MAX", "1"))   # shorts per hourly batch (1 = reliable on the 55-min runner)
TIME_BUDGET = 25 * 60                                # seconds; runner job limit 55 min
T0 = time.time()

def hook_text(mo, recent):
    if not mo.get("sure"): return ""                 # not 100% sure -> no title on video, user adds his own
    return hook_for(mo, recent)

def send_one(v, mo, s, n):
    mt, sub = m.titles(v["title"]); yr = re.search(r"20\d\d", v["title"]); is_old = bool(yr) and int(yr.group(0)) < 2025
    subline = ("THROWBACK • " if is_old else "") + f"{sub} | {mt}"
    hook = hook_text(mo, s["hooks"][-25:])
    if hook: s["hooks"] = (s["hooks"] + [hook])[-60:]
    k = {"SIX": "SIX", "FOUR": "FOUR", "WICKET": "WICKET"}[mo["kind"]]
    who = nice(mo.get("batter") or mo.get("bowler"))
    title = (f"{hook.title()} | {sub} {mt}" if hook else f"{sub} {mt} | {k}")[:100]
    core = f"/tmp/core_{n}.mp4"; S.cut(src_of[v["slug"]], mo["segs"], core)
    S.INTRO = None
    out = S.classic(core, f"/tmp/c_{n}.mp4", hook, subline, "", random.choice(S.PALETTES))   # 1st template (user 2026-12-01)
    j = ai_lines(facts(mo, mt, sub), title)
    tags = [t for t in (j.get("tags") or []) if str(t).startswith("#") and len(t) < 30][:3]
    tags += [t for t in TAGS if t not in tags][:8 - len(tags)]
    caption = f"{title}\n{j['line1']}\n{j['line2']}\n\n{' '.join(tags)}\n\n🎥 Video credit: BCCI (bcci.tv) – original match highlights"
    note = "" if hook else "\n<i>(video pe title nahi lagaya – pakka nahi tha, apna laga lena)</i>"
    ok = False
    with open(out, "rb") as f:
        ok = bool(tg("sendVideo", {"chat_id": CHAT, "parse_mode": "HTML", "supports_streaming": "true", "disable_notification": "true",
                                   "caption": (f"<b>{esc(sub)} • {esc(mt)}</b> – {k}{(' • ' + esc(who)) if who else ''}{note}\n\n<b>Caption:</b>\n<code>{esc(caption)}</code>")[:1020]}, {"video": f}))
    Path(out).unlink(missing_ok=True); Path(core).unlink(missing_ok=True)
    s["moments"].append(f"{v['slug']}@{int(mo['t1'])}"); s["moments"] = s["moments"][-800:]
    s["reels"].append({"title": v["title"], "short_title": title, "hook": hook, "kind": mo["kind"], "sent": NOW.strftime("%Y-%m-%d %H:%M"), "by": "gh-hourly", "ok": ok})
    s["reels"] = s["reels"][-400:]
    return ok

src_of = {}

def _alarm(signum, frame):
    raise TimeoutError("match time cap")

def main():
    s = m.st(); s.setdefault("pro_done", []); s.setdefault("moments", []); s.setdefault("hooks", []); s.setdefault("reels", []); s.setdefault("recent_matches", [])
    recent = set(s["recent_matches"][-12:])            # different topics: no match repeated within ~3 batches
    new = [v for v in candidates(s, False) if v["slug"] not in recent]
    old = [v for v in candidates(s, True) if v["slug"] not in recent]
    order = []
    for i in range(max(len(new), len(old))):           # mix new + old matches
        for pool in ((new, old) if (SLOT + i) % 2 else (old, new)):
            if i < len(pool): order.append(pool[i])
    sent, tried, kinds = 0, 0, []
    for v in order:
        if sent >= BATCH_MAX or time.time() - T0 > TIME_BUDGET or tried >= BATCH_MAX + 3: break
        tried += 1
        try:
            signal.signal(signal.SIGALRM, _alarm); signal.alarm(600)   # hard 10-min cap per match
            src, mos = find_moments(v, s, 1)
            signal.alarm(0)
            if not mos:
                if v in old: s["pro_done"].append(v["slug"])
                continue
            src_of[v["slug"]] = src
            for mo in mos:
                if send_one(v, mo, s, sent): sent += 1
            s["recent_matches"] = (s["recent_matches"] + [v["slug"]])[-40:]
            if v in old: s["pro_done"].append(v["slug"])
            Path(src).unlink(missing_ok=True)
        except TimeoutError:
            signal.alarm(0); print("timeout:", v["slug"], flush=True)
        except Exception: traceback.print_exc()
        m.save(s)
    if not sent:
        tg("sendMessage", {"chat_id": CHAT, "text": f"⚠️ {NOW:%H:%M} batch: koi pakka moment nahi mila ({tried} match check kiye). Agle ghante phir try hoga.", "disable_notification": "true"})
    s.setdefault("runs", []).append({"ist": NOW.strftime("%Y-%m-%d %H:%M"), "slot": SLOT, "sent": sent}); s["runs"] = s["runs"][-300:]
    m.save(s); print("SENT", sent)

if __name__ == "__main__": main()
