"""F09–15, F19–24, F26–28, F38. 가상 장소는 테스트 DB에서만 사용한다."""

import pytest
from django.core.management import call_command

from places.models import PetPolicy, Place, PlaceSupply, SupplyItem

from .conftest import withdraw

PLACES = "/api/v1/places/"
COURSES = "/api/v1/courses/"
OPTIONS = dict(region="서울 성동구", visit_date="2026-12-26", start_time="09:30", tags=["산책"])


@pytest.fixture
def places(db):
    call_command("seed_demo_places")
    return {p.name: p for p in Place.objects.all()}


def post(client, body, path=""):
    return client.post(COURSES + path, body, format="json")


def save_body(places):
    return dict(
        **OPTIONS,
        title="주말 산책",
        base_place_id=places["느티공원"].id,
        items=[
            {"order": i, "place_id": places[n].id}
            for i, n in enumerate(["느티공원", "봄날식당", "초록뜰 카페"], 1)
        ],
    )


def test_search_default_and_validation(api, places):
    data = api.get(PLACES, {"date": "2026-12-26"}).json()
    assert data["count"] == 5
    assert all(p["source_written_at"] for p in data["results"])
    assert api.get(PLACES, {"status": "bad"}).status_code == 400
    assert api.get(PLACES, {"status": "no", "date": "2026-12-26"}).json()["count"] == 1


def test_detail_and_nearby(api, places):
    pk = places["느티공원"].pk
    path = f"{PLACES}{pk}/"
    detail = api.get(path, {"area": "indoor"}).json()
    assert detail["check"]["status"] == "no"
    assert "목줄" in detail["policy"]["raw_policy"]
    assert "hours" in detail and "supplies" in detail
    nearby = api.get(path + "nearby/?date=2026-12-26&time=14:00").json()["results"]
    assert len(nearby) == 3
    assert all(p["kind"] != "attraction" and p["distance_m"] <= 1000 for p in nearby)
    assert "달빛식당" not in [p["name"] for p in nearby]
    top = api.get(PLACES + "recommendations/?date=2026-12-26").json()["results"]
    assert [p["id"] for p in top] == [pk]


def test_guest_dynamic_slots_and_supplies(api, places):
    carrier = SupplyItem.objects.create(code="carrier", name="이동장")
    for n in ["느티공원", "봄날식당"]:
        PlaceSupply.objects.create(place=places[n], item=carrier)
    response = post(
        api,
        {**OPTIONS, "message": "산책하고 야외 테라스가 있는 카페에 가고 싶어."},
        "recommendations/",
    )
    assert response.status_code == 200
    data = response.json()
    assert data["source"] == "rule" and not data["weather"]["available"]
    assert data["base_place"]["id"] == places["느티공원"].pk
    assert [i["time"] for i in data["items"]] == ["09:30", "11:30", "13:30"]
    assert [i["place"]["name"] for i in data["items"]] == ["느티공원", "봄날식당", "초록뜰 카페"]
    assert [i["area"] for i in data["items"]] == ["any", "any", "outdoor"]
    assert data["items"][1]["score_detail"]["weather"] is None
    assert len(data["supplies"]["common"]) == 1
    assert data["supplies"]["common"][0]["orders"] == [1, 2]
    assert [p["order"] for p in data["supplies"]["carrier_required_at"]] == [1, 2]


def test_missing_lunch_and_required_area(api, places):
    body = {**OPTIONS, "start_time": "08:00", "message": "실내 카페로 가고 싶어요"}
    data = post(api, body, "recommendations/").json()
    assert [i["order"] for i in data["items"]] == [1, 3]
    assert data["items"][1]["place"]["name"] == "구름 카페"
    assert data["notices"][0]["code"] == "NO_RESTAURANT"


@pytest.mark.parametrize(
    "change,expected",
    [
        ({"region": "부산"}, 400),
        ({"start_time": "20:00"}, 400),
        ({"radius_km": 4}, 400),
        ({"dog_id": 2}, 400),
        ({"base_place_id": 99999}, 404),
        ({"area": "indoor"}, 422),
        ({"region": "서울 종로구"}, 422),
        ({"message": "a" * 201}, 400),
    ],
)
def test_invalid_request(api, places, change, expected):
    assert post(api, {**OPTIONS, **change}, "recommendations/").status_code == expected


@pytest.mark.parametrize(
    "sido,district,stored_district",
    [("경기", "수원시", "수원시 팔달구"), ("인천", "중구", "중구")],
)
def test_capital_region_search_recommend_save_and_swap(
    api, jihyun_api, places, sido, district, stored_district
):
    Place.objects.update(sido=sido, sigungu=stored_district)
    selected = f"{sido} {district}"
    result = api.get(PLACES, {"sido": sido, "sigungu": district, "kind": "attraction"})
    assert result.json()["results"][0]["sigungu"] == stored_district
    result = api.get(
        PLACES + "recommendations/", {"region": selected, "date": OPTIONS["visit_date"]}
    )
    assert result.json()["results"][0]["sido"] == sido
    recommended = post(api, {**OPTIONS, "region": selected}, "recommendations/")
    assert recommended.status_code == 200
    assert len(recommended.json()["items"]) == 3
    assert {i["place"]["sido"] for i in recommended.json()["items"]} == {sido}
    base_only = {k: v for k, v in OPTIONS.items() if k != "region"}
    base_only["base_place_id"] = places["느티공원"].pk
    implicit_region = post(api, base_only, "recommendations/").json()
    assert implicit_region["region"] == implicit_region["base_place"]["sido"] == sido

    body = {**save_body(places), "region": selected}
    created = post(jihyun_api, body)
    assert created.status_code == 201
    course = created.json()
    item = f"{COURSES}{course['id']}/items/3/"
    alternative = places["구름 카페"].pk
    alternatives = jihyun_api.get(item + "alternatives/?area=indoor").json()["results"]
    assert [r["place"]["id"] for r in alternatives] == [alternative]
    updated = jihyun_api.put(item, {"place_id": alternative, "area": "indoor"}, format="json")
    assert updated.status_code == 200
    assert updated.json()["items"][:2] == course["items"][:2]
    assert updated.json()["items"][2]["place"]["id"] == alternative


def test_save_recheck_preserves_owner_order_and_retry(api, jihyun_api, teo_api, places):
    body = save_body(places)
    body["items"][2]["area"] = "outdoor"
    assert post(api, body).status_code == 401
    key = {"HTTP_IDEMPOTENCY_KEY": "demo-1"}
    res = jihyun_api.post(COURSES, body, format="json", **key)
    assert res.status_code == 201
    detail = f"{COURSES}{res.json()['id']}/"
    assert jihyun_api.post(COURSES, body, format="json", **key).json()["id"] == res.json()["id"]
    assert jihyun_api.get(COURSES).json()["count"] == 1
    assert teo_api.get(COURSES).json()["count"] == 0
    assert teo_api.get(detail).status_code == 403
    assert teo_api.delete(detail).status_code == 403
    assert (
        jihyun_api.patch(detail, {"title": "산책 수정"}, format="json").json()["title"]
        == "산책 수정"
    )
    data = jihyun_api.get(detail).json()
    assert [(i["order"], i["time"], i["area"]) for i in data["items"]] == [
        (1, "09:30", "any"),
        (2, "11:30", "any"),
        (3, "13:30", "outdoor"),
    ]
    assert jihyun_api.get(detail + "supplies/").json() == data["supplies"]
    assert jihyun_api.delete(detail).status_code == 204


def test_reject_changed_policy_without_partial_write(jihyun_api, places):
    body = save_body(places)
    PetPolicy.objects.filter(place=places["봄날식당"]).update(pet_allowed=False)
    res = post(jihyun_api, body)
    assert res.status_code == 422 and res.json()["detail"]["order"] == 2
    assert jihyun_api.get(COURSES).json()["count"] == 0


def test_reject_wrong_slot_and_repeated_place(jihyun_api, places):
    body = save_body(places)
    body["items"][2]["place_id"] = places["봄날식당"].pk
    assert post(jihyun_api, body).status_code == 400
    body["items"].pop()
    body["items"][1]["order"] = 3
    assert post(jihyun_api, body).status_code == 422


def test_manual_swap_explanation_uses_direction_particle(jihyun_api, places):
    course = post(jihyun_api, save_body(places)).json()
    path = f"{COURSES}{course['id']}/items/3/"
    other = places["구름 카페"]
    other.name = "포동푸딩"
    other.save(update_fields=["name"])
    for place_id, expected in [
        (other.pk, "포동푸딩으로"),
        (places["초록뜰 카페"].pk, "초록뜰 카페로"),
    ]:
        result = jihyun_api.put(path, {"place_id": place_id, "area": "any"}, format="json")
        assert result.status_code == 200
        assert f"{expected} 바꿨어요." in result.json()["explanation"]


def test_manual_swap_then_invalid_undo_preserves_original_slots(jihyun_api, teo_api, places):
    data = post(jihyun_api, save_body(places)).json()
    path = f"{COURSES}{data['id']}/"
    item = path + "items/3/"
    alt = item + "alternatives/?area=indoor"
    assert teo_api.get(alt).status_code == 403
    assert [r["place"]["name"] for r in jihyun_api.get(alt).json()["results"]] == ["구름 카페"]
    body = {"place_id": places["구름 카페"].pk, "area": "indoor"}
    assert teo_api.put(item, body, format="json").status_code == 403
    changed = jihyun_api.put(item, body, format="json").json()
    assert changed["items"][:2] == data["items"][:2]
    assert changed["items"][2]["place"]["id"] == body["place_id"]
    PetPolicy.objects.filter(place=places["초록뜰 카페"]).update(pet_allowed=False)
    res = jihyun_api.put(item, {"place_id": places["초록뜰 카페"].pk, "area": "any"}, format="json")
    assert res.status_code == 422
    assert jihyun_api.get(path).json()["items"] == changed["items"]


def test_save_after_profile_withdrawal(jihyun_api, places):
    assert post(jihyun_api, save_body(places)).status_code == 201
    assert withdraw(jihyun_api).status_code == 204
    assert not places["느티공원"].courseitem_set.exists()


def test_request_limit_and_past_list(api, places, jihyun_api):
    for _ in range(3):
        assert post(api, OPTIONS, "recommendations/").status_code == 200
    assert post(api, OPTIONS, "recommendations/").status_code == 429
    body = save_body(places)
    body["visit_date"] = "2020-01-04"
    assert post(jihyun_api, body).status_code == 201
    assert jihyun_api.get(COURSES + "?status=past").json()["count"] == 1
    assert jihyun_api.get(COURSES + "?status=upcoming").json()["count"] == 0


def test_cannot_weaken_common_constraint(jihyun_api, places):
    body = save_body(places)
    body["area"] = "indoor"
    body["items"][0]["area"] = "any"
    assert post(jihyun_api, body).status_code == 422


def test_fixture_500(db, api):
    call_command("loaddata", "places.json", "policies.json", "supplies.json")
    call_command("check_places", strict=True)
    assert api.get(PLACES + "?date=2026-12-26&time=12:00").json()["count"] >= 500
    assert not Place.objects.filter(source="demo").exists()


def test_same_key_different_body_is_conflict(jihyun_api, places):
    body = save_body(places)
    key = {"HTTP_IDEMPOTENCY_KEY": "one-save"}
    assert jihyun_api.post(COURSES, body, format="json", **key).status_code == 201
    body["title"] = "새 일정"
    assert jihyun_api.post(COURSES, body, format="json", **key).status_code == 409


def test_no_false_open_on_unknown_weekday(api, places):
    p = places["달빛식당"]
    p.hours = {"1": ["10:00", "20:00"]}
    p.save()
    res = api.get(f"{PLACES}{p.pk}/check/?date=2026-12-26")
    assert res.json()["status"] == "no"
    assert res.json()["open_at_visit"] is None


def test_overnight_period_belongs_to_day_it_started(api, places):
    p = places["봄날식당"]
    p.hours = {"4": ["18:00", "02:00"], "5": None, "6": ["18:00", "02:00"]}
    p.save()
    for day, expected in (("26", True), ("27", False)):
        data = api.get(f"{PLACES}{p.pk}/check/?date=2026-12-{day}&time=01:00").json()
        assert data["open_at_visit"] is expected


def test_automatic_base_breaks_equal_scores_with_available_stops(api, places):
    # 지역과 취향 점수가 같은 두 여행지 중 뒤의 여행지 주변에만 식당과 카페가 있다.
    first = places["느티공원"]
    first.lat = "37.610000"
    first.save()
    second = Place.objects.create(
        name="두번째공원",
        kind="attraction",
        source="team",
        sido="서울",
        sigungu="성동구",
        lat="37.543200",
        lng="127.038100",
        hours=first.hours,
    )
    PetPolicy.objects.create(
        place=second, pet_allowed=True, area="outdoor", verified_at=first.policy.verified_at
    )
    plan = post(api, OPTIONS, "recommendations/").json()
    assert plan["base_place"]["name"] == "두번째공원"
    assert len(plan["items"]) == 3


def test_automatic_base_prefers_full_course_over_isolated_top_score(api, places):
    # 산책 태그로 점수가 가장 높은 여행지는 주변에 식당·카페가 없고,
    # 점수가 낮은 다른 여행지 주변에만 식당·카페가 있다.
    first = places["느티공원"]
    first.lat = "37.610000"
    first.tags = ["산책"]
    first.save()
    second = Place.objects.create(
        name="두번째공원",
        kind="attraction",
        source="team",
        sido="서울",
        sigungu="성동구",
        lat="37.543200",
        lng="127.038100",
        hours=first.hours,
        tags=["문화"],
    )
    PetPolicy.objects.create(
        place=second, pet_allowed=True, area="outdoor", verified_at=first.policy.verified_at
    )
    plan = post(api, OPTIONS, "recommendations/").json()
    assert plan["base_place"]["name"] == "두번째공원"
    assert len(plan["items"]) == 3


def test_demo_command_does_not_mix_with_actual_data(db):
    from django.core.management.base import CommandError

    Place.objects.create(
        name="느티공원",
        kind="attraction",
        source="kcisa",
        sido="서울",
        sigungu="성동구",
        lat="37.544000",
        lng="127.038100",
    )
    with pytest.raises(CommandError):
        call_command("seed_demo_places")


@pytest.fixture
def old_places(places):
    PetPolicy.objects.update(verified_at=None)
    Place.objects.update(source_written_at="2020-01-01")
    return places


def test_old_data_is_always_included_without_notice(api, jihyun_api, old_places):
    p = old_places["느티공원"]
    body = dict(OPTIONS, base_place_id=p.id)
    plan = post(api, body, "recommendations/")
    assert plan.status_code == 200 and len(plan.json()["items"]) == 3
    assert {i["status"] for i in plan.json()["items"]} == {"ok"}
    top = api.get(PLACES + "recommendations/", {"date": OPTIONS["visit_date"]}).json()
    assert [r["id"] for r in top["results"]] == [p.id]
    detail = f"{PLACES}{p.id}/"
    assert len(api.get(detail + "nearby/?date=2026-12-26&time=14:00").json()["results"]) == 3
    # 화면에는 따로 알리지 않지만 자료 작성일은 장소 정보에 그대로 남는다.
    place = api.get(detail, {"date": "2026-12-26"}).json()
    assert place["check"]["status"] == "ok" and place["source_written_at"] == "2020-01-01"
    course = post(jihyun_api, save_body(old_places))
    assert course.status_code == 201 and course.json()["include_unverified"]
    texts = str([plan.json(), top, place, course.json()])
    assert "STALE_DATA" not in texts and "오래" not in texts


def test_old_data_does_not_bypass_other_rules(api, old_places):
    body = dict(OPTIONS, base_place_id=old_places["느티공원"].id)
    assert post(api, dict(body, area="indoor"), "recommendations/").status_code == 422
    names = {p["name"] for p in api.get(PLACES).json()["results"]}
    assert "달빛식당" not in names
    # 자료 품질을 평가할 때만 예전 기준으로 가려낼 수 있다.
    strict = post(api, dict(body, include_unverified=False), "recommendations/")
    assert strict.status_code == 422


def test_course_saved_without_old_data_follows_current_rule(jihyun_api, old_places):
    from courses.models import Course, CourseItem

    course = post(jihyun_api, save_body(old_places)).json()
    path = f"{COURSES}{course['id']}/"
    # 예전 규칙으로 저장한 기록을 재현한다.
    Course.objects.update(include_unverified=False)
    stale = {"code": "STALE_DATA", "text": "자료가 2년 넘게 오래됐어요. 방문 전에 확인해 주세요."}
    unknown = {"code": "UNKNOWN_HOURS", "text": "토요일 영업시간을 확인해 주세요."}
    for order, reasons, badges in ((1, [stale], []), (2, [unknown, stale], ["시간 미확인"])):
        CourseItem.objects.filter(order=order).update(
            status="check", check_result=dict(status="check", reasons=reasons, badges=badges)
        )
    items = jihyun_api.get(path).json()["items"]
    assert (items[0]["status"], items[0]["check"]["reasons"]) == ("ok", [])
    assert (items[1]["status"], items[1]["check"]["reasons"]) == ("check", [unknown])
    options = jihyun_api.get(path + "items/3/alternatives/?area=indoor").json()["results"]
    assert [r["place"]["name"] for r in options] == ["구름 카페"]


def test_search_without_visit_time_ignores_opening_hours(api, places):
    closed = {str(d): None for d in range(7)}
    Place.objects.filter(name="구름 카페").update(hours=closed)
    found = api.get(PLACES, {"q": "구름"}).json()["results"]
    assert [p["check"]["status"] for p in found] == ["ok"]
    # 방문일이나 시각을 보내면 영업시간까지 확인한다.
    assert api.get(PLACES, {"q": "구름", "date": "2026-12-26"}).json()["count"] == 0
    assert api.get(PLACES, {"q": "구름", "time": "12:00"}).json()["count"] == 0
    unknown = api.get(PLACES, {"q": "나무집"}).json()["results"][0]["check"]
    assert unknown["badges"] == ["구역 미확인"]


def test_place_inquiry_uses_date_and_requested_area(api, places):
    path = f"{PLACES}{places['구름 카페'].pk}/inquiry/"
    response = api.get(path, dict(date="2026-12-26", time="14:00", area="indoor"))
    assert response.status_code == 200
    assert all(k in response.json()["text"] for k in ["구름 카페", "2026-12-26", "14:00", "실내"])
    assert api.get(path, dict(area="invalid")).status_code == 400


@pytest.mark.parametrize("method,header", [("POST", "idempotency-key"), ("PUT", "if-match")])
def test_course_browser_preflight(api, settings, method, header):
    origin = settings.CORS_ALLOWED_ORIGINS[0]

    def preflight(origin):
        return api.options(
            COURSES,
            HTTP_ORIGIN=origin,
            HTTP_ACCESS_CONTROL_REQUEST_METHOD=method,
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization,content-type," + header,
        )

    response = preflight(origin)
    assert response["access-control-allow-origin"] == origin
    assert header in response["access-control-allow-headers"].lower().split(", ")
    assert "access-control-allow-origin" not in preflight("https://other.invalid")


def test_share_is_opt_in_read_only_and_revocable(places, jihyun_api, teo_api, api, settings):
    data = post(jihyun_api, save_body(places)).json()
    path = f"{COURSES}{data['id']}/share/"
    assert not data["share_token"]
    assert api.post(path).status_code == 401
    assert teo_api.post(path).status_code == 403
    shared = jihyun_api.post(path, HTTP_ORIGIN=settings.CORS_ALLOWED_ORIGINS[0])
    assert shared.status_code == 201
    token = shared.json()["token"]
    assert len(token) == 32
    assert shared.json()["share_url"] == settings.CORS_ALLOWED_ORIGINS[0] + "/#/shared/" + token
    url = "/api/v1/shared/" + token + "/"
    assert jihyun_api.post(path).json()["token"] == token
    result = api.get(url)
    assert result.status_code == 200 and "no-store" in result["Cache-Control"]
    public = result.json()
    assert set(public) == {"visit_date", "items"}
    assert [i["place"]["id"] for i in public["items"]] == [i["place"]["id"] for i in data["items"]]
    assert "주말 산책" not in str(public) and "콩보리맘" not in str(public)
    assert api.patch(url, dict(title="수정"), format="json").status_code == 405
    assert teo_api.delete(path).status_code == 403
    assert jihyun_api.delete(path).status_code == 204
    assert api.get(url).status_code == 404
    assert jihyun_api.post(path).json()["token"] != token
