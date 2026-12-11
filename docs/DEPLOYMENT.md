# Deploy TalentMatch AI on a single cloud VM

This deployment puts Caddy at the public HTTPS endpoint. Caddy serves the built React app and forwards `/api`, `/health`, and `/ready` to Uvicorn on the same machine. Uvicorn binds to IPv4 loopback and accepts forwarded headers only from `127.0.0.1`. The production launcher always enables secure session cookies.

## Prepare the VM and database

1. Provision a Linux VM with systemd, Python 3.14, Node.js 26, npm, and Caddy. Create a dedicated `talentmatch` service account and place the approved checkout at `/srv/talentmatch`. Give the service account access to its virtual environment and optional model cache. Give the Caddy service read and directory traversal access to `frontend/dist`.
2. Point the public hostname's DNS A record at the VM. This template listens on IPv4 by default. Permit inbound TCP 80 and 443 for Caddy and restrict administrative access. Keep the Uvicorn port and PostgreSQL private. This topology uses Caddy as the first hop. A deployment with a CDN or an additional load balancer needs a separate trusted-proxy configuration using that provider's verified address ranges.
3. Provision PostgreSQL with a dedicated application database and role. Store `DATABASE_URL` in the cloud secret store or a root-owned `/etc/talentmatch/api.env` with mode `0600` for the systemd service. Use a `postgresql+psycopg://` URL. For managed PostgreSQL, verify the server's certificate and hostname with `sslmode=verify-full` and make the provider's CA available to the service as required. Put backups and a restore procedure in place before migrating. [Caddy automatic HTTPS and DNS requirements](https://caddyserver.com/docs/automatic-https) · [PostgreSQL TLS verification](https://www.postgresql.org/docs/current/libpq-ssl.html)

## Build and migrate

Run from the checkout root as an operator with deployment access. Load `DATABASE_URL` from the approved secret source into the migration environment before running Alembic.

```sh
python3.14 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r requirements.txt
npm --prefix frontend ci
npm --prefix frontend run build
backend/.venv/bin/alembic upgrade head
backend/.venv/bin/alembic check
```

Provision the first recruiter through a private interactive terminal with the same database URL. Use an approved operator procedure to verify identity and deliver any recovery code privately.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m app.create_recruiter recruiter-name
```

Contextual matching works with the installed dependencies. For embedding-assisted matching, run the [model setup](../README.md#local-development) before startup and give the service account access to the resulting cache.

## Start the services

1. Install [the API systemd unit](../deploy/talentmatch-api.service) as `/etc/systemd/system/talentmatch-api.service`. Adjust its user and absolute paths if your layout differs. Run `sudo systemctl daemon-reload` and `sudo systemctl enable --now talentmatch-api`.
2. Install [the Caddyfile](../deploy/Caddyfile) as `/etc/caddy/Caddyfile`. In a drop-in for your Caddy systemd service, set the real hostname and the absolute frontend build directory. The hostname value has no scheme. The API listens on port 8000 by default. If you override `TALENTMATCH_API_PORT`, set the same value in both services.

   ```ini
   [Service]
   Environment="TALENTMATCH_HOST=recruit.example.com"
   Environment="TALENTMATCH_STATIC_DIR=/srv/talentmatch/frontend/dist"
   ```

3. Validate using the same Caddy environment, then reload the systemd definitions and start Caddy. Apply future Caddyfile changes with a service restart because the admin API is disabled. Keep the Caddy service's data directory persistent so certificate state survives restarts.

   ```sh
   TALENTMATCH_HOST=recruit.example.com \
     TALENTMATCH_STATIC_DIR=/srv/talentmatch/frontend/dist \
     caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
   sudo systemctl daemon-reload
   sudo systemctl enable caddy
   sudo systemctl restart caddy
   ```

Caddy derives the forwarded scheme and client address from the connection and ignores browser-supplied values for those forwarded headers. Uvicorn trusts only its local proxy connection. The application uses the resulting client address for login and recovery throttling. Session cookies use `Secure`, `HttpOnly`, `SameSite=Strict`, and `Path=/api`. [Caddy reverse proxy header behavior](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy#defaults) · [Uvicorn proxy settings](https://uvicorn.dev/settings/#http)

## Verify the rollout

Run these checks from outside the VM with the real hostname. The first request should return an HTTPS redirect. Both HTTPS endpoints should return HTTP 200. If readiness returns 503, check database reachability, configuration, and migration status before handing off the service.

```sh
curl -sSI http://recruit.example.com/health
curl --fail --show-error https://recruit.example.com/health
curl --fail --show-error https://recruit.example.com/ready
```

- Open the HTTPS frontend in a browser. With synthetic data, sign in, verify the session cookie attributes in developer tools without copying its value, save a reviewed match, move the application stage, and sign out. Confirm saved records are inaccessible after sign-out.
- Verify from a trusted operator environment that the rate limiter uses the external client's actual address and that client-supplied forwarding headers have no effect. Confirm the Uvicorn port is unreachable externally.
- Record the release commit, database migration revision, and acceptance results. If rollout fails, restore the prior compatible app and frontend build. Follow the database backup and restore procedure if a schema change makes that version incompatible.

## Rehearse locally with HTTPS

Build the frontend, start the [local PostgreSQL setup](../README.md#local-development), and apply migrations. Use a synthetic account. Start the API with the production launcher on loopback:

```sh
export DATABASE_URL="$(backend/.venv/bin/python database/local.py url)"
TALENTMATCH_API_PORT=8018 sh deploy/run-api.sh
```

In a second terminal, use isolated Caddy data and configuration directories:

```sh
tm_caddy_data="$(mktemp -d)"
export XDG_DATA_HOME="$tm_caddy_data/data" XDG_CONFIG_HOME="$tm_caddy_data/config"
export TALENTMATCH_HOST=localhost:8448 TALENTMATCH_HTTP_PORT=8088
export TALENTMATCH_BIND=127.0.0.1 TALENTMATCH_API_PORT=8018
export TALENTMATCH_STATIC_DIR="$PWD/frontend/dist"
printf 'Local CA file: %s\n' "$XDG_DATA_HOME/caddy/pki/authorities/local/root.crt"
caddy run --config deploy/Caddyfile --adapter caddyfile
```

In another terminal, use the displayed root certificate path with `curl --cacert` to verify `https://localhost:8448/health` and `/ready`. Check the redirect with `curl -I http://localhost:8088/health`. Caddy's local certificate stays in the temporary directory, and the configuration skips operating-system trust installation. Stop both servers after the rehearsal.

## Card-free Render demo with Neon

Use one Render **Free Web Service** on the Hobby workspace and one Neon **Free** PostgreSQL project. Keep both accounts card-free. Render provides an HTTPS `onrender.com` hostname. The application serves React and FastAPI from that hostname, preserving same-origin sessions. It runs independently of the development Mac. The free web service sleeps after 15 idle minutes and the next visitor can wait about a minute. [Render free-tier behavior](https://render.com/docs/free)

The free demo keeps contextual matching, selectable-text PDFs, and recruiter workflows. It offers pasted resume text for scans and skips scanned pages in mixed PDFs. The full OCR and optional MiniLM remain available in local development. The reduced profile avoids loading the inference models on Render's 512 MB instance. [Render plans](https://render.com/pricing)

1. Sign in to Render and authorize access to this repository. Select **Free** and disable automatic deploys if deployments need explicit control. Deploy a Git revision containing the Render profile only after its push has been approved.
2. Create a Neon Free project in a region close to Render. Store the direct PostgreSQL URL with TLS enabled in Render's secret `DATABASE_URL` environment variable. Use an independently restricted terminal to provision the recruiter account with the documented CLI after migrations. Keep the URL and recruiter credentials out of Git, chat, and logs. Neon Free includes 1 GB of storage, 100 compute-unit hours and 5 GB of network transfer per project per month. [Neon pricing](https://neon.com/pricing)
3. Set the Render runtime to Python, leave the root directory at the repository root, and set the health check path to `/health`. Use the commands below. The launcher applies migrations, enforces secure cookies, and ignores unverified forwarded headers. Client-address throttling may group visitors behind a proxy until Render ingress is verified on the hosted service.

   **Build command**
   ```sh
   python -m pip install -r requirements.txt && npm --prefix frontend ci && VITE_TALENTMATCH_LOW_MEMORY=1 npm --prefix frontend run build
   ```

   **Start command**
   ```sh
   sh deploy/run-render.sh
   ```

4. Verify the public HTTPS homepage, `/health`, `/ready`, and sign-in with a synthetic recruiter. Save a contextual review, track the application, and verify that saved records reload and become inaccessible after sign-out. Add the URL to the résumé and repository only after hosted verification.
