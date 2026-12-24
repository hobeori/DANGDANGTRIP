"""소유권은 view에서 확인한다. 쓰기 작업은 조회부터 이력 생성까지 한 트랜잭션으로 처리한다."""

import hashlib
import json

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from accounts.models import lock_user
from common.exceptions import ApiError
from places.serializers import PlaceSerializer
from places.services.checker import usable
from weather.service import course_weather

from ..models import Course, CourseEdit, CourseItem, CoursePreference
from .builder import SLOTS, course_item
from .planning import (
    base_district,
    course_places,
    distance,
    finish,
    nearby,
    rank,
    score,
    slot_condition,
    unavailable,
    verify,
)
from .rehearsal import reset_time


def fields(candidate):
    return dict(
        place=candidate.place,
        area=candidate.area,
        visit_time=candidate.time,
        status=candidate.result.status,
        score=candidate.score,
        score_detail=candidate.parts,
        check_result=candidate.check_data(),
    )


@transaction.atomic
def save(user, data, key, weather=None):
    digest = (
        hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()
        if key
        else ""
    )
    if key:
        if len(key) > 80:
            raise ApiError("VALIDATION_ERROR", "저장 요청 번호가 너무 길어요.")
        lock_user(user)  # 저장 버튼이 두 번 눌려도 코스는 하나만
        existing = user.courses.filter(request_key=key).first()
        if existing:
            if existing.request_digest != digest:
                raise ApiError(
                    "DUPLICATE_REQUEST",
                    "이미 다른 내용으로 저장된 코스예요. 내 코스에서 확인해 주세요.",
                    409,
                )
            return existing, False
    checked = verify({**data, "weather": weather}, data["items"])
    course = Course.objects.create(
        owner=user,
        title=data["title"],
        visit_date=data["visit_date"],
        base_place=checked[0].place,
        radius_km=data["radius_km"],
        include_unverified=data["include_unverified"],
        request_key=key or None,
        request_digest=digest,
    )
    CoursePreference.objects.create(
        course=course,
        start_time=data["start_time"],
        preferences={k: data[k] for k in ("region", "tags", "area")},
    )
    CourseItem.objects.bulk_create(
        [
            CourseItem(course=course, order=row["order"], slot=SLOTS[row["order"]][0], **fields(c))
            for row, c in zip(data["items"], checked)
        ]
    )
    return Course.objects.select_related("preference", "base_place").get(pk=course.pk), True


def settings_for(course):
    return {
        **course.preference.preferences,
        "start_time": course.preference.start_time.strftime("%H:%M"),
        "visit_date": course.visit_date,
        "include_unverified": True,  # 예전에 끄고 저장한 코스도 이제 오래된 자료를 함께 본다
        "radius_km": course.radius_km,
    }


def current_check(check):
    """예전에 저장한 판정에 남은 ‘자료가 오래됐어요’ 안내를 걷어 낸다."""
    reasons = [r for r in check["reasons"] if r["code"] != "STALE_DATA"]
    status = "ok" if check["status"] == "check" and not reasons else check["status"]
    return {**check, "status": status, "reasons": reasons}


def edits_left(course):
    used = CourseEdit.objects.filter(
        item__course=course, method="ai", created_at__date=timezone.localdate()
    )
    if reset := reset_time(course.owner_id):
        used = used.filter(created_at__gt=reset)
    return max(0, settings.AI_EDIT_DAILY_LIMIT - used.count())


def version(course):
    return f'"{course.updated_at.isoformat()}"'


def post_id(course):
    """커뮤니티에 공개한 글의 번호. 공개하지 않았으면 None이다."""
    post = getattr(course, "post", None)
    return post.pk if post else None


def own_reviews(user, courses):
    """코스를 다녀온 날 그 장소에 남긴 내 후기의 번호. {(장소, 방문일): 번호}"""
    rows = user.review_set.filter(
        visit_date__in={c.visit_date for c in courses},
        place__in={i.place_id for c in courses for i in c.items.all()},
    ).order_by("pk")
    return {
        (r["place_id"], r["visit_date"]): r["pk"]
        for r in rows.values("pk", "place_id", "visit_date")
    }


def render(course, weather=None):
    items = []
    for i in course.items.all():
        check = current_check(i.check_result)
        items.append(
            dict(
                order=i.order,
                slot=i.slot,
                time=i.visit_time.strftime("%H:%M"),
                area=i.area,
                status=check["status"],
                score=i.score,
                score_detail=i.score_detail,
                check=check,
                place=PlaceSerializer(i.place).data,
                distance_m=round(distance(course.base_place, i.place) * 1000),
            )
        )
    return dict(
        id=course.id,
        post_id=post_id(course),
        version=version(course),
        title=course.title,
        remaining_today=edits_left(course),
        ai_configured=all((settings.GMS_KEY, settings.GMS_BASE_URL, settings.LLM_MODEL)),
        share_token=course.share_token,
        **settings_for(course),
        **finish(items, weather or course_weather(course)),
    )


def choices(course, order, area=None, pk=None, weather=None, radius_km=None):
    items = list(course.items.all())
    current = next((i for i in items if i.order == order), None)
    if not current:
        raise ApiError("ITEM_NOT_FOUND", "일정에 해당 순서가 없어요.", 404)
    data = settings_for(course)
    if radius_km is not None:
        if radius_km < course.radius_km or radius_km not in settings.RECO_RULES["radii"]:
            raise ApiError(
                "RADIUS_OUT_OF_RANGE", "현재 코스와 같거나 더 넓은 반경을 선택해 주세요."
            )
        data["radius_km"] = radius_km
    cond = slot_condition(data, order, course.base_place, area or current.area)
    region = data["region"]
    query = nearby(
        course_places(region).filter(kind=current.place.kind), course.base_place, data["radius_km"]
    )
    if order == 1:
        query = query.filter(base_district(region))
    if pk:
        query = query.filter(pk=pk)
    candidates = []
    for place in query:
        if order == 1:
            # 기준지가 바뀌어도 기존 장소는 새 반경과 기존 구역·시간 조건을 모두 만족해야 한다.
            others = [
                score(i.place, slot_condition(data, i.order, place, i.area)) for i in items[1:]
            ]
            if any(not usable(c.result) or not c.place.is_active for c in others):
                continue
            cond = slot_condition(data, 1, area=area or current.area)
        elif place.pk == current.place_id:
            continue
        candidate = score(place, cond, data["tags"], weather)
        if usable(candidate.result):
            candidates.append(candidate)
    return current, rank(candidates)


def alternatives(course, order, area=None, radius_km=None):
    _, options = choices(course, order, area, weather=course_weather(course), radius_km=radius_km)
    return [course_item(order, c) for c in options[:3]]


def direction(name):
    last = name[-1:]
    if "0" <= last <= "9":
        last = "영일이삼사오육칠팔구"[int(last)]
    final = (ord(last) - 0xAC00) % 28 if "가" <= last <= "힣" else 0
    return name + ("로" if final in (0, 8) else "으로")


def replace(
    course, order, values, *, method="button", explanation=None, source="template", weather=None
):
    current, options = choices(
        course,
        order,
        values.get("area"),
        values["place_id"],
        weather=weather,
        radius_km=values.get("radius_km"),
    )
    if not options:
        unavailable(order, "선택한 장소는 현재 조건에 맞지 않아요. 다른 장소를 선택해 주세요.")
    candidate = options[0]
    if not explanation:
        explanation = (
            f"{current.place.name}에서 방문 조건에 맞는 {direction(candidate.name)} 바꿨어요."
        )
    old = {"id": current.place_id, "name": current.place.name}
    edit = CourseEdit.objects.create(
        method=method,
        explain_source=source,
        item=current,
        old_place=current.place,
        old_area=current.area,
        new_place=candidate.place,
        explanation=explanation,
    )
    for name, value in fields(candidate).items():
        setattr(current, name, value)
    current.save()
    course.radius_km = values.get("radius_km", course.radius_km)
    if order == 1:
        course.base_place = candidate.place
        others = list(course.items.all())[1:]
        fresh = course_places(settings_for(course)["region"]).in_bulk([i.place_id for i in others])
        for fixed in others:
            cond = slot_condition(settings_for(course), fixed.order, course.base_place, fixed.area)
            c = score(fresh[fixed.place_id], cond, weather=weather)
            fixed.score, fixed.score_detail = c.score, c.parts
            fixed.save(update_fields=["score", "score_detail"])
    course.save(update_fields=["base_place", "radius_km", "updated_at"])
    course.refresh_from_db()
    return {
        **render(course, weather),
        "source": "llm" if method == "ai" else "rule",
        "explanation": explanation,
        "order": order,
        "explain_source": source,
        "edit_id": edit.pk,
        "old_place": old,
        "new_place": dict(
            id=candidate.id,
            name=candidate.name,
            status=candidate.result.status,
            distance_m=round(candidate.distance_km * 1000),
        ),
    }
