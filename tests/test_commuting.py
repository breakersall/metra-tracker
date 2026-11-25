"""The "Commuting today" switch: daily reset and a sticky manual off. No schedule needed.

Run:  PYTHONPATH=<gtfs-rt bindings>:metra_tracker python3 -m unittest tests.test_commuting
"""
import os
import tempfile
import unittest
from datetime import datetime

from app.__main__ import App, Store


class FakePub:
    def __init__(self):
        self.sent = []

    def publish(self, topic, payload, **_):
        self.sent.append((topic, payload))

    @property
    def state(self):
        return [p for t, p in self.sent if t == "metra_tracker/commuting/state"][-1]


def app(tmp, commute_days="weekdays"):
    a = App.__new__(App)
    a.opts = {"commute_days": commute_days}
    a.store = Store(os.path.join(tmp, "state.json"))
    a.pub = FakePub()
    a.seed_events = False
    a.next_due = {"compute": 99}
    return a


def at(day, hour=3):
    return datetime(2026, 11, day, hour, 0)  # 2026-11-23 is a Monday


class CommutingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def switch(self, a, payload):
        a.pub.commands = _Queue([("metra_tracker/commuting/set", payload)])
        a.handle_commands()

    def test_reset_turns_on_weekdays_and_off_weekends(self):
        a = app(self.tmp)
        a.daily_commute_reset(at(27))  # Friday
        self.assertTrue(a.commuting())
        a.daily_commute_reset(at(28))  # Saturday
        self.assertFalse(a.commuting())
        a.daily_commute_reset(at(30))  # Monday
        self.assertTrue(a.commuting())
        self.assertTrue(a.seed_events)
        self.assertEqual(a.pub.state, "ON")

    def test_manual_off_survives_the_daily_reset(self):
        a = app(self.tmp)
        a.daily_commute_reset(at(24))  # Tuesday
        self.switch(a, "OFF")
        for day in (25, 26, 27, 28, 29, 30):
            a.daily_commute_reset(at(day))
            self.assertFalse(a.commuting(), day)
        self.assertEqual(a.pub.state, "OFF")

    def test_manual_on_resumes_the_daily_schedule(self):
        a = app(self.tmp)
        self.switch(a, "OFF")
        a.daily_commute_reset(at(25))
        self.switch(a, "ON")
        self.assertTrue(a.commuting())
        a.daily_commute_reset(at(28))  # Saturday: automatic off still works
        self.assertFalse(a.commuting())
        a.daily_commute_reset(at(30))  # Monday: back on by itself
        self.assertTrue(a.commuting())

    def test_reset_runs_once_a_day_and_not_before_3am(self):
        a = app(self.tmp)
        a.daily_commute_reset(at(24))
        self.switch(a, "ON")
        a.store.data["commuting"] = False  # pretend something else changed it; the reset must not run again today
        a.daily_commute_reset(at(24, 9))
        self.assertFalse(a.commuting())
        a.daily_commute_reset(at(25, 2))
        self.assertFalse(a.commuting())

    def test_manual_off_is_saved_at_once_and_survives_a_restart(self):
        a = app(self.tmp)
        self.switch(a, "OFF")
        b = app(self.tmp)  # add-on restart: reads state.json
        self.assertFalse(b.commuting())
        b.daily_commute_reset(at(25))
        self.assertFalse(b.commuting())


class _Queue:
    def __init__(self, items):
        self.items = list(items)

    def empty(self):
        return not self.items

    def get(self):
        return self.items.pop(0)


if __name__ == "__main__":
    unittest.main()
