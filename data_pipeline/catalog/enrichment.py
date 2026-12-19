"""Apply verified tariffs and opening schedules to the requested local date."""

import hashlib
import json

from ..paths import VISIT_RULES
from ..routing.matrix import _write
from ..snapshot import _snapshot_dir
from .visit import EVIDENCE_FILES, _date, _evidence, _eligibility_csv, _json, bind_catalog


WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
FIELDS = ("ticket", "hours")


def _project_claim(claim, field, visit_date, reference_date):
    if claim is None:
        return None
    start, end = claim.get("valid_from"), claim.get("valid_through")
    if ((start and visit_date < _date(start)) or (end and visit_date > _date(end))):
        return None
    day = WEEKDAYS[visit_date.weekday()]
    if field == "hours":
        overrides = claim.get("date_overrides", {})
        recurring = claim.get("weekly_windows", {})
        month = visit_date.month
        for season in claim.get("seasonal_windows", []):
            first, last = season["start_month"], season["end_month"]
            if not 1 <= first <= 12 or not 1 <= last <= 12:
                raise ValueError("Khoảng tháng của lịch theo mùa không hợp lệ.")
            if first <= month <= last or (first > last and (month >= first or month <= last)):
                recurring = season["weekly_windows"]
                break
        if set(recurring) - set(WEEKDAYS):
            raise ValueError("Lịch theo tuần có mã thứ không hợp lệ.")
        month_closure = visit_date.day in claim.get("closed_month_days", [])
        if visit_date.isoformat() in overrides or month_closure or day in recurring:
            windows = overrides.get(visit_date.isoformat(), [] if month_closure else recurring.get(day))
            result = {**claim, "status": "known" if windows else "closed", "windows": windows}
            if not windows:
                result.pop("last_admission", None)
            return result
    else:
        date_amounts = claim.get("date_amounts", {})
        annual_amounts = claim.get("annual_amounts", {})
        weekly_amounts = claim.get("weekly_amount_vnd", {})
        if set(weekly_amounts) - set(WEEKDAYS):
            raise ValueError("Biểu phí theo tuần có mã thứ không hợp lệ.")
        for amounts, key in ((date_amounts, visit_date.isoformat()),
                             (annual_amounts, visit_date.strftime("%m-%d")), (weekly_amounts, day)):
            if key in amounts:
                return {**claim, "status": "known", "amount_vnd": amounts[key]}
    if claim.get("applies_regularly") is True:
        return claim
    observed_for = claim.get("observed_for", reference_date.isoformat())
    return claim if visit_date == _date(observed_for) else None


def project_evidence(original, amendments, visit_date, reference_date):
    """Keep date-scoped evidence for its date and resolve stated weekly schedules."""
    if set(amendments) - set(original):
        raise ValueError("Căn cứ bổ sung chứa mã địa điểm ngoài snapshot.")
    result = {}
    for pid, row in original.items():
        patch = amendments.get(pid, {})
        if patch.keys() - set(FIELDS):
            raise ValueError(f"{pid}: trường căn cứ không hợp lệ.")
        projected = {}
        for field in FIELDS:
            new = _project_claim(patch.get(field), field, visit_date, reference_date)
            old = _project_claim(row[field], field, visit_date, reference_date)
            missing = {
                "status": "unknown", "evidence": [],
                "condition": "Chưa có dữ liệu đã kiểm chứng áp dụng cho ngày yêu cầu.",
                **({"amount_vnd": None} if field == "ticket" else {"windows": []}),
            }
            projected[field] = new or old or missing
        result[pid] = projected
    return result


def enriched_catalog(data, manifest, request):
    """Return the saved matrix path, its checked bytes, and the projected catalog bytes."""
    root = data / "enriched"
    research = json.loads((root / "research.json").read_bytes())
    if research["format"] != 1 or research["snapshot_id"] != manifest["snapshot_id"]:
        raise ValueError("Bộ dữ liệu bổ sung không khớp snapshot được yêu cầu.")
    visit_on = _date(request["visit_date"])
    checked_on = _date(research["checked_on"])
    if visit_on < checked_on:
        raise ValueError(f"Dữ liệu bổ sung áp dụng cho yêu cầu từ {research['checked_on']}.")
    base_case = json.loads((VISIT_RULES / "visit_case.json").read_bytes())
    reference_date = _date(base_case["visit_date"])
    original = _evidence(EVIDENCE_FILES, base_case)
    if (selected_ids := research.get("place_ids")) is not None:
        selected = set(selected_ids)
        if not selected <= original.keys() or len(selected) != len(selected_ids):
            raise ValueError("Danh sách bổ sung có mã trùng hoặc ngoài snapshot.")
        original = {pid: row for pid, row in original.items() if pid in selected}
    evidence = project_evidence(original, research["places"], visit_on, reference_date)
    case = {**base_case, "visit_date": visit_on.isoformat(), "checked_on": checked_on.isoformat()}
    taxonomy = json.loads((VISIT_RULES / "visit_taxonomy.json").read_bytes())
    snapshot = _snapshot_dir(data, research["snapshot_id"])
    matrix_path = root / "matrix.json"
    matrix_bytes = matrix_path.read_bytes()
    if hashlib.sha256(matrix_bytes).hexdigest() != research["matrix_sha256"]:
        raise ValueError("SHA-256 của ma trận không khớp bản dữ liệu bổ sung.")
    catalog = bind_catalog(snapshot, manifest, matrix_bytes, evidence, case, taxonomy,
                           selected_ids=selected_ids)
    return matrix_path, matrix_bytes, _json(catalog).encode("utf-8")


def enriched_paths(data, manifest, request):
    """Materialize the catalog, coverage, and eligibility report for a requested date."""
    matrix_path, _, content = enriched_catalog(data, manifest, request)
    key = hashlib.sha256(content).hexdigest()
    folder = data / "enriched" / "dated" / request["visit_date"] / key
    catalog_path = folder / "catalog.json"
    if not catalog_path.is_file() or catalog_path.read_bytes() != content:
        catalog = json.loads(content)
        _write(folder / "eligibility.csv", _eligibility_csv(catalog["places"]))
        _write(folder / "coverage.json", _json(catalog["coverage"]))
        _write(catalog_path, content.decode("utf-8"))
    return matrix_path, catalog_path
