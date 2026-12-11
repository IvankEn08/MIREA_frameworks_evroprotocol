import pytest
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone

from accidents.forms import AccidentForm
from accidents.models import Accident, AccidentOwnership


@pytest.fixture
def accident(db):
    return Accident.objects.create(
        location="Москва, Тверская, 1", occurred_at=timezone.now()
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    "url",
    [
        "/",
        "/accidents/",
        "/accidents/search/",
        "/accidents/participants/",
        "/accidents/statistics/",
        "/users/about/",
    ],
)
def test_public_pages_open(client, url):
    assert client.get(url).status_code == 200


@pytest.mark.django_db
def test_detail_and_unknown_record(client, accident):
    assert (
        client.get(reverse("accidents:detail", args=[accident.pk])).status_code == 200
    )
    assert client.get(reverse("accidents:detail", args=[999])).status_code == 404


@pytest.mark.django_db
def test_filter_and_pagination(client, accident):
    Accident.objects.create(
        location="Москва, Арбат, 2", occurred_at=timezone.now(), has_fire=True
    )
    response = client.get(reverse("accidents:list"), {"severity": "fire"})
    assert response.status_code == 200
    assert "Арбат" in response.content.decode()
    assert "Тверская" not in response.content.decode()
    for number in range(10):
        Accident.objects.create(
            location=f"Улица {number}, дом 10", occurred_at=timezone.now()
        )
    assert (
        client.get(reverse("accidents:list"), {"page": 2}).context["page_obj"].number
        == 2
    )


@pytest.mark.django_db
def test_invalid_future_date():
    form = AccidentForm(
        data={
            "location": "Москва, улица Пушкина, 10",
            "occurred_at": "2099-01-01T10:00",
        }
    )
    assert not form.is_valid()
    assert "occurred_at" in form.errors


@pytest.mark.django_db
def test_owner_access(client, accident):
    owner = User.objects.create_user(username="owner", password="safe-password-123")
    other = User.objects.create_user(username="other", password="safe-password-123")
    AccidentOwnership.objects.create(accident=accident, user=owner)
    edit_url = reverse("accidents:edit", args=[accident.pk])
    assert client.get(edit_url).status_code == 302
    client.force_login(other)
    assert client.get(edit_url).status_code == 403
    client.force_login(owner)
    assert client.get(edit_url).status_code == 200


@pytest.mark.django_db
def test_comment_requires_login(client, accident):
    url = reverse("accidents:comment_add", args=[accident.pk])
    assert client.post(url, {"text": "Проверка"}).status_code == 302
    user = User.objects.create_user(username="writer", password="safe-password-123")
    client.force_login(user)
    assert client.post(url, {"text": "Проверка"}).status_code == 302
    assert accident.comments.count() == 1
