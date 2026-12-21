import { useEffect, useRef, useState } from 'react';
import {
  Check,
  Copy,
  FolderSync,
  Layers,
  Maximize2,
  MonitorPlay,
  ShieldCheck,
  Sliders,
  Terminal,
  X
} from 'lucide-react';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import {
  AnimatedContent,
  BlurText,
  DecryptedText,
  GlareHover,
  ShinyText,
  SpotlightCard,
  TiltedCard
} from '@/components/reactbits';
import {
  MASTERING_UPGRADES,
  STUDIO_SURFACES,
  type StudioSurfaceSpec
} from '@/data/quikClipData';

const UPGRADE_SPOTLIGHTS = [
  'rgba(255, 0, 51, 0.13)',
  'rgba(245, 158, 11, 0.13)',
  'rgba(16, 185, 129, 0.13)',
  'rgba(145, 70, 255, 0.13)',
  'rgba(245, 158, 11, 0.13)',
  'rgba(255, 0, 51, 0.13)',
  'rgba(145, 70, 255, 0.14)'
] as const;

interface StudioRealPreviewItem {
  id: 'studio' | 'settings';
  hash: '#studio' | '#settings';
  label: string;
  badge: string;
  src: string;
  alt: string;
  caption: string;
  glint: string;
}

const STUDIO_REAL_PREVIEWS: readonly StudioRealPreviewItem[] = [
  {
    id: 'studio',
    hash: '#studio',
    label: 'Studio Workbench',
    badge: '16:9 Canvas + 9:16 HUD',
    src: './showcase/dashboard-studio.png',
    alt: 'Real capture of QuiK-Clip Studio Workbench (#studio) showing drag-to-calibrate Facecam Box and Logo Protect over 16:9 gameplay alongside the 9:16 Universal Safe-Zone monitor and Audio QA deck.',
    caption: 'Draw Facecam & Logo Protect boxes on 16:9 frames, preview 9:16 safe zones, and tweak clips.',
    glint: 'rgba(255, 0, 51, 0.12)'
  },
  {
    id: 'settings',
    hash: '#settings',
    label: 'Settings & Status',
    badge: '16-Probe Matrix + Config',
    src: './showcase/dashboard-settings.png',
    alt: 'Real capture of QuiK-Clip Settings and Status (#settings) showing FastAPI/MCP latency at 1.8 ms, GTX 1660 SUPER NVENC, CUDA Faster-Whisper, and 16-component health checks.',
    caption: 'Inspect GTX 1660 SUPER NVENC, CUDA Whisper, FastAPI/MCP /health latency, and live config.json.',
    glint: 'rgba(145, 70, 255, 0.14)'
  }
] as const;

function formatUpgradeSpec(spec: string): string {
  return spec.replace(/\s*·\s*/g, ', ');
}

function StudioRealPreviewDeck({
  onInspect
}: {
  onInspect: (item: StudioRealPreviewItem) => void;
}) {
  const [selectedId, setSelectedId] = useState<'studio' | 'settings'>('studio');
  const activeItem =
    STUDIO_REAL_PREVIEWS.find(item => item.id === selectedId) ?? STUDIO_REAL_PREVIEWS[0];

  return (
    <div
      aria-label="Real Studio Workbench and Settings dashboard previews"
      className="mt-5 rounded-xl bg-bg-base p-3.5"
    >
      {/* Top localhost bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-3">
        <span className="inline-flex items-center gap-1.5 font-mono text-xs text-text-secondary">
          <MonitorPlay
            className="h-3.5 w-3.5 shrink-0 text-accent-text"
            strokeWidth={1.6}
            aria-hidden="true"
          />
          <DecryptedText
            text={`127.0.0.1:3000/live${activeItem.hash}`}
            animateOn="change"
            speed={20}
            className="text-text-secondary"
            encryptedClassName="text-text-muted"
          />
        </span>

        <button
          type="button"
          onClick={() => onInspect(activeItem)}
          className="inline-flex min-h-[34px] cursor-pointer touch-manipulation items-center gap-1.5 rounded-md bg-bg-raised px-2.5 font-mono text-xs font-medium text-text-primary transition-colors duration-150 hover:bg-bg-elevated focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-text-primary"
        >
          <Maximize2 className="h-3 w-3 shrink-0 text-text-secondary" strokeWidth={1.75} aria-hidden="true" />
          <span>Full 1440×900</span>
        </button>
      </div>

      {/* Primary tilted real dashboard capture */}
      <TiltedCard
        rotateAmplitude={4.5}
        scaleOnHover={1.012}
        glintColor={activeItem.glint}
        className="rounded-lg"
      >
        <GlareHover
          borderRadius="8px"
          glareColor="#F5F4F8"
          glareOpacity={0.14}
          glareSize={26}
          transitionDuration={500}
          rimGlint={false}
          className="border-0 bg-bg-surface"
        >
          <button
            type="button"
            onClick={() => onInspect(activeItem)}
            aria-label={`Inspect ${activeItem.label} (${activeItem.hash}) fullscreen`}
            className="group relative block aspect-[16/10] w-full cursor-zoom-in overflow-hidden rounded-lg bg-bg-surface text-left focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-text-primary"
          >
            <img
              src={activeItem.src}
              alt={activeItem.alt}
              width={1440}
              height={900}
              loading="lazy"
              decoding="async"
              className="block h-full w-full object-cover object-top transition-transform duration-300 ease-out group-hover:scale-[1.015]"
            />
            <span
              aria-hidden="true"
              className="pointer-events-none absolute inset-x-0 bottom-0 flex items-center justify-between gap-2 bg-gradient-to-t from-bg-base/95 via-bg-base/70 to-transparent px-3 pt-6 pb-2.5 font-mono text-xs"
            >
              <span className="inline-flex items-center gap-2 font-medium text-text-primary">
                <span>{activeItem.hash}</span>
                <span className="text-text-secondary">{activeItem.label}</span>
              </span>
              <span className="text-text-muted">{activeItem.badge}</span>
            </span>
          </button>
        </GlareHover>
      </TiltedCard>

      {/* Paired live thumbnail selector showing BOTH #studio and #settings real captures */}
      <div className="mt-3 grid grid-cols-2 gap-2.5">
        {STUDIO_REAL_PREVIEWS.map(item => {
          const isActive = item.id === activeItem.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setSelectedId(item.id)}
              aria-pressed={isActive}
              className={`group flex min-w-0 cursor-pointer touch-manipulation items-center gap-2.5 rounded-lg p-2 text-left transition-[background-color,color] duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-text-primary ${
                isActive
                  ? 'bg-bg-elevated text-text-primary'
                  : 'bg-bg-surface text-text-secondary hover:bg-bg-raised hover:text-text-primary'
              }`}
            >
              <img
                src={item.src}
                alt=""
                aria-hidden="true"
                width={160}
                height={100}
                loading="lazy"
                decoding="async"
                className="h-10 w-16 shrink-0 rounded object-cover object-top opacity-90 transition-opacity duration-150 group-hover:opacity-100"
              />
              <div className="min-w-0 flex-1">
                <span className="inline-flex items-center gap-1 font-mono text-xs font-medium">
                  {item.id === 'studio' ? (
                    <Sliders className="h-3 w-3 shrink-0 text-accent-text" strokeWidth={1.75} aria-hidden="true" />
                  ) : (
                    <ShieldCheck className="h-3 w-3 shrink-0 text-stream-text" strokeWidth={1.75} aria-hidden="true" />
                  )}
                  <span translate="no">{item.hash}</span>
                </span>
                <p className="truncate text-xs text-text-muted">{item.label}</p>
              </div>
            </button>
          );
        })}
      </div>

      <p className="mt-2.5 text-xs leading-relaxed text-text-secondary">
        {activeItem.caption}
      </p>
    </div>
  );
}

function ObsWatcherSchematic() {
  const queueStages = [
    {
      step: '01',
      label: 'OBS Hotkey Flushed',
      meta: 'Replay_21-42.mkv settled',
      tone: 'text-text-primary'
    },
    {
      step: '02',
      label: 'Local GPU Auto-Reframe',
      meta: 'Smart Split + -14 LUFS',
      tone: 'text-gold'
    },
    {
      step: '03',
      label: 'Publish Kit Exported',
      meta: '.mp4 .cover.jpg .post.txt .fcpxml .edl .kit.zip',
      tone: 'text-verified-text'
    }
  ] as const;

  return (
    <div
      aria-label="OBS Replay Buffer watcher pipeline overview"
      className="mt-5 rounded-xl bg-bg-base p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border-hairline pb-3">
        <span className="inline-flex items-center gap-1.5 font-mono text-xs text-text-secondary">
          <FolderSync className="h-3.5 w-3.5 shrink-0 text-stream-text" strokeWidth={1.6} aria-hidden="true" />
          <span translate="no">~/Videos/Replays</span>
        </span>
        <span className="rounded-md bg-stream-soft px-2 py-0.5 font-mono text-xs font-medium text-stream-text">
          Background watcher
        </span>
      </div>

      <ol className="mt-3.5 space-y-2.5">
        {queueStages.map(stage => (
          <li
            key={stage.step}
            className="flex min-w-0 items-start gap-3 rounded-lg bg-bg-surface px-3 py-2.5"
          >
            <span className="font-mono tabular shrink-0 pt-0.5 text-xs text-text-muted">
              {stage.step}
            </span>
            <div className="min-w-0 flex-1">
              <p className={`text-xs font-medium ${stage.tone}`}>{stage.label}</p>
              <p
                translate="no"
                className="mt-0.5 break-words font-mono text-xs leading-relaxed text-text-secondary"
              >
                {stage.meta}
              </p>
            </div>
          </li>
        ))}
      </ol>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-border-hairline pt-3 text-xs text-text-muted">
        <span className="inline-flex items-center gap-1.5 text-text-secondary">
          <Layers className="h-3.5 w-3.5 shrink-0 text-text-muted" strokeWidth={1.6} aria-hidden="true" />
          <span>Persistent watcher state</span>
        </span>
        <span className="font-mono text-text-secondary">NVENC / VAAPI / VideoToolbox</span>
      </div>
    </div>
  );
}

export function StudioAndObsSection() {
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [liveAnnouncement, setLiveAnnouncement] = useState('');
  const [inspectItem, setInspectItem] = useState<StudioRealPreviewItem | null>(null);
  const timeoutRef = useRef<number | null>(null);
  const closeRef = useRef<HTMLButtonElement | null>(null);
  const prefersReducedMotion = useReducedMotion();

  useEffect(() => {
    return () => {
      if (timeoutRef.current !== null) {
        window.clearTimeout(timeoutRef.current);
      }
    };
  }, []);

  useEffect(() => {
    if (!inspectItem) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    const rafId = window.requestAnimationFrame(() => closeRef.current?.focus());

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        setInspectItem(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener('keydown', onKeyDown);
      document.body.style.overflow = prevOverflow;
    };
  }, [inspectItem]);

  const copyCommand = async (surface: StudioSurfaceSpec) => {
    try {
      await navigator.clipboard.writeText(surface.command);
    } catch {
      const textarea = document.createElement('textarea');
      textarea.value = surface.command;
      textarea.style.position = 'fixed';
      textarea.style.opacity = '0';
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand('copy');
      document.body.removeChild(textarea);
    }
    setCopiedId(surface.id);
    setLiveAnnouncement(`${surface.title} command copied to clipboard.`);
    if (timeoutRef.current !== null) {
      window.clearTimeout(timeoutRef.current);
    }
    timeoutRef.current = window.setTimeout(() => {
      setCopiedId(current => (current === surface.id ? null : current));
      timeoutRef.current = null;
    }, 1800);
  };

  return (
    <section
      id="studio"
      aria-labelledby="studio-section-heading"
      className="border-b border-border-hairline bg-bg-base py-20 lg:py-28"
    >
      <div className="mx-auto max-w-6xl px-6">
        <span className="sr-only" aria-live="polite">
          {liveAnnouncement}
        </span>

        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-end">
          <div className="min-w-0 max-w-2xl">
            <span className="inline-flex items-center rounded-md border border-gold-border bg-gold-soft px-2.5 py-1">
              <ShinyText
                text="New in v3.4.0"
                color="#F59E0B"
                shineColor="#FFFBEB"
                speed={3.2}
                delay={1.6}
                className="font-mono text-xs font-medium"
              />
            </span>
            <h2
              id="studio-section-heading"
              className="font-display mt-3 text-[clamp(1.75rem,3vw,2.5rem)] font-semibold leading-[1.12] tracking-[-0.025em] text-text-primary"
            >
              <BlurText
                text="Studio Workbench, OBS Watcher, and v3.4 mastering upgrades"
                delay={36}
                stepDuration={0.26}
              />
            </h2>
          </div>
          <p className="max-w-sm text-sm leading-[1.55] text-text-secondary">
            Calibrate facecams in{' '}
            <code translate="no" className="font-mono text-xs text-text-primary">
              #studio
            </code>
            , audit 16 local probes in{' '}
            <code translate="no" className="font-mono text-xs text-text-primary">
              #settings
            </code>
            , or trigger zero-touch 9:16 Publish Kits straight from an OBS replay hotkey.
          </p>
        </div>

        {/* Top 2-column Studio Surfaces */}
        <AnimatedContent distance={20} duration={0.42} className="mt-10">
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {STUDIO_SURFACES.map(surface => {
              const isStudioUi = surface.id === 'studio-ui';
              const isCopied = copiedId === surface.id;

              return (
                <article key={surface.id} className="min-w-0">
                  <SpotlightCard
                    spotlightColor={
                      isStudioUi ? 'rgba(255, 0, 51, 0.14)' : 'rgba(145, 70, 255, 0.14)'
                    }
                    intensity={1}
                    borderGlow={0.85}
                    spotlightSize={320}
                    className="card-lift flex h-full min-w-0 flex-col justify-between rounded-2xl"
                  >
                    <div className="min-w-0 p-5 sm:p-6">
                      {/* Clean top metadata row */}
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span
                          className={`inline-flex rounded-md border px-2.5 py-0.5 text-xs font-medium ${
                            isStudioUi
                              ? 'border-accent-border bg-accent-soft text-accent-text'
                              : 'border-stream-border bg-stream-soft text-stream-text'
                          }`}
                        >
                          {surface.badge}
                        </span>
                        <code translate="no" className="font-mono text-xs text-text-muted">
                          {surface.target}
                        </code>
                      </div>

                      <h3 className="font-display mt-3 text-xl font-semibold leading-snug tracking-[-0.015em] text-text-primary">
                        {surface.title}
                      </h3>

                      <p className="mt-2 text-sm font-medium leading-snug text-text-primary">
                        {surface.headline}
                      </p>
                      <p className="mt-2 text-sm leading-relaxed text-text-secondary">
                        {surface.summary}
                      </p>

                      {isStudioUi ? (
                        <StudioRealPreviewDeck onInspect={setInspectItem} />
                      ) : (
                        <ObsWatcherSchematic />
                      )}

                      <dl className="mt-5 grid grid-cols-1 gap-3 border-t border-border-hairline pt-5 sm:grid-cols-2">
                        {surface.capabilities.map(cap => (
                          <div key={cap.label} className="min-w-0">
                            <dt className="text-xs font-semibold text-text-primary">{cap.label}</dt>
                            <dd className="mt-1 text-xs leading-relaxed text-text-secondary">
                              {cap.detail}
                            </dd>
                          </div>
                        ))}
                      </dl>
                    </div>

                    {/* Clean command footer */}
                    <div className="flex min-w-0 flex-col gap-2.5 border-t border-border-hairline bg-bg-base/60 px-5 py-4 sm:px-6">
                      <div className="flex min-w-0 items-center justify-between gap-3">
                        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-text-muted">
                          <Terminal className="h-3.5 w-3.5 shrink-0" strokeWidth={1.6} aria-hidden="true" />
                          <span>Launch command</span>
                        </span>
                        <button
                          type="button"
                          onClick={() => copyCommand(surface)}
                          className="inline-flex min-h-[44px] shrink-0 cursor-pointer touch-manipulation items-center justify-center gap-2 rounded-lg border border-border-hover bg-bg-raised px-3.5 text-xs font-medium text-text-primary transition-[color,background-color,border-color,transform] duration-150 hover:border-border-strong hover:bg-bg-elevated"
                        >
                          {isCopied ? (
                            <>
                              <Check className="h-4 w-4 shrink-0 text-verified-text" strokeWidth={1.75} aria-hidden="true" />
                              <span>Copied</span>
                            </>
                          ) : (
                            <>
                              <Copy className="h-4 w-4 shrink-0 text-text-secondary" strokeWidth={1.6} aria-hidden="true" />
                              <span>Copy command</span>
                            </>
                          )}
                        </button>
                      </div>
                      <pre
                        translate="no"
                        className="max-w-full min-w-0 overflow-x-auto rounded-lg bg-bg-surface/85 px-3 py-2.5 font-mono text-xs leading-relaxed text-text-primary"
                      >
                        <code>{surface.command}</code>
                      </pre>
                    </div>
                  </SpotlightCard>
                </article>
              );
            })}
          </div>
        </AnimatedContent>

        {/* 7-Item v3.4.0 Capabilities & Mastering Precision Grid */}
        <AnimatedContent distance={20} delay={0.08} duration={0.42} className="mt-12">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h3 className="font-display text-lg font-semibold tracking-[-0.015em] text-text-primary sm:text-xl">
              v3.4.0 capabilities and mastering upgrades
            </h3>
            <span className="font-mono tabular text-xs text-text-muted">
              {MASTERING_UPGRADES.length} production upgrades
            </span>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {MASTERING_UPGRADES.map((upgrade, idx) => {
              const isCapstone = idx === MASTERING_UPGRADES.length - 1;

              return (
                <SpotlightCard
                  key={upgrade.id}
                  spotlightColor={UPGRADE_SPOTLIGHTS[idx % UPGRADE_SPOTLIGHTS.length]}
                  intensity={1}
                  borderGlow={0.8}
                  spotlightSize={250}
                  className={`card-lift flex min-w-0 flex-col justify-between rounded-xl p-5 ${
                    isCapstone
                      ? 'sm:col-span-2 lg:col-span-3 lg:flex-row lg:items-center lg:gap-8'
                      : ''
                  }`}
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="rounded-md bg-bg-raised px-2 py-0.5 text-xs font-medium text-text-secondary">
                        {upgrade.badge}
                      </span>
                      <span className="font-mono text-xs text-gold">
                        {formatUpgradeSpec(upgrade.spec)}
                      </span>
                    </div>

                    <h4 className="font-display mt-3 text-base font-semibold leading-snug tracking-[-0.015em] text-text-primary">
                      {upgrade.label}
                    </h4>

                    <p className="mt-1.5 text-sm leading-relaxed text-text-secondary">
                      {upgrade.summary}
                    </p>
                  </div>

                  <div
                    className={`min-w-0 ${
                      isCapstone
                        ? 'mt-4 shrink-0 lg:mt-0 lg:border-l lg:border-border-hairline lg:pl-6'
                        : 'mt-4 border-t border-border-hairline pt-3'
                    }`}
                  >
                    <code
                      translate="no"
                      className="block max-w-full overflow-x-auto rounded-md bg-bg-base px-2.5 py-1.5 font-mono text-xs text-accent-text"
                    >
                      {upgrade.flagOrEnv}
                    </code>
                  </div>
                </SpotlightCard>
              );
            })}
          </div>
        </AnimatedContent>
      </div>

      {/* Studio Quick-Inspect Lightbox */}
      <AnimatePresence>
        {inspectItem && (
          <motion.div
            key="studio-inspect-backdrop"
            initial={prefersReducedMotion ? { opacity: 1 } : { opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: prefersReducedMotion ? 0.01 : 0.18 }}
            onClick={event => {
              if (event.target === event.currentTarget) setInspectItem(null);
            }}
            className="fixed inset-0 z-[70] flex items-center justify-center bg-bg-base/90 p-3 backdrop-blur-md sm:p-6"
          >
            <motion.div
              role="dialog"
              aria-modal="true"
              aria-labelledby="studio-inspect-title"
              initial={
                prefersReducedMotion ? { opacity: 1, scale: 1 } : { opacity: 0, scale: 0.96 }
              }
              animate={{ opacity: 1, scale: 1 }}
              exit={
                prefersReducedMotion ? { opacity: 0, scale: 1 } : { opacity: 0, scale: 0.96 }
              }
              transition={{
                duration: prefersReducedMotion ? 0.01 : 0.22,
                ease: [0.16, 1, 0.3, 1]
              }}
              className="flex max-h-[94dvh] w-full max-w-[1440px] flex-col overflow-hidden rounded-2xl border border-border-strong bg-bg-surface shadow-[0_32px_96px_-16px_var(--color-shadow-deep)]"
            >
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border-hairline bg-bg-raised px-4 py-3 sm:px-5">
                <div className="flex min-w-0 flex-wrap items-center gap-2.5">
                  <span translate="no" className="font-mono text-xs text-accent-text">
                    127.0.0.1:3000/live{inspectItem.hash}
                  </span>
                  <h3
                    id="studio-inspect-title"
                    className="font-display text-sm font-semibold text-text-primary sm:text-base"
                  >
                    {inspectItem.label}
                  </h3>
                </div>
                <button
                  ref={closeRef}
                  type="button"
                  onClick={() => setInspectItem(null)}
                  aria-label="Close fullscreen preview"
                  className="inline-flex h-11 min-h-[44px] cursor-pointer touch-manipulation items-center gap-1.5 rounded-lg border border-border-hover bg-bg-surface px-3 text-xs font-medium text-text-primary hover:border-border-strong hover:bg-bg-elevated focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-text-primary"
                >
                  <X className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  <span>Close</span>
                  <kbd className="kbd-cap hidden sm:inline-flex">Esc</kbd>
                </button>
              </div>
              <div className="flex min-h-0 flex-1 items-center justify-center overflow-auto bg-bg-base p-2 sm:p-4">
                <img
                  src={inspectItem.src}
                  alt={inspectItem.alt}
                  width={1440}
                  height={900}
                  className="max-h-[76dvh] w-auto max-w-full rounded-lg border border-border-hairline object-contain"
                />
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border-hairline bg-bg-surface px-4 py-3 sm:px-5">
                <p className="text-xs leading-relaxed text-text-secondary sm:text-sm">
                  {inspectItem.caption}
                </p>
                <span className="font-mono tabular text-xs text-text-muted">1440×900</span>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}
