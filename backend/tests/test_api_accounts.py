from datetime import timedelta

import pytest
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import User

from .conftest import PASSWORD

BASE = "/api/v1"


# region: test_one_example
def signup(api, **over):
    body = {"email": "new@example.com", "password": PASSWORD, "nickname": "새내기", **over}
    return api.post(f"{BASE}/auth/signup/", body, format="json")


def test_회원가입은_201이고_비밀번호를_돌려주지_않는다(api, db):
    res = signup(api)
    assert res.status_code == 201
    assert res.data["email"] == "new@example.com" and "password" not in res.data
    assert User.objects.get(email="new@example.com").password != PASSWORD  # 암호화돼 저장


# endregion


# region: test_accounts
def test_같은_이메일은_409_EMAIL_TAKEN(api, jihyun):
    res = signup(api, email="jihyun@example.com")
    assert res.status_code == 409 and res.data["code"] == "EMAIL_TAKEN"
    assert set(res.data) == {"code", "message", "detail"}


def test_짧거나_흔한_비밀번호는_400_VALIDATION_ERROR(api, db):
    for bad in ("short1", "password"):
        res = signup(api, password=bad)
        assert res.status_code == 400 and res.data["code"] == "VALIDATION_ERROR"
        assert "password" in res.data["detail"]


def test_로그인하면_access_refresh_user를_준다(api, jihyun):
    res = api.post(
        f"{BASE}/auth/login/", {"email": "jihyun@example.com", "password": PASSWORD}, format="json"
    )
    assert res.status_code == 200
    assert {"access", "refresh", "user"} <= set(res.data) and res.data["user"][
        "nickname"
    ] == "콩보리맘"


def test_비밀번호가_틀리면_401이고_어느_쪽이_틀렸는지_말하지_않는다(api, jihyun):
    res = api.post(
        f"{BASE}/auth/login/",
        {"email": "jihyun@example.com", "password": "nope-nope-1"},
        format="json",
    )
    assert res.status_code == 401 and res.data["code"] == "TOKEN_INVALID"
    res2 = api.post(
        f"{BASE}/auth/login/",
        {"email": "none@example.com", "password": "nope-nope-1"},
        format="json",
    )
    assert res2.data["message"] == res.data["message"]


def test_로그인은_분당_10번까지(api, jihyun):
    last = None
    for _ in range(11):
        last = api.post(
            f"{BASE}/auth/login/", {"email": "jihyun@example.com", "password": "x"}, format="json"
        )
    assert last.status_code == 429 and last.data["code"] == "THROTTLED"


# endregion


# region: test_tokens
def login(api):
    return api.post(
        f"{BASE}/auth/login/", {"email": "jihyun@example.com", "password": PASSWORD}, format="json"
    ).data


def test_갱신하면_refresh도_새로_나오고_이전_것은_못_쓴다(api, jihyun):
    old = login(api)["refresh"]
    new = api.post(f"{BASE}/auth/token/refresh/", {"refresh": old}, format="json")
    assert new.status_code == 200 and new.data["refresh"] != old and "access" in new.data
    again = api.post(
        f"{BASE}/auth/token/refresh/", {"refresh": old}, format="json"
    )  # 이전 refresh 재사용
    assert again.status_code == 401 and again.data["code"] == "TOKEN_INVALID"


def test_로그아웃하면_그_refresh는_못_쓴다(api, jihyun):
    tokens = login(api)
    api.credentials(HTTP_AUTHORIZATION="Bearer " + tokens["access"])
    assert (
        api.post(f"{BASE}/auth/logout/", {"refresh": tokens["refresh"]}, format="json").status_code
        == 204
    )
    api.credentials()
    res = api.post(f"{BASE}/auth/token/refresh/", {"refresh": tokens["refresh"]}, format="json")
    assert res.status_code == 401


def test_토큰이_없으면_401_TOKEN_INVALID(api, db):
    res = api.get(f"{BASE}/users/me/")
    assert res.status_code == 401 and res.data["code"] == "TOKEN_INVALID"


def test_만료된_access는_401_TOKEN_EXPIRED(api, jihyun):
    token = AccessToken.for_user(jihyun)
    token.set_exp(lifetime=-timedelta(seconds=5))  # 5초 전에 이미 끝난 토큰
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    res = api.get(f"{BASE}/users/me/")
    assert res.status_code == 401 and res.data["code"] == "TOKEN_EXPIRED"


# endregion


def test_내_정보_조회_수정_탈퇴(jihyun_api, jihyun):
    assert jihyun_api.get(f"{BASE}/users/me/").data["email"] == "jihyun@example.com"
    res = jihyun_api.patch(f"{BASE}/users/me/", {"nickname": "콩이맘"}, format="json")
    assert res.status_code == 200 and res.data["nickname"] == "콩이맘"
    assert (
        jihyun_api.patch(f"{BASE}/users/me/", {"email": "x@y.kr"}, format="json").data["email"]
        == "jihyun@example.com"
    )


# region: test_withdraw
def test_탈퇴하면_계정이_잠기고_강아지는_사라지고_같은_이메일로_다시_가입할_수_있다(
    api, jihyun_api, jihyun
):
    from dogs.models import Dog

    Dog.objects.create(owner=jihyun, name="콩이", weight_kg=5)
    assert jihyun_api.delete(f"{BASE}/users/me/").status_code == 204
    jihyun.refresh_from_db()
    assert jihyun.is_active is False and "jihyun" not in jihyun.email  # 개인정보를 비움
    assert Dog.objects.count() == 0
    assert jihyun_api.get(f"{BASE}/users/me/").status_code == 401  # 옛 access 토큰도 막힘
    body = {"email": "jihyun@example.com", "password": PASSWORD}
    assert api.post(f"{BASE}/auth/login/", body, format="json").status_code == 401
    assert signup(api, email="jihyun@example.com", nickname="콩보리맘").status_code == 201


# endregion


def test_signup_is_rate_limited(api, db):
    def signup(i):
        body = {"email": f"many{i}@example.com", "nickname": f"많이{i}", "password": "pass-1234-ok"}
        return api.post("/api/v1/auth/signup/", body, format="json").status_code

    assert [signup(i) for i in range(11)] == [201] * 10 + [429]
