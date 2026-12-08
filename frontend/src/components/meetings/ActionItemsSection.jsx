import { useEffect, useState } from 'react'
import { AlertCircle, Calendar, CheckSquare, Loader2, User } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useTranslation } from '../../hooks/useTranslation'
import { formatLocalizedNumber } from '../../i18n/formatters'
import { meetingService } from '../../services/meetingService'
import { parseApiError } from '../../utils/errorUtils'
import { getActionStatusMeta } from '../../utils/meetingUtils'
import { Card } from '../common/Card'
import { FormattedContent } from '../common/FormattedContent'
import { StatusBadge } from '../common/StatusBadge'

const ACTION_STATUS_OPTIONS = [
  { value: 'pending', labelKey: 'meetingDetails.actionStatus.pending' },
  { value: 'in progress', labelKey: 'meetingDetails.actionStatus.inProgress' },
  { value: 'completed', labelKey: 'meetingDetails.actionStatus.completed' },
]

export function ActionItemsSection({
  meetingId = null,
  meetingTitle = '',
  items: initialItems = null,
  loading: externalLoading = false,
  onItemUpdated,
}) {
  const { t, uiLanguage } = useTranslation()
  const [items, setItems] = useState(initialItems || [])
  const [loading, setLoading] = useState(initialItems === null ? true : externalLoading)
  const [error, setError] = useState('')
  const [updatingId, setUpdatingId] = useState(null)

  useEffect(() => {
    if (initialItems !== null) {
      setItems(initialItems)
      setLoading(externalLoading)
      return
    }

    let active = true
    async function fetchItems() {
      setLoading(true)
      setError('')
      try {
        const res = await meetingService.listActionItems(
          meetingId ? { meeting_id: meetingId } : {}
        )
        if (active) {
          setItems(res?.action_items || [])
        }
      } catch (err) {
        if (active) {
          setError(parseApiError(err, 'meetingDetails.actionItemLoadError').message)
        }
      } finally {
        if (active) setLoading(false)
      }
    }
    fetchItems()
    return () => {
      active = false
    }
  }, [meetingId, initialItems, externalLoading])

  const handleStatusChange = async (item, nextStatus) => {
    if (!nextStatus || nextStatus === item.status) return
    setUpdatingId(item.id)
    setError('')
    try {
      const updated = await meetingService.updateActionItem(item.id, {
        status: nextStatus,
      })
      setItems((prev) => prev.map((row) => (row.id === item.id ? { ...row, ...updated } : row)))
      onItemUpdated?.(updated)
    } catch (err) {
      setError(parseApiError(err, 'meetingDetails.actionItemUpdateError').message)
    } finally {
      setUpdatingId(null)
    }
  }

  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-cyan-400/30 bg-cyan-500/15 text-cyan-300">
            <CheckSquare className="h-4 w-4" aria-hidden="true" />
          </div>
          <div>
            <h3 className="font-display text-base font-semibold text-white">
              {t('meetingDetails.actionItemsTitle')}
            </h3>
            <p className="text-xs text-slate-400">
              {t('meetingDetails.actionItemsSubtitle', {
                count: formatLocalizedNumber(items.length, uiLanguage),
              })}
            </p>
          </div>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="mb-4 flex items-start gap-2 rounded-xl border border-rose-400/35 bg-rose-500/12 px-3.5 py-2.5 text-xs font-medium text-rose-200"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="space-y-3">
          {[1, 2].map((idx) => (
            <div key={idx} className="mm-shimmer h-20 rounded-xl" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-white/15 bg-white/[0.03] px-4 py-8 text-center">
          <p className="text-sm font-medium text-slate-200">
            {t('meetingDetails.noActionItemsTitle')}
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {t('meetingDetails.noActionItemsBody')}
          </p>
        </div>
      ) : (
        <ul className="space-y-3">
          {items.map((item) => {
            const statusMeta = getActionStatusMeta(item.status, t)
            const relatedMeetingTitle = item.meeting_title || meetingTitle
            const isUpdating = updatingId === item.id

            return (
              <li
                key={item.id}
                className="flex flex-col justify-between gap-3 rounded-xl border border-white/[0.08] bg-[#080E23]/80 p-4 transition-colors hover:border-white/15 sm:flex-row sm:items-center"
              >
                <div className="min-w-0 flex-1 space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge tone={statusMeta.tone}>{statusMeta.label}</StatusBadge>
                    {relatedMeetingTitle && (
                      <Link
                        to={`/meetings/${item.meeting_id}`}
                        className="truncate text-xs font-medium text-cyan-300 hover:underline"
                      >
                        {relatedMeetingTitle}
                      </Link>
                    )}
                  </div>

                  <div className="text-sm font-medium text-white">
                    <FormattedContent content={item.task} size="sm" />
                  </div>

                  <div className="flex flex-wrap items-center gap-4 text-xs text-slate-400">
                    <span className="inline-flex items-center gap-1.5">
                      <User className="h-3.5 w-3.5 text-indigo-300" aria-hidden="true" />
                      {item.assigned_to ? item.assigned_to : t('meetingDetails.unassigned')}
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <Calendar className="h-3.5 w-3.5 text-cyan-300" aria-hidden="true" />
                      {item.deadline ? item.deadline : t('meetingDetails.noDeadline')}
                    </span>
                  </div>
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  {isUpdating && (
                    <Loader2 className="h-4 w-4 animate-spin text-cyan-400" aria-hidden="true" />
                  )}
                  <select
                    id={`action-item-status-${item.id}`}
                    name={`action_item_status_${item.id}`}
                    aria-label={t('meetingDetails.updateStatusAria', { task: item.task })}
                    value={item.status}
                    disabled={isUpdating}
                    onChange={(e) => handleStatusChange(item, e.target.value)}
                    className="h-9 rounded-xl border border-white/12 bg-[#0C1430] px-3 text-xs font-medium text-slate-200 transition-colors hover:border-white/25 focus:border-cyan-400/70 focus:outline-none focus:ring-2 focus:ring-cyan-400/20 disabled:opacity-60"
                  >
                    {ACTION_STATUS_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value} className="bg-[#0B1228] text-slate-100">
                        {t(opt.labelKey)}
                      </option>
                    ))}
                  </select>
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </Card>
  )
}
