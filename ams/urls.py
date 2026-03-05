"""
URL configuration for ams project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path
from ui import views as ui_views
from django.contrib.auth import views as auth_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("home/", ui_views.home, name="home"),
    path("", auth_views.LoginView.as_view(template_name="ui/login.html"),name="login"),
    path("logout", ui_views.logout_view, name="logout"),
    path("about/", ui_views.about, name="about"),
    path('course/<int:course_id>/', ui_views.course_detail, name='course_detail'),
    path('course/<int:course_id>/take/', ui_views.take_attendance, name='take_attendance'),
]
admin.site.site_url = '/home' 