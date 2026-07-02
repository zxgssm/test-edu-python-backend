def ok(data=None):
    return {"code": 0, "message": "ok", "data": data or {}}


def fail(code: int, message: str):
    return {"code": code, "message": message, "data": None}
