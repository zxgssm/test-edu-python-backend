import os
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

test_db = Path(tempfile.gettempdir()) / "edu_sales_assistant_api_test.db"
if test_db.exists():
    test_db.unlink()
os.environ["EDU_DATABASE_URL"] = f"sqlite:///{test_db}"

from app.main import app


client = TestClient(app)


def login_as_boss():
    response = client.post(
        "/auth/login",
        json={"phone": "13900000001", "password": "Boss@123", "openid": "boss-openid"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["code"] == 0
    return payload["data"]["token"]


def login_as_staff():
    response = client.post(
        "/auth/login",
        json={"phone": "13800000002", "password": "Staff@123", "openid": "staff-openid"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["code"] == 0
    return payload["data"]["token"]


def test_login_returns_frontend_compatible_payload():
    response = client.post(
        "/auth/login",
        json={"phone": "13900000001", "password": "Boss@123", "openid": "boss-openid"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["code"] == 0
    assert payload["message"] == "ok"
    assert payload["data"]["token"]
    assert payload["data"]["user"]["role"] == "boss"
    assert "passwordHash" not in payload["data"]["user"]


def test_silent_login_returns_need_login_for_unknown_openid():
    response = client.post("/auth/silent-login", json={"openid": "unknown-openid"})

    assert response.status_code == 200
    assert response.json() == {
        "code": 0,
        "message": "ok",
        "data": {"status": "need_login"},
    }


def test_boss_can_create_and_list_staff():
    token = login_as_boss()

    create_response = client.post(
        "/staff",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "李老师",
            "phone": "13800009999",
            "password": "Staff@123",
            "target": 12000,
        },
    )

    assert create_response.status_code == 200
    create_payload = create_response.json()
    assert create_payload["code"] == 0
    assert create_payload["data"]["name"] == "李老师"
    assert create_payload["data"]["status"] == "pending_bind"

    list_response = client.get("/staff", headers={"Authorization": f"Bearer {token}"})
    assert list_response.status_code == 200
    phones = [item["phone"] for item in list_response.json()["data"]["list"]]
    assert "13800009999" in phones


def test_staff_can_create_and_list_orders():
    token = login_as_staff()

    create_response = client.post(
        "/orders",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "studentName": "王小明",
            "courseName": "少儿英语",
            "amount": 1800,
            "remark": "首单",
        },
    )

    assert create_response.status_code == 200
    create_payload = create_response.json()
    assert create_payload["code"] == 0
    assert create_payload["data"]["order"]["studentName"] == "王小明"
    assert create_payload["data"]["order"]["student"] == "少儿英语"

    list_response = client.get("/orders", headers={"Authorization": f"Bearer {token}"})
    assert list_response.status_code == 200
    list_payload = list_response.json()
    assert list_payload["code"] == 0
    assert list_payload["data"]["list"][0]["courseName"] == "少儿英语"


def test_dashboard_endpoints_return_frontend_fields():
    boss_token = login_as_boss()
    staff_token = login_as_staff()

    boss_dashboard = client.get(
        "/boss/dashboard",
        headers={"Authorization": f"Bearer {boss_token}"},
    ).json()
    assert boss_dashboard["code"] == 0
    assert {"todayAmount", "monthAmount", "monthTarget", "monthProgress"} <= set(
        boss_dashboard["data"].keys()
    )
    assert boss_dashboard["data"]["monthTarget"] == 10000

    ranking = client.get(
        "/boss/ranking",
        headers={"Authorization": f"Bearer {boss_token}"},
    ).json()
    assert ranking["code"] == 0
    assert isinstance(ranking["data"]["list"], list)

    staff_dashboard = client.get(
        "/staff/dashboard",
        headers={"Authorization": f"Bearer {staff_token}"},
    ).json()
    assert staff_dashboard["code"] == 0
    assert {"todayAmount", "monthAmount", "monthTarget", "monthProgress"} <= set(
        staff_dashboard["data"].keys()
    )
