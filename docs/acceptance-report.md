# Acceptance report

PASS requires an executed check. BLOCKED requires a stated external cause. NOT TESTED makes no claim.

| Проверка | Статус | Evidence |
|---|---|---|
| Backend запускается. | PASS | Linux Compose and readiness probes |
| Frontend запускается. | PASS | Linux Compose and readiness probes |
| PostgreSQL работает. | PASS | Linux Compose and readiness probes |
| Redis работает. | PASS | Linux Compose and readiness probes |
| Миграции применяются с чистой базы. | PASS | Linux Compose and readiness probes |
| Docker Compose запускает окружение. | PASS | Linux Compose and readiness probes |
| Worker выполняет задачи. | PASS | tests/test_workers.py |
| Scheduler выполняет периодические задачи. | PASS | tests/test_workers.py |
| Авторизация работает. | PASS | tests/test_identity.py, test_workspace.py |
| Разграничение прав работает. | PASS | tests/test_identity.py, test_workspace.py |
| Изоляция организаций проверена. | PASS | tests/test_identity.py, test_workspace.py |
| Клиенты создаются и редактируются. | PASS | tests/test_customers.py |
| Заказы создаются и редактируются. | PASS | tests/test_orders.py and Chromium rental lifecycle |
| Статусы корректно изменяются. | PASS | tests/test_orders.py and Chromium rental lifecycle |
| История изменений сохраняется. | PASS | tests/test_orders.py and Chromium rental lifecycle |
| Дубликаты контролируются. | PASS | tests/test_orders.py and Chromium rental lifecycle |
| Назначение сотрудников работает. | PASS | tests/test_orders.py and Chromium rental lifecycle |
| Бронирование работает. | PASS | tests/test_orders.py and Chromium rental lifecycle |
| Двойное бронирование исключено. | PASS | tests/test_orders.py and Chromium rental lifecycle |
| Выдача и возврат работают. | PASS | tests/test_orders.py and Chromium rental lifecycle |
| Учёт оплат работает. | PASS | tests/test_orders.py and Chromium rental lifecycle |
| Telegram-сценарии протестированы. | PASS | Aiogram dispatcher, simulator and mocked transport |
| Импорт Excel работает. | PASS | test_imports_parsing.py, test_imports_workflow.py |
| Импорт CSV работает. | PASS | test_imports_parsing.py, test_imports_workflow.py |
| Валидация файлов работает. | PASS | test_imports_parsing.py, test_imports_workflow.py |
| Отчёт об ошибках формируется. | PASS | test_imports_parsing.py, test_imports_workflow.py |
| Экспорт Excel работает. | PASS | test_workspace.py and browser download |
| AI-обработка реализована. | PASS | test_leads_rules.py and test_leads_workflow.py |
| Локальная обработка обращений работает. | PASS | test_leads_rules.py and test_leads_workflow.py |
| Интеграция Bitrix24 реализована. | PASS | test_crm_bitrix24.py, mock portal only |
| Демонстрационная CRM работает. | PASS | test_crm_workflow.py |
| Уведомления работают. | PASS | test_workers.py and notification API |
| Аналитика рассчитывается из базы. | PASS | test_workspace.py, revenue and deposits |
| Все страницы подключены к backend. | PASS | 17 connected views in Chromium |
| Все видимые кнопки работают. | NOT TESTED | No exhaustive button-by-role matrix |
| Формы валидируются. | PASS | Vitest and server validation tests |
| Мобильный интерфейс проверен. | PASS | Six dashboard viewports, light and dark |
| Тёмная тема работает. | PASS | Six dashboard viewports, light and dark |
| Демонстрационные данные загружаются. | PASS | Seed, repeat, guarded reset |
| Нет критических ошибок в браузере. | PASS | Chromium route sweep |
| Backend tests проходят. | PASS | 143 passed, 86% line coverage |
| Frontend tests проходят. | PASS | 8 Vitest cases |
| E2E tests проходят. | PASS | 5 Playwright scenarios |
| Линтеры проходят. | PASS | ESLint, Ruff and formatting |
| Type checking проходит. | PASS | MyPy and TypeScript |
| Production build проходит. | PASS | Next.js standalone and container images |
| Проверена безопасность конфигурации. | PASS | Production guard tests and dependency review, see SECURITY.md |
| Проверен запуск с чистого окружения. | PASS | Fresh GitHub-hosted Linux runner |
| Проверено резервное копирование. | PASS | pg_dump and pg_restore, separate DB, counts and sums matched |
| Проверено восстановление на отдельной тестовой базе. | PASS | pg_dump and pg_restore, separate DB, counts and sums matched |
| README соответствует проекту. | PASS | Links and bootstrap sequence checked |
| Скриншоты получены из работающего приложения. | PASS | docs/screenshots |
| Секреты отсутствуют в Git. | PASS | Gitleaks history scan, no findings |
| Репозиторий опубликован. | PASS | softlys/orderflow on main |
| GitHub Actions проверены. | PASS | [Linux CI](https://github.com/softlys/orderflow/actions/runs/52375664943) |
| Финальный отчёт подготовлен. | PASS | [Итоги](final-report.ru.md) |

## External verification

BLOCKED — live Telegram, Bitrix24, OpenAI, Anthropic and remote SMTP need credentials. No public deployment was requested. See [final report](final-report.ru.md) for additional limitations.
