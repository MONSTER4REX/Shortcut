"""Small, dependency-free geometry helpers (local equirectangular projection, metres).

Accurate to well under 1% over the ~2 km pilot area, which is all the prototype needs.
Coordinates are always (lng, lat) in GeoJSON order unless a name says otherwise.
"""
import math

R = 6371008.8


def haversine(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


class LocalFrame:
    """Projects lng/lat to metres around a reference point."""

    def __init__(self, lat0: float, lng0: float):
        self.lat0, self.lng0 = lat0, lng0
        self.kx = math.cos(math.radians(lat0)) * math.pi * R / 180
        self.ky = math.pi * R / 180

    def to_xy(self, lng: float, lat: float) -> tuple[float, float]:
        return ((lng - self.lng0) * self.kx, (lat - self.lat0) * self.ky)

    def to_lnglat(self, x: float, y: float) -> tuple[float, float]:
        return (round(self.lng0 + x / self.kx, 7), round(self.lat0 + y / self.ky, 7))


def polyline_length(coords: list[list[float]]) -> float:
    return sum(haversine(a[1], a[0], b[1], b[0]) for a, b in zip(coords, coords[1:]))


def bearing(a: list[float], b: list[float]) -> float:
    """Initial bearing in degrees from a to b (lng, lat)."""
    lat1, lat2 = math.radians(a[1]), math.radians(b[1])
    dl = math.radians(b[0] - a[0])
    x = math.sin(dl) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def turn_angle(b_in: float, b_out: float) -> float:
    """Signed turn in degrees: negative = left, positive = right."""
    return (b_out - b_in + 540) % 360 - 180


def classify_turn(angle: float) -> str:
    if abs(angle) < 35:
        return "continue_straight"
    if abs(angle) > 150:
        return "u_turn"
    return "turn_right" if angle > 0 else "turn_left"


def project_on_polyline(lng: float, lat: float, coords: list[list[float]]):
    """Return (distance_to_line_m, distance_along_line_m) for a point against a polyline."""
    frame = LocalFrame(lat, lng)
    px, py = 0.0, 0.0
    best = (float("inf"), 0.0)
    along = 0.0
    for a, b in zip(coords, coords[1:]):
        ax, ay = frame.to_xy(*a)
        bx, by = frame.to_xy(*b)
        dx, dy = bx - ax, by - ay
        seg = math.hypot(dx, dy)
        t = 0.0 if seg == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (seg * seg)))
        cx, cy = ax + t * dx, ay + t * dy
        d = math.hypot(px - cx, py - cy)
        if d < best[0]:
            best = (d, along + t * seg)
        along += seg
    return best


def point_at_distance(coords: list[list[float]], s: float) -> list[float]:
    """Point that lies s metres along the polyline."""
    if s <= 0:
        return list(coords[0])
    run = 0.0
    for a, b in zip(coords, coords[1:]):
        seg = haversine(a[1], a[0], b[1], b[0])
        if run + seg >= s and seg > 0:
            t = (s - run) / seg
            return [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]
        run += seg
    return list(coords[-1])
