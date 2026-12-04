# qwen38-735-882-mtp-runpod

Serve [`DavidAU/Qwen3.8-27B-TURBO-Fable-Cold-Fusion-735-882-Heretic-Uncensored-NEO-CODER-MAX-MTP-GGUF`](https://huggingface.co/DavidAU/Qwen3.8-27B-TURBO-Fable-Cold-Fusion-735-882-Heretic-Uncensored-NEO-CODER-MAX-MTP-GGUF)
on **Runpod Serverless** (load-balanced endpoint) with **llama.cpp** and **MTP speculative decoding**,
behind an OpenAI-compatible API.

Status: scaffold. Nothing has been run on a GPU yet. See [docs/ROADMAP.md](docs/ROADMAP.md).

## Architecture

```
client ──HTTPS──> https://<ENDPOINT_ID>.api.runpod.ai/v1/chat/completions
                         │  (Runpod load balancer, scales 0..N on REQUEST_COUNT)
                         ▼
     ┌──────────── worker container (this image) ─────────────┐
     │  :80   llama-server  --spec-type draft-mtp  (OpenAI API)│
     │  :8081 health.py  /ping  204 while loading, 200 ready   │
     │  /runpod-volume/models/<repo>/<rev>/<one>.gguf          │  ← network volume, fetched once
     └─────────────────────────────────────────────────────────┘
```

Three design choices follow from the platform:

| Constraint | Choice |
| --- | --- |
| The HF repo holds about 25 quants (~550 GB). Runpod's cached-model feature caches a whole repo. | `worker/fetch_model.py` downloads **one** GGUF to a network volume under a file lock. Later workers start from the cached file. |
| The LB health check reads `204` as initializing and `200` as ready. `llama-server /health` returns `503` while loading and nothing while downloading, so the LB would mark the worker unhealthy. | A small stdlib sidecar on `PORT_HEALTH` translates the status. llama-server keeps `PORT`, so streaming isn't proxied. |
| The MTP heads ship inside the `*-MTP-*.gguf` files. | `--spec-type draft-mtp` uses them directly, with no separate draft model. `--spec-draft-n-max 2` follows the model card ("predict 2 tokens"). |

## Quant and GPU choice

| Quant (MTP) | File size | Suggested GPU pool | Serverless $/hr* |
| --- | --- | --- | --- |
| `...-MTP-Q6_K.gguf` (default; the model card recommends Q6 for tool calling) | 24.0 GB | `AMPERE_48` (A40) / `ADA_48_PRO` (L40S) | 1.22 / 1.89 |
| `...-MTP-Q4_K_M.gguf` (card's minimum for tool calling) | 18.5 GB | `ADA_32_PRO` (RTX 5090) | 1.89 |
| `...-MTP-Q8_0.gguf` | 30.2 GB | `ADA_48_PRO` / `AMPERE_80` | 1.89 / 2.99 |

\*From Runpod's GPU catalog on 2026-12-04. Prices change, so check the console before you rely on them.

Vision is off by default. To turn it on, set `MMPROJ_FILE=mmproj-BF16.gguf` (+0.9 GB).

## Configuration (endpoint env vars)

| Var | Default | Notes |
| --- | --- | --- |
| `MODEL_FILE` | `...-MTP-Q6_K.gguf` | Any filename in the HF repo. |
| `MODEL_REPO` / `MODEL_REVISION` | DavidAU repo / `main` | Pin `MODEL_REVISION` to a commit for reproducible deploys. |
| `MODEL_DIR` | `/runpod-volume/models` | Where the network volume is mounted on Serverless. |
| `SPEC_TYPE` | `draft-mtp` | Use `none` with non-MTP quants. |
| `SPEC_DRAFT_N_MAX` | `2` | Number of draft tokens per step. |
| `CTX_SIZE` / `N_PARALLEL` | `32768` / `2` | The context is shared across slots. |
| `CACHE_TYPE_K/V` | `q8_0` | KV cache quantization. |
| `REASONING_EFFORT` | `medium` | `xhigh`, `medium` or `low`. Passed to the chat template. |
| `MMPROJ_FILE` | empty | Enables vision. |
| `LLAMA_API_KEY` | empty | Optional second auth layer inside the worker. Runpod already requires your API key at the LB. |
| `INIT_TIMEOUT_S` | `1800` | The sidecar reports unhealthy if the worker isn't ready by then. |
| `EXTRA_ARGS` | empty | Raw extra `llama-server` flags. |

**Request time limit.** Load-balanced endpoints cap one request at **5.5 minutes** of processing. Long `xhigh` reasoning plus a long answer can hit that cap, which is why the default is `medium`. You can also cap a single request with `max_tokens`.

## Quick start

```bash
# 1. Image: pushed to GHCR by .github/workflows/image.yml on every push to main.
#    Make the GHCR package public, or add a registry credential in Runpod.
# 2. Network volume: create ~60 GB in a data center that has your GPU pool
#    (A40 stock showed in CA-MTL-1 and EU-SE-1 on 2026-12-04).
# 3. Endpoint: fill NETWORK_VOLUME_ID in deploy/endpoint.json, then
curl -s -X POST https://api.runpod.io/v2/serverless \
  -H "Authorization: Bearer $RUNPOD_API_KEY" -H "Content-Type: application/json" \
  -d @deploy/endpoint.json
# 4. Test (the first call is a cold start and downloads ~24 GB once):
RUNPOD_API_KEY=... python scripts/smoke_test.py --endpoint-id <ENDPOINT_ID>
```

To run it locally on a GPU box, use `./scripts/local_run.sh`. The unit tests need no GPU: `pytest -q tests`.

## Model notes (from the model card)

- Sampling for coding: temp 0.6, top_p 0.95, top_k 20, rep-pen 1.0. For general thinking, use temp 1.0. Keep temp ≤ 1 and rep-pen at 1 for MTP.
- If MTP draft acceptance is **below 50%**, the regular quant runs faster. `smoke_test.py` prints the acceptance rate.
- License: Apache-2.0. This model has had its refusal behavior removed ("Heretic/uncensored"). Whoever runs the endpoint is responsible for access control and acceptable use.
