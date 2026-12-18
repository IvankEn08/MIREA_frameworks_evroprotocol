from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "users"
urlpatterns = [
    path("register/", views.RegisterView.as_view(), name="register"),
    path("register/done/", views.RegisterDoneView.as_view(), name="register_done"),
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="users/form.html", extra_context={"heading": "Вход"}
        ),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("profile/", views.ProfileView.as_view(), name="profile"),
    path(
        "password-change/",
        auth_views.PasswordChangeView.as_view(
            template_name="users/form.html",
            extra_context={"heading": "Смена пароля"},
            success_url="/users/password-change/done/",
        ),
        name="password_change",
    ),
    path(
        "password-change/done/",
        auth_views.PasswordChangeDoneView.as_view(
            template_name="users/message.html",
            extra_context={"heading": "Пароль изменён"},
        ),
        name="password_change_done",
    ),
    path(
        "password-reset/",
        auth_views.PasswordResetView.as_view(
            template_name="users/form.html",
            email_template_name="users/reset_email.txt",
            extra_context={"heading": "Восстановление пароля"},
            success_url="/users/password-reset/done/",
        ),
        name="password_reset",
    ),
    path(
        "password-reset/done/",
        auth_views.PasswordResetDoneView.as_view(
            template_name="users/message.html",
            extra_context={"heading": "Письмо отправлено"},
        ),
        name="password_reset_done",
    ),
    path(
        "reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="users/form.html",
            extra_context={"heading": "Новый пароль"},
            success_url="/users/reset/done/",
        ),
        name="password_reset_confirm",
    ),
    path(
        "reset/done/",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="users/message.html",
            extra_context={"heading": "Пароль восстановлен"},
        ),
        name="password_reset_complete",
    ),
    path("about/", views.AboutView.as_view(), name="about"),
]
