import { useCallback, useState } from 'react';
import {
  Bot,
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  Link2,
  Radio,
  Sparkles,
  Terminal,
  Wrench,
} from 'lucide-react';
import type { McpPresence } from '../types';
import { formatRelativeTime } from '../utils/format';

export interface McpAgentBannerProps {
  mcp: McpPresence | undefined;
  fallbackConnectedCount: number;
  variant?: 'full' | 'compact';
  forceExpanded?: boolean;
  onToggleExpand?: () => void;
}

const DEFAULT_MCP: McpPresence = {
  state: 'server_ready',
  server_running: false,
  agent_connected: false,
  connected_agents: 0,
  active_server_pids: [],
  transport: 'streamable-http',
  http_reachable: false,
  http_latency_ms: null,
  mcp_url: 'http://127.0.0.1:8000/mcp',
  health_url: 'http://127.0.0.1:8000/health',
  stdio_command: 'uvx quik-clip-mcp',
  http_command: 'quik-clip-mcp --transport streamable-http --port 8000',
  agent_prompt:
    'Use QuiK-Clip MCP to clip this VOD into vertical 9:16 shorts with wordpop captions and publish kits: <PASTE_VOD_URL>',
  last_tool: null,
  last_tool_at: null,
  tool_call_count: 0,
  sessions: [],
};

export default function McpAgentBanner({
  mcp,
  fallbackConnectedCount,
  variant = 'full',
  forceExpanded = false,
  onToggleExpand,
}: McpAgentBannerProps) {
  const [localExpanded, setLocalExpanded] = useState(false);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const info: McpPresence = mcp ?? {
    ...DEFAULT_MCP,
    state: fallbackConnectedCount > 0 ? 'agent_connected' : 'server_ready',
    agent_connected: fallbackConnectedCount > 0,
    connected_agents: fallbackConnectedCount,
  };

  const expanded = forceExpanded || localExpanded;

  const handleToggle = useCallback(() => {
    if (onToggleExpand) {
      onToggleExpand();
    } else {
      setLocalExpanded((prev) => !prev);
    }
  }, [onToggleExpand]);

  const handleCopy = useCallback(async (key: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      document.execCommand('copy');
      document.body.removeChild(ta);
    }
    setCopiedKey(key);
    window.setTimeout(() => {
      setCopiedKey((curr) => (curr === key ? null : curr));
    }, 1800);
  }, []);

  const isConnected = info.state === 'agent_connected';
  const isReady = info.state === 'server_ready';

  const statusTone = isConnected
    ? {
        border: 'border-[var(--color-ok-border)]',
        accentText: 'text-[var(--color-ok)]',
        badgeBg: 'bg-[var(--color-ok-soft)]',
        dotClass: 'live-signal-dot bg-[var(--color-ok)]',
        badgeLabel: `MCP AGENT CONNECTED · ${Math.max(1, info.connected_agents)} ACTIVE`,
      }
    : isReady
      ? {
          border: 'border-[var(--color-warn-border)]',
          accentText: 'text-[var(--color-warn)]',
          badgeBg: 'bg-[var(--color-warn-soft)]',
          dotClass: 'live-signal-dot-static bg-[var(--color-warn)]',
          badgeLabel: 'MCP READY · AUTOPILOT AVAILABLE',
        }
      : {
          border: 'border-[var(--color-down-border)]',
          accentText: 'text-[var(--color-down-text)]',
          badgeBg: 'bg-[var(--color-down-soft)]',
          dotClass: 'live-signal-dot-static bg-[var(--color-down)]',
          badgeLabel: 'MCP SERVER OFFLINE',
        };

  if (variant === 'compact') {
    return (
      <section
        aria-label="MCP Autopilot"
        className={`surface-card rounded-xl px-4 py-3 ${statusTone.border}`}
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-2.5">
            <span className={statusTone.dotClass} aria-hidden="true" />
            <Bot className={`h-4 w-4 shrink-0 ${statusTone.accentText}`} strokeWidth={1.75} aria-hidden="true" />
            <p className="text-xs text-[var(--color-text-secondary)] sm:text-sm">
              <span className="font-semibold text-[var(--color-text-primary)]">Prefer autopilot?</span>{' '}
              {isConnected
                ? `Send any Twitch or YouTube link straight to your connected MCP agent instead of configuring manually.`
                : isReady
                  ? `MCP is listening at ${info.mcp_url} — drop any VOD link to your AI agent instead.`
                  : `Start the MCP server (${info.stdio_command}) to let your AI agent clip VODs hands-free.`}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void handleCopy('prompt', info.agent_prompt)}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--color-border-hover)] bg-[var(--color-bg-raised)] px-2.5 font-mono text-xs font-medium text-[var(--color-text-primary)] transition-colors duration-150 hover:bg-[var(--color-bg-elevated)]"
            >
              {copiedKey === 'prompt' ? (
                <Check className="h-3.5 w-3.5 text-[var(--color-ok)]" aria-hidden="true" />
              ) : (
                <Copy className="h-3.5 w-3.5 text-[var(--color-text-muted)]" aria-hidden="true" />
              )}
              <span>{copiedKey === 'prompt' ? 'Prompt Copied' : 'Copy Agent Prompt'}</span>
            </button>
            <button
              type="button"
              onClick={handleToggle}
              className="inline-flex h-8 items-center gap-1 rounded-lg border border-[var(--color-border-hairline)] bg-[var(--color-bg-base)] px-2.5 text-xs font-medium text-[var(--color-text-secondary)] transition-colors duration-150 hover:border-[var(--color-border-hover)] hover:text-[var(--color-text-primary)]"
              aria-expanded={expanded}
            >
              <span>{expanded ? 'Hide Details' : 'Connect Details'}</span>
              {expanded ? (
                <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
              )}
            </button>
          </div>
        </div>

        {expanded && (
          <div className="mt-3 grid grid-cols-1 gap-2.5 border-t border-[var(--color-border-hairline)] pt-3 md:grid-cols-3">
            <CopySnippetRow
              label="MCP Endpoint URL"
              value={info.mcp_url}
              copied={copiedKey === 'url'}
              onCopy={() => void handleCopy('url', info.mcp_url)}
            />
            <CopySnippetRow
              label="Stdio Command"
              value={info.stdio_command}
              copied={copiedKey === 'stdio'}
              onCopy={() => void handleCopy('stdio', info.stdio_command)}
            />
            <CopySnippetRow
              label="HTTP Server Command"
              value={info.http_command}
              copied={copiedKey === 'http'}
              onCopy={() => void handleCopy('http', info.http_command)}
            />
          </div>
        )}
      </section>
    );
  }

  return (
    <section
      id="mcp-agent-panel"
      aria-label="MCP Agent Connection Status"
      className={`surface-card rounded-2xl px-4 py-3.5 sm:px-5 ${statusTone.border}`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        {/* Left: Presence Headline & Live Telemetry */}
        <div className="min-w-0 flex-1 space-y-1.5">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center gap-2 rounded-md px-2 py-0.5 font-mono text-xs font-semibold ${statusTone.badgeBg} ${statusTone.accentText}`}
            >
              <span className={statusTone.dotClass} aria-hidden="true" />
              <span>{statusTone.badgeLabel}</span>
            </span>

            {info.transport && (
              <span className="rounded-md bg-[var(--color-bg-raised)] px-2 py-0.5 font-mono text-xs text-[var(--color-text-secondary)]">
                {info.transport}
              </span>
            )}

            {info.http_latency_ms != null && (
              <span className="rounded-md bg-[var(--color-bg-raised)] px-2 py-0.5 font-mono text-xs text-[var(--color-ok)] tabular">
                {info.http_latency_ms.toFixed(1)} ms
              </span>
            )}

            {info.last_tool && (
              <span className="inline-flex items-center gap-1.5 rounded-md bg-[var(--color-bg-raised)] px-2 py-0.5 font-mono text-xs text-[var(--color-text-secondary)] tabular">
                <Wrench className="h-3 w-3 text-[var(--color-text-muted)]" aria-hidden="true" />
                <span>{info.last_tool}</span>
                {info.last_tool_at && (
                  <span className="text-[var(--color-text-muted)]">
                    ({formatRelativeTime(info.last_tool_at)})
                  </span>
                )}
              </span>
            )}
          </div>

          <p className="text-sm leading-relaxed text-[var(--color-text-secondary)]">
            {isConnected ? (
              <>
                <span className="font-semibold text-[var(--color-text-primary)]">
                  Your AI agent is plugged into QuiK-Clip.
                </span>{' '}
                Instead of configuring jobs manually, paste any Twitch, YouTube, or Kick VOD link to your agent — live render stages stream right here.
              </>
            ) : isReady ? (
              <>
                <span className="font-semibold text-[var(--color-text-primary)]">
                  MCP server is ready at{' '}
                  <code className="font-mono text-xs text-[var(--color-text-primary)]">{info.mcp_url}</code>.
                </span>{' '}
                Drop any Twitch or YouTube VOD link straight to your AI agent instead of configuring clips manually.
              </>
            ) : (
              <>
                <span className="font-semibold text-[var(--color-text-primary)]">
                  Connect an AI agent to skip manual setup.
                </span>{' '}
                Start the local FastMCP server via{' '}
                <code className="font-mono text-xs text-[var(--color-text-primary)]">{info.stdio_command}</code> or{' '}
                <code className="font-mono text-xs text-[var(--color-text-primary)]">{info.http_command}</code>, then send any VOD link to your agent.
              </>
            )}
          </p>
        </div>

        {/* Right: Quick 1-Click Actions */}
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void handleCopy('prompt', info.agent_prompt)}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--color-border-hover)] bg-[var(--color-bg-raised)] px-3 font-mono text-xs font-medium text-[var(--color-text-primary)] transition-colors duration-150 hover:bg-[var(--color-bg-elevated)]"
          >
            {copiedKey === 'prompt' ? (
              <Check className="h-3.5 w-3.5 text-[var(--color-ok)]" aria-hidden="true" />
            ) : (
              <Sparkles className="h-3.5 w-3.5 text-[var(--color-ok)]" aria-hidden="true" />
            )}
            <span>{copiedKey === 'prompt' ? 'Copied Prompt' : 'Copy Agent Prompt'}</span>
          </button>

          <button
            type="button"
            onClick={() => void handleCopy('url', info.mcp_url)}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-[var(--color-border-hairline)] bg-[var(--color-bg-base)] px-2.5 font-mono text-xs text-[var(--color-text-secondary)] transition-colors duration-150 hover:border-[var(--color-border-hover)] hover:text-[var(--color-text-primary)]"
          >
            {copiedKey === 'url' ? (
              <Check className="h-3.5 w-3.5 text-[var(--color-ok)]" aria-hidden="true" />
            ) : (
              <Link2 className="h-3.5 w-3.5 text-[var(--color-text-muted)]" aria-hidden="true" />
            )}
            <span>{copiedKey === 'url' ? 'Copied URL' : 'Copy MCP URL'}</span>
          </button>

          <button
            type="button"
            onClick={handleToggle}
            aria-expanded={expanded}
            className="inline-flex h-8 items-center gap-1 rounded-lg border border-[var(--color-border-hairline)] bg-[var(--color-bg-base)] px-2.5 text-xs font-medium text-[var(--color-text-secondary)] transition-colors duration-150 hover:border-[var(--color-border-hover)] hover:text-[var(--color-text-primary)]"
          >
            <span>{expanded ? 'Less' : 'Connect Details'}</span>
            {expanded ? (
              <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
            )}
          </button>
        </div>
      </div>

      {/* Expandable Connect Commands & Active Sessions */}
      {expanded && (
        <div className="mt-3.5 space-y-3 border-t border-[var(--color-border-hairline)] pt-3.5">
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-3">
            <CopySnippetRow
              label="MCP Endpoint (Streamable HTTP)"
              value={info.mcp_url}
              copied={copiedKey === 'url-detail'}
              onCopy={() => void handleCopy('url-detail', info.mcp_url)}
            />
            <CopySnippetRow
              label="Stdio Client Command"
              value={info.stdio_command}
              copied={copiedKey === 'stdio-detail'}
              onCopy={() => void handleCopy('stdio-detail', info.stdio_command)}
            />
            <CopySnippetRow
              label="Start Local HTTP MCP Server"
              value={info.http_command}
              copied={copiedKey === 'http-detail'}
              onCopy={() => void handleCopy('http-detail', info.http_command)}
            />
          </div>

          <div className="rounded-lg bg-[var(--color-bg-base)] px-3 py-2.5">
            <div className="mb-1 flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 font-mono text-xs text-[var(--color-text-muted)]">
                <Terminal className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Ready-to-paste Agent Prompt</span>
              </span>
              <button
                type="button"
                onClick={() => void handleCopy('prompt-detail', info.agent_prompt)}
                className="inline-flex items-center gap-1 font-mono text-xs text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]"
              >
                {copiedKey === 'prompt-detail' ? (
                  <>
                    <Check className="h-3.5 w-3.5 text-[var(--color-ok)]" aria-hidden="true" />
                    <span className="text-[var(--color-ok)]">Copied</span>
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Copy</span>
                  </>
                )}
              </button>
            </div>
            <p className="font-mono text-xs leading-relaxed text-[var(--color-text-primary)] break-words">
              {info.agent_prompt}
            </p>
          </div>

          {info.sessions.length > 0 && (
            <div className="space-y-1.5">
              <div className="flex items-center gap-1.5 font-mono text-xs text-[var(--color-text-muted)]">
                <Radio className="h-3.5 w-3.5 text-[var(--color-ok)]" aria-hidden="true" />
                <span>Active MCP Sessions ({info.sessions.length})</span>
              </div>
              <div className="divide-y divide-[var(--color-border-hairline)] rounded-lg bg-[var(--color-bg-base)] px-3">
                {info.sessions.map((sess) => (
                  <div
                    key={`${sess.pid}-${sess.transport}`}
                    className="flex flex-wrap items-center justify-between gap-2 py-2 font-mono text-xs"
                  >
                    <div className="flex items-center gap-2">
                      <span
                        className={`h-2 w-2 rounded-full ${sess.alive ? 'bg-[var(--color-ok)]' : 'bg-[var(--color-text-muted)]'}`}
                        aria-hidden="true"
                      />
                      <span className="font-medium text-[var(--color-text-primary)]">
                        {sess.client_name || 'MCP Agent'}
                      </span>
                      <span className="text-[var(--color-text-muted)]">PID {sess.pid}</span>
                      <span className="rounded bg-[var(--color-bg-raised)] px-1.5 py-0.5 text-[var(--color-text-secondary)]">
                        {sess.transport}
                      </span>
                    </div>
                    <div className="flex items-center gap-3 text-[var(--color-text-muted)] tabular">
                      {sess.last_tool && <span>Last: {sess.last_tool}</span>}
                      <span>{sess.tool_call_count} calls</span>
                      <span>{formatRelativeTime(sess.last_seen_at)}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

function CopySnippetRow({
  label,
  value,
  copied,
  onCopy,
}: {
  label: string;
  value: string;
  copied: boolean;
  onCopy: () => void;
}) {
  return (
    <div className="flex flex-col justify-between gap-1.5 rounded-lg bg-[var(--color-bg-base)] px-3 py-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-[var(--color-text-muted)]">{label}</span>
        <button
          type="button"
          onClick={onCopy}
          className="inline-flex items-center gap-1 font-mono text-xs text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]"
          aria-label={`Copy ${label}`}
        >
          {copied ? (
            <>
              <Check className="h-3.5 w-3.5 text-[var(--color-ok)]" aria-hidden="true" />
              <span className="text-[var(--color-ok)]">Copied</span>
            </>
          ) : (
            <>
              <Copy className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Copy</span>
            </>
          )}
        </button>
      </div>
      <code className="truncate font-mono text-xs text-[var(--color-text-primary)]" title={value}>
        {value}
      </code>
    </div>
  );
}
