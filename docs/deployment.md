# Deployment guide (AWS EC2 + Docker Compose)

This guide redeploys the extended AgriVibe from scratch on one EC2 server: frontend, backend, FieldSat (live data)
and the market server. Only the frontend is public.

## What you need

- An AWS account, with a **budget alert** set (Billing > Budgets, for example USD 10 a month).
- The API keys: `OPENAI_API_KEY` (with a spending limit), `PINECONE_API_KEY`, `COPERNICUS_CLIENT_ID`,
  `COPERNICUS_CLIENT_SECRET`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`.
- The Pinecone index already holding the three sample PDFs (see step 6).

## 1. Launch the server

EC2 > Launch instance:

| Setting | Value |
| --- | --- |
| Name | `agrivibe` |
| Image | Ubuntu Server 24.04 LTS (64-bit x86) |
| Instance type | `t3.medium` (2 vCPU, 4 GB RAM) or larger; building four images needs the memory. On an AWS Free plan account, `m7i-flex.large` (2 vCPU, 8 GB RAM, free tier eligible) works; this deployment used it |
| Key pair | Create one, for example `agrivibe`, type RSA, format `.pem`. Keep the file private |
| Storage | 30 GB gp3 |

**Security group (inbound rules), the only two:**

| Type | Port | Source | Why |
| --- | --- | --- | --- |
| SSH | 22 | My IP | Admin access, from your IP only |
| Custom TCP | 7860 | 0.0.0.0/0 | The Gradio frontend, the only public service |

Ports 8000 (backend), 8001 (FieldSat) and 8002 (market) are **not** opened. They are reachable only inside the
Compose network. Optionally attach an **Elastic IP**, so the address stays the same after a stop and start.

## 2. Connect

From Windows PowerShell, in the folder with the key file:

```powershell
ssh -i agrivibe.pem ubuntu@<PUBLIC-IP>
```

## 3. Install Docker

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker ubuntu
exit
```

Connect again (so the group change applies), then check:

```bash
docker --version
docker compose version
```

## 4. Get the code

```bash
git clone https://github.com/PalindaAbayakoon/agrivibes.git
cd agrivibes
```

`compose.override.yaml` (the laptop-only backend port) is git-ignored, so it is not on the server. Check with
`ls compose.override.yaml`: it must say "No such file".

## 5. Secrets in `.env` (on the server only, never committed)

```bash
nano .env
```

```env
OPENAI_API_KEY=...
PINECONE_API_KEY=...
PINECONE_INDEX=agrivibes
COPERNICUS_CLIENT_ID=...
COPERNICUS_CLIENT_SECRET=...
MODERATION=true
FRONTEND_PORT=7860
LANGFUSE_PUBLIC_KEY=...
LANGFUSE_SECRET_KEY=...
LANGFUSE_BASE_URL=https://cloud.langfuse.com
LANGFUSE_ENVIRONMENT=production
```

Save (Ctrl+O, Enter, Ctrl+X), then make it readable by you only:

```bash
chmod 600 .env
```

## 6. Start the stack

```bash
docker compose up -d --build
docker compose ps
docker compose logs backend | grep -E "FieldSat tools|Market tools"
```

All four containers should show `Up (healthy)`, and the log should show
`Market tools: get_price, get_guaranteed_price`. The first build takes several minutes.

**Documents:** the Pinecone index is in the cloud, so if `PINECONE_INDEX` names the index that already holds the
three sample PDFs, nothing needs uploading. For a new, empty index, upload them from a machine that can reach the
backend (for example the laptop, with `compose.override.yaml`) through `POST /documents`.

Open `http://<PUBLIC-IP>:7860` from any browser.

## 7. Production settings (checked)

| Requirement | How it is met |
| --- | --- |
| No auto-reload | The backend image runs `uvicorn` without `--reload`, with 1 worker |
| `LANGFUSE_ENVIRONMENT=production` | Set in `.env`; `compose.yaml` also defaults to `production` |
| Timeout of at least 180 s | The frontend calls the backend with `AGRIVIBE_TIMEOUT=180`. No reverse proxy or load balancer is used |
| Only the frontend public | Security group opens 7860 (and 22 for your IP) only; no other service publishes a port |
| Secrets | Only in `.env` on the server; not in the repository or the images |
| Traces | Langfuse receives one trace per chat turn, tagged `production` |

## 8. Update after a new merge

```bash
cd ~/agrivibes
git pull
docker compose up -d --build
```

## 9. Troubleshooting

| Symptom | Check |
| --- | --- |
| Page does not load | Security group allows 7860; `docker compose ps` shows the frontend healthy |
| Backend keeps restarting | `docker compose logs backend --tail 80`. A missing key or a FieldSat problem stops startup |
| `Market tools: unavailable` | `docker compose ps market`; then `docker compose up -d backend` once the market is healthy |
| Build stops or the server freezes | Not enough memory: use `t3.medium`, `m7i-flex.large` or larger |
| Changed `.env` but nothing changed | Use `docker compose up -d` (it recreates containers), not `restart` |

## 10. Cost control and teardown

- OpenAI: a monthly spending limit on the key's project.
- AWS: the budget alert above.
- Keep the server running until the viva is complete, then tear it down:
  1. `docker compose down` on the server.
  2. EC2 > Instances > Terminate the `agrivibe` instance.
  3. Release the Elastic IP (if one was attached); delete the key pair and the security group.
