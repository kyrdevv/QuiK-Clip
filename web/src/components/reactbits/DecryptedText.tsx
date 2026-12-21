'use client';

import { useEffect, useRef, useState, type HTMLAttributes } from 'react';
import './DecryptedText.css';

export interface DecryptedTextProps extends Omit<HTMLAttributes<HTMLSpanElement>, 'children'> {
  text: string;
  speed?: number;
  maxIterations?: number;
  sequential?: boolean;
  revealDirection?: 'start' | 'end' | 'center';
  useOriginalCharsOnly?: boolean;
  characters?: string;
  className?: string;
  parentClassName?: string;
  encryptedClassName?: string;
  animateOn?: 'view' | 'hover' | 'both' | 'change';
}

const DEFAULT_CHARS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789/:#_-';

export default function DecryptedText({
  text,
  speed = 38,
  maxIterations = 8,
  sequential = true,
  revealDirection = 'start',
  useOriginalCharsOnly = false,
  characters = DEFAULT_CHARS,
  className = '',
  parentClassName = '',
  encryptedClassName = '',
  animateOn = 'view',
  ...props
}: DecryptedTextProps) {
  const [displayText, setDisplayText] = useState<string>(text);
  const [isHovering, setIsHovering] = useState<boolean>(false);
  const [isScrambling, setIsScrambling] = useState<boolean>(false);
  const [revealedIndices, setRevealedIndices] = useState<Set<number>>(new Set());
  const [hasAnimated, setHasAnimated] = useState<boolean>(false);
  const [triggerCount, setTriggerCount] = useState<number>(0);
  const containerRef = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    if (animateOn === 'change') {
      setTriggerCount(c => c + 1);
    } else {
      setDisplayText(text);
      setRevealedIndices(new Set());
    }
  }, [text, animateOn]);

  useEffect(() => {
    const prefersReduced =
      typeof window !== 'undefined' &&
      (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false);

    if (prefersReduced) {
      setDisplayText(text);
      setRevealedIndices(new Set(Array.from({ length: text.length }, (_, i) => i)));
      setIsScrambling(false);
      return;
    }

    const shouldRun =
      isHovering || (animateOn === 'change' && triggerCount > 0);

    if (!shouldRun) {
      setDisplayText(text);
      setRevealedIndices(new Set());
      setIsScrambling(false);
      return;
    }

    let currentIteration = 0;
    let activeRevealed = new Set<number>();

    const getNextIndex = (revealedSet: Set<number>): number => {
      const textLength = text.length;
      switch (revealDirection) {
        case 'start':
          return revealedSet.size;
        case 'end':
          return textLength - 1 - revealedSet.size;
        case 'center': {
          const middle = Math.floor(textLength / 2);
          const offset = Math.floor(revealedSet.size / 2);
          const nextIndex =
            revealedSet.size % 2 === 0 ? middle + offset : middle - offset - 1;
          if (nextIndex >= 0 && nextIndex < textLength && !revealedSet.has(nextIndex)) {
            return nextIndex;
          }
          for (let i = 0; i < textLength; i++) {
            if (!revealedSet.has(i)) return i;
          }
          return 0;
        }
        default:
          return revealedSet.size;
      }
    };

    const availableChars = useOriginalCharsOnly
      ? Array.from(new Set(text.split(''))).filter(char => char !== ' ')
      : characters.split('');

    const shuffleText = (originalText: string, currentRevealed: Set<number>): string => {
      return originalText
        .split('')
        .map((char, i) => {
          if (char === ' ') return ' ';
          if (currentRevealed.has(i)) return originalText[i];
          if (!availableChars.length) return char;
          return availableChars[Math.floor(Math.random() * availableChars.length)];
        })
        .join('');
    };

    setIsScrambling(true);
    const interval = window.setInterval(() => {
      if (sequential) {
        if (activeRevealed.size < text.length) {
          const nextIndex = getNextIndex(activeRevealed);
          activeRevealed = new Set(activeRevealed);
          activeRevealed.add(nextIndex);
          setRevealedIndices(activeRevealed);
          setDisplayText(shuffleText(text, activeRevealed));
        } else {
          window.clearInterval(interval);
          setDisplayText(text);
          setIsScrambling(false);
        }
      } else {
        setDisplayText(shuffleText(text, activeRevealed));
        currentIteration++;
        if (currentIteration >= maxIterations) {
          window.clearInterval(interval);
          setDisplayText(text);
          setIsScrambling(false);
        }
      }
    }, speed);

    return () => {
      window.clearInterval(interval);
    };
  }, [
    isHovering,
    triggerCount,
    text,
    speed,
    maxIterations,
    sequential,
    revealDirection,
    characters,
    useOriginalCharsOnly,
    animateOn
  ]);

  useEffect(() => {
    if (animateOn !== 'view' && animateOn !== 'both') return;
    const node = containerRef.current;
    if (!node || typeof IntersectionObserver === 'undefined') return;

    const observer = new IntersectionObserver(
      entries => {
        entries.forEach(entry => {
          if (entry.isIntersecting && !hasAnimated) {
            setIsHovering(true);
            setHasAnimated(true);
          }
        });
      },
      { root: null, rootMargin: '0px', threshold: 0.15 }
    );

    observer.observe(node);
    return () => observer.disconnect();
  }, [animateOn, hasAnimated]);

  const hoverProps =
    animateOn === 'hover' || animateOn === 'both'
      ? {
          onMouseEnter: () => setIsHovering(true),
          onMouseLeave: () => setIsHovering(false)
        }
      : {};

  return (
    <span
      ref={containerRef}
      className={`rb-decrypted-text ${parentClassName}`.trim()}
      {...hoverProps}
      {...props}
    >
      <span className="rb-decrypted-text__sr">{text}</span>
      <span aria-hidden="true">
        {displayText.split('').map((char, index) => {
          const isRevealedOrDone = revealedIndices.has(index) || !isScrambling;
          return (
            <span
              key={`${index}-${char}`}
              className={`rb-decrypted-text__glyph ${
                isRevealedOrDone
                  ? className
                  : `rb-decrypted-text__glyph--encrypted ${encryptedClassName}`
              }`.trim()}
            >
              {char}
            </span>
          );
        })}
      </span>
    </span>
  );
}
