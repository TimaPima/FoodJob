import json
import random
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "food.db"
SCHEMA_PATH = BASE_DIR / "schema.sql"

ALIASES_SEED = {
    "яйцо": ["яйца", "яйцо куриное", "яйца куриные"],
    "картофель": ["картошка", "картофеля"],
    "помидор": ["помидоры", "томат", "томаты"],
    "огурец": ["огурцы"],
    "лук": ["лук репчатый"],
    "чеснок": ["чеснока"],
    "грибы": ["гриб", "шампиньоны"],
    "макароны": ["макарон", "спагетти", "паста"],
    "курица": ["куриное филе", "курицы"],
    "говядина": ["говядины"],
    "свинина": ["свинины"],
    "сыр": ["сыра"],
    "сливочное масло": ["масло сливочное"],
    "растительное масло": ["масло растительное"],
}

POOL = [
    "картофель", "лук", "чеснок", "морковь", "помидор", "огурец",
    "курица", "говядина", "свинина", "сыр", "молоко", "сметана",
    "сливочное масло", "растительное масло", "капуста", "перец болгарский",
    "грибы", "фасоль", "тунец", "творог", "зелень", "овсянка",
]

TEMPLATES = [
    ("омлет", "Омлет с {a} и {b}", 12, 2, "яйцо", [
        "Взбейте яйца с щепоткой соли.",
        "Нарежьте {a} и {b} (чеснок — не больше 1–2 зубчиков).",
        "Обжарьте на сковороде 5–7 минут под крышкой.",
    ]),
    ("рис", "Жареный рис с {a} и {b}", 25, 2, "рис", [
        "Промойте рис и отварите до готовности.",
        "Нарежьте и обжарьте {a} и {b}.",
        "Соедините рис с обжаренными продуктами и прогрейте 3 минуты.",
    ]),
    ("паста", "Паста с {a} и {b}", 20, 2, "макароны", [
        "Отварите макароны в подсоленной воде.",
        "Обжарьте {a} и {b} на сковороде.",
        "Смешайте пасту с заправкой и прогрейте 2 минуты.",
    ]),
    ("суп", "Суп с {a} и {b}", 40, 4, None, [
        "Вскипятите воду или бульон.",
        "Добавьте {a} и варите 15 минут.",
        "Добавьте {b}, посолите и варите ещё 10–15 минут.",
    ]),
    ("салат", "Салат из {a} и {b}", 10, 2, None, [
        "Промойте и нарежьте {a} и {b}.",
        "Заправьте, посолите и перемешайте.",
        "Подавайте сразу.",
    ]),
]


def get_or_create_ingredient(cur: sqlite3.Cursor, name: str) -> int:
    clean = name.strip().lower().replace("ё", "е")
    cur.execute("INSERT OR IGNORE INTO ingredients (name) VALUES (?)", (clean,))
    cur.execute("SELECT id FROM ingredients WHERE name = ?", (clean,))
    return cur.fetchone()[0]


def seed_db(db_path: Path = DB_PATH) -> None:
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))

    cur = conn.cursor()
    cur.execute("DELETE FROM recipe_ingredients;")
    cur.execute("DELETE FROM ingredient_aliases;")
    cur.execute("DELETE FROM recipes;")

    for base_name, aliases in ALIASES_SEED.items():
        ing_id = get_or_create_ingredient(cur, base_name)
        for alias in aliases:
            cur.execute(
                "INSERT OR IGNORE INTO ingredient_aliases (ingredient_id, alias) VALUES (?, ?)",
                (ing_id, alias.strip().lower().replace("ё", "е")),
            )

    rng = random.Random(42)
    for i in range(100):
        kind, title_tpl, base_time, portions, required_ing, step_tpls = TEMPLATES[i % len(TEMPLATES)]
        candidates = [x for x in POOL if x != required_ing]
        a, b = rng.sample(candidates, 2)

        title = title_tpl.format(a=a, b=b)
        if i >= len(TEMPLATES) * 15:
            title = f"{title} (вариант {i + 1})"

        desc = f"Простой рецепт: {title.lower()}."
        steps = [s.format(a=a, b=b) for s in step_tpls]

        cur.execute(
            """
            INSERT INTO recipes (title, description, portions, cooking_time_min, steps_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (title, desc, portions, max(5, base_time + rng.choice([-5, 0, 5])), json.dumps(steps, ensure_ascii=False)),
        )
        recipe_id = cur.lastrowid

        ing_entries = []
        if required_ing:
            ing_entries.append((required_ing, 3.0 if kind == "омлет" else 200.0, "шт" if kind == "омлет" else "г"))
        for ing in (a, b):
            qty = None if ing == "чеснок" else float(rng.choice([100, 150, 200]))
            unit = None if qty is None else "г"
            ing_entries.append((ing, qty, unit))

        for name, qty, unit in ing_entries:
            ing_id = get_or_create_ingredient(cur, name)
            cur.execute(
                """
                INSERT OR IGNORE INTO recipe_ingredients (recipe_id, ingredient_id, quantity, unit)
                VALUES (?, ?, ?, ?)
                """,
                (recipe_id, ing_id, qty, unit),
            )

    conn.commit()
    conn.close()


if __name__ == "__main__":
    seed_db()
    print(f"✅ База {DB_PATH} пересоздана и заполнена.")
