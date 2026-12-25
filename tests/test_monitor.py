"""Testes locais. Não ativam o indicador da sessão nem consultam o driver NVIDIA."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import monitor as m
import sensores as s
import painel as p


class MonitorTest(unittest.TestCase):
    def test_missing_and_invalid_temperature(self):
        for value, expected in [(None, None), (160000, None), (61400, 61.4)]:
            with patch.object(s, "num", return_value=value):
                self.assertEqual(s.temp("sensor"), expected)

    def test_resting_gpu(self):
        with patch.object(s, "read", return_value="suspended"), patch.object(
            s.subprocess, "run"
        ) as run:
            sensor = s.Sensors()
            with patch.object(sensor.pool, "submit") as submit:
                self.assertEqual(sensor.gpu(), (None, "Repouso"))
                self.assertIsNone(s.gpu_temperature())
                run.assert_not_called()
                submit.assert_not_called()

    def test_alarm(self):
        alarm = SimpleNamespace(
            alert=True, high=None, last_alert=-1000, send_notification=Mock()
        )
        with patch.object(m.time, "monotonic", side_effect=[0, 9, 10, 100, 310, 311]):
            for temp, count in [(95, 0), (96, 0), (95, 1), (99, 1), (97, 2), (80, 2)]:
                m.Monitor.check_alert(alarm, temp)
                self.assertEqual(alarm.send_notification.call_count, count)
        self.assertIsNone(alarm.high)

    def test_chart(self):
        chart = m.Chart(None)
        for i, span in enumerate(p.SPAN):
            chart.press(None, SimpleNamespace(x=350 + 60 * i, y=20, button=1))
            self.assertEqual(chart.span, span)
        for i, key in enumerate(p.TYPES):
            chart.press(None, SimpleNamespace(x=200, y=300 + 40 * i, button=1))
            self.assertEqual(chart.key, key)
            sample = dict(
                time=120,
                cpu=54,
                gpu=None,
                ssd=None,
                wifi=None,
                cores=[],
                ram=4,
                total=16,
                usage=None,
                state="Repouso",
            )
            surface = p.cairo.ImageSurface(p.cairo.FORMAT_ARGB32, p.W, p.H)
            p.render(p.cairo.Context(surface), [sample], key, 60, "CPU", [])
        chart.destroy()


if __name__ == "__main__":
    unittest.main()
