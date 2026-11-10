from dataclasses import replace
import unittest

from models import InputError
from multiday_models import MultiDayRequest, ScheduledPlace, validate_multiday_inputs


def request_data():
    return {"origin_id": "hotel", "budget_vnd": 100000, "interests": ["history"],
            "days": [{"date": "2026-11-09", "start": "08:00", "end": "12:00"},
                     {"date": "2026-11-10", "start": "09:00", "end": "13:00"}]}


def place_data(place_id="a", **overrides):
    data = {"id": place_id, "name": place_id, "tags": ["history"],
            "visit_minutes": 60, "ticket_vnd": 50000,
            "opening_hours": {key: [["08:00", "12:00"], ["13:00", "17:00"]]
                              for key in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}}
    return dict(data, **overrides)


class MultiDayModelTests(unittest.TestCase):
    def test_optional_travel_cap_defaults_to_none_and_preserves_integers(self):
        request = MultiDayRequest.from_dict(request_data())
        self.assertIsNone(request.max_travel_minutes)
        direct = MultiDayRequest(request.origin_id, request.days,
                                 request.budget_vnd, request.interests)
        self.assertIsNone(direct.max_travel_minutes)
        for cap in (None, 0, 25, 10**100):
            with self.subTest(cap=cap):
                parsed = MultiDayRequest.from_dict(dict(request_data(), max_travel_minutes=cap))
                self.assertEqual(parsed.max_travel_minutes, cap)
                self.assertEqual(replace(request, max_travel_minutes=cap).max_travel_minutes, cap)

    def test_reject_invalid_travel_cap_from_json_and_direct_construction(self):
        request = MultiDayRequest.from_dict(request_data())
        for cap in (-1, True, False, 0.0, 1.5, "25"):
            with self.subTest(cap=cap, source="json"), self.assertRaises(InputError):
                MultiDayRequest.from_dict(dict(request_data(), max_travel_minutes=cap))
            with self.subTest(cap=cap, source="constructor"), self.assertRaises(InputError):
                replace(request, max_travel_minutes=cap)

    def test_day_windows_and_override_closed(self):
        place = ScheduledPlace.from_dict(place_data(date_overrides={"2026-11-09": []}))
        self.assertEqual(place.windows_on("2026-11-09"), ())
        self.assertEqual(place.windows_on("2026-11-10"), ((480, 720), (780, 1020)))
        req = MultiDayRequest.from_dict(request_data())
        self.assertEqual([d.date for d in req.days], ["2026-11-09", "2026-11-10"])

    def test_reject_bad_dates_order_and_empty_days(self):
        for days in ([], [{"date": "20261109", "start": "08:00", "end": "12:00"}],
                     [{"date": "2026-02-30", "start": "08:00", "end": "12:00"}],
                     request_data()["days"][::-1], [request_data()["days"][0]] * 2):
            with self.subTest(days=days), self.assertRaises(InputError):
                MultiDayRequest.from_dict(dict(request_data(), days=days))

    def test_reject_missing_or_overlapping_windows(self):
        for hours in ({"mon": []}, {key: [["09:00", "13:00"], ["12:00", "14:00"]]
                                   for key in place_data()["opening_hours"]}):
            with self.subTest(hours=hours), self.assertRaises(InputError):
                ScheduledPlace.from_dict(place_data(opening_hours=hours))
        with self.assertRaises(InputError):
            ScheduledPlace.from_dict(place_data(date_overrides={"tomorrow": []}))

    def test_reject_invalid_day_budget_and_duration(self):
        for bad in (-1, True, 1.5):
            with self.subTest(budget=bad), self.assertRaises(InputError):
                MultiDayRequest.from_dict(dict(request_data(), budget_vnd=bad))
        with self.assertRaises(InputError):
            ScheduledPlace.from_dict(place_data(visit_minutes=0))
        with self.assertRaises(InputError):
            MultiDayRequest.from_dict(dict(request_data(), days=[{
                "date": "2026-11-09", "start": "17:00", "end": "08:00"}]))

    def test_matrix_missing_negative_diagonal_and_duplicate(self):
        req = MultiDayRequest.from_dict(request_data())
        place = ScheduledPlace.from_dict(place_data())
        good = {"hotel": {"hotel": 0, "a": 10}, "a": {"hotel": 15, "a": 0}}
        validate_multiday_inputs(req, [place], good)
        for bad in ({}, {"hotel": {"hotel": 0, "a": -1}, "a": good["a"]},
                    {"hotel": {"hotel": 1, "a": 10}, "a": good["a"]}):
            with self.subTest(matrix=bad), self.assertRaises(InputError):
                validate_multiday_inputs(req, [place], bad)
        with self.assertRaises(InputError):
            validate_multiday_inputs(req, [place, place], good)


if __name__ == "__main__":
    unittest.main()
