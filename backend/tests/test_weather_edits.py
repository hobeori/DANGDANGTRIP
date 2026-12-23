from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.utils import timezone

from places.models import PetPolicy

from .test_trip import COURSES, OPTIONS, places, post, save_body

WEATHER = "/api/v1/weather/forecast/"


def test_forecast_bounds_and_unknown_place(api, places):
    params = dict(place_id=places["느티공원"].pk, date="2099-01-01")
    res = api.get(WEATHER, params)
    assert res.status_code == 200
    assert res.json()["reason"] == "OUT_OF_RANGE" and not res.json()["available"]
    assert api.get(WEATHER, dict(params, place_id=999)).status_code == 404
    assert api.get(WEATHER, dict(params, date="bad")).status_code == 400


def test_cached_forecast_is_scoped_to_date_and_grid(api, places, settings):
    settings.KMA_SERVICE_KEY = "test"
    day = timezone.localdate() + timedelta(days=1)
    params = dict(place_id=places["느티공원"].pk, date=day)
    rows = [
        dict(fcstDate=day.strftime("%Y%m%d"), fcstTime="1400", category=k, fcstValue=v)
        for k, v in dict(TMP="3", POP="80", PTY="1", SKY="4").items()
    ]
    with patch("weather.clients.kma.fetch", return_value=rows):
        data = api.get(WEATHER, params).json()
        assert data["hours"][0]["pop"] == 80 and data["source"] == "기상청"
    from weather.models import WeatherForecast

    WeatherForecast.objects.update(base_date=day - timedelta(days=2))
    with patch("weather.clients.kma.fetch", side_effect=TimeoutError):
        backup = api.get(WEATHER, params).json()
        assert backup["available"] and backup["cached"]
        assert (
            api.get(WEATHER, dict(params, date=day + timedelta(days=1))).json()["reason"]
            == "UPSTREAM"
        )


def test_region_forecast_needs_no_place(api, db, settings):
    settings.KMA_SERVICE_KEY = "test"
    day = timezone.localdate()
    rows = [
        dict(fcstDate=day.strftime("%Y%m%d"), fcstTime="2300", category=k, fcstValue=v)
        for k, v in dict(TMP="-3", POP="20", PTY="0", SKY="3").items()
    ]
    grids = []

    def fetch(nx, ny, base, **kwargs):
        grids.append((nx, ny))
        return rows

    with patch("weather.clients.kma.fetch", side_effect=fetch):
        for region in ("서울", "경기", "인천"):
            data = api.get(WEATHER, dict(region=region, date=day)).json()
            assert data["available"] and data["hours"][-1]["tmp"] == -3
    assert len(set(grids)) == 3 and (60, 127) in grids
    for bad in [
        dict(date=day),
        dict(date=day, region="부산"),
        dict(date=day, region="서울", place_id=1),
    ]:
        assert api.get(WEATHER, bad).status_code == 400


def test_late_night_today_uses_the_publication_that_still_covers_today(api, db, settings):
    settings.KMA_SERVICE_KEY = "test"
    now = timezone.localtime().replace(hour=23, minute=0, second=0, microsecond=0)
    asked = []

    def fetch(nx, ny, base, **kwargs):
        # 기상청처럼 발표 한 시간 뒤 예보부터 돌려준다.
        asked.append(base.hour)
        return [
            dict(
                baseDate=base.strftime("%Y%m%d"),
                baseTime=base.strftime("%H%M"),
                fcstDate=at.strftime("%Y%m%d"),
                fcstTime=at.strftime("%H00"),
                category=k,
                fcstValue=v,
            )
            for at in (base + timedelta(hours=h) for h in range(1, 13))
            for k, v in dict(TMP="-3", POP="20", PTY="0", SKY="3").items()
        ]

    params = dict(region="서울", date=now.date())
    with (
        patch("weather.service.publication", return_value=now),
        patch("weather.clients.kma.fetch", side_effect=fetch),
    ):
        today = api.get(WEATHER, params).json()
        assert today["available"] and today["hours"][-1]["time"] == "23:00"
        api.get(WEATHER, params)
        assert asked == [20]  # 두 번째 요청은 저장한 예보를 쓴다.
        tomorrow = api.get(WEATHER, dict(params, date=now.date() + timedelta(days=1))).json()
        assert tomorrow["hours"][0]["time"] == "00:00" and asked == [20, 23]


def test_region_forecast_never_uses_demo_values(api, db, settings):
    settings.DEBUG = True
    settings.DEMO_WEATHER = True
    data = api.get(WEATHER, dict(region="서울", date=timezone.localdate())).json()
    assert data["available"] is False and "demo_rain" not in data


def test_demo_is_opt_in_and_score_order_changes(api, places, settings):
    settings.DEBUG = True
    settings.DEMO_WEATHER = True
    body = {**OPTIONS, "start_time": "10:00"}
    first = post(api, body, "recommendations/").json()
    assert first["weather"]["available"] and first["weather"]["source"] == "시연용 예보"
    assert first["items"][2]["place"]["name"] == "초록뜰 카페"
    settings.DEMO_RAIN = True
    changed = post(api, body, "recommendations/").json()
    assert changed["weather"]["base"] != first["weather"]["base"]
    assert changed["weather"]["hours"][2]["pop"] == 80
    assert changed["items"][2]["place"]["name"] == "구름 카페"
    required = post(api, {**body, "cafe_area": "outdoor"}, "recommendations/").json()
    assert required["items"][2]["place"]["area"] in ["both", "outdoor"]


@pytest.fixture
def course(places, jihyun_api):
    return post(jihyun_api, {**save_body(places), "start_time": "10:00"}).json()


def edit(client, course, message="공원과 식당은 그대로 두고 실내 카페로 바꿔 줘."):
    return post(client, {"message": message}, f"{course['id']}/ai-edits/")


def test_no_key_and_denial_leave_original_untouched(course, teo_api, jihyun_api):
    assert edit(teo_api, course).status_code == 403
    response = edit(jihyun_api, course)
    assert response.status_code == 422 and response.json()["code"] == "AI_NOT_UNDERSTOOD"
    assert jihyun_api.get(f"{COURSES}{course['id']}/").json()["items"] == course["items"]


@pytest.fixture
def gms(settings):
    settings.GMS_KEY = "test"
    settings.GMS_BASE_URL = "https://example.invalid"
    settings.LLM_MODEL = "test"
    with patch("ai.clients.gms.complete") as call:
        yield call


def reply(data):
    import json

    return json.dumps(data, ensure_ascii=False), 50, 30


def test_llm_edit_is_one_slot_and_fallback_explanation(course, places, jihyun_api, gms, settings):
    settings.AI_EDIT_DAILY_LIMIT = 1
    cid = places["구름 카페"].id
    gms.side_effect = [
        reply({"mode": "edit", "replace_order": 3, "area": "indoor"}),
        reply({"items": [{"order": 3, "place_id": cid, "time": "14:00"}], "reason": "실내"}),
        TimeoutError(),
    ]
    res = edit(jihyun_api, course)
    assert res.status_code == 201
    data = res.json()
    assert data["remaining_today"] == 0 and data["explain_source"] == "template"
    assert data["items"][:2] == course["items"][:2] and data["new_place"]["id"] == cid
    assert edit(jihyun_api, course).json()["code"] == "AI_DAILY_LIMIT"
    from ai.models import LlmCallLog

    assert LlmCallLog.objects.filter(ok=True, course_id=course["id"]).count() == 2
    assert LlmCallLog.objects.count() == 3


def test_no_indoor_alternative_and_out_of_pool(course, places, jihyun_api, gms):
    intent = reply({"mode": "edit", "replace_order": 3, "area": "indoor"})
    gms.side_effect = [
        intent,
        reply({"items": [{"order": 3, "place_id": 999, "time": "14:00"}], "reason": "invalid"}),
    ]
    assert edit(jihyun_api, course).status_code == 422
    cache.clear()
    PetPolicy.objects.filter(place=places["구름 카페"]).update(area=None)
    gms.side_effect = [intent]
    assert edit(jihyun_api, course).json()["code"] == "NO_CANDIDATE"
    assert jihyun_api.get(f"{COURSES}{course['id']}/").json()["items"] == course["items"]


def test_llm_rechecks_slots_and_preserves_rule_fallback(api, places, gms):
    body = {**OPTIONS, "message": "산책 010-1234-5678"}
    items = [
        dict(order=i, place_id=places[n].pk, time=t)
        for i, (n, t) in enumerate(
            [("느티공원", "09:30"), ("봄날식당", "11:30"), ("구름 카페", "13:30")], 1
        )
    ]
    intent = reply(dict(mode="create", tags=["산책"]))
    gms.side_effect = [intent, reply(dict(items=items, reason="산책과 점심을 즐겨요."))]
    plan = post(api, body, "recommendations/").json()
    assert plan["source"] == "llm" and plan["items"][2]["place"]["name"] == "구름 카페"
    assert "010-1234" not in str(gms.call_args_list)
    cache.clear()
    items[2]["time"] = "13:31"
    gms.side_effect = [intent, reply(dict(items=items, reason="시각 오류"))]
    assert post(api, body, "recommendations/").json()["source"] == "rule"


def test_wrong_target_and_nonexistent_candidates_must_preserve_course(course, jihyun_api, gms):
    gms.side_effect = [reply({"mode": "edit", "replace_order": 2, "area": "indoor"})]
    res = edit(jihyun_api, course, "실내 카페로 바꿔 줘. 공원과 식당은 그대로 둬.")
    assert res.status_code == 422 and res.json()["code"] == "AI_NOT_UNDERSTOOD"
    assert jihyun_api.get(f"{COURSES}{course['id']}/").json()["items"] == course["items"]


def test_idempotent_ai_retry_version(course, places, jihyun_api, gms):
    url = f"{COURSES}{course['id']}/ai-edits/"
    version = course["version"]
    cid = places["구름 카페"].id
    gms.side_effect = [
        reply({"mode": "edit", "replace_order": 3, "area": "indoor"}),
        reply({"items": [{"order": 3, "place_id": cid, "time": "14:00"}], "reason": "실내"}),
        reply({"explanation": "비가 와요. 실내로 바꿨어요."}),
    ]

    def submit():
        return jihyun_api.post(
            url, {"message": "실내 카페로 변경"}, format="json", HTTP_IF_MATCH=version
        )

    assert submit().status_code == 201
    assert submit().status_code == 409
    assert gms.call_count == 3


def test_intent_budget_and_cached_result(api, places, gms, settings):
    settings.AI_BUDGET = {"seconds": 8, "tokens": 3000, "calls": 2}
    gms.side_effect = [("broken", 20, 30), reply(dict(mode="create", tags=["산책"]))]
    first = post(api, {**OPTIONS, "message": "산책"}, "recommendations/")
    assert first.json()["source"] == "rule" and gms.call_count == 2
    gms.side_effect = [
        reply(dict(items=[{"order": 1, "place_id": 999, "time": "09:30"}], reason="잘못된 후보"))
    ]
    second = post(api, {**OPTIONS, "message": "산책"}, "recommendations/")
    assert second.json()["source"] == "rule" and gms.call_count == 3


def test_eval_fixed_scenarios_without_network(db, gms, settings):
    from io import StringIO

    from django.core.management import call_command

    call_command("loaddata", "places.json", "policies.json", "supplies.json")
    output = StringIO()
    with patch("weather.clients.kma.fetch") as fetch:
        call_command("eval_course", stdout=output)
        fetch.assert_not_called()
    assert gms.call_count == 0
    assert "시나리오 20건" in output.getvalue()


def test_demo_switch_is_scoped_and_off_by_default(course, jihyun_api, teo_api, settings, places):
    url = f"{COURSES}{course['id']}/"

    def change(client):
        return client.post(url + "demo-weather/", {"rain": True}, format="json")

    assert change(jihyun_api).status_code == 404
    settings.DEMO_WEATHER = True
    settings.DEBUG = True
    assert change(teo_api).status_code == 403
    clear = jihyun_api.get(url).json()
    assert clear["weather"]["hours"][2]["pop"] == 10
    assert change(jihyun_api).status_code == 200
    rainy = jihyun_api.get(url).json()
    assert rainy["weather"]["hours"][2]["pop"] == 80
    assert rainy["items"] == clear["items"]
    assert post(jihyun_api, save_body(places)).json()["weather"]["hours"][2]["pop"] == 10
    settings.DEBUG = False
    assert change(jihyun_api).status_code == 404
    assert jihyun_api.get(url).json()["weather"].get("source") != "시연용 예보"


def test_daily_limit_after_refresh_and_manual_undo(course, places, jihyun_api, gms, settings):
    settings.AI_EDIT_DAILY_LIMIT = 1
    url = f"{COURSES}{course['id']}/"
    cid = places["구름 카페"].id
    gms.side_effect = [
        reply({"mode": "edit", "replace_order": 3, "area": "indoor"}),
        reply({"items": [{"order": 3, "place_id": cid, "time": "14:00"}], "reason": "실내"}),
        TimeoutError(),
    ]
    assert edit(jihyun_api, course).status_code == 201
    assert jihyun_api.get(url).json()["remaining_today"] == 0
    undo = jihyun_api.put(
        url + "items/3/", dict(place_id=places["초록뜰 카페"].id, area="any"), format="json"
    )
    assert undo.status_code == 200 and undo.json()["remaining_today"] == 0
    assert undo.json()["items"] == course["items"]


@pytest.mark.parametrize(
    ("explanation", "explain_source"),
    [
        ("장소를 변경했습니다.", "template"),
        ("14:00에는 강수확률 80%입니다. 카페를 바꾸며 실내 조건은 같습니다.", "template"),
        ("14:00에는 강수확률 80%예요. 야외 카페에서 실내 동반이 가능한 곳으로 바꿨어요.", "llm"),
    ],
)
def test_rain_requires_explanation_of_indoor_change_and_respects_budget(
    course, places, jihyun_api, gms, settings, explanation, explain_source
):
    settings.DEBUG = True
    settings.DEMO_WEATHER = True
    settings.DEMO_RAIN = True
    cid = places["구름 카페"].id
    gms.side_effect = [
        reply({"mode": "edit", "replace_order": 3, "area": "indoor"}),
        reply({"items": [{"order": 3, "place_id": cid, "time": "14:00"}], "reason": "실내"}),
        reply({"explanation": explanation}),
    ]
    result = edit(jihyun_api, course).json()
    assert result["source"] == "llm" and result["explain_source"] == explain_source
    assert "80%" in result["explanation"] and "실내" in result["explanation"]
    assert len(result["explanation"]) <= 120 and gms.call_count == 3
    assert result["items"][:2] == course["items"][:2]
    assert result["items"][2]["place"]["id"] == cid


def test_mid_forecast_periods_cache_and_fallback(api, places, settings):
    from datetime import datetime

    from weather.service import for_course

    settings.KMA_SERVICE_KEY = "test"
    now = timezone.make_aware(datetime(2026, 12, 22, 18))
    land = dict(
        wf5Am="맑음",
        rnSt5Am=10,
        wf5Pm="흐리고 눈",
        rnSt5Pm=40,
        wf8="흐림",
        rnSt8=10,
        wf10="맑음",
        rnSt10=60,
    )
    temps = dict(taMin5=-8, taMax5=4, taMin8=-6, taMax8=0)
    items = [dict(order=i, time=t) for i, t in enumerate(["11:30", "12:00", "14:00"], 1)]
    with patch("weather.service.timezone.localtime", return_value=now), patch(
        "weather.clients.kma.fetch_mid", side_effect=[land, temps]
    ) as fetch, patch("weather.clients.kma.fetch") as short:
        data = api.get(WEATHER, dict(region="서울", date="2026-12-27")).json()
        assert data["base"] == "2026-12-22 18:00" and data["hours"] == []
        assert for_course(data, items)["rain_slots"] == [2, 3]
        assert [c.args[1] for c in fetch.call_args_list] == ["11B00000", "11B10101"]
        daily = api.get(WEATHER, dict(place_id=places["느티공원"].pk, date="2026-12-30")).json()
        assert daily["cached"] and daily["periods"][0]["period"] == "하루"
        assert for_course(daily, items)["rain_slots"] == [1, 2, 3]
        assert (
            api.get(WEATHER, dict(region="서울", date="2027-01-02")).json()["reason"]
            == "OUT_OF_RANGE"
        )
        assert fetch.call_count == 2
        short.assert_not_called()
    with patch("weather.service.timezone.localtime", return_value=now + timedelta(days=1)), patch(
        "weather.clients.kma.fetch_mid", side_effect=TimeoutError
    ):
        old = api.get(WEATHER, dict(region="서울", date="2027-01-01")).json()
        assert old["delayed"] and old["periods"][0]["pop"] == 60
        assert (
            api.get(WEATHER, dict(region="서울", date="2027-01-02")).json()["reason"] == "UPSTREAM"
        )
