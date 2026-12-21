import { useEffect, useRef, useState } from 'react';
import './DecryptedText.css';

export interface DecryptedTextProps {
  text: string;
  speed?: number;
  maxIterations?: number;
  characters?: string;
  className?: string;
  encryptedClassName?: string;
  animateOnChange?: boolean;
}

const DEFAULT_CHARS = 'ABCDEF0123456789_-:/';

export default function DecryptedText({
  text,
  speed = 28,
  maxIterations = 8,
  characters = DEFAULT_CHARS,
  className = '',
  encryptedClassName = '',
  animateOnChange = true,
}: DecryptedTextProps) {
  const [display, setDisplay] = useState<string>(text);
  const [revealedCount, setRevealedCount] = useState<number>(text.length);
  const prevTextRef = useRef<string>(text);

  useEffect(() => {
    const prefersReduced =
      typeof window !== 'undefined' &&
      window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    if (prefersReduced || (!animateOnChange && prevTextRef.current === text)) {
      setDisplay(text);
      setRevealedCount(text.length);
      prevTextRef.current = text;
      return;
    }

    prevTextRef.current = text;
    let step = 0;
    const totalSteps = Math.max(maxIterations, text.length);

    const timer = window.setInterval(() => {
      step += 1;
      const nextRevealed = Math.min(text.length, Math.floor((step / totalSteps) * text.length) + 1);
      setRevealedCount(nextRevealed);

      if (nextRevealed >= text.length) {
        setDisplay(text);
        window.clearInterval(timer);
        return;
      }

      let scrambled = '';
      for (let i = 0; i < text.length; i += 1) {
        const ch = text[i] ?? '';
        if (i < nextRevealed || ch === ' ' || ch === '-' || ch === ':') {
          scrambled += ch;
        } else {
          const randIdx = Math.floor(Math.random() * characters.length);
          scrambled += characters[randIdx] ?? ch;
        }
      }
      setDisplay(scrambled);
    }, speed);

    return () => {
      window.clearInterval(timer);
    };
  }, [text, speed, maxIterations, characters, animateOnChange]);

  return (
    <span className={`decrypted-text ${className}`} aria-label={text}>
      <span aria-hidden="true">
        {display.split('').map((char, idx) => {
          const isEncrypted = idx >= revealedCount;
          return (
            <span
              key={idx}
              className={
                isEncrypted
                  ? `decrypted-text__char decrypted-text__char--encrypted ${encryptedClassName}`
                  : 'decrypted-text__char'
              }
            >
              {char}
            </span>
          );
        })}
      </span>
    </span>
  );
}
