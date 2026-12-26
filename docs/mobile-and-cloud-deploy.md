# Free Cloud Backend & Play Store Android Build Guide

This guide deploys the **Shorts Pipeline** backend on **100% free cloud resources** and builds a Play Store-ready **Android `.apk` / `.aab`** using **Expo EAS Build (Free Tier)**.

---

## 1. Deploy the Backend API (Oracle Cloud Always Free ARM VM — `₹0`)

Remotion + Chromium + FFmpeg require ~2 GB RAM, which fits comfortably inside **Oracle Cloud Always Free** (up to 4 ARM OCPUs / 24 GB RAM):

1. Provision an Ubuntu 22.04/24.04 VM (or use `infra/oracle-vm/` Terraform), install Docker, and clone your repo.
2. Create `.env` on the VM with your free-tier keys (`SARVAM_API_KEY`, `GROQ_API_KEY`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `TAVILY_API_KEY`, `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, and a strong `JWT_SECRET`).
3. Build & run the backend container:
   ```bash
   docker build -f backend/Dockerfile -t shorts-pipeline-api .
   docker run -d --name shorts-api -p 8000:8000 --env-file .env -v $(pwd)/data:/app/data -v $(pwd)/channels:/app/channels shorts-pipeline-api
   ```
4. Put **Cloudflare** (free SSL + custom domain, e.g. `https://api.yourdomain.com`) or a free **Cloudflare Tunnel (`cloudflared`)** in front of port `8000`.
5. Add `https://api.yourdomain.com/api/youtube/callback` as an **Authorized redirect URI** on your Google Cloud OAuth Client (`482562190661`), and use `https://api.yourdomain.com/privacy` as your **Privacy Policy URL**.

---

## 2. Build Android `.apk` (Testing) & `.aab` (Google Play Store) via EAS Free Tier

1. Install dependencies & log in to Expo (free account at https://expo.dev):
   ```powershell
   cd mobile
   npm install
   npx eas-cli login
   npx eas-cli build:configure
   ```
2. Set your live backend URL in `mobile/.env`:
   ```text
   EXPO_PUBLIC_API_URL=https://api.yourdomain.com
   ```
3. **Build an `.apk` for direct Android phone testing:**
   ```powershell
   npx eas-cli build -p android --profile preview
   ```
4. **Build a signed `.aab` for Google Play Store:**
   ```powershell
   npx eas-cli build -p android --profile production
   ```
   Upload the generated `.aab` in **Google Play Console** (`com.sdettanden.shortspipeline`).

---

## 3. Google Play Store & OAuth Checklist for Live Users
- **Privacy Policy URL:** Hosted automatically at `<YOUR_API_URL>/privacy`
- **Account & Data Deletion:** Built into the app (**Settings → Delete Account & All Data**, calling `DELETE /api/auth/me`)
- **Google OAuth App Verification:** Required before opening YouTube channel connection (`youtube.force-ssl`) to arbitrary external users
