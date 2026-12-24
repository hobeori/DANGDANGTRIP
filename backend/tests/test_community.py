from datetime import timedelta

import pytest
from django.utils import timezone

from dogs.models import Dog

from .conftest import withdraw
from .test_trip import COURSES, places, post, save_body

URL = "/api/v1/reviews/"


@pytest.fixture
def body(jihyun_api, jihyun, places):
    course = post(jihyun_api, {**save_body(places), "visit_date": "2020-01-04"}).json()
    dogs = [
        Dog.objects.create(owner=jihyun, name=n, weight_kg=w).pk
        for n, w in [("콩이", 5), ("보리", 15)]
    ]
    return dict(
        place_id=places["초록뜰 카페"].pk,
        course_id=course["id"],
        visit_date="2020-01-04",
        dogs=dogs,
        area_used="outdoor",
        rating=5,
        content="테라스에서 쉬었어요.",
    )


def submit(client, body):
    return client.post(URL, body, format="json")


def test_past_course_review_filters_and_snapshot(body, jihyun_api, api, teo_api):
    assert submit(api, body).status_code == 401
    res = submit(jihyun_api, body)
    assert res.status_code == 201
    path = URL + str(res.json()["id"]) + "/"
    assert (
        api.get(URL, dict(place=body["place_id"], size="medium", multi="true")).json()["count"] == 1
    )
    assert api.get(URL, dict(size="large")).json()["count"] == 0
    assert api.get(URL, dict(place=12345)).json()["count"] == 0
    assert teo_api.patch(path, dict(content="수정"), format="json").status_code == 403
    assert teo_api.delete(path).status_code == 403
    Dog.objects.all().update(weight_kg=35)
    Dog.objects.all().delete()
    assert jihyun_api.patch(path, dict(content="좋았어요."), format="json").status_code == 200
    data = api.get(path).json()
    assert data["dogs"][1] == dict(name="보리", weight_kg=15, size_class="medium")
    assert data["content"] == "좋았어요." and data["dog_count"] == 2
    assert not data["is_owner"] and "course_id" not in data
    assert jihyun_api.delete(COURSES + str(body["course_id"]) + "/").status_code == 204
    assert jihyun_api.get(path).json()["course_id"] is None


def test_past_courses_link_my_reviews(body, jihyun_api):
    def written(client):
        [course] = client.get(COURSES, {"status": "past"}).json()["results"]
        return {i["place"]["id"]: i["review_id"] for i in course["items"]}

    assert set(written(jihyun_api).values()) == {None}
    review = submit(jihyun_api, body).json()["id"]
    mine = written(jihyun_api)
    assert mine.pop(body["place_id"]) == review
    assert set(mine.values()) == {None}


def test_validate_review(body, jihyun_api, teo_api, teo, places):
    foreign = Dog.objects.create(owner=teo, name="단비", weight_kg=3)
    assert submit(teo_api, dict(body, dogs=[foreign.id])).status_code == 403
    assert submit(jihyun_api, dict(body, dogs=[foreign.id])).status_code == 403
    for patch in [
        dict(visit_date=timezone.localdate() + timedelta(days=1)),
        dict(visit_date="2020-01-03"),
        dict(place_id=places["구름 카페"].pk),
        dict(area_used="both"),
        dict(dogs=[]),
        dict(dogs=body["dogs"] * 2),
        dict(content="a" * 1001),
        dict(rating=6),
    ]:
        assert submit(jihyun_api, dict(body, **patch)).status_code == 400
    assert api_count(jihyun_api) == 0


def api_count(client):
    return client.get(URL).json()["count"]


def test_comments_and_withdrawal(body, jihyun_api, teo_api, api):
    path = URL + str(submit(jihyun_api, body).json()["id"]) + "/"
    comments = path + "comments/"
    assert api.post(comments, {"content": "a"}).status_code == 401
    assert teo_api.post(comments, {"content": "a" * 301}).status_code == 400
    res = teo_api.post(comments, {"content": "고마워요"})
    assert res.status_code == 201
    key = comments + str(res.json()["id"]) + "/"
    assert jihyun_api.delete(key).status_code == 403
    assert api.get(path).json()["comment_count"] == 1
    assert teo_api.delete(key).status_code == 204
    jihyun_api.post(comments, {"content": "답글"})
    withdraw(jihyun_api)
    for data in [api.get(path).json(), api.get(comments).json()["results"][0]]:
        assert data["author"]["nickname"] == "탈퇴한 사용자"


def test_likes_reports_and_public_score(body, jihyun_api, teo_api, api, django_user_model):
    joined = timezone.now() - timedelta(days=2)
    django_user_model.objects.update(date_joined=joined)
    path = URL + str(submit(jihyun_api, body).json()["id"]) + "/"
    assert jihyun_api.post(path + "like/").status_code == 403
    assert teo_api.post(path + "like/").status_code == 201
    assert teo_api.post(path + "like/").status_code == 409
    assert api.get(path).json()["like_count"] == 1
    assert teo_api.delete(path + "like/").status_code == 204
    assert teo_api.post(path + "reports/", {"reason": "도배"}).status_code == 201
    assert teo_api.post(path + "reports/", {"reason": "도배"}).status_code == 409
    from courses.services.planning import course_places

    assert course_places("서울").get(pk=body["place_id"]).rating_count == 1
    for i in range(2):
        api.force_authenticate(
            django_user_model.objects.create_user(
                f"{i}@example.com", "ABC0123!", nickname=f"독자{i}", date_joined=joined
            )
        )
        assert api.post(path + "reports/", {"reason": "도배"}).status_code == 201
    assert api.get(path).status_code == 404 and api_count(api) == 0
    assert course_places("서울").get(pk=body["place_id"]).rating_count == 0
