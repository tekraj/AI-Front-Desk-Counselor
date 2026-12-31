# FrontDesk speech service

A small FastAPI service that exposes speech-to-text and text-to-speech
behind a **provider registry**. Local CPU models are the default, and
external providers are optional add-ons. Browsers never call it directly:
the API gateway proxies it with auth and RBAC.

| Provider | Kind | Runs | Languages | Enabled when |
|---|---|---|---|---|
| `faster_whisper` | STT | local CPU (CTranslate2, int8) | `base.en`: English. `small`/`medium`: multilingual incl. Nepali, auto-detect | always (default STT) |
| `kokoro` | TTS | local CPU (ONNX, 82M) | English (US/UK voices) | always (default TTS) |
| `deepgram` | STT | cloud | many | `DEEPGRAM_API_KEY` set |
| `deepgram` | TTS | cloud (Aura) | English | `DEEPGRAM_API_KEY` set |
| `groq` | STT | cloud (Whisper large-v3) | many incl. Nepali | `GROQ_API_KEY` set |
| `edge` | TTS | cloud (Microsoft Edge voices, no key) | many incl. Nepali | `EDGE_TTS_ENABLED=true`, used only when requested |

Models download on first use into `MODELS_DIR`, which is a Docker volume in
compose. That is about 150 MB for `base.en` and about 330 MB for Kokoro. Set
`PRELOAD_MODELS=true` to load them at startup.

> The free Edge voices call a Microsoft endpoint. Set `EDGE_TTS_ENABLED=false`
> if no text may leave the server.

## API

All `/v1/*` routes require `X-API-Key` when `API_KEY` is set (mandatory in
the production compose).

| Route | |
|---|---|
| `GET /health/live`, `GET /health/ready` | liveness; readiness (default providers loadable) |
| `GET /v1/providers` | providers, voices, languages, configured state |
| `POST /v1/tts` | JSON `{text, voice?, language?, provider?, speed?}` returns `audio/wav`. Headers `X-Speech-Provider` and `X-Speech-Voice` |
| `POST /v1/stt` | multipart `file` (+ `language`, `provider`) returns `{text, language, duration, provider, segments[]}` |

## Run

```bash
cp .env.example .env
uv sync
uv run uvicorn app.main:app --reload --port 8200    # or `make speech` from the repo root
uv run pytest                                       # fake providers, no models needed
```

## Adding a provider

Subclass `STTProvider` or `TTSProvider` from `app/providers/base.py`. Set
`name` and `local`, implement `info()` (which returns a `ProviderInfo` with
`available`, `languages` and `voices`), then `transcribe()` or
`synthesize()`, plus an optional `warmup()`. Add an instance to `Registry`
in `app/providers/registry.py`.

Selection works like this:

- An explicitly named provider is used if it is available.
- For TTS without a named provider, the default is used when it supports
  the requested language. Otherwise the first available provider that does
  is used.

This is how a local Nepali TTS model can be added later without touching
the gateway or the UI.
