import json
import os
from functools import wraps
from pathlib import Path
from flask import Flask, jsonify, render_template, request, session

from database import DB_PATH, get_db
from services.auth import (
    add_or_update_fridge_item,
    authenticate_user,
    ensure_auth_tables,
    get_user_by_id,
    get_user_fridge,
    register_user,
    remove_fridge_item,
)
from services.search import search_recipes, suggest_ingredients

HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "5010"))
DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"

FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"
app = Flask(
    __name__,
    template_folder=str(FRONTEND_DIR / "templates"),
    static_folder=str(FRONTEND_DIR / "static"),
)
app.secret_key = os.getenv("SECRET_KEY", "dev-change-me-in-prod")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"


def format_amount(qty, unit) -> str:
    if qty is None:
        return "по вкусу"
    qty_str = str(int(qty)) if float(qty).is_integer() else str(qty)
    return f"{qty_str} {unit}".strip() if unit else qty_str


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user_id = session.get("user_id")
        if not user_id or not get_user_by_id(user_id):
            return jsonify({"error": "Требуется вход в аккаунт"}), 401
        return fn(*args, **kwargs)
    return wrapper


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/search")
def api_search():
    q = request.args.get("ing", "")
    raw_limit = request.args.get("limit", "10")
    try:
        limit = int(raw_limit)
        if not (1 <= limit <= 50):
            return jsonify({"error": "limit должен быть целым числом от 1 до 50"}), 400
    except ValueError:
        return jsonify({"error": "limit должен быть целым числом от 1 до 50"}), 400
    return jsonify(search_recipes(q, limit=limit))


@app.route("/suggest")
def api_suggest():
    return jsonify(suggest_ingredients(request.args.get("q", ""), limit=6))


@app.route("/recipe/<int:rid>")
def api_recipe(rid: int):
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT id, title, description, portions, cooking_time_min, steps_json
            FROM recipes
            WHERE id = ?
            """,
            (rid,),
        ).fetchone()
        if not row:
            return jsonify({"error": "not found"}), 404

        ing_rows = conn.execute(
            """
            SELECT i.name, ri.quantity, ri.unit
            FROM recipe_ingredients ri
            JOIN ingredients i ON i.id = ri.ingredient_id
            WHERE ri.recipe_id = ?
            ORDER BY i.name COLLATE NOCASE
            """,
            (rid,),
        ).fetchall()

    try:
        steps = json.loads(row["steps_json"] or "[]")
    except json.JSONDecodeError:
        steps = []

    return jsonify({
        "name": row["title"],
        "description": row["description"] or "",
        "time": f"{row['cooking_time_min']} минут",
        "portions": row["portions"],
        "ingredients": [
            {"name": r["name"], "quantity": format_amount(r["quantity"], r["unit"])}
            for r in ing_rows
        ],
        "steps": steps,
    })


# =========== АВТОРИЗАЦИЯ И ЛИЧНЫЙ КАБИНЕТ ===========

@app.post("/api/auth/register")
def api_register():
    data = request.get_json(silent=True) or {}
    user, err = register_user(
        email=data.get("email", ""),
        username=data.get("username", ""),
        password=data.get("password", ""),
    )
    if err:
        return jsonify({"error": err}), 400
    session["user_id"] = user["id"]
    return jsonify({"user": user}), 201


@app.post("/api/auth/login")
def api_login():
    data = request.get_json(silent=True) or {}
    user, err = authenticate_user(
        email=data.get("email", ""),
        password=data.get("password", ""),
    )
    if err:
        return jsonify({"error": err}), 401
    session["user_id"] = user["id"]
    return jsonify({"user": user})


@app.post("/api/auth/logout")
def api_logout():
    session.pop("user_id", None)
    return jsonify({"ok": True})


@app.get("/api/auth/me")
def api_me():
    user = get_user_by_id(session.get("user_id"))
    return jsonify({"user": user})


@app.get("/api/profile")
@login_required
def api_profile():
    user = get_user_by_id(session["user_id"])
    fridge = get_user_fridge(user["id"])
    return jsonify({"user": user, "fridge": fridge})


@app.post("/api/profile/fridge")
@login_required
def api_fridge_add():
    data = request.get_json(silent=True) or {}
    raw_qty = data.get("quantity")
    qty = None
    if raw_qty not in (None, ""):
        try:
            qty = float(raw_qty)
        except (TypeError, ValueError):
            return jsonify({"error": "Некорректное количество"}), 400

    ok, err = add_or_update_fridge_item(
        user_id=session["user_id"],
        ingredient_name=data.get("name", ""),
        quantity=qty,
        unit=data.get("unit"),
    )
    if not ok:
        return jsonify({"error": err}), 400
    return jsonify({"fridge": get_user_fridge(session["user_id"])}), 201


@app.delete("/api/profile/fridge/<int:ingredient_id>")
@login_required
def api_fridge_delete(ingredient_id: int):
    remove_fridge_item(session["user_id"], ingredient_id)
    return jsonify({"fridge": get_user_fridge(session["user_id"])})


if __name__ == "__main__":
    if not os.path.exists(DB_PATH):
        print(f"❌ База данных не найдена: {DB_PATH}")
    else:
        ensure_auth_tables()
        app.run(host=HOST, port=PORT, debug=DEBUG)
