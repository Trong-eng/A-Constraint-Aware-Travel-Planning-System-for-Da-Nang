"""Boundary checks for hourly rain, with no dependency on a changing forecast."""

from dataclasses import replace
import unittest

from travel_planner.greedy_hint import apply_greedy_hint
from travel_planner.models import InputError, Place, TripRequest
from travel_planner.solver import plan_trip
from travel_planner.validator import validate_plan
from travel_planner.weather import apply_weather, peak_probability, validate_weather, weather_windows


def venue(**fields):
    return Place.from_dict({
        "id": "park", "name": "Công viên", "tags": ["nature"], "ticket_vnd": 0,
        "windows": [["08:15", "17:30"]], "environment": "outdoor", **fields,
    }, default_visit_minutes=45)


def solve(place, start, end, duration):
    request = TripRequest("origin", start, end, 0, ("nature",), visit_minutes=duration)
    travel = {"origin": {"origin": 0, place.id: 1}, place.id: {"origin": 1, place.id: 0}}
    plan = plan_trip(request, [place], travel, add_hint=apply_greedy_hint)
    return plan, validate_plan(request, [place], travel, plan)


class WeatherTests(unittest.TestCase):
    # 50% through 11:00, above 50% until 14:00, then 50% again.
    hourly = (50,) * 11 + (51, 99, 65) + (50,) * 10

    def test_peak_includes_every_touched_hour_but_not_the_end_boundary(self):
        self.assertEqual(peak_probability(self.hourly, 600, 660), 50)
        self.assertEqual(peak_probability(self.hourly, 600, 661), 51)
        self.assertEqual(peak_probability(self.hourly, 659, 841), 99)
        self.assertEqual(peak_probability(self.hourly, 840, 900), 50)
        self.assertEqual(peak_probability(self.hourly, 1439, 1440), 50)
        for start, end in ((-1, 1), (600, 600), (700, 600), (1439, 1441)):
            with self.subTest(start=start, end=end), self.assertRaises(InputError):
                peak_probability(self.hourly, start, end)

    def test_no_guess_for_missing_or_malformed_environment_or_forecast(self):
        legacy = Place.from_dict({"id": "x", "name": "x", "tags": [], "open": "08:00",
                                  "close": "13:00", "ticket_vnd": 0, "visit_minutes": 20})
        self.assertIsNone(legacy.environment)
        with self.assertRaises(InputError):
            apply_weather(legacy, self.hourly, 30)
        with self.assertRaises(InputError):
            venue(environment="unknown")
        for hourly in ((), self.hourly[:-1], self.hourly + (0,), (None,) * 24, (True,) * 24,
                       (101,) * 24, (-1,) * 24, (30.5,) * 24):
            with self.subTest(hourly=hourly), self.assertRaises(InputError):
                apply_weather(venue(), hourly, 30)

    def test_outdoor_and_mixed_split_at_rain_and_retain_long_safe_periods(self):
        for environment in ("outdoor", "mixed"):
            with self.subTest(environment=environment):
                original = venue(environment=environment)
                adjusted = apply_weather(original, self.hourly, 90)
                self.assertEqual(adjusted.windows, ((495, 660), (840, 1050)))
                self.assertEqual(original.windows, ((495, 1050),))
                self.assertEqual(weather_windows(original, self.hourly, 166), ((840, 1050),))
                self.assertIsNone(apply_weather(original, self.hourly, 211))
                self.assertIsNone(apply_weather(original, (51,) * 24, 1))
        indoor = venue(environment="indoor")
        self.assertIs(apply_weather(indoor, (100,) * 24, 45), indoor)

    def test_preserves_opening_breaks_and_partial_hours(self):
        split = venue(windows=[["08:15", "09:15"], ["09:30", "11:15"], ["13:45", "14:40"]])
        self.assertEqual(weather_windows(split, self.hourly, 40), ((495, 555), (570, 660), (840, 880)))
        self.assertEqual(weather_windows(split, self.hourly, 90), ((570, 660),))
        self.assertIsNone(apply_weather(split, self.hourly, 91))
        late = venue(windows=[["22:59", "24:00"]])
        self.assertEqual(weather_windows(late, self.hourly, 61), ((1379, 1440),))
        self.assertIsNone(apply_weather(late, self.hourly[:-1] + (90,), 2))

    def test_cutoff_is_latest_start_not_latest_end(self):
        afternoon = venue(windows=[["11:10", "18:00"]], last_admission="14:00")
        adjusted = apply_weather(afternoon, self.hourly, 75)
        self.assertEqual(adjusted.earliest_visit(835, 75), (0, 840, 915))
        self.assertIsNone(adjusted.earliest_visit(841, 75))
        self.assertIsNone(apply_weather(replace(afternoon, last_admission_minutes=839), self.hourly, 75))
        morning = apply_weather(venue(last_admission="13:30"), self.hourly, 45)
        self.assertEqual(morning.windows, ((495, 660),))
        self.assertEqual(morning.last_admission_minutes, 660)

    def test_fixed_shows_are_neither_shifted_nor_shortened(self):
        original = venue(access_mode="fixed_start", environment="mixed",
                         windows=[["10:15", "11:00"], ["11:00", "11:30"],
                                  ["13:59", "14:44"], ["15:00", "15:35"]])
        adjusted = apply_weather(original, self.hourly, 90)
        self.assertEqual(adjusted.windows, ((615, 660), (900, 935)))
        plan, errors = solve(adjusted, 620, 1000, 90)
        self.assertEqual(errors, [])
        self.assertEqual([(s.start_minutes, s.end_minutes) for s in plan.stops], [(900, 935)])
        self.assertEqual(validate_weather([original], {original.id: self.hourly}, plan), [])
        cutoff = replace(original, last_admission_minutes=880)
        self.assertEqual(weather_windows(cutoff, self.hourly, 90), ((615, 660),))
        self.assertIsNone(apply_weather(original, (75,) * 24, 15))

    def test_solver_waits_until_safe_even_if_only_one_minute_would_overlap(self):
        original = venue()
        adjusted = apply_weather(original, self.hourly, 60)
        for departure, deadline, expected in ((599, 950, [(600, 660)]), (600, 950, [(840, 900)]),
                                              (600, 899, [])):
            with self.subTest(departure=departure, deadline=deadline):
                plan, errors = solve(adjusted, departure, deadline, 60)
                self.assertEqual(errors, [])
                self.assertEqual([(s.start_minutes, s.end_minutes) for s in plan.stops], expected)
                self.assertEqual(validate_weather([original], {original.id: self.hourly}, plan), [])

    def test_validator_rejects_original_plan_across_rain_without_using_adjusted_windows(self):
        original = venue()
        plan, errors = solve(original, 600, 720, 60)
        self.assertEqual(errors, [])
        self.assertEqual(plan.stops[0].end_minutes, 661)
        for environment in ("outdoor", "mixed"):
            checked = replace(original, environment=environment)
            errors = validate_weather([checked], {checked.id: self.hourly}, plan)
            self.assertEqual(len(errors), 1)
            self.assertIn("51%", errors[0])
        self.assertTrue(validate_weather([original], {}, plan))
        self.assertTrue(validate_weather([], {}, plan))
        self.assertEqual(validate_weather([replace(original, environment="indoor")], {}, plan), [])
