"""はてなパークスのユーザーページ(1ページ分)から public/index.html を生成する"""
import html, re, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

USER = "pcm-puls"
BASE = "https://p.hatena.ne.jp"
URL = f"{BASE}/user/{USER}"
UA = f"parks-timeline/1.0 (+{URL})"
LIMIT = 20
JST = timezone(timedelta(hours=9))


def fetch(url):
    r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
    r.raise_for_status()
    r.encoding = "utf-8"
    return r.text


def allowed():
    r = requests.get(f"{BASE}/robots.txt", headers={"User-Agent": UA}, timeout=30)
    if r.status_code == 404:
        return True
    r.raise_for_status()
    rp = RobotFileParser()
    rp.parse(r.text.splitlines())
    return rp.can_fetch(UA, URL)


def when(text, now):
    """'01:27' は日付に直す。'12/24 04:50' はそのまま"""
    if re.fullmatch(r"\d{1,2}:\d{2}", text):
        h, m = map(int, text.split(":"))
        d = now.replace(hour=h, minute=m)
        if d > now:
            d -= timedelta(days=1)
        return d.strftime("%m/%d %H:%M")
    return text


def parse(source, now):
    soup = BeautifulSoup(source, "html.parser")
    for t in soup(["script", "style"]):
        t.decompose()
    marks = soup.select('a[title="コメント"]')
    items = []
    for mark in marks:
        box = mark
        # コメントリンクを1つだけ含む最大の親要素を、1投稿とみなす
        while box.parent and len(box.parent.select('a[title="コメント"]')) == 1:
            if box.parent.name in ("body", "main", "[document]"):
                break
            box = box.parent
        title, date = "", ""
        for a in box.find_all("a", href=True):
            text = a.get_text(strip=True)
            if not title and text and re.search(r"/p/\d+/t/\d+$", a["href"]):
                title = text
            if not date and re.fullmatch(r"(\d{1,4}/)?(\d{1,2}/\d{1,2} )?\d{1,2}:\d{2}|\d{1,2}/\d{1,2}", text):
                date = when(text, now)
        lines = [s.strip() for s in box.get_text("\n").split("\n") if s.strip()]
        if title in lines:
            lines = lines[lines.index(title) + 1:]
        if "thumb_up" in lines:
            lines = lines[:lines.index("thumb_up")]
        is_reply = "#_r_" in mark["href"]
        if not is_reply and lines:  # スレッド投稿は先頭がパーク名
            lines = lines[1:]
        lines = [s for s in lines if s not in ("(編集済み)", "more_horiz", "share")]
        items.append(dict(url=urljoin(BASE, mark["href"]), title=title or "(無題)",
                          date=date, body="\n".join(lines),
                          kind="コメント" if is_reply else "スレッド"))
    return items[:LIMIT]


def render(items, now):
    e = html.escape
    cards = "".join(
        f'<li><a href="{e(i["url"])}" target="_blank" rel="noopener">{e(i["title"])}</a>'
        f'<small>{e(i["kind"])} {e(i["date"])}</small>'
        f'<p>{e(i["body"][:400])}{"…" if len(i["body"]) > 400 else ""}</p></li>'
        for i in items)
    return f"""<!doctype html>
<html lang="ja"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex">
<title>{USER} のパークス</title>
<style>
:root{{color-scheme:light dark;--bg:#fff;--fg:#222;--sub:#666;--line:#ddd;--link:#2f6b1c}}
@media(prefers-color-scheme:dark){{:root{{--bg:#181a18;--fg:#e6e6e6;--sub:#a0a0a0;--line:#383b38;--link:#8fce78}}}}
body{{margin:0;padding:0 14px;background:var(--bg);color:var(--fg);font:14px/1.7 system-ui,sans-serif;overflow-wrap:anywhere}}
header,small{{color:var(--sub);font-size:12px}}
header{{padding:10px 0;border-bottom:1px solid var(--line)}}
ul{{list-style:none;margin:0;padding:0}}
li{{padding:12px 0;border-bottom:1px solid var(--line)}}
a{{color:var(--link);font-weight:600}}
small{{display:block}}
p{{margin:6px 0 0;white-space:pre-wrap}}
</style></head><body>
<header><a href="{URL}" target="_blank" rel="noopener">id:{USER}</a> {now:%Y/%m/%d %H:%M} 取得</header>
<ul>{cards}</ul>
</body></html>"""


def main():
    now = datetime.now(JST)
    if len(sys.argv) > 1:  # 手元の保存HTMLで試す場合: python build.py page.html
        source = Path(sys.argv[1]).read_text(encoding="utf-8")
    else:
        if not allowed():
            sys.exit("robots.txt で許可されていないため中止します")
        time.sleep(1)
        source = fetch(URL)
    items = parse(source, now)
    if not items or not any(i["body"] for i in items):
        sys.exit("投稿を抽出できません(ページ構造の変更の可能性)。公開中のページは更新しません")
    Path("public").mkdir(exist_ok=True)
    Path("public/index.html").write_text(render(items, now), encoding="utf-8")
    print(f"{len(items)}件を出力しました")


if __name__ == "__main__":
    main()
