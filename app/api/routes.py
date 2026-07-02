from datetime import datetime
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.core.response import fail, ok
from app.core.security import create_token, get_user_id_from_token, verify_password
from app.db.repository import Repository


router = APIRouter()


class SilentLoginPayload(BaseModel):
    code: str = ""
    openid: str = ""
    mockOpenid: str = ""


class LoginPayload(BaseModel):
    phone: str
    password: str
    openid: str = ""


class ChangePasswordPayload(BaseModel):
    oldPassword: str
    newPassword: str


class StaffCreatePayload(BaseModel):
    name: str
    phone: str
    password: str
    target: float


class OrderCreatePayload(BaseModel):
    studentName: str
    courseName: str
    amount: float
    remark: str = ""


def get_repo(request: Request) -> Repository:
    return request.app.state.repo


def bearer_token(request: Request) -> str:
    authorization = request.headers.get("Authorization", "")
    if authorization.startswith("Bearer "):
        return authorization.removeprefix("Bearer ").strip()
    return authorization.strip()


def auth_user(request: Request) -> dict[str, Any] | None:
    token = bearer_token(request)
    user_id = get_user_id_from_token(token)
    if not user_id:
        return None
    return get_repo(request).find_user_by_id(user_id)


def require_role(request: Request, role: str) -> dict[str, Any] | None:
    user = auth_user(request)
    if not user or user["role"] != role:
        return None
    return user


def public_user(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": user["id"],
        "institutionId": user["institution_id"],
        "name": user["name"],
        "phone": user["phone"],
        "role": user["role"],
        "openid": user["openid"],
        "mustChangePassword": bool(user["must_change_password"]),
        "status": user["status"],
        "target": user["target"],
    }


def public_order(order: dict[str, Any]) -> dict[str, Any]:
    created_at = order["created_at"]
    return {
        "id": order["id"],
        "studentName": order["student_name"],
        "courseName": order["course_name"],
        "student": order["course_name"],
        "teacher": order["student_name"],
        "amount": order["amount"],
        "remark": order["remark"],
        "createdAt": created_at,
        "time": format_time(created_at),
    }


def format_time(value: str) -> str:
    try:
        date = datetime.fromisoformat(value)
    except ValueError:
        return ""
    return date.strftime("%Y-%m-%d %H:%M")


def resolve_openid(payload: SilentLoginPayload | LoginPayload) -> str:
    if isinstance(payload, SilentLoginPayload):
        return payload.openid or payload.mockOpenid
    return payload.openid or f"phone:{payload.phone}"


@router.get("/health")
def health():
    return ok({"status": "up"})


@router.post("/auth/silent-login")
def silent_login(payload: SilentLoginPayload, request: Request):
    openid = resolve_openid(payload)
    if not openid:
        return ok({"status": "need_login"})

    user = get_repo(request).find_user_by_openid(openid)
    if not user:
        return ok({"status": "need_login"})

    token = create_token(user["id"])
    user_data = public_user(user)
    if user["must_change_password"]:
        return ok({"status": "need_change_password", "token": token, "user": user_data})

    return ok({"status": "ok", "token": token, "user": user_data})


@router.post("/auth/login")
def login(payload: LoginPayload, request: Request):
    repo = get_repo(request)
    user = repo.find_user_by_phone(payload.phone)
    if not user:
        return fail(404, "账号不存在，请联系老板")
    if not verify_password(payload.password, user["password_hash"]):
        return fail(401, "手机号或密码错误")

    openid = resolve_openid(payload)
    if repo.is_openid_used_by_other(openid, user["id"]):
        return fail(409, "该微信已绑定其他账号，请联系老板处理")

    repo.update_user_login(user["id"], openid)
    updated = repo.find_user_by_id(user["id"])
    return ok(
        {
            "token": create_token(user["id"]),
            "user": public_user(updated),
            "mustChangePassword": bool(updated["must_change_password"]),
        }
    )


@router.post("/auth/change-password")
def change_password(payload: ChangePasswordPayload, request: Request):
    repo = get_repo(request)
    user = auth_user(request)
    if not user:
        return fail(401, "请先登录")
    if not verify_password(payload.oldPassword, user["password_hash"]):
        return fail(401, "原密码错误")

    repo.update_password(user["id"], payload.newPassword)
    updated = repo.find_user_by_id(user["id"])
    return ok({"user": public_user(updated)})


@router.post("/staff")
def create_staff(payload: StaffCreatePayload, request: Request):
    repo = get_repo(request)
    boss = require_role(request, "boss")
    if not boss:
        return fail(403, "无权限")
    if repo.find_user_by_phone(payload.phone):
        return fail(409, "该手机号已存在")

    staff = repo.create_staff(boss, payload.model_dump())
    return ok(public_user(staff))


@router.get("/staff")
def list_staff(request: Request):
    repo = get_repo(request)
    boss = require_role(request, "boss")
    if not boss:
        return fail(403, "无权限")
    return ok({"list": repo.list_staff(boss["institution_id"])})


@router.post("/orders")
def create_order(payload: OrderCreatePayload, request: Request):
    repo = get_repo(request)
    staff = require_role(request, "staff")
    if not staff:
        return fail(403, "无权限")
    if payload.amount <= 0:
        return fail(401, "订单金额无效")

    order = repo.create_order(
        staff,
        {
            "student_name": payload.studentName,
            "course_name": payload.courseName,
            "amount": payload.amount,
            "remark": payload.remark,
        },
    )
    return ok({"order": public_order(order)})


@router.get("/orders")
def list_orders(request: Request):
    repo = get_repo(request)
    staff = require_role(request, "staff")
    if not staff:
        return fail(403, "无权限")

    return ok({"list": [public_order(order) for order in repo.list_orders(staff["id"])]})


@router.get("/boss/dashboard")
def boss_dashboard(request: Request):
    repo = get_repo(request)
    boss = require_role(request, "boss")
    if not boss:
        return fail(403, "无权限")
    return ok(repo.institution_stats(boss["institution_id"]))


@router.get("/boss/target")
def boss_target(request: Request):
    repo = get_repo(request)
    boss = require_role(request, "boss")
    if not boss:
        return fail(403, "无权限")

    stats = repo.institution_stats(boss["institution_id"])
    return ok(
        {
            "monthAmount": stats["monthAmount"],
            "monthTarget": stats["monthTarget"],
            "completionRate": stats["monthProgress"],
        }
    )


@router.get("/boss/ranking")
def boss_ranking(request: Request):
    repo = get_repo(request)
    boss = require_role(request, "boss")
    if not boss:
        return fail(403, "无权限")
    return ok({"list": repo.ranking(boss["institution_id"])})


@router.get("/staff/dashboard")
def staff_dashboard(request: Request):
    repo = get_repo(request)
    staff = require_role(request, "staff")
    if not staff:
        return fail(403, "无权限")
    return ok(repo.staff_stats(staff["id"], staff["target"]))
