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
        db = {ip: {'country': {'names': {'zh-CN': '测试地区'}}}}
        lines = [hit(ip, 30), hit(ip, 30, '/a.html?secret'), hit(ip, 29),
                 hit(ip, 30, '/file.css'), hit(ip, 30, agent='Googlebot'),
                 hit('2001:db8::1', 21), hit(ip, '01').replace('17:00', '10:00'), 'bad']
        output = StringIO()
        with redirect_stdout(output):
            report(lines, db, datetime(2026, 5, 31, 10, tzinfo=ZONE))
        html = output.getvalue()
        for name, uv, pv in [('今天', 1, 2), ('近 7 天', 1, 3), ('近 30 天', 2, 4)]:
            self.assertIn(f'{name}</h2><strong>{uv}</strong> 独立 IP　<strong>{pv}</strong>', html)
        for value in [ip, '2001:db8', 'secret']:
            self.assertNotIn(value, html)
        for value in ['测试地区', '未知', '50.0%']:
            self.assertIn(value, html)
