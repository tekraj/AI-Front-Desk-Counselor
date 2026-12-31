---
name: add-speech-provider
description: Add an STT or TTS provider (local model or external API) to apps/speech behind the provider registry, including config, language routing, tests and docs. Use for new voices, languages (e.g. Nepali) or speech vendors.
---
# Add a speech provider

1. Implement `STTProvider` or `TTSProvider` (`app/providers/base.py`):
   - set the `name` and `local` attributes;
   - `info()` returns a `ProviderInfo` (`available` must be False when keys
     or models are missing, never raise);
   - implement `transcribe()` or `synthesize()`, and optionally `warmup()`.

   Run blocking model code in a thread (`asyncio.to_thread`), as the local
   providers do. CPU concurrency is already capped by the semaphore in
   `app/main.py` (`MAX_CONCURRENCY`).
2. Local models download lazily into `settings.models_dir` using the
   helpers in `app/downloads.py`. Never download at import time.
3. Add settings in `app/config.py`, then mirror them in
   `apps/speech/.env.example`, the root `.env.example` and both compose files.
   External providers stay disabled unless a key is set.
4. Register an instance in `Registry` (`app/providers/registry.py`). Declare
   accurate `languages`, because TTS language routing depends on them.
5. Test with a fake or mocked client in `apps/speech/tests/`. CI must not
   need network or model downloads.
6. Update the provider table in `apps/speech/README.md` and the speech
   section of the root README. The console's Speech page lists providers
   automatically from `/v1/providers`.
