from itertools import groupby

from django.conf import settings
from django.core import serializers
from django.core.management.base import BaseCommand, CommandError
from django.core.management.color import no_style
from django.db import connection, transaction

FILES = ("places.json", "policies.json", "supplies.json")
BATCH = 500


class Command(BaseCommand):
    help = "빈 DB에 공유 장소 자료를 묶어서 넣어요. 멀리 있는 DB(Supabase)에서는 loaddata보다 훨씬 빨라요"

    @transaction.atomic
    def handle(self, **options):
        models = []
        for name in FILES:
            with open(settings.BASE_DIR / "fixtures" / name, encoding="utf-8") as f:
                rows = [d.object for d in serializers.deserialize("json", f)]
            rows.sort(key=lambda o: o._meta.label)
            for _, group in groupby(rows, key=lambda o: o._meta.label):
                models.append(list(group))
        # 다른 표를 가리키는 표가 나중에 오게: 준비물 연결(PlaceSupply)은 준비물(SupplyItem) 뒤
        models.sort(key=lambda objects: self.depth(type(objects[0])))

        for objects in models:
            if type(objects[0]).objects.exists():
                raise CommandError(
                    "이미 장소 자료가 있어요. 새 자료로 고치려면 loaddata를 사용하세요."
                )
        for objects in models:
            model = type(objects[0])
            model.objects.bulk_create(objects, batch_size=BATCH)
            self.stdout.write(f"{model._meta.verbose_name}: {len(objects):,}건")

        # 번호를 직접 넣었으니 다음 번호가 겹치지 않게 맞춰요 (PostgreSQL)
        tables = [type(objects[0]) for objects in models]
        with connection.cursor() as cursor:
            for sql in connection.ops.sequence_reset_sql(no_style(), tables):
                cursor.execute(sql)
        self.stdout.write("장소 자료를 모두 넣었어요.")

    def depth(self, model):
        parents = {f.related_model for f in model._meta.fields if f.is_relation} - {model}
        return 1 + max((self.depth(p) for p in parents), default=0)
