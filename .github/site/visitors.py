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


def location(reader, address):
    row = reader.get(address) or {}
    country = row.get('country', {})
    names = country.get('names', {})
    return names.get('zh-CN') or names.get('en') or country.get('iso_code') or '未知'


def summarize(lines, reader, today):
    salt = secrets.token_bytes(16)
    daily = defaultdict(set)
    views = Counter()
    regions = {}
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
            if not path.startswith('/') or not path.endswith(('/', '.html', '.htm')):
                continue
            day = datetime.strptime(stamp, '%d/%b/%Y:%H:%M:%S %z').astimezone(ZONE).date()
            address = ip_address(ip)
        except ValueError:
            continue
        if not 0 <= (today - day).days < 30:
            continue
        visitor = hashlib.blake2b(address.packed, key=salt, digest_size=16).digest()
        if visitor not in regions:
            regions[visitor] = location(reader, str(address))
        daily[day].add(visitor)
        views[day] += 1
    return daily, views, regions


def report(lines, reader, now):
    today = now.date()
    daily, views, regions = summarize(lines, reader, today)
    print('''<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>访客统计 · ehDonate</title><style>
body{max-width:850px;margin:5vh auto;padding:0 5%;background:#f4f7fa;color:#182f46;font:16px/1.6 system-ui}
small,p{color:#516779}section{background:white;padding:1.3rem;border-radius:16px;margin:20px 0}
table{width:100%;text-align:right;border-collapse:collapse}td,th{padding:7px;border-bottom:1px solid #edf1f4}
td:first-child,th:first-child{text-align:left}meter{width:100%;accent-color:teal}
strong{font-size:1.6rem;color:#08756b}h2{margin:0;font-size:18px}
</style><body><small>ehDonate　/　私有报表</small><h1>访客统计</h1>''')
    print('<p>北京时间', now.strftime('%Y-%m-%d %H:%M'), '生成 · 仅含已读取的日志</p>')
    if not views:
        print('<p>近 30 天未找到符合条件的页面访问，请检查日志路径和格式。</p>')
    for span, title in [(1, '今天'), (7, '近 7 天'), (30, '近 30 天')]:
        days = [d for d in daily if (today - d).days < span]
        unique = set().union(*(daily[d] for d in days))
        counts = Counter(regions[v] for v in unique)
        print(f'<section><h2>{title}</h2><strong>{len(unique):,}</strong> 独立 IP　'
              f'<strong>{sum(views[d] for d in days):,}</strong> 浏览量')
        if counts:
            print('<table><tr><th>国家或地区</th><th>独立 IP</th><th>占比</th></tr>')
            for name, count in counts.most_common():
                print(f'<tr><td>{escape(name)}</td><td>{count:,}</td><td>{count/len(unique):.1%}</td></tr>')
            print('</table>')
        print('</section>')
    print('<section><h2>每日趋势</h2><table><tr><th>日期</th><th></th><th>独立 IP</th><th>浏览量</th></tr>')
    peak = max(map(len, daily.values()), default=1)
    for day in sorted(daily, reverse=True):
        n = len(daily[day])
        print(f'<tr><td>{day:%m-%d}</td><td><meter max="{peak}" value="{n}"></meter></td>'
              f'<td>{n:,}</td><td>{views[day]:,}</td></tr>')
    print('''</table></section><p>各时段分别按 IP 去重。仅统计目录和 HTML 页面成功请求，已过滤常见机器人。
共享网络、代理、动态 IP 和缓存都会影响估算。地区为网络出口所在地。无记录的日期不显示。</p><small>IP Geolocation by <a href="https://db-ip.com/">DB-IP</a></small></body></html>''')


def records(paths):
    for path in paths:
        opener = gzip.open if path.suffix == '.gz' else open
        with opener(path, 'rt', errors='replace') as stream:
            yield from stream


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('database')
    parser.add_argument('logs', nargs='+', type=Path)
    args = parser.parse_args()
    import maxminddb
    with maxminddb.open_database(args.database) as db:
        report(records(args.logs), db, datetime.now(ZONE))
