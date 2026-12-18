import os
import re
import json
import sqlite3
from flask import Flask, request, jsonify, render_template
from flask_cors import CORS

DB_PATH = os.getenv("DB_PATH", "food.db")
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "5010"))
DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "")

ALIASES = {
    "яйца": "яйцо",
    "яйцо куриное": "яйцо",
    "яйца куриные": "яйцо",
    "картошка": "картофель",
    "картофеля": "картофель",
    "помидоры": "помидор",
    "томат": "помидор",
    "томаты": "помидор",
    "огурцы": "огурец",
    "лук репчатый": "лук",
    "чеснока": "чеснок",
    "гриб": "грибы",
    "шампиньоны": "грибы",
    "макарон": "макароны",
    "спагетти": "макароны",
    "паста": "макароны",
    "куриное филе": "курица",
    "курицы": "курица",
    "говядины": "говядина",
    "свинины": "свинина",
    "сыра": "сыр",
}

_INGREDIENTS_CACHE = None


def norm_text(s: str) -> str:
    s = (s or "").lower().replace("ё", "е")
    s = re.sub(r"[^а-яa-z0-9\s]", " ", s)
    return " ".join(s.split())


def norm_ing(s: str) -> str:
    n = norm_text(s)
    return ALIASES.get(n, n)


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def get_ingredients_cache():
    global _INGREDIENTS_CACHE
    if _INGREDIENTS_CACHE is None:
        conn = get_db()
        try:
            rows = conn.execute(
                "SELECT name FROM ingredients ORDER BY name COLLATE NOCASE"
            ).fetchall()
        finally:
            conn.close()
        _INGREDIENTS_CACHE = [(r["name"], norm_text(r["name"])) for r in rows]
    return _INGREDIENTS_CACHE


def fetch_all_recipes_with_ings(conn: sqlite3.Connection):
    """Возвращает список рецептов вместе с их ингредиентами из связанных таблиц."""
    rows = conn.execute("""
        SELECT
            r.id AS rid,
            r.title AS name,
            r.cooking_time_min,
            r.steps_json,
            i.name AS ing_name,
            ri.amount AS ing_amount
        FROM recipes r
        LEFT JOIN recipe_ingredients ri ON ri.recipe_id = r.id
        LEFT JOIN ingredients i ON i.id = ri.ingredient_id
        ORDER BY r.id, i.name COLLATE NOCASE
    """).fetchall()

    grouped = {}
    for row in rows:
        rid = row["rid"]
        if rid not in grouped:
            try:
                steps = json.loads(row["steps_json"] or "[]")
            except json.JSONDecodeError:
                steps = []

            cook_min = row["cooking_time_min"]
            time_str = f"{cook_min} минут" if cook_min is not None else ""

            grouped[rid] = {
                "rid": rid,
                "name": row["name"],
                "time": time_str,
                "portions": "",
                "description": "",
                "steps": steps,
                "ingredients": [],
            }

        if row["ing_name"]:
            ing_clean = row["ing_name"].strip()
            grouped[rid]["ingredients"].append({
                "name": ing_clean,
                "quantity": (row["ing_amount"] or "").strip(),
                "norm": norm_ing(ing_clean),
            })

    return list(grouped.values())


def search_recipes(query: str, limit: int = 10):
    user_terms = list({norm_ing(x) for x in query.split(",") if norm_ing(x)})
    if not user_terms:
        return []

    conn = get_db()
    try:
        recipes = fetch_all_recipes_with_ings(conn)
    finally:
        conn.close()

    results = []
    for r in recipes:
        ings = r["ingredients"]
        if not ings:
            continue

        matched = 0
        missing = []
        for ing in ings:
            ing_norm = ing["norm"]
            ing_words = set(ing_norm.split())
            ok = any(ing_norm == u or u in ing_words for u in user_terms)
            if ok:
                matched += 1
            else:
                missing.append(ing["name"])

        if matched > 0:
            total = len(ings)
            results.append({
                "rid": r["rid"],
                "name": r["name"],
                "matched": matched,
                "total": total,
                "missing": missing,
                "ratio": round(matched / total, 3),
            })

    results.sort(key=lambda x: (-x["matched"], len(x["missing"]), -x["ratio"]))
    return results[:limit]


app = Flask(__name__)
if CORS_ORIGINS:
    CORS(app, origins=[o.strip() for o in CORS_ORIGINS.split(",") if o.strip()])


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
    q = norm_text(request.args.get("q", ""))
    if not q:
        return jsonify([])

    items = get_ingredients_cache()
    starts = [name for name, norm in items if norm.startswith(q)]
    starts_set = set(starts)
    in_words = [
        name for name, norm in items
        if name not in starts_set and any(w.startswith(q) for w in norm.split())
    ]
    return jsonify((starts + in_words)[:6])


@app.route("/recipe/<int:rid>")
def api_recipe(rid):
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT id, title, cooking_time_min, steps_json FROM recipes WHERE id = ?",
            (rid,)
        ).fetchone()
        if not row:
            return jsonify({"error": "not found"}), 404

        ing_rows = conn.execute("""
            SELECT i.name, ri.amount
            FROM recipe_ingredients ri
            JOIN ingredients i ON i.id = ri.ingredient_id
            WHERE ri.recipe_id = ?
            ORDER BY i.name COLLATE NOCASE
        """, (rid,)).fetchall()
    finally:
        conn.close()

    try:
        steps = json.loads(row["steps_json"] or "[]")
    except json.JSONDecodeError:
        steps = []

    cook_min = row["cooking_time_min"]
    time_str = f"{cook_min} минут" if cook_min is not None else ""

    return jsonify({
        "name": row["title"],
        "description": "",
        "time": time_str,
        "portions": "",
        "ingredients": [
            {"name": r["name"], "quantity": (r["amount"] or "").strip()}
            for r in ing_rows
        ],
        "steps": steps,
    })


if __name__ == "__main__":
    if not os.path.exists(DB_PATH):
        print(f"❌ База данных не найдена: {DB_PATH}")
    else:
        app.run(host=HOST, port=PORT, debug=DEBUG)
