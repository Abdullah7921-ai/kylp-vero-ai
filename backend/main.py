import os, uuid, shutil, subprocess, tempfile, json
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from dotenv import load_dotenv
from openai import OpenAI
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build

load_dotenv()
APP_SECRET = os.getenv("APP_SECRET", "change-this-before-deploying")
CHANNEL_ID = os.getenv("YOUTUBE_CHANNEL_ID", "")
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:8000/auth/youtube/callback")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "./uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="KYLP VERO AI API", version="0.2.0")
app.add_middleware(SessionMiddleware, secret_key=APP_SECRET, same_site="lax", https_only=False)
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("FRONTEND_ORIGINS", "http://localhost:5500,http://127.0.0.1:5500").split(","), allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

SCOPES = ["https://www.googleapis.com/auth/youtube.readonly"]

@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "openai_configured": bool(OPENAI_API_KEY),
        "youtube_oauth_configured": bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET and CHANNEL_ID),
        "ffmpeg_available": shutil.which("ffmpeg") is not None
    }

def make_flow(state: Optional[str] = None):
    if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET:
        raise HTTPException(503, "YouTube OAuth credentials abhi configure nahi hain.")
    client_config = {
        "web": {
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [GOOGLE_REDIRECT_URI]
        }
    }
    return Flow.from_client_config(client_config, scopes=SCOPES, state=state, redirect_uri=GOOGLE_REDIRECT_URI)

@app.get("/auth/youtube/login")
def youtube_login(request: Request):
    flow = make_flow()
    authorization_url, state = flow.authorization_url(
        access_type="offline", include_granted_scopes="true", prompt="consent"
    )
    request.session["oauth_state"] = state
    return RedirectResponse(authorization_url)

@app.get("/auth/youtube/callback")
def youtube_callback(request: Request, state: str, code: str):
    saved_state = request.session.get("oauth_state")
    if not saved_state or state != saved_state:
        raise HTTPException(400, "OAuth state invalid. Dobara sign in karein.")
    flow = make_flow(state=saved_state)
    flow.fetch_token(code=code)
    credentials = flow.credentials
    youtube = build("youtube", "v3", credentials=credentials, cache_discovery=False)
    request.session["youtube_credentials"] = {
        "token": credentials.token,
        "refresh_token": credentials.refresh_token,
        "token_uri": credentials.token_uri,
        "client_id": credentials.client_id,
        "client_secret": credentials.client_secret,
        "scopes": credentials.scopes
    }
    if not CHANNEL_ID:
        request.session["subscription_status"] = "not_configured"
        return RedirectResponse("/?subscription=not_configured")
    try:
        result = youtube.subscriptions().list(
            part="snippet", mine=True, forChannelId=CHANNEL_ID, maxResults=1
        ).execute()
        subscribed = bool(result.get("items"))
        request.session["subscription_status"] = "subscribed" if subscribed else "not_subscribed"
        return RedirectResponse("/?subscription=" + request.session["subscription_status"])
    except Exception as exc:
        raise HTTPException(502, f"YouTube subscription check failed: {str(exc)}")

@app.get("/api/me")
def me(request: Request):
    return {
        "subscription_status": request.session.get("subscription_status", "not_checked"),
        "is_owner": False
    }

def require_ffmpeg():
    if not shutil.which("ffmpeg"):
        raise HTTPException(503, "Server par FFmpeg install nahi hai.")

def parse_ratio(ratio: str):
    if ratio == "9:16": return "1080:1920"
    if ratio == "1:1": return "1080:1080"
    if ratio == "16:9": return "1920:1080"
    raise HTTPException(400, "Invalid aspect ratio")

@app.post("/api/clip")
async def create_clip(
    video: UploadFile = File(...),
    start: float = Form(...),
    end: float = Form(...),
    aspect_ratio: str = Form("9:16")
):
    require_ffmpeg()
    if end <= start or end - start > 180:
        raise HTTPException(400, "Clip duration 0 se zyada aur 180 seconds tak honi chahiye.")
    suffix = Path(video.filename or "upload.mp4").suffix or ".mp4"
    job = uuid.uuid4().hex
    source = UPLOAD_DIR / f"{job}{suffix}"
    output = UPLOAD_DIR / f"{job}_clip.mp4"
    try:
        with source.open("wb") as f:
            shutil.copyfileobj(video.file, f)
        size = parse_ratio(aspect_ratio)
        vf = f"scale={size}:force_original_aspect_ratio=increase,crop={size}"
        cmd = ["ffmpeg", "-y", "-ss", str(start), "-i", str(source), "-t", str(end-start),
               "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
               "-c:a", "aac", "-movflags", "+faststart", str(output)]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
        if proc.returncode != 0 or not output.exists():
            raise HTTPException(500, "Video render nahi hua: " + proc.stderr[-1200:])
        return FileResponse(output, media_type="video/mp4", filename="kylp-vero-clip.mp4")
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Video render timeout ho gaya.")
    finally:
        try: source.unlink(missing_ok=True)
        except Exception: pass

@app.post("/api/highlights")
async def find_highlights(video: UploadFile = File(...), clip_count: int = Form(5), max_seconds: int = Form(45)):
    if not OPENAI_API_KEY:
        raise HTTPException(503, "OPENAI_API_KEY configure karna zaroori hai.")
    if clip_count < 1 or clip_count > 10 or max_seconds < 10 or max_seconds > 90:
        raise HTTPException(400, "Clip count 1-10 aur duration 10-90 seconds honi chahiye.")
    suffix = Path(video.filename or "upload.mp4").suffix or ".mp4"
    source = UPLOAD_DIR / f"{uuid.uuid4().hex}{suffix}"
    try:
        with source.open("wb") as f:
            shutil.copyfileobj(video.file, f)
        client = OpenAI(api_key=OPENAI_API_KEY)
        with source.open("rb") as audio_file:
            transcript = client.audio.transcriptions.create(
                model="whisper-1", file=audio_file, response_format="verbose_json",
                timestamp_granularities=["segment"]
            )
        segments = getattr(transcript, "segments", None) or []
        transcript_data = [
            {"start": s.start, "end": s.end, "text": s.text}
            for s in segments
        ]
        if not transcript_data:
            raise HTTPException(422, "Speech transcript nahi mila. Audio wali video try karein.")
        prompt = (
            "Select the strongest short-form video moments from this timestamped transcript. "
            "Return ONLY valid JSON: {\"clips\":[{\"start\":number,\"end\":number,"
            "\"hook\":\"short hook\",\"reason\":\"why engaging\"}]}. "
            f"Return at most {clip_count} clips, each no longer than {max_seconds} seconds. "
            "Keep timestamps inside transcript duration, avoid overlap where possible, "
            "prefer clear context, surprising/funny/useful moments, and do not invent dialogue. "
            f"Transcript: {json.dumps(transcript_data, ensure_ascii=False)}"
        )
        completion = client.chat.completions.create(
            model=os.getenv("OPENAI_TEXT_MODEL", "gpt-4o-mini"),
            messages=[{"role":"user","content":prompt}],
            response_format={"type":"json_object"}
        )
        result = json.loads(completion.choices[0].message.content)
        return {"clips": result.get("clips", []), "transcript_segments": len(transcript_data)}
    finally:
        source.unlink(missing_ok=True)

@app.get("/api/config")
def public_config():
    return {"channel_url": "https://youtube.com/@klypverogaming",
            "subscription_gate_enabled": bool(CHANNEL_ID and GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)}
