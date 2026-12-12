#!/usr/bin/env bash
set -euo pipefail

# Sync local project to a remote host via rsync.
# Usage: REMOTE_TARGET="user@host:/path/to/sum-of-all-things/" ./scripts/sync_to_vm.sh
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
REMOTE="${REMOTE_TARGET:-}"

if [[ -z "$REMOTE" ]]; then
  echo "Usage: REMOTE_TARGET=\"user@host:/path/to/sum-of-all-things/\" $0" >&2
  exit 1
fi

RED='\033[0;31m'; YELLOW='\033[1;33m'; GRAY='\033[0;90m'; NC='\033[0m'
run() {
  printf >&2 "${GRAY}$(pwd) >${NC} ${YELLOW}"
  printf >&2 "%q " "$@"
  printf >&2 "${NC}\n"
  if ! "$@"; then
    local code=$?
    echo -e >&2 "${RED}[ERROR] Command failed (exit ${code}): $*${NC}"
    return $code
  fi
}

run rsync -avz --delete \
  --exclude '.venv/' \
  --exclude '__pycache__/' \
  --exclude '*.pyc' \
  --exclude '.git/' \
  --exclude 'output/renders/' \
  --exclude 'output/scene.glb' \
  "$PROJECT_DIR/" "$REMOTE"
