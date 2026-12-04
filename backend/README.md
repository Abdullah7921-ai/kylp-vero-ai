# KYLP VERO AI backend

## What works in this backend
- `/api/health`: checks API key/OAuth/FFmpeg configuration.
- `/api/clip`: takes an uploaded video and creates an MP4 clip in 9:16, 1:1 or 16:9 using FFmpeg.
- `/api/highlights`: transcribes speech with OpenAI Whisper and asks an LLM to propose timestamped highlight moments.
- `/auth/youtube/login` + callback: Google OAuth sign-in and checks whether the signed-in user subscribes to the configured channel.

## Local setup
1. Install Python 3.11+ and FFmpeg (the `ffmpeg` command must be available).
2. In this folder run `python -m venv .venv`, activate it, then `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env`, then add your own credentials.
4. Run `uvicorn main:app --reload --port 8000`.
5. Open `http://localhost:8000/docs` to test the API.

## Important setup notes
- `YOUTUBE_CHANNEL_ID` must be the channel's immutable `UC...` ID. A handle such as `@klypverogaming` is not accepted by this check.
- In Google Cloud Console enable YouTube Data API v3, configure the OAuth consent screen, and add the callback URL exactly as a redirect URI.
- The OAuth app may remain in Testing mode and only allow listed test users until you complete Google's verification requirements. YouTube subscription data is private user data; request only the `youtube.readonly` scope.
- A subscription check can fail if the user denies consent, the API is not enabled, credentials are wrong, or Google restricts the OAuth app. Do not claim that a click on Subscribe proves a subscription.
- Set `APP_SECRET` to a strong random value and use HTTPS in production. Do not commit `.env` or expose API secrets in frontend code.
- The current API stores OAuth credentials in a signed session cookie for this prototype. Before public launch, replace this with encrypted server-side session storage, add rate limits, file size limits, malware checks, cleanup jobs, and proper user/owner authentication.
- The highlight endpoint uploads the video to OpenAI for transcription. Tell users clearly and obtain consent before processing.
- This is an integration-ready MVP scaffold, not a hosted production service. You still need credentials, channel ID, hosting, and production hardening.
