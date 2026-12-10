from contextlib import asynccontextmanager
import os
import struct
from urllib.parse import urlparse
import wave

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    File,
    Form,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from app import tts_service, uploads
from app.analytics_repository import get_user_analytics_overview
from app.action_extractor import ActionExtractionError, extract_meeting_actions
from app.assistant_service import (
    AssistantError,
    answer_meeting_question,
    clear_conversation_history,
)
from app.audio_duration import wav_duration_minutes
from app.audio_formats import UnsupportedAudioFormat
from app.audio_preprocessing import AudioProcessingError, probe_audio
from app.auth import (
    AuthenticationError,
    AuthorizationError,
    create_access_token,
    get_current_user,
    get_jwt_expire_minutes,
    hash_password,
    validate_jwt_configuration,
    verify_password,
    verify_resource_owner,
)
from app.calendar_repository import (
    confirm_meeting_suggestion,
    create_calendar_event,
    delete_calendar_event,
    extract_and_save_meeting_suggestion,
    get_calendar_event,
    get_meeting_suggestion,
    list_calendar_events,
    list_meeting_suggestions,
    reject_meeting_suggestion,
    update_calendar_event,
)
from app.database import (
    DatabaseError,
    DuplicateRecordError,
    NotFoundError,
    ValidationError,
    get_connection,
)
from app.email_service import EmailDeliveryError
from app.groq_client import redact_secrets
from app.init_db import create_tables
from app.language_config import get_language_name, get_supported_languages
from app.meeting_processor import (
    execute_meeting_job,
    prepare_meeting_job,
    recover_stale_meeting_jobs,
    run_meeting_pipeline,
)
from app.meeting_repository import (
    create_meeting,
    delete_meeting,
    filter_meetings,
    get_action_item_by_id,
    get_meeting_details,
    get_processing_status,
    list_action_items,
    list_follow_ups,
    search_action_items,
    search_meetings,
    update_action_item,
    update_meeting,
)
from app.meeting_summary import MeetingSummaryError
from app.multilingual_service import (
    _build_original_payload,
    _format_translation_response,
    get_or_create_meeting_translation,
    get_saved_meeting_translation,
    get_translation_progress,
    resolve_target_language,
    start_background_meeting_translation,
)
from app.password_reset_service import (
    PasswordResetCooldownError,
    complete_password_reset,
    request_password_reset,
    validate_reset_token,
)
from app.rate_limiter import SlidingWindowRateLimiter
from app.reminder_repository import (
    complete_reminder,
    create_notification,
    create_reminder,
    delete_reminder,
    get_notification_by_id,
    get_reminder_by_id,
    get_unread_notification_count,
    list_notifications,
    list_reminders,
    mark_all_notifications_read,
    set_notification_read_status,
    sync_meeting_reminders,
    update_reminder,
)
from app.reminder_scheduler import ReminderScheduler, process_due_reminders
from app.schemas import (
    AccountPasswordSetRequest,
    ActionItemListResponse,
    ActionItemRecord,
    ActionItemUpdateRequest,
    AnalyticsOverviewResponse,
    AssistantChatRequest,
    AssistantChatResponse,
    AudioUploadResponse,
    AuthLoginRequest,
    AuthRegisterRequest,
    AuthTokenResponse,
    CalendarEventCreateRequest,
    CalendarEventListResponse,
    CalendarEventRecord,
    CalendarEventUpdateRequest,
    DeleteResponse,
    ErrorResponse,
    FollowUpListResponse,
    FollowUpRecord,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    GenericMessageResponse,
    HealthResponse,
    LanguageItem,
    LanguagesResponse,
    MeetingCreateRequest,
    MeetingDetailResponse,
    MeetingListResponse,
    MeetingProcessUploadRequest,
    MeetingRecord,
    MeetingSuggestionListResponse,
    MeetingSuggestionRecord,
    MeetingTranslateRequest,
    MeetingTranslationProgressResponse,
    MeetingTranslationResponse,
    MeetingUpdateRequest,
    NotificationCreateRequest,
    NotificationListResponse,
    NotificationReadAllResponse,
    NotificationRecord,
    PasswordUpdateByCredentialsRequest,
    ProcessingStatusResponse,
    ReminderCreateRequest,
    ReminderListResponse,
    ReminderRecord,
    ReminderSyncResponse,
    ReminderUpdateRequest,
    ResetPasswordRequest,
    ResetPasswordValidateResponse,
    SchedulerRunResponse,
    SuggestionConfirmRequest,
    SuggestionConfirmResponse,
    TTSAudioListResponse,
    TTSAudioRecord,
    TTSGenerateRequest,
    TTSLanguagesResponse,
    UnreadCountResponse,
    UserLanguageUpdateRequest,
    UserListResponse,
    UserPreferredLanguageResponse,
    UserProfileUpdateRequest,
    UserRecord,
    UserTimezoneUpdateRequest,
    WavDurationResponse,
)
from app.transcription import TranscriptionError
from app.translation import TranslationError
from app.uploads import (
    MAX_UPLOAD_BYTES,
    UPLOAD_DIR,
    UploadTooLarge,
    cleanup_stale_uploads,
    get_uploaded_file_record,
    receive_upload_async,
    register_uploaded_file,
    resolve_uploaded_file,
    save_uploaded_stream,
)
from app.user_repository import (
    _validate_email,
    create_user,
    delete_user,
    get_user_auth_record_by_email,
    get_user_preferred_language,
    update_user_password_and_revoke_sessions,
    update_user_preferred_language,
    update_user_profile,
    update_user_timezone,
)
from app.wav_api import BLOCK_BYTES, WAV_TYPES, _check_wav_payload

DEFAULT_CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
]


def _normalize_origin(value: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        return ""
    if cleaned == "*":
        return "*"
    parsed = urlparse(cleaned)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    return cleaned.rstrip("/")


def _get_cors_origins():
    raw = os.getenv("CORS_ORIGINS", "")
    if not raw.strip():
        origins = list(DEFAULT_CORS_ORIGINS)
    else:
        origins = []
        for origin in raw.split(","):
            normalized = _normalize_origin(origin)
            if normalized and normalized not in origins:
                origins.append(normalized)

    frontend_public_url = _normalize_origin(os.getenv("FRONTEND_PUBLIC_URL", ""))
    if "*" not in origins and frontend_public_url and frontend_public_url not in origins:
        origins.append(frontend_public_url)

    return origins


def _get_cors_origin_regex():
    raw = os.getenv("CORS_ORIGIN_REGEX", "").strip()
    return raw or None


def _env_int(name, default):
    raw = os.getenv(name, str(default))
    try:
        val = int(raw)
        return val if val >= 0 else default
    except ValueError:
        return default


def _env_bool(name, default):
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _sanitize_error_message(error):
    return redact_secrets(str(error) or type(error).__name__)


def _iter_upload_chunks(file_obj, chunk_size=BLOCK_BYTES):
    while True:
        chunk = file_obj.read(chunk_size)
        if not chunk:
            break
        yield chunk


def _process_and_persist_meeting(
    audio_path,
    title,
    target_language=None,
    user_id=None,
    meeting_date=None,
    file_hash=None,
    uploaded_file_name=None,
):
    return run_meeting_pipeline(
        audio_file_path=audio_path,
        title=title,
        target_language=target_language,
        user_id=user_id,
        meeting_date=meeting_date,
        file_hash=file_hash,
        uploaded_file_name=uploaded_file_name,
        error_sanitizer=_sanitize_error_message,
    )


def _run_background_meeting_job(meeting_id, audio_path, target_language):
    try:
        execute_meeting_job(
            meeting_id=meeting_id,
            audio_file_path=audio_path,
            target_language=target_language,
            error_sanitizer=_sanitize_error_message,
        )
    except Exception:
        pass


def _ensure_owned_meeting(meeting_id, current_user):
    details = get_meeting_details(meeting_id)
    if details is None:
        raise NotFoundError("Meeting not found.")
    verify_resource_owner(details["meeting"].get("user_id"), current_user, "meeting")
    return details


def _ensure_owned_upload(upload_id, current_user):
    record = get_uploaded_file_record(upload_id)
    if record is not None:
        verify_resource_owner(record.get("user_id"), current_user, "uploaded audio")
    audio_path = resolve_uploaded_file(upload_id, uploads.UPLOAD_DIR)
    if audio_path is None or not audio_path.is_file():
        raise NotFoundError("Uploaded audio file not found.")
    if record is None:
        raise AuthorizationError("Uploaded audio has no valid owner.")
    return audio_path, record


def create_app(
    enable_scheduler: bool = True,
    rate_limit_enabled: bool | None = None,
) -> FastAPI:
    scheduler = ReminderScheduler(poll_interval_seconds=30.0)
    rl_enabled = (
        _env_bool("RATE_LIMIT_ENABLED", True)
        if rate_limit_enabled is None
        else rate_limit_enabled
    )
    general_limiter = SlidingWindowRateLimiter(
        max_requests=_env_int("RATE_LIMIT_REQUESTS", 120),
        window_seconds=_env_int("RATE_LIMIT_WINDOW_SECONDS", 60),
    )
    auth_limiter = SlidingWindowRateLimiter(
        max_requests=_env_int("AUTH_RATE_LIMIT_REQUESTS", 20),
        window_seconds=_env_int("AUTH_RATE_LIMIT_WINDOW_SECONDS", 60),
    )
    reset_limiter = SlidingWindowRateLimiter(
        max_requests=_env_int("RESET_RATE_LIMIT_REQUESTS", 5),
        window_seconds=_env_int("RESET_RATE_LIMIT_WINDOW_SECONDS", 60),
    )
    assistant_limiter = SlidingWindowRateLimiter(
        max_requests=_env_int("ASSISTANT_RATE_LIMIT_REQUESTS", 30),
        window_seconds=_env_int("ASSISTANT_RATE_LIMIT_WINDOW_SECONDS", 60),
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        validate_jwt_configuration()
        create_tables()
        uploads.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        tts_service.TTS_AUDIO_DIR.mkdir(parents=True, exist_ok=True)

        stale_job_seconds = _env_int("STALE_JOB_SECONDS", 300)
        stale_upload_hours = _env_int("STALE_UPLOAD_MAX_AGE_HOURS", 24)
        recover_stale_meeting_jobs(stale_after_seconds=stale_job_seconds)
        tts_service.recover_stale_tts_jobs(stale_after_seconds=stale_job_seconds)
        cleanup_stale_uploads(
            max_age_hours=stale_upload_hours,
            upload_dir=uploads.UPLOAD_DIR,
        )

        if enable_scheduler:
            scheduler.start()
        try:
            yield
        finally:
            if enable_scheduler:
                scheduler.stop()

    api = FastAPI(
        title="Meeting Mate API",
        description=(
            "Authenticated Backend REST API for Meeting Mate: JWT auth, "
            "streaming audio upload, AI transcription/summarization/action extraction/translation, "
            "calendar & reminders, notifications, and multilingual TTS."
        ),
        version="2.0.0",
        lifespan=lifespan,
    )

    api.add_middleware(
        CORSMiddleware,
        allow_origins=_get_cors_origins(),
        allow_origin_regex=_get_cors_origin_regex(),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @api.middleware("http")
    async def rate_limit_middleware(request: Request, call_next):
        if rl_enabled and request.url.path not in {"/health", "/docs", "/redoc", "/openapi.json"}:
            # Use socket peer IP rather than trusting arbitrary X-Forwarded-For headers.
            client_ip = request.client.host if request.client else "unknown"
            path = request.url.path
            is_reset_route = path == "/auth/forgot-password"
            is_assistant_route = path.startswith("/assistant/")
            is_auth_route = path.startswith("/auth/")
            limiter = auth_limiter if is_auth_route else general_limiter
            allowed, retry_after, _remaining = limiter.check(
                f"{client_ip}:{'auth' if is_auth_route else 'api'}"
            )
            if allowed and is_reset_route:
                allowed, retry_after, _remaining = reset_limiter.check(f"{client_ip}:reset")
            if allowed and is_assistant_route:
                allowed, retry_after, _remaining = assistant_limiter.check(f"{client_ip}:assistant")
            if not allowed:
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    headers={"Retry-After": str(retry_after)},
                    content=ErrorResponse(
                        detail="Rate limit exceeded. Please try again later.",
                        error_type="RateLimitExceeded",
                    ).model_dump(),
                )
        return await call_next(request)

    @api.exception_handler(PasswordResetCooldownError)
    async def password_reset_cooldown_error_handler(
        _request: Request,
        exc: PasswordResetCooldownError,
    ):
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(exc.remaining_seconds)},
            content={
                "detail": str(exc),
                "error_type": "CooldownActive",
                "retry_after_seconds": exc.remaining_seconds,
                "cooldown_until": exc.cooldown_until,
            },
        )

    @api.exception_handler(AuthenticationError)
    async def authentication_error_handler(_request: Request, exc: AuthenticationError):
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            headers={"WWW-Authenticate": "Bearer"},
            content=ErrorResponse(
                detail=_sanitize_error_message(exc),
                error_type="AuthenticationError",
            ).model_dump(),
        )

    @api.exception_handler(AuthorizationError)
    @api.exception_handler(PermissionError)
    async def authorization_error_handler(_request: Request, exc: Exception):
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content=ErrorResponse(
                detail=_sanitize_error_message(exc),
                error_type="AuthorizationError",
            ).model_dump(),
        )

    @api.exception_handler(NotFoundError)
    async def not_found_handler(_request: Request, exc: NotFoundError):
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content=ErrorResponse(
                detail=_sanitize_error_message(exc),
                error_type="NotFoundError",
            ).model_dump(),
        )

    @api.exception_handler(DuplicateRecordError)
    async def duplicate_handler(_request: Request, exc: DuplicateRecordError):
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=ErrorResponse(
                detail=_sanitize_error_message(exc),
                error_type="DuplicateRecordError",
            ).model_dump(),
        )

    @api.exception_handler(UploadTooLarge)
    async def upload_too_large_handler(_request: Request, exc: UploadTooLarge):
        return JSONResponse(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            content=ErrorResponse(
                detail=_sanitize_error_message(exc),
                error_type="UploadTooLarge",
            ).model_dump(),
        )

    @api.exception_handler(UnsupportedAudioFormat)
    async def unsupported_format_handler(_request: Request, exc: UnsupportedAudioFormat):
        return JSONResponse(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            content=ErrorResponse(
                detail=_sanitize_error_message(exc),
                error_type="UnsupportedAudioFormat",
            ).model_dump(),
        )

    @api.exception_handler(AudioProcessingError)
    async def audio_processing_error_handler(_request: Request, exc: AudioProcessingError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=ErrorResponse(
                detail=_sanitize_error_message(exc),
                error_type="AudioProcessingError",
            ).model_dump(),
        )

    @api.exception_handler(ValidationError)
    async def validation_error_handler(_request: Request, exc: ValidationError):
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=ErrorResponse(
                detail=_sanitize_error_message(exc),
                error_type="ValidationError",
            ).model_dump(),
        )

    @api.exception_handler(ValueError)
    async def value_error_handler(_request: Request, exc: ValueError):
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST,
            content=ErrorResponse(
                detail=_sanitize_error_message(exc),
                error_type="ValueError",
            ).model_dump(),
        )

    @api.exception_handler(TranscriptionError)
    @api.exception_handler(MeetingSummaryError)
    @api.exception_handler(ActionExtractionError)
    @api.exception_handler(TranslationError)
    @api.exception_handler(tts_service.TTSGenerationError)
    async def ai_upstream_error_handler(_request: Request, exc: Exception):
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content=ErrorResponse(
                detail=_sanitize_error_message(exc),
                error_type=type(exc).__name__,
            ).model_dump(),
        )

    @api.exception_handler(AssistantError)
    async def assistant_error_handler(_request: Request, exc: AssistantError):
        status_code = (
            status.HTTP_429_TOO_MANY_REQUESTS
            if exc.is_rate_limit
            else status.HTTP_502_BAD_GATEWAY
        )
        headers = {"Retry-After": "60"} if exc.is_rate_limit else None
        return JSONResponse(
            status_code=status_code,
            headers=headers,
            content=ErrorResponse(
                detail=_sanitize_error_message(exc),
                error_type="AssistantError",
            ).model_dump(),
        )

    @api.exception_handler(EmailDeliveryError)
    async def email_delivery_error_handler(_request: Request, exc: EmailDeliveryError):
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=ErrorResponse(
                detail=_sanitize_error_message(exc),
                error_type="EmailDeliveryError",
            ).model_dump(),
        )

    @api.exception_handler(DatabaseError)
    async def database_error_handler(_request: Request, exc: DatabaseError):
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=ErrorResponse(
                detail="Database operation failed.",
                error_type="DatabaseError",
            ).model_dump(),
        )

    @api.exception_handler(Exception)
    async def unhandled_error_handler(_request: Request, exc: Exception):
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=ErrorResponse(
                detail="An unexpected server error occurred.",
                error_type=type(exc).__name__,
            ).model_dump(),
        )

    # ------------------------------------------------------------------
    # Public: Health, Languages & Authentication
    # ------------------------------------------------------------------

    @api.get("/health", response_model=HealthResponse, tags=["Health"])
    def health_check():
        db_status = "connected"
        try:
            conn = get_connection()
            try:
                conn.execute("SELECT 1").fetchone()
            finally:
                conn.close()
        except Exception:
            db_status = "error"

        return HealthResponse(
            status="ok" if db_status == "connected" else "degraded",
            database=db_status,
            groq_configured=bool(os.getenv("GROQ_API_KEY")),
        )

    @api.get("/languages", response_model=LanguagesResponse, tags=["Languages"])
    def list_supported_languages():
        supported = get_supported_languages()
        items = [
            LanguageItem(code=code, name=name)
            for code, name in supported.items()
        ]
        return LanguagesResponse(languages=items, count=len(items))

    @api.get(
        "/tts/languages",
        response_model=TTSLanguagesResponse,
        tags=["TTS"],
    )
    def list_tts_languages_endpoint():
        return TTSLanguagesResponse(**tts_service.get_tts_language_support())

    @api.post(
        "/auth/register",
        response_model=AuthTokenResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["Auth"],
    )
    def register_endpoint(payload: AuthRegisterRequest):
        if payload.confirm_password is not None and payload.password != payload.confirm_password:
            raise ValidationError("Passwords do not match.")
        if not payload.name or not payload.name.strip():
            raise ValidationError("User name cannot be empty.")

        cleaned_email = _validate_email(payload.email)
        pw_hash = hash_password(payload.password)
        user = create_user(
            name=payload.name.strip(),
            email=cleaned_email,
            preferred_language=payload.preferred_language,
            timezone=payload.timezone,
            password_hash=pw_hash,
            email_verified=1,
            mobile_number=payload.mobile_number,
        )
        token, expires_in = create_access_token(
            user["id"],
            user["email"],
            token_version=int(user.get("token_version", 0) or 0),
        )
        return AuthTokenResponse(
            access_token=token,
            expires_in=expires_in,
            user=UserRecord(**user),
        )

    @api.post(
        "/auth/login",
        response_model=AuthTokenResponse,
        tags=["Auth"],
    )
    def login_endpoint(payload: AuthLoginRequest):
        try:
            auth_user = get_user_auth_record_by_email(payload.email)
        except ValidationError as error:
            raise AuthenticationError("Invalid email or password.") from error

        if auth_user is None or not verify_password(
            payload.password,
            auth_user.get("password_hash"),
        ):
            raise AuthenticationError("Invalid email or password.")

        auth_user.pop("password_hash", None)
        expires_minutes = (
            max(get_jwt_expire_minutes(), 60 * 24 * 7)
            if payload.remember_me
            else get_jwt_expire_minutes()
        )
        token, expires_in = create_access_token(
            auth_user["id"],
            auth_user["email"],
            expires_minutes=expires_minutes,
            token_version=int(auth_user.get("token_version", 0) or 0),
        )
        return AuthTokenResponse(
            access_token=token,
            expires_in=expires_in,
            user=UserRecord(**auth_user),
        )

    @api.post(
        "/auth/forgot-password",
        response_model=ForgotPasswordResponse,
        tags=["Auth"],
    )
    def forgot_password_endpoint(payload: ForgotPasswordRequest):
        result = request_password_reset(payload.email)
        return ForgotPasswordResponse(**result)

    @api.get(
        "/auth/reset-password/validate",
        response_model=ResetPasswordValidateResponse,
        tags=["Auth"],
    )
    def validate_reset_password_token_endpoint(token: str = Query(..., min_length=1)):
        result = validate_reset_token(token)
        return ResetPasswordValidateResponse(**result)

    @api.post(
        "/auth/reset-password",
        response_model=GenericMessageResponse,
        tags=["Auth"],
    )
    def reset_password_endpoint(payload: ResetPasswordRequest):
        result = complete_password_reset(
            raw_token=payload.token,
            new_password=payload.new_password,
            confirm_password=payload.confirm_password,
        )
        return GenericMessageResponse(**result)

    @api.post(
        "/auth/password/update",
        response_model=GenericMessageResponse,
        tags=["Auth"],
    )
    def update_password_by_credentials_endpoint(payload: PasswordUpdateByCredentialsRequest):
        if payload.new_password != payload.confirm_password:
            raise ValidationError("New passwords do not match.")

        try:
            auth_user = get_user_auth_record_by_email(payload.email)
        except ValidationError as error:
            raise AuthenticationError("Invalid email or current password.") from error

        existing_hash = auth_user.get("password_hash") if auth_user else None
        if (
            auth_user is None
            or not existing_hash
            or not verify_password(payload.current_password, existing_hash)
        ):
            raise AuthenticationError("Invalid email or current password.")

        pw_hash = hash_password(payload.new_password)
        update_user_password_and_revoke_sessions(auth_user["id"], pw_hash)
        return GenericMessageResponse(
            message="Password updated successfully. Sign in with your new password."
        )

    @api.post(
        "/auth/password/set",
        response_model=AuthTokenResponse,
        tags=["Auth"],
    )
    def set_account_password_endpoint(
        payload: AccountPasswordSetRequest,
        current_user: dict = Depends(get_current_user),
    ):
        if payload.confirm_password is not None and payload.new_password != payload.confirm_password:
            raise ValidationError("New passwords do not match.")

        auth_user = get_user_auth_record_by_email(current_user["email"])
        if auth_user is None:
            raise AuthenticationError("Authenticated user no longer exists.")

        existing_hash = auth_user.get("password_hash")
        if existing_hash:
            if not payload.current_password or not verify_password(
                payload.current_password, existing_hash
            ):
                raise AuthenticationError("Current password is incorrect.")

        pw_hash = hash_password(payload.new_password)
        updated_user = update_user_password_and_revoke_sessions(auth_user["id"], pw_hash)
        token, expires_in = create_access_token(
            updated_user["id"],
            updated_user["email"],
            token_version=int(updated_user.get("token_version", 0) or 0),
        )
        return AuthTokenResponse(
            access_token=token,
            expires_in=expires_in,
            user=UserRecord(**updated_user),
        )

    @api.get(
        "/auth/me",
        response_model=UserRecord,
        tags=["Auth"],
    )
    def auth_me_endpoint(current_user: dict = Depends(get_current_user)):
        return UserRecord(**current_user)

    # ------------------------------------------------------------------
    # Audio Upload & Streaming Duration (Protected)
    # ------------------------------------------------------------------

    @api.post(
        "/audio/upload",
        response_model=AudioUploadResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["Audio"],
    )
    def upload_audio(
        file: UploadFile = File(...),
        current_user: dict = Depends(get_current_user),
    ):
        try:
            saved = save_uploaded_stream(
                _iter_upload_chunks(file.file),
                file.filename or "",
                upload_dir=uploads.UPLOAD_DIR,
            )
        finally:
            file.file.close()

        duration_minutes = None
        if saved["format"] == "WAV":
            try:
                _check_wav_payload(saved["file_path"], saved["size_bytes"])
                duration_minutes = wav_duration_minutes(saved["file_path"])
            except (wave.Error, EOFError, ValueError, RuntimeError, struct.error):
                saved["file_path"].unlink(missing_ok=True)
                return JSONResponse(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    content=ErrorResponse(
                        detail="Send a complete, uncompressed PCM WAV recording.",
                        error_type="InvalidWavPayload",
                    ).model_dump(),
                )
        else:
            try:
                probed = probe_audio(saved["file_path"])
                if probed["duration_seconds"] is not None:
                    duration_minutes = round(probed["duration_seconds"] / 60.0, 6)
            except (AudioProcessingError, UnsupportedAudioFormat, ValueError):
                saved["file_path"].unlink(missing_ok=True)
                raise

        register_uploaded_file(
            upload_id=saved["upload_id"],
            user_id=current_user["id"],
            file_name=saved["stored_file_name"],
            original_filename=saved["filename"],
            file_hash=saved["file_hash"],
        )

        return AudioUploadResponse(
            upload_id=saved["upload_id"],
            filename=saved["filename"],
            format=saved["format"],
            size_bytes=saved["size_bytes"],
            file_hash=saved["file_hash"],
            duration_minutes=duration_minutes,
        )

    @api.post(
        "/audio/duration",
        response_model=WavDurationResponse,
        tags=["Audio"],
    )
    async def audio_duration(
        request: Request,
        current_user: dict = Depends(get_current_user),
    ):
        _ = current_user
        media_type = (
            request.headers.get("content-type", "")
            .partition(";")[0]
            .strip()
            .lower()
        )
        if media_type not in WAV_TYPES:
            return JSONResponse(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                content=ErrorResponse(
                    detail="Send the WAV file as the body with Content-Type audio/wav.",
                    error_type="UnsupportedMediaType",
                ).model_dump(),
            )

        length_text = request.headers.get("content-length", "").strip()
        if not length_text:
            return JSONResponse(
                status_code=status.HTTP_411_LENGTH_REQUIRED,
                content=ErrorResponse(
                    detail="Include the file size in Content-Length.",
                    error_type="LengthRequired",
                ).model_dump(),
            )
        if not length_text.isascii() or not length_text.isdecimal():
            raise ValidationError("Content-Length must be a whole number of bytes.")

        digits = length_text.lstrip("0") or "0"
        if len(digits) > len(str(MAX_UPLOAD_BYTES)):
            raise UploadTooLarge("Maximum recording size is 1 GB.")

        expected_bytes = int(digits)

        # Stream request body incrementally to disk without buffering up to 1 GB in RAM.
        async with receive_upload_async(request.stream(), expected_bytes) as path:
            try:
                _check_wav_payload(path, expected_bytes)
                minutes = wav_duration_minutes(path)
            except (wave.Error, EOFError, ValueError, RuntimeError, struct.error):
                return JSONResponse(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    content=ErrorResponse(
                        detail="Send a complete, uncompressed PCM WAV recording.",
                        error_type="InvalidWavPayload",
                    ).model_dump(),
                )

        return WavDurationResponse(
            duration_minutes=minutes,
            size_bytes=expected_bytes,
        )

    # ------------------------------------------------------------------
    # Meetings: Create, Process, Search, Filter, Retrieve, Update, Delete
    # ------------------------------------------------------------------

    @api.post(
        "/meetings",
        response_model=MeetingRecord,
        status_code=status.HTTP_201_CREATED,
        tags=["Meetings"],
    )
    def create_meeting_endpoint(
        payload: MeetingCreateRequest,
        current_user: dict = Depends(get_current_user),
    ):
        if payload.user_id is not None and payload.user_id != current_user["id"]:
            raise AuthorizationError("Cannot create meetings for another user.")
        meeting = create_meeting(
            title=payload.title,
            user_id=current_user["id"],
            meeting_date=payload.meeting_date,
            status=payload.status,
            file_hash=payload.file_hash,
        )
        return MeetingRecord(**meeting)

    @api.post(
        "/meetings/process",
        response_model=MeetingDetailResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["Meetings"],
    )
    def process_uploaded_meeting_endpoint(
        payload: MeetingProcessUploadRequest,
        current_user: dict = Depends(get_current_user),
    ):
        if payload.user_id is not None and payload.user_id != current_user["id"]:
            raise AuthorizationError("Cannot process meetings for another user.")
        audio_path, upload_rec = _ensure_owned_upload(payload.upload_id, current_user)

        details = _process_and_persist_meeting(
            audio_path=audio_path,
            title=payload.title,
            target_language=payload.target_language,
            user_id=current_user["id"],
            meeting_date=payload.meeting_date,
            file_hash=upload_rec.get("file_hash"),
            uploaded_file_name=upload_rec.get("file_name"),
        )
        return MeetingDetailResponse(**details)

    @api.post(
        "/meetings/process-file",
        response_model=MeetingDetailResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["Meetings"],
    )
    def process_file_meeting_endpoint(
        file: UploadFile = File(...),
        title: str = Form(..., min_length=1),
        target_language: str | None = Form(default=None),
        user_id: int | None = Form(default=None),
        meeting_date: str | None = Form(default=None),
        current_user: dict = Depends(get_current_user),
    ):
        if user_id is not None and user_id != current_user["id"]:
            raise AuthorizationError("Cannot process meetings for another user.")
        try:
            saved = save_uploaded_stream(
                _iter_upload_chunks(file.file),
                file.filename or "",
                upload_dir=uploads.UPLOAD_DIR,
            )
        finally:
            file.file.close()

        register_uploaded_file(
            upload_id=saved["upload_id"],
            user_id=current_user["id"],
            file_name=saved["stored_file_name"],
            original_filename=saved["filename"],
            file_hash=saved["file_hash"],
        )

        details = _process_and_persist_meeting(
            audio_path=saved["file_path"],
            title=title,
            target_language=target_language,
            user_id=current_user["id"],
            meeting_date=meeting_date,
            file_hash=saved["file_hash"],
            uploaded_file_name=saved["stored_file_name"],
        )
        return MeetingDetailResponse(**details)

    @api.post(
        "/meetings/process-async",
        response_model=ProcessingStatusResponse,
        status_code=status.HTTP_202_ACCEPTED,
        tags=["Meetings"],
    )
    def process_meeting_async_endpoint(
        payload: MeetingProcessUploadRequest,
        background_tasks: BackgroundTasks,
        current_user: dict = Depends(get_current_user),
    ):
        if payload.user_id is not None and payload.user_id != current_user["id"]:
            raise AuthorizationError("Cannot process meetings for another user.")
        audio_path, upload_rec = _ensure_owned_upload(payload.upload_id, current_user)

        meeting, _job, resolved_lang = prepare_meeting_job(
            audio_file_path=audio_path,
            title=payload.title,
            target_language=payload.target_language,
            user_id=current_user["id"],
            meeting_date=payload.meeting_date,
            file_hash=upload_rec.get("file_hash"),
            uploaded_file_name=upload_rec.get("file_name"),
        )
        background_tasks.add_task(
            _run_background_meeting_job,
            meeting["id"],
            audio_path,
            resolved_lang,
        )
        status_info = get_processing_status(meeting["id"])
        return ProcessingStatusResponse(**status_info)

    @api.get(
        "/meetings/search",
        response_model=MeetingListResponse,
        tags=["Meetings"],
    )
    def search_meetings_endpoint(
        q: str = Query(..., min_length=1),
        current_user: dict = Depends(get_current_user),
    ):
        rows = search_meetings(q, user_id=current_user["id"])
        return MeetingListResponse(
            meetings=[MeetingRecord(**row) for row in rows],
            count=len(rows),
        )

    @api.get(
        "/meetings/filter",
        response_model=MeetingListResponse,
        tags=["Meetings"],
    )
    def filter_meetings_endpoint(
        title: str | None = Query(default=None),
        start_date: str | None = Query(default=None),
        end_date: str | None = Query(default=None),
        status_filter: str | None = Query(default=None, alias="status"),
        sort_by: str = Query(default="newest_first"),
        order: str | None = Query(default=None),
        current_user: dict = Depends(get_current_user),
    ):
        rows = filter_meetings(
            title=title,
            start_date=start_date,
            end_date=end_date,
            status=status_filter,
            user_id=current_user["id"],
            sort_by=sort_by,
            order=order,
        )
        return MeetingListResponse(
            meetings=[MeetingRecord(**row) for row in rows],
            count=len(rows),
        )

    @api.get(
        "/meetings",
        response_model=MeetingListResponse,
        tags=["Meetings"],
    )
    def list_meetings_endpoint(
        title: str | None = Query(default=None),
        start_date: str | None = Query(default=None),
        end_date: str | None = Query(default=None),
        status_filter: str | None = Query(default=None, alias="status"),
        sort_by: str = Query(default="newest_first"),
        order: str | None = Query(default=None),
        current_user: dict = Depends(get_current_user),
    ):
        rows = filter_meetings(
            title=title,
            start_date=start_date,
            end_date=end_date,
            status=status_filter,
            user_id=current_user["id"],
            sort_by=sort_by,
            order=order,
        )
        return MeetingListResponse(
            meetings=[MeetingRecord(**row) for row in rows],
            count=len(rows),
        )

    @api.get(
        "/meetings/{meeting_id}/status",
        response_model=ProcessingStatusResponse,
        tags=["Meetings"],
    )
    def get_meeting_status_endpoint(
        meeting_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        _ensure_owned_meeting(meeting_id, current_user)
        status_info = get_processing_status(meeting_id)
        return ProcessingStatusResponse(**status_info)

    @api.post(
        "/meetings/{meeting_id}/translate",
        response_model=MeetingTranslationResponse,
        tags=["Multilingual"],
    )
    def translate_meeting_endpoint(
        meeting_id: int,
        payload: MeetingTranslateRequest,
        current_user: dict = Depends(get_current_user),
    ):
        _ensure_owned_meeting(meeting_id, current_user)
        translated = get_or_create_meeting_translation(
            meeting_id=meeting_id,
            target_language=payload.target_language,
            user_id=current_user["id"],
            force_refresh=payload.force_refresh,
            retry_failed=payload.retry_failed,
        )
        return MeetingTranslationResponse(**translated)

    @api.post(
        "/meetings/{meeting_id}/translate/start",
        response_model=MeetingTranslationProgressResponse,
        tags=["Multilingual"],
    )
    def start_translate_meeting_endpoint(
        meeting_id: int,
        payload: MeetingTranslateRequest,
        current_user: dict = Depends(get_current_user),
    ):
        _ensure_owned_meeting(meeting_id, current_user)
        progress = start_background_meeting_translation(
            meeting_id=meeting_id,
            target_language=payload.target_language,
            user_id=current_user["id"],
            force_refresh=payload.force_refresh,
            retry_failed=payload.retry_failed,
        )
        return MeetingTranslationProgressResponse(**progress)

    @api.get(
        "/meetings/{meeting_id}/translate/progress",
        response_model=MeetingTranslationProgressResponse,
        tags=["Multilingual"],
    )
    def get_translate_progress_endpoint(
        meeting_id: int,
        language: str | None = Query(default=None),
        current_user: dict = Depends(get_current_user),
    ):
        _ensure_owned_meeting(meeting_id, current_user)
        progress = get_translation_progress(
            meeting_id=meeting_id,
            target_language=language,
            user_id=current_user["id"],
        )
        return MeetingTranslationProgressResponse(**progress)

    @api.get(
        "/meetings/{meeting_id}/translation",
        response_model=MeetingTranslationResponse,
        tags=["Multilingual"],
    )
    def get_meeting_translation_endpoint(
        meeting_id: int,
        language: str | None = Query(default=None),
        auto_translate: bool = Query(default=True),
        current_user: dict = Depends(get_current_user),
    ):
        details = _ensure_owned_meeting(meeting_id, current_user)
        if auto_translate:
            translated = get_or_create_meeting_translation(
                meeting_id=meeting_id,
                target_language=language,
                user_id=current_user["id"],
            )
            return MeetingTranslationResponse(**translated)

        target_lang = resolve_target_language(
            target_language=language,
            user_id=current_user["id"],
        )
        saved = get_saved_meeting_translation(meeting_id, target_lang)
        if saved is None:
            raise NotFoundError(
                f"No saved translation found for meeting {meeting_id} in '{target_lang}'."
            )
        formatted = _format_translation_response(
            meeting_id,
            target_lang,
            _build_original_payload(details),
            saved,
            cached=True,
        )
        return MeetingTranslationResponse(**formatted)

    @api.get(
        "/meetings/{meeting_id}",
        response_model=MeetingDetailResponse,
        tags=["Meetings"],
    )
    def get_meeting_endpoint(
        meeting_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        details = _ensure_owned_meeting(meeting_id, current_user)
        return MeetingDetailResponse(**details)

    @api.patch(
        "/meetings/{meeting_id}",
        response_model=MeetingRecord,
        tags=["Meetings"],
    )
    @api.put(
        "/meetings/{meeting_id}",
        response_model=MeetingRecord,
        tags=["Meetings"],
    )
    def update_meeting_endpoint(
        meeting_id: int,
        payload: MeetingUpdateRequest,
        current_user: dict = Depends(get_current_user),
    ):
        _ensure_owned_meeting(meeting_id, current_user)
        update_meeting(
            meeting_id,
            title=payload.title,
            status=payload.status,
        )
        details = get_meeting_details(meeting_id)
        return MeetingRecord(**details["meeting"])

    @api.delete(
        "/meetings/{meeting_id}",
        response_model=DeleteResponse,
        tags=["Meetings"],
    )
    def delete_meeting_endpoint(
        meeting_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        _ensure_owned_meeting(meeting_id, current_user)
        delete_meeting(
            meeting_id,
            upload_dir=uploads.UPLOAD_DIR,
            tts_dir=tts_service.TTS_AUDIO_DIR,
        )
        return DeleteResponse(
            message="Meeting and related records deleted successfully.",
            deleted_id=meeting_id,
        )

    # ------------------------------------------------------------------
    # Action Items (Protected & User-Scoped)
    # ------------------------------------------------------------------

    @api.get(
        "/action-items",
        response_model=ActionItemListResponse,
        tags=["Action Items"],
    )
    def list_or_search_action_items_endpoint(
        task: str | None = Query(default=None),
        assigned_to: str | None = Query(default=None),
        status_filter: str | None = Query(default=None, alias="status"),
        meeting_id: int | None = Query(default=None, gt=0),
        current_user: dict = Depends(get_current_user),
    ):
        if meeting_id is not None:
            _ensure_owned_meeting(meeting_id, current_user)

        if any(
            param is not None
            for param in (task, assigned_to, status_filter)
        ):
            rows = search_action_items(
                task=task,
                assigned_to=assigned_to,
                status=status_filter,
                meeting_id=meeting_id,
                user_id=current_user["id"],
            )
        else:
            rows = list_action_items(
                meeting_id=meeting_id,
                user_id=current_user["id"],
            )

        return ActionItemListResponse(
            action_items=[ActionItemRecord(**row) for row in rows],
            count=len(rows),
        )

    @api.get(
        "/action-items/{action_item_id}",
        response_model=ActionItemRecord,
        tags=["Action Items"],
    )
    def get_action_item_endpoint(
        action_item_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        item = get_action_item_by_id(action_item_id)
        if item is None:
            raise NotFoundError("Action item not found.")
        verify_resource_owner(item.get("meeting_user_id"), current_user, "action item")
        return ActionItemRecord(**item)

    @api.patch(
        "/action-items/{action_item_id}",
        response_model=ActionItemRecord,
        tags=["Action Items"],
    )
    @api.put(
        "/action-items/{action_item_id}",
        response_model=ActionItemRecord,
        tags=["Action Items"],
    )
    def update_action_item_endpoint(
        action_item_id: int,
        payload: ActionItemUpdateRequest,
        current_user: dict = Depends(get_current_user),
    ):
        existing = get_action_item_by_id(action_item_id)
        if existing is None:
            raise NotFoundError("Action item not found.")
        verify_resource_owner(existing.get("meeting_user_id"), current_user, "action item")

        update_action_item(
            action_item_id,
            status=payload.status,
            deadline=payload.deadline,
        )
        updated = get_action_item_by_id(action_item_id)
        return ActionItemRecord(**updated)

    # ------------------------------------------------------------------
    # Follow-Ups (Protected & User-Scoped)
    # ------------------------------------------------------------------

    @api.get(
        "/follow-ups",
        response_model=FollowUpListResponse,
        tags=["Follow-Ups"],
    )
    def list_follow_ups_endpoint(
        meeting_id: int | None = Query(default=None, gt=0),
        current_user: dict = Depends(get_current_user),
    ):
        if meeting_id is not None:
            _ensure_owned_meeting(meeting_id, current_user)

        rows = list_follow_ups(
            meeting_id=meeting_id,
            user_id=current_user["id"],
        )
        return FollowUpListResponse(
            follow_ups=[FollowUpRecord(**row) for row in rows],
            count=len(rows),
        )

    # ------------------------------------------------------------------
    # Users (Self-Only Protected)
    # ------------------------------------------------------------------

    @api.get(
        "/users",
        response_model=UserListResponse,
        tags=["Users"],
    )
    def list_users_endpoint(current_user: dict = Depends(get_current_user)):
        return UserListResponse(
            users=[UserRecord(**current_user)],
            count=1,
        )

    @api.get(
        "/users/{user_id}",
        response_model=UserRecord,
        tags=["Users"],
    )
    def get_user_endpoint(
        user_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        verify_resource_owner(user_id, current_user, "user profile")
        return UserRecord(**current_user)

    @api.patch(
        "/users/{user_id}",
        response_model=UserRecord,
        tags=["Users"],
    )
    @api.put(
        "/users/{user_id}",
        response_model=UserRecord,
        tags=["Users"],
    )
    def update_user_profile_endpoint(
        user_id: int,
        payload: UserProfileUpdateRequest,
        current_user: dict = Depends(get_current_user),
    ):
        verify_resource_owner(user_id, current_user, "user profile")
        user = update_user_profile(
            user_id,
            name=payload.name,
            email=payload.email,
            preferred_language=payload.preferred_language,
            timezone=payload.timezone,
            mobile_number=payload.mobile_number,
        )
        return UserRecord(**user)

    @api.get(
        "/users/{user_id}/language",
        response_model=UserPreferredLanguageResponse,
        tags=["Users", "Multilingual"],
    )
    def get_user_language_endpoint(
        user_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        verify_resource_owner(user_id, current_user, "user language preference")
        lang_code = get_user_preferred_language(user_id)
        return UserPreferredLanguageResponse(
            user_id=user_id,
            preferred_language=lang_code,
            language_name=get_language_name(lang_code) or "English",
        )

    @api.patch(
        "/users/{user_id}/language",
        response_model=UserRecord,
        tags=["Users", "Multilingual"],
    )
    def update_user_language_endpoint(
        user_id: int,
        payload: UserLanguageUpdateRequest,
        current_user: dict = Depends(get_current_user),
    ):
        verify_resource_owner(user_id, current_user, "user language preference")
        user = update_user_preferred_language(
            user_id,
            payload.preferred_language,
        )
        return UserRecord(**user)

    @api.patch(
        "/users/{user_id}/timezone",
        response_model=UserRecord,
        tags=["Users", "Calendar"],
    )
    def update_user_timezone_endpoint(
        user_id: int,
        payload: UserTimezoneUpdateRequest,
        current_user: dict = Depends(get_current_user),
    ):
        verify_resource_owner(user_id, current_user, "user timezone")
        user = update_user_timezone(user_id, payload.timezone)
        return UserRecord(**user)

    @api.delete(
        "/users/{user_id}",
        response_model=DeleteResponse,
        tags=["Users"],
    )
    def delete_user_endpoint(
        user_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        verify_resource_owner(user_id, current_user, "user profile")
        delete_user(user_id)
        return DeleteResponse(
            message="User deleted successfully.",
            deleted_id=user_id,
        )

    # ------------------------------------------------------------------
    # Calendar Events & AI Meeting Suggestions (User-Scoped)
    # ------------------------------------------------------------------

    @api.post(
        "/calendar/events",
        response_model=CalendarEventRecord,
        status_code=status.HTTP_201_CREATED,
        tags=["Calendar"],
    )
    def create_calendar_event_endpoint(
        payload: CalendarEventCreateRequest,
        current_user: dict = Depends(get_current_user),
    ):
        if payload.user_id is not None and payload.user_id != current_user["id"]:
            raise AuthorizationError("Cannot create calendar events for another user.")
        if payload.meeting_id is not None:
            _ensure_owned_meeting(payload.meeting_id, current_user)

        event = create_calendar_event(
            title=payload.title,
            event_date=payload.event_date,
            start_time=payload.start_time,
            end_time=payload.end_time,
            description=payload.description,
            user_id=current_user["id"],
            meeting_id=payload.meeting_id,
            timezone=payload.timezone,
            status=payload.status,
        )
        return CalendarEventRecord(**event)

    @api.get(
        "/calendar/events",
        response_model=CalendarEventListResponse,
        tags=["Calendar"],
    )
    def list_calendar_events_endpoint(
        meeting_id: int | None = Query(default=None, gt=0),
        date: str | None = Query(default=None),
        start_date: str | None = Query(default=None),
        end_date: str | None = Query(default=None),
        view: str = Query(default="all"),
        status_filter: str | None = Query(default=None, alias="status"),
        current_user: dict = Depends(get_current_user),
    ):
        if meeting_id is not None:
            _ensure_owned_meeting(meeting_id, current_user)

        rows = list_calendar_events(
            user_id=current_user["id"],
            meeting_id=meeting_id,
            date=date,
            start_date=start_date,
            end_date=end_date,
            view=view,
            status=status_filter,
        )
        return CalendarEventListResponse(
            events=[CalendarEventRecord(**row) for row in rows],
            count=len(rows),
        )

    @api.get(
        "/calendar/events/{event_id}",
        response_model=CalendarEventRecord,
        tags=["Calendar"],
    )
    def get_calendar_event_endpoint(
        event_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        event = get_calendar_event(event_id)
        if event is None:
            raise NotFoundError("Calendar event not found.")
        verify_resource_owner(event.get("user_id"), current_user, "calendar event")
        return CalendarEventRecord(**event)

    @api.patch(
        "/calendar/events/{event_id}",
        response_model=CalendarEventRecord,
        tags=["Calendar"],
    )
    @api.put(
        "/calendar/events/{event_id}",
        response_model=CalendarEventRecord,
        tags=["Calendar"],
    )
    def update_calendar_event_endpoint(
        event_id: int,
        payload: CalendarEventUpdateRequest,
        current_user: dict = Depends(get_current_user),
    ):
        existing = get_calendar_event(event_id)
        if existing is None:
            raise NotFoundError("Calendar event not found.")
        verify_resource_owner(existing.get("user_id"), current_user, "calendar event")

        event = update_calendar_event(
            event_id,
            title=payload.title,
            description=payload.description,
            event_date=payload.event_date,
            start_time=payload.start_time,
            end_time=payload.end_time,
            timezone=payload.timezone,
            status=payload.status,
        )
        return CalendarEventRecord(**event)

    @api.delete(
        "/calendar/events/{event_id}",
        response_model=DeleteResponse,
        tags=["Calendar"],
    )
    def delete_calendar_event_endpoint(
        event_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        existing = get_calendar_event(event_id)
        if existing is None:
            raise NotFoundError("Calendar event not found.")
        verify_resource_owner(existing.get("user_id"), current_user, "calendar event")
        delete_calendar_event(event_id)
        return DeleteResponse(
            message="Calendar event deleted successfully.",
            deleted_id=event_id,
        )

    @api.post(
        "/meetings/{meeting_id}/suggestions/extract",
        response_model=MeetingSuggestionListResponse,
        tags=["Calendar", "Suggestions"],
    )
    def extract_meeting_suggestions_endpoint(
        meeting_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        details = _ensure_owned_meeting(meeting_id, current_user)
        transcript = (details.get("transcript") or {}).get("original_transcript") or ""
        if not transcript.strip():
            raise ValidationError("Meeting has no transcript to extract suggestions from.")
        actions = extract_meeting_actions(transcript)
        extract_and_save_meeting_suggestion(
            meeting_id,
            actions.get("next_meeting"),
            user_id=current_user["id"],
        )
        rows = list_meeting_suggestions(meeting_id=meeting_id)
        return MeetingSuggestionListResponse(
            suggestions=[MeetingSuggestionRecord(**row) for row in rows],
            count=len(rows),
        )

    @api.get(
        "/meetings/{meeting_id}/suggestions",
        response_model=MeetingSuggestionListResponse,
        tags=["Calendar", "Suggestions"],
    )
    def get_meeting_suggestions_endpoint(
        meeting_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        _ensure_owned_meeting(meeting_id, current_user)
        rows = list_meeting_suggestions(meeting_id=meeting_id)
        return MeetingSuggestionListResponse(
            suggestions=[MeetingSuggestionRecord(**row) for row in rows],
            count=len(rows),
        )

    @api.get(
        "/suggestions",
        response_model=MeetingSuggestionListResponse,
        tags=["Calendar", "Suggestions"],
    )
    def list_suggestions_endpoint(
        approval_status: str | None = Query(default=None),
        current_user: dict = Depends(get_current_user),
    ):
        rows = list_meeting_suggestions(
            user_id=current_user["id"],
            approval_status=approval_status,
        )
        return MeetingSuggestionListResponse(
            suggestions=[MeetingSuggestionRecord(**row) for row in rows],
            count=len(rows),
        )

    @api.post(
        "/suggestions/{suggestion_id}/confirm",
        response_model=SuggestionConfirmResponse,
        tags=["Calendar", "Suggestions"],
    )
    def confirm_suggestion_endpoint(
        suggestion_id: int,
        payload: SuggestionConfirmRequest,
        current_user: dict = Depends(get_current_user),
    ):
        suggestion = get_meeting_suggestion(suggestion_id)
        if suggestion is None:
            raise NotFoundError("Meeting suggestion not found.")
        verify_resource_owner(suggestion.get("user_id"), current_user, "meeting suggestion")

        res = confirm_meeting_suggestion(
            suggestion_id=suggestion_id,
            event_date=payload.event_date,
            start_time=payload.start_time,
            end_time=payload.end_time,
            timezone=payload.timezone,
            title=payload.title,
            description=payload.description,
            user_id=current_user["id"],
        )
        return SuggestionConfirmResponse(
            suggestion=MeetingSuggestionRecord(**res["suggestion"]),
            calendar_event=CalendarEventRecord(**res["calendar_event"]),
        )

    @api.post(
        "/suggestions/{suggestion_id}/reject",
        response_model=MeetingSuggestionRecord,
        tags=["Calendar", "Suggestions"],
    )
    def reject_suggestion_endpoint(
        suggestion_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        suggestion = get_meeting_suggestion(suggestion_id)
        if suggestion is None:
            raise NotFoundError("Meeting suggestion not found.")
        verify_resource_owner(suggestion.get("user_id"), current_user, "meeting suggestion")
        row = reject_meeting_suggestion(suggestion_id)
        return MeetingSuggestionRecord(**row)

    # ------------------------------------------------------------------
    # Reminders & Scheduler (User-Scoped)
    # ------------------------------------------------------------------

    @api.post(
        "/reminders",
        response_model=ReminderRecord,
        status_code=status.HTTP_201_CREATED,
        tags=["Reminders"],
    )
    def create_reminder_endpoint(
        payload: ReminderCreateRequest,
        current_user: dict = Depends(get_current_user),
    ):
        if payload.user_id is not None and payload.user_id != current_user["id"]:
            raise AuthorizationError("Cannot create reminders for another user.")
        if payload.meeting_id is not None:
            _ensure_owned_meeting(payload.meeting_id, current_user)
        if payload.action_item_id is not None:
            item = get_action_item_by_id(payload.action_item_id)
            if item is None:
                raise NotFoundError("Action item not found.")
            verify_resource_owner(item.get("meeting_user_id"), current_user, "action item")
        if payload.calendar_event_id is not None:
            ev = get_calendar_event(payload.calendar_event_id)
            if ev is None:
                raise NotFoundError("Calendar event not found.")
            verify_resource_owner(ev.get("user_id"), current_user, "calendar event")

        rem = create_reminder(
            reminder_type=payload.reminder_type,
            title=payload.title,
            message=payload.message,
            remind_at=payload.remind_at,
            timezone=payload.timezone,
            user_id=current_user["id"],
            meeting_id=payload.meeting_id,
            action_item_id=payload.action_item_id,
            follow_up_id=payload.follow_up_id,
            calendar_event_id=payload.calendar_event_id,
        )
        return ReminderRecord(**rem)

    @api.get(
        "/reminders",
        response_model=ReminderListResponse,
        tags=["Reminders"],
    )
    def list_reminders_endpoint(
        meeting_id: int | None = Query(default=None, gt=0),
        status_filter: str | None = Query(default=None, alias="status"),
        reminder_type: str | None = Query(default=None),
        current_user: dict = Depends(get_current_user),
    ):
        if meeting_id is not None:
            _ensure_owned_meeting(meeting_id, current_user)

        rows = list_reminders(
            user_id=current_user["id"],
            meeting_id=meeting_id,
            status=status_filter,
            reminder_type=reminder_type,
        )
        return ReminderListResponse(
            reminders=[ReminderRecord(**row) for row in rows],
            count=len(rows),
        )

    @api.post(
        "/reminders/sync-meeting/{meeting_id}",
        response_model=ReminderSyncResponse,
        tags=["Reminders"],
    )
    def sync_meeting_reminders_endpoint(
        meeting_id: int,
        timezone: str | None = Query(default=None),
        current_user: dict = Depends(get_current_user),
    ):
        _ensure_owned_meeting(meeting_id, current_user)
        result = sync_meeting_reminders(
            meeting_id=meeting_id,
            user_id=current_user["id"],
            timezone=timezone,
        )
        return ReminderSyncResponse(
            created=[ReminderRecord(**row) for row in result["created"]],
            skipped_duplicates=result["skipped_duplicates"],
        )

    @api.post(
        "/reminders/process-due",
        response_model=SchedulerRunResponse,
        tags=["Reminders"],
    )
    def process_due_reminders_endpoint(
        translate_notifications: bool = Query(default=True),
        current_user: dict = Depends(get_current_user),
    ):
        result = process_due_reminders(
            translate_notifications=translate_notifications,
            user_id=current_user["id"],
        )
        return SchedulerRunResponse(**result)

    @api.get(
        "/reminders/{reminder_id}",
        response_model=ReminderRecord,
        tags=["Reminders"],
    )
    def get_reminder_endpoint(
        reminder_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        rem = get_reminder_by_id(reminder_id)
        if rem is None:
            raise NotFoundError("Reminder not found.")
        verify_resource_owner(rem.get("user_id"), current_user, "reminder")
        return ReminderRecord(**rem)

    @api.patch(
        "/reminders/{reminder_id}",
        response_model=ReminderRecord,
        tags=["Reminders"],
    )
    @api.put(
        "/reminders/{reminder_id}",
        response_model=ReminderRecord,
        tags=["Reminders"],
    )
    def update_reminder_endpoint(
        reminder_id: int,
        payload: ReminderUpdateRequest,
        current_user: dict = Depends(get_current_user),
    ):
        existing = get_reminder_by_id(reminder_id)
        if existing is None:
            raise NotFoundError("Reminder not found.")
        verify_resource_owner(existing.get("user_id"), current_user, "reminder")

        rem = update_reminder(
            reminder_id,
            title=payload.title,
            message=payload.message,
            remind_at=payload.remind_at,
            timezone=payload.timezone,
            status=payload.status,
        )
        return ReminderRecord(**rem)

    @api.post(
        "/reminders/{reminder_id}/complete",
        response_model=ReminderRecord,
        tags=["Reminders"],
    )
    def complete_reminder_endpoint(
        reminder_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        existing = get_reminder_by_id(reminder_id)
        if existing is None:
            raise NotFoundError("Reminder not found.")
        verify_resource_owner(existing.get("user_id"), current_user, "reminder")
        rem = complete_reminder(reminder_id)
        return ReminderRecord(**rem)

    @api.delete(
        "/reminders/{reminder_id}",
        response_model=DeleteResponse,
        tags=["Reminders"],
    )
    def delete_reminder_endpoint(
        reminder_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        existing = get_reminder_by_id(reminder_id)
        if existing is None:
            raise NotFoundError("Reminder not found.")
        verify_resource_owner(existing.get("user_id"), current_user, "reminder")
        delete_reminder(reminder_id)
        return DeleteResponse(
            message="Reminder deleted successfully.",
            deleted_id=reminder_id,
        )

    # ------------------------------------------------------------------
    # Notifications (User-Scoped)
    # ------------------------------------------------------------------

    @api.post(
        "/notifications",
        response_model=NotificationRecord,
        status_code=status.HTTP_201_CREATED,
        tags=["Notifications"],
    )
    def create_notification_endpoint(
        payload: NotificationCreateRequest,
        current_user: dict = Depends(get_current_user),
    ):
        if payload.user_id is not None and payload.user_id != current_user["id"]:
            raise AuthorizationError("Cannot create notifications for another user.")
        if payload.meeting_id is not None:
            _ensure_owned_meeting(payload.meeting_id, current_user)

        notif = create_notification(
            notification_type=payload.notification_type,
            title=payload.title,
            message=payload.message,
            user_id=current_user["id"],
            meeting_id=payload.meeting_id,
            language_code=payload.language_code,
        )
        return NotificationRecord(**notif)

    @api.get(
        "/notifications",
        response_model=NotificationListResponse,
        tags=["Notifications"],
    )
    def list_notifications_endpoint(
        is_read: bool | None = Query(default=None),
        current_user: dict = Depends(get_current_user),
    ):
        rows = list_notifications(user_id=current_user["id"], is_read=is_read)
        unread = get_unread_notification_count(user_id=current_user["id"])
        return NotificationListResponse(
            notifications=[NotificationRecord(**row) for row in rows],
            count=len(rows),
            unread_count=unread,
        )

    @api.get(
        "/notifications/unread-count",
        response_model=UnreadCountResponse,
        tags=["Notifications"],
    )
    def unread_notification_count_endpoint(
        current_user: dict = Depends(get_current_user),
    ):
        return UnreadCountResponse(
            unread_count=get_unread_notification_count(user_id=current_user["id"])
        )

    @api.patch(
        "/notifications/read-all",
        response_model=NotificationReadAllResponse,
        tags=["Notifications"],
    )
    def mark_all_notifications_read_endpoint(
        current_user: dict = Depends(get_current_user),
    ):
        result = mark_all_notifications_read(user_id=current_user["id"])
        return NotificationReadAllResponse(**result)

    @api.patch(
        "/notifications/{notification_id}/read",
        response_model=NotificationRecord,
        tags=["Notifications"],
    )
    def mark_notification_read_endpoint(
        notification_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        notif = get_notification_by_id(notification_id)
        if notif is None:
            raise NotFoundError("Notification not found.")
        verify_resource_owner(notif.get("user_id"), current_user, "notification")
        row = set_notification_read_status(notification_id, True)
        return NotificationRecord(**row)

    @api.patch(
        "/notifications/{notification_id}/unread",
        response_model=NotificationRecord,
        tags=["Notifications"],
    )
    def mark_notification_unread_endpoint(
        notification_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        notif = get_notification_by_id(notification_id)
        if notif is None:
            raise NotFoundError("Notification not found.")
        verify_resource_owner(notif.get("user_id"), current_user, "notification")
        row = set_notification_read_status(notification_id, False)
        return NotificationRecord(**row)

    # ------------------------------------------------------------------
    # Text-to-Speech (Protected & User-Scoped)
    # ------------------------------------------------------------------

    @api.post(
        "/meetings/{meeting_id}/tts",
        response_model=TTSAudioRecord,
        tags=["TTS"],
    )
    def generate_meeting_tts_endpoint(
        meeting_id: int,
        payload: TTSGenerateRequest,
        current_user: dict = Depends(get_current_user),
    ):
        _ensure_owned_meeting(meeting_id, current_user)
        record = tts_service.generate_meeting_tts(
            meeting_id=meeting_id,
            content_type=payload.content_type,
            target_language=payload.target_language,
            user_id=current_user["id"],
            voice_name=payload.voice_name,
            rate=payload.rate,
            pitch=payload.pitch,
            audio_format=payload.audio_format,
            force_refresh=payload.force_refresh,
            audio_dir=tts_service.TTS_AUDIO_DIR,
        )
        return TTSAudioRecord(**record)

    @api.post(
        "/meetings/{meeting_id}/tts/async",
        response_model=TTSAudioRecord,
        status_code=status.HTTP_202_ACCEPTED,
        tags=["TTS"],
    )
    def generate_meeting_tts_async_endpoint(
        meeting_id: int,
        payload: TTSGenerateRequest,
        background_tasks: BackgroundTasks,
        current_user: dict = Depends(get_current_user),
    ):
        _ensure_owned_meeting(meeting_id, current_user)
        prepared = tts_service.prepare_meeting_tts_job(
            meeting_id=meeting_id,
            content_type=payload.content_type,
            target_language=payload.target_language,
            user_id=current_user["id"],
            voice_name=payload.voice_name,
            rate=payload.rate,
            pitch=payload.pitch,
            audio_format=payload.audio_format,
            force_refresh=payload.force_refresh,
            audio_dir=tts_service.TTS_AUDIO_DIR,
        )
        if not prepared["cache_hit"]:
            def _bg_tts():
                try:
                    tts_service.execute_tts_job(
                        audio_id=prepared["record"]["id"],
                        spoken_text=prepared["spoken_text"],
                        settings=prepared["settings"],
                        output_path=prepared["file_path"],
                    )
                except Exception:
                    pass

            background_tasks.add_task(_bg_tts)

        return TTSAudioRecord(**prepared["record"])

    @api.get(
        "/meetings/{meeting_id}/tts",
        response_model=TTSAudioListResponse,
        tags=["TTS"],
    )
    def list_meeting_tts_endpoint(
        meeting_id: int,
        content_type: str | None = Query(default=None),
        language_code: str | None = Query(default=None),
        current_user: dict = Depends(get_current_user),
    ):
        _ensure_owned_meeting(meeting_id, current_user)
        rows = tts_service.list_meeting_tts_audio(
            meeting_id=meeting_id,
            content_type=content_type,
            language_code=language_code,
        )
        return TTSAudioListResponse(
            audio_files=[TTSAudioRecord(**row) for row in rows],
            count=len(rows),
        )

    @api.get(
        "/tts/audio/{audio_id}",
        response_model=TTSAudioRecord,
        tags=["TTS"],
    )
    def get_tts_audio_metadata_endpoint(
        audio_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        record = tts_service.get_tts_audio_metadata(audio_id)
        if record is None:
            raise NotFoundError("TTS audio record not found.")
        _ensure_owned_meeting(record["meeting_id"], current_user)
        return TTSAudioRecord(**record)

    @api.get(
        "/tts/audio/{audio_id}/file",
        tags=["TTS"],
    )
    def stream_tts_audio_file_endpoint(
        audio_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        info = tts_service.get_tts_audio_file_info(
            audio_id,
            audio_dir=tts_service.TTS_AUDIO_DIR,
        )
        if info is None:
            raise NotFoundError("TTS audio record not found.")
        owner_id = info.get("meeting_user_id") or info.get("user_id")
        verify_resource_owner(owner_id, current_user, "TTS audio file")

        def _file_iterator():
            with info["file_path"].open("rb") as source:
                while True:
                    chunk = source.read(65536)
                    if not chunk:
                        break
                    yield chunk

        return StreamingResponse(
            _file_iterator(),
            media_type=info["media_type"],
            headers={
                "Content-Length": str(info["size_bytes"]),
                "Content-Disposition": f'inline; filename="{info["download_name"]}"',
            },
        )

    @api.delete(
        "/tts/audio/{audio_id}",
        response_model=DeleteResponse,
        tags=["TTS"],
    )
    def delete_tts_audio_endpoint(
        audio_id: int,
        current_user: dict = Depends(get_current_user),
    ):
        record = tts_service.get_tts_audio_metadata(audio_id)
        if record is None:
            raise NotFoundError("TTS audio record not found.")
        _ensure_owned_meeting(record["meeting_id"], current_user)
        tts_service.delete_tts_audio(
            audio_id,
            audio_dir=tts_service.TTS_AUDIO_DIR,
        )
        return DeleteResponse(
            message="TTS audio deleted successfully.",
            deleted_id=audio_id,
        )

    # ------------------------------------------------------------------
    # AI Meeting Assistant (Protected RAG Endpoint)
    # ------------------------------------------------------------------

    @api.post(
        "/assistant/chat",
        response_model=AssistantChatResponse,
        tags=["Assistant"],
    )
    def assistant_chat_endpoint(
        payload: AssistantChatRequest,
        current_user: dict = Depends(get_current_user),
    ):
        resolved_lang = payload.language or current_user.get("preferred_language") or "en"
        result = answer_meeting_question(
            user_id=current_user["id"],
            message=payload.message,
            conversation_id=payload.conversation_id,
            target_language=resolved_lang,
        )
        return AssistantChatResponse(**result)

    @api.delete(
        "/assistant/conversations/{conversation_id}",
        response_model=GenericMessageResponse,
        tags=["Assistant"],
    )
    def clear_assistant_conversation_endpoint(
        conversation_id: str,
        current_user: dict = Depends(get_current_user),
    ):
        clear_conversation_history(current_user["id"], conversation_id)
        return GenericMessageResponse(message="Conversation history cleared.")

    # ------------------------------------------------------------------
    # Meeting Analytics (Protected Dashboard Endpoint)
    # ------------------------------------------------------------------

    @api.get(
        "/analytics/overview",
        response_model=AnalyticsOverviewResponse,
        tags=["Analytics"],
    )
    def get_analytics_overview_endpoint(
        start_date: str | None = Query(default=None),
        end_date: str | None = Query(default=None),
        status: str | None = Query(default=None),
        search: str | None = Query(default=None),
        granularity: str = Query(default="daily"),
        current_user: dict = Depends(get_current_user),
    ):
        overview = get_user_analytics_overview(
            user_id=current_user["id"],
            start_date=start_date,
            end_date=end_date,
            status=status,
            search=search,
            granularity=granularity,
            user_timezone=current_user.get("timezone") or "UTC",
        )
        return AnalyticsOverviewResponse(**overview)

    return api


app = create_app()
