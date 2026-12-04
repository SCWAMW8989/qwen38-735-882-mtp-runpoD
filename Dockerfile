# Runpod load-balanced Serverless worker: llama.cpp server + MTP speculative decoding.
# Base: official llama.cpp CUDA server image (Ubuntu 24.04, CUDA 12.8.1, binary at /app/llama-server).
# Pin LLAMA_CPP_TAG to a dated build tag once one is validated (see docs/ROADMAP.md, Phase 1).
ARG LLAMA_CPP_TAG=server-cuda
FROM ghcr.io/ggml-org/llama.cpp:${LLAMA_CPP_TAG}

# The server image ships no Python; Ubuntu 24.04 blocks system pip, so use a venv.
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-venv \
 && rm -rf /var/lib/apt/lists/* \
 && python3 -m venv /opt/venv \
 && /opt/venv/bin/pip install --no-cache-dir "huggingface_hub[hf_xet]>=0.34"
ENV PATH="/opt/venv/bin:${PATH}" \
    HF_HUB_ENABLE_HF_TRANSFER=0 \
    PYTHONUNBUFFERED=1

COPY worker/ /app/worker/
RUN chmod +x /app/worker/start.sh

# The base image's HEALTHCHECK targets :8080; Runpod uses its own LB health check instead.
HEALTHCHECK NONE

# llama-server (API) on PORT, health sidecar on PORT_HEALTH. Both must also be set as
# endpoint env vars and listed in the endpoint's exposed ports.
ENV PORT=80 PORT_HEALTH=8081 HEALTH_CHECK_PATH=/ping MODEL_DIR=/runpod-volume/models
EXPOSE 80 8081

ENTRYPOINT ["/app/worker/start.sh"]
