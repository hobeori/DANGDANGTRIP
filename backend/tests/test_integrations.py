from datetime import datetime, timedelta
from io import StringIO
from unittest.mock import patch

import pytest
import requests
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

from ai.workflow import Workflow
from places.services import kto
from weather import service
from weather.clients import kma

from .test_data_load import DETAIL_ITEM, LIST_ITEM, FakeResponse
from .test_trip import places


def rows(base, nx=60, ny=127):
    day = (base.date() + timedelta(days=1)).strftime("%Y%m%d")
    return [
        dict(nx=nx, ny=ny, fcstDate=day, fcstTime="1400", category=k, fcstValue=v)
        for k, v in dict(TMP="4", POP="80", PTY="1", SKY="4").items()
    ]


def test_weather_window_at_1710(places, settings):
    settings.KMA_SERVICE_KEY = "test"
    now = timezone.make_aware(datetime(2026, 12, 19, 17, 9))
    with (
        patch("weather.service.timezone.localtime", return_value=now),
        patch("weather.clients.kma.fetch", return_value=[]) as call,
        patch("weather.clients.kma.fetch_mid", return_value={"wf5Am": "맑음", "rnSt5Am": 10}),
    ):
        next_day = now.date() + timedelta(days=4)
        assert service.weather_for(places["느티공원"], next_day)["periods"][0]["pop"] == 10
        call.assert_not_called()
    with (
        patch("weather.service.timezone.localtime", return_value=now + timedelta(minutes=1)),
        patch("weather.clients.kma.fetch", return_value=[]) as call,
    ):
        assert service.weather_for(places["느티공원"], next_day)["reason"] == "UPSTREAM"
        call.assert_called_once()
        assert call.call_args.args[2].hour == 17


def test_wrong_grid_and_incomplete_rows_are_never_cached(db):
    from weather.models import WeatherForecast

    base = service.publication()
    service.ingest(rows(base, 61) + rows(base)[:2], 60, 127, base)
    assert WeatherForecast.objects.count() == 0
    service.ingest([{"category": "TMP", "fcstDate": "bad"}] + rows(base), 60, 127, base)
    assert WeatherForecast.objects.count() == 1


def test_data_keys_decoded_once_and_no_key_in_error(settings):
    settings.KMA_SERVICE_KEY = "fixture%2Btest%3D"
    with patch(
        "weather.clients.kma.requests.get",
        return_value=FakeResponse({"header": {"resultCode": "30", "resultMsg": "fixture+test="}}),
    ) as get:
        with pytest.raises(ValueError) as exc:
            kma.fetch(60, 127, service.publication())
        assert "fixture" not in str(exc.value)
        assert get.call_args.kwargs["params"]["serviceKey"] == "fixture+test="
    with patch(
        "places.services.kto.requests.get",
        return_value=FakeResponse({"header": {"resultCode": "0030", "resultMsg": "fixture+test="}}),
    ) as get:
        with pytest.raises(kto.KtoError) as exc:
            kto.call("areaBasedList2", settings.KMA_SERVICE_KEY)
        assert "fixture" not in str(exc.value)
        assert get.call_args.kwargs["params"]["serviceKey"] == "fixture+test="


def test_kma_failure_reason_is_logged_without_key(settings, caplog):
    settings.KMA_SERVICE_KEY = "fixture%2Btest%3D"
    error = requests.ConnectTimeout("https://apis.data.go.kr/?serviceKey=fixture%2Btest%3D")
    with patch("weather.clients.kma.requests.get", side_effect=error):
        with pytest.raises(requests.ConnectTimeout):
            kma.fetch(60, 127, service.publication())
    assert "ConnectTimeout" in caplog.text and "getVilageFcst" in caplog.text
    assert "fixture" not in caplog.text


def test_check_integrations_no_key_no_calls(settings):
    out = StringIO()
    with patch("requests.get") as req, patch("ai.clients.gms.complete") as gms:
        call_command("check_integrations", stdout=out)
        assert "KMA_SERVICE_KEY" in out.getvalue() and "GMS_KEY" in out.getvalue()
        req.assert_not_called()
        gms.assert_not_called()


def test_check_integrations_live_uses_real_contract_without_writing_places(
    db, settings, monkeypatch
):
    monkeypatch.setenv("VITE_KAKAO_JS_KEY", "never-show-this-key")
    from ai.models import LlmCallLog
    from places.models import Place

    settings.GMS_KEY = settings.KTO_SERVICE_KEY = settings.KMA_SERVICE_KEY = "never-show-this-key"
    settings.GMS_BASE_URL = "https://example.invalid/v1"
    settings.LLM_MODEL = "test"
    out = StringIO()
    with (
        patch("weather.clients.kma.fetch", side_effect=lambda x, y, t: rows(t, x, y)),
        patch("places.services.kto.call", side_effect=[([LIST_ITEM], 1), ([DETAIL_ITEM], 1)]),
        patch(
            "ai.clients.gms.complete",
            return_value=('{"mode":"edit","replace_order":3,"area":"indoor"}', 15, 20),
        ) as gms,
    ):
        call_command("check_integrations", "--live", stdout=out)
        assert not Place.objects.exists()
        assert "never-show-this-key" not in out.getvalue()
        assert out.getvalue().count("응답 확인") == 3
        assert LlmCallLog.objects.get().ok
        assert gms.call_args.kwargs["max_tokens"] == 200


def test_no_false_live_success_when_key_is_missing(settings):
    with pytest.raises(CommandError):
        call_command("check_integrations", "--live", "--only", "kma", stdout=StringIO())


def test_gms_uses_stage_limits(db, settings):
    settings.GMS_KEY = "key"
    settings.GMS_BASE_URL = "https://example.invalid"
    settings.LLM_MODEL = "model"
    with patch(
        "ai.clients.gms.complete", return_value=('{"mode":"create","tags":["산책"]}', 17, 8)
    ) as call:
        Workflow().intent("산책")
        assert call.call_args.kwargs["max_tokens"] == 200
        assert call.call_args.kwargs["temperature"] == 0


def test_kto_preview_and_limit_never_commit_partial_data(db, settings):
    from places.models import Place

    settings.KTO_SERVICE_KEY = "dummy"
    with patch(
        "places.services.kto.call", side_effect=[([LIST_ITEM], 1), ([DETAIL_ITEM], 1)]
    ) as call:
        out = StringIO()
        call_command(
            "load_kto_pet", "--regions", "서울", "--dry-run", "--max-calls", "2", stdout=out
        )
        assert call.call_count == 2 and "실내 동반 카페 1곳" in out.getvalue()
        assert not Place.objects.exists()
    with patch("places.services.kto.call", side_effect=[([LIST_ITEM], 1), ([DETAIL_ITEM], 1)]):
        with pytest.raises(CommandError, match="호출 한도"):
            call_command("load_kto_pet", "--max-calls", "2")
        assert not Place.objects.exists()


@pytest.mark.parametrize("last", [([], 2), ([LIST_ITEM], 2)])
def test_kto_short_or_repeated_page_fails_closed(db, settings, last):
    from places.models import Place

    settings.KTO_SERVICE_KEY = "dummy"
    with patch(
        "places.services.kto.call", side_effect=[([LIST_ITEM], 2), ([DETAIL_ITEM], 1), last]
    ):
        with pytest.raises(CommandError):
            call_command("load_kto_pet", "--regions", "서울", "--page-size", "1")
        assert not Place.objects.exists()


@pytest.mark.parametrize("model", ["test", "gpt-6-luna"])
def test_gms_sdk_sends_json_and_live_probe_skips_cache(db, settings, model):
    import json

    import httpx2 as httpx
    import openai

    settings.GMS_KEY = "dummy"
    settings.GMS_BASE_URL = "https://example.invalid/v1"
    settings.LLM_MODEL = model
    sent = []

    def respond(request):
        sent.append(json.loads(request.content))
        assert request.url.path == "/v1/chat/completions"
        return httpx.Response(
            200,
            json={
                "id": "mock",
                "created": 1,
                "object": "chat.completion",
                "model": "test",
                "usage": {"prompt_tokens": 24, "completion_tokens": 9, "total_tokens": 33},
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(
                                dict(mode="edit", replace_order=3, area="indoor")
                            ),
                        },
                    }
                ],
            },
        )

    def client():
        return openai.OpenAI(
            api_key="dummy",
            base_url=settings.GMS_BASE_URL,
            http_client=httpx.Client(transport=httpx.MockTransport(respond)),
        )

    with patch("ai.clients.gms.make_client", side_effect=client):
        for _ in range(2):
            call_command("check_integrations", "--live", "--only", "gms", stdout=StringIO())
    assert len(sent) == 2
    assert sent[0]["response_format"] == {"type": "json_object"}
    assert sent[0]["model"] == model
    assert ("temperature" in sent[0]) == (model == "test")
    if model == "gpt-6-luna":
        assert sent[0]["reasoning_effort"] == "none"
    assert sent[0]["max_completion_tokens"] == 200 and "max_tokens" not in sent[0]


@pytest.mark.parametrize(
    "text,expected",
    [
        ("제한사항: 실내 정원 좌석만 동반 가능, 짖음 심한 경우 제한", "indoor"),
        ("제한사항: 야외테라스만 동반 가능", "outdoor"),
        ("동반 유형: 실내 동반 가능", "indoor"),
        ("동반 유형: 실내·야외 동반 가능", "both"),
        ("동반 유형: 전구역 동반 불가", None),
        ("동반 유형: 전구역 동반 가능\n기타 동반 정보: 실내 입장 불가", None),
        ("제한사항: 대형견 실내만 동반 가능", None),
        ("실내 목줄 필수\n시설 구분: 실내 Y / 실외 N", None),
    ],
)
def test_only_explicit_pet_zones_are_used(text, expected):
    from places.services.policy_text import decide_area

    assert decide_area(text)[0] == expected


def test_refreshed_kto_policy_removes_obsolete_indoor_claim(db, settings):
    from places.models import Place

    settings.KTO_SERVICE_KEY = "dummy"
    with patch(
        "places.services.kto.call",
        side_effect=[
            ([LIST_ITEM], 1),
            ([DETAIL_ITEM], 1),
            ([LIST_ITEM], 1),
            ([{**DETAIL_ITEM, "acmpyTypeCd": "일부구역 동반가능"}], 1),
        ],
    ):
        call_command("load_kto_pet", "--regions", "서울")
        assert Place.objects.get().policy.area == "both"
        call_command("load_kto_pet", "--regions", "서울")
        assert Place.objects.get().policy.area is None


def test_real_03_retries_previous_publication_and_labels_it(places, settings):
    settings.KMA_SERVICE_KEY = "dummy"
    base = timezone.make_aware(datetime(2026, 12, 19, 14))
    prior = base - timedelta(hours=3)
    place = places["느티공원"]
    nx, ny = service.latlon_to_grid(float(place.lat), float(place.lng))
    missing = FakeResponse({"header": {"resultCode": "03", "resultMsg": "NO_DATA"}})
    good = FakeResponse(
        {"header": {"resultCode": "00"}, "body": {"items": {"item": rows(prior, nx, ny)}}}
    )
    with (
        patch("weather.service.publication", return_value=base),
        patch("weather.service.timezone.localdate", return_value=base.date()),
        patch("weather.clients.kma.requests.get", side_effect=[missing, good]) as request,
    ):
        got = service.weather_for(place, base.date() + timedelta(days=1))
        assert got["available"] and got["delayed"] and got["base"].endswith("11:00")
        assert [c.kwargs["params"]["base_time"] for c in request.call_args_list] == ["1400", "1100"]
        assert 0 < request.call_args.kwargs["timeout"] <= 3
        assert service.weather_for(place, base.date() + timedelta(days=1))["cached"]
        assert request.call_count == 2


def test_kto_cafe_filter_and_assistance_dogs_only(db, settings):
    from places.models import Place

    settings.KTO_SERVICE_KEY = "dummy"
    guide = {
        **DETAIL_ITEM,
        "acmpyPsblCpam": "보조견 동반 입장 가능. 야외 좌석과 내부 1층만 허용됨.",
    }
    with patch("places.services.kto.call", side_effect=[([LIST_ITEM], 1), ([guide], 1)]) as call:
        call_command("load_kto_pet", "--regions", "서울", "--cafes")
        assert call.call_args_list[0].kwargs["lclsSystm2"] == "FD05"
        p = Place.objects.get()
        assert p.policy.pet_allowed is None and p.policy.area is None


@pytest.mark.parametrize("day,channel", [("2099-12-31", "공식 홈페이지"), ("2026-12-15", "")])
def test_unverified_csv_does_not_grant_indoor_status(places, tmp_path, day, channel):
    from .test_data_clean import verified_csv

    cafe = places["초록뜰 카페"]
    path = verified_csv(tmp_path, [[cafe.name, "", "예", "실내", "", "", "", day, channel]])
    call_command("import_verified", str(path), stdout=StringIO())
    cafe.refresh_from_db()
    assert cafe.policy.area == "outdoor"


def test_area_note_only_includes_public_zone_evidence(places):
    from places.serializers import PlaceSerializer

    place = places["느티공원"]
    policy = place.policy
    policy.pet_allowed = True
    policy.area = "indoor"
    policy.verified_at = None
    policy.verified_channel = "담당자 연락처"
    policy.raw_policy = "제한사항: 실내 정원 좌석만 동반 가능, 짖음 심한 경우 제한"
    assert PlaceSerializer(place).data["area_note"] == "실내 정원 좌석만 동반 가능"
    policy.area = "outdoor"
    assert not PlaceSerializer(place).data["area_note"]
    policy.area = "indoor"
    policy.verified_at = timezone.localdate()
    assert not PlaceSerializer(place).data["area_note"]
    assert "담당자" not in str(PlaceSerializer(place).data)


@pytest.mark.parametrize(
    "options,supplies,hours",
    [
        (["--dry-run"], "leash", "매일 09:00~18:00"),
        ([], "leash,typo", ""),
        ([], "", "영업시간 문의"),
    ],
)
def test_verification_preview_and_invalid_rows_preserve_policy(
    places, tmp_path, options, supplies, hours
):
    from places.models import PlaceSupply

    from .test_data_clean import verified_csv

    cafe = places["초록뜰 카페"]
    original = list(PlaceSupply.objects.filter(place=cafe).values_list("item_id", flat=True))
    before = cafe.open_hours_raw
    path = verified_csv(
        tmp_path,
        [[cafe.name, "", "예", "실내", hours, "", supplies, "2026-12-15", "전화"]],
    )
    out = StringIO()
    call_command("import_verified", str(path), *options, stdout=out)
    cafe.refresh_from_db()
    assert cafe.policy.area == "outdoor" and cafe.open_hours_raw == before
    assert (
        list(PlaceSupply.objects.filter(place=cafe).values_list("item_id", flat=True)) == original
    )
    assert ("DB 미변경" if options else "0곳을 반영") in out.getvalue()


def test_forecast_preserves_the_publication_of_each_time(places):
    from places.services.geo import latlon_to_grid

    place = places["느티공원"]
    nx, ny = latlon_to_grid(float(place.lat), float(place.lng))
    now = timezone.localtime().replace(hour=17, minute=0, second=0, microsecond=0)
    earlier = now - timedelta(hours=3)
    day = now.date() + timedelta(days=1)
    service.ingest(rows(earlier, nx, ny), nx, ny, earlier)
    service.ingest([dict(row, fcstTime="1200") for row in rows(now, nx, ny)], nx, ny, now)
    with patch("weather.service.publication", return_value=now):
        weather = service.weather_for(place, day)
    assert weather["base"] == f"{now.date()} 17:00"
    assert [h["base"] for h in weather["hours"]] == [
        f"{now.date()} 17:00",
        f"{now.date()} 14:00",
    ]
