# Dashboard

The website where a person reviews the fix scripts the AI writes (Xander). The code is in
`frontend/boombox/`. It talks to the Boombox API in [server/api](../server/api/README.md#for-the-dashboard).

| Page | What it shows |
|---|---|
| Review | Fix scripts waiting for review: severity, client, the AI's explanation, the LLM judge's opinion, and the script. Edit the script (Modify), then Approve & deploy or Deny. The switch at the top turns on auto-approve: fixes the judge approves run without waiting |
| Backlog | Every fix that was approved (or approved and already run: "Executed") or denied, and by whom |
| Dashboard | Alerts over time, by severity and by client, and what the AI cost |
| Clients | Registered machines with their type (Linux or Windows), when they were last seen, and their pending fixes. Select one to manage its osquery queries (turn on/off, edit or rename, remove, add one from the defaults for its OS or a custom one; an edited default becomes custom and gets `_custom` added to its name, so the default can be added back), disable it (disabled clients are listed last), or write a custom remediation script that goes into the Review queue |

`docker compose up --build` from the repo root builds the website and serves it with nginx
at http://localhost (port 80). nginx also forwards the website's `/api` and `/health` calls to
the API (`api:8080`). The two files for that are `Dockerfile` and `nginx.conf` in this folder.

The website follows the computer's light or dark mode (the colors are CSS variables in
`frontend/boombox/src/assets/main.css`).

After changing the website's code, rebuild it with `docker compose up -d --build dashboard`.
For live reloading while you work on it, run `npm run dev` in `frontend/boombox/` instead
(it opens at http://localhost:5173 and sends API calls to http://localhost:8080).
