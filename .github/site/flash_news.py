"""Refresh the Chinese news snapshot without changing live quote data."""
import html
import json
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlencode, urlsplit

SNAPSHOT = Path(__file__).with_name('flash-zh.json')
SYMBOLS = 'NVDA MSFT MU AVGO AAPL TSLA GOOGL AMZN META SPY'.split()


def get(url):
    return subprocess.check_output(['curl', '-fsSL', '-A', 'Mozilla/5.0', '--max-time', '20', '--retry', '1',
                                    '--proto', '=https', url])


def rss(url, source, symbol):
    for item in ET.fromstring(get(url)).findall('./channel/item'):
        link = item.findtext('link', '').strip()
        title = html.unescape(item.findtext('title', '')).strip()
        if not title or not link.startswith('https://'):
            continue
        summary = html.unescape(re.sub('<[^>]+>', '', item.findtext('description', ''))).strip()
        stamp = int(parsedate_to_datetime(item.findtext('pubDate')).timestamp())
        yield [stamp, title, link, symbol, source, summary[:500] if summary != title else '']


def translate(lines):
    query = urlencode(dict(client='gtx', sl='en', tl='zh-CN', dt='t', q='\n'.join(lines)))
    parts = json.loads(get('https://translate.googleapis.com/translate_a/single?' + query))[0]
    result = ''.join(x[0] for x in parts).strip().splitlines()
    if len(result) != len(lines) or any(not re.search('[一-龥]', line) for line in result):
        raise ValueError('Incomplete translation')
    return result


def recent(items):
    # Keep the less frequent Fed announcements visible in the macro channel.
    ordered = sorted(items, reverse=True)
    macro = [r for r in ordered if r[3] == 'Fed'][:20]
    stocks = [r for r in ordered if r[3] != 'Fed'][:230]
    return sorted(stocks + macro, reverse=True)


def refresh():
    old = json.loads(SNAPSHOT.read_text()) if SNAPSHOT.exists() else {'news': []}
    saved = {row[2]: row for row in old['news']}
    incoming = {}
    feeds = [('https://www.federalreserve.gov/feeds/press_all.xml', '美联储', 'Fed')]
    feeds.extend((f'https://finance.yahoo.com/rss/headline?s={symbol}', 'Yahoo Finance', symbol)
                 for symbol in SYMBOLS)
    for feed in feeds:
        try:
            for row in rss(*feed):
                incoming.setdefault(row[2], row)
        except (ValueError, TypeError, ET.ParseError, subprocess.CalledProcessError):
            print('Skipped feed:', feed[0])
    try:
        for stamp, title, link, tag in json.loads(get('https://sinner.ehentai.info/flash.json'))['news']:
            if urlsplit(link).scheme == 'https':
                incoming.setdefault(link, [stamp, title, link, tag, '美联储' if tag == 'Fed' else 'Yahoo Finance', ''])
    except (ValueError, KeyError, subprocess.CalledProcessError):
        print('Skipped legacy feed')
    pending = [r for r in recent(incoming.values()) if r[2] not in saved]
    texts = list(dict.fromkeys(' '.join(s.split()) for r in pending for s in (r[1], r[5]) if s))
    translated = {}
    while texts:
        batch = []
        while texts and sum(map(len, batch)) + len(texts[0]) < 1400:
            batch.append(texts.pop(0))
        if not batch:
            texts.pop(0)
            continue
        try:
            translated.update(zip(batch, translate(batch)))
        except (ValueError, TypeError, IndexError, subprocess.CalledProcessError):
            print('Skipped incomplete batch', len(batch))
    for stamp, title, link, tag, source, summary in pending:
        zh = translated.get(' '.join(title.split()))
        if zh:
            saved[link] = [stamp, zh, link, tag, source, translated.get(' '.join(summary.split()), ''), title]
    rows = recent(saved.values())
    if not any(r[3] != 'Fed' for r in incoming.values()) or not rows or (
            pending and not any(r[2] in saved for r in pending)):
        raise RuntimeError('News refresh failed, keeping previous snapshot')
    print(len(rows), 'Chinese headlines')
    if rows != old['news']:
        SNAPSHOT.write_text(json.dumps(dict(updated=int(time.time()), news=rows), ensure_ascii=False) + '\n')


if __name__ == '__main__':
    refresh()
