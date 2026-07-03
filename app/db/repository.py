import sqlite3
from contextlib import contextmanager
from datetime import datetime, time
from pathlib import Path
from typing import Any

from app.core.security import hash_password


class Repository:
    def __init__(self, database_url: str):
        if not database_url.startswith("sqlite:///"):
            raise ValueError("当前版本仅支持 sqlite:/// 数据库地址")

        self.db_path = Path(database_url.replace("sqlite:///", "", 1))
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init(self):
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS institutions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    monthly_target REAL NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    institution_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    phone TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL,
                    openid TEXT NOT NULL DEFAULT '',
                    must_change_password INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'active',
                    target REAL NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (institution_id) REFERENCES institutions(id)
                );

                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    institution_id INTEGER NOT NULL,
                    staff_id INTEGER NOT NULL,
                    staff_name TEXT NOT NULL,
                    student_name TEXT NOT NULL,
                    course_name TEXT NOT NULL,
                    amount REAL NOT NULL,
                    remark TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (institution_id) REFERENCES institutions(id),
                    FOREIGN KEY (staff_id) REFERENCES users(id)
                );
                """
            )
            self._seed(conn)

    def _seed(self, conn: sqlite3.Connection):
        institution_count = conn.execute("SELECT COUNT(*) FROM institutions").fetchone()[0]
        if institution_count:
            return

        now = datetime.now().isoformat()
        cursor = conn.execute(
            "INSERT INTO institutions (name, monthly_target) VALUES (?, ?)",
            ("默认教培机构", 100000),
        )
        institution_id = cursor.lastrowid

        conn.execute(
            """
            INSERT INTO users
            (institution_id, name, phone, password_hash, role, openid, must_change_password, status, target, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                institution_id,
                "机构老板",
                "13900000001",
                hash_password("Boss@123"),
                "boss",
                "boss-openid",
                0,
                "active",
                0,
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO users
            (institution_id, name, phone, password_hash, role, openid, must_change_password, status, target, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                institution_id,
                "张老师",
                "13800000002",
                hash_password("Staff@123"),
                "staff",
                "staff-openid",
                1,
                "active",
                10000,
                now,
            ),
        )

    def find_user_by_id(self, user_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return dict(row) if row else None

    def find_user_by_phone(self, phone: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE phone = ?", (phone,)).fetchone()
            return dict(row) if row else None

    def find_user_by_openid(self, openid: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE openid = ?", (openid,)).fetchone()
            return dict(row) if row else None

    def is_openid_used_by_other(self, openid: str, exclude_user_id: int) -> bool:
        if not openid:
            return False

        with self.connect() as conn:
            row = conn.execute(
                "SELECT id FROM users WHERE openid = ? AND id != ? LIMIT 1",
                (openid, exclude_user_id),
            ).fetchone()
            return row is not None

    def update_user_login(self, user_id: int, openid: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE users SET openid = ?, status = 'active' WHERE id = ?",
                (openid, user_id),
            )

    def update_password(self, user_id: int, new_password: str) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE users
                SET password_hash = ?, must_change_password = 0
                WHERE id = ?
                """,
                (hash_password(new_password), user_id),
            )

    def create_staff(self, boss: dict[str, Any], staff: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now().isoformat()
        with self.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO users
                (institution_id, name, phone, password_hash, role, openid, must_change_password, status, target, created_at)
                VALUES (?, ?, ?, ?, 'staff', '', 1, 'pending_bind', ?, ?)
                """,
                (
                    boss["institution_id"],
                    staff["name"],
                    staff["phone"],
                    hash_password(staff["password"]),
                    float(staff["target"]),
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM users WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
            return dict(row)

    def list_staff(self, institution_id: int) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, name, phone, target, status
                FROM users
                WHERE institution_id = ? AND role = 'staff'
                ORDER BY id DESC
                """,
                (institution_id,),
            ).fetchall()
            return [dict(row) for row in rows]

    def create_order(self, staff: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        created_at = datetime.now().isoformat()
        with self.connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO orders
                (institution_id, staff_id, staff_name, student_name, course_name, amount, remark, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    staff["institution_id"],
                    staff["id"],
                    staff["name"],
                    payload["student_name"],
                    payload["course_name"],
                    float(payload["amount"]),
                    payload.get("remark", ""),
                    created_at,
                ),
            )
            row = conn.execute(
                "SELECT * FROM orders WHERE id = ?",
                (cursor.lastrowid,),
            ).fetchone()
            return dict(row)

    def list_orders(self, staff_id: int) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM orders
                WHERE staff_id = ?
                ORDER BY created_at DESC
                LIMIT 50
                """,
                (staff_id,),
            ).fetchall()
            return [dict(row) for row in rows]

    def get_institution_target(self, institution_id: int) -> float:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT COALESCE(SUM(target), 0) AS monthly_target
                FROM users
                WHERE institution_id = ?
                    AND role = 'staff'
                    AND status = 'active'
                """,
                (institution_id,),
            ).fetchone()
            return float(row["monthly_target"]) if row else 0

    def sum_orders(self, where_clause: str, params: tuple[Any, ...]) -> float:
        with self.connect() as conn:
            row = conn.execute(
                f"SELECT COALESCE(SUM(amount), 0) AS total FROM orders WHERE {where_clause}",
                params,
            ).fetchone()
            return float(row["total"] or 0)

    def institution_stats(self, institution_id: int) -> dict[str, float]:
        today_start, today_end = self._today_range()
        month_start, month_end = self._month_range()
        today_amount = self.sum_orders(
            "institution_id = ? AND created_at >= ? AND created_at <= ?",
            (institution_id, today_start, today_end),
        )
        month_amount = self.sum_orders(
            "institution_id = ? AND created_at >= ? AND created_at <= ?",
            (institution_id, month_start, month_end),
        )
        month_target = self.get_institution_target(institution_id)
        return self._stats_payload(today_amount, month_amount, month_target)

    def staff_stats(self, staff_id: int, target: float) -> dict[str, float]:
        today_start, today_end = self._today_range()
        month_start, month_end = self._month_range()
        today_amount = self.sum_orders(
            "staff_id = ? AND created_at >= ? AND created_at <= ?",
            (staff_id, today_start, today_end),
        )
        month_amount = self.sum_orders(
            "staff_id = ? AND created_at >= ? AND created_at <= ?",
            (staff_id, month_start, month_end),
        )
        return self._stats_payload(today_amount, month_amount, target)

    def ranking(self, institution_id: int) -> list[dict[str, Any]]:
        month_start, month_end = self._month_range()
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    u.id,
                    u.name,
                    u.target,
                    COALESCE(SUM(o.amount), 0) AS amount
                FROM users u
                LEFT JOIN orders o
                    ON o.staff_id = u.id
                    AND o.created_at >= ?
                    AND o.created_at <= ?
                WHERE u.institution_id = ?
                    AND u.role = 'staff'
                    AND u.status = 'active'
                GROUP BY u.id, u.name, u.target
                ORDER BY amount DESC
                """,
                (month_start, month_end, institution_id),
            ).fetchall()

        result = []
        for row in rows:
            amount = float(row["amount"] or 0)
            target = float(row["target"] or 0)
            result.append(
                {
                    "name": row["name"],
                    "amount": amount,
                    "target": target,
                    "rate": self._progress(amount, target),
                    "status": "在职",
                }
            )
        return result

    @staticmethod
    def _stats_payload(today_amount: float, month_amount: float, month_target: float):
        return {
            "todayAmount": today_amount,
            "monthAmount": month_amount,
            "monthTarget": month_target,
            "monthProgress": Repository._progress(month_amount, month_target),
        }

    @staticmethod
    def _progress(amount: float, target: float) -> int:
        return min(100, round((amount / target) * 100)) if target else 0

    @staticmethod
    def _today_range() -> tuple[str, str]:
        now = datetime.now()
        start = datetime.combine(now.date(), time.min).isoformat()
        end = datetime.combine(now.date(), time.max).isoformat()
        return start, end

    @staticmethod
    def _month_range() -> tuple[str, str]:
        now = datetime.now()
        start = datetime(now.year, now.month, 1).isoformat()
        if now.month == 12:
            end = datetime(now.year + 1, 1, 1).isoformat()
        else:
            end = datetime(now.year, now.month + 1, 1).isoformat()
        return start, end
