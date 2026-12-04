#!/usr/bin/env bash
# Entrypoint: health sidecar -> fetch GGUF -> exec llama-server (becomes PID 1's replacement,
# so if llama-server dies the container exits and Runpod replaces the worker).
set -euo pipefail

: "${PORT:=80}"
: "${PORT_HEALTH:=8081}"
: "${CTX_SIZE:=32768}"
: "${N_PARALLEL:=2}"
: "${SPEC_TYPE:=draft-mtp}"         # set to "none" for the non-MTP quants or to A/B test
: "${SPEC_DRAFT_N_MAX:=2}"           # model card: MTP heads predict 2 tokens
: "${CACHE_TYPE_K:=q8_0}"
: "${CACHE_TYPE_V:=q8_0}"
: "${REASONING_EFFORT:=medium}"      # xhigh | medium | low  (see README: 5.5 min request cap)
: "${EXTRA_ARGS:=}"

export PORT PORT_HEALTH

if [[ "$PORT" == "$PORT_HEALTH" ]]; then
  echo "[start] PORT and PORT_HEALTH must differ (llama-server owns PORT)." >&2
  exit 1
fi

python3 /app/worker/health.py &

mapfile -t FILES < <(python3 /app/worker/fetch_model.py)
MODEL_PATH="${FILES[0]}"
MMPROJ_PATH="${FILES[1]:-}"

ARGS=(
  --model "$MODEL_PATH"
  --host 0.0.0.0 --port "$PORT"
  --n-gpu-layers all
  --ctx-size "$CTX_SIZE"
  --parallel "$N_PARALLEL"
  --flash-attn on
  --cache-type-k "$CACHE_TYPE_K" --cache-type-v "$CACHE_TYPE_V"
  --jinja
  --chat-template-kwargs "{\"reasoning_effort\":\"$REASONING_EFFORT\"}"
  --no-webui --no-slots --metrics
  --alias "${MODEL_ALIAS:-qwen38-27b-735-882}"
)

if [[ "$SPEC_TYPE" != "none" ]]; then
  ARGS+=(--spec-type "$SPEC_TYPE" --spec-draft-n-max "$SPEC_DRAFT_N_MAX")
fi
if [[ -n "$MMPROJ_PATH" ]]; then
  ARGS+=(--mmproj "$MMPROJ_PATH")
fi
if [[ -n "${LLAMA_API_KEY:-}" ]]; then
  echo "[start] llama-server API key enabled"   # llama-server reads LLAMA_API_KEY itself
fi

# shellcheck disable=SC2086  # EXTRA_ARGS is intentionally word-split
echo "[start] llama-server ${ARGS[*]} $EXTRA_ARGS"
exec /app/llama-server "${ARGS[@]}" $EXTRA_ARGS
