"""Construct B5 cases from the selected day's native solver candidates."""

from collections import Counter

from travel_planner.models import Place, format_time, parse_time


PROFILES = {
    "relaxed": {
        "start": "08:00", "end": "18:00", "visit_minutes": 30, "budget_vnd": 700_000,
    },
    "time_windows": {
        "start": "08:00", "end": "14:00", "visit_minutes": 45, "budget_vnd": 300_000,
    },
    "budget_travel": {
        "start": "08:00", "end": "17:00", "visit_minutes": 45, "budget_vnd": 100_000,
        "max_travel_minutes": 60,
    },
    "combined": {
        "start": "14:00", "end": "20:00", "visit_minutes": 60, "budget_vnd": 150_000,
        "max_travel_minutes": 90,
    },
}

REWARD_TAGS = {"uniform": (), "common": ("culture",), "rare": ("wellness",)}


def reward_histogram(places, interests):
    """Count candidates at each utility level using the native solver's score."""
    preferred = set(interests)
    counts = Counter(1 + len(preferred.intersection(place["tags"])) for place in places)
    return {str(score): counts[score] for score in sorted(counts)}


def _sample_places(rng, population, n, reward_mode):
    places = sorted(population, key=lambda place: place["id"])
    sample = rng.sample(places, n)
    if reward_mode == "uniform":
        return sample

    tag, = REWARD_TAGS[reward_mode]
    minimum, maximum = ((n + 2) // 3, n - 1) if reward_mode == "common" else (1, max(1, n // 5))
    matching = [place for place in places if tag in place["tags"]]
    other = [place for place in places if tag not in place["tags"]]
    minimum = max(minimum, n - len(other))
    maximum = min(maximum, len(matching))
    if minimum > maximum:
        return None
    boosted = sum(tag in place["tags"] for place in sample)
    if minimum <= boosted <= maximum:
        return sample
    boosted = min(maximum, max(minimum, boosted))
    return rng.sample(matching, boosted) + rng.sample(other, n - boosted)


def eligible_windows(place, profile):
    """Inclusive ranges of start minutes for a strictly narrower continuous window."""
    if profile not in ("time_windows", "combined") or place.get("access_mode") == "fixed_start":
        return []

    settings = PROFILES[profile]
    duration = settings["visit_minutes"]
    width = duration + 30
    day_start, day_end = parse_time(settings["start"]), parse_time(settings["end"])
    native = Place.from_dict(place, default_visit_minutes=duration)
    cutoff = native.last_admission_minutes
    if cutoff is not None and cutoff < day_start:
        return []

    ranges = []
    for opens, closes in native.windows:
        if closes - opens <= width:
            continue
        # [start, start + width] must overlap the trip for a full visit.
        earliest = max(opens, day_start + duration - width)
        latest = min(closes - width, day_end - duration)
        if cutoff is not None:
            # Preserve the source cutoff inside the new window.
            earliest = max(earliest, cutoff - width)
            latest = min(latest, cutoff)
        if earliest <= latest:
            ranges.append((earliest, latest))
    return ranges


def make_inputs(rng, population, n, profile, reward_mode):
    """Return (native places, interests, narrowed IDs), or None for an impossible mix."""
    if profile not in PROFILES or reward_mode not in REWARD_TAGS:
        raise ValueError("Unknown B5 scenario profile or reward mode.")
    if not 1 <= n <= len(population):
        raise ValueError("B5 case size must be positive and fit the candidate pool.")
    sample = _sample_places(rng, population, n, reward_mode)
    if sample is None:
        return None

    selected = sorted(sample, key=lambda place: place["id"])
    options = {}
    for place in selected:
        ranges = eligible_windows(place, profile)
        if ranges:
            options[place["id"]] = ranges
    narrowed_ids = sorted(rng.sample(list(options), len(options) // 2))
    replacements = {}
    width = PROFILES[profile]["visit_minutes"] + 30
    for place_id in narrowed_ids:
        earliest, latest = rng.choice(options[place_id])
        start = rng.randint(earliest, latest)
        end = start + width
        opens = format_time(start)
        closes = "24:00" if end == 1440 else format_time(end)
        replacements[place_id] = {"open": opens, "close": closes, "windows": [[opens, closes]]}
    places = [{**place, **replacements.get(place["id"], {})} for place in selected]
    return places, list(REWARD_TAGS[reward_mode]), narrowed_ids
