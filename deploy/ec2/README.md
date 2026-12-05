# Hosting on one EC2 VM

The whole stack, the same `docker-compose.yml` as local plus `compose.prod.yml`, on one VM:

- Caddy for https
- the app (web, api, Postgres, Redis)
- the grader and its five executors
- LiveKit, so Study Together calls work (Cloud Run can't take their UDP)

Unlike Cloud Run, the data persists, and the bill is a flat hourly rate for the VM: about ₹5,200/month for
r6a.large in Mumbai, running all the time.

| File | What it is |
|---|---|
| `Caddyfile` | `https://APP_DOMAIN`: `/api/*` goes to the api, the rest to web. `https://LIVEKIT_DOMAIN`: LiveKit's signalling. Certificates come from Let's Encrypt, automatically. |
| `compose.prod.yml` | Adds Caddy, publishes no other ports, restarts everything on its own, and builds the page to call `/api` on its own address. |
| `deploy.sh` | From your Mac or the workflow: sets up the host, uploads the working tree, writes the VM's `.env`, builds and starts the stack. |
| `setup-github.sh` | One time: the workflow's SSH key and the GitHub variables and secrets it reads. |
| `.github/workflows/deploy-ec2.yml` | Actions → Deploy to EC2 → Run workflow. |

## One-time setup

1. **Launch the VM** (EC2 → Launch instance, region ap-south-1):
   - **OS:** Ubuntu 24.04 LTS, **x86_64**. The DWSIM, FreeCAD and OpenFOAM executors are amd64 images, so not
     Graviton/arm64.
   - **Type:** `r6a.large` (2 vCPU, 16 GB). If the budget is tight, `t3a.large` (8 GB) works, with one simulation at
     a time.
   - **Disk:** 40 GB gp3. The images and their build cache take about 15 GB.
   - **Key pair:** yours, for SSH.
2. **Security group, inbound rules:**

   | Port | From | What for |
   |---|---|---|
   | 22/tcp | your IP; anywhere if you use the workflow (GitHub's runners have no fixed IP) | SSH |
   | 80/tcp, 443/tcp, 443/udp | anywhere | https, and the certificate check |
   | 7881/tcp, 7882/udp | anywhere | call media |

   SSH only accepts keys on Ubuntu's image, so opening port 22 to everyone is acceptable.
3. **Elastic IP:** allocate one and associate it with the instance. It costs about $3.65/month whether attached or
   not, so release it if you delete the VM.
4. **DNS:** two A records pointing at the Elastic IP: `APP_DOMAIN` (e.g. `app.example.com`) and `LIVEKIT_DOMAIN`
   (default `lk.<APP_DOMAIN>`). Caddy asks for certificates as soon as it starts, so set these up first.
5. **Settings** in the repo-root `.env` (the EC2 section of `.env.example`):
   - `EC2_HOST`, and `EC2_SSH_KEY_FILE` (the path to your `.pem`)
   - `APP_DOMAIN`
   - `LIVEKIT_API_SECRET`: `openssl rand -hex 24`
   - your own `SEED_ADMIN_PASSWORD` and `SEED_STUDENT_PASSWORD`
   - the `LLM_*` settings, as for local
6. **Deploy:** run `deploy/ec2/deploy.sh`. The first run installs Docker and builds every image, which takes 20–40
   minutes; later deploys rebuild only what changed.
7. **Optional, to deploy from GitHub:** run `deploy/ec2/setup-github.sh`. After that, use Actions → Deploy to EC2.
   Run it again after changing `.env`.

## Day to day

```sh
ssh -i <key.pem> ubuntu@<EC2_HOST>
cd ~/learning-buddy/current
C="sudo docker compose --env-file ../../.env -f docker-compose.yml -f deploy/ec2/compose.prod.yml"
$C ps                       # what's running
$C logs -f api              # follow one service's logs
$C restart api
$C --profile tools up -d adminer   # database viewer, then from your Mac:
#   ssh -i <key.pem> -L 8088:localhost:8088 ubuntu@<EC2_HOST>   → http://localhost:8088 (server db, user buddy)
```

- **Rolling back:** `~/learning-buddy/releases/` keeps the 3 newest releases. `cd` into an older one and run
  `$C up -d --build`.
- **Saving money:** stop the instance when nobody needs it (EC2 → Instance state → Stop). While stopped you pay
  only for the disk and the Elastic IP, about ₹600/month. Everything comes back by itself on Start, data included.
- **Back up the data** with an EBS snapshot of the volume. Postgres lives in the `learning-buddy_pgdata` Docker
  volume.
- **Wiping the database:** to reload the seed, stop the stack (`$C down`), remove the volume with
  `sudo docker volume rm learning-buddy_pgdata`, then deploy again.
