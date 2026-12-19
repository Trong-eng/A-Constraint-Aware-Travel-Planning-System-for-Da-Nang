from datetime import date
import unittest

from data_pipeline.catalog.enrichment import project_evidence


def claim(**fields):
    return {"status": "known", "condition": "Giá và giờ do đơn vị công bố.", "evidence": [], **fields}


class EnrichmentTests(unittest.TestCase):
    def test_keeps_an_open_ended_access_restriction_in_the_dated_catalog(self):
        reference = date(2026, 12, 5)
        restriction = "Tạm dừng đón khách đến khi có thông báo mới."
        base = {"park": {"ticket": claim(amount_vnd=0), "hours": claim(windows=[["08:00", "17:00"]])}}
        patch = {"park": {"hours": claim(status="unknown", windows=[], condition=restriction,
                                        applies_regularly=True, valid_from="2026-11-10")}}
        for day in (reference, date(2027, 1, 1)):
            with self.subTest(day=day):
                hours = project_evidence(base, patch, day, reference)["park"]["hours"]
                self.assertEqual((hours["status"], hours["condition"]), ("unknown", restriction))

    def test_projects_only_supported_days_and_respects_dated_exception(self):
        saturday = date(2026, 12, 5)
        friday = date(2026, 12, 4)
        sunday = date(2026, 12, 6)
        base = {"park": {"ticket": claim(amount_vnd=100000), "hours": claim(windows=[["07:00", "14:00"]])}}
        patch = {"park": {
            "ticket": claim(amount_vnd=110000, applies_regularly=True),
            "hours": claim(windows=[["08:00", "15:00"]], weekly_windows={
                "fri": [["08:30", "16:00"]], "sat": [["08:00", "15:00"]], "sun": [],
            }, date_overrides={"2026-12-05": []}),
        }}
        self.assertEqual(project_evidence(base, patch, friday, saturday)["park"]["hours"]["windows"],
                         [["08:30", "16:00"]])
        result = project_evidence(base, patch, saturday, saturday)["park"]
        self.assertEqual((result["ticket"]["amount_vnd"], result["hours"]["status"]), (110000, "closed"))
        self.assertEqual(project_evidence(base, patch, sunday, saturday)["park"]["hours"]["status"], "closed")
        self.assertEqual(project_evidence(base, patch, date(2026, 12, 7), saturday)["park"]["hours"]["status"],
                         "unknown")

    def test_does_not_carry_a_date_specific_quote_to_another_day(self):
        saturday = date(2026, 12, 5)
        friday = date(2026, 12, 4)
        base = {"show": {"ticket": claim(amount_vnd=300000), "hours": claim(windows=[["10:00", "11:00"]])}}
        patch = {"show": {"ticket": claim(amount_vnd=400000)}}
        self.assertEqual(project_evidence(base, patch, saturday, saturday)["show"]["ticket"]["amount_vnd"],
                         400000)
        result = project_evidence(base, patch, friday, saturday)["show"]
        self.assertEqual((result["ticket"]["amount_vnd"], result["hours"]["status"]), (None, "unknown"))

    def test_applies_tariff_and_hours_during_the_documented_period(self):
        saturday = date(2026, 12, 5)
        base = {"park": {"ticket": claim(amount_vnd=100000), "hours": claim(windows=[["07:00", "14:00"]])}}
        patch = {"park": {
            "ticket": claim(amount_vnd=110000, applies_regularly=True, valid_through="2026-12-06"),
            "hours": claim(windows=[["08:00", "15:00"]], weekly_windows={"mon": [["08:00", "15:00"]]},
                           valid_through="2026-12-06"),
        }}
        result = project_evidence(base, patch, date(2026, 12, 7), saturday)["park"]
        self.assertEqual((result["ticket"]["amount_vnd"], result["hours"]["status"]), (None, "unknown"))

    def test_uses_seasonal_schedule_and_weekday_price(self):
        saturday = date(2026, 12, 5)
        base = {"park": {"ticket": claim(amount_vnd=100000), "hours": claim(windows=[["07:00", "14:00"]])}}
        patch = {"park": {
            "ticket": claim(amount_vnd=200000, weekly_amount_vnd={"fri": 180000, "sat": 200000}),
            "hours": claim(windows=[["08:00", "15:00"]], seasonal_windows=[
                {"start_month": 10, "end_month": 2, "weekly_windows": {"fri": [["07:30", "17:30"]]}},
                {"start_month": 3, "end_month": 9, "weekly_windows": {"fri": [["07:30", "18:30"]]}},
            ]),
        }}
        winter = project_evidence(base, patch, date(2026, 12, 4), saturday)["park"]
        self.assertEqual((winter["ticket"]["amount_vnd"], winter["hours"]["windows"]),
                         (180000, [["07:30", "17:30"]]))
        summer = project_evidence(base, patch, date(2027, 7, 2), saturday)["park"]
        self.assertEqual(summer["hours"]["windows"], [["07:30", "18:30"]])
