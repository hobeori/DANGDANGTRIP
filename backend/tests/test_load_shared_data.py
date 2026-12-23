import pytest
from django.core.management import CommandError, call_command

from places.models import PetPolicy, Place, PlaceSupply, SupplyItem


@pytest.mark.django_db
def test_shared_data_matches_loaddata_and_runs_once(django_assert_max_num_queries):
    with django_assert_max_num_queries(400):  # loaddata는 3만 번이 넘어요
        call_command("load_shared_data", verbosity=0)
    fast = {m: list(m.objects.order_by("pk").values()) for m in (Place, PetPolicy)}
    counts = PlaceSupply.objects.count(), SupplyItem.objects.count()
    assert len(fast[Place]) == len(fast[PetPolicy]) > 0

    with pytest.raises(CommandError, match="이미"):
        call_command("load_shared_data", verbosity=0)

    call_command("loaddata", "places.json", "policies.json", "supplies.json", verbosity=0)
    assert counts == (PlaceSupply.objects.count(), SupplyItem.objects.count())
    for model, rows in fast.items():
        assert rows == list(model.objects.order_by("pk").values())

    # 직접 넣은 번호 다음부터 새 번호가 나온다.
    place = Place.objects.order_by("-pk").first()
    last, place.pk = place.pk, None
    place.save(force_insert=True)
    assert place.pk > last
