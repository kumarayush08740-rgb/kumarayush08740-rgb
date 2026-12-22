"""Copy my numbers from the upGrad OSS portal and my merged PRs from GitHub into the profile."""
import datetime, html, http.cookiejar, json, os, re, sys, urllib.parse, urllib.request
from pathlib import Path

USER = "kumarayush08740-rgb"
PORTAL = "https://upgrad-oss-portal.vercel.app"
ROOT = Path(__file__).resolve().parent.parent


def portal_stats():
    web = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    web.addheaders = [("User-Agent", "profile-stats-updater")]
    # The portal signs students in with a GitHub username only.
    web.open(f"{PORTAL}/api/auth/student", urllib.parse.urlencode({"login": USER, "next": "/me"}).encode(), timeout=60)
    page = web.open(f"{PORTAL}/students/{USER}", timeout=60).read().decode()
    text = re.sub(r"<script.*?</script>|<style.*?</style>|<!-- -->", "", page, flags=re.S)
    text = re.sub(r"\|[\s|]*", "|", html.unescape(re.sub(r"<[^>]+>", "|", text)))

    def find(pattern):
        match = re.search(pattern, text)
        if not match:
            sys.exit(f"Portal page changed, could not find: {pattern}")
        return match.groups()

    rank, total = find(r"\|Rank\s*\|#(\d+)\|of (\d+)\|")
    batch, = find(r"\|Batch ([A-Z])\|")
    score, = find(r"\|Score\|(\d+)\|")
    merged, = find(r"\|External merged\|(\d+)\|")
    raised, repos = find(r"(\d+) raised · (\d+) repos")
    contributions, = find(r"\|Contributions\|([\d,]+)\|last 12 months")
    stats = dict(rank=int(rank), total=int(total), batch=batch, score=int(score), merged=int(merged),
                 raised=int(raised), repos=int(repos), contributions=int(contributions.replace(",", "")))
    if not (1 <= stats["rank"] <= stats["total"] and stats["merged"] <= stats["raised"]):
        sys.exit(f"Numbers look wrong, keeping the old ones: {stats}")
    return stats


def merged_prs():
    found, page = [], 1
    while True:
        query = urllib.parse.urlencode({"q": f"author:{USER} type:pr is:merged -user:{USER}", "per_page": 100, "page": page})
        request = urllib.request.Request(f"https://api.github.com/search/issues?{query}", headers={"User-Agent": "profile-stats-updater"})
        if os.environ.get("GITHUB_TOKEN"):
            request.add_header("Authorization", f"Bearer {os.environ['GITHUB_TOKEN']}")
        items = json.load(urllib.request.urlopen(request, timeout=60))["items"]
        found += [dict(repo=i["repository_url"].split("/repos/")[1], title=i["title"], url=i["html_url"],
                       date=i["pull_request"]["merged_at"][:10]) for i in items]
        if len(items) < 100:
            return sorted(found, key=lambda p: (p["date"], p["url"]), reverse=True)
        page += 1


def numbers_svg(s):
    fonts = json.loads((ROOT / "scripts/glyphs.json").read_text())

    def text(value, font, centre, y):
        f = fonts[font]
        x = centre - sum(f["glyphs"][c]["adv"] for c in value) / 2 - 4
        out = ""
        for c in value:
            g = f["glyphs"][c]
            if c != " ":
                out += f'<image href="{g["url"]}" x="{x:.1f}" y="{y}" width="{g["w"]}" height="{f["h"]}"/>'
            x += g["adv"]
        return out

    notes = [(f"#{s['rank']}", f"of {s['total']} in Batch {s['batch']}", "#ffe08a", -3),
             (f"{s['merged']}", "pull requests merged", "#ffc9d6", 2.5),
             (f"{s['raised']}", f"raised, in {s['repos']} repos", "#c9e2ff", -2),
             (f"{s['contributions']}", "contributed, 12 mo.", "#cdeec4", 3)]
    body = ""
    for i, (big, label, colour, tilt) in enumerate(notes):
        x = 18 + i * 212
        body += (f'<g class="pop" style="animation-delay:{i * .25}s"><g class="bob" style="animation-delay:{i * .5}s">'
                 f'<g transform="rotate({tilt} {x + 94} 100)">'
                 f'<rect x="{x}" y="30" width="188" height="140" fill="#000" opacity=".14" transform="translate(4 7)"/>'
                 f'<rect x="{x}" y="30" width="188" height="140" fill="{colour}"/>'
                 f'{text(big, "big", x + 94, 40)}{text(label, "small", x + 94, 125)}'
                 f'<rect x="{x + 62}" y="20" width="64" height="20" fill="#e8cd82" opacity=".8"/></g></g></g>')
    style = (".pop,.bob{transform-box:fill-box}.pop{transform-origin:center;animation:pop .6s cubic-bezier(.2,1.6,.4,1) both}"
             "@keyframes pop{from{opacity:0;transform:scale(.4)}}.bob{animation:bob 4s ease-in-out infinite}"
             "@keyframes bob{50%{transform:translateY(-6px)}}@media (prefers-reduced-motion:reduce){*{animation:none!important}}")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 195" width="860" height="195" role="img" '
            f'aria-label="{summary(s)}"><style>{style}</style>{body}</svg>')


def summary(s):
    return (f"Rank {s['rank']} of {s['total']} in Batch {s['batch']}, {s['merged']} pull requests merged, "
            f"{s['raised']} raised across {s['repos']} repositories, {s['contributions']} contributions in 12 months")


def between(readme, name, content):
    pattern = rf"(<!-- {name}:start -->).*?(<!-- {name}:end -->)"
    new, count = re.subn(pattern, lambda m: f"{m[1]}\n{content}\n{m[2]}", readme, flags=re.S)
    if count != 1:
        sys.exit(f"README marker missing: {name}")
    return new


def main():
    data = portal_stats()
    data["prs"] = merged_prs()
    store = ROOT / "data/stats.json"
    old = json.loads(store.read_text()) if store.exists() else {}
    updated = old.pop("updated", None)
    if old == data and "--force" not in sys.argv:
        print("Nothing changed.")
        return
    if old != data:
        updated = datetime.date.today().isoformat()
    day = datetime.date.fromisoformat(updated).strftime("%d %B %Y")

    store.parent.mkdir(exist_ok=True)
    store.write_text(json.dumps({**data, "updated": updated}, indent=1) + "\n")
    (ROOT / "assets/numbers.svg").write_text(numbers_svg(data))

    stats_block = (f'<p align="center"><img src="./assets/numbers.svg" width="100%" alt="{summary(data)}"></p>\n'
                   f'<p align="center"><sub>Batch {data["batch"]} score {data["score"]}. Updated automatically from the '
                   f'<a href="{PORTAL}/students/{USER}">upGrad OSS Portal</a> (<a href="{PORTAL}/leaderboard">leaderboard</a>), '
                   f'last change {day}.</sub></p>')
    items = "\n".join(f'<li><a href="{p["url"]}">{html.escape(p["title"])}</a> <sub>{html.escape(p["repo"])}</sub></li>' for p in data["prs"])
    prs_block = f'<details>\n<summary>All {len(data["prs"])} merged pull requests</summary>\n<ul>\n{items}\n</ul>\n</details>'

    path = ROOT / "README.md"
    readme = between(path.read_text(), "stats", stats_block)
    path.write_text(between(readme, "prs", prs_block))
    print("Updated:", summary(data))


if __name__ == "__main__":
    main()
