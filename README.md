# edu-sales-assistant-python-backend

这是教培机构业绩助手的 Python 后端服务，面向 `test-edu-python-frontend` 前端项目。

## 技术栈

- FastAPI
- SQLite
- Pytest

## 本地启动

```bash
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

启动后接口地址：

```text
http://127.0.0.1:8000
```

前端 `.env` 可配置为：

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
VITE_USE_MOCK_API=false
```

## 种子账号

老板账号：

```text
手机号：13900000001
密码：Boss@123
```

员工账号：

```text
手机号：13800000002
密码：Staff@123
```

## 接口返回格式

所有接口默认返回：

```json
{
  "code": 0,
  "message": "ok",
  "data": {}
}
```

这与原微信云函数版本保持一致，方便前端页面层复用。

## 测试

```bash
.\.venv\Scripts\python.exe -m pytest -q
```
