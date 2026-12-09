# Build: model-baked image (no network volume)

This image is built from `Dockerfile.baked`. It holds llama.cpp **v1.1.1** (CUDA), and the Q8_0 MTP GGUF is copied into `/model`. Nothing is downloaded when the container starts.

The existing `Dockerfile` (network-volume worker) is unchanged.

## Model file

| | |
| --- | --- |
| Repo | `DavidAU/Qwen3.8-27B-TURBO-Fable-Cold-Fusion-735-882-Heretic-Uncensored-NEO-CODER-MAX-MTP-GGUF` |
| Revision | `c5d70cf08a2b0e4671e17cf2cc0ce3d822eae83a` |
| File | `Qwen3.8-27B-TurboFCFusion-735-882-Here-Uncen-NEO-CODER-MAX-MTP-Q8_0.gguf` |
| Saved as | `qwen3.8-27b-turbo-fable.gguf` |
| Size | 30,239,020,576 bytes |
| SHA256 | `54f27515edb20675f289f99b9c6d40d114fb634db21bae3fd4c901661aba85b9` (Hugging Face LFS oid) |
| GGUF arch | `general.architecture = qwen35`, `qwen35.nextn_predict_layers = 1` |

## Build host requirements

- Docker with BuildKit. BuildKit is the default builder since Docker Engine 23. It's required because only BuildKit reads `Dockerfile.baked.dockerignore`. The legacy builder reads `.dockerignore` instead, which excludes `*.gguf`, so the `COPY` would fail.
- Free disk: the model is ~30 GB, and BuildKit keeps one copy for the build context and one in the image layer. Plan for roughly 100 GB. This is an estimate, not a measurement.
- Outbound access to `github.com`, `huggingface.co` and `ghcr.io`.
- No GPU is needed to build.

## Steps

```bash
# 1. Source
git clone https://github.com/scwamw8989/qwen38-735-882-mtp-runpod.git
cd qwen38-735-882-mtp-runpod
git checkout claude/dazzling-ptolemy-lkneda   # until merged

# 2. Model into the build context (repo root; *.gguf is git-ignored)
curl -L -o qwen3.8-27b-turbo-fable.gguf \
  "https://huggingface.co/DavidAU/Qwen3.8-27B-TURBO-Fable-Cold-Fusion-735-882-Heretic-Uncensored-NEO-CODER-MAX-MTP-GGUF/resolve/c5d70cf08a2b0e4671e17cf2cc0ce3d822eae83a/Qwen3.8-27B-TurboFCFusion-735-882-Here-Uncen-NEO-CODER-MAX-MTP-Q8_0.gguf"
# If the transfer drops, resume with the same command plus: -C -

# 3. Integrity: stop if this prints anything but OK
echo "54f27515edb20675f289f99b9c6d40d114fb634db21bae3fd4c901661aba85b9  qwen3.8-27b-turbo-fable.gguf" | sha256sum -c -

# 4. Build
docker build -f Dockerfile.baked -t ghcr.io/scwamw8989/qwen38-735-882-mtp-runpod:latest .

# 5. Verify
docker image ls ghcr.io/scwamw8989/qwen38-735-882-mtp-runpod:latest        # expect >= ~31-32 GB
docker run --rm --entrypoint ls ghcr.io/scwamw8989/qwen38-735-882-mtp-runpod:latest -l /model
docker run --rm --entrypoint sha256sum ghcr.io/scwamw8989/qwen38-735-882-mtp-runpod:latest \
  /model/qwen3.8-27b-turbo-fable.gguf                                       # expect 54f27515...85b9
docker run --rm --entrypoint /app/build/bin/llama-server \
  ghcr.io/scwamw8989/qwen38-735-882-mtp-runpod:latest --version

# 6. Push (token needs write:packages)
echo "$GHCR_TOKEN" | docker login ghcr.io -u scwamw8989 --password-stdin
docker push ghcr.io/scwamw8989/qwen38-735-882-mtp-runpod:latest
```

## GPU smoke test (on a GPU host with the NVIDIA container toolkit)

```bash
docker run --rm --gpus all -p 8080:8080 ghcr.io/scwamw8989/qwen38-735-882-mtp-runpod:latest
# in another shell, once the model has loaded:
curl -s localhost:8080/health
curl -s localhost:8080/v1/chat/completions -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Say hi"}],"max_tokens":32}'
```

In the server log, check that:

- the CUDA device is listed;
- layers are offloaded (`-ngl` defaults to `auto` in v1.1.1);
- the `draft-mtp` speculative implementation is added.
