import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.mark.django_db
def test_custom_user_model_is_used():
    assert User._meta.label == "accounts.User"


@pytest.mark.django_db
def test_new_user_is_a_client_by_default():
    user = User.objects.create_user(username="alice", password="s3cret-pass")
    assert user.role == User.Role.CLIENT
    assert user.is_staff_member is False


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["ADMIN", "MANAGER", "TECHNICIAN"])
def test_support_roles_are_staff_members(role):
    user = User.objects.create_user(username=f"user-{role}", password="s3cret-pass", role=role)
    assert user.is_staff_member is True


@pytest.mark.django_db
def test_password_is_hashed_not_stored_in_clear():
    user = User.objects.create_user(username="bob", password="s3cret-pass")
    assert user.password != "s3cret-pass"
    assert user.check_password("s3cret-pass")


def test_home_page_responds(client, db):
    response = client.get("/")
    assert response.status_code == 200
    assert b"WORKFLOW AI" in response.content
