"""Candidate recruitment and administrative review routes."""

from django.urls import path

from recruitment import views

app_name = "recruitment"
urlpatterns = [
    path("notifications/", views.notification_list, name="list"),
    path("notifications/json", views.notification_json, name="json"),
    path("notifications/add", views.notification_add, name="add"),
    path("notifications/<int:pk>/", views.notification_detail, name="detail"),
    path("notifications/<int:pk>/pdf/", views.notification_pdf, name="pdf"),
    path("posts/<int:pk>/", views.post_detail, name="post"),
    path("admin/review/", views.review_queue, name="review"),
    path("admin/review/ssc/", views.ssc_qualifications, name="ssc_qualifications"),
    path("admin/review/<int:pk>/preview/", views.preview_pathways, name="preview_pathways"),
    path("admin/review/<int:pk>/approve/", views.approve_post, name="approve"),
    path(
        "admin/review/notifications/<int:pk>/",
        views.review_notification,
        name="review_notification",
    ),
]
