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
