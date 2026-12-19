"""A bounded OSRM HTTP client for directed road distances and durations."""

import json
from http.client import HTTPException
from math import isfinite
import time
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen


class RoutingError(RuntimeError):
    """A service or protocol error, distinct from OSRM reporting no route."""


def _nonnegative(value):
    return type(value) in (float, int) and isfinite(value) and value >= 0


class OSRM:
    def __init__(self, endpoint, *, data_version=None):
        address = urlsplit(endpoint)
        if (address.scheme not in {"http", "https"} or address.hostname not in {"localhost", "127.0.0.1", "::1"}
                or address.username or address.password or address.path.strip("/") or address.query or address.fragment):
            raise ValueError("OSRM phải dùng địa chỉ dịch vụ cục bộ.")
        self.endpoint = endpoint.rstrip("/")
        self.data_version = data_version

    def _call(self, service, coordinates, parameters, parse):
        locations = ";".join(f"{lon:.7f},{lat:.7f}" for lon, lat in coordinates)
        query = urlencode({"exclude": "ferry", **parameters})
        url = f"{self.endpoint}/{service}/v1/driving/{locations}?{query}"
        for attempt in range(3):
            try:
                try:
                    with urlopen(url, timeout=12) as response:
                        body = response.read()
                except HTTPError as error:
                    body = error.read()
                    value = json.loads(body)
                    expected = {"table": "NoTable", "nearest": "NoSegment"}[service]
                    if not isinstance(value, dict) or value.get("code") != expected:
                        message = value.get("message") if isinstance(value, dict) else value
                        raise RoutingError(f"HTTP {error.code}: {message}") from error
                value = json.loads(body)
                if not isinstance(value, dict):
                    raise RoutingError("Phản hồi OSRM không phải đối tượng JSON.")
                if self.data_version and value.get("code") == "Ok" and value.get("data_version") != self.data_version:
                    raise RoutingError(
                        f"OSRM đang phục vụ phiên bản {value.get('data_version')!r}, cần {self.data_version!r}."
                    )
                return parse(value)
            except (OSError, ValueError, RoutingError, HTTPException) as error:
                if attempt == 2:
                    raise RoutingError(f"{service}: {error}") from error
                time.sleep(0.25 * (2 ** attempt))

    def nearest(self, coordinate, radius):
        def parse(value):
            if value.get("code") == "NoSegment":
                return {"status": "no_segment"}
            try:
                match = value["waypoints"][0]
                lon, lat = match["location"]
                distance = match["distance"]
                if (value.get("code") != "Ok" or not _nonnegative(distance) or distance > radius
                        or type(lon) not in (int, float) or not -180 <= lon <= 180
                        or type(lat) not in (int, float) or not -90 <= lat <= 90):
                    raise ValueError
            except (KeyError, IndexError, TypeError, ValueError) as error:
                raise RoutingError(f"Phản hồi nearest không hợp lệ ({value.get('code')}).") from error
            return {"status": "snapped", "longitude": lon, "latitude": lat, "distance_m": distance,
                    "street": match.get("name"), "hint": match.get("hint")}

        return self._call("nearest", [coordinate], {"number": 1, "radiuses": radius}, parse)

    def table(self, origins, destinations, radius, hints=None):
        coordinates = list(dict.fromkeys([*origins, *destinations]))
        positions = {point: i for i, point in enumerate(coordinates)}
        parameters = {
            "annotations": "distance,duration",
            "sources": ";".join(str(positions[point]) for point in origins),
            "destinations": ";".join(str(positions[point]) for point in destinations),
            "radiuses": ";".join([str(radius)] * len(coordinates)),
            "skip_waypoints": "true",
        }
        if hints and all(hints.get(point) for point in coordinates):
            parameters["hints"] = ";".join(hints[point] for point in coordinates)
        if len(coordinates) == 1:
            return [[(0, 0)]]

        def parse(value):
            if value.get("code") != "Ok" or value.get("fallback_speed_cells"):
                raise RoutingError(f"Phản hồi table không hợp lệ ({value.get('code')}).")
            try:
                distances, durations = value["distances"], value["durations"]
                if len(distances) != len(origins) or len(durations) != len(origins):
                    raise ValueError
                cells = []
                for metres, seconds in zip(distances, durations, strict=True):
                    if len(metres) != len(destinations) or len(seconds) != len(destinations):
                        raise ValueError
                    pairs = list(zip(metres, seconds, strict=True))
                    if any((m, s) != (None, None) and not (_nonnegative(m) and _nonnegative(s)) for m, s in pairs):
                        raise ValueError
                    cells.append(pairs)
            except (KeyError, TypeError, ValueError) as error:
                raise RoutingError("Kích thước hoặc giá trị ma trận OSRM không hợp lệ.") from error
            return cells

        return self._call("table", coordinates, parameters, parse)
