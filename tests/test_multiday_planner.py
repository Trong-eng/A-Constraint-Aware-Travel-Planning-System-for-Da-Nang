from dataclasses import replace
import random
import unittest

from models import InputError, Place, TripRequest
from multiday_models import MultiDayRequest, ScheduledPlace, TripDay
from multiday_planner import plan_multi_day
from planner import plan_trip
from tests.helpers import make_matrix
from tests.multiday_oracle import exhaustive
from tests.test_multiday_models import place_data, request_data


class MultiDayPlannerTests(unittest.TestCase):
    def test_travel_cap_is_shared_across_days_and_includes_each_return(self):
        data = dict(request_data(), days=[
            {"date": "2026-11-09", "start": "08:00", "end": "09:00"},
            {"date": "2026-11-10", "start": "08:00", "end": "09:00"}])
        places = [ScheduledPlace.from_dict(place_data(p, visit_minutes=40)) for p in ("a", "b")]
        matrix = make_matrix("a", "b")
        # Each visit takes a separate day and 20 travel minutes, including its return.
        for cap, visits, travel in ((30, 1, 20), (39, 1, 20), (40, 2, 40)):
            with self.subTest(cap=cap):
                request = MultiDayRequest.from_dict(dict(data, max_travel_minutes=cap))
                result = plan_multi_day(request, places, matrix)
                self.assertEqual(result.solver.status, "OPTIMAL")
                self.assertEqual(sum(len(day.stops) for day in result.days), visits)
                self.assertEqual(result.total_travel_minutes, travel)

    def test_travel_cap_includes_asymmetric_return_but_excludes_waits_and_visits(self):
        data = dict(request_data(), days=[
            {"date": "2026-11-09", "start": "11:40", "end": "14:15"}])
        place = ScheduledPlace.from_dict(place_data())
        matrix = {"hotel": {"hotel": 0, "a": 10}, "a": {"hotel": 15, "a": 0}}
        for cap, status in ((24, "no_feasible_plan"), (25, "ok")):
            with self.subTest(cap=cap):
                request = MultiDayRequest.from_dict(dict(data, max_travel_minutes=cap))
                result = plan_multi_day(request, [place], matrix)
                self.assertEqual(result.status, status)
                if cap == 25:
                    stop = result.days[0].stops[0]
                    self.assertEqual((stop.arrival_minutes, stop.start_minutes), (710, 780))
                    self.assertEqual(result.days[0].return_minutes, 855)
                    self.assertEqual(result.total_travel_minutes, 25)

    def test_zero_travel_cap_allows_only_free_movement(self):
        request = MultiDayRequest.from_dict(dict(request_data(), max_travel_minutes=0))
        places = [ScheduledPlace.from_dict(place_data(p)) for p in ("a", "b")]
        for minutes, status, visits in ((10, "no_feasible_plan", 0), (0, "ok", 2)):
            with self.subTest(minutes=minutes):
                result = plan_multi_day(request, places, make_matrix("a", "b", minutes=minutes))
                self.assertEqual(result.status, status)
                self.assertEqual(sum(len(day.stops) for day in result.days), visits)
                self.assertEqual(result.total_travel_minutes, 0)

    def test_omitted_null_and_huge_travel_cap_preserve_unrestricted_optimum(self):
        places = [ScheduledPlace.from_dict(place_data(p)) for p in ("a", "b")]
        matrix = make_matrix("a", "b")
        for data in (request_data(), dict(request_data(), max_travel_minutes=None),
                     dict(request_data(), max_travel_minutes=10**100)):
            with self.subTest(cap=data.get("max_travel_minutes", "omitted")):
                result = plan_multi_day(MultiDayRequest.from_dict(data), places, matrix)
                self.assertEqual(result.solver.status, "OPTIMAL")
                self.assertEqual((result.solver.total_utility, result.total_travel_minutes), (4, 30))

    def test_joint_allocation_reserves_first_day_for_day_specific_place(self):
        request = MultiDayRequest.from_dict(dict(request_data(), days=[
            {"date": "2026-11-09", "start": "08:00", "end": "09:00"},
            {"date": "2026-11-10", "start": "08:00", "end": "09:00"}]))
        places = [ScheduledPlace.from_dict(place_data("a", visit_minutes=40)),
                  ScheduledPlace.from_dict(place_data("b", visit_minutes=40,
                      date_overrides={"2026-11-10": []}))]
        result = plan_multi_day(request, places, make_matrix("a", "b"))
        self.assertEqual([[s.place_id for s in d.stops] for d in result.days], [["b"], ["a"]])
        self.assertEqual(result.solver.status, "OPTIMAL")
        self.assertEqual(result.solver.utility_weight, 121)
        self.assertEqual(result.solver.objective_value, 121 * 4 - 40)

    def test_global_budget_and_no_repeat(self):
        request = replace(MultiDayRequest.from_dict(request_data()), budget_vnd=50000)
        places = [ScheduledPlace.from_dict(place_data(p)) for p in ("a", "b")]
        result = plan_multi_day(request, places, make_matrix("a", "b"))
        self.assertEqual(sum(len(d.stops) for d in result.days), 1)
        self.assertEqual(result.total_cost_vnd, 50000)
        self.assertIn("empty_day", [d["status"] for d in result.to_dict()["days"]])
        self.assertEqual(result.status, "ok")

    def test_waits_through_lunch_and_accounts_for_asymmetric_return(self):
        request = replace(MultiDayRequest.from_dict(request_data()),
                          days=(TripDay("2026-11-09", 700, 855),))
        p = ScheduledPlace.from_dict(place_data())
        matrix = {"hotel": {"hotel": 0, "a": 10}, "a": {"hotel": 15, "a": 0}}
        result = plan_multi_day(request, [p], matrix)
        stop = result.days[0].stops[0]
        self.assertEqual(stop.arrival_minutes, 710)
        self.assertEqual(stop.start_minutes, 780)
        self.assertEqual(result.days[0].return_minutes, 855)
        self.assertEqual(result.total_travel_minutes, 25)

    def test_closed_days_empty_catalog_and_no_feasible_visit(self):
        request = MultiDayRequest.from_dict(request_data())
        p = ScheduledPlace.from_dict(place_data(opening_hours={k: [] for k in place_data()["opening_hours"]}))
        for places in ([p], []):
            result = plan_multi_day(request, places, make_matrix("a"))
            self.assertEqual(result.status, "no_feasible_plan")
            self.assertTrue(all(not d.stops for d in result.days))
            self.assertEqual([d.return_minutes for d in result.days], [480, 540])

    def test_one_day_matches_legacy_objective(self):
        request = replace(MultiDayRequest.from_dict(request_data()), days=(TripDay("2026-11-09", 480, 720),))
        ps = [ScheduledPlace.from_dict(place_data(p)) for p in ("a", "b", "c")]
        matrix = make_matrix("a", "b", "c")
        legacy = plan_trip(TripRequest("hotel", 480, 720, 100000, ("history",)),
                           [Place(p.id, p.name, p.tags, 480, 720, p.visit_minutes, p.ticket_vnd) for p in ps], matrix)
        result = plan_multi_day(request, ps, matrix)
        self.assertEqual(result.solver.objective_value, legacy.solver.objective_value)

    def test_matches_independent_oracle_for_small_directed_cases(self):
        rng = random.Random(20261107)
        for case in range(12):
            with self.subTest(case=case):
                request = replace(MultiDayRequest.from_dict(request_data()), budget_vnd=rng.choice([0, 50000, 100000, 200000]))
                ps = [ScheduledPlace.from_dict(place_data(str(i), visit_minutes=rng.choice([30, 90, 150]),
                      ticket_vnd=rng.choice([0, 20000, 50000]), tags=rng.choice([[], ["history"]]),
                      date_overrides={"2026-11-09": []} if i == 0 else {})) for i in range(4)]
                matrix = make_matrix(*(p.id for p in ps))
                for a in matrix:
                    for b in matrix:
                        if a != b:
                            matrix[a][b] = rng.randint(1, 35)
                for cap in (None, 0, rng.randint(15, 80)):
                    with self.subTest(cap=cap):
                        capped = replace(request, max_travel_minutes=cap)
                        expected = exhaustive(capped, ps, matrix)
                        result = plan_multi_day(capped, ps, matrix)
                        self.assertEqual(result.solver.status, "OPTIMAL")
                        self.assertEqual((result.solver.total_utility, result.total_travel_minutes), expected)

    def test_unknown_does_not_claim_infeasibility(self):
        result = plan_multi_day(MultiDayRequest.from_dict(request_data()),
                                [ScheduledPlace.from_dict(place_data())], make_matrix("a"),
                                time_limit_seconds=1e-9)
        self.assertEqual(result.status, "unknown")
        self.assertIsNone(result.solver.total_utility)
        self.assertIsNone(result.solver.best_objective_bound)

    def test_rejects_invalid_limits_and_overflow(self):
        request = MultiDayRequest.from_dict(request_data())
        ps = [ScheduledPlace.from_dict(place_data())]
        for limit in [0, -1, float("nan"), float("inf"), True]:
            with self.subTest(limit=limit), self.assertRaises(InputError):
                plan_multi_day(request, ps, make_matrix("a"), time_limit_seconds=limit)
        with self.assertRaises(InputError):
            plan_multi_day(request, ps, make_matrix("a", minutes=2**62))


if __name__ == "__main__":
    unittest.main()
