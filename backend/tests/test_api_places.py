import io

import pytest
from django.core.management import call_command

from places.models import PetPolicy, Place

BASE = "/api/v1/places/"


@pytest.fixture
def seeded(db):
    call_command("seed_demo_places")


def by_name(name):
    return Place.objects.get(name=name)


# region: test_places
def test_연습용_장소_6곳이_들어간다(seeded):
    assert Place.objects.count() == 6 and PetPolicy.objects.count() == 6
    call_command("seed_demo_places")  # 다시 실행해도 늘어나지 않아요
    assert Place.objects.count() == 6


def test_목록은_20개씩_count_results_모양(seeded, api):
    res = api.get(BASE + "?kind=cafe")
    assert (
        res.status_code == 200
        and res.data["count"] == 3
        and {"next", "previous", "results"} <= set(res.data)
    )


def test_이름_검색(seeded, api):
    assert [p["name"] for p in api.get(BASE + "?q=구름").data["results"]] == ["구름 카페"]


@pytest.mark.parametrize(
    "q, expected",
    [
        ("구름카페", ["구름 카페"]),  # 붙여 써도
        ("구 름", ["구름 카페"]),  # 띄어 써도
        ("  ", None),  # 빈칸뿐이면 조건이 없는 것과 같다
        ("구름 식당", []),  # 낱말은 모두 맞아야 한다
        ("%", []),
    ],
)
def test_띄어쓰기가_달라도_찾는다(seeded, api, q, expected):
    res = api.get(BASE, {"q": q}).data
    if expected is None:
        assert res["count"] == api.get(BASE).data["count"]
    else:
        assert [p["name"] for p in res["results"]] == expected


def test_주소와_지역과_종류로도_찾고_이름이_맞는_곳이_먼저_나온다(seeded, api):
    first, second = Place.objects.order_by("id")[:2]
    Place.objects.exclude(pk__in=[first.pk, second.pk]).update(is_active=False)
    for place, name, address, kind in (
        (first, "초록 가게", "서울특별시 성동구 서울숲2길 24-1", "cafe"),
        (second, "서울숲", "서울특별시 성동구 뚝섬로 273", "attraction"),
    ):
        Place.objects.filter(pk=place.pk).update(
            name=name, road_address=address, kind=kind, sido="서울", sigungu="성동구"
        )

    def names(q):
        return [p["name"] for p in api.get(BASE, {"q": q, "status": "ok,check,no"}).data["results"]]

    assert names("서울숲") == ["서울숲", "초록 가게"]
    assert names("서울숲 카페") == ["초록 가게"]
    assert names("서울 성동 여행지") == ["서울숲"]
    assert names("성동구 맛집") == []


def test_지도_범위_안의_장소만_다른_조건과_함께_찾는다(seeded, api):
    cafe = by_name("구름 카페")
    lat, lng = float(cafe.lat), float(cafe.lng)
    box = f"{lat - 0.0001},{lng - 0.0001},{lat + 0.0001},{lng + 0.0001}"
    assert [p["name"] for p in api.get(f"{BASE}?bounds={box}").data["results"]] == ["구름 카페"]
    assert api.get(f"{BASE}?bounds={box}&kind=restaurant").data["count"] == 0
    assert api.get(f"{BASE}?bounds=33,124,39,132").data["count"] == api.get(BASE).data["count"]
    assert api.get(f"{BASE}?bounds=").data["count"] == api.get(BASE).data["count"]


@pytest.mark.parametrize(
    "box", ["37", "a,b,c,d", "38,126,37,127", "37,127,38,126", "nan,126,38,127", "37,126,99,127"]
)
def test_잘못된_지도_범위는_400(seeded, api, box):
    res = api.get(f"{BASE}?bounds={box}")
    assert res.status_code == 400 and res.data["code"] == "VALIDATION_ERROR"


def test_실내_요청이면_야외_전용_카페는_조건_불일치(seeded, api):
    pid = by_name("초록뜰 카페").id
    res = api.get(f"{BASE}{pid}/check/?area=indoor&date=2026-12-26&time=14:00")
    assert res.status_code == 200 and res.data["status"] == "no"
    assert res.data["reasons"][0]["code"] == "OUTDOOR_ONLY"
    assert res.data["open_at_visit"] is True and res.json()["policy"]["verified_at"] == "2026-12-14"


def test_구름_카페는_실내_요청도_조건_충족(seeded, api):
    pid = by_name("구름 카페").id
    assert (
        api.get(f"{BASE}{pid}/check/?area=indoor&date=2026-12-26&time=14:00").data["status"] == "ok"
    )


def test_월요일_휴무인_식당(seeded, api):
    pid = by_name("봄날식당").id
    res = api.get(f"{BASE}{pid}/check/?date=2026-12-28&time=12:00")  # 2026-12-28은 월요일
    assert res.data["status"] == "no" and res.data["open_at_visit"] is False


def test_나무집_카페는_확인_필요_배지(seeded, api):
    pid = by_name("나무집 카페").id
    res = api.get(f"{BASE}{pid}/check/?date=2026-12-26&time=14:00")
    assert (
        res.data["status"] == "check"
        and "시간 미확인" in res.data["badges"]
        and res.data["open_at_visit"] is None
    )


def test_목록에도_check가_붙고_status로_거를_수_있다(seeded, api):
    res = api.get(BASE + "?date=2026-12-26&time=14:00&area=indoor&status=ok,check")
    names = {p["name"] for p in res.data["results"]}
    assert "구름 카페" in names and "초록뜰 카페" not in names and "달빛식당" not in names
    assert all("check" in p for p in res.data["results"])


def test_잘못된_날짜는_400과_없는_장소는_404(seeded, api):
    assert api.get(BASE + "?date=내일").data["code"] == "VALIDATION_ERROR"
    res = api.get(BASE + "9999/")
    assert res.status_code == 404 and res.data["code"] == "PLACE_NOT_FOUND"


# endregion


# region: test_fixture_roundtrip
def test_fixture로_저장하고_다시_불러오면_똑같다(seeded, tmp_path):
    out = io.StringIO()
    call_command("dumpdata", "places", indent=2, stdout=out)  # DB → JSON
    Place.objects.all().delete()
    assert Place.objects.count() == 0
    path = str(tmp_path / "roundtrip_places.json")
    open(path, "w", encoding="utf-8").write(out.getvalue())
    call_command("loaddata", path)  # JSON → DB
    assert (
        Place.objects.count() == 6
        and PetPolicy.objects.get(place=by_name("초록뜰 카페")).area == "outdoor"
    )


# endregion
