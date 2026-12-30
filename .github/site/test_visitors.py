from contextlib import redirect_stdout
from datetime import datetime
from io import StringIO
import unittest
from visitors import report, ZONE


class VisitorsTest(unittest.TestCase):
    def test_private_summary(self):
        def hit(ip, day, path='/', agent='Mozilla'):
            return (f'{ip} - - [{day}/May/2026:17:00:00 +0000] '
                    f'"GET {path} HTTP/2.0" 200 42 "-" "{agent}"')

        ip = '192.0.2.42'
        lines = [hit(ip, 30), hit(ip, 30, '/a.html?secret'), hit(ip, 29),
                 hit(ip, 30, '/file.css'), hit(ip, 30, agent='Googlebot'),
                 hit('2001:db8::1', 21), hit(ip, '01').replace('17:00', '10:00'), 'bad']
        output = StringIO()
        with redirect_stdout(output):
            report(lines, datetime(2026, 5, 31, 10, tzinfo=ZONE))
        html = output.getvalue()
        for name, uv, pv in [('今天', 1, 2), ('近 7 天', 1, 3), ('近 30 天', 2, 4)]:
            self.assertIn(f'{name}</h2><strong>{uv}</strong> 独立 IP　<strong>{pv}</strong>', html)
        for value in [ip, '2001:db8', 'secret']:
            self.assertNotIn(value, html)
        self.assertNotIn('地区', html)
        self.assertIn('<td>/a.html</td><td>1<small>50.0%</small></td>'
                      '<td>1<small>33.3%</small></td><td>1<small>25.0%</small></td>', html)

    def test_calendar(self):
        def hit(stamp):
            return f'192.0.2.1 - - [{stamp}:12:00:00 +0800] "GET / HTTP/2" 200 42 "-" "Mozilla"'

        output = StringIO()
        with redirect_stdout(output):
            report([hit('31/May/2026')] + [hit('01/Jun/2026')] * 2,
                   datetime(2026, 6, 2, 10, tzinfo=ZONE))
        html = output.getvalue()
        self.assertEqual(html.count('<div class="bar '), 30)
        self.assertEqual(html.count('<tr class="older">'), 23)
        self.assertIn('06-02</td><td colspan="3">无记录', html)
        self.assertIn('06-01</td><td>2</td><td>1</td><td>+100.0%', html)

    def test_combined(self):
        def hit(path):
            return f'192.0.2.1 - - [01/Jun/2026:12:00:00 +0800] "GET {path} HTTP/2" 200 42 "-" "Mozilla"'

        output = StringIO()
        with redirect_stdout(output):
            report(map(hit, ['/', '/donate?ref=a', '/benefits', '/stats']),
                   datetime(2026, 6, 1, 15, tzinfo=ZONE), combined=True)
        html = output.getvalue()
        self.assertIn('sinner.ehentai.info + ehentai.club', html)
        self.assertIn('今天</h2><strong>1</strong> 独立 IP　<strong>3</strong>', html)
        self.assertIn('捐赠 /donate</td><td>1<small>33.3%', html)
