"""요청 횟수 제한. 숫자는 settings의 DEFAULT_THROTTLE_RATES에 모아 둬요."""

from hashlib import sha256

from rest_framework.throttling import SimpleRateThrottle


# region: throttles
class LoginEmailThrottle(SimpleRateThrottle):
    """접속 주소를 바꿔 가며 한 계정의 비밀번호를 대입하지 못하게 이메일로도 세요.
    가입하지 않은 이메일도 똑같이 세서, 막히는지로 가입 여부를 알 수 없어요."""

    scope = "login_email"

    def get_cache_key(self, request, view):
        data = request.data if hasattr(request.data, "get") else {}
        email = str(data.get("email") or "").strip().lower()
        if not email:
            return None  # 이메일이 없으면 로그인 검사에서 400으로 끝나요
        return self.cache_format % {
            "scope": self.scope,
            "ident": sha256(email.encode("utf-8", "replace")).hexdigest(),
        }


class MemberPostThrottle(SimpleRateThrottle):
    """로그인한 회원이 글을 올리는 횟수. 읽기, 고치기, 지우기, 좋아요는 세지 않아요."""

    scope = "community"
    actions = ("create", "comments")

    def get_cache_key(self, request, view):
        if request.method != "POST" or view.action not in self.actions:
            return None
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}


class ReportThrottle(MemberPostThrottle):
    scope = "report"
    actions = ("reports",)


# endregion
