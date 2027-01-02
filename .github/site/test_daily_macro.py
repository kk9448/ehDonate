import unittest
from datetime import date, timedelta
from decimal import Decimal

from daily_macro import update, TOPICS


class DailyNotes(unittest.TestCase):
    day = date(2026, 12, 29)

    @staticmethod
    def points(code, day):
        return [(day - timedelta(days=i), Decimal('3.75') - Decimal(i)/100)
                for i in reversed(range(20))]

    def test_rotation_and_idempotence(self):
        history = []
        for i in range(8):
            day = self.day + timedelta(days=i)
            history = update(history, day, self.points)
            self.assertIs(update(history, day, self.fail), history)
        self.assertEqual(len(history), 8)
        self.assertEqual(len({item['source'] for item in history}), len(TOPICS))
        self.assertEqual(history[-1]['date'], self.day.isoformat())

    def test_no_stale_or_duplicate_observations(self):
        original = update([], self.day, self.points)
        def frozen(code, day):
            if original[0]['source'].endswith('/' + code):
                return self.points(code, self.day)
            return self.points(code, day - timedelta(days=20))
        self.assertIs(update(original, self.day + timedelta(days=7), frozen), original)

    def test_flat_window(self):
        def flat(code, day):
            return [(d, Decimal(3)) for d, _ in self.points(code, day)]
        self.assertIn('持平', update([], self.day, flat)[0]['title'])

    def test_table_uses_actual_observations(self):
        from daily_macro import historical_notes
        oil, spread = sorted(historical_notes(), key=lambda a: a['date'], reverse=True)
        self.assertEqual(oil['table'][-1], ['2026-12-22', '86.64 美元/桶', '上升 2.17 美元/桶'])
        self.assertIn('11.46%', str(oil['sections']))
        self.assertEqual(spread['table'][-2:], [
            ['2026-12-24', '19 基点', '上升 2 个基点'],
            ['2026-12-28', '19 基点', '持平']])
        self.assertIn('62.5%', str(spread['sections']))

    def test_table_for_every_topic(self):
        from daily_macro import note
        for topic in TOPICS:
            item = note(topic, self.points(topic[0], self.day), self.day)
            self.assertEqual(len(item['table']), 7)
            self.assertEqual(item['table'][-1][0], item['observed'])
            self.assertEqual(item['table'][-1][1], item['rows'][1][1])
            self.assertIn('上升 1 个基点' if topic[3] == '%' else '上升 0.01', item['table'][-1][2])

    def test_chart_history_and_flat_series(self):
        from daily_macro import historical_notes, note
        from macro_chart import render_chart
        for article in historical_notes():
            data = article['trend_points']
            self.assertEqual(len(data), 20)
            self.assertEqual([[d, label] for d, _, label in data[-6:]],
                             [row[:2] for row in article['table'][1:]])
            self.assertEqual(render_chart(data).count('data-label='), 20)
        flat = [(d, Decimal('2.5')) for d, _ in self.points('DGS10', self.day)]
        chart = render_chart(note(TOPICS[0], flat, self.day)['trend_points'])
        self.assertEqual(chart.count('top:50.000%'), 20)
        self.assertEqual(render_chart([]), '')


class MarketPhotos(unittest.TestCase):
    def test_each_published_topic_has_distinct_artwork(self):
        import json
        from pathlib import Path
        from macro_chart import PREVIEW_ART, render_preview

        articles = json.loads(Path(__file__).with_name('macro.json').read_text())
        keys = {row[0] for row in TOPICS} | {a['topic'] for a in articles}
        self.assertEqual(len(keys), len({PREVIEW_ART[k].split()[-1] for k in keys}))
        for key, *_ in TOPICS:
            html = render_preview(dict(source='series/' + key, metric=key, value='1'),
                                  [('a', '0'), ('b', '1')], [])
            self.assertIn('preview ' + PREVIEW_ART[key], html)
            self.assertNotRegex(html, r'<small|[0-9]\s*[月日]|Q[1-4]')
        for article in articles:
            html = render_preview(article, [], article['table'][1:])
            self.assertIn('preview ' + PREVIEW_ART[article['topic']], html)
            self.assertNotRegex(html, r'<small|[0-9]\s*[月日]|Q[1-4]')
