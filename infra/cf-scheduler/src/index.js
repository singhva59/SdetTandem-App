const CRON_WORKFLOW_MAP = {
  "30 10 * * *": "daily-trendinshortsdaily.yml",
  "50 10 * * *": "daily-trendinshortsloop.yml",
};

export default {
  async fetch() {
    return new Response("Not Found", { status: 404 });
  },

  async scheduled(event, env) {
    const workflowFile = CRON_WORKFLOW_MAP[event.cron];
    if (!workflowFile) {
      console.log(`Ignoring unrecognized cron: ${event.cron}`);
      return;
    }
    if (!env.GH_WORKFLOW_TOKEN) {
      throw new Error("Missing GH_WORKFLOW_TOKEN secret");
    }
    const url = `https://api.github.com/repos/${env.GITHUB_OWNER}/${env.GITHUB_REPO}/actions/workflows/${workflowFile}/dispatches`;
    const resp = await fetch(url, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GH_WORKFLOW_TOKEN}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "shorts-pipeline-cf-scheduler",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        ref: "main",
        inputs: { publish_mode: "scheduled" },
      }),
    });
    if (!resp.ok) {
      const text = await resp.text();
      throw new Error(`GitHub dispatch failed (${resp.status}) for ${workflowFile}: ${text.slice(0, 300)}`);
    }
    console.log(`Dispatched ${workflowFile} for cron ${event.cron}`);
  },
};
