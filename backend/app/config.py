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
    # Voice to voice (backup mode): Gemini Live hears the patient and speaks, while the call engine still decides
    # every line (app/services/live_voice.py). OFF by default: the browser phone uses speech-to-text, the LLM and
    # text-to-speech. Set GEMINI_LIVE_API_KEY and it switches to voice to voice; remove it and it switches back.
    # A key of its own, so a GEMINI_API_KEY kept for the default pipeline never turns this on by accident.
    # gemini-4-live-translate is NOT usable here: it only translates speech and takes no prompt or tools.
    gemini_live_api_key: str | None = None
    gemini_live_model: str = "gemini-4-live"
    gemini_live_voice: str = "Aoede"          # warm female voice: Anvaya says "bata rahi hoon"
    live_start_sensitivity: str = "high"      # high: a soft, weak voice still counts as speech
    live_end_silence_ms: int = 1100           # pause that ends her turn; elders pause mid-sentence
    live_silence_s: float = 9.0               # nothing said for this long after Anvaya spoke = "silence"
    live_wait_s: float = 40.0                 # after "ruko ek minute": how long to wait before checking in
    openai_api_key: str | None = None
    openai_model: str = "gpt-5.4-nano"             # cheapest that classified our Hindi answers correctly
    openai_escalation_model: str = "gpt-5.4-mini"  # asked when nano is unsure (fast; Gemini is often overloaded)
    nlu_budget_s: float = 6.0                      # stop escalating after this; the patient is waiting
    nlu_timeout_s: float = 4.0                     # per model call; a slow spike moves on to the next model
    openai_stt_model: str = "gpt-4o-transcribe"    # cheapest that got misheard Hindi right (with question context)
    openai_tts_model: str = "gpt-4o-mini-tts"
    openai_tts_voice: str = "marin"
    # Which providers to use, tried in order (comma-separated). Switch providers by editing .env only.
    # Names: sarvam, openai, gemini (and ollama for LLM). A provider without its API key is skipped.
    # Defaults = best per task from real Hindi calls. STT: Sarvam returns nothing on silence/noise and keeps Roman
    # script; OpenAI transcription invents answers from any prompt context ("Haan, le li" on silence), so it is
    # only a fallback; Gemini is last (it made up a whole answer from silence). Voice: Sarvam, Gemini, then OpenAI. Understanding: OpenAI nano, Gemini as fallback.
    stt_providers: str = "sarvam,openai,gemini"
    tts_providers: str = "sarvam,gemini,openai"
    llm_providers: str = "openai,gemini"
    # Local LLM through Ollama (no internet, no bill). Used only when "ollama" is in LLM_PROVIDERS and the server
    # answers. On the API container use http://host.docker.internal:11434.
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    ollama_timeout_s: float = 8.0
    openai_stt_timeout: float = 6.0  # slower than this -> fall back to Sarvam instead of making the patient wait
    audio_dir: str = "./data/audio"
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    cors_origin_regex: str = r"http://(localhost|127\.0\.0\.1)(:\d+)?|https://[a-z0-9-]+\.vercel\.app"
    turn_log: bool = False  # TURN_LOG=1: one timing line per turn (stt / understanding / voice ms)

    # Real phone calls (Twilio). Without these the app uses the browser phone only.
    twilio_account_sid: str | None = None       # AC...
    twilio_api_key_sid: str | None = None       # SK...
    twilio_api_key_secret: str | None = None
    twilio_auth_token: str | None = None        # optional: only to check webhook signatures
    twilio_from_number: str | None = None       # E.164, e.g. +1415...
    twilio_whatsapp_from: str | None = None     # sandbox, e.g. whatsapp:+14155238886
    twilio_fake: bool = False                   # TWILIO_FAKE=1: log calls/messages instead of sending (tests, E2E)
    public_api_url: str | None = None           # https base Twilio can reach (webhooks + wss stream)
    phone_barge_in: bool = True
    demo_patient_phone: str | None = None       # real numbers come from env, never from git
    demo_caregiver_phone: str | None = None

    # Phone listener (same meaning as frontend/lib/audio.ts), milliseconds / scores
    listen_start_ms: float = 150
    listen_end_ms: float = 1000  # trailing quiet that ends a turn; a patient who carries on is caught by amend
    listen_silence_ms: float = 8000
    listen_resume_ms: float = 300
    listen_max_utter_ms: float = 60000
    listen_barge_ms: float = 400
    listen_speech_verify: float = 0.35
    listen_speech_off: float = 0.35
    listen_barge_peak: float = 0.6
    listen_noise_giveup_ms: float = 1200
    listen_preroll_ms: float = 800
    listen_ack_min_ms: float = 600

    def twilio_ready(self) -> bool:
        return self.twilio_fake or bool(self.twilio_account_sid and self.twilio_api_key_sid
                                        and self.twilio_api_key_secret and self.twilio_from_number)

    def whatsapp_ready(self) -> bool:
        return self.twilio_fake or bool(self.twilio_ready() and self.twilio_whatsapp_from)


settings = Settings()
