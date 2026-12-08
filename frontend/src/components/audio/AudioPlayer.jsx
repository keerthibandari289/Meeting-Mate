import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  Pause,
  Play,
  RotateCcw,
  RotateCw,
  Square,
  Volume2,
  VolumeX,
} from 'lucide-react'
import { useTranslation } from '../../hooks/useTranslation'
import { formatLocalizedNumber } from '../../i18n/formatters'

// Module-level coordinator preventing multiple AudioPlayer instances from playing simultaneously.
let activeAudioElement = null

const SPEED_OPTIONS = [0.75, 1, 1.25, 1.5, 2]

// Aesthetic deterministic waveform heights (%) for interactive audio scrub visualization
const WAVEFORM_BARS = [
  28, 46, 68, 52, 84, 62, 38, 74, 92, 58, 44, 78,
  88, 50, 34, 66, 94, 72, 48, 82, 60, 40, 76, 90,
  54, 42, 70, 86, 62, 36, 64, 78, 50, 44, 60, 32,
]

export function formatPlaybackTime(seconds) {
  if (typeof seconds !== 'number' || !Number.isFinite(seconds) || seconds < 0) {
    return '0:00'
  }
  const total = Math.floor(seconds)
  const mins = Math.floor(total / 60)
  const secs = total % 60
  return `${mins}:${secs < 10 ? '0' : ''}${secs}`
}

export function calculateSeekTime(clientX, rectLeft, rectWidth, totalDuration) {
  if (!rectWidth || rectWidth <= 0 || !Number.isFinite(totalDuration) || totalDuration <= 0) {
    return 0
  }
  const ratio = Math.max(0, Math.min(1, (clientX - rectLeft) / rectWidth))
  return ratio * totalDuration
}

export function AudioPlayer({
  src,
  title,
  subtitle = '',
  fallbackDuration = 0,
  className = '',
}) {
  const { t, uiLanguage } = useTranslation()
  const audioRef = useRef(null)
  const progressBarRef = useRef(null)
  const draggingRef = useRef(false)

  const [isPlaying, setIsPlaying] = useState(false)
  const [currentTime, setCurrentTime] = useState(0)
  const [duration, setDuration] = useState(() =>
    Number.isFinite(fallbackDuration) && fallbackDuration > 0 ? fallbackDuration : 0
  )
  const [volume, setVolume] = useState(1)
  const [isMuted, setIsMuted] = useState(false)
  const [playbackRate, setPlaybackRate] = useState(1)
  const [playbackError, setPlaybackError] = useState('')
  const [isReady, setIsReady] = useState(false)

  const volumeRef = useRef(volume)
  const mutedRef = useRef(isMuted)
  const playbackRateRef = useRef(playbackRate)
  volumeRef.current = volume
  mutedRef.current = isMuted
  playbackRateRef.current = playbackRate

  // Keep fallbackDuration synced cleanly without tearing down or resetting the active audio source
  useEffect(() => {
    if (Number.isFinite(fallbackDuration) && fallbackDuration > 0) {
      setDuration((prev) => (prev > 0 ? prev : fallbackDuration))
    }
  }, [fallbackDuration])

  // Explicitly manage audio.src and event listeners so React StrictMode remounts never leave <audio> sourceless
  useEffect(() => {
    const audio = audioRef.current
    if (!audio) return undefined

    setIsPlaying(false)
    setCurrentTime(0)
    setPlaybackError('')
    setIsReady(false)
    setDuration(
      Number.isFinite(fallbackDuration) && fallbackDuration > 0 ? fallbackDuration : 0
    )

    if (!src) {
      audio.pause()
      audio.removeAttribute('src')
      audio.load()
      return undefined
    }

    const syncDuration = () => {
      if (Number.isFinite(audio.duration) && audio.duration > 0) {
        setDuration(audio.duration)
      }
    }

    const syncAudioSettings = () => {
      audio.playbackRate = playbackRateRef.current
      audio.volume = volumeRef.current
      audio.muted = mutedRef.current
    }

    const handleLoadedMetadata = () => {
      syncDuration()
      syncAudioSettings()
      setIsReady(true)
    }

    const handleCanPlay = () => {
      syncDuration()
      syncAudioSettings()
      setIsReady(true)
    }

    const handleTimeUpdate = () => {
      setCurrentTime(audio.currentTime || 0)
    }

    const handleSeeked = () => {
      setCurrentTime(audio.currentTime || 0)
    }

    const handlePlay = () => {
      if (activeAudioElement && activeAudioElement !== audio) {
        activeAudioElement.pause()
      }
      activeAudioElement = audio
      syncAudioSettings()
      setIsPlaying(true)
      setPlaybackError('')
    }

    const handlePlaying = () => {
      setIsPlaying(true)
      setIsReady(true)
    }

    const handlePause = () => {
      setIsPlaying(false)
      if (activeAudioElement === audio) {
        activeAudioElement = null
      }
    }

    const handleEnded = () => {
      setIsPlaying(false)
      setCurrentTime(0)
      if (activeAudioElement === audio) {
        activeAudioElement = null
      }
    }

    const handleVolumeChange = () => {
      setVolume(audio.volume)
      setIsMuted(audio.muted)
    }

    const handleError = () => {
      setIsPlaying(false)
      setIsReady(false)
      if (activeAudioElement === audio) {
        activeAudioElement = null
      }
      setPlaybackError('audioPlayer.streamError')
    }

    audio.addEventListener('loadedmetadata', handleLoadedMetadata)
    audio.addEventListener('durationchange', syncDuration)
    audio.addEventListener('canplay', handleCanPlay)
    audio.addEventListener('timeupdate', handleTimeUpdate)
    audio.addEventListener('seeked', handleSeeked)
    audio.addEventListener('play', handlePlay)
    audio.addEventListener('playing', handlePlaying)
    audio.addEventListener('pause', handlePause)
    audio.addEventListener('ended', handleEnded)
    audio.addEventListener('volumechange', handleVolumeChange)
    audio.addEventListener('error', handleError)

    // Explicitly assign src so StrictMode's cleanup + re-run always restores the audio source
    if (audio.getAttribute('src') !== src) {
      audio.src = src
      audio.load()
    } else if (audio.readyState >= 1) {
      syncDuration()
      setIsReady(true)
    }
    syncAudioSettings()

    return () => {
      audio.pause()
      if (activeAudioElement === audio) {
        activeAudioElement = null
      }
      audio.removeEventListener('loadedmetadata', handleLoadedMetadata)
      audio.removeEventListener('durationchange', syncDuration)
      audio.removeEventListener('canplay', handleCanPlay)
      audio.removeEventListener('timeupdate', handleTimeUpdate)
      audio.removeEventListener('seeked', handleSeeked)
      audio.removeEventListener('play', handlePlay)
      audio.removeEventListener('playing', handlePlaying)
      audio.removeEventListener('pause', handlePause)
      audio.removeEventListener('ended', handleEnded)
      audio.removeEventListener('volumechange', handleVolumeChange)
      audio.removeEventListener('error', handleError)
      audio.removeAttribute('src')
      audio.load()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [src])

  const effectiveDuration =
    duration > 0
      ? duration
      : Number.isFinite(fallbackDuration) && fallbackDuration > 0
        ? fallbackDuration
        : 0

  const progressPercent =
    effectiveDuration > 0
      ? Math.max(0, Math.min(100, (currentTime / effectiveDuration) * 100))
      : 0

  const handleTogglePlayPause = useCallback(async () => {
    const audio = audioRef.current
    if (!audio || !src) return
    setPlaybackError('')

    if (!audio.paused) {
      audio.pause()
      return
    }

    if (activeAudioElement && activeAudioElement !== audio) {
      activeAudioElement.pause()
    }
    if (!audio.getAttribute('src')) {
      audio.src = src
      audio.load()
    }
    try {
      await audio.play()
    } catch {
      setIsPlaying(false)
      setPlaybackError('audioPlayer.blockedError')
    }
  }, [src])

  const handleStop = useCallback(() => {
    const audio = audioRef.current
    if (!audio) return
    audio.pause()
    if (audio.readyState >= 1) {
      audio.currentTime = 0
    }
    setCurrentTime(audio.currentTime || 0)
    setIsPlaying(false)
  }, [])

  const seekTo = useCallback(
    (targetSeconds) => {
      const audio = audioRef.current
      if (!audio || !src) return
      const audioDur = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : 0
      const maxTime = audioDur > 0 ? audioDur : effectiveDuration
      if (maxTime <= 0 || audio.readyState === 0) return

      const clamped = Math.max(0, Math.min(maxTime, targetSeconds))
      audio.currentTime = clamped
      setCurrentTime(audio.currentTime)
    },
    [src, effectiveDuration]
  )

  const seekFromClientX = useCallback(
    (clientX) => {
      const bar = progressBarRef.current
      if (!bar || effectiveDuration <= 0) return
      const rect = bar.getBoundingClientRect()
      const nextTime = calculateSeekTime(
        clientX,
        rect.left,
        rect.width,
        effectiveDuration
      )
      seekTo(nextTime)
    },
    [effectiveDuration, seekTo]
  )

  const handlePointerDown = (event) => {
    if (!src || effectiveDuration <= 0) return
    draggingRef.current = true
    event.currentTarget.setPointerCapture?.(event.pointerId)
    seekFromClientX(event.clientX)
  }

  const handlePointerMove = (event) => {
    if (!draggingRef.current) return
    seekFromClientX(event.clientX)
  }

  const handlePointerUp = (event) => {
    if (!draggingRef.current) return
    draggingRef.current = false
    event.currentTarget.releasePointerCapture?.(event.pointerId)
  }

  const handleProgressBarClick = (event) => {
    seekFromClientX(event.clientX)
  }

  const handleProgressKeyDown = (event) => {
    if (effectiveDuration <= 0) return
    if (event.key === 'ArrowRight') {
      event.preventDefault()
      seekTo(currentTime + 5)
    } else if (event.key === 'ArrowLeft') {
      event.preventDefault()
      seekTo(currentTime - 5)
    }
  }

  const handleVolumeSliderChange = (event) => {
    const audio = audioRef.current
    const nextVol = Number(event.target.value)
    setVolume(nextVol)
    if (audio) {
      audio.volume = nextVol
      if (nextVol > 0 && audio.muted) {
        audio.muted = false
        setIsMuted(false)
      }
    }
  }

  const handleToggleMute = () => {
    const audio = audioRef.current
    if (!audio) return
    const nextMuted = !audio.muted
    audio.muted = nextMuted
    setIsMuted(nextMuted)
  }

  const handleSpeedChange = (event) => {
    const nextRate = Number(event.target.value)
    setPlaybackRate(nextRate)
    if (audioRef.current) {
      audioRef.current.playbackRate = nextRate
    }
  }

  return (
    <div
      className={`mm-gradient-border relative overflow-hidden rounded-2xl bg-gradient-to-br from-[#0D1533]/95 via-[#0B122C]/95 to-[#091832]/95 p-4 shadow-xl shadow-indigo-950/50 backdrop-blur-xl space-y-4 ${className}`}
    >
      <audio ref={audioRef} preload="metadata" className="hidden" />

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate font-display text-sm font-semibold text-white">
            {title || t('audioPlayer.defaultTitle')}
          </p>
          {subtitle && <p className="mt-0.5 truncate text-xs text-slate-400">{subtitle}</p>}
        </div>

        <span
          dir="ltr"
          className="rounded-lg border border-cyan-400/25 bg-cyan-500/10 px-2.5 py-1 font-mono text-xs font-semibold tabular-nums text-cyan-200"
        >
          {formatPlaybackTime(currentTime)} / {formatPlaybackTime(effectiveDuration)}
        </span>
      </div>

      {playbackError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-rose-400/35 bg-rose-500/15 px-3 py-2 text-xs font-medium text-rose-200"
        >
          <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-300" aria-hidden="true" />
          <span>{t(playbackError, { defaultValue: playbackError })}</span>
        </div>
      )}

      {/* Interactive Waveform + Seek Progress Slider (LTR geometry preserved) */}
      <div className="space-y-2" dir="ltr">
        <div
          ref={progressBarRef}
          role="slider"
          tabIndex={src ? 0 : -1}
          aria-label={t('audioPlayer.progressAria')}
          aria-valuemin={0}
          aria-valuemax={Math.round(effectiveDuration)}
          aria-valuenow={Math.round(currentTime)}
          onClick={handleProgressBarClick}
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
          onKeyDown={handleProgressKeyDown}
          className="group relative flex h-12 w-full cursor-pointer select-none items-end gap-[3px] rounded-xl border border-white/[0.07] bg-[#060A1B]/80 px-2.5 py-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
        >
          {WAVEFORM_BARS.map((heightPct, index) => {
            const barPct = ((index + 0.5) / WAVEFORM_BARS.length) * 100
            const isPlayed = barPct <= progressPercent
            return (
              <span
                key={index}
                style={{
                  height: `${heightPct}%`,
                  animationDelay: `${(index % 6) * 110}ms`,
                }}
                className={`flex-1 rounded-full transition-colors duration-150 ${
                  isPlayed
                    ? 'bg-gradient-to-t from-indigo-500 via-blue-400 to-cyan-300 shadow-[0_0_8px_rgba(34,211,238,0.45)]'
                    : 'bg-white/15 group-hover:bg-white/25'
                } ${isPlaying && isPlayed ? 'mm-wave-active' : ''}`}
              />
            )
          })}
        </div>

        {/* Thin continuous progress bar indicator synced to real progressPercent */}
        <div className="h-1 w-full overflow-hidden rounded-full bg-white/[0.07]">
          <div
            className="h-full rounded-full bg-gradient-to-r from-indigo-500 via-blue-400 to-cyan-300 transition-[width] duration-100"
            style={{ width: `${progressPercent}%` }}
          />
        </div>
      </div>

      {/* Transport, Volume & Speed Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-0.5">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            disabled={!src}
            onClick={handleTogglePlayPause}
            aria-label={
              isPlaying
                ? t('audioPlayer.pauseAria')
                : currentTime > 0
                  ? t('audioPlayer.resumeAria')
                  : t('audioPlayer.playAria')
            }
            className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-gradient-to-r from-indigo-500 via-blue-500 to-cyan-500 px-3.5 text-xs font-semibold text-white shadow-md shadow-indigo-500/30 ring-1 ring-white/15 transition-all hover:from-indigo-400 hover:via-blue-400 hover:to-cyan-400 active:scale-[0.98] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isPlaying ? (
              <>
                <Pause className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{t('audioPlayer.pause')}</span>
              </>
            ) : (
              <>
                <Play className="h-3.5 w-3.5" aria-hidden="true" />
                <span>{currentTime > 0 ? t('audioPlayer.resume') : t('audioPlayer.play')}</span>
              </>
            )}
          </button>

          <button
            type="button"
            disabled={!src || (!isPlaying && currentTime === 0)}
            onClick={handleStop}
            aria-label={t('audioPlayer.stopAria')}
            title={t('audioPlayer.stopTitle')}
            className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-white/12 bg-white/[0.06] text-slate-200 transition-colors hover:bg-white/[0.12] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <Square className="h-3.5 w-3.5" aria-hidden="true" />
          </button>

          <button
            type="button"
            disabled={!src || (!isReady && effectiveDuration <= 0)}
            onClick={() => seekTo(currentTime - 10)}
            aria-label={t('audioPlayer.seekBackAria')}
            title={t('audioPlayer.seekBackTitle')}
            className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-white/12 bg-white/[0.06] text-slate-300 transition-colors hover:bg-white/[0.12] hover:text-white disabled:cursor-not-allowed disabled:opacity-40"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
          </button>

          <button
            type="button"
            disabled={!src || (!isReady && effectiveDuration <= 0)}
            onClick={() => seekTo(currentTime + 10)}
            aria-label={t('audioPlayer.seekForwardAria')}
            title={t('audioPlayer.seekForwardTitle')}
            className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-white/12 bg-white/[0.06] text-slate-300 transition-colors hover:bg-white/[0.12] hover:text-white disabled:cursor-not-allowed disabled:opacity-40"
          >
            <RotateCw className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1.5 rounded-xl border border-white/[0.08] bg-white/[0.04] px-2 py-1">
            <button
              type="button"
              disabled={!src}
              onClick={handleToggleMute}
              aria-label={
                isMuted || volume === 0 ? t('audioPlayer.unmuteAria') : t('audioPlayer.muteAria')
              }
              className="inline-flex h-7 w-7 items-center justify-center rounded-lg text-slate-300 transition-colors hover:bg-white/10 hover:text-white disabled:opacity-40"
            >
              {isMuted || volume === 0 ? (
                <VolumeX className="h-4 w-4 text-rose-400" aria-hidden="true" />
              ) : (
                <Volume2 className="h-4 w-4 text-cyan-300" aria-hidden="true" />
              )}
            </button>
            <input
              id="audio-player-volume"
              name="volume"
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={isMuted ? 0 : volume}
              disabled={!src}
              onChange={handleVolumeSliderChange}
              aria-label={t('audioPlayer.volumeAria')}
              className="h-1.5 w-20 cursor-pointer accent-cyan-400 disabled:opacity-40"
            />
          </div>

          <select
            id="audio-player-speed"
            name="playback_rate"
            aria-label={t('audioPlayer.speedAria')}
            value={playbackRate}
            disabled={!src}
            onChange={handleSpeedChange}
            className="h-9 rounded-xl border border-white/12 bg-white/[0.06] px-2.5 font-mono text-xs font-semibold text-slate-200 transition-colors hover:border-white/25 focus:border-cyan-400/70 focus:bg-[#0B1228] focus:outline-none disabled:opacity-40"
          >
            {SPEED_OPTIONS.map((rate) => (
              <option key={rate} value={rate} className="bg-[#0B1228] text-slate-100">
                {t('audioPlayer.rateOption', { rate: formatLocalizedNumber(rate, uiLanguage) })}
              </option>
            ))}
          </select>
        </div>
      </div>
    </div>
  )
}
