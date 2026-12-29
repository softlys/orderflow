<img src="frontend/public/orderflow.svg" width="56" alt="OrderFlow">

# OrderFlow — Business Automation Platform

[![Verification](https://github.com/softlys/orderflow/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/softlys/orderflow/actions/workflows/ci.yml) · [English](README.md) · [Русский](README.ru.md)

Управление арендой от первого сообщения до возврата оборудования. Заказы, склад, сотрудники, импорт таблиц и обращения клиентов работают с общей базой.

![Обзор Rentora](docs/screenshots/dashboard.png)

## Быстрый запуск

Rentora — вымышленная компания. Демо содержит две изолированные организации, историю за полгода, 646 заказов и 571 задачу. Платные API не нужны. Установите Docker с Compose v2 и Python 3. В Windows замените `python3` на `py -3.12`.

~~~sh
git clone https://github.com/softlys/orderflow.git
cd orderflow
python3 scripts/setup.py
docker compose up --build -d
docker compose ps -a
~~~

Откройте [веб-панель](http://localhost:3000), выберите владельца и нажмите **Войти в демо**. Скрипт создаёт локальный .env со случайными паролями. [Демо-аккаунты](docs/demo-guide.md) доступны только в демонстрационном окружении. Не публикуйте его в интернете.

[Swagger](http://localhost:8000/docs) · [ReDoc](http://localhost:8000/redoc) · [Почта](http://localhost:8025) · [Сценарий показа](docs/demo-script.md)

## Рабочие сценарии

1. **OrderFlow.** Создайте клиента, рассчитайте аренду, проверьте дубликаты и подтвердите бронь. Назначьте исполнителя вручную или с учётом графика. Отдельно оформите частичный возврат, повреждения, оплату и залог.
2. **DataBridge.** Загрузите [таблицу с ошибками](examples/customers_errors.xlsx), проверьте соответствие колонок и скачайте отчёт перед подтверждением. [Руководство](docs/data-import.md)
3. **LeadPilot.** Извлеките позиции и даты из обращения, уточните недостающие данные и подтвердите черновик. В демо работают локальные правила. Заказ и сделка создаются под контролем менеджера.
4. **Управление.** Проверьте напоминания, исполнение задач, выручку и загрузку склада. Скачайте данные в Excel или CSV.

## Интерфейс

| [Orders](docs/screenshots/orders.png) | [Kanban](docs/screenshots/kanban.png) |
|---|---|
| ![Orders](docs/screenshots/orders.png) | ![Kanban](docs/screenshots/kanban.png) |
| [DataBridge](docs/screenshots/databridge.png) | [LeadPilot](docs/screenshots/leadpilot.png) |
| ![Import](docs/screenshots/databridge.png) | ![Inquiry](docs/screenshots/leadpilot.png) |

[Details](docs/screenshots/order-details.png) · [Customers](docs/screenshots/customers.png) · [Inventory](docs/screenshots/inventory.png) · [Analytics](docs/screenshots/analytics.png) · [Dark](docs/screenshots/dark.png) · [Mobile](docs/screenshots/mobile-light.png)

## Устройство

~~~mermaid
flowchart LR
  Web[Next.js] --> API[FastAPI]
  API --> Core[Domain services]
  Bot[Aiogram] --> Core
  Core --> DB[(PostgreSQL)]
  Bot --> R[(Redis)]
  API --> R
  Cron[Scheduler] --> DB
  DB --> Worker[Outbox worker]
  Worker --> Core
  Worker --> CRM[CRM and notifications]
~~~

Модульный монолит на Python 3.12 использует FastAPI, Pydantic, SQLAlchemy, asyncpg, PostgreSQL и Alembic. Redis хранит временные данные. Aiogram, API, обработчик очереди и планировщик запускаются отдельно. Веб-панель использует Next.js App Router, React, TypeScript, Tailwind, TanStack и Recharts.

В backend/app находятся API, модули, бот и демоданные. В backend/migrations — схема Alembic. Интерфейс находится в frontend/src, эксплуатационные скрипты в scripts и infrastructure, примеры и документы в examples и docs.

[Архитектура](docs/architecture.md) · [База](docs/database.md) · [Жизненный цикл](docs/order-lifecycle.md) · [Правила расчёта](docs/business-rules.md) · [Права](docs/permissions.md)

## Подключение и проверка

Для реальных сервисов создайте отдельную базу вне деморежима, настройте [переменные](docs/configuration.md), зарегистрируйте владельца и привяжите ключи к его организации.

- [Telegram](docs/telegram-bot.md) использует TELEGRAM_TOKEN и TELEGRAM_ORG_ID. Локально доступен polling, на сервере нужен защищённый HTTPS webhook.
- [AI](docs/ai-integration.md) поддерживает local, disabled, openai и anthropic. Для внешней модели нужны ключ и AI_ORG_ID.
- [Bitrix24](docs/bitrix24.md) требует webhook облачного портала, идентификатор организации и сопоставление стадий.
- Для [REST API](docs/api.md) подготовлена [коллекция Postman](examples/OrderFlow.postman_collection.json). Изучите [тесты](docs/testing.md), [результаты](docs/acceptance-report.md) и [безопасность](SECURITY.md).

## Внедрение и ограничения

Изучите [развёртывание](docs/deployment.md), [восстановление](docs/backup-restore.md) и [адаптацию](docs/customization.md). Для остановки используйте `docker compose down`. До работы с клиентами проверьте реальные подключения в тестовых аккаунтах, сканирование файлов, хранение данных, доступ, нагрузку и реагирование на сбои. Модуль оплат фиксирует операции в учёте. Банковские переводы не выполняются.

Независимый проект [softlys](https://github.com/softlys) для портфолио. [Все права сохранены](NOTICE.md). Подготовлены [варианты адаптации](docs/commercial-use.md) и [тексты для портфолио](docs/portfolio.md).
