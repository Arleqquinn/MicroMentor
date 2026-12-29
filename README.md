# MicroMentor v1.2

Мобильное и веб-приложение для микрообучения с индивидуальным планом занятий, интервальным
повторением материала и транзакционным учётом прогресса.

Разработано в рамках магистерской диссертации:
**«Оптимизация индивидуальных образовательных траекторий в мобильном приложении на основе анализа
динамики обучения пользователя»**.

## Ключевые изменения по сравнению с бакалаврской ВКР

- Переход от облачной схемы (Firebase Auth, Cloud Firestore, JSONBin.io) к собственной
  контролируемой клиент-серверной архитектуре.
- Безопасная локальная авторизация: хеширование паролей **Argon2** и выдача **JWT** (`access_token`
  на 7 дней).
- Реляционная БД **PostgreSQL 17** с нормализованной схемой (`users`, `courses`, `lessons`,
  `completions`).
- Транзакционное сохранение прогресса (`SELECT ... FOR UPDATE` + `UNIQUE (user_id, lesson_id)`),
  исключающее двойное начисление баллов при параллельных запросах.
- Встроенный каталог (4 курса, 20 уроков, 40 проверочных вопросов) + поддержка импорта локальных
  JSON-выгрузок из `original-courses/`.
- Контейнеризация в **Docker Compose** (изолированная сеть для БД, автоматическая генерация `.env`).
- Устойчивость клиента к сбоям сети: тайм-ауты и кнопка повторной отправки результата урока без
  повторного прохождения квиза.

## Стек технологий

- **Frontend:** Flutter / Dart (`flutter/`)
- **Backend:** FastAPI, Python 3.12, SQLAlchemy, Argon2, JWT (`backend/app/`)
- **База данных:** PostgreSQL 17 (`db/`)
- **Инфраструктура:** Docker Compose, Nginx reverse proxy (`compose.yaml`)

## Структура репозитория

```text
MicroMentor/
├── compose.yaml                 # Оркестрация контейнеров: db, api, web
├── compose.source.yaml          # Сборка из исходников
├── start.cmd / start.command    # Скрипты генерации .env и быстрого старта
├── MicroMentor-changes.md       # Подробный журнал изменений v1.2
├── backend/
│   ├── app/
│   │   ├── main.py              # Маршруты REST API, JWT, транзакции
│   │   ├── catalog.py           # Загрузка и валидация каталога курсов
│   │   ├── progress.py          # Пересчёт баллов, уровня, стрика, импорт профиля
│   │   ├── courses.json         # Встроенный каталог (4 курса, 20 уроков, 40 вопросов)
│   │   └── sample-progress.json # Демонстрационный прогресс для тестового аккаунта
│   ├── tests/
│   │   ├── test_api.py          # Интеграционные тесты API и параллельных запросов
│   │   ├── test_catalog.py      # Тесты валидации каталога и JSON-выгрузок
│   │   └── test_progress.py     # Тесты импорта профиля и расчёта стрика
│   ├── Dockerfile
│   └── requirements.txt / requirements-dev.txt
├── db/
│   ├── Dockerfile
│   └── create-app.sh            # Инициализация пользователя и БД PostgreSQL 17
├── flutter/
│   ├── lib/
│   │   ├── main.dart            # Точка входа и навигация
│   │   ├── models/course_model.dart
│   │   ├── screens/             # auth, home, lesson_list, lesson_detail, profile
│   │   └── services/            # api_client.dart, auth_service.dart, database_service.dart
│   ├── test/
│   │   └── client_test.dart     # Контрактные тесты запросов клиента
│   ├── web/ / android/
│   ├── nginx.conf
│   └── Dockerfile
└── original-courses/
    └── README.md                # Описание формата локальных выгрузок JSON