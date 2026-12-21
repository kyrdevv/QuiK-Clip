import {
  useEffect,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent
} from 'react';
import {
  Activity,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Layers,
  Maximize2,
  Radio,
  ShieldCheck,
  Sliders,
  Sparkles,
  X
} from 'lucide-react';
import { AnimatePresence, motion, useReducedMotion } from 'motion/react';
import {
  AnimatedContent,
  BlurText,
  DecryptedText,
  StarBorder
} from '@/components/reactbits';
import {
  DASHBOARD_TABS,
  LIVE_PIPELINE_CAPTURES,
  type DashboardTabId,
  type DashboardTone
} from '@/data/quikClipData';

type ShowcaseViewMode = 'workspace' | 'pipeline';

const REAL_RUN_TELEMETRY = [
  {
    label: 'Unified SPA',
    value: '127.0.0.1:3000/live',
    detail: '#live, #studio & #settings in one app'
  },
  {
    label: 'FastAPI / MCP',
    value: '1.4–1.8 ms /health',
    detail: 'streamable-http + SSE live job stream'
  },
  {
    label: 'Local GPU Encode',
    value: 'GTX 1660 SUPER NVENC',
    detail: 'CUDA Whisper large-v3-turbo + h264_nvenc'
  },
  {
    label: 'Verified Run',
    value: '4 × 9:16 Clips + Kits',
    detail: '3h 51m Twitch VOD -> Avg 81.5/100 in 11:55'
  }
] as const;

const TONE_STYLES: Record<
  DashboardTone,
  {
    pill: string;
    tabActive: string;
    stepActive: string;
    callout: string;
    starHead: string;
    starTrail: string;
  }
> = {
  stream: {
    pill: 'border-stream-border bg-stream-soft text-stream-text',
    tabActive: 'border-stream-border bg-stream-soft text-text-primary',
    stepActive: 'text-stream-text',
    callout: 'border-stream-border/70 bg-stream-soft/60 text-stream-text',
    starHead: '#9146FF',
    starTrail: '#B380FF'
  },
  accent: {
    pill: 'border-accent-border bg-accent-soft text-accent-text',
    tabActive: 'border-accent-border bg-accent-soft text-text-primary',
    stepActive: 'text-accent-text',
    callout: 'border-accent-border/70 bg-accent-soft/60 text-accent-text',
    starHead: '#FF0033',
    starTrail: '#F59E0B'
  },
  verified: {
    pill: 'border-verified-border bg-verified-soft text-verified-text',
    tabActive: 'border-verified-border bg-verified-soft text-text-primary',
    stepActive: 'text-verified-text',
    callout: 'border-verified-border/70 bg-verified-soft/60 text-verified-text',
    starHead: '#10B981',
    starTrail: '#34D399'
  }
};

function DashboardTabIcon({ id, className }: { id: DashboardTabId; className?: string }) {
  if (id === 'live') return <Activity className={className} strokeWidth={1.75} aria-hidden="true" />;
  if (id === 'studio') return <Sliders className={className} strokeWidth={1.75} aria-hidden="true" />;
  return <ShieldCheck className={className} strokeWidth={1.75} aria-hidden="true" />;
}

export function LiveProductionWalkthrough() {
  const [viewMode, setViewMode] = useState<ShowcaseViewMode>('workspace');
  const [activeTabIdx, setActiveTabIdx] = useState(0);
  const [activeStageIdx, setActiveStageIdx] = useState(0);
  const [lightboxOpen, setLightboxOpen] = useState(false);
  const prefersReducedMotion = useReducedMotion();

  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const zoomButtonRef = useRef<HTMLButtonElement | null>(null);
  const closeButtonRef = useRef<HTMLButtonElement | null>(null);
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const restoreFocusRef = useRef<HTMLElement | null>(null);

  const isWorkspace = viewMode === 'workspace';
  const totalItems = isWorkspace ? DASHBOARD_TABS.length : LIVE_PIPELINE_CAPTURES.length;
  const activeIndex = isWorkspace ? activeTabIdx : activeStageIdx;

  const activeDashboardTab = DASHBOARD_TABS[activeTabIdx] ?? DASHBOARD_TABS[0];
  const activePipelineStage = LIVE_PIPELINE_CAPTURES[activeStageIdx] ?? LIVE_PIPELINE_CAPTURES[0];

  const activeTone: DashboardTone = isWorkspace
    ? activeDashboardTab.tone
    : activePipelineStage.tone;
  const toneStyle = TONE_STYLES[activeTone];

  const activeUrl = isWorkspace
    ? activeDashboardTab.url
    : `http://127.0.0.1:3000/live#live`;

  const activeImageSrc = isWorkspace
    ? activeDashboardTab.imageSrc
    : activePipelineStage.imageSrc;
  const activeImageAlt = isWorkspace
    ? activeDashboardTab.imageAlt
    : activePipelineStage.imageAlt;
  const activeImageKey = isWorkspace
    ? `workspace-${activeDashboardTab.id}`
    : `pipeline-${activePipelineStage.id}`;
  const activeTitle = isWorkspace
    ? `${activeDashboardTab.label} (${activeDashboardTab.hash})`
    : activePipelineStage.shortTitle;
  const activeBadge = isWorkspace
    ? activeDashboardTab.statusPill
    : activePipelineStage.stagePill;
  const activeSummary = isWorkspace
    ? activeDashboardTab.summary
    : activePipelineStage.summary;

  const selectIndex = (nextIndex: number) => {
    const wrapped = (nextIndex + totalItems) % totalItems;
    if (isWorkspace) setActiveTabIdx(wrapped);
    else setActiveStageIdx(wrapped);
  };

  const openLightbox = () => {
    restoreFocusRef.current =
      (document.activeElement as HTMLElement | null) ?? zoomButtonRef.current;
    setLightboxOpen(true);
  };

  const closeLightbox = () => {
    setLightboxOpen(false);
  };

  const handleTabKeyDown = (event: ReactKeyboardEvent<HTMLButtonElement>, index: number) => {
    let nextIndex: number | null = null;
    if (event.key === 'ArrowRight') nextIndex = (index + 1) % totalItems;
    else if (event.key === 'ArrowLeft') nextIndex = (index - 1 + totalItems) % totalItems;
    else if (event.key === 'Home') nextIndex = 0;
    else if (event.key === 'End') nextIndex = totalItems - 1;

    if (nextIndex !== null) {
      event.preventDefault();
      selectIndex(nextIndex);
      tabRefs.current[nextIndex]?.focus();
    }
  };

  useEffect(() => {
    if (!lightboxOpen) return;

    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';

    const rafId = window.requestAnimationFrame(() => {
      closeButtonRef.current?.focus();
    });

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        setLightboxOpen(false);
        return;
      }
      if (event.key === 'ArrowRight') {
        event.preventDefault();
        if (isWorkspace) {
          setActiveTabIdx(prev => (prev + 1) % DASHBOARD_TABS.length);
        } else {
          setActiveStageIdx(prev => (prev + 1) % LIVE_PIPELINE_CAPTURES.length);
        }
        return;
      }
      if (event.key === 'ArrowLeft') {
        event.preventDefault();
        if (isWorkspace) {
          setActiveTabIdx(prev => (prev - 1 + DASHBOARD_TABS.length) % DASHBOARD_TABS.length);
        } else {
          setActiveStageIdx(
            prev => (prev - 1 + LIVE_PIPELINE_CAPTURES.length) % LIVE_PIPELINE_CAPTURES.length
          );
        }
        return;
      }
      if (event.key === 'Tab' && dialogRef.current) {
        const focusable = Array.from(
          dialogRef.current.querySelectorAll<HTMLElement>(
            'button:not(:disabled), [href], [tabindex]:not([tabindex="-1"])'
          )
        );
        if (!focusable.length) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };

    window.addEventListener('keydown', onKeyDown);

    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener('keydown', onKeyDown);
      document.body.style.overflow = previousOverflow;
      restoreFocusRef.current?.focus();
    };
  }, [lightboxOpen, isWorkspace]);

  return (
    <section
      id="live-walkthrough"
      aria-labelledby="live-walkthrough-heading"
      className="border-b border-border-hairline bg-bg-base py-20 lg:py-28"
    >
      <div className="mx-auto max-w-6xl px-6">
        {/* Section Header + Mode Switcher */}
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
          <div className="min-w-0 max-w-2xl">
            <div className="inline-flex flex-wrap items-center gap-2 rounded-md border border-verified-border bg-verified-soft px-2.5 py-1 text-xs font-medium text-verified-text">
              <Radio className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              <span translate="no" className="font-mono">
                127.0.0.1:3000/live
              </span>
              <span className="h-3 w-px bg-verified-border" aria-hidden="true" />
              <span>Unified 3-Tab Localhost SPA</span>
            </div>

            <h2
              id="live-walkthrough-heading"
              className="font-display mt-3 text-[clamp(1.75rem,3vw,2.5rem)] font-semibold leading-[1.12] tracking-[-0.025em] text-text-primary"
            >
              <BlurText
                text="One localhost console for live MCP runs, NLE calibration, and GPU health"
                delay={36}
                stepDuration={0.26}
              />
            </h2>
          </div>

          <div className="flex flex-col items-start gap-3 lg:items-end">
            <p className="max-w-md text-sm leading-[1.55] text-text-secondary lg:text-right">
              Auto-launched by{' '}
              <code translate="no" className="font-mono text-xs text-text-primary">
                quik-clip-mcp
              </code>{' '}
              or opened via{' '}
              <code translate="no" className="font-mono text-xs text-text-primary">
                quik-clip ui
              </code>
              . Switch between all three tabs or inspect a real 3h 51m Twitch VOD run live.
            </p>

            {/* Secondary Mode Toggle: 3-Tab Workspace vs Live Pipeline Progression */}
            <div
              role="group"
              aria-label="Dashboard showcase view mode"
              className="inline-flex rounded-xl border border-border-hairline bg-bg-surface p-1"
            >
              <button
                type="button"
                aria-pressed={isWorkspace}
                onClick={() => setViewMode('workspace')}
                className={`inline-flex min-h-[40px] cursor-pointer touch-manipulation items-center gap-2 rounded-lg px-3.5 text-xs font-medium transition-[background-color,color,border-color] duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-text-primary ${
                  isWorkspace
                    ? 'bg-bg-elevated text-text-primary shadow-[inset_0_1px_0_var(--color-border-specular)]'
                    : 'text-text-secondary hover:text-text-primary'
                }`}
              >
                <Layers className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                <span>3-Tab Workspace</span>
              </button>
              <button
                type="button"
                aria-pressed={!isWorkspace}
                onClick={() => setViewMode('pipeline')}
                className={`inline-flex min-h-[40px] cursor-pointer touch-manipulation items-center gap-2 rounded-lg px-3.5 text-xs font-medium transition-[background-color,color,border-color] duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-text-primary ${
                  !isWorkspace
                    ? 'bg-bg-elevated text-text-primary shadow-[inset_0_1px_0_var(--color-border-specular)]'
                    : 'text-text-secondary hover:text-text-primary'
                }`}
              >
                <Activity className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                <span>Live Pipeline Progression</span>
              </button>
            </div>
          </div>
        </div>

        {/* Interactive Switcher Strip (3-Tab Dashboard OR 3-Stage Pipeline Run) */}
        <div
          className="mt-8 grid grid-cols-1 gap-2.5 md:grid-cols-3"
          role="tablist"
          aria-label={
            isWorkspace
              ? 'Unified localhost dashboard tabs'
              : 'Live production pipeline progression stages'
          }
        >
          {isWorkspace
            ? DASHBOARD_TABS.map((tab, idx) => {
                const selected = idx === activeTabIdx;
                const style = TONE_STYLES[tab.tone];
                return (
                  <button
                    key={tab.id}
                    ref={el => {
                      tabRefs.current[idx] = el;
                    }}
                    id={`dashboard-tab-${tab.id}`}
                    type="button"
                    role="tab"
                    aria-selected={selected}
                    aria-controls={`dashboard-panel-${tab.id}`}
                    tabIndex={selected ? 0 : -1}
                    onClick={() => setActiveTabIdx(idx)}
                    onKeyDown={event => handleTabKeyDown(event, idx)}
                    className={`group flex min-h-[80px] w-full min-w-0 cursor-pointer touch-manipulation flex-col justify-between gap-2.5 rounded-xl border px-4 py-3.5 text-left transition-[background-color,border-color,color,transform] duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-text-primary ${
                      selected
                        ? style.tabActive
                        : 'border-border-hairline bg-bg-surface text-text-secondary hover:border-border-hover hover:bg-bg-raised hover:text-text-primary'
                    }`}
                  >
                    <div className="flex w-full items-center justify-between gap-2">
                      <span
                        className={`inline-flex items-center gap-1.5 font-mono text-xs font-medium ${
                          selected
                            ? style.stepActive
                            : 'text-text-muted group-hover:text-text-secondary'
                        }`}
                      >
                        <DashboardTabIcon id={tab.id} className="h-3.5 w-3.5 shrink-0" />
                        <span translate="no">{tab.hash}</span>
                      </span>
                      <span
                        className={`rounded-md border px-2 py-0.5 font-mono text-xs font-medium ${
                          selected
                            ? style.pill
                            : 'border-border-hairline bg-bg-base/70 text-text-secondary'
                        }`}
                      >
                        {tab.shortTag}
                      </span>
                    </div>

                    <span className="font-display text-sm font-semibold leading-snug tracking-[-0.01em] text-text-primary sm:text-[0.95rem]">
                      {tab.label}
                    </span>
                  </button>
                );
              })
            : LIVE_PIPELINE_CAPTURES.map((stage, idx) => {
                const selected = idx === activeStageIdx;
                const style = TONE_STYLES[stage.tone];
                return (
                  <button
                    key={stage.id}
                    ref={el => {
                      tabRefs.current[idx] = el;
                    }}
                    id={`walkthrough-tab-${stage.id}`}
                    type="button"
                    role="tab"
                    aria-selected={selected}
                    aria-controls={`walkthrough-panel-${stage.id}`}
                    tabIndex={selected ? 0 : -1}
                    onClick={() => setActiveStageIdx(idx)}
                    onKeyDown={event => handleTabKeyDown(event, idx)}
                    className={`group flex min-h-[80px] w-full min-w-0 cursor-pointer touch-manipulation flex-col justify-between gap-2.5 rounded-xl border px-4 py-3.5 text-left transition-[background-color,border-color,color,transform] duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-text-primary ${
                      selected
                        ? style.tabActive
                        : 'border-border-hairline bg-bg-surface text-text-secondary hover:border-border-hover hover:bg-bg-raised hover:text-text-primary'
                    }`}
                  >
                    <div className="flex w-full items-center justify-between gap-2">
                      <span
                        className={`font-mono tabular text-xs font-medium ${
                          selected
                            ? style.stepActive
                            : 'text-text-muted group-hover:text-text-secondary'
                        }`}
                      >
                        Stage {stage.step}
                      </span>
                      <span
                        className={`rounded-md border px-2 py-0.5 font-mono tabular text-xs font-medium ${
                          selected
                            ? style.pill
                            : 'border-border-hairline bg-bg-base/70 text-text-secondary'
                        }`}
                      >
                        {stage.progressLabel}
                      </span>
                    </div>

                    <span className="font-display text-sm font-semibold leading-snug tracking-[-0.01em] text-text-primary sm:text-[0.95rem]">
                      {stage.shortTitle}
                    </span>
                  </button>
                );
              })}
        </div>

        {/* Obsidian Browser-Chrome Monitor Frame */}
        <AnimatedContent distance={22} duration={0.45} className="mt-5">
          <div
            id={
              isWorkspace
                ? `dashboard-panel-${activeDashboardTab.id}`
                : `walkthrough-panel-${activePipelineStage.id}`
            }
            role="tabpanel"
            aria-labelledby={
              isWorkspace
                ? `dashboard-tab-${activeDashboardTab.id}`
                : `walkthrough-tab-${activePipelineStage.id}`
            }
          >
            <StarBorder
              as="div"
              color={toneStyle.starHead}
              trailColor={toneStyle.starTrail}
              radius={20}
              thickness={1.5}
              duration={6.5}
              glow={0.5}
              hover="brighten"
              backgroundColor="var(--color-bg-surface)"
              borderColor="var(--color-border-hover)"
              className="w-full overflow-hidden shadow-[0_28px_72px_-24px_var(--color-shadow-deep)]"
            >
              {/* Obsidian Browser Chrome Top Bar */}
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border-hairline bg-bg-raised/90 px-4 py-2.5 sm:px-5">
                <div className="flex min-w-0 flex-wrap items-center gap-2.5">
                  {/* Minimal obsidian window traffic indicators */}
                  <div className="hidden items-center gap-1.5 sm:flex" aria-hidden="true">
                    <span className="h-2.5 w-2.5 rounded-full bg-border-strong" />
                    <span className="h-2.5 w-2.5 rounded-full bg-border-hover" />
                    <span className="h-2.5 w-2.5 rounded-full bg-border-hover" />
                  </div>

                  {/* Live Localhost URL Address Pill with DecryptedText */}
                  <div
                    translate="no"
                    className="inline-flex min-w-0 max-w-full items-center gap-2 rounded-lg border border-border-hairline bg-bg-base px-3 py-1.5 font-mono text-xs text-text-primary"
                  >
                    <Radio
                      className="h-3.5 w-3.5 shrink-0 text-verified-text"
                      strokeWidth={1.75}
                      aria-hidden="true"
                    />
                    <DecryptedText
                      text={activeUrl}
                      animateOn="change"
                      speed={22}
                      sequential={true}
                      revealDirection="start"
                      className="text-text-primary"
                      encryptedClassName="text-text-muted"
                    />
                  </div>

                  {/* Semantic Status Badge */}
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 font-mono text-xs font-medium ${toneStyle.pill}`}
                  >
                    {activeTone === 'verified' ? (
                      <CheckCircle2
                        className="h-3.5 w-3.5 shrink-0"
                        strokeWidth={1.75}
                        aria-hidden="true"
                      />
                    ) : activeTone === 'accent' ? (
                      <Cpu
                        className="h-3.5 w-3.5 shrink-0"
                        strokeWidth={1.75}
                        aria-hidden="true"
                      />
                    ) : (
                      <Sparkles
                        className="h-3.5 w-3.5 shrink-0"
                        strokeWidth={1.75}
                        aria-hidden="true"
                      />
                    )}
                    <span>{activeBadge}</span>
                  </span>
                </div>

                <button
                  ref={zoomButtonRef}
                  type="button"
                  onClick={openLightbox}
                  className="inline-flex min-h-[44px] shrink-0 cursor-pointer touch-manipulation items-center gap-2 rounded-lg border border-border-hover bg-bg-base px-3.5 text-xs font-medium text-text-primary transition-[background-color,border-color,color,transform] duration-150 hover:border-border-strong hover:bg-bg-elevated focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-text-primary"
                >
                  <Maximize2
                    className="h-3.5 w-3.5 shrink-0 text-text-secondary"
                    strokeWidth={1.75}
                    aria-hidden="true"
                  />
                  <span>Inspect Fullscreen</span>
                </button>
              </div>

              {/* Real 1440x900 Screenshot Stage (Click-to-Expand) */}
              <figure className="relative m-0 bg-bg-base">
                <button
                  type="button"
                  onClick={openLightbox}
                  aria-label={`Expand ${activeTitle} screenshot to fullscreen`}
                  className="group relative block aspect-[16/10] w-full cursor-zoom-in overflow-hidden bg-bg-base text-left focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-text-primary"
                >
                  <AnimatePresence mode="wait" initial={false}>
                    <motion.img
                      key={activeImageKey}
                      src={activeImageSrc}
                      alt={activeImageAlt}
                      width={1440}
                      height={900}
                      loading={activeImageKey === 'workspace-live' ? 'eager' : 'lazy'}
                      decoding="async"
                      initial={
                        prefersReducedMotion
                          ? { opacity: 1 }
                          : { opacity: 0, scale: 0.985 }
                      }
                      animate={{ opacity: 1, scale: 1 }}
                      exit={prefersReducedMotion ? { opacity: 1 } : { opacity: 0 }}
                      transition={{
                        duration: prefersReducedMotion ? 0.01 : 0.2,
                        ease: [0.16, 1, 0.3, 1]
                      }}
                      className="block h-full w-full object-cover object-top"
                    />
                  </AnimatePresence>

                  {/* Subtle bottom-right hover zoom cue */}
                  <span
                    aria-hidden="true"
                    className="pointer-events-none absolute right-3.5 bottom-3.5 inline-flex items-center gap-1.5 rounded-lg border border-border-hover bg-bg-glass-strong px-2.5 py-1.5 font-mono text-xs text-text-primary opacity-0 backdrop-blur-md transition-opacity duration-150 group-hover:opacity-100 group-focus-visible:opacity-100"
                  >
                    <Maximize2 className="h-3.5 w-3.5 shrink-0 text-text-secondary" strokeWidth={1.75} />
                    <span>1440×900</span>
                  </span>
                </button>

                {/* Active Tab / Stage Feature Callouts + Stepper Footer */}
                <figcaption className="flex flex-col gap-4 border-t border-border-hairline bg-bg-surface px-4 py-4 sm:px-5 sm:py-5">
                  <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
                    <div className="min-w-0 flex-1">
                      {isWorkspace ? (
                        <>
                          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 font-mono tabular text-xs text-text-muted">
                            {activeDashboardTab.telemetry.map(item => (
                              <span key={item.label}>
                                {item.label}:{' '}
                                <strong className="font-medium text-text-primary">
                                  {item.value}
                                </strong>
                              </span>
                            ))}
                          </div>
                          <p className="mt-2 max-w-[76ch] text-sm leading-relaxed text-text-secondary">
                            {activeDashboardTab.summary}
                          </p>
                        </>
                      ) : (
                        <>
                          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 font-mono tabular text-xs text-text-muted">
                            <span>
                              Elapsed:{' '}
                              <strong className="font-medium text-text-primary">
                                {activePipelineStage.elapsed}
                              </strong>
                            </span>
                            <span>
                              Progress:{' '}
                              <strong className="font-medium text-text-primary">
                                {activePipelineStage.clips}
                              </strong>
                            </span>
                            <span>
                              Score:{' '}
                              <strong className="font-medium text-gold">
                                {activePipelineStage.virality}
                              </strong>
                            </span>
                          </div>
                          <p className="mt-2 max-w-[76ch] text-sm leading-relaxed text-text-secondary">
                            {activePipelineStage.summary}
                          </p>
                        </>
                      )}
                    </div>

                    <div className="flex shrink-0 items-center gap-2">
                      <button
                        type="button"
                        onClick={() => selectIndex(activeIndex - 1)}
                        aria-label={isWorkspace ? 'Previous dashboard tab' : 'Previous pipeline stage'}
                        className="inline-flex h-11 w-11 min-h-[44px] min-w-[44px] cursor-pointer touch-manipulation items-center justify-center rounded-lg border border-border-hover bg-bg-raised text-text-primary transition-[background-color,border-color,transform] duration-150 hover:border-border-strong hover:bg-bg-elevated focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-text-primary"
                      >
                        <ChevronLeft className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                      </button>
                      <span className="min-w-[3.25rem] text-center font-mono tabular text-xs text-text-secondary">
                        {activeIndex + 1} / {totalItems}
                      </span>
                      <button
                        type="button"
                        onClick={() => selectIndex(activeIndex + 1)}
                        aria-label={isWorkspace ? 'Next dashboard tab' : 'Next pipeline stage'}
                        className="inline-flex h-11 w-11 min-h-[44px] min-w-[44px] cursor-pointer touch-manipulation items-center justify-center rounded-lg border border-border-hover bg-bg-raised text-text-primary transition-[background-color,border-color,transform] duration-150 hover:border-border-strong hover:bg-bg-elevated focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-text-primary"
                      >
                        <ChevronRight className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                      </button>
                    </div>
                  </div>

                  {/* Feature Callout Pills Row (3-Tab Workspace mode) */}
                  {isWorkspace && (
                    <ul
                      aria-label={`${activeDashboardTab.label} highlights`}
                      className="flex flex-wrap items-center gap-2 border-t border-border-hairline pt-3.5"
                    >
                      {activeDashboardTab.callouts.map(callout => (
                        <li
                          key={callout}
                          className={`rounded-md border px-2.5 py-1 font-mono text-xs font-medium ${toneStyle.callout}`}
                        >
                          {callout}
                        </li>
                      ))}
                    </ul>
                  )}
                </figcaption>
              </figure>
            </StarBorder>
          </div>
        </AnimatedContent>

        {/* Compact 4-item Unified Dashboard & Hardware Telemetry Strip */}
        <AnimatedContent distance={16} delay={0.08} duration={0.4} className="mt-5">
          <dl
            aria-label="Unified 3-tab dashboard and local GPU telemetry"
            className="grid grid-cols-1 gap-px overflow-hidden rounded-xl border border-border-hairline bg-border-hairline shadow-[inset_0_1px_0_var(--color-border-specular)] sm:grid-cols-2 lg:grid-cols-4"
          >
            {REAL_RUN_TELEMETRY.map(item => (
              <div key={item.label} className="min-w-0 bg-bg-surface px-4 py-3.5 sm:px-5">
                <dt className="text-xs font-medium text-text-muted">{item.label}</dt>
                <dd className="mt-1 font-mono tabular text-sm font-medium text-text-primary">
                  {item.value}
                </dd>
                <dd className="mt-0.5 font-mono text-xs text-text-secondary">{item.detail}</dd>
              </div>
            ))}
          </dl>
        </AnimatedContent>
      </div>

      {/* Accessible Fullscreen Lightbox Modal */}
      <AnimatePresence>
        {lightboxOpen && (
          <motion.div
            key="walkthrough-lightbox-backdrop"
            initial={prefersReducedMotion ? { opacity: 1 } : { opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={prefersReducedMotion ? { opacity: 0 } : { opacity: 0 }}
            transition={{
              duration: prefersReducedMotion ? 0.01 : 0.18,
              ease: [0.23, 1, 0.32, 1]
            }}
            onClick={event => {
              if (event.target === event.currentTarget) {
                closeLightbox();
              }
            }}
            className="fixed inset-0 z-[70] flex items-center justify-center bg-bg-base/90 p-3 backdrop-blur-md sm:p-6"
          >
            <motion.div
              ref={dialogRef}
              role="dialog"
              aria-modal="true"
              aria-labelledby="walkthrough-lightbox-title"
              aria-describedby="walkthrough-lightbox-desc"
              initial={
                prefersReducedMotion
                  ? { opacity: 1, scale: 1 }
                  : { opacity: 0, scale: 0.96 }
              }
              animate={{ opacity: 1, scale: 1 }}
              exit={
                prefersReducedMotion
                  ? { opacity: 0, scale: 1 }
                  : { opacity: 0, scale: 0.96 }
              }
              transition={{
                duration: prefersReducedMotion ? 0.01 : 0.22,
                ease: [0.16, 1, 0.3, 1]
              }}
              className="flex max-h-[94dvh] w-full max-w-[1440px] flex-col overflow-hidden rounded-2xl border border-border-strong bg-bg-surface shadow-[0_32px_96px_-16px_var(--color-shadow-deep)]"
            >
              {/* Modal top bar with quick tab switcher */}
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border-hairline bg-bg-raised px-4 py-3 sm:px-5">
                <div className="flex min-w-0 flex-wrap items-center gap-2.5">
                  <span className="font-mono tabular text-xs text-text-muted">
                    0{activeIndex + 1} / 0{totalItems}
                  </span>
                  <h3
                    id="walkthrough-lightbox-title"
                    className="font-display text-sm font-semibold text-text-primary sm:text-base"
                  >
                    {activeTitle}
                  </h3>
                  <span
                    className={`inline-flex items-center rounded-md border px-2 py-0.5 font-mono text-xs font-medium ${toneStyle.pill}`}
                  >
                    {activeBadge}
                  </span>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {isWorkspace && (
                    <div className="hidden items-center gap-1 rounded-lg border border-border-hairline bg-bg-base p-1 md:flex">
                      {DASHBOARD_TABS.map((tab, idx) => (
                        <button
                          key={tab.id}
                          type="button"
                          onClick={() => setActiveTabIdx(idx)}
                          className={`min-h-[34px] cursor-pointer rounded-md px-2.5 font-mono text-xs font-medium transition-colors duration-150 ${
                            idx === activeTabIdx
                              ? 'bg-bg-elevated text-text-primary'
                              : 'text-text-secondary hover:text-text-primary'
                          }`}
                        >
                          {tab.hash}
                        </button>
                      ))}
                    </div>
                  )}

                  <button
                    type="button"
                    onClick={() => selectIndex(activeIndex - 1)}
                    aria-label="Previous screenshot"
                    className="inline-flex h-11 w-11 min-h-[44px] min-w-[44px] cursor-pointer touch-manipulation items-center justify-center rounded-lg border border-border-hover bg-bg-surface text-text-primary transition-[background-color,border-color,transform] duration-150 hover:border-border-strong hover:bg-bg-elevated focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-text-primary"
                  >
                    <ChevronLeft className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    onClick={() => selectIndex(activeIndex + 1)}
                    aria-label="Next screenshot"
                    className="inline-flex h-11 w-11 min-h-[44px] min-w-[44px] cursor-pointer touch-manipulation items-center justify-center rounded-lg border border-border-hover bg-bg-surface text-text-primary transition-[background-color,border-color,transform] duration-150 hover:border-border-strong hover:bg-bg-elevated focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-text-primary"
                  >
                    <ChevronRight className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                  </button>
                  <button
                    ref={closeButtonRef}
                    type="button"
                    onClick={closeLightbox}
                    aria-label="Close fullscreen preview"
                    className="inline-flex h-11 min-h-[44px] min-w-[44px] cursor-pointer touch-manipulation items-center justify-center gap-1.5 rounded-lg border border-border-hover bg-bg-surface px-3 text-xs font-medium text-text-primary transition-[background-color,border-color,transform] duration-150 hover:border-border-strong hover:bg-bg-elevated focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-text-primary"
                  >
                    <X className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                    <span className="hidden sm:inline">Close</span>
                    <kbd className="kbd-cap hidden sm:inline-flex">Esc</kbd>
                  </button>
                </div>
              </div>

              {/* Fullscreen image area */}
              <div className="flex min-h-0 flex-1 items-center justify-center overflow-auto bg-bg-base p-2 sm:p-4">
                <img
                  src={activeImageSrc}
                  alt={activeImageAlt}
                  width={1440}
                  height={900}
                  className="max-h-[76dvh] w-auto max-w-full rounded-lg border border-border-hairline object-contain"
                />
              </div>

              {/* Modal description footer */}
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border-hairline bg-bg-surface px-4 py-3 sm:px-5">
                <p
                  id="walkthrough-lightbox-desc"
                  className="max-w-[78ch] text-xs leading-relaxed text-text-secondary sm:text-sm"
                >
                  {activeSummary}
                </p>
                <div className="flex shrink-0 flex-wrap items-center gap-x-3 gap-y-1 font-mono tabular text-xs text-text-muted">
                  <span>1440×900</span>
                  <span translate="no">{activeUrl}</span>
                </div>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}
