import { useState } from 'react'
import { Check, Download } from 'lucide-react'
import { useLanguage } from '../../context/LanguageContext'
import { Button } from '../common/Button'
import { downloadMeetingSummaryPdf } from '../../utils/summaryPdfGenerator'

export function DownloadSummaryPdfButton({
  meeting,
  summaryText,
  parsedSummary,
  actionItems = [],
  decisions = [],
  followUps = [],
  languageLabel = '',
  durationSeconds = null,
  onSuccess,
  onError,
  size = 'sm',
}) {
  const { uiLanguage, t } = useLanguage()
  const [downloading, setDownloading] = useState(false)
  const [downloaded, setDownloaded] = useState(false)

  const hasValidSummary = Boolean(typeof summaryText === 'string' && summaryText.trim())
  if (!hasValidSummary) {
    return null
  }

  const handleDownload = async () => {
    if (downloading || !hasValidSummary) return
    setDownloading(true)
    setDownloaded(false)
    onError?.('')

    try {
      const filename = await downloadMeetingSummaryPdf({
        meeting,
        summaryText,
        parsedSummary,
        actionItems,
        decisions,
        followUps,
        languageLabel,
        durationSeconds,
        uiLanguage,
        t,
      })
      setDownloaded(true)
      onSuccess?.(filename)
      window.setTimeout(() => setDownloaded(false), 2500)
    } catch (err) {
      onError?.(err?.message || t('meetingDetails.pdf.errorFallback'))
    } finally {
      setDownloading(false)
    }
  }

  return (
    <Button
      type="button"
      variant="primary"
      size={size}
      disabled={downloading || !hasValidSummary}
      loading={downloading}
      onClick={handleDownload}
      aria-label={t('meetingDetails.pdf.downloadAria')}
      className="shadow-md shadow-indigo-500/20"
    >
      {downloading ? (
        <span>{t('meetingDetails.pdf.generating')}</span>
      ) : downloaded ? (
        <>
          <Check className="h-3.5 w-3.5 text-emerald-200" aria-hidden="true" />
          <span>{t('meetingDetails.pdf.downloadedShort')}</span>
        </>
      ) : (
        <>
          <Download className="h-3.5 w-3.5" aria-hidden="true" />
          <span>{t('meetingDetails.pdf.downloadButton')}</span>
        </>
      )}
    </Button>
  )
}
