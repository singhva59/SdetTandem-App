# Oracle Cloud Always-Free VM (`shorts-pipeline`)

Provisions an **Always-Free** Ampere ARM64 VM in **`ap-mumbai-1` (Mumbai)** sized strictly within Oracle's current free-tier limits so there are zero charges even after your Free Trial ends:

- **Shape:** `VM.Standard.A1.Flex` (`aarch64` / ARM64)
- **Compute & RAM:** `2 OCPUs`, `12 GB RAM` (max single-VM Always-Free allocation)
- **Boot Volume:** `100 GB` Balanced (`100 GB` left unused inside the `200 GB` Always-Free pool if you ever add `E2.1.Micro` sidecars)
- **OS:** Canonical Ubuntu 24.04 (`aarch64`)
- **Cloud-init setup:** `Asia/Kolkata` timezone, `4 GB` swapfile, Python 3.12 venv tools, Node.js 20, FFmpeg, Noto Devanagari/Latin fonts, Remotion headless Chromium runtime libs, and a disabled `shorts-daily.timer` (`19:57 IST` daily -> publishes `public` directly around `20:00 IST` with comment posted in Stage 7).

---

## Option A — Run in OCI Cloud Shell (Fastest, Zero Local Setup)

1. In Oracle Cloud Console, click **Cloud Shell (`>_`)** top-right.
2. Generate an SSH key in Cloud Shell if you don't have one yet:
   ```bash
   ssh-keygen -t ed25519 -f ~/.ssh/oci_shorts -N ""
   cat ~/.ssh/oci_shorts.pub
   ```
3. Grab your Tenancy OCID (Profile -> Tenancy -> **OCID**) and create `terraform.tfvars`:
   ```bash
   cp terraform.tfvars.example terraform.tfvars
   # Edit tenancy_ocid, region = "ap-mumbai-1", auth_mode = "InstancePrincipal", ssh_public_key
   ```
4. Initialize and apply (use `./apply-with-retry.sh` if Mumbai hits `Out of host capacity`):
   ```bash
   terraform init
   chmod +x apply-with-retry.sh && ./apply-with-retry.sh
   ```

## Option B — Run Locally from macOS

1. Install Terraform (`brew install hashicorp/tap/terraform`) or OpenTofu (`brew install opentofu`).
2. In OCI Console (**My profile -> Tokens and keys -> Add API key**), generate an API key pair, save the private key + config to `~/.oci/config` (`[DEFAULT]`), and set `auth_mode = "APIKey"` in `terraform.tfvars`.
3. Run `terraform init && ./apply-with-retry.sh`.

---

## Post-Provisioning App Setup (Run Once on the VM)

Wait ~2 minutes after `terraform apply` for `cloud-init` to finish (`cloud-init status --wait`), then SSH in:

```bash
ssh -i ~/.ssh/oci_shorts ubuntu@<PUBLIC_IP>
cloud-init status --wait
```

1. **Clone the private repo & install Python + Remotion:**
   *(Use a GitHub Deploy Key or Personal Access Token with read-only repo access on the VM.)*
   ```bash
   git clone https://github.com/vv2002may/shorts-pipeline.git /opt/shorts-pipeline/repo
   cd /opt/shorts-pipeline/repo
   python3 -m venv .venv
   .venv/bin/pip install --upgrade pip
   .venv/bin/pip install ".[full,dev]"
   (cd remotion && npm ci && npx remotion browser ensure)
   ```
2. **Copy `.env` and OAuth credentials from your Mac (`chmod 600`):**
   ```bash
   # Run from your Mac inside /Users/home/Documents/vimal-workspace/shorts-pipeline
   scp -i ~/.ssh/oci_shorts .env ubuntu@<PUBLIC_IP>:/opt/shorts-pipeline/repo/.env
   scp -i ~/.ssh/oci_shorts -r secrets ubuntu@<PUBLIC_IP>:/opt/shorts-pipeline/repo/
   scp -i ~/.ssh/oci_shorts channels/trendinshortsdaily/secrets/youtube_oauth.json \
     ubuntu@<PUBLIC_IP>:/opt/shorts-pipeline/repo/channels/trendinshortsdaily/secrets/youtube_oauth.json
   ```
3. **Run zero-API smoke test on the VM (`0` Cloudflare/Sarvam/Gemini/YouTube quota):**
   ```bash
   cd /opt/shorts-pipeline/repo
   PYTHONPATH=. .venv/bin/pytest -q
   PYTHONPATH=. .venv/bin/python -m src.pipeline.run_daily --channel trendinshortsdaily --privacy dry_run --mock-ai
   ```
4. **Enable the `19:57 IST` daily timer once smoke test passes:**
   ```bash
   sudo systemctl enable --now shorts-daily.timer
   systemctl list-timers shorts-daily.timer
   ```
