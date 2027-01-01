#!/usr/bin/env python3
"""Rebuild dark_mode.svg and light_mode.svg for the GitHub profile card.

Each run also refreshes the image links in README.md.

Usage:
  python update_card.py            # fetch fresh GitHub stats, then rebuild both cards
  python update_card.py --offline  # rebuild from the last saved stats (card_stats.json)

Set a GitHub token in the ACCESS_TOKEN (or GITHUB_TOKEN) environment variable.
A token that can read your private repos gives the full counts.
Only the Python standard library is used, so there is nothing to install.
"""
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- edit me
USER = "wangwavy"
SITE_DATA = f"https://raw.githubusercontent.com/{USER}/{USER}.github.io/main/data.js"  # my site's project list
BIRTHDAY = dt.date(2006, 6, 13)
TZ_OFFSET_HOURS = 8  # Singapore, used to work out "today" for the uptime
ART_FILE = "art.txt"
WIDTH = 62  # width of the right-hand panel, in characters


def rows(stats, uptime):
    """The right-hand panel, top to bottom. Change the text freely."""
    return [
        ("head", "jia@wang"),
        ("kv", "OS", "Windows 11, iOS"),
        ("kv", "Uptime", uptime),
        ("kv", "Host", "Republic Polytechnic"),
        ("kv", "Location", "Singapore"),
        ("kv", "Kernel", "Applied AI & Analytics"),
        ("kv", "IDE", "VSCode, Zed"),
        ("blank",),
        ("kv", "Languages.Programming", "Python, TypeScript, SQL, Luau"),
        ("kv", "Languages.Real", "English, Chinese"),
        ("blank",),
        ("kv", "Hobbies.Software", "Game Development"),
        ("kv", "Hobbies.Hardware", "PC Building"),
        ("kv", "Hobbies.Personal", "Gym, Muay Thai, Music Production"),
        ("blank",),
        ("sec", "Contact"),
        ("kv", "Email.Personal", "jiabiscuit@gmail.com"),
        ("kv", "GitHub", f"github.com/{USER}"),
        ("kv", "LinkedIn", "linkedin.com/in/wangwavy"),
        ("kv", "Instagram", "instagram.com/wangwavy"),
        ("kv", "Discord", "wangwavy"),
        ("blank",),
        ("sec", "GitHub Stats"),
        ("pair", ("Repos", f"{stats['repos']:,} {{Contributed: {stats['contributed']:,}}}"),
                 ("Stars", f"{stats['stars']:,}")),
        ("pair", ("Commits", f"{stats['commits']:,}"), ("Followers", f"{stats['followers']:,}")),
        ("loc", f"{stats['additions'] - stats['deletions']:,}",
                f"{stats['additions']:,}", f"{stats['deletions']:,}"),
    ]
# ------------------------------------------------------------------------

STATS_FILE = os.path.join(HERE, "card_stats.json")
API = "https://api.github.com"


def api(path, accept="application/vnd.github+json"):
    """GET a GitHub REST path. Returns (status, json or None)."""
    token = os.environ.get("ACCESS_TOKEN") or os.environ.get("GITHUB_TOKEN")
    req = urllib.request.Request(API + path, headers={
        "Accept": accept,
        "User-Agent": "profile-card-updater",
        "X-GitHub-Api-Version": "2022-11-28",
        **({"Authorization": f"Bearer {token}"} if token else {}),
    })
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
            return r.status, (json.loads(body) if body else None)
    except urllib.error.HTTPError as e:
        if e.code in (202, 204):
            return e.code, None
        raise


def paged(path):
    out, page = [], 1
    sep = "&" if "?" in path else "?"
    while True:
        _, data = api(f"{path}{sep}per_page=100&page={page}")
        if not data:
            return out
        out += data
        if len(data) < 100:
            return out
        page += 1


def contributor_stats(full_name):
    """GitHub builds these lazily: 202 means 'try again in a moment'."""
    for _ in range(12):
        status, data = api(f"/repos/{full_name}/stats/contributors")
        if status == 200 and isinstance(data, list):
            return data
        if status == 204:
            return []
        time.sleep(5)
    print(f"  {full_name}: GitHub was still counting, skipped this time")
    return []


def site_abouts(owned):
    """The About of each repo that's a project on my site, which can't read the private ones itself.

    Only repos listed on the site are copied, since card_stats.json is public.
    """
    with urllib.request.urlopen(SITE_DATA, timeout=60) as r:
        projects = r.read().decode().split("projects: [", 1)[1].split("\n  ],", 1)[0]
    listed = {n.lower() for n in re.findall(r'\{ name: "([^"]+)"', projects)}
    return {r["name"].lower(): r["description"] for r in owned
            if r["name"].lower() in listed and r.get("description")}


def saved_abouts():
    try:
        with open(STATS_FILE) as f:
            return json.load(f).get("about", {})
    except (OSError, ValueError):
        return {}


def fetch_stats():
    token = os.environ.get("ACCESS_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        _, me = api("/user")
        owned = paged("/user/repos?affiliation=owner")
        everything = paged("/user/repos?affiliation=owner,collaborator,organization_member")
    else:
        print("No token set: only public repos will be counted.")
        _, me = api(f"/users/{USER}")
        owned = everything = paged(f"/users/{USER}/repos?type=owner")
    login = me["login"].lower()

    adds = dels = contributed = 0
    for repo in everything:
        for c in contributor_stats(repo["full_name"]):
            if (c.get("author") or {}).get("login", "").lower() == login:
                contributed += 1
                adds += sum(w["a"] for w in c["weeks"])
                dels += sum(w["d"] for w in c["weeks"])
                break

    try:
        about = site_abouts(owned)
    except Exception as err:  # my site's list didn't load, so keep the ones from last time
        print(f"Couldn't read the site's projects ({err}); keeping the saved descriptions.")
        about = saved_abouts()

    _, found = api(f"/search/commits?q=author:{login}&per_page=1")
    return {
        "repos": len(owned),
        "contributed": contributed,
        "stars": sum(r.get("stargazers_count", 0) for r in owned),
        "commits": (found or {}).get("total_count", 0),
        "followers": me.get("followers", 0),
        "additions": adds,
        "deletions": dels,
        "about": about,
        "updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }


def uptime(today):
    y, m, d = today.year - BIRTHDAY.year, today.month - BIRTHDAY.month, today.day - BIRTHDAY.day
    if d < 0:
        m -= 1
        prev_month = (today.replace(day=1) - dt.timedelta(days=1))
        d += prev_month.day
    if m < 0:
        y -= 1
        m += 12
    plural = lambda n, w: f"{n} {w}{'' if n == 1 else 's'}"
    return f"{plural(y, 'year')}, {plural(m, 'month')}, {plural(d, 'day')}"


PALETTES = {
    "dark": dict(bg="#161b22", text="#c9d1d9", key="#ffa657", value="#a5d6ff", cc="#616e7f",
                 add="#3fb950", dele="#f85149"),
    "light": dict(bg="#f6f8fa", text="#24292f", key="#953800", value="#0a3069", cc="#c2cfde",
                  add="#1a7f37", dele="#cf222e"),
}


def render(art, panel, mode):
    pal, e, W = PALETTES[mode], html.escape, WIDTH
    CHW, LH, X0, Y0 = 10, 20, 15, 30
    XR = X0 + (max(len(l) for l in art) + 3) * CHW

    def dots(n):
        assert n >= 2, "a line is too long for the panel: raise WIDTH"
        return f'<tspan class="cc"> {"." * n} </tspan>'

    def kv(k, v_svg, v_len):
        return (f'<tspan class="cc">. </tspan><tspan class="key">{e(k)}</tspan>:'
                f'{dots(W - (2 + len(k) + 2 + v_len + 1))}{v_svg}')

    def line(r):
        t = r[0]
        if t == "blank":
            return '<tspan class="cc">. </tspan>'
        if t == "head":
            return f'{e(r[1])} -{"—" * (W - len(r[1]) - 4)}-—-'
        if t == "sec":
            return f'- {e(r[1])} -{"—" * (W - len(r[1]) - 7)}-—-'
        if t == "pair":
            (k1, v1), (k2, v2) = r[1], r[2]
            LW = 38
            left = (f'<tspan class="cc">. </tspan><tspan class="key">{e(k1)}</tspan>:'
                    f'{dots(LW - (2 + len(k1) + 2 + len(v1) + 1))}<tspan class="value">{e(v1)}</tspan>')
            right = (f'<tspan class="key">{e(k2)}</tspan>:'
                     f'{dots(W - LW - 3 - (len(k2) + 2 + len(v2) + 1))}<tspan class="value">{e(v2)}</tspan>')
            return f"{left} | {right}"
        if t == "loc":
            _, tot, a, d = r
            text = f"{tot} ( {a}++, {d}-- )"
            svg = (f'<tspan class="value">{tot}</tspan> ( <tspan class="add">{a}++</tspan>, '
                   f'<tspan class="del">{d}--</tspan> )')
            return kv("Lines of Code on GitHub", svg, len(text))
        _, k, v = r
        return kv(k, f'<tspan class="value">{e(v)}</tspan>', len(v))

    n = max(len(art), len(panel))
    width, height = int(XR + W * CHW + 25), Y0 + LH * (n - 1) + 20

    def text(x, y, inner):
        # textLength locks every character to a CHW-wide grid, so my card keeps
        # its shape whatever monospace font your browser ends up using
        plain = html.unescape(re.sub(r"<[^>]+>", "", inner))
        return (f'<text x="{x}" y="{y}" textLength="{len(plain) * CHW}" '
                f'lengthAdjust="spacingAndGlyphs">{inner}</text>')

    o = ['<?xml version="1.0" encoding="UTF-8"?>',
         f'<svg xmlns="http://www.w3.org/2000/svg" font-family="ConsolasFallback,Consolas,\'DejaVu Sans Mono\',monospace" '
         f'width="{width}px" height="{height}px" font-size="16px">',
         "<style>",
         f'text {{fill: {pal["text"]}; white-space: pre;}} '
         f'.key {{fill: {pal["key"]};}} .value {{fill: {pal["value"]};}} .cc {{fill: {pal["cc"]};}} '
         f'.add {{fill: {pal["add"]};}} .del {{fill: {pal["dele"]};}}',
         "</style>",
         f'<rect width="{width}px" height="{height}px" fill="{pal["bg"]}" rx="15"/>',
         '<g xml:space="preserve">']
    # whichever side is shorter sits in the middle of the other, so my portrait is centred on the info
    # (same as on my site). half a line off is fine, svg doesn't care
    art_y, panel_y = Y0 + LH * (n - len(art)) / 2, Y0 + LH * (n - len(panel)) / 2
    o += [text(X0 + (len(l) - len(l.lstrip())) * CHW, f"{art_y + LH * i:g}", e(l.strip()))
          for i, l in enumerate(art) if l.strip()]
    o += [text(XR, f"{panel_y + LH * i:g}", line(r)) for i, r in enumerate(panel)]
    o += ["</g>", "</svg>"]
    return "\n".join(o) + "\n"


def main():
    if "--offline" in sys.argv:
        with open(STATS_FILE) as f:
            stats = json.load(f)
    elif not (os.environ.get("ACCESS_TOKEN") or os.environ.get("GITHUB_TOKEN")):
        # without my token github only shows public repos and undercounts me,
        # so I keep the saved stats and just tick the uptime over
        print("No ACCESS_TOKEN set: keeping the saved stats, refreshing the uptime only.")
        with open(STATS_FILE) as f:
            stats = json.load(f)
    else:
        print("Fetching GitHub stats...")
        try:
            stats = fetch_stats()
        except Exception as err:  # keep yesterday's numbers rather than break the card
            print(f"Couldn't fetch stats ({err}); keeping the saved ones.")
            with open(STATS_FILE) as f:
                stats = json.load(f)
        else:
            with open(STATS_FILE, "w") as f:
                json.dump(stats, f, indent=2)
    today = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=TZ_OFFSET_HOURS)).date()
    with open(os.path.join(HERE, ART_FILE)) as f:
        art = f.read().rstrip("\n").split("\n")
    panel = rows(stats, uptime(today))
    for mode in ("dark", "light"):
        with open(os.path.join(HERE, f"{mode}_mode.svg"), "w") as f:
            f.write(render(art, panel, mode))
    # new ?v= stamp on the images so github and browsers show the update
    # straight away instead of an old cached copy
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S")
    readme = os.path.join(HERE, "README.md")
    with open(readme) as f:
        text = f.read()
    text = re.sub(r'(dark|light)_mode\.svg(\?v=\d+)?', rf'\1_mode.svg?v={stamp}', text)
    with open(readme, "w") as f:
        f.write(text)
    print("Updated README.md, dark_mode.svg and light_mode.svg:",
          {k: v for k, v in stats.items() if k != "updated"})


if __name__ == "__main__":
    main()
