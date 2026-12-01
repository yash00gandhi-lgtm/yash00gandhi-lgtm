#!/usr/bin/env python3
"""
Animated GitHub profile README generator.
Writes profile/cards/*.svg and ../README.md
  python profile/render.py            (needs GITHUB_TOKEN)
  DEMO=1 python profile/render.py     (fake data, local preview)
  STATIC=1 python profile/render.py   (final frame, no animation)
"""
import os, sys, io, re, json, math, base64, random, html, datetime as dt
import urllib.request, urllib.error
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools import subset
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "cards"
STATIC = os.environ.get("STATIC") == "1"
DEMO = os.environ.get("DEMO") == "1"
TOKEN = os.environ.get("GITHUB_TOKEN", "")
USER = os.environ.get("GH_USER", "yash00gandhi-lgtm")

# ───────────────────────── CONFIG (edit this) ─────────────────────────
CFG = dict(
    name="Yash Gandhi",
    roles=["Backend Developer", "Django + DRF Engineer",
           "AI-Integrated Full-Stack Builder", "Python · REST APIs · MySQL"],
    location="Kanpur, India",
    college="BCA @ Integral University · 2024-2027",
    learning="DSA · FastAPI · Docker · System Design",
    status="Open to internships",
    email="yash00gandhi@gmail.com",
    linkedin="https://www.linkedin.com/in/yash-gandhi-176b19366",
    portfolio="https://yash00gandhi-lgtm.github.io/Yash_Portfolio/",   # TODO: confirm
    # 36 icons max, 3 rings. Names = keys in icons.json. Only list what you really use.
    stack={
        "LANGUAGES & DATA": ["python", "javascript", "openjdk", "mysql", "sqlite", "postgresql"],
        "BACKEND & WEB": ["django", "fastapi", "jsonwebtokens", "gunicorn", "react", "vite", "html5", "css", "bootstrap"],
        "TOOLS & LIBS": ["git", "github", "githubactions", "postman", "render", "docker", "pytest", "numpy", "pandas", "scikitlearn"],
    },
    header_logos=["python", "django", "fastapi", "mysql", "react", "docker", "git", "postgresql"],
    projects=[
        dict(name="SmartDesk", desc="AI-powered helpdesk with multi-role JWT auth, state machine and Groq LLM ticket triage.",
             lang="Python", tech=["Django", "DRF", "JWT", "Groq"], url="https://github.com/yash00gandhi-lgtm/SmartDesk"),   # TODO: confirm repo URL
        dict(name="LearnLoop", desc="AI flashcards with SM-2 spaced repetition and 3D card-flip animations.",
             lang="Python", tech=["Django", "SM-2", "AI"], url="https://github.com/yash00gandhi-lgtm/LearnLoop"),           # TODO: confirm repo URL
        dict(name="AI_Simulator", desc="Personalized interview question generator with AI-powered answer evaluation.",
             lang="Python", tech=["Django", "OpenRouter", "REST"], url="https://github.com/yash00gandhi-lgtm/AI_Simulator"),
        dict(name="HireSense", desc="AI resume screening backend: PDF parsing, ATS scoring and secure DRF APIs.",
             lang="Python", tech=["DRF", "MySQL", "Render"], url="https://github.com/yash00gandhi-lgtm/hiredsense"),
    ],
    # Fill these when you have accounts. Empty dict = card is skipped.
    # "LeetCode": dict(user="yourname", solved=120, goal=300, url="https://leetcode.com/u/yourname")
    platforms={},
    tagline_end="Thanks for stopping by - let's build something that scales.",
)

# ───────────────────────── palette / helpers ─────────────────────────
C = dict(bg="#0F1012", bd="#26292E", tx="#F3EEE6", mu="#A29C94", tg="#FF8A3D",
         bu="#FFD45C", sg="#8FD694", bl="#FF9EB1", ink="#1A1208", pan="#17191D")
HEAT = ["#1C1E22", "#2E4429", "#4C7A3B", "#8FD694", "#FFD45C", "#FF8A3D"]
ACC = [C["tg"], C["bu"], C["sg"], C["bl"]]
ICONS = json.loads((ROOT / "icons.json").read_text())
esc = lambda s: html.escape(str(s), quote=True)
fmt = lambda n: f"{int(n):,}"
R = lambda v: f"{v:.1f}".rstrip("0").rstrip(".")


def hx(c):
    return "#" + "".join(ch * 2 for ch in c[1:]) if len(c) == 4 else c


def mix(a, b, t):
    a, b = hx(a), hx(b)
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(pa[i] + (pb[i] - pa[i]) * t) for i in range(3))


def shade(c, k):  # k<1 darker
    return mix(c, "#000000", 1 - k)


def lum(c):
    r, g, b = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


# ───────────────────────── fonts ─────────────────────────
FONT_ROOT = Path(os.environ.get("FONT_ROOT", ROOT.parent / "node_modules" / "@fontsource"))
FILES = {
    "b5": ("BG", 500, "bricolage-grotesque/files/bricolage-grotesque-latin-500-normal.woff"),
    "b7": ("BG", 700, "bricolage-grotesque/files/bricolage-grotesque-latin-700-normal.woff"),
    "b8": ("BG", 800, "bricolage-grotesque/files/bricolage-grotesque-latin-800-normal.woff"),
    "m": ("FM", 400, "fragment-mono/files/fragment-mono-latin-400-normal.woff"),
}
FONTS = {}
for k, (_, _, rel) in FILES.items():
    p = FONT_ROOT / rel
    if p.exists():
        FONTS[k] = TTFont(str(p))
if len(FONTS) < 4:
    print("WARN: @fontsource fonts not found (npm i @fontsource/bricolage-grotesque @fontsource/fragment-mono); "
          "falling back to system fonts", file=sys.stderr)


def tw(s, size, k="b5"):
    f = FONTS.get(k)
    if not f:
        return len(s) * size * (0.6 if k == "m" else 0.54)
    cm, hm, upm = f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm
    return sum(hm[cm.get(ord(ch), ".notdef")][0] for ch in s) * size / upm


def font_css(chars, used):
    css = ""
    for k in used:
        f = FONTS.get(k)
        if not f:
            continue
        fam, wt, rel = FILES[k]
        opts = subset.Options(); opts.flavor = "woff"; opts.layout_features = ["kern"]
        sub = subset.Subsetter(opts)
        font = TTFont(str(FONT_ROOT / rel))
        sub.populate(text="".join(sorted(chars | set("0123456789 "))))
        sub.subset(font)
        buf = io.BytesIO(); font.flavor = "woff"; font.save(buf)
        b64 = base64.b64encode(buf.getvalue()).decode()
        css += f"@font-face{{font-family:'{fam}';font-weight:{wt};src:url(data:font/woff;base64,{b64}) format('woff')}}"
    return css


class Card:
    def __init__(s, w, h):
        s.w, s.h = w, h
        s.chars, s.used = set(), set()
        s.defs, s.css, s.body, s.reduce = [], [], [], []

    def t(s, x, y, text, size=14, fill=None, k="b5", anchor="start", extra=""):
        s.chars |= set(str(text)); s.used.add(k)
        fam = "FM,monospace" if k == "m" else "BG,Arial,sans-serif"
        wt = FILES[k][1]
        return (f'<text x="{R(x)}" y="{R(y)}" font-family="{fam}" font-weight="{wt}" font-size="{size}" '
                f'fill="{fill or C["tx"]}" text-anchor="{anchor}" {extra}>{esc(text)}</text>')

    def add(s, *a): s.body.extend(a)
    def d(s, x): s.defs.append(x)

    def kf(s, name, stops):
        """stops: list of (pct, css-declarations)"""
        if STATIC: return
        st = sorted(stops, key=lambda z: z[0])
        s.css.append("@keyframes %s{%s}" % (name, "".join(f"{R(p)}%{{{c}}}" for p, c in st)))

    def svg(s):
        style = font_css(s.chars, s.used)
        if not STATIC:
            style += "".join(s.css)
        style += "@media (prefers-reduced-motion:reduce){*{animation:none!important}%s}" % "".join(s.reduce)
        if STATIC:
            style += "".join(s.reduce)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{s.w}" height="{s.h}" '
                f'viewBox="0 0 {s.w} {s.h}" role="img"><style>{style}</style><defs>{"".join(s.defs)}</defs>'
                f'<rect x=".5" y=".5" width="{s.w - 1}" height="{s.h - 1}" rx="18" fill="{C["bg"]}" stroke="{C["bd"]}"/>'
                f'{"".join(s.body)}</svg>')


def smil(s):  # SMIL only when animated
    return "" if STATIC else s


def icon(card, name, x, y, size, color=None, extra=""):
    ic = ICONS.get(name)
    if not ic: return ""
    col = color or ic["c"]
    if lum(col) > 0.75: col = shade(col, 0.55)
    sc = size / 24
    return f'<path d="{ic["p"]}" fill="{col}" transform="translate({R(x - size / 2)} {R(y - size / 2)}) scale({R(sc)})" {extra}/>'


def save(name, card):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(card.svg(), encoding="utf-8")
    print(f"  {name:22s} {(OUT / name).stat().st_size / 1024:6.0f} KB")


# ───────────────────────── data ─────────────────────────
def gql(query, variables=None):
    req = urllib.request.Request("https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables or {}}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json", "User-Agent": "profile-cards"})
    with urllib.request.urlopen(req, timeout=40) as r:
        j = json.load(r)
    if "errors" in j: raise RuntimeError(j["errors"])
    return j["data"]


def http(url, binary=False):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 profile-cards"})
    with urllib.request.urlopen(req, timeout=30) as r:
        b = r.read()
    return b if binary else b.decode("utf-8", "ignore")


def demo_data():
    rnd = random.Random(3)
    today = dt.date.today()
    start = today - dt.timedelta(days=364)
    start -= dt.timedelta(days=(start.weekday() + 1) % 7)
    days, d = [], start
    while d <= today:
        v = rnd.choice([0, 0, 0, 0, 0, 1, 2, 3, 5, 8]) if rnd.random() < .35 else 0
        days.append((d, v)); d += dt.timedelta(days=1)
    return dict(name=CFG["name"], login=USER, created=dt.date(2024, 8, 1), followers=12, stars=9, repos=16,
                commits=180, prs=7, issues=3, reviews=1, days=days,
                langs=[("Python", 61.0, "#3572A5"), ("HTML", 22.0, "#e34c26"), ("JavaScript", 9.0, "#f1e05a"),
                       ("CSS", 5.0, "#563d7c"), ("Other", 3.0, "#8b8b8b")],
                achievements=[("Pull Shark", 2), ("Quickdraw", 1), ("YOLO", 1), ("Starstruck", 1)])


def fetch():
    if DEMO or not TOKEN:
        if not DEMO:
            sys.exit("GITHUB_TOKEN missing (set it, or run with DEMO=1 for fake data)")
        return demo_data()
    q = """query($login:String!){user(login:$login){name login createdAt
      followers{totalCount}
      repositories(ownerAffiliations:OWNER,isFork:false,first:100,privacy:PUBLIC){totalCount nodes{stargazerCount
        languages(first:8,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}}}
      pullRequests{totalCount} issues{totalCount}
      contributionsCollection{totalPullRequestReviewContributions contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"""
    u = gql(q, {"login": USER})["user"]
    created = dt.date.fromisoformat(u["createdAt"][:10])
    today = dt.date.today()
    al = ""
    for y in range(created.year, today.year + 1):
        al += f'y{y}:contributionsCollection(from:"{y}-01-01T00:00:00Z",to:"{y}-12-31T23:59:59Z"){{totalCommitContributions}} '
    cm = gql("query($l:String!){user(login:$l){%s}}" % al, {"l": USER})["user"]
    commits = sum(v["totalCommitContributions"] for v in cm.values())
    days = [(dt.date.fromisoformat(d["date"]), d["contributionCount"])
            for w in u["contributionsCollection"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    stars, lang = 0, {}
    for r in u["repositories"]["nodes"]:
        stars += r["stargazerCount"]
        for e in r["languages"]["edges"]:
            n = e["node"]; lang.setdefault(n["name"], [0, n["color"] or "#8b8b8b"])[0] += e["size"]
    tot = sum(v[0] for v in lang.values()) or 1
    ls = sorted(lang.items(), key=lambda z: -z[1][0])
    langs = [(k, v[0] * 100 / tot, v[1]) for k, v in ls[:5]]
    rest = 100 - sum(l[1] for l in langs)
    if rest > 0.5: langs.append(("Other", rest, "#8b8b8b"))
    return dict(name=u["name"] or CFG["name"], login=u["login"], created=created, followers=u["followers"]["totalCount"],
                stars=stars, repos=u["repositories"]["totalCount"], commits=commits,
                prs=u["pullRequests"]["totalCount"], issues=u["issues"]["totalCount"],
                reviews=u["contributionsCollection"]["totalPullRequestReviewContributions"],
                days=days, langs=langs, achievements=scrape_achievements())


def scrape_achievements():
    try:
        h = http(f"https://github.com/{USER}?tab=achievements")
    except Exception as e:
        print("  achievements scrape failed:", e, file=sys.stderr); return []
    out, seen = [], set()
    for m in re.finditer(r'alt="Achievement:\s*([^"]+)"', h):
        n = html.unescape(m.group(1)).strip()
        if n in seen: continue
        seen.add(n)
        t = re.search(r">\s*x(\d+)\s*<", h[m.end():m.end() + 900])
        out.append((n, int(t.group(1)) if t else 1))
    return out


def get_avatar(d):
    try:
        im = Image.open(io.BytesIO(http(f"https://avatars.githubusercontent.com/{USER}?s=256", True))).convert("RGB")
    except Exception:
        im = Image.new("RGB", (256, 256))
        dr = ImageDraw.Draw(im)
        for y in range(256):
            dr.line([(0, y), (256, y)], fill=tuple(int(a + (b - a) * y / 255) for a, b in zip((255, 138, 61), (255, 212, 92))))
        ini = "".join(w[0] for w in d["name"].split()[:2]).upper()
        try: ft = ImageFont.load_default(size=110)
        except TypeError: ft = ImageFont.load_default()
        dr.text((128, 128), ini, fill=(26, 18, 8), font=ft, anchor="mm")
    return im


def streaks(days):
    today = dt.date.today()
    vals = [(d, v) for d, v in days if d <= today]
    best = cur_best = 0; bs = be = None; run_s = None
    for d, v in vals:
        if v > 0:
            if cur_best == 0: run_s = d
            cur_best += 1
            if cur_best > best: best, bs, be = cur_best, run_s, d
        else: cur_best = 0
    i = len(vals) - 1
    if i >= 0 and vals[i][1] == 0: i -= 1
    cs = ce = None; cur = 0
    while i >= 0 and vals[i][1] > 0:
        cur += 1; cs = vals[i][0]; ce = ce or vals[i][0]; i -= 1
    return cur, (cs, ce), best, (bs, be)


def dshort(d): return d.strftime("%b %-d, %Y") if d else "-"


def rank_of(D):
    sc = D["commits"] + D["prs"] * 3 + D["issues"] * 2 + D["stars"] * 2.5 + D["followers"] * 1.5 + D["repos"] * .5 + D["reviews"] * 2
    for lim, g in [(1500, "S"), (800, "A+"), (400, "A"), (200, "A-"), (100, "B+"), (40, "B"), (15, "B-")]:
        if sc >= lim: return g, sc
    return "C", sc


# ───────────────────────── CARD 1: header ─────────────────────────
def card_header(D, av):
    W, H = 1280, 350
    c = Card(W, H)
    cx, cy, ar = 190, 175, 88
    rnd = random.Random(7)
    # photo data uri
    ph = av.resize((176, 176), Image.LANCZOS); b = io.BytesIO(); ph.save(b, "JPEG", quality=82)
    photo = "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
    c.d(f'<clipPath id="avc"><circle cx="{cx}" cy="{cy}" r="{ar}"/></clipPath>')
    c.d(f'<linearGradient id="ring" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{C["tg"]}"/>'
        f'<stop offset=".5" stop-color="{C["bu"]}"/><stop offset="1" stop-color="{C["sg"]}"/></linearGradient>')
    c.d('<linearGradient id="scan" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
        '<stop offset=".5" stop-color="#fff" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    # tiles
    g = 24; cs = 2 * ar / g
    small = av.resize((g, g), Image.LANCZOS)
    tiles = []
    for gy in range(g):
        for gx in range(g):
            if (gx + .5 - g / 2) ** 2 + (gy + .5 - g / 2) ** 2 <= (g / 2) ** 2:
                r_, g_, b_ = small.getpixel((gx, gy))
                x, y = cx - ar + gx * cs, cy - ar + gy * cs
                tiles.append(f'<rect class="tl" x="{R(x)}" y="{R(y)}" width="{R(cs + .5)}" height="{R(cs + .5)}" '
                             f'fill="rgb({r_},{g_},{b_})" style="--dx:{rnd.randint(-260, 260)}px;--dy:{rnd.randint(-200, 200)}px;'
                             f'--r:{rnd.randint(-300, 300)}deg;animation-delay:{R(rnd.random() * .7)}s"/>')
    c.kf("asm", [(0, "transform:translate(var(--dx),var(--dy)) rotate(var(--r));opacity:0"), (26, "transform:none;opacity:1"),
                 (46, "transform:none;opacity:1"), (54, "transform:none;opacity:0"), (86, "transform:none;opacity:0"),
                 (90, "transform:none;opacity:1"), (100, "transform:translate(var(--dx),var(--dy)) rotate(var(--r));opacity:0")])
    c.kf("phot", [(0, "opacity:0"), (40, "opacity:0"), (50, "opacity:1"), (84, "opacity:1"), (92, "opacity:0"), (100, "opacity:0")])
    c.kf("scn", [(0, "transform:translateY(-30px);opacity:0"), (50, "transform:translateY(-30px);opacity:0"), (51, "opacity:.9"),
                 (62, "transform:translateY(190px);opacity:.9"), (63, "opacity:0"), (100, "opacity:0")])
    c.kf("spin", [(0, "transform:rotate(0)"), (100, "transform:rotate(360deg)")])
    c.kf("spinr", [(0, "transform:rotate(0)"), (100, "transform:rotate(-360deg)")])
    c.kf("bar", [(0, "stroke-dashoffset:var(--l)"), (30, "stroke-dashoffset:var(--l)"), (46, "stroke-dashoffset:0"),
                 (86, "stroke-dashoffset:0"), (94, "stroke-dashoffset:var(--l)"), (100, "stroke-dashoffset:var(--l)")])
    c.kf("pulse", [(0, "opacity:1"), (50, "opacity:.35"), (100, "opacity:1")])
    c.css.append(".tl{transform-box:fill-box;transform-origin:center;animation:asm 14s ease-in-out infinite}"
                 ".ph{animation:phot 14s ease-in-out infinite}.sc{animation:scn 14s ease-in-out infinite}"
                 f".ringg{{transform-origin:{cx}px {cy}px;animation:spin 12s linear infinite}}"
                 f".orb{{transform-origin:{cx}px {cy}px;animation:spin 46s linear infinite}}"
                 ".orbl{animation:spinr 46s linear infinite}.dot{animation:pulse 2s ease-in-out infinite}")
    c.reduce.append(".tiles,.sc{display:none}")
    # halo bars (weekly sums)
    weeks = []
    for i in range(0, len(D["days"]), 7):
        weeks.append(sum(v for _, v in D["days"][i:i + 7]))
    weeks = weeks[-52:]; weeks = [0] * (52 - len(weeks)) + weeks
    mx = max(weeks) or 1
    bars = []
    for i, v in enumerate(weeks):
        a = math.radians(i * 360 / 52 - 90)
        L = 5 + 30 * (v / mx)
        r0, r1 = ar + 14, ar + 14 + L
        lvl = 0 if v == 0 else 1 + min(4, int(4 * v / mx))
        bars.append(f'<line x1="{R(cx + r0 * math.cos(a))}" y1="{R(cy + r0 * math.sin(a))}" x2="{R(cx + r1 * math.cos(a))}" '
                    f'y2="{R(cy + r1 * math.sin(a))}" stroke="{HEAT[lvl] if lvl else "#2a2d33"}" stroke-width="4" stroke-linecap="round" '
                    f'style="--l:{R(L)};stroke-dasharray:{R(L)};animation:bar 14s ease-in-out infinite;animation-delay:{R(i * .03)}s"/>')
    c.add("".join(bars))
    c.add(f'<g class="ringg"><circle cx="{cx}" cy="{cy}" r="{ar + 6}" fill="none" stroke="url(#ring)" stroke-width="3" stroke-dasharray="360 200" stroke-linecap="round"/></g>')
    c.add(f'<circle cx="{cx}" cy="{cy}" r="{ar + 52}" fill="none" stroke="{C["bd"]}" stroke-dasharray="3 7"/>')
    # photo, tiles, scan
    c.add(f'<g clip-path="url(#avc)"><circle cx="{cx}" cy="{cy}" r="{ar}" fill="#1a1c20"/>'
          f'<image class="ph" href="{photo}" x="{cx - ar}" y="{cy - ar}" width="{2 * ar}" height="{2 * ar}" />'
          f'<g class="tiles">{"".join(tiles)}</g>'
          f'<rect class="sc" x="{cx - ar}" y="{cy - ar}" width="{2 * ar}" height="22" fill="url(#scan)" opacity="0"/></g>')
    if STATIC:  # photo only
        pass
    # orbit logos
    lg = []
    for i, nme in enumerate(CFG["header_logos"]):
        a = 2 * math.pi * i / len(CFG["header_logos"])
        x, y = cx + (ar + 52) * math.cos(a), cy + (ar + 52) * math.sin(a)
        lg.append(f'<g transform="translate({R(x)} {R(y)})"><g class="orbl"><circle r="16" fill="{C["pan"]}" stroke="{C["bd"]}"/>'
                  f'{icon(c, nme, 0, 0, 17)}</g></g>')
    c.add(f'<g class="orb">{"".join(lg)}</g>')
    # status bubble
    sw = tw(CFG["status"], 12, "m") + 34
    c.add(f'<g transform="translate({cx - sw / 2} {cy + ar + 30})"><rect width="{R(sw)}" height="26" rx="13" fill="{C["pan"]}" stroke="{C["bd"]}"/>'
          f'<circle class="dot" cx="14" cy="13" r="4" fill="{C["sg"]}"/>{c.t(26, 17, CFG["status"], 12, C["tx"], "m")}</g>')
    # right column
    X = 440
    c.add(c.t(X, 66, "~/github", 15, C["mu"], "m") + c.t(X + tw("~/github ", 15, "m"), 66, "$", 15, C["tg"], "m") +
          c.t(X + tw("~/github $ ", 15, "m"), 66, "whoami", 15, C["tx"], "m"))
    c.add(c.t(X, 140, D["name"], 70, C["tx"], "b8"))
    roles = CFG["roles"]
    fs = 26
    n = len(roles)
    for i, role in enumerate(roles):
        Wd = tw(role, fs, "m"); N = len(role); s0 = i * 100 / n; sl = 100 / n
        if STATIC and i: continue
        txt = c.t(X, 190, role, fs, C["sg"], "m")
        cover = f'<rect x="{X - 2}" y="166" width="{R(Wd + 8)}" height="32" fill="{C["bg"]}"/>'
        cur = f'<rect class="blink" x="{X}" y="166" width="14" height="30" fill="{C["tg"]}"/>'
        if STATIC:
            c.add(txt + f'<rect x="{R(X + Wd + 4)}" y="166" width="14" height="30" fill="{C["tg"]}"/>'); continue
        c.kf(f"rg{i}", [(0, "opacity:0"), (max(s0 - .01, 0), "opacity:0"), (s0, "opacity:1"), (s0 + sl - 2, "opacity:1"),
                        (s0 + sl - 1, "opacity:0"), (100, "opacity:0")] if i else
             [(0, "opacity:1"), (sl - 2, "opacity:1"), (sl - 1, "opacity:0"), (99.9, "opacity:0"), (100, "opacity:1")])
        c.kf(f"cv{i}", [(0, "transform:translateX(0)"), (s0, "transform:translateX(0);animation-timing-function:steps(%d,end)" % N),
                        (s0 + sl * .42, f"transform:translateX({R(Wd + 6)}px)"), (100, f"transform:translateX({R(Wd + 6)}px)")] if i else
             [(0, "transform:translateX(0);animation-timing-function:steps(%d,end)" % N), (sl * .42, f"transform:translateX({R(Wd + 6)}px)"),
              (99.9, f"transform:translateX({R(Wd + 6)}px)"), (100, "transform:translateX(0)")])
        c.add(f'<g class="tw{i}" style="animation:rg{i} {n * 4}s linear infinite">{txt}<g class="cvg" style="animation:cv{i} {n * 4}s linear infinite">{cover}{cur}</g></g>')
    c.kf("blink", [(0, "opacity:1"), (49, "opacity:1"), (50, "opacity:0"), (100, "opacity:0")])
    c.css.append(".blink{animation:blink 1s steps(1) infinite}")
    c.reduce.append(".tw1,.tw2,.tw3,.cvg{display:none}")
    # info lines
    pin = '<path d="M8 1.5a4.5 4.5 0 0 0-4.5 4.5c0 3.2 4.5 8 4.5 8s4.5-4.8 4.5-8A4.5 4.5 0 0 0 8 1.5z"/><circle cx="8" cy="6" r="1.6"/>'
    cap = '<path d="M1 6l7-3.5L15 6l-7 3.5zM4 8v3c0 1 2 2 4 2s4-1 4-2V8"/>'
    book = '<path d="M2 3h4a2 2 0 0 1 2 2v8a2 2 0 0 0-2-2H2zM14 3h-4a2 2 0 0 0-2 2v8a2 2 0 0 1 2-2h4z"/>'
    for i, (ic_, tx_, col) in enumerate([(pin, CFG["location"], C["tg"]), (cap, CFG["college"], C["bu"]), (book, "Learning: " + CFG["learning"], C["sg"])]):
        y = 234 + i * 28
        c.add(f'<g transform="translate({X} {y - 14}) scale(1.1)" fill="none" stroke="{col}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">{ic_}</g>'
              + c.t(X + 28, y, tx_, 16, C["tx"], "b5"))
    # stat chips
    chips = [("followers", D["followers"]), ("stars", D["stars"]), ("repos", D["repos"]),
             ("contributions / yr", sum(v for _, v in D["days"]))]
    x = X
    for lab, val in chips:
        w = tw(fmt(val), 20, "b8") + tw(lab, 11, "m") + 38
        c.add(f'<rect x="{R(x)}" y="298" width="{R(w)}" height="38" rx="10" fill="{C["pan"]}" stroke="{C["bd"]}"/>'
              + c.t(x + 14, 322, fmt(val), 20, C["tg"], "b8") + c.t(x + 14 + tw(fmt(val) + " ", 20, "b8"), 322, lab, 11, C["mu"], "m"))
        x += w + 10
    return c


# ───────────────────────── CARD 2: about (chat) ─────────────────────────
def card_about(D, av):
    W, H = 1280, 520
    c = Card(W, H)
    ph = av.resize((80, 80), Image.LANCZOS); b = io.BytesIO(); ph.save(b, "JPEG", quality=80)
    photo = "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()
    c.d('<clipPath id="mav"><circle cx="46" cy="40" r="22"/></clipPath>')
    c.add(f'<image href="{photo}" x="24" y="18" width="44" height="44" clip-path="url(#mav)"/>'
          f'<circle cx="46" cy="40" r="22" fill="none" stroke="{C["bd"]}"/><circle cx="62" cy="56" r="6" fill="{C["sg"]}" stroke="{C["bg"]}" stroke-width="2"/>'
          + c.t(82, 36, D["name"], 19, C["tx"], "b7") + c.t(82, 56, "online · usually replies in a commit", 12, C["sg"], "m")
          + f'<line x1="0" x2="{W}" y1="80" y2="80" stroke="{C["bd"]}"/>')
    msgs = [("Who are you?", f"I'm {D['name']}, a backend developer from Kanpur."),
            ("What do you build?", "Django + DRF APIs with AI (Groq, OpenRouter) wired in."),
            ("Where do you study?", "BCA at Integral University, 2024-2027."),
            ("What's next on your list?", "DSA, FastAPI, Docker, PostgreSQL and system design.")]
    flat = []
    for q, a in msgs: flat += [(0, q), (1, a)]
    L = 24.0; slot = 2.4
    c.kf("bnc", [(0, "transform:translateY(0)"), (30, "transform:translateY(-5px)"), (60, "transform:translateY(0)"), (100, "transform:translateY(0)")])
    c.css.append(".dt{animation:bnc .7s ease-in-out infinite}")
    c.reduce.append(".dots{display:none}")
    for k, (side, text) in enumerate(flat):
        y = 100 + k * 50
        w = tw(text, 15, "b5") + 32
        x = 32 if side == 0 else W - 32 - w
        fill, col = (C["bd"], C["tx"]) if side == 0 else (C["tg"], C["ink"])
        t0 = 1.0 + k * slot
        pct = lambda t: t * 100 / L
        c.kf(f"bb{k}", [(0, "opacity:0;transform:translateY(8px) scale(.96)"), (pct(t0) - .01, "opacity:0;transform:translateY(8px) scale(.96)"),
                        (pct(t0) + .6, "opacity:1;transform:none"), (pct(L - 2.2), "opacity:1;transform:none"), (pct(L - 1.5), "opacity:0;transform:none"), (100, "opacity:0")])
        c.kf(f"dd{k}", [(0, "opacity:0"), (pct(t0 - 1.0), "opacity:0"), (pct(t0 - .95), "opacity:1"), (pct(t0 - .05), "opacity:1"), (pct(t0), "opacity:0"), (100, "opacity:0")])
        c.add(f'<g style="animation:bb{k} {L}s ease-out infinite;transform-box:fill-box;transform-origin:{"left" if side == 0 else "right"} center">'
              f'<rect x="{R(x)}" y="{y}" width="{R(w)}" height="38" rx="19" fill="{fill}"/>{c.t(x + 16, y + 25, text, 15, col, "b5")}</g>')
        dots = "".join(f'<circle class="dt" cx="{R(x + 20 + j * 14)}" cy="{y + 19}" r="3.5" fill="{C["mu"]}" style="animation-delay:{j * .12}s"/>' for j in range(3))
        c.add(f'<g class="dots" style="animation:dd{k} {L}s linear infinite" opacity="{0 if not STATIC else 0}"><rect x="{R(x)}" y="{y}" width="64" height="38" rx="19" fill="{C["bd"]}"/>{dots}</g>')
    if STATIC:
        c.body = [b_ for b_ in c.body if 'class="dots"' not in b_]
    return c


# ───────────────────────── CARD 3: tech stack ─────────────────────────
def card_stack(D):
    W, H = 1280, 370
    c = Card(W, H)
    c.d('<radialGradient id="ball" cx=".35" cy=".3" r=".8"><stop offset="0" stop-color="#fff"/><stop offset=".6" stop-color="#E4DDD1"/><stop offset="1" stop-color="#B7AD9E"/></radialGradient>'
        '<radialGradient id="gloss" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#fff" stop-opacity=".9"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>')
    c.add(c.t(36, 52, "Tech Stack", 26, C["tx"], "b8") + c.t(36, 76, "what I actually ship with", 12, C["mu"], "m"))
    cols = [C["tg"], C["sg"], C["bu"]]
    T = 26.0; rr = 25
    for ri, (title, names) in enumerate(CFG["stack"].items()):
        cxr = 213 + ri * 427; cyr = 232; rx, ry = 170, 52; tilt = [-10, 8, -6][ri]; dr = [1, -1, 1][ri]
        c.add(c.t(cxr, 112, title, 12, cols[ri], "m", "middle"))
        back = f'M{cxr - rx},{cyr} A{rx},{ry} 0 0 1 {cxr + rx},{cyr}'
        front = f'M{cxr - rx},{cyr} A{rx},{ry} 0 0 0 {cxr + rx},{cyr}'
        c.add(f'<g transform="rotate({tilt} {cxr} {cyr})"><path d="{back}" fill="none" stroke="{C["bd"]}" stroke-width="2"/>')
        n = len(names)
        items = []
        for i, nm in enumerate(names):
            ph = 2 * math.pi * i / n
            ic_ = ICONS.get(nm)
            if not ic_: continue
            col = ic_["c"]
            if lum(col) > .75: col = shade(col, .55)
            # phase angle: dr=1 -> clockwise (y = sin), dr=-1 -> y = -sin
            x0 = cxr + rx * math.cos(ph); y0 = cyr + dr * ry * math.sin(ph)
            depth = math.sin(ph) * dr  # >0 front
            sc0 = .82 + .28 * (depth + 1) / 2; op0 = .55 + .45 * (depth + 1) / 2
            ball = (f'<ellipse cx="2" cy="{rr + 4}" rx="{rr * .8}" ry="5" fill="#000" opacity=".35"/>'
                    f'<circle r="{rr}" fill="url(#ball)" stroke="#9a907f" stroke-width="1.2"/>'
                    f'<ellipse cx="-7" cy="-9" rx="9" ry="6" fill="url(#gloss)"/>'
                    f'<path d="{ic_["p"]}" fill="{col}" transform="translate(-12 -12) scale(1)"/>')
            if STATIC:
                items.append(f'<g transform="translate({R(x0)} {R(y0)}) scale({R(sc0)})" opacity="{R(op0)}">{ball}</g>')
            else:
                off = -(i * T / n)
                sweep = 1 if dr == 1 else 0
                path = f'M{cxr + rx},{cyr} A{rx},{ry} 0 1,{sweep} {cxr - rx},{cyr} A{rx},{ry} 0 1,{sweep} {cxr + rx},{cyr}'
                # we need start at phase ph: use negative begin = -(ph/2pi*T)
                beg = -(ph / (2 * math.pi)) * T
                ks = 12
                sv = ";".join(R(.82 + .28 * (math.sin(2 * math.pi * k / ks) * dr + 1) / 2) for k in range(ks + 1))
                ov = ";".join(R(.55 + .45 * (math.sin(2 * math.pi * k / ks) * dr + 1) / 2) for k in range(ks + 1))
                items.append(f'<g><animateMotion dur="{T}s" repeatCount="indefinite" begin="{R(beg)}s" path="{path}"/>'
                             f'<g><animateTransform attributeName="transform" type="scale" dur="{T}s" repeatCount="indefinite" begin="{R(beg)}s" values="{sv}"/>'
                             f'<animate attributeName="opacity" dur="{T}s" repeatCount="indefinite" begin="{R(beg)}s" values="{ov}"/>{ball}</g></g>')
        c.add("".join(items))
        c.add(f'<path d="{front}" fill="none" stroke="{cols[ri]}" stroke-opacity=".55" stroke-width="2"/></g>')
    return c


# ───────────────────────── CARD 4a: github stats (iso bars + rank coin) ─────────────────────────
def iso_faces(cx, cy, h, a=19, b=11):
    left = f"M{cx - a},{cy} L{cx},{cy + b} L{cx},{cy + b - h} L{cx - a},{cy - h}Z"
    right = f"M{cx},{cy + b} L{cx + a},{cy} L{cx + a},{cy - h} L{cx},{cy + b - h}Z"
    top = f"M{cx},{cy - b - h} L{cx + a},{cy - h} L{cx},{cy + b - h} L{cx - a},{cy - h}Z"
    return left, right, top


def card_stats(D):
    W, H = 630, 340
    c = Card(W, H)
    c.add(c.t(28, 44, "GitHub Stats", 22, C["tx"], "b8") + c.t(28, 64, "log-scaled · live from the API", 11, C["mu"], "m"))
    stats = [("Commits", D["commits"]), ("PRs", D["prs"]), ("Issues", D["issues"]),
             ("Stars", D["stars"]), ("Followers", D["followers"]), ("Repos", D["repos"])]
    base_y = 250
    c.add(f'<path d="M30,{base_y + 4} L{30 + 195},{base_y + 4 - 0} L{30 + 395},{base_y + 4 + 40} L{30 + 200},{base_y + 4 + 40}Z" fill="none"/>')
    c.add(f'<path d="M40,{base_y + 10} L400,{base_y + 10} L430,{base_y + 34} L10,{base_y + 34}Z" fill="#14161a" stroke="{C["bd"]}"/>')
    for i, (lab, v) in enumerate(stats):
        cx = 76 + i * 58
        h = 8 + 130 * min(1, math.log10(1 + v) / 3.3)
        col = ACC[i % 4]
        l0, r0, t0 = iso_faces(cx, base_y, 1)
        l1, r1, t1 = iso_faces(cx, base_y, h)
        fills = (shade(col, .72), shade(col, .52), col)
        dur = "8s"
        def an(d0, d1):
            return smil(f'<animate attributeName="d" dur="{dur}" repeatCount="indefinite" values="{d0};{d1};{d1};{d0}" keyTimes="0;.2;.9;1" '
                        f'calcMode="spline" keySplines=".2 .8 .2 1;0 0 1 1;.5 0 .8 .4" begin="{R(i * .12)}s"/>')
        c.add(f'<path d="{l1}" fill="{fills[0]}">{an(l0, l1)}</path><path d="{r1}" fill="{fills[1]}">{an(r0, r1)}</path>'
              f'<path d="{t1}" fill="{fills[2]}">{an(t0, t1)}</path>')
        ty0, ty1 = base_y - 11 - 1 - 8, base_y - 11 - h - 8
        c.add(c.t(cx, ty1, fmt(v), 13, C["tx"], "b7", "middle",
                  extra="" if STATIC else "") .replace("</text>", smil(
            f'<animate attributeName="y" dur="{dur}" repeatCount="indefinite" values="{R(ty0)};{R(ty1)};{R(ty1)};{R(ty0)}" keyTimes="0;.2;.9;1" begin="{R(i * .12)}s"/>') + "</text>"))
        c.add(c.t(cx, base_y + 30, lab, 9.5, C["mu"], "m", "middle"))
    g, sc = rank_of(D)
    gx, gy = 520, 160
    c.d('<radialGradient id="gold" cx=".35" cy=".3" r=".9"><stop offset="0" stop-color="#FFF3B0"/><stop offset=".55" stop-color="#F0BE2E"/><stop offset="1" stop-color="#9A6A0E"/></radialGradient>')
    face = lambda inner: (f'<circle r="58" fill="#6b4a0b"/><circle r="55" fill="url(#gold)" stroke="#FFE27A" stroke-width="2"/>'
                          f'<circle r="43" fill="none" stroke="#9A6A0E" stroke-width="2" stroke-dasharray="2 4"/>{inner}')
    front = face(c.t(0, 18, g, 52, "#5a3d05", "b8", "middle") + c.t(0, 18 - 1.5, g, 52, "#FFF3B0", "b8", "middle", 'opacity=".55"'))
    back = face(c.t(0, -2, "RANK", 18, "#5a3d05", "b8", "middle") + c.t(0, 20, f"{int(sc)} pts", 13, "#5a3d05", "m", "middle"))
    c.kf("flipA", [(0, "transform:scaleX(1)"), (40, "transform:scaleX(1)"), (46, "transform:scaleX(0)"), (92, "transform:scaleX(0)"), (98, "transform:scaleX(1)"), (100, "transform:scaleX(1)")])
    c.kf("flipB", [(0, "transform:scaleX(0)"), (40, "transform:scaleX(0)"), (46, "transform:scaleX(0)"), (47, "transform:scaleX(0)"), (52, "transform:scaleX(1)"), (86, "transform:scaleX(1)"), (92, "transform:scaleX(0)"), (100, "transform:scaleX(0)")])
    c.kf("flt", [(0, "transform:translateY(0)"), (50, "transform:translateY(-6px)"), (100, "transform:translateY(0)")])
    c.css.append(".fa{animation:flipA 12s ease-in-out infinite}.fb{animation:flipB 12s ease-in-out infinite}.fl{animation:flt 4s ease-in-out infinite}"
                 ".fa,.fb{transform-box:view-box;transform-origin:0 0}")
    c.reduce.append(".fb{display:none}")
    c.add(f'<ellipse cx="{gx}" cy="{gy + 86}" rx="46" ry="9" fill="#000" opacity=".4"/>'
          f'<g class="fl"><g transform="translate({gx} {gy})"><g class="fa">{front}</g><g class="fb">{back}</g></g></g>')
    return c


# ───────────────────────── CARD 4b: languages (3D donut) ─────────────────────────
def card_langs(D):
    W, H = 630, 340
    c = Card(W, H)
    c.add(c.t(28, 44, "Most Used Languages", 22, C["tx"], "b8") + c.t(28, 64, "by bytes · public repos", 11, C["mu"], "m"))
    cx, cy, rx, ry, rxi, ryi, T = 175, 168, 118, 54, 62, 28, 20
    langs = D["langs"][:6]
    tot = sum(l[1] for l in langs) or 1
    a = -math.pi / 2
    sl = []
    for nm, pc, col in langs:
        da = 2 * math.pi * pc / tot
        sl.append((nm, pc * 100 / tot, col, a, a + da)); a += da
    P = lambda ang, rxx, ryy, dy=0: (cx + rxx * math.cos(ang), cy + ryy * math.sin(ang) + dy)
    def arc(a0, a1, rxx, ryy, dy=0, n=None):
        n = n or max(2, int(abs(a1 - a0) / .12) + 1)
        return [P(a0 + (a1 - a0) * k / n, rxx, ryy, dy) for k in range(n + 1)]
    pts = lambda L: " ".join(f"{R(x)},{R(y)}" for x, y in L)
    L1, L2, L3 = [], [], []
    for i, (nm, pc, col, a0, a1) in enumerate(sl):
        gap = .012
        a0g, a1g = a0 + gap, a1 - gap
        if a1g <= a0g: continue
        # inner back wall (angles with sin<0)
        seg = [(x, y) for x, y in []]
        def clipped(f):  # returns angle subranges where f(sin) holds
            out, n = [], 40; cur = None
            for k in range(n + 1):
                an = a0g + (a1g - a0g) * k / n
                ok = f(math.sin(an))
                if ok and cur is None: cur = [an, an]
                elif ok: cur[1] = an
                elif cur: out.append(cur); cur = None
            if cur: out.append(cur)
            return out
        wi = "".join(f'<polygon points="{pts(arc(s0, s1, rxi, ryi) + arc(s1, s0, rxi, ryi, T))}" fill="{shade(col, .42)}"/>'
                     for s0, s1 in clipped(lambda s_: s_ < 0))
        wo = "".join(f'<polygon points="{pts(arc(s0, s1, rx, ry) + arc(s1, s0, rx, ry, T))}" fill="{shade(col, .66)}"/>'
                     for s0, s1 in clipped(lambda s_: s_ >= 0))
        tp = f'<polygon points="{pts(arc(a0g, a1g, rx, ry) + arc(a1g, a0g, rxi, ryi))}" fill="{col}" stroke="{shade(col, .8)}" stroke-width=".8"/>'
        L1.append((i, wi)); L2.append((i, wo)); L3.append((i, tp))
        top = i == 0
        name = f"sl{'T' if top else ''}"
    # animation keyframes
    c.kf("slN", [(0, "opacity:0;transform:translateY(16px)"), (7, "opacity:1;transform:translateY(0)"), (93, "opacity:1;transform:translateY(0)"), (99, "opacity:0;transform:translateY(0)"), (100, "opacity:0")])
    c.kf("slT", [(0, "opacity:0;transform:translateY(16px)"), (7, "opacity:1;transform:translateY(0)"), (30, "transform:translateY(0)"), (42, "transform:translateY(-14px)"),
                 (68, "transform:translateY(-14px)"), (80, "transform:translateY(0)"), (93, "opacity:1;transform:translateY(0)"), (99, "opacity:0"), (100, "opacity:0")])
    for layer in (L1, L2, L3):
        for i, s in layer:
            cls = "slT" if i == 0 else "slN"
            st = "" if STATIC else f' style="animation:{cls} 12s ease-in-out infinite;animation-delay:{R(i * .18)}s"'
            if STATIC and i == 0: st = ' transform="translate(0 -14)"'
            c.add(f"<g{st}>{s}</g>")
    # hub text
    nm0, pc0 = langs[0][0], sl[0][1]
    c.add(c.t(cx, cy + 4, f"{pc0:.0f}%", 24, C["tx"], "b8", "middle") + c.t(cx, cy + 22, nm0, 10, C["mu"], "m", "middle"))
    c.add(f'<ellipse cx="{cx}" cy="{cy + T + 38}" rx="{rx - 10}" ry="10" fill="#000" opacity=".3"/>')
    # legend
    for i, (nm, pc, col, _, _) in enumerate(sl):
        y = 112 + i * 34
        c.add(f'<rect x="350" y="{y - 12}" width="14" height="14" rx="4" fill="{col}"/>' + c.t(374, y, nm, 15, C["tx"], "b7") +
              c.t(W - 32, y, f"{pc:.1f}%", 14, C["mu"], "m", "end") +
              f'<rect x="374" y="{y + 8}" width="{W - 32 - 374}" height="4" rx="2" fill="{C["bd"]}"/><rect x="374" y="{y + 8}" width="{R((W - 32 - 374) * pc / 100)}" height="4" rx="2" fill="{col}"/>')
    return c


# ───────────────────────── CARD 5: streak ─────────────────────────
def card_streak(D):
    W, H = 1280, 250
    c = Card(W, H)
    cur, (cs, ce), best, (bs, be) = streaks(D["days"])
    total = sum(v for _, v in D["days"])
    d0, d1 = D["days"][0][0], D["days"][-1][0]
    cols = [213, 640, 1067]
    for x in (426, 853):
        c.add(f'<line x1="{x}" x2="{x}" y1="40" y2="{H - 40}" stroke="{C["bd"]}"/>')
    # total
    c.add(c.t(cols[0], 125, fmt(total), 56, C["tg"], "b8", "middle") + c.t(cols[0], 160, "Total Contributions", 17, C["tx"], "b7", "middle")
          + c.t(cols[0], 186, f"{dshort(d0)} - Present", 12, C["mu"], "m", "middle"))
    # current streak w/ ring + flame
    r = 66; circ = 2 * math.pi * r
    prog = min(1, cur / best) if best else 0
    c.kf("ringp", [(0, f"stroke-dashoffset:{R(circ)}"), (30, f"stroke-dashoffset:{R(circ * (1 - prog))}"), (90, f"stroke-dashoffset:{R(circ * (1 - prog))}"), (100, f"stroke-dashoffset:{R(circ)}")])
    c.kf("flame", [(0, "transform:scale(1,1)"), (25, "transform:scale(.96,1.07)"), (50, "transform:scale(1.04,.96)"), (75, "transform:scale(.97,1.05)"), (100, "transform:scale(1,1)")])
    c.css.append(f".rg{{animation:ringp 9s ease-in-out infinite}}"
                 f".fm{{transform-box:fill-box;transform-origin:50% 100%;animation:flame 1.4s ease-in-out infinite}}")
    c.d(f'<linearGradient id="fl" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{C["tg"]}"/><stop offset="1" stop-color="{C["bu"]}"/></linearGradient>')
    alive = cur > 0
    c.add(f'<circle cx="{cols[1]}" cy="108" r="{r}" fill="none" stroke="{C["bd"]}" stroke-width="9"/>'
          f'<circle class="rg" cx="{cols[1]}" cy="108" r="{r}" fill="none" stroke="{C["tg"]}" stroke-width="9" stroke-linecap="round" '
          f'transform="rotate(-90 {cols[1]} 108)" stroke-dasharray="{R(circ)}" stroke-dashoffset="{R(circ * (1 - prog))}"/>')
    fx, fy = cols[1], 80
    c.add(f'<g transform="translate({fx} {fy}) scale(.78)" opacity="{1 if alive else .45}"><g class="fm"><path d="M0,-22 C9,-9 20,-4 20,10 A20,20 0 0 1 -20,10 C-20,0 -11,-4 -7,-14 C-3,-8 -2,-14 0,-22Z" fill="url(#fl)"/>'
          f'<path d="M0,-2 C5,5 10,8 10,14 A10,10 0 0 1 -10,14 C-10,9 -5,6 0,-2Z" fill="{C["bg"]}" opacity=".35"/></g></g>')
    c.add(c.t(cols[1], 144, str(cur), 44, C["tx"], "b8", "middle") + c.t(cols[1], 213, "Current Streak", 17, C["tx"], "b7", "middle")
          + c.t(cols[1], 234, f"{dshort(cs)} - {dshort(ce)}" if cur else "no active streak, commit today", 12, C["mu"], "m", "middle"))
    c.add(c.t(cols[2], 125, str(best), 56, C["sg"], "b8", "middle") + c.t(cols[2], 160, "Longest Streak", 17, C["tx"], "b7", "middle")
          + c.t(cols[2], 186, f"{dshort(bs)} - {dshort(be)}" if best else "-", 12, C["mu"], "m", "middle"))
    return c


# ───────────────────────── CARD 6: contribution tetris ─────────────────────────
def card_tetris(D):
    W, H = 1280, 350
    c = Card(W, H)
    days = D["days"]
    first_dow = (days[0][0].weekday() + 1) % 7  # Sunday=0
    ncols = math.ceil((len(days) + first_dow) / 7)
    X0, Y0, P, S = 84, 134, 22, 18
    mx = max(v for _, v in days) or 1
    lvl = lambda v: 0 if v == 0 else 1 + min(4, int(4 * (v - 1) / max(mx - 1, 1) + .0001))
    cells = []
    for i, (d, v) in enumerate(days):
        j = i + first_dow
        cells.append((j // 7, j % 7, d, v))
    L = 16.0
    pc = lambda t: t * 100 / L
    peak = max(cells, key=lambda z: z[3])
    # per-column drop keyframes
    for col in range(ncols):
        t0 = 1.0 + col * .13
        c.kf(f"dc{col}", [(0, "opacity:0;transform:translateY(-150px) scale(1)"), (pc(t0) - .01, "opacity:0;transform:translateY(-150px) scale(1)"),
                          (pc(t0) + .1, "opacity:1;transform:translateY(-150px) scale(1)"), (pc(t0 + .42), "opacity:1;transform:translateY(0) scale(1)"),
                          (pc(t0 + .62), "transform:translateY(-9px) scale(1)"), (pc(t0 + .8), "transform:translateY(0) scale(1)"),
                          (pc(12.6), "opacity:1;transform:translateY(0) scale(1)"), (pc(13.0), "opacity:1;transform:scale(1.35)"),
                          (pc(13.5), "opacity:0;transform:scale(0)"), (100, "opacity:0;transform:scale(0)")])
    c.css.append(".ce{transform-box:fill-box;transform-origin:center}")
    ce = []
    for col, row, d, v in cells:
        st = "" if STATIC else f' style="animation:dc{col} {L}s cubic-bezier(.3,.7,.4,1) infinite;animation-delay:{R(row * .025)}s"'
        ce.append(f'<rect class="ce" x="{X0 + col * P}" y="{Y0 + row * P}" width="{S}" height="{S}" rx="4" fill="{HEAT[lvl(v)]}"{st}/>')
    c.add("".join(ce))
    # labels
    seen = -1
    for col, row, d, v in cells:
        if row == 0 and d.day <= 7 and d.month != seen and col < ncols - 1:
            seen = d.month; c.add(c.t(X0 + col * P, Y0 - 12, d.strftime("%b"), 11, C["mu"], "m"))
    for r_, nm in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        c.add(c.t(X0 - 12, Y0 + r_ * P + 13, nm, 10, C["mu"], "m", "end"))
    # legend
    lx = W - 40 - 5 * 24 - 120
    c.add(c.t(lx, H - 24, "Less", 11, C["mu"], "m", "end"))
    for k in range(5):
        c.add(f'<rect x="{lx + 10 + k * 24}" y="{H - 36}" width="16" height="16" rx="4" fill="{HEAT[k + 1 if k else 0]}"/>')
    c.add(c.t(lx + 10 + 5 * 24 + 4, H - 24, "More", 11, C["mu"], "m"))
    c.add(c.t(X0, H - 24, f"{sum(v for _, v in days):,} contributions in the last year", 12, C["tx"], "m"))
    # light sweep (masked by cells)
    c.d('<mask id="cm"><rect width="1280" height="350" fill="#000"/>' + "".join(
        f'<rect x="{X0 + col * P}" y="{Y0 + row * P}" width="{S}" height="{S}" rx="4" fill="#fff"/>' for col, row, d, v in cells) + '</mask>')
    c.d('<linearGradient id="sw" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".55"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    c.kf("swp", [(0, "transform:translateX(-200px)"), (pc(9.4), "transform:translateX(-200px)"), (pc(12.3), "transform:translateX(1300px)"), (100, "transform:translateX(1300px)")])
    c.css.append(".swp{animation:swp 16s linear infinite}")
    c.reduce.append(".swp,.crane,.tip{display:none}")
    if not STATIC:
        c.add(f'<g mask="url(#cm)"><rect class="swp" x="0" y="{Y0 - 4}" width="140" height="{7 * P + 8}" fill="url(#sw)"/></g>')
    # today pulse
    lc = cells[-1]
    tx, ty = X0 + lc[0] * P + S / 2, Y0 + lc[1] * P + S / 2
    c.kf("pls", [(0, "transform:scale(1);opacity:.9"), (70, "transform:scale(2);opacity:0"), (100, "transform:scale(2);opacity:0")])
    c.css.append(".pls{transform-box:fill-box;transform-origin:center;animation:pls 2s ease-out infinite}")
    c.add(f'<rect class="pls" x="{R(tx - S / 2)}" y="{R(ty - S / 2)}" width="{S}" height="{S}" rx="4" fill="none" stroke="{C["tg"]}" stroke-width="2"/>')
    # tooltip on busiest day
    if peak[3] > 0:
        px, py = X0 + peak[0] * P + S / 2, Y0 + peak[1] * P
        label = f"{peak[3]} contributions · {peak[2].strftime('%b %-d')}"
        wtp = tw(label, 11, "m") + 20
        tipx = min(max(px - wtp / 2, 20), W - wtp - 20)
        c.kf("tip", [(0, "opacity:0"), (pc(9.0), "opacity:0"), (pc(9.5), "opacity:1"), (pc(12.2), "opacity:1"), (pc(12.7), "opacity:0"), (100, "opacity:0")])
        c.css.append(".tip{animation:tip 16s linear infinite}")
        c.add(f'<g class="tip"><rect x="{R(tipx)}" y="{R(py - 36)}" width="{R(wtp)}" height="24" rx="8" fill="{C["tx"]}"/>'
              f'<path d="M{R(px - 5)},{R(py - 12)} L{R(px)},{R(py - 6)} L{R(px + 5)},{R(py - 12)}Z" fill="{C["tx"]}"/>' + c.t(tipx + 10, py - 20, label, 11, C["ink"], "m") + "</g>")
    # crane
    c.add(f'<line x1="{X0 - 10}" x2="{W - 30}" y1="30" y2="30" stroke="{C["bd"]}" stroke-width="4" stroke-linecap="round"/>'
          f'<rect x="{X0 - 16}" y="22" width="8" height="16" rx="2" fill="{C["bd"]}"/><rect x="{W - 34}" y="22" width="8" height="16" rx="2" fill="{C["bd"]}"/>')
    ax = X0 + S / 2
    last = (ncols - 1) * P
    t_a, t_b = 1.0, 1.0 + (ncols - 1) * .13
    c.kf("crn", [(0, "transform:translateX(0)"), (pc(t_a), "transform:translateX(0)"), (pc(t_b), f"transform:translateX({last}px)"),
                 (pc(t_b + .8), f"transform:translateX({last}px)"), (pc(12.2), "transform:translateX(0)"), (100, "transform:translateX(0)")])
    c.css.append(".crane{animation:crn 16s linear infinite}")
    c.add(f'<g class="crane"><g transform="translate({R(ax)} 0)"><rect x="-14" y="22" width="28" height="14" rx="4" fill="{C["bu"]}"/>'
          f'<circle cx="-7" cy="38" r="3" fill="{C["ink"]}"/><circle cx="7" cy="38" r="3" fill="{C["ink"]}"/>'
          f'<line x1="0" x2="0" y1="38" y2="82" stroke="{C["mu"]}" stroke-width="2"/>'
          f'<path d="M-12,82 L12,82 L12,88 L8,94 M-12,82 L-12,88 L-8,94" fill="none" stroke="{C["bu"]}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
          f'<rect x="-{S / 2}" y="92" width="{S}" height="{S}" rx="4" fill="{C["sg"]}"/></g></g>')
    return c


# ───────────────────────── CARD 7: 60-day isometric ribbon ─────────────────────────
def card_activity(D):
    W, H = 1280, 400
    c = Card(W, H)
    days = D["days"][-60:]
    n = len(days)
    vals = [v for _, v in days]
    mx = max(vals) or 1
    ax, ay, dx, dy = 17.5, 1.6, 12, -7
    ox, oy, hmax = 110, 262, 135
    base = lambda i: (ox + i * ax, oy + i * ay)
    top = lambda i: (base(i)[0], base(i)[1] - hmax * vals[i] / mx)
    c.add(c.t(36, 52, "Contribution Activity", 26, C["tx"], "b8") + c.t(36, 76, f"last {n} days · {sum(vals)} contributions", 12, C["mu"], "m"))
    # floor grid
    c.d(f'<linearGradient id="fr" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{C["tg"]}"/><stop offset="1" stop-color="{C["bu"]}"/></linearGradient>')
    c.kf("rise", [(0, "transform:translateY(26px);opacity:0"), (8, "transform:translateY(0);opacity:1"), (92, "transform:translateY(0);opacity:1"), (98, "transform:translateY(26px);opacity:0"), (100, "opacity:0")])
    c.kf("rib", [(0, "transform:translateY(40px);opacity:0"), (14, "transform:translateY(40px);opacity:0"), (26, "transform:translateY(0);opacity:1"), (92, "opacity:1;transform:translateY(0)"), (98, "opacity:0;transform:translateY(0)"), (100, "opacity:0")])
    c.css.append(".fg{animation:rise 12s ease-out infinite}.rb{animation:rib 12s cubic-bezier(.2,.8,.2,1) infinite}")
    D3 = 4
    g = []
    for k in range(0, n + 1, 5):
        x, y = base(k); g.append(f'<line x1="{R(x)}" y1="{R(y)}" x2="{R(x + dx * D3)}" y2="{R(y + dy * D3)}" stroke="{C["bd"]}"/>')
    for k in range(D3 + 1):
        x0, y0 = base(0); x1, y1 = base(n)
        g.append(f'<line x1="{R(x0 + dx * k)}" y1="{R(y0 + dy * k)}" x2="{R(x1 + dx * k)}" y2="{R(y1 + dy * k)}" stroke="{C["bd"]}"/>')
    c.add(f'<g class="fg">{"".join(g)}</g>')
    # ribbon
    q = []
    for i in range(n - 1):
        (x0, y0), (x1, y1) = top(i), top(i + 1)
        (b0x, b0y), (b1x, b1y) = base(i), base(i + 1)
        h = (vals[i] + vals[i + 1]) / 2 / mx
        roof = mix(C["bu"], C["tg"], min(1, h * 1.3))
        front = f'<polygon points="{R(b0x)},{R(b0y)} {R(b1x)},{R(b1y)} {R(x1)},{R(y1)} {R(x0)},{R(y0)}" fill="url(#fr)" fill-opacity=".92"/>'
        rf = (f'<polygon points="{R(x0)},{R(y0)} {R(x1)},{R(y1)} {R(x1 + dx)},{R(y1 + dy)} {R(x0 + dx)},{R(y0 + dy)}" fill="{roof}" '
              f'stroke="{shade(roof, .75)}" stroke-width=".6"/>')
        q.append(rf + front)
    # fix painter order: roofs behind later front faces is handled by ascending order
    c.add(f'<g class="rb">{"".join(q)}</g>')
    pk = max(range(n), key=lambda i: vals[i])
    path = "M" + " L".join(f"{R(top(i)[0])},{R(top(i)[1])}" for i in range(n))
    if not STATIC:
        c.add(f'<circle r="5" fill="{C["tx"]}" stroke="{C["tg"]}" stroke-width="2"><animateMotion dur="10s" repeatCount="indefinite" path="{path}" calcMode="linear"/></circle>')
    if vals[pk] > 0:
        px, py = top(pk)
        lab = f"peak {vals[pk]} · {days[pk][0].strftime('%b %-d')}"
        w = tw(lab, 12, "m") + 22
        c.add(f'<g><rect x="{R(px - w / 2 + dx / 2)}" y="{R(py - 48)}" width="{R(w)}" height="26" rx="9" fill="{C["tg"]}"/>'
              f'<path d="M{R(px + dx / 2 - 5)},{R(py - 23)} L{R(px + dx / 2)},{R(py - 15)} L{R(px + dx / 2 + 5)},{R(py - 23)}Z" fill="{C["tg"]}"/>'
              + c.t(px + dx / 2, py - 30, lab, 12, C["ink"], "m", "middle") + "</g>")
    for k in (0, n // 2, n - 1):
        x, y = base(k)
        c.add(c.t(x, y + 36, days[k][0].strftime("%b %-d"), 11, C["mu"], "m", "middle"))
    return c


# ───────────────────────── CARD 8: trophy cabinet ─────────────────────────
TIERS = [("Unranked", ["#9aa0a6", "#5b6068"], "-"), ("Bronze", ["#F2B27A", "#8a4b1d"], "B"),
         ("Silver", ["#F4F6F8", "#7d8791"], "S"), ("Gold", ["#FFF0A8", "#A5760E"], "G")]


def card_trophies(D):
    W, H = 1280, 432
    c = Card(W, H)
    yrs = max(0, (dt.date.today() - D["created"]).days // 365)
    items = [("Commits", D["commits"], (50, 200, 500)), ("Stars", D["stars"], (5, 25, 100)), ("Pull Requests", D["prs"], (5, 25, 100)),
             ("Repos", D["repos"], (5, 15, 30)), ("Followers", D["followers"], (5, 25, 100)), ("Issues", D["issues"], (3, 15, 50)),
             ("Years", yrs, (1, 3, 5))]
    c.add(c.t(36, 50, "Trophy Cabinet", 26, C["tx"], "b8") + c.t(36, 74, "auto-ranked from live stats", 12, C["mu"], "m"))
    c.kf("flt", [(0, "transform:translateY(0)"), (50, "transform:translateY(-7px)"), (100, "transform:translateY(0)")])
    c.kf("spot", [(0, "opacity:.55"), (50, "opacity:1"), (100, "opacity:.55")])
    c.css.append(".tf{animation:flt 4s ease-in-out infinite}.sp{animation:spot 4s ease-in-out infinite}")
    c.d('<linearGradient id="beam" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".28"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    cw = (W - 60) / 7
    for i, (lab, val, th) in enumerate(items):
        tier = sum(1 for t in th if val >= t)
        tn, (hi, lo), ini = TIERS[tier]
        cx = 30 + cw * i + cw / 2
        gid = f"mt{i}"
        c.d(f'<linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="0" spreadMethod="reflect"><stop offset="0" stop-color="{lo}"/><stop offset=".28" stop-color="{hi}"/>'
            f'<stop offset=".5" stop-color="{mix(hi, lo, .35)}"/><stop offset=".78" stop-color="{lo}"/><stop offset="1" stop-color="{shade(lo, .8)}"/>'
            + smil(f'<animateTransform attributeName="gradientTransform" type="translate" values="-.45 0;.45 0;-.45 0" dur="{6 + i * .4}s" repeatCount="indefinite"/>') + '</linearGradient>')
        top_y, ped_y = 110, 268
        c.add(f'<g class="sp" style="animation-delay:{R(i * .3)}s"><polygon points="{R(cx - 14)},96 {R(cx + 14)},96 {R(cx + 62)},{ped_y} {R(cx - 62)},{ped_y}" fill="url(#beam)"/></g>')
        # pedestal (iso box)
        a, b, ph = 46, 14, 40
        c.add(f'<path d="M{cx - a},{ped_y} L{cx},{ped_y + b} L{cx},{ped_y + b + ph} L{cx - a},{ped_y + ph}Z" fill="#1d2025"/>'
              f'<path d="M{cx},{ped_y + b} L{cx + a},{ped_y} L{cx + a},{ped_y + ph} L{cx},{ped_y + b + ph}Z" fill="#14161a"/>'
              f'<path d="M{cx},{ped_y - b} L{cx + a},{ped_y} L{cx},{ped_y + b} L{cx - a},{ped_y}Z" fill="#2a2e35" stroke="{C["bd"]}"/>')
        # trophy
        cup = "M-30,-62 L30,-62 C30,-24 16,-6 0,-6 C-16,-6 -30,-24 -30,-62Z"
        tr = (f'<ellipse cx="0" cy="48" rx="30" ry="7" fill="#000" opacity=".35"/>'
              f'<path d="M-30,-52 C-52,-52 -52,-22 -22,-20 M30,-52 C52,-52 52,-22 22,-20" fill="none" stroke="url(#{gid})" stroke-width="6" stroke-linecap="round"/>'
              f'<rect x="-5" y="-8" width="10" height="38" fill="url(#{gid})"/><path d="M-26,44 L-18,28 L18,28 L26,44Z" fill="url(#{gid})"/>'
              f'<rect x="-28" y="40" width="56" height="8" rx="3" fill="url(#{gid})" stroke="{shade(lo, .7)}" stroke-width=".8"/>'
              f'<path d="{cup}" fill="url(#{gid})" stroke="{shade(lo, .7)}" stroke-width=".8"/>'
              f'<ellipse cx="0" cy="-62" rx="30" ry="6" fill="{mix(hi, "#fff", .25)}" stroke="{shade(lo, .7)}" stroke-width=".8"/>'
              + c.t(0, -26, ini, 22, "#ffffff", "b8", "middle", 'opacity=".45"') + c.t(0, -26.8, ini, 22, shade(lo, .55), "b8", "middle"))
        c.add(f'<g transform="translate({R(cx)} {top_y + 60})"><g class="tf" style="animation-delay:{R(i * .35)}s">{tr}</g></g>')
        # labels + progress
        nxt = th[tier] if tier < 3 else th[2]
        prev = th[tier - 1] if tier else 0
        pr = 1 if tier == 3 else min(1, (val - prev) / max(nxt - prev, 1))
        c.add(c.t(cx, ped_y + 82, lab, 13, C["mu"], "m", "middle") + c.t(cx, ped_y + 106, fmt(val), 24, C["tx"], "b8", "middle")
              + f'<rect x="{R(cx - 48)}" y="{ped_y + 118}" width="96" height="6" rx="3" fill="{C["bd"]}"/><rect x="{R(cx - 48)}" y="{ped_y + 118}" width="{R(96 * pr)}" height="6" rx="3" fill="{hi}"/>'
              + c.t(cx, ped_y + 140, tn if tier == 3 else f"{tn} → {TIERS[tier + 1][0]} @ {nxt}", 10, C["mu"], "m", "middle"))
    return c


# ───────────────────────── CARD 9: achievements ─────────────────────────
GLYPH = {
    "Pull Shark": "M-9 9 C-7 -2 -1 -9 7 -10 C4 -5 4 0 9 9 Z",
    "Quickdraw": "M3 -11 L-7 2 H0 L-3 11 L8 -3 H1 Z",
    "YOLO": "M0 -10 L10 9 H-10 Z",
    "Galaxy Brain": "M0 -11 L3 -3 L11 0 L3 3 L0 11 L-3 3 L-11 0 L-3 -3 Z",
    "Starstruck": "M0 -11 L3 -3.5 L11 -3 L5 2.5 L7 10.5 L0 6 L-7 10.5 L-5 2.5 L-11 -3 L-3 -3.5 Z",
    "Pair Extraordinaire": "M-4 -8 a7 7 0 1 0 0.01 0Z M4 -2 a7 7 0 1 0 0.01 0Z",
    "Arctic Code Vault Contributor": "M0 -11 V11 M-9.5 -5.5 L9.5 5.5 M-9.5 5.5 L9.5 -5.5",
    "Public Sponsor": "M0 9 C-13 -2 -8 -11 0 -4 C8 -11 13 -2 0 9Z",
    "Heart On Your Sleeve": "M0 9 C-13 -2 -8 -11 0 -4 C8 -11 13 -2 0 9Z",
    "Open Sourcerer": "M-10 0 a10 10 0 1 0 20 0 a10 10 0 1 0 -20 0 M0 -4 V4 M-4 0 H4",
}
STROKEY = {"Arctic Code Vault Contributor", "Open Sourcerer"}


def card_achievements(D):
    ach = D["achievements"]
    if not ach: return None
    W, H = 1280, 250
    c = Card(W, H)
    c.add(c.t(36, 50, "Achievements", 26, C["tx"], "b8") + c.t(36, 74, f"{len(ach)} unlocked on GitHub", 12, C["mu"], "m"))
    c.kf("flipx", [(0, "transform:scaleX(1)"), (70, "transform:scaleX(1)"), (76, "transform:scaleX(0)"), (82, "transform:scaleX(1)"), (100, "transform:scaleX(1)")])
    c.kf("chip", [(0, "transform:scaleX(1)"), (40, "transform:scaleX(1)"), (48, "transform:scaleX(-1)"), (56, "transform:scaleX(1)"), (100, "transform:scaleX(1)")])
    c.css.append(".hx,.cp{transform-box:fill-box;transform-origin:center}.hx{animation:flipx 9s ease-in-out infinite}.cp{animation:chip 5s ease-in-out infinite}")
    n = len(ach[:9]); step = min(130, (W - 80) / n)
    x0 = W / 2 - step * (n - 1) / 2
    for i, (nm, tier) in enumerate(ach[:9]):
        cx, cy, r = x0 + i * step, 140, 42
        col = ACC[i % 4]
        pts = " ".join(f"{R(cx + r * math.cos(math.radians(60 * k - 90)))},{R(cy + r * math.sin(math.radians(60 * k - 90)))}" for k in range(6))
        gp = GLYPH.get(nm, GLYPH["Starstruck"])
        stroke = nm in STROKEY
        c.d(f'<linearGradient id="hx{i}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{mix(col, "#fff", .25)}"/><stop offset="1" stop-color="{shade(col, .7)}"/></linearGradient>')
        c.add(f'<g class="hx" style="animation-delay:{R(i * .9)}s"><polygon points="{pts}" fill="url(#hx{i})" stroke="{shade(col, .6)}" stroke-width="2" stroke-linejoin="round"/>'
              f'<polygon points="{pts}" fill="none" stroke="#fff" stroke-opacity=".25" transform="translate({cx} {cy}) scale(.82) translate({-cx} {-cy})"/>'
              f'<g transform="translate({R(cx)} {R(cy)}) scale(1.25)"><path d="{gp}" fill="{"none" if stroke else C["ink"]}" stroke="{C["ink"]}" stroke-width="{2 if stroke else .5}" stroke-linecap="round" stroke-linejoin="round" fill-opacity=".9"/></g></g>')
        if tier > 1:
            c.add(f'<g class="cp" style="animation-delay:{R(i * .6)}s"><rect x="{R(cx + 14)}" y="{R(cy + 22)}" width="30" height="20" rx="10" fill="{C["bg"]}" stroke="{col}" stroke-width="1.5"/>'
                  + c.t(cx + 29, cy + 36, f"x{tier}", 12, col, "b8", "middle") + "</g>")
        c.add(c.t(cx, cy + 68, nm if tw(nm, 11, "m") < step - 6 else nm.split()[0], 11, C["mu"], "m", "middle"))
    return c


# ───────────────────────── CARD 10: competitive programming ─────────────────────────
def card_cp():
    pl = CFG["platforms"]
    if not pl: return None
    W, H = 1280, 250
    c = Card(W, H)
    c.add(c.t(36, 50, "Competitive Programming", 26, C["tx"], "b8"))
    keymap = {"LeetCode": "leetcode", "CodeChef": "codechef", "GeeksforGeeks": "geeksforgeeks", "HackerRank": "hackerrank"}
    n = len(pl); gap = 18; cw = (W - 72 - gap * (n - 1)) / n
    c.d('<linearGradient id="shn" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".28"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    c.kf("shn", [(0, "transform:translateX(-120%)"), (60, "transform:translateX(-120%)"), (80, "transform:translateX(260%)"), (100, "transform:translateX(260%)")])
    c.kf("flt", [(0, "transform:translateY(0)"), (50, "transform:translateY(-5px)"), (100, "transform:translateY(0)")])
    c.css.append(".sh{animation:shn 6s ease-in-out infinite;transform-box:fill-box}.fy{animation:flt 4s ease-in-out infinite}")
    for i, (nm, d) in enumerate(pl.items()):
        x = 36 + i * (cw + gap); y = 78; col = ACC[i % 4]
        c.d(f'<clipPath id="cc{i}"><rect x="{R(x)}" y="{y}" width="{R(cw)}" height="150" rx="16"/></clipPath>')
        pr = min(1, d.get("solved", 0) / max(d.get("goal", 1), 1))
        c.add(f'<g class="fy" style="animation-delay:{R(i * .5)}s"><rect x="{R(x)}" y="{y}" width="{R(cw)}" height="150" rx="16" fill="{col}"/>'
              f'<g clip-path="url(#cc{i})">{icon(c, keymap.get(nm, ""), x + cw - 40, y + 100, 130, C["ink"], "opacity=\".12\"")}'
              f'<rect class="sh" x="{R(x)}" y="{y}" width="{R(cw * .5)}" height="150" fill="url(#shn)"/></g>'
              + c.t(x + 20, y + 36, nm, 18, C["ink"], "b8") + c.t(x + 20, y + 58, "@" + d.get("user", ""), 12, C["ink"], "m", "start", 'opacity=".7"')
              + c.t(x + 20, y + 104, fmt(d.get("solved", 0)), 40, C["ink"], "b8") + c.t(x + 20 + tw(fmt(d.get("solved", 0)), 40, "b8") + 8, y + 104, "solved", 13, C["ink"], "m", "start", 'opacity=".7"')
              + f'<rect x="{R(x + 20)}" y="{y + 122}" width="{R(cw - 40)}" height="8" rx="4" fill="{C["ink"]}" opacity=".18"/>'
              f'<rect x="{R(x + 20)}" y="{y + 122}" width="{R((cw - 40) * pr)}" height="8" rx="4" fill="{C["ink"]}"/></g>')
    return c


# ───────────────────────── CARD 11: project cards (one svg each) ─────────────────────────
def card_project(i, p):
    W, H = 620, 210
    c = Card(W, H)
    col = ACC[i % 4]
    c.d('<linearGradient id="shn" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/><stop offset=".5" stop-color="#fff" stop-opacity=".25"/><stop offset="1" stop-color="#fff" stop-opacity="0"/></linearGradient>')
    c.d(f'<clipPath id="pc"><rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="17"/></clipPath>')
    c.kf("shn", [(0, "transform:translateX(-120%)"), (55, "transform:translateX(-120%)"), (80, "transform:translateX(300%)"), (100, "transform:translateX(300%)")])
    c.css.append(".sh{animation:shn 7s ease-in-out infinite;transform-box:fill-box}")
    c.add(f'<rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="17" fill="{col}"/><g clip-path="url(#pc)"><rect class="sh" x="0" y="0" width="260" height="{H}" fill="url(#shn)"/></g>')
    c.add(f'<g transform="translate(26 40) scale(1.2)" fill="none" stroke="{C["ink"]}" stroke-width="1.4" stroke-linejoin="round"><path d="M3 2h10a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1zM3 11h11"/></g>')
    c.add(c.t(54, 56, p["name"], 24, C["ink"], "b8"))
    wn = 54 + tw(p["name"], 24, "b8") + 12
    c.add(f'<rect x="{R(wn)}" y="38" width="52" height="22" rx="11" fill="none" stroke="{C["ink"]}" stroke-opacity=".6"/>' + c.t(wn + 26, 53, "Public", 11, C["ink"], "m", "middle"))
    words, lines, cur = p["desc"].split(), [], ""
    for w in words:
        if tw(cur + " " + w, 15, "b5") > W - 56 and cur: lines.append(cur); cur = w
        else: cur = (cur + " " + w).strip()
    lines.append(cur)
    for k, ln in enumerate(lines[:2]):
        c.add(c.t(28, 94 + k * 22, ln, 15, C["ink"], "b5"))
    y = 164; x = 28
    c.add(f'<circle cx="{x + 6}" cy="{y + 4}" r="6" fill="{C["ink"]}"/>' + c.t(x + 20, y + 9, p["lang"], 12, C["ink"], "m"))
    x += 20 + tw(p["lang"], 12, "m") + 22
    for t_ in p["tech"][:4]:
        w = tw(t_, 11, "m") + 22
        c.add(f'<rect x="{R(x)}" y="{y - 10}" width="{R(w)}" height="28" rx="14" fill="{C["ink"]}"/>' + c.t(x + w / 2, y + 8, t_, 11, col, "m", "middle"))
        x += w + 8
    return c


# ───────────────────────── CARD 12: link buttons + footer ─────────────────────────
def link_buttons():
    b = [("Email", f"mailto:{CFG['email']}", "gmail", C["tg"]), ("LinkedIn", CFG["linkedin"], "linkedin", C["bu"]),
         ("GitHub", f"https://github.com/{USER}", "github", C["sg"])]
    if CFG.get("portfolio"): b.insert(2, ("Portfolio", CFG["portfolio"], "render", C["bl"]))
    for nm, d in CFG["platforms"].items():
        k = {"LeetCode": "leetcode", "CodeChef": "codechef", "GeeksforGeeks": "geeksforgeeks", "HackerRank": "hackerrank"}.get(nm, "")
        b.append((nm, d.get("url", "#"), k, ACC[len(b) % 4]))
    return b


def card_button(label, ic, col):
    W, H = 220, 64
    c = Card(W, H)
    c.d(f'<linearGradient id="gl" x1="0" x2="1"><stop offset="0" stop-color="{col}" stop-opacity="0"/><stop offset=".5" stop-color="{col}"/><stop offset="1" stop-color="{col}" stop-opacity="0"/></linearGradient>'
        '<filter id="bl"><feGaussianBlur stdDeviation="3"/></filter>')
    c.kf("gw", [(0, "opacity:.35;transform:scaleX(.5)"), (50, "opacity:1;transform:scaleX(1)"), (100, "opacity:.35;transform:scaleX(.5)")])
    c.css.append(".gw{transform-box:fill-box;transform-origin:center;animation:gw 3s ease-in-out infinite}")
    c.reduce.append(".gw{opacity:1}")
    c.add(icon(c, ic, 44, 30, 24, col) + c.t(70, 36, label, 17, C["tx"], "b7"))
    c.add(f'<rect class="gw" x="24" y="48" width="{W - 48}" height="3" rx="1.5" fill="url(#gl)"/><rect class="gw" x="24" y="48" width="{W - 48}" height="3" fill="url(#gl)" filter="url(#bl)"/>')
    return c


def card_footer():
    W, H = 1280, 110
    c = Card(W, H)
    txt = CFG["tagline_end"]
    pre = "> "
    fs = 20
    Wd = tw(txt, fs, "m"); N = len(txt)
    x = (W - Wd) / 2
    c.add(c.t(x, 62, txt, fs, C["tx"], "m"))
    c.add(f'<line x1="{x - 12}" x2="{x + Wd + 12}" y1="78" y2="78" stroke="{C["bd"]}"/>')
    if STATIC:
        c.add(f'<rect x="{R(x + Wd + 4)}" y="42" width="12" height="26" fill="{C["tg"]}"/>')
    else:
        c.kf("ty", [(0, "transform:translateX(0);animation-timing-function:steps(%d,end)" % N), (50, f"transform:translateX({R(Wd + 6)}px)"), (92, f"transform:translateX({R(Wd + 6)}px)"), (100, f"transform:translateX({R(Wd + 6)}px)")])
        c.kf("bk", [(0, "opacity:1"), (49, "opacity:1"), (50, "opacity:0"), (100, "opacity:0")])
        c.css.append(".ty{animation:ty 8s linear infinite}.bk{animation:bk 1s steps(1) infinite}")
        c.reduce.append(".ty{display:none}")
        c.add(f'<g class="ty"><rect x="{R(x - 2)}" y="38" width="{R(Wd + 10)}" height="34" fill="{C["bg"]}"/><rect class="bk" x="{R(x)}" y="42" width="12" height="26" fill="{C["tg"]}"/></g>')
    return c


# ───────────────────────── README ─────────────────────────
def write_readme(have, btns):
    cd = "profile/cards"
    img = lambda f, w="100%": f'<img src="{cd}/{f}" width="{w}" alt="{f[:-4]}"/>'
    L = ['<div align="center">', img("header.svg"), "<br/>",
         f'<img src="https://komarev.com/ghpvc/?username={USER}&color=FF8A3D&style=flat-square&label=PROFILE+VIEWS" alt="views"/>', "</div>", "",
         img("about.svg"), "", img("stack.svg"), "",
         f'<p align="center">{img("stats.svg", "49%")} {img("langs.svg", "49%")}</p>', "", img("streak.svg"), "", img("tetris.svg"), "", img("activity.svg"), "", img("trophies.svg"), ""]
    if "achievements.svg" in have: L += [img("achievements.svg"), ""]
    if "cp.svg" in have: L += [img("cp.svg"), ""]
    cells = "".join(f'<td width="50%"><a href="{p["url"]}">{img(f"project-{i}.svg")}</a></td>' + ("</tr><tr>" if i % 2 else "") for i, p in enumerate(CFG["projects"]))
    L += [f"<table><tr>{cells}</tr></table>", ""]
    w = round(93.8 / len(btns), 1)
    L += ['<p align="center">' + " ".join(f'<a href="{u}"><img src="{cd}/btn-{n.lower()}.svg" width="{w}%" alt="{n}"/></a>' for n, u, _, _ in btns) + "</p>", "",
          img("footer.svg"), ""]
    (ROOT.parent / "README.md").write_text("\n".join(L), encoding="utf-8")


def main():
    print("fetching data..." if not DEMO else "DEMO data")
    D = fetch()
    av = get_avatar(D)
    print("rendering cards:")
    cards = {"header.svg": card_header(D, av), "about.svg": card_about(D, av), "stack.svg": card_stack(D), "stats.svg": card_stats(D),
             "langs.svg": card_langs(D), "streak.svg": card_streak(D), "tetris.svg": card_tetris(D), "activity.svg": card_activity(D),
             "trophies.svg": card_trophies(D), "footer.svg": card_footer()}
    a = card_achievements(D)
    if a: cards["achievements.svg"] = a
    cp = card_cp()
    if cp: cards["cp.svg"] = cp
    for i, p in enumerate(CFG["projects"]): cards[f"project-{i}.svg"] = card_project(i, p)
    btns = link_buttons()
    for n, u, ic, col in btns: cards[f"btn-{n.lower()}.svg"] = card_button(n, ic, col)
    for k, v in cards.items(): save(k, v)
    write_readme(set(cards), btns)
    print("done ->", OUT)


if __name__ == "__main__":
    main()
