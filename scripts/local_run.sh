#!/usr/bin/env bash
# Run the worker on a local NVIDIA GPU box (or a Runpod GPU Pod) exactly as Serverless would.
#   ./scripts/local_run.sh                      # MTP Q6_K (needs ~32 GB+ VRAM at 32k ctx)
#   MODEL_FILE=...-MTP-Q4_K_M.gguf ./scripts/local_run.sh
# Then: curl -i localhost:8081/ping   and   python scripts/smoke_test.py --base-url http://localhost:8080
set -euo pipefail
IMAGE="${IMAGE:-qwen38-735-882-mtp-runpod:dev}"
docker build -t "$IMAGE" "$(dirname "$0")/.."
mkdir -p "${MODELS:-$HOME/models}"
docker run --rm --gpus all \
  -p 8080:80 -p 8081:8081 \
  -v "${MODELS:-$HOME/models}:/runpod-volume/models" \
  -e MODEL_FILE="${MODEL_FILE:-Qwen3.8-27B-TurboFCFusion-735-882-Here-Uncen-NEO-CODER-MAX-MTP-Q6_K.gguf}" \
  -e CTX_SIZE="${CTX_SIZE:-32768}" -e SPEC_TYPE="${SPEC_TYPE:-draft-mtp}" \
  "$IMAGE"
