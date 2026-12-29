# Local demonstration

Rentora is fictional. Use the role chooser at the login screen. Demo shortcuts require APP_ENV=demo and a database ending in _demo.

| Role | Local identity |
|---|---|
| Owner | owner@rentora.example.com |
| Manager | manager@rentora.example.com |
| Employee | employee@rentora.example.com |
| Customer | customer@rentora.example.com |

The generated password is DEMO_PASSWORD in your private .env. No shared password is distributed. The owner also has a membership in the second organization. Switching workspaces changes the visible customers, orders and metrics.

Start with [the guided demonstration](demo-script.md). Never enter personal data. For an intentional reset, stop all application writers and run `docker compose run --rm migrate python -m app.demo.seed --reset`, then restart the stack. This replaces demo records and invalidates their sessions. Running seed without the flag preserves an existing demo. Keep other data in a separate deployment.
