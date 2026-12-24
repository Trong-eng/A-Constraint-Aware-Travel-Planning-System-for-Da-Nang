"""Local HTTP entry point for the Đà Nẵng demo and its built React app."""

import json
import logging
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from travel_planner.models import InputError
from travel_planner.solver import SolverError

from .forecast import ForecastError, date_limits, local_today
from .planning import DEFAULT_TIME_LIMIT_SECONDS, catalog_for_demo, solve_trip


app = FastAPI(title="Lập lịch du lịch Đà Nẵng")
logger = logging.getLogger(__name__)


class PlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    visit_date: str
    origin_id: str
    start: str
    end: str
    budget_vnd: int = Field(ge=0)
    interests: list[str]
    visit_minutes: int = Field(gt=0, le=1440)
    max_travel_minutes: int | None = Field(default=None, ge=0)
    time_limit_seconds: int = Field(default=DEFAULT_TIME_LIMIT_SECONDS, gt=1)


@app.exception_handler(RequestValidationError)
async def invalid_fields(request: Request, exc: RequestValidationError):
    messages = {
        "visit_date": "Hãy chọn ngày tham quan.",
        "origin_id": "Hãy chọn một điểm xuất phát.",
        "start": "Hãy nhập giờ xuất phát.",
        "end": "Hãy nhập hạn quay về.",
        "budget_vnd": "Ngân sách vé phải là số nguyên không âm.",
        "interests": "Hãy gửi danh sách sở thích, có thể để danh sách trống.",
        "visit_minutes": "Thời lượng tham quan phải từ 1 đến 1.440 phút.",
        "max_travel_minutes": "Giới hạn đi đường phải là số phút nguyên không âm hoặc để trống.",
        "time_limit_seconds": "Thời gian giải tối đa phải là số nguyên lớn hơn 1 giây.",
    }
    location = exc.errors()[0]["loc"]
    field = location[1] if len(location) > 1 else None
    message = messages.get(field, "Dữ liệu gửi lên không hợp lệ. Hãy kiểm tra lại yêu cầu.")
    return JSONResponse(status_code=422, content={"detail": message})


@lru_cache(maxsize=1)
def _catalog_with_guides():
    """Attach the local reading material only to the public catalogue, never to solver inputs."""
    data = catalog_for_demo()
    guides = json.loads(Path(__file__).with_name("guides.json").read_text(encoding="utf-8"))
    places = []
    for place in data["places"]:
        if place["origin_only"]:
            places.append(place)
            continue
        guide = guides[place["id"]]
        places.append({**place, "guide": {"description": guide["description"], "url": guide["url"]}})
    return {**data, "places": places}


@app.get("/api/catalog")
def catalog():
    data = _catalog_with_guides()
    today = local_today()
    first, last = date_limits(today, data["min_date"])
    return {**data, "today": today.isoformat(), "min_date": first.isoformat(),
            "max_date": last.isoformat(), "default_date": (today + timedelta(days=1)).isoformat()}


@app.post("/api/plan")
def plan(body: PlanRequest):
    try:
        return solve_trip(body.model_dump(exclude_none=True, exclude_unset=True))
    except InputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ForecastError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (SolverError, ValueError, OSError) as exc:
        logger.exception("Không thể lập lịch")
        raise HTTPException(status_code=500, detail="Không thể xử lý bộ dữ liệu hoặc kiểm tra lịch.") from exc


dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
