import { useCallback, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react';
import {
  Camera,
  Crosshair,
  Image as ImageIcon,
  Loader2,
  RotateCcw,
  Shield,
} from 'lucide-react';

export interface PixelBox {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface FrameCalibrationCanvasProps {
  source: string;
  isUrlSource: boolean;
  camBox: string;
  logoBox: string;
  onCamBoxChange: (value: string) => void;
  onLogoBoxChange: (value: string) => void;
  demoMode: boolean;
}

function parseBox(raw: string): PixelBox | null {
  const parts = raw
    .split(',')
    .map((s) => Number(s.trim()))
    .filter((n) => Number.isFinite(n));
  if (parts.length !== 4 || parts[2] <= 0 || parts[3] <= 0) return null;
  return {
    x: Math.max(0, Math.round(parts[0])),
    y: Math.max(0, Math.round(parts[1])),
    w: Math.round(parts[2]),
    h: Math.round(parts[3]),
  };
}

function formatBox(b: PixelBox): string {
  return `${Math.round(b.x)},${Math.round(b.y)},${Math.round(b.w)},${Math.round(b.h)}`;
}

export default function FrameCalibrationCanvas({
  source,
  isUrlSource,
  camBox,
  logoBox,
  onCamBoxChange,
  onLogoBoxChange,
  demoMode,
}: FrameCalibrationCanvasProps) {
  const [drawTarget, setDrawTarget] = useState<'cam' | 'logo'>('cam');
  const [timestamp, setTimestamp] = useState<number>(10);
  const [frameUrl, setFrameUrl] = useState<string | null>(null);
  const [videoWidth, setVideoWidth] = useState<number>(1920);
  const [videoHeight, setVideoHeight] = useState<number>(1080);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const stageRef = useRef<HTMLDivElement | null>(null);
  const objectUrlRef = useRef<string | null>(null);

  const [dragOrigin, setDragOrigin] = useState<{ nx: number; ny: number } | null>(null);
  const [dragCurrent, setDragCurrent] = useState<{ nx: number; ny: number } | null>(null);

  useEffect(() => {
    return () => {
      if (objectUrlRef.current) {
        URL.revokeObjectURL(objectUrlRef.current);
        objectUrlRef.current = null;
      }
    };
  }, []);

  const loadFrame = useCallback(async () => {
    const trimmed = source.trim();
    if (!trimmed) {
      setError('Select a local recording first to extract a calibration frame.');
      return;
    }
    if (isUrlSource) {
      setError('Frame extraction works on local video files. You can still type pixel boxes manually.');
      return;
    }
    if (demoMode) {
      setError('Demo mode active — exit Demo to load frames from local recordings.');
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const qs = new URLSearchParams({
        source: trimmed,
        t: String(Math.max(0, Number(timestamp) || 0)),
      });
      const res = await fetch(`/api/frame?${qs.toString()}`, { cache: 'no-store' });
      if (!res.ok) {
        const body = (await res.json().catch(() => ({}))) as { error?: string };
        throw new Error(body.error || `Frame extract failed (HTTP ${res.status})`);
      }
      const wHeader = Number(res.headers.get('X-Video-Width'));
      const hHeader = Number(res.headers.get('X-Video-Height'));
      if (Number.isFinite(wHeader) && wHeader > 0) setVideoWidth(wHeader);
      if (Number.isFinite(hHeader) && hHeader > 0) setVideoHeight(hHeader);

      const blob = await res.blob();
      const nextUrl = URL.createObjectURL(blob);
      if (objectUrlRef.current) {
        URL.revokeObjectURL(objectUrlRef.current);
      }
      objectUrlRef.current = nextUrl;
      setFrameUrl(nextUrl);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to extract frame');
    } finally {
      setLoading(false);
    }
  }, [source, isUrlSource, timestamp, demoMode]);

  const toNormalized = (e: ReactPointerEvent<HTMLDivElement>): { nx: number; ny: number } | null => {
    const el = stageRef.current;
    if (!el) return null;
    const rect = el.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return null;
    const nx = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const ny = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
    return { nx, ny };
  };

  const handlePointerDown = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    const pt = toNormalized(e);
    if (!pt) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    setDragOrigin(pt);
    setDragCurrent(pt);
  };

  const handlePointerMove = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!dragOrigin) return;
    const pt = toNormalized(e);
    if (pt) setDragCurrent(pt);
  };

  const handlePointerUp = (e: ReactPointerEvent<HTMLDivElement>) => {
    if (!dragOrigin || !dragCurrent) return;
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
    const minX = Math.min(dragOrigin.nx, dragCurrent.nx);
    const minY = Math.min(dragOrigin.ny, dragCurrent.ny);
    const maxX = Math.max(dragOrigin.nx, dragCurrent.nx);
    const maxY = Math.max(dragOrigin.ny, dragCurrent.ny);

    const nw = maxX - minX;
    const nh = maxY - minY;
    setDragOrigin(null);
    setDragCurrent(null);

    if (nw < 0.015 || nh < 0.015) return;

    const pxBox: PixelBox = {
      x: Math.round(minX * videoWidth),
      y: Math.round(minY * videoHeight),
      w: Math.max(8, Math.round(nw * videoWidth)),
      h: Math.max(8, Math.round(nh * videoHeight)),
    };

    if (drawTarget === 'cam') {
      onCamBoxChange(formatBox(pxBox));
    } else {
      onLogoBoxChange(formatBox(pxBox));
    }
  };

  const parsedCam = parseBox(camBox);
  const parsedLogo = parseBox(logoBox);

  const dragRect =
    dragOrigin && dragCurrent
      ? {
          left: `${Math.min(dragOrigin.nx, dragCurrent.nx) * 100}%`,
          top: `${Math.min(dragOrigin.ny, dragCurrent.ny) * 100}%`,
          width: `${Math.abs(dragCurrent.nx - dragOrigin.nx) * 100}%`,
          height: `${Math.abs(dragCurrent.ny - dragOrigin.ny) * 100}%`,
        }
      : null;

  return (
    <div className="space-y-3">
      {/* Toolbar: Draw Target Toggle + Timestamp Scrubber + Load Frame */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="inline-flex rounded-lg bg-[var(--color-bg-base)] p-0.5 border border-[var(--color-border-hairline)]">
          <button
            type="button"
            onClick={() => setDrawTarget('cam')}
            className={`inline-flex h-7 items-center gap-1.5 rounded-md px-2.5 text-xs font-medium transition-colors duration-150 ${
              drawTarget === 'cam'
                ? 'bg-[var(--color-ok-soft)] text-[var(--color-ok)]'
                : 'text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)]'
            }`}
          >
            <Camera className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
            <span>Draw Facecam Box</span>
          </button>
          <button
            type="button"
            onClick={() => setDrawTarget('logo')}
            className={`inline-flex h-7 items-center gap-1.5 rounded-md px-2.5 text-xs font-medium transition-colors duration-150 ${
              drawTarget === 'logo'
                ? 'bg-[var(--color-warn-soft)] text-[var(--color-warn)]'
                : 'text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)]'
            }`}
          >
            <Shield className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
            <span>Draw Logo Protect</span>
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex items-center gap-1.5 font-mono text-xs text-[var(--color-text-muted)]">
            <span>t=</span>
            <input
              type="number"
              min={0}
              step={1}
              value={timestamp}
              onChange={(e) => setTimestamp(Math.max(0, Number(e.target.value) || 0))}
              className="live-inset-well h-7 w-16 rounded-md px-2 font-mono text-xs text-[var(--color-text-primary)] tabular"
              aria-label="Frame timestamp in seconds"
            />
            <span>s</span>
          </label>
          <button
            type="button"
            onClick={() => void loadFrame()}
            disabled={loading || !source.trim() || isUrlSource}
            className="inline-flex h-7 items-center gap-1.5 rounded-md border border-[var(--color-border-hover)] bg-[var(--color-bg-raised)] px-2.5 font-mono text-xs font-medium text-[var(--color-text-primary)] transition-colors duration-150 hover:bg-[var(--color-bg-elevated)]"
          >
            {loading ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <ImageIcon className="h-3.5 w-3.5 text-[var(--color-text-muted)]" aria-hidden="true" />
            )}
            <span>{frameUrl ? 'Reload Frame' : 'Load Frame'}</span>
          </button>
          {(camBox || logoBox) && (
            <button
              type="button"
              onClick={() => {
                onCamBoxChange('');
                onLogoBoxChange('');
              }}
              className="inline-flex h-7 items-center gap-1 rounded-md border border-[var(--color-border-hairline)] bg-[var(--color-bg-base)] px-2 font-mono text-xs text-[var(--color-text-muted)] hover:border-[var(--color-border-hover)] hover:text-[var(--color-text-primary)]"
              title="Reset to automatic facecam & logo detection"
            >
              <RotateCcw className="h-3 w-3" aria-hidden="true" />
              <span>Auto-Detect</span>
            </button>
          )}
        </div>
      </div>

      {/* 16:9 Interactive Calibration Stage */}
      <div
        ref={stageRef}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        role="application"
        aria-label="16:9 frame calibration canvas — click and drag to mark facecam or logo protect box"
        className="relative aspect-video w-full cursor-crosshair select-none overflow-hidden rounded-xl border border-[var(--color-border-hover)] bg-[#07060A] touch-none"
      >
        {frameUrl ? (
          <img
            src={frameUrl}
            alt="Extracted video frame for calibration"
            draggable={false}
            className="h-full w-full object-fill pointer-events-none"
          />
        ) : (
          <div className="flex h-full w-full flex-col items-center justify-center gap-2 p-4 text-center">
            <Crosshair className="h-6 w-6 text-[var(--color-text-muted)]" strokeWidth={1.5} aria-hidden="true" />
            <p className="text-xs font-medium text-[var(--color-text-secondary)]">
              {isUrlSource
                ? 'URL sources auto-detect facecam & logos on ingest'
                : 'Click "Load Frame" to inspect a 16:9 frame, or drag directly on this 1920×1080 grid'}
            </p>
            <p className="font-mono text-xs text-[var(--color-text-muted)] tabular">
              Reference canvas: {videoWidth}×{videoHeight} px
            </p>
          </div>
        )}

        {/* Saved Facecam Box Overlay */}
        {parsedCam && (
          <div
            className="pointer-events-none absolute border-2 border-[var(--color-ok)] bg-[rgba(0,229,180,0.14)]"
            style={{
              left: `${(parsedCam.x / videoWidth) * 100}%`,
              top: `${(parsedCam.y / videoHeight) * 100}%`,
              width: `${(parsedCam.w / videoWidth) * 100}%`,
              height: `${(parsedCam.h / videoHeight) * 100}%`,
            }}
          >
            <span className="absolute left-1 top-1 rounded bg-[rgba(9,8,12,0.85)] px-1.5 py-0.5 font-mono text-xs leading-none font-medium text-[var(--color-ok)] tabular">
              CAM {parsedCam.w}×{parsedCam.h}
            </span>
          </div>
        )}

        {/* Saved Logo Protect Box Overlay */}
        {parsedLogo && (
          <div
            className="pointer-events-none absolute border-2 border-[var(--color-warn)] bg-[rgba(245,166,35,0.16)]"
            style={{
              left: `${(parsedLogo.x / videoWidth) * 100}%`,
              top: `${(parsedLogo.y / videoHeight) * 100}%`,
              width: `${(parsedLogo.w / videoWidth) * 100}%`,
              height: `${(parsedLogo.h / videoHeight) * 100}%`,
            }}
          >
            <span className="absolute left-1 top-1 rounded bg-[rgba(9,8,12,0.85)] px-1.5 py-0.5 font-mono text-xs leading-none font-medium text-[var(--color-warn)] tabular">
              LOGO {parsedLogo.w}×{parsedLogo.h}
            </span>
          </div>
        )}

        {/* Active Drag Preview */}
        {dragRect && (
          <div
            className={`pointer-events-none absolute border-2 border-dashed ${
              drawTarget === 'cam'
                ? 'border-[var(--color-ok)] bg-[rgba(0,229,180,0.2)]'
                : 'border-[var(--color-warn)] bg-[rgba(245,166,35,0.2)]'
            }`}
            style={dragRect}
          />
        )}

        {/* Bottom Corner Dimension Readout */}
        <div className="pointer-events-none absolute bottom-2 right-2 rounded bg-[rgba(9,8,12,0.82)] px-2 py-0.5 font-mono text-xs text-[var(--color-text-secondary)] tabular">
          {videoWidth}×{videoHeight}
        </div>
      </div>

      {error && (
        <p className="font-mono text-xs text-[var(--color-warn)]">{error}</p>
      )}

      {/* Pixel Coordinate Readouts / Direct Edit */}
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
        <label className="space-y-1">
          <span className="flex items-center justify-between text-xs text-[var(--color-text-muted)]">
            <span>Facecam Box (x,y,w,h)</span>
            <span className="font-mono text-[var(--color-ok)]">{camBox ? 'Custom' : 'Auto'}</span>
          </span>
          <input
            type="text"
            value={camBox}
            onChange={(e) => onCamBoxChange(e.target.value)}
            placeholder="Auto-detect (or drag above)"
            className="studio-input font-mono text-xs tabular"
          />
        </label>

        <label className="space-y-1">
          <span className="flex items-center justify-between text-xs text-[var(--color-text-muted)]">
            <span>Logo Protect Box (x,y,w,h)</span>
            <span className="font-mono text-[var(--color-warn)]">{logoBox ? 'Protected' : 'Auto'}</span>
          </span>
          <input
            type="text"
            value={logoBox}
            onChange={(e) => onLogoBoxChange(e.target.value)}
            placeholder="Optional x,y,w,h"
            className="studio-input font-mono text-xs tabular"
          />
        </label>
      </div>
    </div>
  );
}
