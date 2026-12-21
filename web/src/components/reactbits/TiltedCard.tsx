'use client';

import {
  useRef,
  useState,
  type CSSProperties,
  type PointerEvent as ReactPointerEvent,
  type ReactNode
} from 'react';
import './TiltedCard.css';

export interface TiltedCardProps {
  children: ReactNode;
  rotateAmplitude?: number;
  scaleOnHover?: number;
  glintColor?: string;
  className?: string;
  style?: CSSProperties;
}

export default function TiltedCard({
  children,
  rotateAmplitude = 5,
  scaleOnHover = 1.012,
  glintColor = 'rgba(255, 255, 255, 0.08)',
  className = '',
  style
}: TiltedCardProps) {
  const rootRef = useRef<HTMLDivElement>(null);
  const [tilt, setTilt] = useState({ rx: 0, ry: 0, gx: 50, gy: 50, hovered: false });

  const handlePointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (event.pointerType === 'touch') return;
    const node = rootRef.current;
    if (!node) return;
    const rect = node.getBoundingClientRect();
    if (!rect.width || !rect.height) return;

    const px = (event.clientX - rect.left) / rect.width;
    const py = (event.clientY - rect.top) / rect.height;
    const ry = (px - 0.5) * 2 * rotateAmplitude;
    const rx = (0.5 - py) * 2 * rotateAmplitude;

    setTilt({
      rx,
      ry,
      gx: px * 100,
      gy: py * 100,
      hovered: true
    });
  };

  const handlePointerLeave = () => {
    setTilt(prev => ({ ...prev, rx: 0, ry: 0, hovered: false }));
  };

  return (
    <div
      ref={rootRef}
      onPointerMove={handlePointerMove}
      onPointerLeave={handlePointerLeave}
      className={`rb-tilted-card ${tilt.hovered ? 'rb-tilted-card--hovered' : ''} ${className}`.trim()}
      style={style}
    >
      <div
        className="rb-tilted-card__inner"
        style={{
          transform: tilt.hovered
            ? `rotateX(${tilt.rx.toFixed(2)}deg) rotateY(${tilt.ry.toFixed(2)}deg) scale(${scaleOnHover})`
            : 'rotateX(0deg) rotateY(0deg) scale(1)'
        }}
      >
        {children}
        <span
          aria-hidden="true"
          className="rb-tilted-card__glint"
          style={{
            background: `radial-gradient(circle 280px at ${tilt.gx.toFixed(1)}% ${tilt.gy.toFixed(1)}%, ${glintColor}, transparent 70%)`
          }}
        />
      </div>
    </div>
  );
}
