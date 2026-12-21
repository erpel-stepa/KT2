import os
import re
import uuid

import pytest
import requests


BASE_URL = os.getenv("AVITO_API_URL", "https://qa-internship.avito.com").rstrip("/")
TIMEOUT = 15
UUID_PATTERN = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}",
    flags=re.IGNORECASE,
)


@pytest.fixture
def api():
    """Отдельная HTTP-сессия для каждого теста."""
    session = requests.Session()
    session.headers.update({"Accept": "application/json"})
    yield session
    session.close()


def register_user(api, username=None, password="QaTest_2026!"):
    """Регистрирует пользователя с уникальным username, если он не задан."""
    credentials = {
        "username": username or f"qa_{uuid.uuid4().hex[:12]}",
        "password": password,
    }
    response = api.post(
        f"{BASE_URL}/api/1/register",
        json=credentials,
        timeout=TIMEOUT,
    )
    return response, credentials


def extract_item_id(response):
    """Извлекает UUID объявления из поля status ответа API."""
    try:
        body = response.json()
    except ValueError as exc:
        raise AssertionError(
            f"Ответ создания объявления не является JSON: {response.text}"
        ) from exc

    match = UUID_PATTERN.search(str(body.get("status", "")))
    assert match, f"В ответе не найден UUID объявления: {body}"
    return match.group(0)


def delete_item(api, item_id):
    """Удаляет тестовое объявление; 404 допустим при повторной очистке."""
    response = api.delete(
        f"{BASE_URL}/api/2/item/{item_id}",
        timeout=TIMEOUT,
    )
    assert response.status_code in (200, 404), (
        f"Не удалось удалить тестовое объявление: "
        f"{response.status_code}, {response.text}"
    )


@pytest.fixture
def registered_user(api):
    response, credentials = register_user(api)
    assert response.status_code == 201, (
        f"Регистрация не прошла: {response.status_code}, {response.text}"
    )

    data = response.json()
    assert "id" in data, f"В ответе регистрации нет id: {data}"
    assert data.get("username") == credentials["username"], data

    return {**credentials, "id": data["id"]}


@pytest.fixture
def authorized_user(api, registered_user):
    response = api.post(
        f"{BASE_URL}/api/1/autorize",
        json={
            "username": registered_user["username"],
            "password": registered_user["password"],
        },
        timeout=TIMEOUT,
    )
    assert response.status_code == 200, (
        f"Авторизация не прошла: {response.status_code}, {response.text}"
    )

    data = response.json()
    assert data.get("accessToken"), f"В ответе нет accessToken: {data}"
    assert data.get("tokenType") == "Bearer", data

    api.headers.update({"Authorization": f"Bearer {data['accessToken']}"})
    return registered_user


@pytest.fixture
def created_item(api, authorized_user):
    item_name = f"qa_test_{uuid.uuid4().hex[:10]}"
    payload = {
        "sellerID": authorized_user["id"],
        "name": item_name,
        "price": 9900,
        "statistics": {
            "likes": 2,
            "viewCount": 3,
            "contacts": 1,
        },
    }

    response = api.post(
        f"{BASE_URL}/api/1/item",
        json=payload,
        timeout=TIMEOUT,
    )
    assert response.status_code == 200, (
        f"Создание объявления не прошло: {response.status_code}, {response.text}"
    )

    item_id = extract_item_id(response)
    item = {
        "id": item_id,
        "name": item_name,
        "seller_id": authorized_user["id"],
    }

    yield item

    delete_item(api, item_id)
