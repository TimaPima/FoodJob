# FoodJob

В `backend/` находятся Flask, SQLite, схема БД и тесты.
В `frontend/` лежат шаблоны, стили, JavaScript и отдельные макеты в `project/`.

Из корня проекта в виртуальном окружении выполните

```sh
python -m pip install Flask pytest
python backend/main.py
```

Откройте http://127.0.0.1:5010/. Flask отдаёт интерфейс и API на одном порту.

Запуск тестов из корня проекта — `python -m pytest backend`.
