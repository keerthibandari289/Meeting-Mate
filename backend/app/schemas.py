from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class ErrorResponse(BaseModel):
    detail: str
    error_type: str


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    database: Literal["connected", "error"]
    groq_configured: bool


class LanguageItem(BaseModel):
    code: str
    name: str


class LanguagesResponse(BaseModel):
    languages: list[LanguageItem]
    count: int


class AudioUploadResponse(BaseModel):
    upload_id: str
    filename: str
    format: str
    size_bytes: int
    file_hash: str
    duration_minutes: Optional[float] = None


class WavDurationResponse(BaseModel):
    duration_minutes: float
    size_bytes: int


class MeetingCreateRequest(BaseModel):
    title: str = Field(..., min_length=1)
    user_id: Optional[int] = Field(default=None, gt=0)
    meeting_date: Optional[str] = None
    status: Literal["processing", "completed", "failed"] = "processing"
    file_hash: Optional[str] = None


class MeetingUpdateRequest(BaseModel):
    title: Optional[str] = None
    status: Optional[Literal["processing", "completed", "failed"]] = None


class MeetingProcessUploadRequest(BaseModel):
    upload_id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    target_language: Optional[str] = Field(default=None, min_length=2, max_length=5)
    user_id: Optional[int] = Field(default=None, gt=0)
    meeting_date: Optional[str] = None


class MeetingRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    user_id: Optional[int] = None
    title: str
    meeting_date: str
    status: str
    created_at: str
    file_hash: Optional[str] = None
    summary_preview: Optional[str] = None
    language_code: Optional[str] = None


class TranscriptRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    meeting_id: int
    original_transcript: Optional[str] = None
    translated_transcript: Optional[str] = None
    language_code: str
    created_at: str


class SummaryRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    meeting_id: int
    original_summary: Optional[str] = None
    translated_summary: Optional[str] = None
    language_code: str
    created_at: str


class ActionItemRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    meeting_id: int
    task: str
    assigned_to: Optional[str] = None
    deadline: Optional[str] = None
    status: str
    meeting_title: Optional[str] = None


class DecisionRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    meeting_id: int
    decision: str


class FollowUpRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    meeting_id: int
    description: str
    follow_up_date: Optional[str] = None
    meeting_title: Optional[str] = None


class ExtractedActionItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    task: str
    assigned_to: Optional[str] = None
    deadline: Optional[str] = None
    status: Literal["pending", "in progress", "completed"] = "pending"


class ExtractedDecision(BaseModel):
    model_config = ConfigDict(extra="ignore")

    decision: str


class ExtractedFollowUpItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    description: str
    follow_up_date: Optional[str] = None


class ExtractedNextMeeting(BaseModel):
    model_config = ConfigDict(extra="ignore")

    suggested: bool = False
    is_confirmed: bool = False
    date: Optional[str] = None
    time: Optional[str] = None
    reason: Optional[str] = None


class ExtractedMeetingActions(BaseModel):
    model_config = ConfigDict(extra="ignore")

    action_items: list[ExtractedActionItem] = Field(default_factory=list)
    decisions: list[ExtractedDecision] = Field(default_factory=list)
    follow_up_items: list[ExtractedFollowUpItem] = Field(default_factory=list)
    next_meeting: ExtractedNextMeeting = Field(default_factory=ExtractedNextMeeting)


class FollowUpListResponse(BaseModel):
    follow_ups: list[FollowUpRecord]
    count: int


class MeetingDetailResponse(BaseModel):
    meeting: MeetingRecord
    transcript: Optional[TranscriptRecord] = None
    summary: Optional[SummaryRecord] = None
    action_items: list[ActionItemRecord] = Field(default_factory=list)
    decisions: list[DecisionRecord] = Field(default_factory=list)
    follow_ups: list[FollowUpRecord] = Field(default_factory=list)
    processing_details: Optional[dict[str, Any]] = None


class MeetingListResponse(BaseModel):
    meetings: list[MeetingRecord]
    count: int


class ActionItemUpdateRequest(BaseModel):
    status: Optional[Literal["pending", "in progress", "completed"]] = None
    deadline: Optional[str] = None


class ActionItemListResponse(BaseModel):
    action_items: list[ActionItemRecord]
    count: int


class UserCreateRequest(BaseModel):
    name: str = Field(..., min_length=1)
    email: str = Field(..., min_length=3)
    preferred_language: str = Field(default="en", min_length=2, max_length=5)
    timezone: str = Field(default="UTC", min_length=1)


class UserProfileUpdateRequest(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None
    preferred_language: Optional[str] = None
    timezone: Optional[str] = None
    mobile_number: Optional[str] = Field(default=None, max_length=24)


class UserLanguageUpdateRequest(BaseModel):
    preferred_language: str = Field(..., min_length=2, max_length=5)


class UserTimezoneUpdateRequest(BaseModel):
    timezone: str = Field(..., min_length=1)


class UserRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    name: str
    email: str
    preferred_language: str
    timezone: str = "UTC"
    email_verified: bool = True
    has_password: bool = True
    created_at: str


class UserListResponse(BaseModel):
    users: list[UserRecord]
    count: int


class DeleteResponse(BaseModel):
    message: str
    deleted_id: int


class ProcessingStatusResponse(BaseModel):
    meeting_id: int
    meeting_status: str
    stage: str
    status: str
    total_chunks: int = 0
    completed_chunks: int = 0
    failed_chunks: int = 0
    progress_percentage: float = 0.0
    audio_format: Optional[str] = None
    duration_seconds: Optional[float] = None
    error_message: Optional[str] = None
    updated_at: Optional[str] = None


class UserPreferredLanguageResponse(BaseModel):
    user_id: int
    preferred_language: str
    language_name: str


class MeetingTranslateRequest(BaseModel):
    target_language: Optional[str] = Field(default=None, min_length=2, max_length=5)
    user_id: Optional[int] = Field(default=None, gt=0)
    force_refresh: bool = False
    retry_failed: bool = False


class TranslatedMeetingContent(BaseModel):
    transcript: str = ""
    summary: str = ""
    key_points: list[str] = Field(default_factory=list)
    action_items: list[ActionItemRecord] = Field(default_factory=list)
    decisions: list[DecisionRecord] = Field(default_factory=list)
    follow_ups: list[FollowUpRecord] = Field(default_factory=list)


class MeetingTranslationResponse(BaseModel):
    meeting_id: int
    language_code: str
    language_name: str
    cached: bool
    original: TranslatedMeetingContent
    translated: TranslatedMeetingContent


class MeetingTranslationProgressResponse(BaseModel):
    meeting_id: int
    language_code: str
    language_name: str
    status: Literal["idle", "started", "in_progress", "completed", "failed"]
    current_chunk: int = 0
    completed_chunks: int = 0
    total_chunks: int = 0
    percent: float = 0.0
    elapsed_seconds: float = 0.0
    estimated_remaining_seconds: Optional[float] = None
    error: Optional[str] = None
    cached: bool = False
    can_retry: bool = False
    result: Optional[MeetingTranslationResponse] = None


class CalendarEventCreateRequest(BaseModel):
    title: str = Field(..., min_length=1)
    event_date: str = Field(..., min_length=10)
    start_time: str = Field(..., min_length=5)
    end_time: str = Field(..., min_length=5)
    description: Optional[str] = None
    user_id: Optional[int] = Field(default=None, gt=0)
    meeting_id: Optional[int] = Field(default=None, gt=0)
    timezone: Optional[str] = None
    status: Literal["confirmed", "tentative", "cancelled"] = "confirmed"


class CalendarEventUpdateRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    event_date: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    timezone: Optional[str] = None
    status: Optional[Literal["confirmed", "tentative", "cancelled"]] = None


class CalendarEventRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    user_id: Optional[int] = None
    meeting_id: Optional[int] = None
    title: str
    description: Optional[str] = None
    event_date: str
    start_time: str
    end_time: str
    timezone: str
    start_at_utc: str
    end_at_utc: str
    status: str
    created_at: str
    updated_at: str


class CalendarEventListResponse(BaseModel):
    events: list[CalendarEventRecord]
    count: int


class MeetingSuggestionRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    meeting_id: int
    user_id: Optional[int] = None
    title: str
    suggested_date: Optional[str] = None
    suggested_time: Optional[str] = None
    reason: Optional[str] = None
    is_confirmed_in_transcript: int = 0
    approval_status: str
    calendar_event_id: Optional[int] = None
    created_at: str
    updated_at: str


class MeetingSuggestionListResponse(BaseModel):
    suggestions: list[MeetingSuggestionRecord]
    count: int


class SuggestionConfirmRequest(BaseModel):
    event_date: Optional[str] = None
    start_time: Optional[str] = None
    end_time: str = Field(..., min_length=5)
    timezone: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    user_id: Optional[int] = Field(default=None, gt=0)


class SuggestionConfirmResponse(BaseModel):
    suggestion: MeetingSuggestionRecord
    calendar_event: CalendarEventRecord


class ReminderCreateRequest(BaseModel):
    reminder_type: Literal[
        "upcoming_meeting",
        "action_item",
        "task_deadline",
        "overdue_task",
        "follow_up",
        "next_meeting",
        "custom",
    ]
    title: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    remind_at: str = Field(..., min_length=10)
    timezone: Optional[str] = None
    user_id: Optional[int] = Field(default=None, gt=0)
    meeting_id: Optional[int] = Field(default=None, gt=0)
    action_item_id: Optional[int] = Field(default=None, gt=0)
    follow_up_id: Optional[int] = Field(default=None, gt=0)
    calendar_event_id: Optional[int] = Field(default=None, gt=0)


class ReminderUpdateRequest(BaseModel):
    title: Optional[str] = None
    message: Optional[str] = None
    remind_at: Optional[str] = None
    timezone: Optional[str] = None
    status: Optional[Literal["pending", "sent", "completed", "failed"]] = None


class ReminderRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    user_id: Optional[int] = None
    meeting_id: Optional[int] = None
    action_item_id: Optional[int] = None
    follow_up_id: Optional[int] = None
    calendar_event_id: Optional[int] = None
    reminder_type: str
    title: str
    message: str
    remind_at_local: str
    timezone: str
    remind_at_utc: str
    status: str
    sent_at: Optional[str] = None
    completed_at: Optional[str] = None
    error_message: Optional[str] = None
    created_at: str
    updated_at: str


class ReminderListResponse(BaseModel):
    reminders: list[ReminderRecord]
    count: int


class ReminderSyncResponse(BaseModel):
    created: list[ReminderRecord]
    skipped_duplicates: int


class SchedulerRunResponse(BaseModel):
    checked_at_utc: str
    due_found: int
    sent: int
    failed: int
    missed_count: int
    notifications_created: int


class NotificationCreateRequest(BaseModel):
    notification_type: Literal[
        "upcoming_meeting",
        "task_deadline",
        "overdue_task",
        "follow_up",
        "meeting_update",
        "reminder",
        "system",
    ]
    title: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    user_id: Optional[int] = Field(default=None, gt=0)
    meeting_id: Optional[int] = Field(default=None, gt=0)
    language_code: Optional[str] = None


class NotificationRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    user_id: Optional[int] = None
    meeting_id: Optional[int] = None
    reminder_id: Optional[int] = None
    notification_type: str
    title: str
    message: str
    original_message: str
    language_code: str
    is_read: bool
    read_at: Optional[str] = None
    created_at: str


class NotificationListResponse(BaseModel):
    notifications: list[NotificationRecord]
    count: int
    unread_count: int


class UnreadCountResponse(BaseModel):
    unread_count: int


class NotificationReadAllResponse(BaseModel):
    updated_count: int
    unread_count: int


class TTSLanguageSupportItem(BaseModel):
    code: str
    name: str
    default_voice: str
    voices: list[str]


class TTSLanguagesResponse(BaseModel):
    provider: str
    supported: list[TTSLanguageSupportItem]
    supported_count: int


class TTSGenerateRequest(BaseModel):
    content_type: Literal[
        "transcript",
        "summary",
        "key_points",
        "decisions",
        "action_items",
        "follow_ups",
    ]
    target_language: Optional[str] = Field(default=None, min_length=2, max_length=5)
    user_id: Optional[int] = Field(default=None, gt=0)
    voice_name: Optional[str] = None
    rate: str = "+0%"
    pitch: str = "+0Hz"
    audio_format: Literal["mp3", "wav"] = "mp3"
    force_refresh: bool = False


class TTSAudioRecord(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: int
    meeting_id: int
    user_id: Optional[int] = None
    content_type: str
    language_code: str
    voice_name: str
    rate: str
    pitch: str
    audio_format: str
    provider: str
    content_hash: str
    size_bytes: int = 0
    duration_seconds: Optional[float] = None
    status: str
    error_message: Optional[str] = None
    cached: bool = False
    audio_url: Optional[str] = None
    created_at: str
    updated_at: str


class TTSAudioListResponse(BaseModel):
    audio_files: list[TTSAudioRecord]
    count: int


class AuthRegisterRequest(BaseModel):
    name: str = Field(..., min_length=1)
    email: str = Field(..., min_length=3)
    password: str = Field(..., min_length=8, max_length=72)
    confirm_password: Optional[str] = Field(default=None, min_length=8, max_length=72)
    preferred_language: str = Field(default="en", min_length=2, max_length=5)
    timezone: str = Field(default="UTC", min_length=1)
    mobile_number: Optional[str] = Field(default=None, max_length=24)


class AuthLoginRequest(BaseModel):
    email: str = Field(..., min_length=3)
    password: str = Field(..., min_length=1)
    remember_me: bool = False


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserRecord


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=3)


class GenericMessageResponse(BaseModel):
    message: str


class ForgotPasswordResponse(GenericMessageResponse):
    cooldown_seconds: int = 60
    retry_after_seconds: int = 60


class ResetPasswordValidateResponse(BaseModel):
    valid: bool = True
    message: str


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8, max_length=72)
    confirm_password: Optional[str] = Field(default=None, min_length=8, max_length=72)


class AccountPasswordSetRequest(BaseModel):
    new_password: str = Field(..., min_length=8, max_length=72)
    confirm_password: Optional[str] = Field(default=None, min_length=8, max_length=72)
    current_password: Optional[str] = None


class PasswordUpdateByCredentialsRequest(BaseModel):
    email: str = Field(..., min_length=3)
    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8, max_length=72)
    confirm_password: str = Field(..., min_length=8, max_length=72)


class AssistantChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: Optional[str] = Field(default=None, max_length=128)
    language: Optional[str] = Field(default=None, min_length=2, max_length=5)


class AssistantSourceItem(BaseModel):
    meeting_id: int
    meeting_title: str
    meeting_date: Optional[str] = None
    source_type: Literal[
        "summary",
        "transcript",
        "decision",
        "action_item",
        "follow_up",
        "translation",
        "suggestion",
    ]
    excerpt: Optional[str] = None


class AssistantChatResponse(BaseModel):
    answer: str
    conversation_id: str
    sources: list[AssistantSourceItem]
    model: str
    language: str


class AnalyticsMeetingReference(BaseModel):
    id: int
    title: str
    duration_seconds: float
    meeting_date: Optional[str] = None


class AnalyticsMeetingsStats(BaseModel):
    total: int = 0
    completed: int = 0
    processing: int = 0
    failed: int = 0
    total_duration_seconds: float = 0.0
    average_duration_seconds: float = 0.0
    longest_duration_seconds: float = 0.0
    shortest_duration_seconds: float = 0.0
    longest_meeting: Optional[AnalyticsMeetingReference] = None
    shortest_meeting: Optional[AnalyticsMeetingReference] = None


class AnalyticsActionItemsStats(BaseModel):
    total: int = 0
    completed: int = 0
    pending: int = 0
    in_progress: int = 0
    overdue: int = 0
    completion_percentage: float = 0.0


class AnalyticsCountStat(BaseModel):
    total: int = 0


class AnalyticsTrendPoint(BaseModel):
    period: str
    label: str
    count: int
    completed: int
    processing: int
    failed: int


class AnalyticsDurationTrendPoint(BaseModel):
    period: str
    date: str
    total_duration_seconds: float
    average_duration_seconds: float
    max_duration_seconds: float
    min_duration_seconds: float
    meeting_count: int


class AnalyticsActionStatusSlice(BaseModel):
    status: str
    count: int
    percentage: float


class AnalyticsBusiestDay(BaseModel):
    date: str
    count: int


class AnalyticsBusiestWeekday(BaseModel):
    weekday: int
    count: int


class AnalyticsMostActivePeriod(BaseModel):
    period: str
    label: str
    count: int


class AnalyticsTopActionMeeting(BaseModel):
    meeting_id: int
    title: str
    meeting_date: Optional[str] = None
    action_item_count: int
    completed_count: int


class AnalyticsInsights(BaseModel):
    busiest_day: Optional[AnalyticsBusiestDay] = None
    busiest_weekday: Optional[AnalyticsBusiestWeekday] = None
    most_active_period: Optional[AnalyticsMostActivePeriod] = None
    average_duration_seconds: float = 0.0
    total_decisions: int = 0
    total_follow_ups: int = 0
    action_completion_percentage: float = 0.0
    top_action_item_meetings: list[AnalyticsTopActionMeeting] = []


class AnalyticsOverviewResponse(BaseModel):
    meetings: AnalyticsMeetingsStats
    action_items: AnalyticsActionItemsStats
    decisions: AnalyticsCountStat
    follow_ups: AnalyticsCountStat
    meeting_trends: list[AnalyticsTrendPoint]
    daily_trends: list[AnalyticsTrendPoint]
    weekly_trends: list[AnalyticsTrendPoint]
    monthly_trends: list[AnalyticsTrendPoint]
    duration_trends: list[AnalyticsDurationTrendPoint]
    action_status_distribution: list[AnalyticsActionStatusSlice]
    insights: AnalyticsInsights
