from django.urls import path

from eligibility import dashboard, views

app_name = "eligibility"
urlpatterns = [
    path("dashboard/", dashboard.dashboard, name="dashboard"),
    path("dashboard/discover/", dashboard.discover, name="discover"),
    path("dashboard/applied/", dashboard.dashboard, {"collection": "applied"}, name="applied"),
    path("dashboard/saved/", dashboard.dashboard, {"collection": "saved"}, name="saved"),
    path("dashboard/recheck/", dashboard.recheck, name="recheck"),
    path("applications/<int:pk>/", dashboard.tracking_detail, name="tracking"),
    path("posts/<int:pk>/track/", dashboard.start_tracking, name="track_post"),
    path("posts/<int:pk>/eligibility/", views.evaluate_post, name="evaluate"),
    path("eligibility/results/<int:pk>/", views.result_detail, name="result"),
    path("eligibility/history/", views.evaluation_history, name="history"),
]
