"""커뮤니티의 바로 담는 코스와 보호자들의 추천 코스. 장소는 모두 가상의 연습 자료다."""

from datetime import timedelta

import pytest
from django.utils import timezone

from community.models import CoursePost, RecommendedCourse
from dogs.models import Dog
from places.models import PetPolicy, Place

from .conftest import withdraw
from .test_trip import COURSES, places, post, save_body

POSTS = "/api/v1/community/courses/"
RECOMMENDED = "/api/v1/community/recommended-courses/"
REVIEWS = "/api/v1/reviews/"
PAST = "2020-01-04"


@pytest.fixture
def kong(jihyun):
    return Dog.objects.create(owner=jihyun, name="콩이", weight_kg=5)


@pytest.fixture
def past(places, jihyun_api):
    return post(jihyun_api, {**save_body(places), "visit_date": PAST}).json()


@pytest.fixture
def published(past, kong, jihyun_api):
    body = {"course_id": past["id"], "intro": "나 콩이, 다녀왔개!", "dogs": [kong.pk]}
    response = jihyun_api.post(POSTS, body, format="json")
    assert response.status_code == 201
    return response.json()


def review(client, past, place, dog, rating=5):
    body = dict(
        place_id=place.pk,
        course_id=past["id"],
        visit_date=PAST,
        dogs=[dog.pk],
        area_used="outdoor",
        rating=rating,
        content="산책하기 좋았어요.",
    )
    response = client.post(REVIEWS, body, format="json")
    assert response.status_code == 201
    return response.json()


def test_publish_requires_own_past_course(places, past, kong, api, jihyun_api, teo_api, teo):
    body = {"course_id": past["id"], "dogs": [kong.pk]}
    assert api.post(POSTS, body, format="json").status_code == 401
    danbi = Dog.objects.create(owner=teo, name="단비", weight_kg=14)
    assert teo_api.post(POSTS, {**body, "dogs": [danbi.pk]}, format="json").status_code == 403
    assert jihyun_api.post(POSTS, {**body, "dogs": [danbi.pk]}, format="json").status_code == 403
    assert jihyun_api.post(POSTS, {**body, "dogs": []}, format="json").status_code == 400
    upcoming = post(jihyun_api, save_body(places)).json()
    response = jihyun_api.post(POSTS, {**body, "course_id": upcoming["id"]}, format="json")
    assert response.status_code == 400 and "course_id" in response.json()["detail"]
    assert CoursePost.objects.count() == 0
    assert jihyun_api.post(POSTS, body, format="json").status_code == 201
    again = jihyun_api.post(POSTS, body, format="json")
    assert again.status_code == 409 and again.json()["code"] == "ALREADY_PUBLISHED"


def test_public_list_shows_card_without_private_fields(published, past, api, jihyun_api, places):
    data = api.get(POSTS).json()
    assert data["count"] == 1
    assert data["region_counts"] == {"수도권": 1, "서울": 1, "경기": 0, "인천": 0}
    card = data["results"][0]
    assert card["title"] == "주말 산책" and card["intro"] == "나 콩이, 다녀왔개!"
    assert card["author"] == {"nickname": "콩보리맘"} and card["visit_date"] == PAST
    assert [i["place"]["name"] for i in card["items"]] == ["느티공원", "봄날식당", "초록뜰 카페"]
    assert card["items"][0]["place"]["sigungu"] == "성동구"
    assert card["distance_m"] == card["items"][1]["leg_m"] + card["items"][2]["leg_m"] > 0
    assert card["rating"] is None and card["review_count"] == 0
    # 주인이 아닌 사람에게는 코스 번호, 이메일, 요청 조건, 판정 기록을 주지 않는다.
    assert "course_id" not in card and not card["is_owner"]
    text = str(api.get(f"{POSTS}{card['id']}/").json())
    assert "jihyun@example.com" not in text and "score" not in text and "preference" not in text
    mine = jihyun_api.get(f"{POSTS}{card['id']}/").json()
    assert mine["is_owner"] and mine["course_id"] == past["id"]
    assert mine["items"][0]["place"]["lat"] == float(places["느티공원"].lat)


def test_reviews_raise_course_and_link_back(published, past, kong, places, api, jihyun_api):
    other = post(
        jihyun_api, {**save_body(places), "visit_date": "2020-01-11", "title": "다음 산책"}
    )
    newer = jihyun_api.post(
        POSTS, {"course_id": other.json()["id"], "dogs": [kong.pk]}, format="json"
    ).json()
    assert [c["id"] for c in api.get(POSTS).json()["results"]] == [newer["id"], published["id"]]
    row = review(jihyun_api, past, places["느티공원"], kong, rating=4)
    review(jihyun_api, past, places["봄날식당"], kong, rating=5)
    # 후기가 있는 코스가 먼저 보인다.
    cards = api.get(POSTS).json()["results"]
    assert [c["id"] for c in cards] == [published["id"], newer["id"]]
    assert cards[0]["rating"] == 4.5 and cards[0]["review_count"] == 2
    linked = api.get(REVIEWS, {"course": published["id"]}).json()
    assert linked["count"] == 2
    assert {r["course_post_id"] for r in linked["results"]} == {published["id"]}
    assert "course_id" not in linked["results"][0]
    from community.models import Review

    Review.objects.filter(pk=row["id"]).update(hidden=True)
    assert api.get(POSTS).json()["results"][0]["review_count"] == 1


def test_filters_by_region_and_size(published, past, places, kong, jihyun, jihyun_api, api):
    bori = Dog.objects.create(owner=jihyun, name="보리", weight_kg=30)
    second = post(
        jihyun_api, {**save_body(places), "visit_date": "2020-01-11", "title": "큰 개와 산책"}
    ).json()
    jihyun_api.post(POSTS, {"course_id": second["id"], "dogs": [kong.pk, bori.pk]}, format="json")
    assert api.get(POSTS, {"size": "small"}).json()["count"] == 2
    large = api.get(POSTS, {"size": "large"}).json()
    assert large["count"] == 1 and large["region_counts"]["수도권"] == 1
    assert api.get(POSTS, {"size": "medium"}).json()["region_counts"]["서울"] == 0
    # 지역을 골라도 다른 지역 버튼의 개수는 그대로다.
    empty = api.get(POSTS, {"region": "인천"}).json()
    assert empty["count"] == 0 and empty["region_counts"]["서울"] == 2
    assert api.get(POSTS, {"region": "부산"}).status_code == 400


def test_copy_saves_new_course_after_recheck(published, places, api, teo_api, jihyun_api):
    path = f"{POSTS}{published['id']}/copy/"
    assert api.post(path, {"visit_date": "2026-12-26"}, format="json").status_code == 401
    yesterday = str(timezone.localdate() - timedelta(days=1))
    assert teo_api.post(path, {"visit_date": yesterday}, format="json").status_code == 400
    first = teo_api.post(path, {"visit_date": "2099-01-03"}, format="json")
    assert first.status_code == 201
    copied = teo_api.get(f"{COURSES}{first.json()['course_id']}/").json()
    assert copied["visit_date"] == "2099-01-03" and copied["post_id"] is None
    assert [(i["place"]["name"], i["time"]) for i in copied["items"]] == [
        ("느티공원", "09:30"),
        ("봄날식당", "11:30"),
        ("초록뜰 카페", "13:30"),
    ]
    # 같은 날짜로 다시 담으면 새로 만들지 않고 이미 담은 코스를 돌려준다.
    again = teo_api.post(path, {"visit_date": "2099-01-03"}, format="json")
    assert again.status_code == 200 and again.json()["course_id"] == first.json()["course_id"]
    assert jihyun_api.get(COURSES).json()["count"] == 1
    # 2099-01-05는 월요일이라 봄날식당이 쉰다. 저장하지 않고 이유를 알려 준다.
    closed = teo_api.post(path, {"visit_date": "2099-01-05"}, format="json")
    assert closed.status_code == 422 and closed.json()["detail"]["order"] == 2
    assert "쉬는 날" in closed.json()["message"]
    assert teo_api.get(COURSES).json()["count"] == 1


def test_unpublish_and_course_deletion(published, past, kong, api, teo_api, jihyun_api):
    path = f"{POSTS}{published['id']}/"
    assert jihyun_api.get(COURSES).json()["results"][0]["post_id"] == published["id"]
    assert jihyun_api.get(f"{COURSES}{past['id']}/").json()["post_id"] == published["id"]
    assert teo_api.delete(path).status_code == 403
    assert jihyun_api.delete(path).status_code == 204
    assert api.get(path).status_code == 404
    assert jihyun_api.get(f"{COURSES}{past['id']}/").json()["post_id"] is None
    body = {"course_id": past["id"], "dogs": [kong.pk]}
    assert jihyun_api.post(POSTS, body, format="json").status_code == 201
    assert jihyun_api.delete(f"{COURSES}{past['id']}/").status_code == 204
    assert api.get(POSTS).json()["count"] == 0


def test_hidden_post_disappears_from_public_pages(published, past, kong, places, api, jihyun_api):
    row = review(jihyun_api, past, places["느티공원"], kong)
    CoursePost.objects.update(hidden=True)
    assert api.get(POSTS).json()["count"] == 0
    assert api.get(f"{POSTS}{published['id']}/").status_code == 404
    assert api.get(f"{REVIEWS}{row['id']}/").json()["course_post_id"] is None
    assert api.get(REVIEWS, {"course": published["id"]}).json()["count"] == 0


@pytest.fixture
def picks(places, kong):
    return dict(
        title="콩이랑 갈 수 있었던 곳",
        content="두 곳 모두 물그릇을 주셨어요.",
        dogs=[kong.pk],
        places=[places["구름 카페"].pk, places["느티공원"].pk],
    )


def test_recommended_course_keeps_order_and_owner(picks, api, jihyun_api, teo_api, places):
    assert api.post(RECOMMENDED, picks, format="json").status_code == 401
    created = jihyun_api.post(RECOMMENDED, picks, format="json")
    assert created.status_code == 201
    path = f"{RECOMMENDED}{created.json()['id']}/"
    data = api.get(path).json()
    assert [s["place"]["name"] for s in data["stops"]] == ["구름 카페", "느티공원"]
    assert data["dogs"] == [{"name": "콩이", "weight_kg": 5.0, "size_class": "small"}]
    assert data["author"]["nickname"] == "콩보리맘" and not data["is_owner"]
    assert teo_api.patch(path, {"title": "수정"}, format="json").status_code == 403
    assert teo_api.delete(path).status_code == 403
    order = [places["느티공원"].pk, places["봄날식당"].pk, places["구름 카페"].pk]
    changed = jihyun_api.patch(path, {"places": order}, format="json").json()
    assert [s["place"]["id"] for s in changed["stops"]] == order
    assert changed["title"] == picks["title"]
    assert jihyun_api.delete(path).status_code == 204
    assert api.get(path).status_code == 404


def test_recommended_course_validation(picks, places, jihyun_api, teo, teo_api):
    foreign = Dog.objects.create(owner=teo, name="단비", weight_kg=14)
    banned = places["달빛식당"].pk
    closed = places["봄날식당"]
    Place.objects.filter(pk=closed.pk).update(is_active=False)
    for change in [
        dict(title=""),
        dict(title="가" * 51),
        dict(content="가" * 301),
        dict(dogs=[]),
        dict(places=[picks["places"][0]]),
        dict(places=[picks["places"][0]] * 2),
        dict(places=[*picks["places"], banned]),
        dict(places=[*picks["places"], closed.pk]),
        dict(places=[*picks["places"], 99999]),
        dict(places=list(range(1, 7))),
    ]:
        response = jihyun_api.post(RECOMMENDED, {**picks, **change}, format="json")
        assert response.status_code == 400, change
    assert (
        jihyun_api.post(RECOMMENDED, {**picks, "dogs": [foreign.pk]}, format="json").status_code
        == 403
    )
    assert RecommendedCourse.objects.count() == 0


def test_favorites_and_multi_region_counts(picks, places, api, jihyun_api, teo_api):
    Place.objects.filter(name="구름 카페").update(sido="경기", sigungu="파주시")
    created = jihyun_api.post(RECOMMENDED, picks, format="json").json()
    data = api.get(RECOMMENDED).json()
    # 두 지역을 지나는 코스는 두 지역에서 모두 찾을 수 있고 전체 개수는 한 번만 센다.
    assert data["region_counts"] == {"수도권": 1, "서울": 1, "경기": 1, "인천": 0}
    assert api.get(RECOMMENDED, {"region": "경기"}).json()["count"] == 1
    path = f"{RECOMMENDED}{created['id']}/favorite/"
    assert api.post(path).status_code == 401
    assert teo_api.post(path).status_code == 201
    assert teo_api.post(path).status_code == 200
    assert teo_api.get(RECOMMENDED, {"favorites": "true"}).json()["results"][0]["favorite"]
    assert jihyun_api.get(RECOMMENDED, {"favorites": "true"}).json()["count"] == 0
    assert api.get(RECOMMENDED, {"favorites": "true"}).json()["count"] == 0
    assert teo_api.delete(path).status_code == 204
    assert teo_api.get(RECOMMENDED, {"favorites": "true"}).json()["count"] == 0


def test_withdrawal_keeps_recommendation_and_removes_published_course(
    published, picks, api, jihyun_api, teo_api
):
    created = jihyun_api.post(RECOMMENDED, picks, format="json").json()
    teo_course = teo_api.post(f"{RECOMMENDED}{created['id']}/favorite/")
    assert teo_course.status_code == 201
    assert withdraw(teo_api).status_code == 204
    assert RecommendedCourse.objects.get().favorites.count() == 0
    assert withdraw(jihyun_api).status_code == 204
    assert api.get(POSTS).json()["count"] == 0
    kept = api.get(RECOMMENDED).json()["results"][0]
    assert kept["author"]["nickname"] == "탈퇴한 사용자" and kept["dogs"][0]["name"] == "콩이"


def test_review_list_searches_by_place_name(past, places, kong, api, jihyun_api):
    review(jihyun_api, past, places["느티공원"], kong)
    review(jihyun_api, past, places["초록뜰 카페"], kong)
    found = api.get(REVIEWS, {"q": "초록"}).json()
    assert [r["place"]["name"] for r in found["results"]] == ["초록뜰 카페"]
    place = found["results"][0]["place"]
    assert (place["kind"], place["sido"], place["sigungu"]) == ("cafe", "서울", "성동구")
    assert found["results"][0]["course_post_id"] is None
    assert api.get(REVIEWS, {"q": ""}).json()["count"] == 2


def test_place_closed_after_visit_blocks_only_new_copy(published, places, teo_api, api):
    PetPolicy.objects.filter(place=places["초록뜰 카페"]).update(pet_allowed=False)
    assert api.get(f"{POSTS}{published['id']}/").status_code == 200
    response = teo_api.post(
        f"{POSTS}{published['id']}/copy/", {"visit_date": "2099-01-03"}, format="json"
    )
    assert response.status_code == 422 and response.json()["detail"]["order"] == 3
