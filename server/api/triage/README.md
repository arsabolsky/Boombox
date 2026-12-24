# Triage

The decision model: is anything in the client's results bad?

- `scope.py`: removes rows that are our own normal traffic before anything else sees
  them: the Boombox client and osquery (by name or by the program's file name), the
  client's connections to the server, closed connections (`pid -1`), and Tailscale.
- `decision.py`: asks TypeSafe Jev about every remaining row: benign, suspicious or
  malicious, with a confidence. Each row gets context fields first (`_parent`,
  `_connections`, `_process`) so Jev can see who started a process and where it connects.
  Anything not benign with at least 50% confidence becomes a finding. Rows go to Jev 25 per
  request, and each row is its own question with the full instructions, so triage costs
  about $0.0000123 per row on every poll (see `server/api/README.md`, **AI cost**).
- With `TRIAGE_PROVIDER=copilot`, `decision.py` asks GitHub Copilot instead of Jev: one
  request per 25 rows, answering a label and confidence for each row. It uses Copilot AI
  credits on every poll, so it's for demos (see `server/api/README.md`, **Running on GitHub
  Copilot instead of OpenAI**).
