'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { motion, useReducedMotion, type TargetAndTransition } from 'motion/react';
import './BlurText.css';

export interface BlurTextProps {
  text: string;
  delay?: number;
  className?: string;
  animateBy?: 'words' | 'letters';
  direction?: 'top' | 'bottom';
  threshold?: number;
  rootMargin?: string;
  stepDuration?: number;
  onAnimationComplete?: () => void;
}

export default function BlurText({
  text,
  delay = 55,
  className = '',
  animateBy = 'words',
  direction = 'bottom',
  threshold = 0.15,
  rootMargin = '0px 0px -40px 0px',
  stepDuration = 0.28,
  onAnimationComplete
}: BlurTextProps) {
  const elements = useMemo(
    () => (animateBy === 'words' ? text.split(' ') : text.split('')),
    [text, animateBy]
  );

  const [inView, setInView] = useState(false);
  const ref = useRef<HTMLSpanElement>(null);
  const prefersReducedMotion = useReducedMotion();

  useEffect(() => {
    const node = ref.current;
    if (!node || prefersReducedMotion || typeof IntersectionObserver === 'undefined') {
      setInView(true);
      return;
    }

    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setInView(true);
          observer.unobserve(node);
        }
      },
      { threshold, rootMargin }
    );

    observer.observe(node);
    return () => observer.disconnect();
  }, [threshold, rootMargin, prefersReducedMotion]);

  const initialState: TargetAndTransition = useMemo(
    () =>
      prefersReducedMotion
        ? { filter: 'blur(0px)', opacity: 1, y: 0 }
        : {
            filter: 'blur(6px)',
            opacity: 0,
            y: direction === 'top' ? -14 : 14
          },
    [direction, prefersReducedMotion]
  );

  const revealedState: TargetAndTransition = useMemo(
    () => ({
      filter: 'blur(0px)',
      opacity: 1,
      y: 0
    }),
    []
  );

  return (
    <span ref={ref} className={`rb-blur-text ${className}`.trim()}>
      {elements.map((segment, index) => (
        <motion.span
          key={`${segment}-${index}`}
          className="rb-blur-text__token"
          initial={initialState}
          animate={inView ? revealedState : initialState}
          transition={{
            duration: prefersReducedMotion ? 0.01 : stepDuration,
            delay: prefersReducedMotion ? 0 : (index * delay) / 1000,
            ease: [0.16, 1, 0.3, 1]
          }}
          onAnimationComplete={
            index === elements.length - 1 ? onAnimationComplete : undefined
          }
        >
          {segment === ' ' ? '\u00A0' : segment}
          {animateBy === 'words' && index < elements.length - 1 ? '\u00A0' : null}
        </motion.span>
      ))}
    </span>
  );
}
