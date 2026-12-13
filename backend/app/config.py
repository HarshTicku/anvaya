from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    database_url: str = "sqlite:///./anvaya.db"
    sarvam_api_key: str | None = None
    sarvam_stt_model: str = "saaras:v3"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_tts_voice: str = "priya"      # female voices: Anvaya says "bata rahi hoon"
    sarvam_tts_voice_ta: str = "kavitha"  # Tamil
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.1-flash-lite"
    gemini_fallback_models: list[str] = ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite"]  # cheapest tier only
    gemini_tts_model: str = "gemini-3.1-flash-tts-preview"  # empty = skip Gemini for the voice
    gemini_tts_voice: str = "Aoede"
    openai_api_key: str | None = None
    openai_model: str = "gpt-5.4-nano"             # cheapest that classified our Hindi answers correctly
    openai_escalation_model: str = "gpt-5.4-mini"  # asked when nano is unsure (fast; Gemini is often overloaded)
    nlu_budget_s: float = 6.0                      # stop escalating after this; the patient is waiting
    nlu_timeout_s: float = 4.0                     # per model call; a slow spike moves on to the next model
    openai_stt_model: str = "gpt-4o-transcribe"    # cheapest that got misheard Hindi right (with question context)
    openai_tts_model: str = "gpt-4o-mini-tts"
    openai_tts_voice: str = "marin"
    # Which providers to use, tried in order (comma-separated). Switch providers by editing .env only.
    # Names: sarvam, openai, gemini. A provider without its API key is skipped.
    # Defaults = best per task from real Hindi calls. STT: Sarvam returns nothing on silence/noise and keeps Roman
    # script; OpenAI transcription invents answers from any prompt context ("Haan, le li" on silence), so it is
    # only a fallback; Gemini is last (it made up a whole answer from silence). Voice: Sarvam, Gemini, then OpenAI. Understanding: OpenAI nano, Gemini as fallback.
    stt_providers: str = "sarvam,openai,gemini"
    tts_providers: str = "sarvam,gemini,openai"
    llm_providers: str = "openai,gemini"
    openai_stt_timeout: float = 6.0  # slower than this -> fall back to Sarvam instead of making the patient wait
    wellbeing_every_call: bool = False  # demo switch: ask sleep and appetite on evening calls too
    audio_dir: str = "./data/audio"
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    cors_origin_regex: str = r"http://(localhost|127\.0\.0\.1)(:\d+)?|https://[a-z0-9-]+\.vercel\.app"


settings = Settings()
