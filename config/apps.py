from django.contrib.admin.apps import AdminConfig


class GovMatchAdminConfig(AdminConfig):
    default_site = "config.admin.GovMatchAdminSite"
