import uuid

import pytest

from conftest import (
    BASE_URL,
    TIMEOUT,
    delete_item,
    extract_item_id,
    register_user,
)


PROTECTED_REQUESTS = [
    (
        "post",
        "/api/1/item",
        {
            "sellerID": 1,
            "name": "unauthorized_item",
            "price": 100,
            "statistics": {"likes": 0, "viewCount": 0, "contacts": 0},
        },
    ),
    ("get", f"/api/1/item/{uuid.uuid4()}", None),
    ("get", "/api/1/1/item", None),
    ("get", f"/api/1/statistic/{uuid.uuid4()}", None),
    ("get", f"/api/2/statistic/{uuid.uuid4()}", None),
    ("delete", f"/api/2/item/{uuid.uuid4()}", None),
]


def test_register_user_returns_id_and_username(api):
    response, credentials = register_user(api)
    assert response.status_code == 201, response.text

    data = response.json()
    assert data.get("id") is not None, data
    assert data.get("username") == credentials["username"], data


def test_register_duplicate_username_returns_409(api):
    first, credentials = register_user(api)
    assert first.status_code == 201, first.text

    second = api.post(
        f"{BASE_URL}/api/1/register",
        json=credentials,
        timeout=TIMEOUT,
    )
    assert second.status_code == 409, (
        f"Ожидался 409 при повторной регистрации, получен "
        f"{second.status_code}: {second.text}"
    )


def test_register_without_username_returns_400(api):
    response = api.post(
        f"{BASE_URL}/api/1/register",
        json={"username": "", "password": "QaTest_2026!"},
        timeout=TIMEOUT,
    )
    assert response.status_code == 400, (
        f"Ожидался 400 при пустом username, получен "
        f"{response.status_code}: {response.text}"
    )


def test_authorization_returns_bearer_token(api, registered_user):
    response = api.post(
        f"{BASE_URL}/api/1/autorize",
        json={
            "username": registered_user["username"],
            "password": registered_user["password"],
        },
        timeout=TIMEOUT,
    )
    assert response.status_code == 200, response.text

    data = response.json()
    assert data.get("accessToken"), data
    assert data.get("tokenType") == "Bearer", data


def test_authorization_with_wrong_password_returns_401(api, registered_user):
    response = api.post(
        f"{BASE_URL}/api/1/autorize",
        json={
            "username": registered_user["username"],
            "password": "wrong_password",
        },
        timeout=TIMEOUT,
    )
    assert response.status_code == 401, response.text
    assert "accessToken" not in response.text


@pytest.mark.parametrize(("method", "path", "payload"), PROTECTED_REQUESTS)
def test_protected_routes_require_bearer_token(api, method, path, payload):
    response = getattr(api, method)(
        f"{BASE_URL}{path}",
        json=payload,
        timeout=TIMEOUT,
    )
    assert response.status_code == 401, (
        f"{method.upper()} {path} доступен без токена: "
        f"{response.status_code}, {response.text}"
    )


@pytest.mark.parametrize(("method", "path", "payload"), PROTECTED_REQUESTS)
def test_protected_routes_reject_invalid_bearer_token(
    api, method, path, payload
):
    api.headers["Authorization"] = "Bearer invalid.token.value"
    response = getattr(api, method)(
        f"{BASE_URL}{path}",
        json=payload,
        timeout=TIMEOUT,
    )
    assert response.status_code == 401, (
        f"{method.upper()} {path} принял некорректный токен: "
        f"{response.status_code}, {response.text}"
    )


def test_create_item_rejects_foreign_seller_id(api, authorized_user):
    foreign_seller_id = int(authorized_user["id"]) + 1
    payload = {
        "sellerID": foreign_seller_id,
        "name": f"qa_wrong_owner_{uuid.uuid4().hex[:8]}",
        "price": 100,
        "statistics": {"likes": 0, "viewCount": 0, "contacts": 0},
    }

    response = api.post(
        f"{BASE_URL}/api/1/item",
        json=payload,
        timeout=TIMEOUT,
    )
    assert response.status_code in (400, 401), (
        f"Сервис принял чужой sellerID или вернул неожиданный статус: "
        f"{response.status_code}, {response.text}"
    )


def test_create_item_without_name_returns_400(api, authorized_user):
    payload = {
        "sellerID": authorized_user["id"],
        "price": 100,
        "statistics": {"likes": 0, "viewCount": 0, "contacts": 0},
    }
    response = api.post(
        f"{BASE_URL}/api/1/item",
        json=payload,
        timeout=TIMEOUT,
    )
    assert response.status_code == 400, (
        f"Ожидался отказ при отсутствии name: "
        f"{response.status_code}, {response.text}"
    )


def test_get_item_and_seller_items(api, created_item):
    item_id = created_item["id"]

    item_response = api.get(
        f"{BASE_URL}/api/1/item/{item_id}",
        timeout=TIMEOUT,
    )
    assert item_response.status_code == 200, item_response.text

    item_data = item_response.json()
    assert isinstance(item_data, list), (
        f"Ожидался массив объявлений, получено: {item_data}"
    )
    assert len(item_data) == 1, (
        f"По UUID ожидалось одно объявление, получено: {item_data}"
    )
    assert item_id in str(item_data[0]), (
        f"В ответе нет запрошенного объявления {item_id}: {item_data}"
    )

    seller_response = api.get(
        f"{BASE_URL}/api/1/{created_item['seller_id']}/item",
        timeout=TIMEOUT,
    )
    assert seller_response.status_code == 200, seller_response.text

    seller_items = seller_response.json()
    assert isinstance(seller_items, list), (
        f"Ожидался список объявлений продавца, получено: {seller_items}"
    )
    assert any(item_id in str(item) for item in seller_items), (
        f"В списке продавца нет созданного объявления {item_id}: {seller_items}"
    )


def test_get_statistics_v1_and_v2(api, created_item):
    for version in ("1", "2"):
        response = api.get(
            f"{BASE_URL}/api/{version}/statistic/{created_item['id']}",
            timeout=TIMEOUT,
        )
        assert response.status_code == 200, (
            f"Версия статистики {version}: "
            f"{response.status_code}, {response.text}"
        )
        assert isinstance(response.json(), list), (
            f"Версия статистики {version}: ожидался массив, "
            f"получено {response.json()}"
        )


def test_delete_item_removes_it(api, created_item):
    delete_response = api.delete(
        f"{BASE_URL}/api/2/item/{created_item['id']}",
        timeout=TIMEOUT,
    )
    assert delete_response.status_code == 200, delete_response.text

    get_response = api.get(
        f"{BASE_URL}/api/1/item/{created_item['id']}",
        timeout=TIMEOUT,
    )
    assert get_response.status_code == 404, (
        f"После удаления ожидался 404, получен "
        f"{get_response.status_code}: {get_response.text}"
    )


def test_get_item_with_invalid_uuid_returns_client_error(api, authorized_user):
    response = api.get(
        f"{BASE_URL}/api/1/item/not-a-uuid",
        timeout=TIMEOUT,
    )
    assert response.status_code in (400, 404), (
        f"Ожидался клиентский ответ 400 или 404, получен "
        f"{response.status_code}: {response.text}"
    )


def test_get_nonexistent_item_returns_404(api, authorized_user):
    missing_id = str(uuid.uuid4())
    response = api.get(
        f"{BASE_URL}/api/1/item/{missing_id}",
        timeout=TIMEOUT,
    )
    assert response.status_code == 404, (
        f"Для неизвестного UUID ожидался 404, получен "
        f"{response.status_code}: {response.text}"
    )


def test_delete_nonexistent_item_returns_404(api, authorized_user):
    missing_id = str(uuid.uuid4())
    response = api.delete(
        f"{BASE_URL}/api/2/item/{missing_id}",
        timeout=TIMEOUT,
    )
    assert response.status_code == 404, (
        f"Для удаления неизвестного UUID ожидался 404, получен "
        f"{response.status_code}: {response.text}"
    )


def test_statistics_for_nonexistent_item_returns_404(api, authorized_user):
    missing_id = str(uuid.uuid4())
    for version in ("1", "2"):
        response = api.get(
            f"{BASE_URL}/api/{version}/statistic/{missing_id}",
            timeout=TIMEOUT,
        )
        assert response.status_code == 404, (
            f"Для статистики неизвестного UUID v{version} ожидался 404, "
            f"получен {response.status_code}: {response.text}"
        )


def test_x_user_id_header_cannot_impersonate_another_user(
    api, authorized_user
):
    second_response, _ = register_user(api)
    assert second_response.status_code == 201, second_response.text
    second_user = second_response.json()

    payload = {
        "sellerID": second_user["id"],
        "name": f"qa_spoof_{uuid.uuid4().hex[:8]}",
        "price": 100,
        "statistics": {"likes": 0, "viewCount": 0, "contacts": 0},
    }

    response = api.post(
        f"{BASE_URL}/api/1/item",
        json=payload,
        headers={"X-UserId": str(second_user["id"])},
        timeout=TIMEOUT,
    )

    if response.status_code == 200:
        item_id = extract_item_id(response)
        delete_item(api, item_id)

    assert response.status_code in (400, 401), (
        "Сервис позволил создать объявление от имени другого пользователя "
        "через X-UserId при токене первого пользователя: "
        f"{response.status_code}, {response.text}"
    )


def test_full_item_lifecycle(api, authorized_user):
    """E2E: авторизованный пользователь создаёт, читает и удаляет объявление."""
    payload = {
        "sellerID": authorized_user["id"],
        "name": f"qa_e2e_{uuid.uuid4().hex[:8]}",
        "price": 9900,
        "statistics": {"likes": 1, "viewCount": 2, "contacts": 0},
    }

    create_response = api.post(
        f"{BASE_URL}/api/1/item",
        json=payload,
        timeout=TIMEOUT,
    )
    assert create_response.status_code == 200, create_response.text
    item_id = extract_item_id(create_response)

    try:
        item_response = api.get(
            f"{BASE_URL}/api/1/item/{item_id}",
            timeout=TIMEOUT,
        )
        assert item_response.status_code == 200, item_response.text
        assert isinstance(item_response.json(), list)
        assert len(item_response.json()) == 1
        assert item_id in str(item_response.json()[0])

        seller_response = api.get(
            f"{BASE_URL}/api/1/{authorized_user['id']}/item",
            timeout=TIMEOUT,
        )
        assert seller_response.status_code == 200, seller_response.text
        assert any(
            item_id in str(item) for item in seller_response.json()
        )

        for version in ("1", "2"):
            stats_response = api.get(
                f"{BASE_URL}/api/{version}/statistic/{item_id}",
                timeout=TIMEOUT,
            )
            assert stats_response.status_code == 200, stats_response.text
            assert isinstance(stats_response.json(), list)

        delete_response = api.delete(
            f"{BASE_URL}/api/2/item/{item_id}",
            timeout=TIMEOUT,
        )
        assert delete_response.status_code == 200, delete_response.text

        missing_response = api.get(
            f"{BASE_URL}/api/1/item/{item_id}",
            timeout=TIMEOUT,
        )
        assert missing_response.status_code == 404, missing_response.text
    finally:
        delete_item(api, item_id)
