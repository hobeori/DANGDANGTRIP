from collections import defaultdict
from datetime import datetime, timedelta
from time import monotonic

import requests
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from courses.services.scoring import is_bad_weather
from places.services.geo import latlon_to_grid

from .clients import kma
from .mid import mid_forecast
from .models import WeatherForecast

FIELDS = ("tmp", "pop", "pty", "sky")
# 지역 전체를 대표하는 지점. 서울시청, 경기도청(수원), 인천시청의 위치다.
REGION_POINTS = {
    "서울": (37.5665, 126.9780),
    "경기": (37.2892, 127.0535),
    "인천": (37.4563, 126.7052),
}


def publication():
    t = timezone.localtime() - timedelta(minutes=10)
    return t.replace(minute=0, second=0, microsecond=0) - timedelta(hours=(t.hour - 2) % 3)


def parse_hours(rows, nx, ny, base):
    grouped = defaultdict(dict)
    for row in rows:
        try:
            if (int(row.get("nx", nx)), int(row.get("ny", ny))) != (nx, ny):
                continue
            if row.get("baseDate", base.strftime("%Y%m%d")) != base.strftime("%Y%m%d") or row.get(
                "baseTime", base.strftime("%H%M")
            ) != base.strftime("%H%M"):
                continue
            key = row["category"].lower()
            if key not in FIELDS:
                continue
            stamp = datetime.strptime(row["fcstDate"] + row["fcstTime"], "%Y%m%d%H%M")
            if stamp.minute != 0 or not base.date() <= stamp.date() <= last_day(base):
                continue
            grouped[stamp][key] = (float if key == "tmp" else int)(row["fcstValue"])
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            continue
    return [
        WeatherForecast(
            nx=nx,
            ny=ny,
            base_date=base.date(),
            base_time=base.time(),
            fcst_date=t.date(),
            fcst_time=t.time(),
            **values,
        )
        for t, values in grouped.items()
        if len(values) == 4
        and 0 <= values["pop"] <= 100
        and -90 < values["tmp"] < 65
        and values["sky"] in (1, 3, 4)
        and 0 <= values["pty"] <= 7
    ]


def last_day(base):
    # 기획서 §4.6. 저녁 발표는 발표일로부터 나흘 뒤까지 제공한다.
    return base.date() + timedelta(days=4 if base.hour >= 17 else 3)


def fetch_available(nx, ny, base):
    """공표 지연(03)만 직전 발표를 한 번 더 확인한다. 두 요청이 3초를 공유한다."""
    deadline = monotonic() + 3
    try:
        return base, kma.fetch(nx, ny, base)
    except kma.PublicationPending:
        remaining = deadline - monotonic()
        if remaining < 0.1:
            raise
        prior = base - timedelta(hours=3)
        return prior, kma.fetch(nx, ny, prior, timeout=remaining)


def ingest(rows, nx, ny, base):
    forecasts = parse_hours(rows, nx, ny, base)
    WeatherForecast.objects.bulk_create(forecasts, ignore_conflicts=True)


def at_hour(weather, time):
    if weather and weather.get("periods"):
        period = "오전" if time[:2] < "12" else "오후"
        return next((p for p in weather["periods"] if p["period"] in (period, "하루")), None)
    return next((h for h in (weather or {}).get("hours", []) if h["time"][:2] == time[:2]), None)


def demo_enabled():
    return settings.DEBUG and settings.DEMO_WEATHER


def demo_key(course):
    return f"demo-rain:{course.owner_id}:{course.pk}:{course.created_at.isoformat()}"


def set_demo_rain(course, rain):
    if demo_enabled():
        cache.set(demo_key(course), rain, timeout=86400)


def course_weather(course, place=None):
    return weather_for(place or course.base_place, course.visit_date, course=course)


def weather_for(place, day, *, course=None):
    if demo_enabled():
        rain = cache.get(demo_key(course), settings.DEMO_RAIN) if course else settings.DEMO_RAIN
        hours = [dict(time=f"{h:02}:00", tmp=8, pop=10, pty=0, sky=1) for h in (10, 12, 14)]
        if rain:
            hours[2].update(tmp=3, pop=80, pty=1, sky=4)
        return dict(
            date=day.isoformat(),
            available=True,
            hours=hours,
            source="시연용 예보",
            demo_rain=rain,
            base="11:00" if rain else "08:00",
            cached=False,
        )
    return forecast_at(float(place.lat), float(place.lng), day, place.sido, place.sigungu)


def region_weather(region, day):
    """여행지를 정하기 전에 보는 지역 날씨. 시연 모드에서도 실제 예보만 쓴다."""
    return forecast_at(*REGION_POINTS[region], day, region)


def forecast_at(lat, lng, day, region, district=""):
    result = dict(date=day.isoformat(), available=False, hours=[])
    base = publication()
    if day < timezone.localdate():
        return dict(result, reason="OUT_OF_RANGE")
    if day > last_day(base):
        return mid_forecast(day, region, district)
    if base.hour == 23 and day == base.date():
        # 23시 발표는 다음 날 0시부터라, 오늘 남은 시각은 20시 발표에서 찾는다.
        base -= timedelta(hours=3)
    nx, ny = latlon_to_grid(lat, lng)
    query = WeatherForecast.objects.filter(nx=nx, ny=ny, fcst_date=day)
    cached = query.filter(base_date=base.date(), base_time=base.time()).exists()
    pending_key = f"kma-pending:{nx}:{ny}:{base.isoformat()}"
    delayed = bool(cache.get(pending_key)) and not cached
    if delayed:
        cached = True
    if not cached and settings.KMA_SERVICE_KEY:
        try:
            actual, rows = fetch_available(nx, ny, base)
            ingest(rows, nx, ny, actual)
            if actual != base:
                delayed = True
                cache.set(pending_key, True, timeout=120)
        except kma.PublicationPending:
            cache.set(pending_key, True, timeout=120)
            delayed = cached = True
        except (
            requests.RequestException,
            TimeoutError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            OverflowError,
        ):
            cached = True
    rows = query.order_by("fcst_time", "-base_date", "-base_time")
    latest = {}
    for r in rows:
        latest.setdefault(r.fcst_time, r)
    if not latest:
        return dict(result, reason="UPSTREAM")
    newest = max((r.base_date, r.base_time) for r in latest.values())
    hours = [
        dict(
            time=t.strftime("%H:%M"),
            base=f"{r.base_date} {r.base_time:%H:%M}",
            **{k: getattr(r, k) for k in FIELDS},
        )
        for t, r in latest.items()
    ]
    return dict(
        date=result["date"],
        available=True,
        hours=hours,
        source="기상청",
        base=f"{newest[0]} {newest[1]:%H:%M}",
        cached=cached or (not delayed and newest != (base.date(), base.time())),
        delayed=delayed,
    )


def for_course(weather, items):
    return {
        **weather,
        "rain_slots": [
            i["order"] for i in items if (h := at_hour(weather, i["time"])) and is_bad_weather(h)
        ],
    }
