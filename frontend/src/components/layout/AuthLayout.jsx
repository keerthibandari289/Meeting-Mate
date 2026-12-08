import { Globe, ShieldCheck, Sparkles } from 'lucide-react'
import heroIllustration from '../../assets/ai-meeting-hero.svg'
import { useLanguage } from '../../context/LanguageContext'
import { BrandLogo } from '../common/BrandLogo'
import { IllustrationImage } from '../common/IllustrationImage'

const HIGHLIGHTS = [
  {
    icon: Sparkles,
    titleKey: 'auth.layout.highlight1Title',
    textKey: 'auth.layout.highlight1Text',
    iconClass: 'bg-indigo-500/20 text-indigo-300 border-indigo-400/35',
  },
  {
    icon: Globe,
    titleKey: 'auth.layout.highlight2Title',
    textKey: 'auth.layout.highlight2Text',
    iconClass: 'bg-cyan-500/20 text-cyan-300 border-cyan-400/35',
  },
  {
    icon: ShieldCheck,
    titleKey: 'auth.layout.highlight3Title',
    textKey: 'auth.layout.highlight3Text',
    iconClass: 'bg-rose-500/20 text-rose-300 border-rose-400/35',
  },
]

export function AuthLayout({ title, subtitle, children }) {
  const { t, languages, uiLanguage, updatePreferredLanguage } = useLanguage()

  return (
    <div className="relative flex min-h-[100svh] flex-col overflow-x-clip bg-[#060918] text-slate-100 lg:h-[100svh] lg:flex-row lg:overflow-hidden">
      {/* Stable layered background inside viewport container */}
      <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
        <div className="mm-grid-bg absolute inset-0 opacity-70" />
        <div className="absolute -top-36 -start-28 h-[440px] w-[440px] rounded-full bg-indigo-600/22 blur-[135px]" />
        <div className="absolute top-1/2 end-0 h-[380px] w-[380px] rounded-full bg-cyan-500/14 blur-[135px]" />
        <div className="absolute -bottom-32 start-1/3 h-[340px] w-[340px] rounded-full bg-violet-600/14 blur-[135px]" />
      </div>

      {/* Left Showcase Panel (locked proportionally within 100svh on desktop) */}
      <div className="relative hidden overflow-hidden border-e border-white/[0.08] bg-gradient-to-br from-[#0A1028]/95 via-[#12183E]/95 to-[#08162F]/95 p-7 text-white lg:flex lg:h-full lg:w-[48%] lg:flex-col lg:justify-between xl:p-10">
        <div
          className="mm-gradient-animate pointer-events-none absolute inset-0 bg-gradient-to-br from-indigo-600/18 via-violet-600/12 to-cyan-500/16"
          aria-hidden="true"
        />

        <div className="relative z-10 flex shrink-0 items-center justify-between gap-4">
          <BrandLogo />
          <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-400/35 bg-cyan-500/12 px-3 py-1 text-xs font-semibold text-cyan-200 backdrop-blur-md">
            <span className="h-1.5 w-1.5 rounded-full bg-cyan-400 shadow-[0_0_8px_rgba(34,211,238,0.9)]" />
            {t('auth.layout.platformBadge')}
          </span>
        </div>

        <div className="relative z-10 my-auto flex flex-col gap-4 py-3 xl:gap-5">
          <div className="space-y-2">
            <p className="text-[11px] font-semibold uppercase tracking-widest text-indigo-300">
              {t('auth.layout.tagline')}
            </p>
            <h2 className="font-display text-2xl font-extrabold leading-tight tracking-tight text-white xl:text-3xl">
              {t('auth.layout.heroTitle')}
            </h2>
            <p className="max-w-lg text-xs leading-relaxed text-slate-300 xl:text-sm">
              {t('auth.layout.heroSubtitle')}
            </p>
          </div>

          <div className="mm-float mm-gradient-border relative overflow-hidden rounded-2xl bg-[#070B1E]/65 p-2 shadow-2xl shadow-indigo-950/60 backdrop-blur-xl">
            <IllustrationImage
              src={heroIllustration}
              alt={t('auth.layout.heroTitle')}
              className="mx-auto h-auto max-h-[175px] w-full rounded-xl object-contain xl:max-h-[225px]"
              fallbackClassName="h-40 w-full"
            />
          </div>

          <div className="grid gap-2.5">
            {HIGHLIGHTS.map(({ icon: Icon, titleKey, textKey, iconClass }, index) => (
              <div
                key={titleKey}
                className={`mm-fade-up flex items-start gap-3 rounded-xl border border-white/[0.08] bg-white/[0.04] px-3.5 py-2.5 backdrop-blur-md transition-all duration-200 hover:border-cyan-400/25 hover:bg-white/[0.07] mm-stagger-${index + 1}`}
              >
                <div className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border ${iconClass}`}>
                  <Icon className="h-4 w-4" aria-hidden="true" />
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-semibold text-white xl:text-sm">{t(titleKey)}</p>
                  <p className="mt-0.5 line-clamp-2 text-[11px] leading-snug text-slate-300 xl:text-xs">
                    {t(textKey)}
                  </p>
                </div>
              </div>
            ))}
          </div>
        </div>

        <p className="relative z-10 shrink-0 text-xs text-slate-400">{t('auth.layout.footer')}</p>
      </div>

      {/* Right Form Column (viewport-stable on desktop, scrollable only if genuinely needed) */}
      <div className="relative z-10 flex flex-1 flex-col overflow-y-auto px-4 py-6 sm:px-6 lg:h-full lg:px-10 xl:px-14">
        <div className="mx-auto flex w-full max-w-md shrink-0 items-center justify-between gap-3 pb-4">
          <div className="lg:hidden">
            <BrandLogo />
          </div>
          <div className="ms-auto relative flex items-center">
            <label htmlFor="auth-interface-language" className="sr-only">
              {t('auth.layout.interfaceLanguage')}
            </label>
            <Globe
              className="pointer-events-none absolute start-2.5 h-3.5 w-3.5 text-cyan-400"
              aria-hidden="true"
            />
            <select
              id="auth-interface-language"
              name="interface_language"
              aria-label={t('auth.layout.interfaceLanguage')}
              value={uiLanguage}
              onChange={(event) => updatePreferredLanguage(event.target.value, { persistBackend: false })}
              className="h-9 rounded-xl border border-white/12 bg-white/[0.06] ps-8 pe-7 text-xs font-medium text-slate-200 backdrop-blur-md transition-colors hover:border-white/25 focus:border-cyan-400/70 focus:bg-[#0B1228] focus:outline-none focus:ring-2 focus:ring-cyan-400/20"
            >
              {languages.map((lang) => (
                <option key={lang.code} value={lang.code} className="bg-[#0B1228] text-slate-100">
                  {lang.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="my-auto mx-auto w-full max-w-md py-2">
          <div className="mm-fade-up mm-glass-card mm-gradient-border w-full rounded-2xl p-6 sm:p-8">
            <div className="mb-6 space-y-1.5">
              <div className="h-1 w-14 rounded-full bg-gradient-to-r from-indigo-500 via-cyan-400 to-violet-400 shadow-[0_0_12px_rgba(34,211,238,0.6)]" />
              <h1 className="pt-2 font-display text-2xl font-bold tracking-tight text-white">
                {title}
              </h1>
              {subtitle && <p className="text-sm text-slate-400">{subtitle}</p>}
            </div>
            {children}
          </div>
        </div>
      </div>
    </div>
  )
}
