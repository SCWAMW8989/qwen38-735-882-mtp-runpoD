# Roadmap

## Phase 0: Scaffold ✅
- [x] Repo layout, Dockerfile on `ghcr.io/ggml-org/llama.cpp:server-cuda`
- [x] Single-file GGUF fetch to the network volume, with a lock (`worker/fetch_model.py`)
- [x] LB health sidecar (204 while initializing, 200 when ready), with unit tests
- [x] `deploy/endpoint.json` for a REST v2 load-balancer endpoint
- [x] Smoke test that reports tok/s and MTP acceptance
- [x] CI: tests, then build and push to GHCR

## Phase 1: First boot (needs a GPU)
- [ ] Build the image in CI. Pin `LLAMA_CPP_TAG` to the dated tag that works.
- [ ] Run `scripts/local_run.sh` on a 48 GB Pod. Confirm that `draft-mtp` loads the heads from the MTP GGUF, and record VRAM use at `CTX_SIZE` 32k/64k.
- [ ] Confirm the chat template accepts `reasoning_effort` through `--chat-template-kwargs`.
- [ ] Pin `MODEL_REVISION` to the HF commit you tested.

## Phase 2: Serverless deploy
- [ ] Create a network volume in an A40 or L40S data center and the endpoint from `deploy/endpoint.json`.
- [ ] Time the cold start: first boot (download) vs warm volume. Decide whether FlashBoot or `workers.min=1` is worth the standing cost.
- [ ] Check that streaming through the LB works and that the 5.5 min request cap behaves as documented.

## Phase 3: Tune
- [ ] A/B test MTP vs regular Q6_K (`SPEC_TYPE=none`): tok/s and acceptance on coding prompts.
- [ ] Try `SPEC_DRAFT_N_MAX` values 1, 2 and 3.
- [ ] Tune `N_PARALLEL`, `CTX_SIZE` and `scaling.requestCount` together under concurrent load.
- [ ] Test whether TBrill quants (`*TBrill*`) are a drop-in fit.

## Phase 4: Hardening
- [ ] Optional `LLAMA_API_KEY` as Runpod secret `{{ RUNPOD_SECRET_llama_api_key }}`
- [ ] Retries and backoff for cold starts in client examples
- [ ] Alerting on worker failure rate
