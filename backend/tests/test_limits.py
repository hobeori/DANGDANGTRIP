"""비밀번호 대입, 도배, AI 사용량 소진을 막는 횟수 제한"""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.utils import timezone

from accounts.models import User
from ai.models import LlmCallLog
from ai.service import AiFailed
from ai.workflow import Workflow
from tests.conftest import PASSWORD
from tests.test_community import URL, body, places, submit  # noqa: F401

LOGIN = "/api/v1/auth/login/"


def attempt(api, email, address, password="wrong-pass"):
    data = {"email": email, "password": password}
    return api.post(LOGIN, data, format="json", HTTP_X_FORWARDED_FOR=address).status_code


def test_접속_주소를_바꿔도_한_이메일에는_분당_10번까지만_시도한다(api, jihyun, teo):
    email = "jihyun@example.com"
    codes = [attempt(api, email, f"10.0.0.{i}") for i in range(10)]
    assert codes == [401] * 10
    assert attempt(api, f" {email.upper()} ", "10.0.0.98") == 429
    assert attempt(api, email, "10.0.0.99", PASSWORD) == 429
    # 다른 회원은 그대로 로그인할 수 있다.
    assert attempt(api, "teo@example.com", "10.0.0.99", PASSWORD) == 200


def test_가입하지_않은_이메일도_똑같이_막아_가입_여부를_알리지_않는다(api, db):
    codes = [attempt(api, "nobody@example.com", f"10.0.0.{i}") for i in range(11)]
    assert codes == [401] * 10 + [429]


@pytest.mark.parametrize("data", [{}, [], {"email": None}, {"email": ["a"]}])
def test_이메일이_없거나_이상해도_서버_오류가_나지_않는다(api, db, data):
    assert api.post(LOGIN, data, format="json").status_code == 400


def test_글과_댓글은_합쳐서_시간당_30번까지_올린다(body, jihyun_api, teo_api, api):  # noqa: F811
    review = submit(jihyun_api, body).json()["id"]
    comments = f"{URL}{review}/comments/"
    codes = [
        jihyun_api.post(comments, {"content": "좋아요"}, format="json").status_code
        for _ in range(30)
    ]
    assert codes == [201] * 29 + [429]
    # 읽기와 지우기, 다른 회원의 글은 막지 않는다.
    assert api.get(comments).status_code == 200
    assert jihyun_api.delete(f"{URL}{review}/").status_code == 204
    assert submit(jihyun_api, body).status_code == 429


def test_신고는_하루_10번까지(body, jihyun_api, teo_api):  # noqa: F811
    path = f"{URL}{submit(jihyun_api, body).json()['id']}/reports/"
    codes = [teo_api.post(path, {"reason": "도배"}, format="json").status_code for _ in range(11)]
    assert codes == [201] + [409] * 9 + [429]


def test_새로_만든_계정_여러_개로는_후기를_숨길_수_없다(body, jihyun_api, api):  # noqa: F811
    path = f"{URL}{submit(jihyun_api, body).json()['id']}/"
    members = [
        User.objects.create_user(f"new{i}@example.com", PASSWORD, nickname=f"새{i}")
        for i in range(4)
    ]
    for member in members[:3]:
        api.force_authenticate(member)
        assert api.post(path + "reports/", {"reason": "도배"}).status_code == 201
    assert api.get(path).status_code == 200
    # 하루가 지나면 이미 한 신고도 센다.
    User.objects.filter(email__startswith="new").update(
        date_joined=timezone.now() - timedelta(days=2)
    )
    api.force_authenticate(members[3])
    assert api.post(path + "reports/", {"reason": "도배"}).status_code == 201
    assert api.get(path).status_code == 404


def test_AI는_서비스_전체로_하루_한도까지만_부른다(db, settings):
    settings.GMS_KEY = settings.LLM_MODEL = "test"
    settings.GMS_BASE_URL = "https://example.invalid"
    settings.AI_DAILY_CALLS = 2
    old = LlmCallLog.objects.create(
        purpose="plan_v1", model="test", input_tokens=1, output_tokens=1, latency_ms=1, ok=True
    )
    LlmCallLog.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=1))
    reply = ('{"mode":"create","tags":["산책"]}', 1, 1)
    with patch("ai.clients.gms.complete", return_value=reply) as call:
        Workflow().intent("산책 하나")
        Workflow().intent("산책 둘")
        with pytest.raises(AiFailed):
            Workflow().intent("산책 셋")
        assert call.call_count == 2
        # 이미 받아 둔 답은 AI를 부르지 않으므로 계속 쓴다.
        assert Workflow().intent("산책 하나").tags == ["산책"]
