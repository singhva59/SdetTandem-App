# Guaranteed Scheduler (Cloudflare Workers Free Cron Trigger)

GitHub Actions' built-in `on: schedule` is best-effort and can drop slots under queue congestion.  
This free Cloudflare Worker triggers GitHub's `workflow_dispatch` API at exact IST times:

- **`30 10 * * *` (`16:00 IST`)** -> `daily-trendinshortsdaily.yml` (`publish_mode: scheduled`)
- **`50 10 * * *` (`16:20 IST`)** -> `daily-trendinshortsloop.yml` (`publish_mode: scheduled`)

## Deploy Once (`₹0` / Cloudflare Free Plan)

1. Create a GitHub fine-grained Personal Access Token scoped **only** to `vv2002may/shorts-pipeline` with **Actions: Read and write** permission.
2. Deploy from this folder:
   ```bash
   cd infra/cf-scheduler
   npx wrangler login
   npx wrangler secret put GH_WORKFLOW_TOKEN
   npx wrangler deploy
   ```
3. *(Optional)* Remove `on.schedule` from the GitHub workflows afterward if you only want Cloudflare triggering them — or keep both (duplicate runs on the same day are safely skipped by `find_today_uploaded_project`).
