"""Read Nginx combined logs on Vultr. Only aggregate HTML goes to stdout."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import gzip
import hashlib
from html import escape
from ipaddress import ip_address
from pathlib import Path
import re
import secrets
from urllib.parse import urlsplit

ZONE = timezone(timedelta(hours=8))
REQUEST = re.compile(r'^(\S+) .*?\[([^\]]+)\] "GET (\S+) HTTP/[^"]+" (?:200|304) \S+ "[^"]*" "([^"]*)"')
BOT = re.compile(r'bot|crawler|spider|slurp|curl/|wget/|python-|headless|uptimerobot|preview', re.I)


def page_label(path):
    if path in ('/', '/index.html'):
        return '首页 /'
    if path in ('/donate', '/benefits'):
        return {'/donate': '捐赠 /donate', '/benefits': '用户福利 /benefits'}[path]
    article = re.fullmatch(r'/(?:index\.php/)?archives/(\d{1,10})/', path)
    if article:
        return '旧博客文章 #' + article.group(1)
    if re.fullmatch(r'/(?:index\.php/)?(?:[a-zA-Z0-9_-]{1,48}/){0,5}(?:[a-zA-Z0-9_-]{1,100}\.html?)?', path):
        return path
    return '其他页面'


def summarize(lines, today):
    salt = secrets.token_bytes(16)
    daily = defaultdict(set)
    views = Counter()
    pages = defaultdict(Counter)
    # Skip older months before parsing multi-year logs. Allow for UTC offsets.
    months = {(today - timedelta(days=i)).strftime('%b/%Y') for i in range(-1, 32)}
    for line in lines:
        start = line.find('[')
        if start < 0 or line[start+4:start+12] not in months:
            continue
        match = REQUEST.match(line)
        if not match:
            continue
        ip, stamp, target, agent = match.groups()
        if agent in ('', '-') or BOT.search(agent):
            continue
        try:
            path = urlsplit(target).path
            if not path.startswith('/') or not (path.endswith(('/', '.html', '.htm')) or path in ('/donate', '/benefits')):
                continue
            day = datetime.strptime(stamp, '%d/%b/%Y:%H:%M:%S %z').astimezone(ZONE).date()
            address = ip_address(ip)
        except ValueError:
            continue
        if not 0 <= (today - day).days < 30:
            continue
        visitor = hashlib.blake2b(address.packed, key=salt, digest_size=16).digest()
        pages[day][page_label(path)] += 1
        daily[day].add(visitor)
        views[day] += 1
    return daily, views, pages


HEADER = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAzMiAzMiI+PHJlY3Qgd2lkdGg9IjMyIiBoZWlnaHQ9IjMyIiByeD0iNyIgZmlsbD0iIzE2MzM1OCIvPjxwYXRoIGZpbGw9IiM2OWFjZmYiIGQ9Ik02IDE4aDV2OEg2eiIvPjxwYXRoIGZpbGw9IiM1NWUyY2YiIGQ9Ik0xNCAxMmg1djE0aC01eiIvPjxwYXRoIGZpbGw9IiNmZmYiIGQ9Ik0yMiA2aDV2MjBoLTV6Ii8+PC9zdmc+">
<title>每日浏览统计 · ehDonate</title><style>
body{max-width:980px;margin:4vh auto;padding:0 4%;background:#f3f6fa;color:#18304b;font:15px/1.6 system-ui;font-variant-numeric:tabular-nums}
small,p{color:#50667c}h1{margin:8px 0}h2{margin:0;font-size:17px}
section{background:white;padding:20px;border-radius:16px;margin:16px 0;border:1px solid #e1e8ef}
.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.cards section{margin:0;color:#50667c;font-size:13px}
strong{font-size:22px;color:#08756b}strong+strong{color:#315ccc}
header{display:flex;justify-content:space-between}select{padding:7px 12px;background:white;border:1px solid #cad5df;border-radius:8px;color:inherit}
.chart{height:180px;display:flex;margin:24px 0 38px;background:repeating-linear-gradient(to top,#e6edf4 0 1px,transparent 1px 25%)}
.bar{flex:1;position:relative;display:flex;justify-content:center;align-items:end;gap:2px}
.bar:hover{background:#ecf3fa}i{display:inline-block;background:#416ee3;width:10px;height:10px;border-radius:3px}
.bar i{width:35%;max-width:26px;border-radius:3px 3px 0 0}.uv{background:#12a38e}
.bar small{position:absolute;top:102%;font-size:11px}
.bar:not(:nth-last-child(5n+1)) small,.week .older{display:none}.week .bar small{display:block}
table{width:100%;text-align:right;border-collapse:collapse}td,th{padding:8px;border-bottom:1px solid #edf1f4}
td:first-child,th:first-child{text-align:left}th{background:#f5f8fb}
@media(max-width:800px){.cards{grid-template-columns:1fr;gap:6px}.cards h2{display:inline-block;width:28%;font-size:14px}
section{padding:12px}strong{font-size:17px}td,th{padding:7px 3px;font-size:13px}.bar{gap:1px}}
.pages small{display:block}.pages th:not(:first-child){white-space:nowrap}.pages td:first-child{overflow-wrap:anywhere}.pages tr:hover{background:#f5f8fb}
</style><body><small>ehDonate　/　sinner.ehentai.info</small><h1>每日浏览统计</h1>"""


def report(lines, now, combined=False):
    today = now.date()
    daily, views, pages = summarize(lines, today)
    print(HEADER.replace('sinner.ehentai.info', 'sinner.ehentai.info + ehentai.club') if combined else HEADER)
    if combined:
        print('<p>两站浏览量合计，独立 IP 跨站去重。统计页本身不计入浏览量。</p>')
    print('<p>北京时间', now.strftime('%Y-%m-%d %H:%M'), '生成 · 今日数据截至生成时</p>')
    if not views:
        print('<p>近 30 天未找到符合条件的页面访问，请检查日志路径和格式。</p>')
    if views:
        print('<a href="#pages">查看访问页面排行 ↓</a>')
    print('<div class="cards">')
    breakdown = []
    for span, title in [(1, '今天'), (7, '近 7 天'), (30, '近 30 天')]:
        days = [d for d in daily if (today - d).days < span]
        unique = set().union(*(daily[d] for d in days))
        counts = Counter()
        for day in days:
            counts.update(pages[day])
        breakdown.append((title, counts, sum(counts.values())))
        print(f'<section><h2>{title}</h2><strong>{len(unique):,}</strong> 独立 IP　'
              f'<strong>{sum(views[d] for d in days):,}</strong> 浏览量</section>')
    print('</div><section><header><h2>每日趋势</h2><select aria-label="日期范围" '
          'onchange="document.body.classList.toggle(&quot;week&quot;,this.value==7)">'
          '<option value="30">近 30 天</option><option value="7">近 7 天</option></select></header>')
    print('<p><i></i> 浏览量　<i class="uv"></i> 独立 IP</p><div class="chart">')
    dates = [today - timedelta(days=i) for i in range(30)]
    peak = max(views.values(), default=1)
    for i, day in reversed(list(enumerate(dates))):
        pv, uv = views[day], len(daily.get(day, ()))
        label = f'{day:%m-%d} · {pv:,} 浏览 · {uv:,} 独立 IP' if pv else f'{day:%m-%d} · 无记录'
        print(f'<div class="bar {"older" if i >= 7 else ""}" title="{label}">'
              f'<i style="height:{100*pv/peak}%"></i><i class="uv" style="height:{100*uv/peak}%"></i>'
              f'<small>{day:%m/%d}</small></div>')
    print('</div><table><thead><tr><th>日期</th><th>浏览量</th><th>独立 IP</th>'
          '<th>浏览量较前日</th></tr></thead><tbody>')
    for i, day in enumerate(dates):
        pv, previous = views[day], views[day - timedelta(days=1)]
        change = f'{pv/previous-1:+.1%}' if pv and previous and i else '—'
        values = (f'<td>{pv:,}</td><td>{len(daily[day]):,}</td><td>{change}</td>'
                  if pv else '<td colspan="3">无记录</td>')
        print(f'<tr class="{"older" if i >= 7 else ""}"><td>{day:%m-%d}</td>{values}</tr>')
    print('</tbody></table></section>')
    if views:
        print('<section><h2 id="pages">访问页面排行</h2>'
              '<p>按近 30 天浏览量排序。每格显示浏览量和占同期总浏览量的比例，两站相同路径合并。</p>'
              '<table class="pages"><thead><tr><th>访问页面</th>')
        for title, _, _ in breakdown:
            print(f'<th>{title}</th>')
        print('</tr></thead><tbody>')
        for name, _ in breakdown[-1][1].most_common():
            cells = []
            for _, counts, total in breakdown:
                count = counts[name]
                share = f'{count/total:.1%}' if total else '—'
                cells.append(f'<td>{count:,}<small>{share}</small></td>')
            print(f'<tr><td>{escape(name)}</td>{"".join(cells)}</tr>')
        print('</tbody></table></section>')

    print("""<p>按北京时间统计目录和 HTML 页面的成功请求，过滤常见机器人。各时段分别按 IP 去重。
    共享网络、代理和缓存会影响估算。无记录可能是日志缺失。今日尚未结束，暂不比较涨跌。</p>
    """)
    print("</body></html>")


def records(paths):
    for path in paths:
        opener = gzip.open if path.suffix == '.gz' else open
        with opener(path, 'rt', errors='replace') as stream:
            yield from stream


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('legacy_database', help='Ignored for compatibility with existing launchers')
    parser.add_argument('logs', nargs='+', type=Path)
    parser.add_argument('--combined', action='store_true')
    args = parser.parse_args()
    report(records(args.logs), datetime.now(ZONE), args.combined)
