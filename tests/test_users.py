import pytest
from django.contrib.auth.models import Group, User
from django.core import mail
from django.urls import reverse
from django.utils import timezone

from accidents.models import Accident, AccidentOwnership


@pytest.mark.django_db
def test_registration_creates_user_and_opens_success_page(client):
    response = client.post(
        reverse("users:register"),
        {
            "username": "driver",
            "email": "driver@example.org",
            "password1": "Test-password-12345",
            "password2": "Test-password-12345",
        },
    )
    assert response.status_code == 302
    assert response.url == reverse("users:register_done")
    assert User.objects.filter(username="driver").exists()
    assert client.get(response.url).status_code == 200


@pytest.mark.django_db
def test_duplicate_registration_email_is_rejected(client):
    User.objects.create_user(username="first", email="driver@example.org")
    response = client.post(
        reverse("users:register"),
        {
            "username": "second",
            "email": "DRIVER@example.org",
            "password1": "Test-password-12345",
            "password2": "Test-password-12345",
        },
    )
    assert response.status_code == 200
    assert "email" in response.context["form"].errors
    assert User.objects.count() == 1


@pytest.mark.django_db
def test_login_logout_and_profile_ownership(client):
    user = User.objects.create_user(username="owner", password="Test-password-12345")
    other = User.objects.create_user(username="other", password="Test-password-12345")
    assert client.get(reverse("users:profile")).status_code == 302
    response = client.post(
        reverse("users:login"),
        {"username": "owner", "password": "Test-password-12345"},
    )
    assert response.status_code == 302
    response = client.post(
        reverse("users:profile"),
        {"first_name": "Иван", "last_name": "", "email": "owner@example.org"},
    )
    assert response.status_code == 302
    user.refresh_from_db()
    other.refresh_from_db()
    assert user.first_name == "Иван"
    assert other.first_name == ""
    assert client.post(reverse("users:logout")).status_code == 302
    assert client.get(reverse("users:profile")).status_code == 302


@pytest.mark.django_db
def test_password_reset_sends_message(client, settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    User.objects.create_user(
        username="driver", email="driver@example.org", password="Test-password-12345"
    )
    response = client.post(
        reverse("users:password_reset"), {"email": "driver@example.org"}
    )
    assert response.status_code == 302
    assert len(mail.outbox) == 1
    assert "/users/reset/" in mail.outbox[0].body


@pytest.mark.django_db
def test_group_permission_allows_operator_to_edit(client):
    accident = Accident.objects.create(
        location="Москва, улица Тестовая, 1", occurred_at=timezone.now()
    )
    owner = User.objects.create_user(username="owner")
    operator = User.objects.create_user(username="operator")
    AccidentOwnership.objects.create(accident=accident, user=owner)
    group = Group.objects.get(name="Операторы ДТП")
    operator.groups.add(group)
    client.force_login(operator)
    assert client.get(reverse("accidents:edit", args=[accident.pk])).status_code == 200
