#!/usr/bin/env bash
set -euo pipefail

# Render photorealistic Cycles CPU stills locally using Blender 4.2+.
# Optionally pulls layout.json from and pushes renders back to REMOTE_TARGET.
# Usage:
#   ./scripts/render_local.sh
#   REMOTE_TARGET="user@host:/path/to/sum-of-all-things" SAMPLES=64 RES=960 ./scripts/render_local.sh
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
DEFAULT_BLENDER="$(command -v blender 2>/dev/null || echo "$HOME/.local/opt/blender/blender")"
BLENDER_BIN="${BLENDER_BIN:-$DEFAULT_BLENDER}"
SAMPLES="${SAMPLES:-64}"
RES="${RES:-960}"
REMOTE="${REMOTE_TARGET:-}"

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

if [[ -n "$REMOTE" ]]; then
  REMOTE="${REMOTE%/}"
  run scp "${REMOTE}/output/layout.json" "$PROJECT_DIR/output/layout.json"
fi

run "$BLENDER_BIN" --background --python "$PROJECT_DIR/scripts/02_build_scene.py" -- \
  --layout "$PROJECT_DIR/output/layout.json" \
  --samples "$SAMPLES" \
  --res "$RES"

if [[ -n "$REMOTE" ]]; then
  run rsync -avz "$PROJECT_DIR/output/renders/" "${REMOTE}/output/renders/"
fi
