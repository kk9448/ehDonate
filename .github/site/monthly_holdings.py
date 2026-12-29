"""Freeze one pair of public 13F snapshots per Beijing calendar month."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.request import urlopen

snapshot = Path(__file__).with_name('monthly-holdings.json')


def download(name):
    with urlopen('https://ehentai.club/' + name, timeout=60) as response:
        return json.load(response)


def refresh():
    month = datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m')
    previous = json.loads(snapshot.read_text())
    if previous['month'] >= month:
        return
    main = download('holdings.json')
    extra = download('institution-data.json')
    end = extra['end']
    if (not main['cards'] or not extra['cards'] or end < previous['end']
            or any(c['now']['end'] != end for c in main['cards'])):
        raise ValueError('Incomplete or inconsistent 13F quarter')
    for card in main['cards'] + extra['cards']:
        if not card.get('now') or card['now']['end'] != end:
            continue
        for period in (card['now'], card['prev']):
            if not period['rows'] or any(len(row) < 5 for row in period['rows']):
                raise ValueError('Invalid holdings rows')
    snapshot.write_text(json.dumps(dict(month=month, end=end, main=main['cards'],
                                        extra=extra['cards']), ensure_ascii=False))


if __name__ == '__main__':
    try:
        refresh()
    except Exception as error:
        print(f'::warning::Keeping last monthly holdings snapshot: {error}')
