# Telegram workflows

OrderFlow runs one Aiogram process per configured bot. A bot serves one organization, selected by the operator. Telegram users cannot select a tenant, submit a role or open a record just by knowing its UUID. The web simulator uses the same dispatcher, Redis state, permissions and PostgreSQL transactions.

## Попробовать без токена

1. Запустите демоверсию и откройте симулятор Telegram в веб-панели. Все сообщения обрабатываются локально. Используйте вымышленные контакты.
2. Отправьте `/start`. В обычном режиме вы увидите меню своей роли. Чтобы пройти регистрацию с нуля, выберите режим нового клиента и снова отправьте `/start`.
3. Нажмите «Создать профиль клиента», укажите тестовое имя и номер, например `+1 202 555 0145`. Зайдите в «Оформить заказ», выберите начало и срок, категорию, оборудование и количество. Выберите самовывоз или доставку. До нажатия «Подтвердить заказ» заказ не создаётся.
4. Вернитесь в режим менеджера или владельца. В «Новых заявках» откройте номер из предыдущего шага. Подтвердите резерв и назначьте исполнителя. Статус можно проверить в меню клиента.
5. Для проверки задач войдите в веб-панель как сотрудник. Симулятор покажет только задачи этого сотрудника. Примите задачу, начните работу, отметьте пункты, добавьте комментарий или фото и отправьте результат на проверку.

Диалог сохраняется на один час после последнего действия. «Главное меню» оставляет корзину, `/cancel` очищает её. «Назад» возвращает на шаг. Нажимайте кнопки в последнем сообщении. Выбор English в меню меняет язык диалога.

## Connect a development bot

Create a separate bot using [Telegram’s BotFather guide](https://core.telegram.org/bots/tutorial). Store its token in the service environment or an untracked secret file. Keep the token out of command history, issue reports, sample configurations and screenshots.

| Variable | Local polling | Public webhook |
| --- | --- | --- |
| `APP_ENV` | `local` | `production` |
| `APP_URL` | Origin of the web panel | Public HTTPS origin |
| `TELEGRAM_TOKEN` | Development bot token | Separate deployment token |
| `TELEGRAM_ORG_ID` | Active organization UUID from `GET /api/v1/auth/me` | Authorized tenant UUID |
| `TELEGRAM_WEBHOOK_URL` | Empty | Public HTTPS origin followed by `/telegram/webhook` |
| `TELEGRAM_WEBHOOK_SECRET` | Empty | Independent random URL-safe secret, 32–256 characters |
| `DATABASE_URL`, `REDIS_URL` | Same as API | Same as API |

Start the database, Redis, migrations, API and worker using the [deployment guide](deployment.md). From `backend/` with dependencies installed and the environment exported, run `python -m app.bot`. Run only one poller per token. If Telegram already has a webhook registered, the poller exits to avoid interrupting a deployment. Without a token or in demo mode the bot process exits successfully. The demo simulator lives inside the API.

Staff sign in to the web panel and request a Telegram link. The authenticated endpoint `POST /api/v1/auth/telegram-link` returns a token valid for ten minutes. Send `/start <one-time-code>` in a private conversation with the correct bot, or use Telegram’s [start parameter](https://core.telegram.org/bots/features#deep-linking). Never paste a bot token into chat. Requesting a replacement invalidates the previous code. The role and active membership are checked at redemption. Self-registration always creates a customer. A typed phone number is contact information only, and matching phone numbers do not grant access to existing records.

## Deploy the webhook

Route exactly `POST /telegram/webhook` from the HTTPS proxy to port `8081` of the bot process. Preserve the `X-Telegram-Bot-Api-Secret-Token` header. Keep the internal server and `GET /health/live` off the public network. Generate the secret with a password manager or `secrets.token_urlsafe(36)`. Telegram accepts the [documented webhook ports and secret alphabet](https://core.telegram.org/bots/api#setwebhook). The server rejects duplicate or incorrect secret headers before parsing JSON and caps each update at 256 KiB. Telegram sends photo metadata, and the bot fetches the image separately.

Startup registers the webhook for ordinary messages and callbacks, retaining pending updates. Use the standard callback mode that includes the originating message. Replies are sent only in private chats. Forwarding a keyboard, copying its callback or reusing an old button does not authorize an operation.

Use the administrator’s connection check to validate the token and configured webhook against Telegram. A successful check alone cannot establish inbound HTTPS reachability. Verify `/start`, a button, staff linking and a notification against a disposable test organization before customer use. Rotate a leaked token with BotFather, replace the webhook secret and restart the API, bot and worker.

## Request lifecycle

```mermaid
sequenceDiagram
    actor Customer
    participant Bot as Aiogram
    participant FSM as Redis
    participant DB as PostgreSQL
    participant Staff as Web or staff bot
    Customer->>Bot: Choose equipment, dates and quantity
    Bot->>FSM: Save draft and one-screen button tokens
    Bot->>DB: Check capacity and compute quote
    Bot-->>Customer: Show price and separate deposit
    Customer->>Bot: Confirm
    Bot->>DB: Resolve active membership and claim update
    Bot->>DB: Validate terms, insert order, history and outbox
    DB-->>Bot: Commit
    Bot-->>Customer: Order number
    Staff->>DB: Confirm under equipment locks
    DB-->>Staff: Reservation or conflict
```

* An order request checks the entire rental interval. Reservation starts on staff confirmation. A changed price requires another customer approval. Reordering builds a new draft and a new idempotency key.
* Support messages reach managers. Messages sent from an order become public order comments. Free text goes to [LeadPilot](ai-integration.md) when enabled. The customer receives an acknowledgment. A manager reviews the draft before creating any order.
* Tasks use the shared status rules. Photo reports accept JPEG and PNG up to 5 MiB in Telegram and 2 MiB via the simulator. The attachment service verifies the file. Staff can inspect their workload. Managers see deadlines, open assignments, a daily summary and employee load in the organization’s time zone.
* [RedisStorage](https://docs.aiogram.dev/en/latest/dispatcher/finite_state_machine/storages.html#redisstorage) isolates dialogs by bot, organization, mode, chat and user. Buttons carry random handles. The server stores the allowed operations. Roles, resource visibility and record versions are checked again on changes.
* PostgreSQL claims each update in the same transaction as the business mutation. After a successful commit, Redis holds the latest reply. Retrying a failed delivery can resend it while the same screen remains current. A lost acknowledgment can still cause duplicate transport delivery. The order and its payment records remain protected by independent business constraints.
* Telegram notifications use the transactional outbox and the member’s channel preferences. The worker must share the bot configuration. A blocked bot, restricted network or expired token can prevent delivery. No simulator success is evidence of live Telegram connectivity.

## Simulator API and checks

Use authenticated requests with the ordinary CSRF header. `GET /api/v1/telegram/status` reports the configured mode. `POST /api/v1/telegram/test` checks connectivity for administrators. In demo mode it pings Redis only.

`POST /api/v1/telegram/simulate` accepts exactly one of `text`, `callback_data` or `photo` (a JPEG or PNG base64 data URL). Set `as_customer` on every step of the customer preview. Reuse an optional UUID `update_id` only for transmission retries. A replay of the most recent event can return the previous reply. Older duplicate updates perform no mutation. The response includes the effective role and a list of plain-text messages with inline keyboard rows. No role, tenant or Telegram user ID is accepted from a browser.

With a migrated disposable test database and Redis, run the following command from `backend/`.

```sh
python -m pytest -q tests/test_bot_state.py tests/test_bot_transport.py tests/test_bot_conversations.py
```

The tests use a recording Aiogram session and [Dispatcher.feed_update](https://docs.aiogram.dev/en/latest/dispatcher/dispatcher.html). Webhook tests send synthetic HTTP requests in-process, without real credentials.
