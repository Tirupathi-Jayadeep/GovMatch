from django.urls import path

from notifications import views

app_name = "notifications"
urlpatterns = [
    path("alerts/", views.alert_list, name="list"),
    path("alerts/all/<str:action>/", views.alert_all, name="all"),
    path("alerts/<int:pk>/<str:action>/", views.alert_action, name="action"),
]
