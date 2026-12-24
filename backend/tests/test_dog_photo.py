"""강아지 사진은 선택 사항이다. 사진이 없으면 화면에서 크기별 아이콘을 쓴다."""

from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from dogs.models import Dog

from .conftest import withdraw

DOGS = "/api/v1/dogs/"
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
JPG = b"\xff\xd8\xff\xe0" + b"0" * 64
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"0" * 64


def picture(content=JPG, name="IMG 0001.HEIC", kind="image/jpeg"):
    return SimpleUploadedFile(name, content, content_type=kind)


def stored(settings):
    return sorted(p.name for p in Path(settings.MEDIA_ROOT).rglob("*") if p.is_file())


@pytest.fixture
def dog(jihyun_api):
    response = jihyun_api.post(DOGS, {"name": "콩이", "weight_kg": 5}, format="json")
    assert response.status_code == 201 and response.json()["photo"] is None
    return f"{DOGS}{response.json()['id']}/"


@pytest.mark.parametrize("content,suffix", [(JPG, ".jpg"), (PNG, ".png"), (WEBP, ".webp")])
def test_upload_uses_content_for_name(dog, jihyun_api, settings, content, suffix):
    response = jihyun_api.patch(dog, {"photo": picture(content)}, format="multipart")
    assert response.status_code == 200
    url = response.json()["photo"]
    assert url.startswith("http://testserver/media/dogs/") and url.endswith(suffix)
    # 올린 사람이 붙인 파일 이름은 주소에 남지 않는다.
    assert "IMG" not in url and stored(settings) == [url.rsplit("/", 1)[1]]
    assert response.json()["name"] == "콩이" and response.json()["weight_kg"] == "5.0"


@pytest.mark.parametrize(
    "file",
    [
        picture(b"<svg xmlns='http://www.w3.org/2000/svg'></svg>", "a.svg", "image/svg+xml"),
        picture(b"<html></html>", "a.jpg"),
        picture(JPG + b"0" * (3 * 1024 * 1024)),
    ],
    ids=["svg", "fake-jpg", "too-large"],
)
def test_reject_unsupported_files(dog, jihyun_api, settings, file):
    response = jihyun_api.patch(dog, {"photo": file}, format="multipart")
    assert response.status_code == 400 and "photo" in response.json()["detail"]
    assert stored(settings) == [] and jihyun_api.get(dog).json()["photo"] is None


def test_replace_and_remove_photo(
    dog, jihyun_api, teo_api, settings, django_capture_on_commit_callbacks
):
    assert teo_api.patch(dog, {"photo": picture()}, format="multipart").status_code == 403
    with django_capture_on_commit_callbacks(execute=True):
        first = jihyun_api.patch(dog, {"photo": picture()}, format="multipart").json()["photo"]
    with django_capture_on_commit_callbacks(execute=True):
        second = jihyun_api.patch(dog, {"photo": picture(PNG)}, format="multipart").json()["photo"]
    assert first != second and stored(settings) == [second.rsplit("/", 1)[1]]
    # 이름만 고칠 때는 사진을 건드리지 않는다.
    with django_capture_on_commit_callbacks(execute=True):
        named = jihyun_api.patch(dog, {"name": "콩"}, format="json").json()
    assert named["photo"] == second and len(stored(settings)) == 1
    with django_capture_on_commit_callbacks(execute=True):
        removed = jihyun_api.patch(dog, {"photo": None}, format="json").json()
    assert removed["photo"] is None and stored(settings) == []


def test_photo_is_deleted_with_dog_and_account(
    dog, jihyun_api, settings, django_capture_on_commit_callbacks
):
    jihyun_api.patch(dog, {"photo": picture()}, format="multipart")
    with django_capture_on_commit_callbacks(execute=True):
        assert jihyun_api.delete(dog).status_code == 204
    assert stored(settings) == []
    second = jihyun_api.post(
        DOGS, {"name": "보리", "weight_kg": "15", "photo": picture()}, format="multipart"
    )
    assert second.status_code == 201 and len(stored(settings)) == 1
    with django_capture_on_commit_callbacks(execute=True):
        assert withdraw(jihyun_api).status_code == 204
    assert Dog.objects.count() == 0 and stored(settings) == []


def test_photo_stays_private_to_owner(dog, jihyun_api, teo_api, api):
    jihyun_api.patch(dog, {"photo": picture()}, format="multipart")
    assert teo_api.get(dog).status_code == 403 and api.get(dog).status_code == 401
