import { useCallback, useEffect, useMemo, useState } from 'react'
import { AlarmPlus, AlertCircle, Bell, Globe } from 'lucide-react'
import { Button } from '../components/common/Button'
import { Card } from '../components/common/Card'
import { ConfirmDialog } from '../components/common/ConfirmDialog'
import { StatusBadge } from '../components/common/StatusBadge'
import {
  FollowUpsSection,
  NotificationCenterSection,
  ReminderModal,
  RemindersSection,
} from '../components/notifications'
import { useNotifications } from '../context/NotificationContext'
import { useAuth } from '../hooks/useAuth'
import { useTranslation } from '../hooks/useTranslation'
import { formatLocalizedNumber } from '../i18n/formatters'
import { languageService } from '../services/languageService'
import { meetingService } from '../services/meetingService'
import { notificationService } from '../services/notificationService'
import {
  getSupportedTimezones,
  getTodayInTimezone,
  parseIsoDateParts,
} from '../utils/calendarUtils'
import { parseApiError } from '../utils/errorUtils'

export default function Notifications({ initialSection = 'notifications' }) {
  const { user, isAuthenticated, syncUser } = useAuth()
  const { t, uiLanguage } = useTranslation()
  const { unreadCount: contextUnreadCount, refreshUnreadCount, syncUnreadCount } = useNotifications()
  const userTimezone = user?.timezone || 'UTC'

  const todayDate = useMemo(() => getTodayInTimezone(userTimezone), [userTimezone])
  const timezoneOptions = useMemo(() => getSupportedTimezones(userTimezone), [userTimezone])

  const [timezoneSaving, setTimezoneSaving] = useState(false)
  const [timezoneNotice, setTimezoneNotice] = useState('')
  const [timezoneError, setTimezoneError] = useState('')

  const [notifFilter, setNotifFilter] = useState('all')
  const [notifications, setNotifications] = useState([])
  const [notifLoading, setNotifLoading] = useState(() => isAuthenticated)
  const [notifError, setNotifError] = useState('')
  const [busyNotifId, setBusyNotifId] = useState(null)
  const [markingAll, setMarkingAll] = useState(false)

  const [reminderStatusFilter, setReminderStatusFilter] = useState('all')
  const [reminders, setReminders] = useState([])
  const [remindersLoading, setRemindersLoading] = useState(() => isAuthenticated)
  const [remindersError, setRemindersError] = useState('')
  const [reminderFeedback, setReminderFeedback] = useState('')
  const [busyReminderId, setBusyReminderId] = useState(null)
  const [syncingReminders, setSyncingReminders] = useState(false)
  const [processingDue, setProcessingDue] = useState(false)

  const [modalOpen, setModalOpen] = useState(false)
  const [modalMode, setModalMode] = useState('create')
  const [editingReminder, setEditingReminder] = useState(null)
  const [prefillReminder, setPrefillReminder] = useState(null)
  const [modalSubmitting, setModalSubmitting] = useState(false)
  const [modalError, setModalError] = useState('')

  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deletingReminder, setDeletingReminder] = useState(false)
  const [deleteError, setDeleteError] = useState('')

  const [meetings, setMeetings] = useState([])
  const [followUps, setFollowUps] = useState([])
  const [followUpsLoading, setFollowUpsLoading] = useState(() => isAuthenticated)
  const [followUpsError, setFollowUpsError] = useState('')

  const [authActionError, setAuthActionError] = useState('')
  const unreadCount = isAuthenticated ? contextUnreadCount : 0

  const loadNotifications = useCallback(async () => {
    if (!isAuthenticated) {
      setNotifications([])
      setNotifError('')
      setNotifLoading(false)
      return
    }
    setNotifLoading(true)
    setNotifError('')
    try {
      const params = {}
      if (notifFilter === 'unread') params.is_read = false
      if (notifFilter === 'read') params.is_read = true
      const res = await notificationService.listNotifications(params)
      setNotifications(res?.notifications || [])
      if (typeof res?.unread_count === 'number') {
        syncUnreadCount(res.unread_count)
      }
    } catch (err) {
      setNotifError(parseApiError(err, 'notifications.loadNotificationsError').message)
    } finally {
      setNotifLoading(false)
    }
  }, [isAuthenticated, notifFilter, syncUnreadCount])

  useEffect(() => {
    loadNotifications()
  }, [loadNotifications])

  const loadReminders = useCallback(async () => {
    if (!isAuthenticated) {
      setReminders([])
      setRemindersError('')
      setRemindersLoading(false)
      return
    }
    setRemindersLoading(true)
    setRemindersError('')
    try {
      const params = {}
      if (reminderStatusFilter !== 'all') {
        params.status = reminderStatusFilter
      }
      const res = await notificationService.listReminders(params)
      setReminders(res?.reminders || [])
    } catch (err) {
      setRemindersError(parseApiError(err, 'notifications.loadRemindersError').message)
    } finally {
      setRemindersLoading(false)
    }
  }, [isAuthenticated, reminderStatusFilter])

  useEffect(() => {
    loadReminders()
  }, [loadReminders])

  const loadMeetingsAndFollowUps = useCallback(async () => {
    if (!isAuthenticated) {
      setMeetings([])
      setFollowUps([])
      setFollowUpsError('')
      setFollowUpsLoading(false)
      return
    }
    setFollowUpsLoading(true)
    setFollowUpsError('')
    try {
      const [listRes, followUpsRes] = await Promise.all([
        meetingService.listMeetings(),
        meetingService.listFollowUps(),
      ])
      setMeetings(listRes?.meetings || [])
      setFollowUps(followUpsRes?.follow_ups || [])
    } catch (err) {
      setFollowUpsError(parseApiError(err, 'notifications.loadFollowUpsError').message)
    } finally {
      setFollowUpsLoading(false)
    }
  }, [isAuthenticated])

  useEffect(() => {
    loadMeetingsAndFollowUps()
  }, [loadMeetingsAndFollowUps])

  const requireLogin = useCallback(() => {
    setAuthActionError(t('notifications.loginRequired'))
  }, [t])

  const handleTimezoneChange = async (event) => {
    if (!isAuthenticated) {
      requireLogin()
      return
    }
    const nextTimezone = event.target.value
    if (!user?.id || !nextTimezone || nextTimezone === userTimezone) return

    setTimezoneSaving(true)
    setTimezoneError('')
    setTimezoneNotice('')
    try {
      const updatedUser = await languageService.updateUserTimezone(user.id, nextTimezone)
      if (updatedUser) {
        syncUser(updatedUser)
      }
      setTimezoneNotice(t('notifications.timezoneUpdated', { timezone: nextTimezone }))
    } catch (err) {
      setTimezoneError(parseApiError(err, 'notifications.timezoneError').message)
    } finally {
      setTimezoneSaving(false)
    }
  }

  const handleMarkRead = async (notificationId) => {
    if (!isAuthenticated) {
      requireLogin()
      return
    }
    setBusyNotifId(notificationId)
    setNotifError('')
    try {
      await notificationService.markAsRead(notificationId)
      await Promise.all([loadNotifications(), refreshUnreadCount({ force: true })])
    } catch (err) {
      setNotifError(parseApiError(err, 'notifications.markReadError').message)
    } finally {
      setBusyNotifId(null)
    }
  }

  const handleMarkUnread = async (notificationId) => {
    if (!isAuthenticated) {
      requireLogin()
      return
    }
    setBusyNotifId(notificationId)
    setNotifError('')
    try {
      await notificationService.markAsUnread(notificationId)
      await Promise.all([loadNotifications(), refreshUnreadCount({ force: true })])
    } catch (err) {
      setNotifError(parseApiError(err, 'notifications.markUnreadError').message)
    } finally {
      setBusyNotifId(null)
    }
  }

  const handleMarkAllRead = async () => {
    if (!isAuthenticated) {
      requireLogin()
      return
    }
    setMarkingAll(true)
    setNotifError('')
    try {
      const res = await notificationService.markAllAsRead()
      syncUnreadCount(typeof res?.unread_count === 'number' ? res.unread_count : 0)
      await Promise.all([loadNotifications(), refreshUnreadCount({ force: true })])
    } catch (err) {
      setNotifError(parseApiError(err, 'notifications.markAllError').message)
    } finally {
      setMarkingAll(false)
    }
  }

  const openCreateReminderModal = (prefill = null) => {
    if (!isAuthenticated) {
      requireLogin()
      return
    }
    setModalMode('create')
    setEditingReminder(null)
    setPrefillReminder(prefill)
    setModalError('')
    setModalOpen(true)
  }

  const openEditReminderModal = (reminder) => {
    if (!isAuthenticated) {
      requireLogin()
      return
    }
    setModalMode('edit')
    setEditingReminder(reminder)
    setPrefillReminder(null)
    setModalError('')
    setModalOpen(true)
  }

  const handleCreateReminderFromFollowUp = (fu) => {
    const validDate = parseIsoDateParts(fu.follow_up_date) ? fu.follow_up_date : todayDate
    const meetingLabel = fu.meeting_title || t('common.meetingNumber', { id: fu.meeting_id })
    openCreateReminderModal({
      reminder_type: 'follow_up',
      title: t('notifications.followUps.prefillTitle', {
        snippet: fu.description.slice(0, 60),
      }),
      message: t('notifications.followUps.prefillMessage', {
        meeting: meetingLabel,
        description: fu.description,
      }),
      remind_date: validDate,
      remind_time: '09:00',
      timezone: userTimezone,
      meeting_id: fu.meeting_id,
      follow_up_id: fu.id,
    })
  }

  const handleSubmitReminderModal = async (payload) => {
    setModalSubmitting(true)
    setModalError('')
    setReminderFeedback('')
    try {
      if (modalMode === 'edit' && editingReminder) {
        await notificationService.updateReminder(editingReminder.id, payload)
        setReminderFeedback(t('notifications.reminderUpdated'))
      } else {
        await notificationService.createReminder(payload)
        setReminderFeedback(t('notifications.reminderCreated'))
      }
      setModalOpen(false)
      setEditingReminder(null)
      setPrefillReminder(null)
      await loadReminders()
    } catch (err) {
      setModalError(parseApiError(err, 'notifications.reminderSaveError').message)
    } finally {
      setModalSubmitting(false)
    }
  }

  const handleCompleteReminder = async (reminderId) => {
    if (!isAuthenticated) {
      requireLogin()
      return
    }
    setBusyReminderId(reminderId)
    setRemindersError('')
    setReminderFeedback('')
    try {
      await notificationService.completeReminder(reminderId)
      setReminderFeedback(t('notifications.reminderCompleted'))
      await loadReminders()
    } catch (err) {
      setRemindersError(parseApiError(err, 'notifications.reminderCompleteError').message)
    } finally {
      setBusyReminderId(null)
    }
  }

  const handleConfirmDeleteReminder = async () => {
    if (!deleteTarget) return
    setDeletingReminder(true)
    setDeleteError('')
    setReminderFeedback('')
    try {
      await notificationService.deleteReminder(deleteTarget.id)
      setDeleteTarget(null)
      setReminderFeedback(t('notifications.reminderDeleted'))
      await loadReminders()
    } catch (err) {
      setDeleteError(parseApiError(err, 'notifications.reminderDeleteError').message)
    } finally {
      setDeletingReminder(false)
    }
  }

  const handleSyncMeetingReminders = async (meetingId) => {
    if (!isAuthenticated) {
      requireLogin()
      return
    }
    setSyncingReminders(true)
    setRemindersError('')
    setReminderFeedback('')
    try {
      const res = await notificationService.syncMeetingReminders(meetingId, userTimezone)
      const createdCount = res?.created?.length ?? 0
      const skippedCount = res?.skipped_duplicates ?? 0
      setReminderFeedback(
        t('notifications.syncSuccess', {
          id: meetingId,
          created: formatLocalizedNumber(createdCount, uiLanguage),
          skipped: formatLocalizedNumber(skippedCount, uiLanguage),
        })
      )
      await loadReminders()
    } catch (err) {
      setRemindersError(parseApiError(err, 'notifications.syncError').message)
    } finally {
      setSyncingReminders(false)
    }
  }

  const handleProcessDueReminders = async () => {
    if (!isAuthenticated) {
      requireLogin()
      return
    }
    setProcessingDue(true)
    setRemindersError('')
    setReminderFeedback('')
    try {
      const res = await notificationService.processDueReminders(true)
      const sent = res?.sent ?? 0
      const createdNotifs = res?.notifications_created ?? 0
      setReminderFeedback(
        t('notifications.dueProcessed', {
          sent: formatLocalizedNumber(sent, uiLanguage),
          created: formatLocalizedNumber(createdNotifs, uiLanguage),
        })
      )
      await Promise.all([
        loadReminders(),
        loadNotifications(),
        refreshUnreadCount({ force: true }),
      ])
    } catch (err) {
      setRemindersError(parseApiError(err, 'notifications.dueError').message)
    } finally {
      setProcessingDue(false)
    }
  }

  const notificationCenterNode = (
    <NotificationCenterSection
      notifications={notifications}
      unreadCount={unreadCount}
      filter={notifFilter}
      userTimezone={userTimezone}
      loading={notifLoading}
      markingAll={markingAll}
      busyNotificationId={busyNotifId}
      error={notifError}
      onChangeFilter={setNotifFilter}
      onRefresh={loadNotifications}
      onMarkRead={handleMarkRead}
      onMarkUnread={handleMarkUnread}
      onMarkAllRead={handleMarkAllRead}
    />
  )

  const remindersNode = (
    <RemindersSection
      reminders={reminders}
      meetings={meetings}
      statusFilter={reminderStatusFilter}
      userTimezone={userTimezone}
      loading={remindersLoading}
      syncing={syncingReminders}
      processingDue={processingDue}
      busyReminderId={busyReminderId}
      error={remindersError}
      actionFeedback={reminderFeedback}
      onChangeStatusFilter={setReminderStatusFilter}
      onRefresh={loadReminders}
      onCreateClick={() => openCreateReminderModal(null)}
      onEditClick={openEditReminderModal}
      onCompleteReminder={handleCompleteReminder}
      onDeleteClick={(rem) => {
        if (!isAuthenticated) {
          requireLogin()
          return
        }
        setDeleteError('')
        setDeleteTarget(rem)
      }}
      onSyncMeeting={handleSyncMeetingReminders}
      onProcessDue={handleProcessDueReminders}
    />
  )

  return (
    <div className="space-y-6">
      {/* Header & Timezone Bar */}
      <Card variant="featured" padding="p-5">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
          <div>
            <div className="flex flex-wrap items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-indigo-400/30 bg-indigo-500/15 text-indigo-300">
                <Bell className="h-5 w-5" />
              </div>
              <h2 className="font-display text-xl font-bold tracking-tight text-white sm:text-2xl">
                {t('notifications.title')}
              </h2>
              <StatusBadge tone={unreadCount > 0 ? 'blue' : 'slate'} dot>
                {t('notifications.unreadBadge', {
                  count: formatLocalizedNumber(unreadCount, uiLanguage),
                })}
              </StatusBadge>
            </div>
            <p className="mt-1.5 text-sm text-slate-400">
              {t('notifications.subtitle')}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2 rounded-xl border border-white/12 bg-white/[0.05] px-3 py-1.5">
              <Globe className="h-4 w-4 text-cyan-400" />
              <label
                htmlFor="notifications-user-timezone"
                className="text-xs font-medium text-slate-300"
              >
                {t('notifications.timezoneLabel')}
              </label>
              <select
                id="notifications-user-timezone"
                value={userTimezone}
                onChange={handleTimezoneChange}
                disabled={timezoneSaving}
                className="rounded-lg border border-white/12 bg-[#0B1228] px-2 py-1 text-xs font-medium text-slate-100 focus:border-cyan-400/70 focus:outline-none"
              >
                {timezoneOptions.map((tz) => (
                  <option key={tz} value={tz} className="bg-[#0B1228] text-slate-100">
                    {tz}
                  </option>
                ))}
              </select>
            </div>

            <Button type="button" onClick={() => openCreateReminderModal(null)}>
              <AlarmPlus className="h-4 w-4" />
              {t('notifications.newReminder')}
            </Button>
          </div>
        </div>
      </Card>

      {timezoneNotice && (
        <div className="rounded-xl border border-emerald-400/35 bg-emerald-500/12 px-4 py-2.5 text-xs font-medium text-emerald-200">
          {timezoneNotice}
        </div>
      )}

      {(authActionError || timezoneError) && (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-rose-400/35 bg-rose-500/12 px-4 py-3 text-sm text-rose-200">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" />
          <span>{authActionError || timezoneError}</span>
        </div>
      )}

      {initialSection === 'reminders' ? (
        <>
          {remindersNode}
          {notificationCenterNode}
        </>
      ) : (
        <>
          {notificationCenterNode}
          {remindersNode}
        </>
      )}

      {/* Meeting Follow-Ups */}
      <FollowUpsSection
        followUps={followUps}
        loading={followUpsLoading}
        error={followUpsError}
        onRefresh={loadMeetingsAndFollowUps}
        onCreateReminderForFollowUp={handleCreateReminderFromFollowUp}
      />

      {/* Create / Edit Reminder Modal */}
      <ReminderModal
        open={modalOpen}
        mode={modalMode}
        initialReminder={editingReminder}
        prefillData={prefillReminder}
        defaultDate={todayDate}
        defaultTimezone={userTimezone}
        meetings={meetings}
        submitting={modalSubmitting}
        apiError={modalError}
        onClose={() => {
          if (!modalSubmitting) {
            setModalOpen(false)
            setEditingReminder(null)
            setPrefillReminder(null)
          }
        }}
        onSubmit={handleSubmitReminderModal}
      />

      {/* Delete Reminder Confirm Dialog */}
      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title={t('notifications.reminders.deleteTitle')}
        description={
          deleteTarget
            ? t('notifications.reminders.deleteDescription', {
                title: deleteTarget.title,
                remindAt: deleteTarget.remind_at_local,
                timezone: deleteTarget.timezone,
              })
            : ''
        }
        confirmLabel={t('notifications.reminders.deleteConfirm')}
        loading={deletingReminder}
        error={deleteError}
        onConfirm={handleConfirmDeleteReminder}
        onCancel={() => {
          if (!deletingReminder) {
            setDeleteTarget(null)
            setDeleteError('')
          }
        }}
      />
    </div>
  )
}
