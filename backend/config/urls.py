from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("api/v1/", include("community.urls")),
    path("api/v1/", include("weather.urls")),
    *([path("admin/", admin.site.urls)] if settings.ADMIN_ENABLED else []),
    path("api/v1/", include("accounts.urls")),
    path("api/v1/", include("dogs.urls")),
    path("api/v1/", include("places.urls")),
    path("api/v1/", include("courses.urls")),
    *static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT),  # DEBUG일 때만 등록돼요
]
