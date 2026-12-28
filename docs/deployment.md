# Deployment

## Local computers

Install Docker Engine with Compose v2 on Linux or Docker Desktop on Windows/macOS. From the repository root run `python3 scripts/setup.py` (Windows `py -3.12 scripts/setup.py`), then `docker compose up --build -d`. Check `docker compose ps -a`. The migration process and a bot without credentials exit successfully. Use `docker compose logs -f api worker scheduler` for diagnosis. Stop with `docker compose down`. Keep volumes.

## Ubuntu VPS

1. Use a dedicated machine, a supported Docker Engine with Compose v2 and a DNS name resolving to the machine. Allow only administrative SSH and ports 80/443 from appropriate networks. Protect Docker access as privileged.
2. Clone a reviewed commit. Create .env using the setup script, restrict file permissions and follow [configuration](configuration.md). Use fresh credentials, APP_ENV=production, POSTGRES_DB=orderflow, DOMAIN and APP_URL=https://your-domain. Remove DEMO_PASSWORD. Configure authenticated STARTTLS mail, disable unused integrations and set a metrics credential.
3. Restrict HTTP access to operators for first enrollment. Run `docker compose -p orderflow-live -f compose.yaml -f compose.production.yaml up --build -d`. Caddy obtains TLS certificates and proxies to the internal Next.js service. Only loopback exposes the API and frontend on the host. Keep metrics and mail tools private.
4. Register the owner, set REGISTRATION_ENABLED=false and reapply the same Compose command. Validate the public origin, reset links, roles, alerts, worker heartbeat and backup restore before allowing traffic.
5. For updates take a verified backup and inspect migration changes. Build new images, apply migrations during a maintenance window, verify health and sample workflows. Roll back to a compatible release or restore into a new database and repoint the deployment.

This is an operator procedure. No server, DNS zone, public HTTPS endpoint or external account has been provisioned.
