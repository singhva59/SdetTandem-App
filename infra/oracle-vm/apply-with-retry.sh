#!/usr/bin/env bash
# Retries `terraform apply` when Mumbai (ap-mumbai-1) hits transient Out of host capacity for VM.Standard.A1.Flex.
set -euo pipefail

SLEEP_SECONDS="${SLEEP_SECONDS:-60}"
attempt=1

while true; do
  echo "[OCI-TF] Attempt #${attempt} at $(date -Iseconds)..."
  set +e
  output=$(terraform apply -auto-approve 2>&1)
  status=$?
  set -e
  echo "$output"
  if [ "$status" -eq 0 ]; then
    echo "[OCI-TF] Success!"
    terraform output
    exit 0
  fi
  if echo "$output" | grep -qiE "Out of host capacity|Out of capacity|TooManyRequests"; then
    echo "[OCI-TF] Capacity busy; retrying in ${SLEEP_SECONDS}s (Ctrl+C to stop)..."
    sleep "$SLEEP_SECONDS"
    attempt=$((attempt + 1))
  else
    echo "[OCI-TF] Non-capacity error encountered; aborting."
    exit "$status"
  fi
done
