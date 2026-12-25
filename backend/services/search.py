import re
from database import get_db


def norm_text(s: str) -> str:
    s = (s or "").lower().replace("ё", "е")
    s = re.sub(r"[^а-яa-z0-9\s]", " ", s)
    return " ".join(s.split())


def resolve_ingredient_ids(conn, raw_terms: list[str]) -> set[int]:
    terms = [norm_text(t) for t in raw_terms if norm_text(t)]
    if not terms:
        return set()

    placeholders = ",".join("?" for _ in terms)
    rows = conn.execute(
        f"""
        SELECT id AS ingredient_id FROM ingredients WHERE name IN ({placeholders})
        UNION
        SELECT ingredient_id FROM ingredient_aliases WHERE alias IN ({placeholders})
        """,
        terms + terms,
    ).fetchall()
    return {r["ingredient_id"] for r in rows}


def search_recipes(query: str, limit: int = 10) -> list[dict]:
    raw_terms = [x.strip() for x in query.split(",") if x.strip()]
    if not raw_terms:
        return []

    with get_db() as conn:
        user_ing_ids = resolve_ingredient_ids(conn, raw_terms)
        if not user_ing_ids:
            return []

        id_placeholders = ",".join("?" for _ in user_ing_ids)
        candidate_rows = conn.execute(
            f"""
            SELECT DISTINCT recipe_id
            FROM recipe_ingredients
            WHERE ingredient_id IN ({id_placeholders})
            """,
            tuple(user_ing_ids),
        ).fetchall()
        candidate_ids = [r["recipe_id"] for r in candidate_rows]
        if not candidate_ids:
            return []

        rec_placeholders = ",".join("?" for _ in candidate_ids)
        rows = conn.execute(
            f"""
            SELECT
                r.id AS rid,
                r.title AS name,
                i.id AS ingredient_id,
                i.name AS ing_name
            FROM recipes r
            JOIN recipe_ingredients ri ON ri.recipe_id = r.id
            JOIN ingredients i ON i.id = ri.ingredient_id
            WHERE r.id IN ({rec_placeholders})
            ORDER BY r.id, i.name COLLATE NOCASE
            """,
            tuple(candidate_ids),
        ).fetchall()

    grouped: dict[int, dict] = {}
    for row in rows:
        rid = row["rid"]
        if rid not in grouped:
            grouped[rid] = {"rid": rid, "name": row["name"], "ings": []}
        grouped[rid]["ings"].append((row["ingredient_id"], row["ing_name"]))

    results = []
    for item in grouped.values():
        ings = item["ings"]
        matched = sum(1 for ing_id, _ in ings if ing_id in user_ing_ids)
        if matched == 0:
            continue
        missing = [name for ing_id, name in ings if ing_id not in user_ing_ids]
        total = len(ings)
        results.append({
            "rid": item["rid"],
            "name": item["name"],
            "matched": matched,
            "total": total,
            "missing": missing,
            "ratio": round(matched / total, 3),
        })

    results.sort(key=lambda x: (len(x["missing"]), -x["ratio"], -x["matched"]))
    return results[:limit]


def suggest_ingredients(query: str, limit: int = 6) -> list[str]:
    q = norm_text(query)
    if not q:
        return []

    like_prefix = f"{q}%"
    like_word = f"% {q}%"

    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT name, 0 AS priority
            FROM ingredients
            WHERE name LIKE ? OR name LIKE ?
            UNION
            SELECT i.name, 1 AS priority
            FROM ingredient_aliases a
            JOIN ingredients i ON i.id = a.ingredient_id
            WHERE a.alias LIKE ? OR a.alias LIKE ?
            ORDER BY priority, name COLLATE NOCASE
            """,
            (like_prefix, like_word, like_prefix, like_word),
        ).fetchall()

    seen = set()
    out = []
    for r in rows:
        name = r["name"]
        if name not in seen:
            seen.add(name)
            out.append(name)
        if len(out) >= limit:
            break
    return out
