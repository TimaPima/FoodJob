from __future__ import annotations
import sqlite3
from werkzeug.security import check_password_hash, generate_password_hash
from database import get_db

def ensure_auth_tables() -> None:
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                username TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS user_fridge (
                user_id INTEGER NOT NULL,
                ingredient_id INTEGER NOT NULL,
                quantity REAL CHECK (quantity IS NULL OR quantity >= 0),
                unit TEXT,
                PRIMARY KEY (user_id, ingredient_id),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (ingredient_id) REFERENCES ingredients(id) ON DELETE RESTRICT
            );

            CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
            """
        )
        conn.commit()


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def register_user(email: str, username: str, password: str) -> tuple[dict | None, str | None]:
    email_norm = normalize_email(email)
    name_clean = (username or "").strip()

    if "@" not in email_norm or "." not in email_norm.split("@")[-1]:
        return None, "Введите корректный email"
    if len(name_clean) < 2:
        return None, "Имя пользователя должно быть не короче 2 символов"
    if len(password or "") < 6:
        return None, "Пароль должен быть не короче 6 символов"

    password_hash = generate_password_hash(password, method="pbkdf2:sha256")

    try:
        with get_db() as conn:
            cur = conn.execute(
                """
                INSERT INTO users (email, username, password_hash)
                VALUES (?, ?, ?)
                """,
                (email_norm, name_clean, password_hash),
            )
            conn.commit()
            user_id = cur.lastrowid
    except sqlite3.IntegrityError:
        return None, "Пользователь с таким email уже зарегистрирован"

    return get_user_by_id(user_id), None


def authenticate_user(email: str, password: str) -> tuple[dict | None, str | None]:
    email_norm = normalize_email(email)
    if not email_norm or not password:
        return None, "Укажите email и пароль"

    with get_db() as conn:
        row = conn.execute(
            "SELECT id, email, username, password_hash, created_at FROM users WHERE email = ?",
            (email_norm,),
        ).fetchone()

    if not row or not check_password_hash(row["password_hash"], password):
        return None, "Неверный email или пароль"

    return {
        "id": row["id"],
        "email": row["email"],
        "username": row["username"],
        "created_at": row["created_at"],
    }, None


def get_user_by_id(user_id: int | None) -> dict | None:
    if not user_id:
        return None
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, email, username, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    if not row:
        return None
    return {
        "id": row["id"],
        "email": row["email"],
        "username": row["username"],
        "created_at": row["created_at"],
    }


def get_user_fridge(user_id: int) -> list[dict]:
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT i.id AS ingredient_id, i.name, uf.quantity, uf.unit
            FROM user_fridge uf
            JOIN ingredients i ON i.id = uf.ingredient_id
            WHERE uf.user_id = ?
            ORDER BY i.name COLLATE NOCASE
            """,
            (user_id,),
        ).fetchall()
    return [
        {
            "ingredient_id": r["ingredient_id"],
            "name": r["name"],
            "quantity": r["quantity"],
            "unit": r["unit"],
        }
        for r in rows
    ]


def add_or_update_fridge_item(
    user_id: int,
    ingredient_name: str,
    quantity: float | None,
    unit: str | None,
) -> tuple[bool, str | None]:
    clean_name = (ingredient_name or "").strip().lower().replace("ё", "е")
    if not clean_name:
        return False, "Укажите название продукта"

    unit_clean = (unit or "").strip() or None
    if quantity is not None and quantity < 0:
        return False, "Количество не может быть отрицательным"

    with get_db() as conn:
        row = conn.execute(
            "SELECT id FROM ingredients WHERE name = ?",
            (clean_name,),
        ).fetchone()
        if not row:
            alias_row = conn.execute(
                "SELECT ingredient_id FROM ingredient_aliases WHERE alias = ?",
                (clean_name,),
            ).fetchone()
            if alias_row:
                ing_id = alias_row["ingredient_id"]
            else:
                return False, "Такого продукта нет в справочнике — выберите из подсказок"
        else:
            ing_id = row["id"]

        conn.execute(
            """
            INSERT INTO user_fridge (user_id, ingredient_id, quantity, unit)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id, ingredient_id) DO UPDATE SET
                quantity = excluded.quantity,
                unit = excluded.unit
            """,
            (user_id, ing_id, quantity, unit_clean),
        )
        conn.commit()
    return True, None


def remove_fridge_item(user_id: int, ingredient_id: int) -> None:
    with get_db() as conn:
        conn.execute(
            "DELETE FROM user_fridge WHERE user_id = ? AND ingredient_id = ?",
            (user_id, ingredient_id),
        )
        conn.commit()
