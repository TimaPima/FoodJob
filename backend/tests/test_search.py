# tests/test_search.py
import sqlite3
from pathlib import Path
import database
from seed import seed_db
from services.search import search_recipes, suggest_ingredients


def test_search_and_aliases(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_food.db"
    monkeypatch.setattr(database, "DB_PATH", str(db_file))
    seed_db(db_file)

    # «масло» не должно засчитывать сливочное и растительное как разные совпадения
    res_oil = search_recipes("масло", limit=10)
    assert res_oil == []

    # алиас «тома» должен подсказывать «помидор»
    suggestions = suggest_ingredients("тома")
    assert "помидор" in suggestions

    # сортировка: сначала меньше недостающих ингредиентов
    res = search_recipes("яйцо, лук, картофель", limit=20)
    assert len(res) > 0
    assert res[0]["missing"] <= res[-1]["missing"]

    # RESTRICT при удалении используемого ингредиента
    conn = sqlite3.connect(db_file)
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        conn.execute("DELETE FROM ingredients WHERE name = 'картофель'")
        conn.commit()
        assert False, "Ожидалась ошибка RESTRICT"
    except sqlite3.IntegrityError:
        pass
    finally:
        conn.close()
