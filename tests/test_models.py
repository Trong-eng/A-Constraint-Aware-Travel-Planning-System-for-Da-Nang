import unittest

from models import InputError, Place, TripRequest, format_time, parse_time, validate_inputs


def request_data(**overrides):
    data = {
        "origin_id": "hotel", "start": "08:00", "end": "17:00",
        "budget_vnd": 100000, "interests": ["history"],
    }
    return dict(data, **overrides)


def place_data(**overrides):
    data = {
        "id": "a", "name": "Điểm A", "tags": ["history"],
        "open": "09:00", "close": "17:00",
        "visit_minutes": 60, "ticket_vnd": 50000,
    }
    return dict(data, **overrides)


class ModelTests(unittest.TestCase):
    def test_clock_converts_to_minutes_and_back(self):
        self.assertEqual(parse_time("08:05"), 485)
        self.assertEqual(format_time(485), "08:05")
        self.assertEqual(parse_time("23:59"), 1439)

    def test_bad_clocks_are_rejected(self):
        for value in ("8:00", "24:00", "12:60", "-1:00", "08:00:00", 800, None):
            with self.subTest(value=value), self.assertRaises(InputError):
                parse_time(value)
        for value in (-1, 1440, True, 1.5):
            with self.subTest(value=value), self.assertRaises(InputError):
                format_time(value)

    def test_request_and_place_parse_json_values(self):
        request = TripRequest.from_dict(request_data())
        place = Place.from_dict(place_data())
        self.assertEqual((request.start_minutes, request.end_minutes), (480, 1020))
        self.assertEqual(request.interests, ("history",))
        self.assertEqual((place.open_minutes, place.close_minutes), (540, 1020))
        self.assertEqual(place.ticket_vnd, 50000)

    def test_invalid_request_is_rejected(self):
        cases = [
            {"start": "17:00"}, {"start": "18:00"}, {"end": "07:00"},
            {"budget_vnd": -1}, {"budget_vnd": True}, {"budget_vnd": 1.5},
            {"origin_id": " "}, {"interests": "history"}, {"interests": [3]},
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(InputError):
                TripRequest.from_dict(request_data(**case))

    def test_invalid_place_is_rejected(self):
        for case in [
            {"visit_minutes": 0}, {"visit_minutes": -5}, {"ticket_vnd": -1},
            {"close": "08:00"}, {"open": "17:00"}, {"id": ""},
            {"tags": "history"}, {"name": None},
        ]:
            with self.subTest(case=case), self.assertRaises(InputError):
                Place.from_dict(place_data(**case))

    def test_missing_fields_and_wrong_containers_are_rejected(self):
        for factory in (TripRequest.from_dict, Place.from_dict):
            for data in ({}, [], None):
                with self.subTest(factory=factory, data=data), self.assertRaises(InputError):
                    factory(data)

    def test_matrix_must_cover_both_directions_and_valid_minutes(self):
        request = TripRequest.from_dict(request_data())
        places = [Place.from_dict(place_data())]
        for matrix in [
            {}, {"hotel": {"hotel": 0, "a": 10}},
            {"hotel": {"hotel": 0, "a": 10}, "a": {"a": 0}},
            {"hotel": {"hotel": 0, "a": -1}, "a": {"hotel": 10, "a": 0}},
            {"hotel": {"hotel": 0, "a": True}, "a": {"hotel": 10, "a": 0}},
            {"hotel": {"hotel": 1, "a": 10}, "a": {"hotel": 10, "a": 0}},
            [],
        ]:
            with self.subTest(matrix=matrix), self.assertRaises(InputError):
                validate_inputs(request, places, matrix)
        validate_inputs(request, places, {
            "hotel": {"hotel": 0, "a": 10}, "a": {"hotel": 20, "a": 0},
        })

    def test_duplicate_or_origin_place_id_is_rejected(self):
        request = TripRequest.from_dict(request_data())
        place = Place.from_dict(place_data())
        for places in ([place, place], [Place.from_dict(place_data(id="hotel"))]):
            with self.subTest(places=places), self.assertRaises(InputError):
                validate_inputs(request, places, {})


if __name__ == "__main__":
    unittest.main()
