from django.contrib import admin
from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

from homepage.views import page_not_found


urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("homepage.urls")),
    path("accidents/", include("accidents.urls")),
    path("users/", include("users.urls")),
]

handler404 = page_not_found

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
