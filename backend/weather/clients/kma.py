import logging
from time import monotonic
from urllib.parse import unquote

import requests
from django.conf import settings

logger = logging.getLogger(__name__)
BASE_URL = "https://apis.data.go.kr/1360000"


class PublicationPending(ValueError):
    """기상청 응답 03. 해당 발표 자료가 아직 없다."""


def call(path, params, timeout):
    """실패하면 이유를 로그에 남긴다. 예외 전문에는 키가 든 주소가 있어 종류만 적는다."""
    start = monotonic()
    try:
        response = requests.get(
            f"{BASE_URL}/{path}",
            params={"serviceKey": unquote(settings.KMA_SERVICE_KEY.strip()), **params},
            timeout=timeout,
        )
        return parse_response(response)
    except PublicationPending:
        raise
    except Exception as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        logger.warning(
            "기상청 호출 실패 · %s · %s · 상태 %s · %.1f초",
            path,
            type(exc).__name__,
            status or "없음",
            monotonic() - start,
        )
        raise


def fetch(nx, ny, base, *, timeout=3):
    return call(
        "VilageFcstInfoService_2.0/getVilageFcst",
        {
            "numOfRows": 1500,
            "pageNo": 1,
            "dataType": "JSON",
            "nx": nx,
            "ny": ny,
            "base_date": base.strftime("%Y%m%d"),
            "base_time": base.strftime("%H%M"),
        },
        timeout,
    )


def fetch_mid(operation, region, base, *, timeout):
    rows = call(
        f"MidFcstInfoService/{operation}",
        {
            "regId": region,
            "tmFc": base.strftime("%Y%m%d1800"),
            "pageNo": 1,
            "numOfRows": 10,
            "dataType": "JSON",
        },
        timeout,
    )
    return next((row for row in rows if row.get("regId") == region), None)


def parse_response(response):
    response.raise_for_status()
    data = response.json()["response"]
    code = str(data["header"]["resultCode"])
    if code == "03":
        raise PublicationPending()
    if code != "00":
        raise ValueError(
            f"기상청 응답 오류 {code if code.isdecimal() and len(code)<=5 else '미상'}"
        )
    rows = data["body"]["items"]["item"]
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list):
        raise ValueError("기상청 응답 형식 오류")
    return rows
