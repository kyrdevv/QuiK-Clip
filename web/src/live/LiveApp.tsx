import { useCallback, useEffect, useMemo, useState } from 'react';
import { AlertTriangle, Database, FlaskConical, RefreshCw, ShieldCheck, X } from 'lucide-react';
import BroadcastHeader from './components/BroadcastHeader';
import ClipsShowcasePanel from './components/ClipsShowcasePanel';
import JobQueuePanel from './components/JobQueuePanel';
import McpAgentBanner from './components/McpAgentBanner';
import PipelineHeroStage from './components/PipelineHeroStage';
import PrivacyPolicyModal from './components/PrivacyPolicyModal';
import QuickLaunchModal from './components/QuickLaunchModal';
import SettingsStatusView from './components/SettingsStatusView';
import StudioWorkbenchView from './components/StudioWorkbenchView';
import TelemetryStrip from './components/TelemetryStrip';
import { buildDemoSnapshot } from './data/demoSnapshot';
import { useLiveStream } from './hooks/useLiveStream';
import type { DashboardTab, JobFilter, LiveClipItem, LiveJob, LiveSnapshot } from './types';
import { formatRelativeTime } from './utils/format';

const EMPTY_SNAPSHOT: LiveSnapshot = {
  ok: true,
  server_time: '',
  version: '3.4.0',
  db_path: '',
  summary: {
    total_jobs: 0,
    active_count: 0,
    queued_count: 0,
    running_count: 0,
    completed_count: 0,
    failed_count: 0,
    cancelled_count: 0,
    total_clips_produced: 0,
    avg_virality: null,
    mcp_connected_count: 0,
  },
  active_jobs: [],
  recent_jobs: [],
  clips_feed: [],
  health: {},
};

function parseHashTab(): DashboardTab {
  if (typeof window === 'undefined') return 'live';
  const h = window.location.hash.replace(/^#/, '').trim().toLowerCase();
  if (h === 'studio' || h === 'settings' || h === 'live') return h;
  return 'live';
}

export default function LiveApp() {
  const [activeTab, setActiveTab] = useState<DashboardTab>(() => parseHashTab());
  const [mcpDrawerOpen, setMcpDrawerOpen] = useState(false);

  const [demoMode, setDemoMode] = useState(false);
  const [demoTick, setDemoTick] = useState(0);

  const { snapshot: liveSnapshot, connectionStatus, lastUpdatedAt, error, refreshNow } =
    useLiveStream(demoMode);

  const [manualJobId, setManualJobId] = useState<string | null>(null);
  const [jobFilter, setJobFilter] = useState<JobFilter>('all');
  const [filterClipsByJob, setFilterClipsByJob] = useState(false);
  const [selectedClip, setSelectedClip] = useState<LiveClipItem | null>(null);
  const [newJobModalOpen, setNewJobModalOpen] = useState(false);
  const [privacyModalOpen, setPrivacyModalOpen] = useState(false);
  const [cancellingJobId, setCancellingJobId] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  // Sync URL hash <-> activeTab
  useEffect(() => {
    const onHashChange = () => {
      setActiveTab(parseHashTab());
    };
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  const handleTabChange = useCallback((nextTab: DashboardTab) => {
    setActiveTab(nextTab);
    if (typeof window !== 'undefined') {
      const targetHash = `#${nextTab}`;
      if (window.location.hash !== targetHash) {
        window.history.replaceState(null, '', targetHash);
      }
    }
  }, []);

  const handleToggleMcpDrawer = useCallback(() => {
    setMcpDrawerOpen((prev) => {
      const next = !prev;
      if (next && activeTab === 'live') {
        window.requestAnimationFrame(() => {
          document.getElementById('mcp-agent-panel')?.scrollIntoView({
            behavior: 'smooth',
            block: 'nearest',
          });
        });
      }
      return next;
    });
  }, [activeTab]);

  useEffect(() => {
    if (!demoMode) return;
    const id = window.setInterval(() => {
      setDemoTick((t) => t + 1);
    }, 2000);
    return () => window.clearInterval(id);
  }, [demoMode]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !newJobModalOpen && !privacyModalOpen && selectedClip) {
        setSelectedClip(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [newJobModalOpen, privacyModalOpen, selectedClip]);

  const activeSnapshot = useMemo<LiveSnapshot>(() => {
    if (demoMode) return buildDemoSnapshot(demoTick);
    return liveSnapshot ?? EMPTY_SNAPSHOT;
  }, [demoMode, demoTick, liveSnapshot]);

  // Deduplicated job list preserving active jobs first, then recent jobs
  const allJobs = useMemo<LiveJob[]>(() => {
    const map = new Map<string, LiveJob>();
    for (const job of activeSnapshot.active_jobs) {
      map.set(job.job_id, job);
    }
    for (const job of activeSnapshot.recent_jobs) {
      if (!map.has(job.job_id)) {
        map.set(job.job_id, job);
      }
    }
    return Array.from(map.values());
  }, [activeSnapshot.active_jobs, activeSnapshot.recent_jobs]);

  // Selected job: manual pick if still present, otherwise follow first active job, else standby (null)
  const selectedJob = useMemo<LiveJob | null>(() => {
    if (manualJobId) {
      const found = allJobs.find((j) => j.job_id === manualJobId);
      if (found) return found;
    }
    if (activeSnapshot.active_jobs.length > 0) {
      return activeSnapshot.active_jobs[0];
    }
    return null;
  }, [manualJobId, allJobs, activeSnapshot.active_jobs]);

  const handleToggleDemo = useCallback(() => {
    setDemoMode((prev) => {
      const next = !prev;
      setManualJobId(null);
      setSelectedClip(null);
      setFilterClipsByJob(false);
      setActionNotice(null);
      setDemoTick(0);
      return next;
    });
  }, []);

  const handleSelectJob = useCallback((jobId: string) => {
    setManualJobId((prev) => (prev === jobId ? prev : jobId));
  }, []);

  const handleCancelJob = useCallback(
    async (jobId: string) => {
      if (demoMode) {
        setActionNotice(
          `Demo mode: simulated stop confirmed for ${jobId}. Real jobs and backend queue are untouched.`
        );
        return;
      }
      setCancellingJobId(jobId);
      setActionNotice(null);
      try {
        const res = await fetch(`/api/jobs/${encodeURIComponent(jobId)}/cancel`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({}),
        });
        if (!res.ok) {
          const errBody = (await res.json().catch(() => ({}))) as { error?: string; detail?: string };
          throw new Error(errBody.error || errBody.detail || `Cancel failed (HTTP ${res.status})`);
        }
        await refreshNow();
      } catch (err) {
        setActionNotice(err instanceof Error ? err.message : 'Unable to cancel job');
      } finally {
        setCancellingJobId(null);
      }
    },
    [demoMode, refreshNow]
  );

  const handleJobLaunched = useCallback(
    (jobId?: string) => {
      if (demoMode) setDemoMode(false);
      if (jobId) {
        setManualJobId(jobId);
      }
      void refreshNow();
    },
    [demoMode, refreshNow]
  );

  return (
    <div className="live-shell-bg flex flex-col">
      {/* Unified Sticky Broadcast Header (3-Tab Switcher + Live MCP Agent Pill) */}
      <BroadcastHeader
        version={activeSnapshot.version}
        activeTab={activeTab}
        onTabChange={handleTabChange}
        connectionStatus={connectionStatus}
        mcp={activeSnapshot.mcp}
        mcpConnectedCount={activeSnapshot.summary.mcp_connected_count}
        mcpDrawerOpen={mcpDrawerOpen}
        onToggleMcpDrawer={handleToggleMcpDrawer}
        health={activeSnapshot.health}
        demoMode={demoMode}
        onToggleDemo={handleToggleDemo}
        onOpenNewJob={() => setNewJobModalOpen(true)}
      />

      {/* Main Control Room Workspace */}
      <main className="relative z-10 mx-auto flex w-full max-w-[1400px] flex-1 flex-col gap-5 px-4 py-5 sm:px-6 sm:py-6">
        {/* Simulated Preview Banner */}
        {demoMode && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--color-warn-border)] bg-[var(--color-warn-soft)] px-4 py-2.5 text-xs">
            <div className="flex items-center gap-2 text-[var(--color-warn)]">
              <FlaskConical className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              <span className="font-semibold">SIMULATED PREVIEW ACTIVE</span>
              <span className="hidden text-[var(--color-text-secondary)] sm:inline">
                Showing client-side demo telemetry. Real database, config.json, and active local jobs are untouched.
              </span>
            </div>
            <button
              type="button"
              onClick={handleToggleDemo}
              className="rounded-lg border border-[var(--color-warn-border)] bg-[rgba(9,8,12,0.55)] px-2.5 py-1 font-mono text-xs font-medium text-[var(--color-warn)] transition-colors duration-150 hover:bg-[rgba(9,8,12,0.85)]"
            >
              Return to Live Data
            </button>
          </div>
        )}

        {/* Demo Action Status Banner */}
        {demoMode && actionNotice && (
          <div
            role="status"
            aria-live="polite"
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--color-border-hover)] bg-[var(--color-bg-raised)] px-4 py-2.5 text-xs text-[var(--color-text-primary)]"
          >
            <div className="flex items-center gap-2">
              <FlaskConical className="h-4 w-4 shrink-0 text-[var(--color-warn)]" strokeWidth={1.75} aria-hidden="true" />
              <span>{actionNotice}</span>
            </div>
            <button
              type="button"
              onClick={() => setActionNotice(null)}
              className="inline-flex h-6 w-6 items-center justify-center rounded-md text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)]"
              aria-label="Dismiss demo status message"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        )}

        {/* Stream / Action Error Banner */}
        {!demoMode && (error || actionNotice) && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--color-down-border)] bg-[var(--color-down-soft)] px-4 py-2.5 text-xs text-[var(--color-text-primary)]"
          >
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 text-[var(--color-down-text)]" strokeWidth={1.75} aria-hidden="true" />
              <span>{actionNotice || `Telemetry connection warning: ${error}`}</span>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => void refreshNow()}
                className="inline-flex items-center gap-1 rounded-md border border-[var(--color-border-hover)] bg-[var(--color-bg-raised)] px-2.5 py-1 font-mono text-xs text-[var(--color-text-primary)] hover:bg-[var(--color-bg-elevated)]"
              >
                <RefreshCw className="h-3 w-3" aria-hidden="true" />
                <span>Retry</span>
              </button>
              {actionNotice && (
                <button
                  type="button"
                  onClick={() => setActionNotice(null)}
                  className="inline-flex h-6 w-6 items-center justify-center rounded-md text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)]"
                  aria-label="Dismiss alert"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              )}
            </div>
          </div>
        )}

        {/* Header-triggered MCP Connect Drawer when viewing Studio or Settings */}
        {mcpDrawerOpen && activeTab !== 'live' && (
          <McpAgentBanner
            mcp={activeSnapshot.mcp}
            fallbackConnectedCount={activeSnapshot.summary.mcp_connected_count}
            variant="full"
            forceExpanded
            onToggleExpand={() => setMcpDrawerOpen(false)}
          />
        )}

        {/* TAB 1: Live Production */}
        {activeTab === 'live' && (
          <>
            <McpAgentBanner
              mcp={activeSnapshot.mcp}
              fallbackConnectedCount={activeSnapshot.summary.mcp_connected_count}
              variant="full"
              forceExpanded={mcpDrawerOpen}
              onToggleExpand={() => setMcpDrawerOpen((prev) => !prev)}
            />

            <TelemetryStrip summary={activeSnapshot.summary} />

            <PipelineHeroStage
              selectedJob={selectedJob}
              activeJobs={activeSnapshot.active_jobs}
              totalJobs={activeSnapshot.summary.total_jobs}
              demoMode={demoMode}
              cancellingJobId={cancellingJobId}
              onSelectJob={handleSelectJob}
              onCancelJob={handleCancelJob}
              onOpenNewJob={() => setNewJobModalOpen(true)}
              onToggleDemo={handleToggleDemo}
            />

            <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,420px)_minmax(0,1fr)] lg:items-start">
              <JobQueuePanel
                jobs={allJobs}
                selectedJobId={selectedJob?.job_id ?? null}
                filter={jobFilter}
                onFilterChange={setJobFilter}
                onSelectJob={handleSelectJob}
              />

              <ClipsShowcasePanel
                clipsFeed={activeSnapshot.clips_feed}
                selectedJob={selectedJob}
                filterBySelectedJob={filterClipsByJob}
                onToggleFilterByJob={setFilterClipsByJob}
                selectedClip={selectedClip}
                onSelectClip={setSelectedClip}
                demoMode={demoMode}
              />
            </div>
          </>
        )}

        {/* TAB 2: Studio Workbench */}
        {activeTab === 'studio' && (
          <StudioWorkbenchView
            allJobs={allJobs}
            clipsFeed={activeSnapshot.clips_feed}
            mcp={activeSnapshot.mcp}
            mcpConnectedCount={activeSnapshot.summary.mcp_connected_count}
            demoMode={demoMode}
            onJobLaunched={handleJobLaunched}
            onNavigateLive={() => handleTabChange('live')}
            onRefreshLive={refreshNow}
          />
        )}

        {/* TAB 3: Settings & System Status */}
        {activeTab === 'settings' && <SettingsStatusView demoMode={demoMode} />}
      </main>

      {/* Broadcast Control Room Footer */}
      <footer className="relative z-10 mt-auto border-t border-[var(--color-border-hairline)] bg-[var(--color-bg-base)]">
        <div className="mx-auto flex max-w-[1400px] flex-wrap items-center justify-between gap-3 px-4 py-3 font-mono text-xs text-[var(--color-text-muted)] sm:px-6">
          <div className="flex flex-wrap items-center gap-3">
            <span className="inline-flex items-center gap-1.5">
              <Database className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              <span className="max-w-[260px] truncate" title={activeSnapshot.db_path || 'Local SQLite store'}>
                {activeSnapshot.db_path || 'Local SQLite telemetry'}
              </span>
            </span>
            {lastUpdatedAt && !demoMode && (
              <span className="tabular">Synced {formatRelativeTime(lastUpdatedAt)}</span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => setPrivacyModalOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--color-border-hairline)] bg-[var(--color-bg-surface)] px-2.5 py-1 text-xs text-[var(--color-text-secondary)] transition-colors duration-150 hover:border-[var(--color-border-hover)] hover:text-[var(--color-text-primary)]"
            >
              <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-[var(--color-ok)]" strokeWidth={1.75} aria-hidden="true" />
              <span>Privacy Policy</span>
            </button>
            <button
              type="button"
              onClick={handleToggleDemo}
              className="inline-flex items-center gap-1.5 rounded-md border border-[var(--color-border-hairline)] bg-[var(--color-bg-surface)] px-2.5 py-1 text-xs text-[var(--color-text-secondary)] transition-colors duration-150 hover:border-[var(--color-border-hover)] hover:text-[var(--color-text-primary)]"
            >
              <FlaskConical className="h-3.5 w-3.5 shrink-0 text-[var(--color-warn)]" strokeWidth={1.75} aria-hidden="true" />
              <span>{demoMode ? 'Exit Simulated Preview' : 'Preview Demo Telemetry'}</span>
            </button>
            <a
              href="/"
              className="text-xs text-[var(--color-text-muted)] transition-colors duration-150 hover:text-[var(--color-text-primary)]"
            >
              Classic Studio (/)
            </a>
          </div>
        </div>
      </footer>

      {/* Quick Launch Job Modal */}
      <QuickLaunchModal
        open={newJobModalOpen}
        onClose={() => setNewJobModalOpen(false)}
        onJobLaunched={handleJobLaunched}
      />

      {/* Local-First Privacy Policy Modal */}
      <PrivacyPolicyModal
        open={privacyModalOpen}
        onClose={() => setPrivacyModalOpen(false)}
        dbPath={activeSnapshot.db_path}
      />
    </div>
  );
}
