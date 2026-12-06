from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path

from contests import views

admin.site.site_header = "Приём работ · управление аккаунтами"
admin.site.index_title = "Аккаунты и права организаторов"

urlpatterns = [
    path("healthz/", views.health_check, name="health_check"),
    path("", views.dashboard, name="dashboard"),
    path("login/", auth_views.LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("admin/", admin.site.urls),
    path("events/new/", views.create_event, name="event_create"),
    path("events/<int:event_id>/", views.event_detail, name="event_detail"),
    path("events/<int:event_id>/entries/", views.add_entry, name="entry_add"),
    path("events/<int:event_id>/jury/", views.add_jury, name="jury_add"),
    path("events/<int:event_id>/jury/<int:user_id>/revoke/", views.revoke_jury, name="jury_revoke"),
    path("events/<int:event_id>/deadline/", views.extend_deadline, name="deadline_extend"),
    path("events/<int:event_id>/submit/", views.submit_archive, name="archive_submit"),
    path("submissions/<int:submission_id>/download/", views.download_archive, name="archive_download"),
]
