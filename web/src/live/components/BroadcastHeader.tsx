import {
  Activity,
  Bot,
  Cpu,
  FlaskConical,
  Plus,
  Radio,
  Settings2,
  Sliders,
  WifiOff,
} from 'lucide-react';
import type { ConnectionStatus, DashboardTab, LiveHealth, McpPresence } from '../types';

export interface BroadcastHeaderProps {
  version: string;
  activeTab: DashboardTab;
  onTabChange: (tab: DashboardTab) => void;
  connectionStatus: ConnectionStatus;
  mcp: McpPresence | undefined;
  mcpConnectedCount: number;
  mcpDrawerOpen: boolean;
  onToggleMcpDrawer: () => void;
  health: LiveHealth;
  demoMode: boolean;
  onToggleDemo: () => void;
  onOpenNewJob: () => void;
}

const NAV_TABS: { id: DashboardTab; label: string; shortLabel: string; icon: typeof Activity }[] = [
  { id: 'live', label: 'Live Production', shortLabel: 'Live', icon: Activity },
  { id: 'studio', label: 'Studio Workbench', shortLabel: 'Studio', icon: Sliders },
  { id: 'settings', label: 'Settings & Status', shortLabel: 'Settings', icon: Settings2 },
];

function compactGpuName(raw?: string): string {
  if (!raw) return 'CPU Local';
  return raw
    .replace(/^NVIDIA\s+GeForce\s+/i, '')
    .replace(/^NVIDIA\s+/i, '')
    .replace(/^AMD\s+Radeon\s+/i, 'Radeon ')
    .trim();
}

export default function BroadcastHeader({
  version,
  activeTab,
  onTabChange,
  connectionStatus,
  mcp,
  mcpConnectedCount,
  mcpDrawerOpen,
  onToggleMcpDrawer,
  health,
  demoMode,
  onToggleDemo,
  onOpenNewJob,
}: BroadcastHeaderProps) {
  const resolvedMcpState: McpPresence['state'] =
    mcp?.state ?? (mcpConnectedCount > 0 ? 'agent_connected' : 'server_ready');
  const connectedCount = mcp?.connected_agents ?? mcpConnectedCount;

  const mcpMeta =
    resolvedMcpState === 'agent_connected'
      ? {
          label: `MCP AGENT CONNECTED${connectedCount > 0 ? ` (${connectedCount})` : ''}`,
          shortLabel: `MCP LIVE (${connectedCount || 1})`,
          dotClass: 'live-signal-dot bg-[var(--color-ok)]',
          pillClass:
            'border-[var(--color-ok-border)] bg-[var(--color-ok-soft)] text-[var(--color-ok)] hover:bg-[rgba(0,229,180,0.18)]',
        }
      : resolvedMcpState === 'server_ready'
        ? {
            label: 'MCP READY · SEND LINK',
            shortLabel: 'MCP READY',
            dotClass: 'live-signal-dot-static bg-[var(--color-warn)]',
            pillClass:
              'border-[var(--color-warn-border)] bg-[var(--color-warn-soft)] text-[var(--color-warn)] hover:bg-[rgba(245,166,35,0.18)]',
          }
        : {
            label: 'MCP OFFLINE',
            shortLabel: 'MCP OFFLINE',
            dotClass: 'live-signal-dot-static bg-[var(--color-down)]',
            pillClass:
              'border-[var(--color-down-border)] bg-[var(--color-down-soft)] text-[var(--color-down-text)] hover:bg-[rgba(239,68,68,0.18)]',
          };

  const streamMeta = demoMode
    ? {
        label: 'DEMO',
        dotColor: 'bg-[var(--color-warn)]',
        textColor: 'text-[var(--color-warn)]',
        borderColor: 'border-[var(--color-warn-border)]',
        bgColor: 'bg-[var(--color-warn-soft)]',
      }
    : connectionStatus === 'live'
      ? {
          label: 'SSE LIVE',
          dotColor: 'bg-[var(--color-ok)]',
          textColor: 'text-[var(--color-ok)]',
          borderColor: 'border-[var(--color-ok-border)]',
          bgColor: 'bg-[var(--color-ok-soft)]',
        }
      : connectionStatus === 'polling'
        ? {
            label: 'POLLING',
            dotColor: 'bg-[var(--color-warn)]',
            textColor: 'text-[var(--color-warn)]',
            borderColor: 'border-[var(--color-warn-border)]',
            bgColor: 'bg-[var(--color-warn-soft)]',
          }
        : {
            label: connectionStatus === 'connecting' ? 'SYNCING' : 'RETRYING',
            dotColor: 'bg-[var(--color-down)]',
            textColor: 'text-[var(--color-down-text)]',
            borderColor: 'border-[var(--color-down-border)]',
            bgColor: 'bg-[var(--color-down-soft)]',
          };

  return (
    <header className="live-header-bar sticky top-0 z-40">
      <div className="mx-auto flex max-w-[1400px] flex-col gap-2.5 px-4 py-2.5 sm:px-6">
        {/* Top Row: Brand + 3-Tab Switcher + Telemetry & Primary CTA */}
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          {/* Brand Mark */}
          <div className="flex min-w-0 items-center gap-2.5">
            <button
              type="button"
              onClick={() => onTabChange('live')}
              className="flex items-center gap-2.5 rounded-lg text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--color-text-primary)]"
            >
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-[var(--color-border-hover)] bg-[var(--color-bg-raised)] shadow-[inset_0_1px_0_var(--color-border-specular)]">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                  <path d="M7 5.5L19 12L7 18.5V5.5Z" fill="#FF0033" />
                </svg>
              </span>
              <span className="font-display text-base font-bold tracking-[-0.02em] text-[var(--color-text-primary)]">
                QuiK-Clip
              </span>
            </button>
            {version && (
              <span className="hidden rounded-md border border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] px-1.5 py-0.5 font-mono text-xs leading-none text-[var(--color-text-muted)] sm:inline-block tabular">
                v{version}
              </span>
            )}
          </div>

          {/* Unified 3-Tab Segmented Switcher (Desktop inline) */}
          <nav
            aria-label="Workspace views"
            className="nav-segmented-rail hidden items-center gap-1 lg:inline-flex"
            role="tablist"
          >
            {NAV_TABS.map((tab) => {
              const Icon = tab.icon;
              const isActive = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={isActive}
                  onClick={() => onTabChange(tab.id)}
                  className={`nav-segmented-btn inline-flex h-8 items-center gap-2 rounded-lg px-3.5 text-sm font-medium ${
                    isActive
                      ? 'bg-[var(--color-bg-elevated)] text-[var(--color-text-primary)] shadow-[inset_0_1px_0_var(--color-border-specular)]'
                      : 'text-[var(--color-text-muted)] hover:bg-[var(--color-bg-raised)] hover:text-[var(--color-text-secondary)]'
                  }`}
                >
                  <Icon
                    className={`h-3.5 w-3.5 shrink-0 ${isActive ? 'text-[var(--color-text-primary)]' : 'text-[var(--color-text-muted)]'}`}
                    strokeWidth={1.75}
                    aria-hidden="true"
                  />
                  <span>{tab.label}</span>
                </button>
              );
            })}
          </nav>

          {/* Right Controls: MCP Pill + SSE Pill + GPU + Demo + New Job */}
          <div className="flex flex-wrap items-center gap-2">
            {/* Clickable Live MCP Agent Status Pill */}
            <button
              type="button"
              onClick={onToggleMcpDrawer}
              aria-expanded={mcpDrawerOpen}
              className={`inline-flex h-8 items-center gap-2 rounded-lg border px-2.5 font-mono text-xs font-medium transition-colors duration-150 ${mcpMeta.pillClass}`}
              title="Toggle MCP Agent connection details & copy prompt"
            >
              <span className={mcpMeta.dotClass} aria-hidden="true" />
              {resolvedMcpState === 'agent_connected' ? (
                <Bot className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              ) : (
                <Radio className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              )}
              <span className="hidden xl:inline tabular">{mcpMeta.label}</span>
              <span className="xl:hidden tabular">{mcpMeta.shortLabel}</span>
            </button>

            {/* SSE Connection Pill */}
            <div
              className={`hidden h-8 items-center gap-1.5 rounded-lg border px-2.5 font-mono text-xs font-medium sm:inline-flex ${streamMeta.borderColor} ${streamMeta.bgColor} ${streamMeta.textColor}`}
              role="status"
              aria-live="polite"
            >
              {connectionStatus === 'reconnecting' && !demoMode ? (
                <WifiOff className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              ) : (
                <span className={`live-signal-dot ${streamMeta.dotColor}`} aria-hidden="true" />
              )}
              <span className="tabular">{streamMeta.label}</span>
            </div>

            {/* Hardware / NVENC Pill */}
            <div className="hidden h-8 items-center gap-2 rounded-lg border border-[var(--color-border-hairline)] bg-[var(--color-bg-raised)] px-2.5 font-mono text-xs text-[var(--color-text-secondary)] 2xl:inline-flex">
              <Cpu className="h-3.5 w-3.5 shrink-0 text-[var(--color-text-muted)]" strokeWidth={1.75} aria-hidden="true" />
              <span className="max-w-[140px] truncate">{compactGpuName(health.gpu)}</span>
              {health.nvenc && (
                <span className="rounded bg-[var(--color-ok-soft)] px-1.5 py-0.5 text-xs leading-none font-medium text-[var(--color-ok)]">
                  NVENC
                </span>
              )}
            </div>

            {/* Demo Mode Toggle */}
            <button
              type="button"
              onClick={onToggleDemo}
              className={
                demoMode
                  ? 'inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--color-warn-border)] bg-[var(--color-warn-soft)] px-2.5 text-xs font-medium text-[var(--color-warn)] transition-colors duration-150 hover:bg-[rgba(245,166,35,0.2)]'
                  : 'inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--color-border-hairline)] bg-[var(--color-bg-surface)] px-2.5 text-xs font-medium text-[var(--color-text-muted)] transition-colors duration-150 hover:border-[var(--color-border-hover)] hover:bg-[var(--color-bg-raised)] hover:text-[var(--color-text-secondary)]'
              }
              aria-pressed={demoMode}
              title="Toggle simulated live telemetry preview"
            >
              <FlaskConical className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
              <span className="hidden md:inline">{demoMode ? 'Exit Demo' : 'Demo'}</span>
            </button>

            {/* Primary CTA */}
            <button
              type="button"
              onClick={onOpenNewJob}
              className="btn-primary inline-flex h-8 items-center gap-1.5 rounded-lg px-3 text-xs font-semibold sm:text-sm"
            >
              <Plus className="h-4 w-4 shrink-0" strokeWidth={2} aria-hidden="true" />
              <span>New Job</span>
            </button>
          </div>
        </div>

        {/* Mobile / Tablet 3-Tab Segmented Switcher */}
        <nav
          aria-label="Workspace views mobile"
          className="nav-segmented-rail grid grid-cols-3 gap-1 lg:hidden"
          role="tablist"
        >
          {NAV_TABS.map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={isActive}
                onClick={() => onTabChange(tab.id)}
                className={`nav-segmented-btn inline-flex h-8 items-center justify-center gap-1.5 rounded-lg px-2 text-xs font-medium sm:text-sm ${
                  isActive
                    ? 'bg-[var(--color-bg-elevated)] text-[var(--color-text-primary)] shadow-[inset_0_1px_0_var(--color-border-specular)]'
                    : 'text-[var(--color-text-muted)] hover:bg-[var(--color-bg-raised)] hover:text-[var(--color-text-secondary)]'
                }`}
              >
                <Icon className="h-3.5 w-3.5 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                <span className="sm:hidden">{tab.shortLabel}</span>
                <span className="hidden sm:inline">{tab.label}</span>
              </button>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
