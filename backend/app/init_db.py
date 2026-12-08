
from app.database import get_connection


def _ensure_migrations(cursor):
    """Apply safe, idempotent schema migrations and indexes without altering existing data."""

    cursor.execute("PRAGMA table_info(meetings)")
    meeting_columns = {row["name"] for row in cursor.fetchall()}

    if "file_hash" not in meeting_columns:
        cursor.execute("ALTER TABLE meetings ADD COLUMN file_hash TEXT")
    if "uploaded_file_name" not in meeting_columns:
        cursor.execute("ALTER TABLE meetings ADD COLUMN uploaded_file_name TEXT")

    cursor.execute("PRAGMA table_info(users)")
    user_columns = {row["name"] for row in cursor.fetchall()}

    if "timezone" not in user_columns:
        cursor.execute("ALTER TABLE users ADD COLUMN timezone TEXT DEFAULT 'UTC'")
    if "password_hash" not in user_columns:
        cursor.execute("ALTER TABLE users ADD COLUMN password_hash TEXT")
    if "email_verified" not in user_columns:
        cursor.execute(
            "ALTER TABLE users ADD COLUMN email_verified INTEGER NOT NULL DEFAULT 1"
        )
    if "token_version" not in user_columns:
        cursor.execute(
            "ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0"
        )
    if "mobile_number" not in user_columns:
        cursor.execute("ALTER TABLE users ADD COLUMN mobile_number TEXT")
    if "mobile_verified" not in user_columns:
        cursor.execute(
            "ALTER TABLE users ADD COLUMN mobile_verified INTEGER NOT NULL DEFAULT 0"
        )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS password_reset_tokens (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            token_hash TEXT UNIQUE NOT NULL,
            expires_at DATETIME NOT NULL,
            used_at DATETIME,
            invalidated_at DATETIME,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS password_reset_cooldowns (
            email_hash TEXT PRIMARY KEY,
            last_requested_at DATETIME NOT NULL,
            cooldown_until DATETIME NOT NULL
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS mobile_otps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            mobile_number TEXT NOT NULL,
            purpose TEXT NOT NULL CHECK (purpose IN ('register_verify', 'password_reset', 'mobile_verify')),
            otp_hash TEXT NOT NULL,
            pending_payload_json TEXT,
            reset_token_hash TEXT,
            reset_token_expires_at DATETIME,
            expires_at DATETIME NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 5,
            resend_count INTEGER NOT NULL DEFAULT 0,
            last_sent_at DATETIME NOT NULL,
            consumed_at DATETIME,
            invalidated_at DATETIME,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS email_otps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            email TEXT NOT NULL,
            purpose TEXT NOT NULL CHECK (purpose IN ('register_verify', 'password_reset')),
            otp_hash TEXT NOT NULL,
            reset_token_hash TEXT,
            reset_token_expires_at DATETIME,
            expires_at DATETIME NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 5,
            resend_count INTEGER NOT NULL DEFAULT 0,
            last_sent_at DATETIME NOT NULL,
            consumed_at DATETIME,
            invalidated_at DATETIME,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS passkey_credentials (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            credential_id TEXT UNIQUE NOT NULL,
            public_key TEXT NOT NULL,
            sign_count INTEGER NOT NULL DEFAULT 0,
            transports TEXT,
            name TEXT NOT NULL DEFAULT 'Passkey',
            aaguid TEXT,
            device_type TEXT,
            backed_up INTEGER NOT NULL DEFAULT 0,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            last_used_at DATETIME,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    )

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS webauthn_challenges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            challenge_id TEXT UNIQUE NOT NULL,
            user_id INTEGER,
            purpose TEXT NOT NULL CHECK (
                purpose IN ('register_new', 'register_existing', 'login', 'login_discoverable')
            ),
            challenge_b64 TEXT NOT NULL,
            pending_name TEXT,
            pending_email TEXT,
            pending_language TEXT,
            pending_timezone TEXT,
            pending_passkey_name TEXT,
            pending_user_handle_b64 TEXT,
            expires_at DATETIME NOT NULL,
            consumed_at DATETIME,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    )

    # Migrate global file_hash index to per-user file_hash uniqueness so users remain isolated.
    cursor.execute("DROP INDEX IF EXISTS idx_meetings_file_hash")

    index_statements = [
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_lower ON users(LOWER(email))",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_mobile_number ON users(mobile_number) WHERE mobile_number IS NOT NULL AND TRIM(mobile_number) != ''",
        "CREATE INDEX IF NOT EXISTS idx_mobile_otps_mobile_purpose_id ON mobile_otps(mobile_number, purpose, id DESC)",
        "CREATE INDEX IF NOT EXISTS idx_mobile_otps_user_purpose ON mobile_otps(user_id, purpose)",
        "CREATE INDEX IF NOT EXISTS idx_meetings_user_id ON meetings(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_meetings_status ON meetings(status)",
        "CREATE INDEX IF NOT EXISTS idx_meetings_meeting_date ON meetings(meeting_date)",
        "CREATE INDEX IF NOT EXISTS idx_meetings_created_at ON meetings(created_at)",
        "CREATE INDEX IF NOT EXISTS idx_meetings_title ON meetings(title)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_meetings_user_file_hash ON meetings(COALESCE(user_id, 0), file_hash) WHERE file_hash IS NOT NULL",
        "CREATE INDEX IF NOT EXISTS idx_uploaded_files_user_id ON uploaded_files(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_transcripts_meeting_id ON transcripts(meeting_id)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_transcripts_meeting_lang ON transcripts(meeting_id, language_code)",
        "CREATE INDEX IF NOT EXISTS idx_summaries_meeting_id ON summaries(meeting_id)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_summaries_meeting_lang ON summaries(meeting_id, language_code)",
        "CREATE INDEX IF NOT EXISTS idx_action_items_meeting_id ON action_items(meeting_id)",
        "CREATE INDEX IF NOT EXISTS idx_action_items_status ON action_items(status)",
        "CREATE INDEX IF NOT EXISTS idx_action_items_assigned_to ON action_items(assigned_to)",
        "CREATE INDEX IF NOT EXISTS idx_decisions_meeting_id ON decisions(meeting_id)",
        "CREATE INDEX IF NOT EXISTS idx_follow_ups_meeting_id ON follow_ups(meeting_id)",
        "CREATE INDEX IF NOT EXISTS idx_processing_jobs_status ON processing_jobs(status)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_meeting_translations_meeting_lang ON meeting_translations(meeting_id, language_code)",
        "CREATE INDEX IF NOT EXISTS idx_meeting_translations_meeting_id ON meeting_translations(meeting_id)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_translation_cache_lookup ON translation_cache(content_hash, target_language)",
        "CREATE INDEX IF NOT EXISTS idx_calendar_events_user_id ON calendar_events(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_calendar_events_meeting_id ON calendar_events(meeting_id)",
        "CREATE INDEX IF NOT EXISTS idx_calendar_events_date ON calendar_events(event_date)",
        "CREATE INDEX IF NOT EXISTS idx_calendar_events_start_utc ON calendar_events(start_at_utc)",
        "CREATE INDEX IF NOT EXISTS idx_calendar_events_status ON calendar_events(status)",
        "CREATE INDEX IF NOT EXISTS idx_meeting_suggestions_meeting_id ON meeting_suggestions(meeting_id)",
        "CREATE INDEX IF NOT EXISTS idx_meeting_suggestions_status ON meeting_suggestions(approval_status)",
        "CREATE INDEX IF NOT EXISTS idx_reminders_user_id ON reminders(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_reminders_meeting_id ON reminders(meeting_id)",
        "CREATE INDEX IF NOT EXISTS idx_reminders_status ON reminders(status)",
        "CREATE INDEX IF NOT EXISTS idx_reminders_remind_utc ON reminders(remind_at_utc)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_reminders_dedup ON reminders(dedup_key) WHERE dedup_key IS NOT NULL",
        "CREATE INDEX IF NOT EXISTS idx_notifications_user_id ON notifications(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_notifications_is_read ON notifications(is_read)",
        "CREATE INDEX IF NOT EXISTS idx_notifications_created_at ON notifications(created_at)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_reminder_id ON notifications(reminder_id) WHERE reminder_id IS NOT NULL",
        "CREATE INDEX IF NOT EXISTS idx_tts_meeting_id ON tts_audio_files(meeting_id)",
        "CREATE INDEX IF NOT EXISTS idx_tts_status ON tts_audio_files(status)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_tts_cache_key ON tts_audio_files(meeting_id, content_type, language_code, content_hash)",
        "CREATE INDEX IF NOT EXISTS idx_email_otps_email_purpose_id ON email_otps(email, purpose, id DESC)",
        "CREATE INDEX IF NOT EXISTS idx_email_otps_user_purpose ON email_otps(user_id, purpose)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_passkey_credentials_cred_id ON passkey_credentials(credential_id)",
        "CREATE INDEX IF NOT EXISTS idx_passkey_credentials_user_id ON passkey_credentials(user_id)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_webauthn_challenges_challenge_id ON webauthn_challenges(challenge_id)",
        "CREATE INDEX IF NOT EXISTS idx_webauthn_challenges_expires ON webauthn_challenges(expires_at)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_password_reset_tokens_hash ON password_reset_tokens(token_hash)",
        "CREATE INDEX IF NOT EXISTS idx_password_reset_tokens_user_id ON password_reset_tokens(user_id)",
        "CREATE INDEX IF NOT EXISTS idx_password_reset_cooldowns_until ON password_reset_cooldowns(cooldown_until)",
    ]

    for statement in index_statements:
        cursor.execute(statement)


def create_tables():
    connection = get_connection()

    try:
        cursor = connection.cursor()

        # 1. Users table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL CHECK (LENGTH(TRIM(name)) > 0),
                email TEXT UNIQUE NOT NULL CHECK (LENGTH(TRIM(email)) > 0),
                preferred_language TEXT DEFAULT 'en',
                timezone TEXT DEFAULT 'UTC',
                password_hash TEXT,
                email_verified INTEGER NOT NULL DEFAULT 0,
                mobile_number TEXT,
                mobile_verified INTEGER NOT NULL DEFAULT 0,
                token_version INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 2. Meetings table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS meetings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                title TEXT NOT NULL CHECK (LENGTH(TRIM(title)) > 0),
                meeting_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'processing' CHECK (status IN ('processing', 'completed', 'failed')),
                file_hash TEXT,
                uploaded_file_name TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # 2b. Uploaded files ownership tracking table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS uploaded_files (
                upload_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                file_name TEXT NOT NULL,
                original_filename TEXT,
                file_hash TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)

        # 3. Transcripts table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS transcripts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                original_transcript TEXT,
                translated_transcript TEXT,
                language_code TEXT DEFAULT 'en',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (meeting_id) REFERENCES meetings(id)
                    ON DELETE CASCADE
            )
        """)

        # 4. Summaries table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS summaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                original_summary TEXT,
                translated_summary TEXT,
                language_code TEXT DEFAULT 'en',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (meeting_id) REFERENCES meetings(id)
                    ON DELETE CASCADE
            )
        """)

        # 5. Action items table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS action_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                task TEXT NOT NULL CHECK (LENGTH(TRIM(task)) > 0),
                assigned_to TEXT,
                deadline TEXT,
                status TEXT DEFAULT 'pending' CHECK (status IN ('pending', 'in progress', 'completed')),
                FOREIGN KEY (meeting_id) REFERENCES meetings(id)
                    ON DELETE CASCADE
            )
        """)

        # 6. Decisions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS decisions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                decision TEXT NOT NULL CHECK (LENGTH(TRIM(decision)) > 0),
                FOREIGN KEY (meeting_id) REFERENCES meetings(id)
                    ON DELETE CASCADE
            )
        """)

        # 7. Follow-ups table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS follow_ups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                description TEXT NOT NULL CHECK (LENGTH(TRIM(description)) > 0),
                follow_up_date TEXT,
                FOREIGN KEY (meeting_id) REFERENCES meetings(id)
                    ON DELETE CASCADE
            )
        """)

        # 8. Processing jobs table for persistent audio pipeline progress
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS processing_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER UNIQUE NOT NULL,
                stage TEXT NOT NULL DEFAULT 'queued',
                status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'processing', 'completed', 'failed')),
                total_chunks INTEGER NOT NULL DEFAULT 0,
                completed_chunks INTEGER NOT NULL DEFAULT 0,
                failed_chunks INTEGER NOT NULL DEFAULT 0,
                progress_percentage REAL NOT NULL DEFAULT 0.0,
                audio_format TEXT,
                duration_seconds REAL,
                error_message TEXT,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (meeting_id) REFERENCES meetings(id)
                    ON DELETE CASCADE
            )
        """)

        # 9. Meeting translations table (stores per-language translations separately from originals)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS meeting_translations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                language_code TEXT NOT NULL,
                translated_transcript TEXT,
                translated_summary TEXT,
                translated_key_points_json TEXT NOT NULL DEFAULT '[]',
                translated_action_items_json TEXT NOT NULL DEFAULT '[]',
                translated_decisions_json TEXT NOT NULL DEFAULT '[]',
                translated_follow_ups_json TEXT NOT NULL DEFAULT '[]',
                source_hash TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (meeting_id) REFERENCES meetings(id)
                    ON DELETE CASCADE
            )
        """)

        # 10. Persistent translation cache table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS translation_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content_hash TEXT NOT NULL,
                target_language TEXT NOT NULL,
                source_text TEXT NOT NULL,
                translated_text TEXT NOT NULL,
                model_name TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 11. Calendar events table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS calendar_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                meeting_id INTEGER,
                title TEXT NOT NULL CHECK (LENGTH(TRIM(title)) > 0),
                description TEXT,
                event_date TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                timezone TEXT NOT NULL DEFAULT 'UTC',
                start_at_utc TEXT NOT NULL,
                end_at_utc TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'confirmed' CHECK (status IN ('confirmed', 'tentative', 'cancelled')),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (meeting_id) REFERENCES meetings(id) ON DELETE SET NULL
            )
        """)

        # 12. AI next-meeting suggestions table (requires user confirmation before calendar creation)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS meeting_suggestions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                user_id INTEGER,
                title TEXT NOT NULL CHECK (LENGTH(TRIM(title)) > 0),
                suggested_date TEXT,
                suggested_time TEXT,
                reason TEXT,
                is_confirmed_in_transcript INTEGER NOT NULL DEFAULT 0 CHECK (is_confirmed_in_transcript IN (0, 1)),
                approval_status TEXT NOT NULL DEFAULT 'pending' CHECK (approval_status IN ('pending', 'confirmed', 'rejected')),
                calendar_event_id INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (meeting_id) REFERENCES meetings(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (calendar_event_id) REFERENCES calendar_events(id) ON DELETE SET NULL
            )
        """)

        # 13. Persistent reminders table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                meeting_id INTEGER,
                action_item_id INTEGER,
                follow_up_id INTEGER,
                calendar_event_id INTEGER,
                reminder_type TEXT NOT NULL CHECK (
                    reminder_type IN (
                        'upcoming_meeting',
                        'action_item',
                        'task_deadline',
                        'overdue_task',
                        'follow_up',
                        'next_meeting',
                        'custom'
                    )
                ),
                title TEXT NOT NULL CHECK (LENGTH(TRIM(title)) > 0),
                message TEXT NOT NULL,
                remind_at_local TEXT NOT NULL,
                timezone TEXT NOT NULL DEFAULT 'UTC',
                remind_at_utc TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'sent', 'completed', 'failed')),
                dedup_key TEXT,
                sent_at TEXT,
                completed_at TEXT,
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (meeting_id) REFERENCES meetings(id) ON DELETE CASCADE,
                FOREIGN KEY (action_item_id) REFERENCES action_items(id) ON DELETE CASCADE,
                FOREIGN KEY (follow_up_id) REFERENCES follow_ups(id) ON DELETE CASCADE,
                FOREIGN KEY (calendar_event_id) REFERENCES calendar_events(id) ON DELETE CASCADE
            )
        """)

        # 14. In-app notifications table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                meeting_id INTEGER,
                reminder_id INTEGER,
                notification_type TEXT NOT NULL CHECK (
                    notification_type IN (
                        'upcoming_meeting',
                        'task_deadline',
                        'overdue_task',
                        'follow_up',
                        'meeting_update',
                        'reminder',
                        'system'
                    )
                ),
                title TEXT NOT NULL CHECK (LENGTH(TRIM(title)) > 0),
                message TEXT NOT NULL CHECK (LENGTH(TRIM(message)) > 0),
                original_message TEXT NOT NULL,
                language_code TEXT NOT NULL DEFAULT 'en',
                is_read INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
                read_at TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (meeting_id) REFERENCES meetings(id) ON DELETE CASCADE,
                FOREIGN KEY (reminder_id) REFERENCES reminders(id) ON DELETE CASCADE
            )
        """)

        # 15. Generated TTS audio metadata and cache table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tts_audio_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                meeting_id INTEGER NOT NULL,
                user_id INTEGER,
                content_type TEXT NOT NULL CHECK (
                    content_type IN (
                        'transcript',
                        'summary',
                        'key_points',
                        'decisions',
                        'action_items',
                        'follow_ups'
                    )
                ),
                language_code TEXT NOT NULL,
                voice_name TEXT NOT NULL,
                rate TEXT NOT NULL DEFAULT '+0%',
                pitch TEXT NOT NULL DEFAULT '+0Hz',
                audio_format TEXT NOT NULL CHECK (audio_format IN ('mp3', 'wav')),
                provider TEXT NOT NULL DEFAULT 'edge-tts',
                content_hash TEXT NOT NULL,
                file_name TEXT NOT NULL,
                size_bytes INTEGER NOT NULL DEFAULT 0,
                duration_seconds REAL,
                status TEXT NOT NULL DEFAULT 'pending' CHECK (
                    status IN ('pending', 'processing', 'completed', 'failed')
                ),
                error_message TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (meeting_id) REFERENCES meetings(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            )
        """)

        _ensure_migrations(cursor)

        connection.commit()
        print("All database tables created successfully!")

    except Exception as error:
        connection.rollback()
        print("Database table creation failed:", error)
        raise

    finally:
        connection.close()


if __name__ == "__main__":
    create_tables()
