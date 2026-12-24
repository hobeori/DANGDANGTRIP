from datetime import timedelta

import pytest
from rest_framework_simplejwt.tokens import AccessToken

from accounts.models import User

from .conftest import PASSWORD, withdraw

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


# region: test_password
NEW_PASSWORD = "new-pass-5678"


def renew(api, refresh):
    return api.post(f"{BASE}/auth/token/refresh/", {"refresh": refresh}, format="json")


def change_password(client, current, new):
    body = {"current_password": current, "password": new}
    return client.post(f"{BASE}/users/me/password/", body, format="json")


def test_비밀번호를_바꾸면_다른_기기는_로그아웃되고_지금_기기는_이어진다(api, jihyun_api, jihyun):
    other = renew(api, login(api)["refresh"]).data["refresh"]  # 다른 기기에서 한 번 갱신한 뒤
    res = change_password(jihyun_api, PASSWORD, NEW_PASSWORD)
    assert res.status_code == 200 and set(res.data) == {"access", "refresh"}
    assert renew(api, other).status_code == 401
    assert renew(api, res.data["refresh"]).status_code == 200
    body = {"email": jihyun.email, "password": PASSWORD}
    assert api.post(f"{BASE}/auth/login/", body, format="json").status_code == 401
    body["password"] = NEW_PASSWORD
    assert api.post(f"{BASE}/auth/login/", body, format="json").status_code == 200


def test_지금_비밀번호가_틀리거나_새_비밀번호가_쉬우면_바뀌지_않는다(jihyun_api, jihyun):
    wrong = change_password(jihyun_api, "nope-nope-1", NEW_PASSWORD)
    assert wrong.status_code == 400 and wrong.data["code"] == "WRONG_PASSWORD"
    weak = change_password(jihyun_api, PASSWORD, "12345678")
    assert weak.status_code == 400 and "password" in weak.data["detail"]
    jihyun.refresh_from_db()
    assert jihyun.check_password(PASSWORD)


def test_로그인하지_않으면_비밀번호를_바꿀_수_없다(api, jihyun):
    assert change_password(api, PASSWORD, NEW_PASSWORD).status_code == 401


def test_비밀번호_확인은_바꾸기와_탈퇴를_합쳐_분당_10번까지(jihyun_api, teo_api):
    tries = [change_password(jihyun_api, "nope", NEW_PASSWORD).status_code for _ in range(5)]
    tries += [withdraw(jihyun_api, "nope").status_code for _ in range(6)]
    assert tries == [400] * 10 + [429]
    assert jihyun_api.get(f"{BASE}/users/me/").status_code == 200  # 내 정보 보기는 세지 않아요
    assert withdraw(teo_api, "nope").status_code == 400


# endregion


# region: test_withdraw
def test_탈퇴하면_계정이_잠기고_강아지는_사라지고_같은_이메일로_다시_가입할_수_있다(
    api, jihyun_api, jihyun
):
    from dogs.models import Dog

    Dog.objects.create(owner=jihyun, name="콩이", weight_kg=5)
    refresh = login(api)["refresh"]
    wrong = withdraw(jihyun_api, "nope-nope-1")
    assert wrong.status_code == 400 and wrong.data["code"] == "WRONG_PASSWORD"
    assert jihyun_api.delete(f"{BASE}/users/me/").status_code == 400  # 비밀번호 없이는 안 돼요
    assert Dog.objects.count() == 1
    assert withdraw(jihyun_api, PASSWORD).status_code == 204
    assert renew(api, refresh).status_code == 401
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
