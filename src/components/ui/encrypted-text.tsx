import { useState, useEffect } from "react";

/** A stable pseudo-random number in [0, 1) for a pair of integers (pure, so safe in render). */
function noise(a: number, b: number): number {
  const x = Math.sin(a * 12.9898 + b * 78.233) * 43758.5453;
  return x - Math.floor(x);
}

interface EncryptedTextProps {
  text: string;
  encryptedClassName?: string;
  revealedClassName?: string;
  revealDelayMs?: number;
}

export function EncryptedText({
  text,
  encryptedClassName,
  revealedClassName,
  revealDelayMs = 50,
}: EncryptedTextProps) {
  const charset = "0123456789!@#$%^&*()_+-=[]{}|;:,.<>?/\\";
  const [finalizedCount, setFinalizedCount] = useState(0);
  const [scrambleSeed, setScrambleSeed] = useState(0);

  // Start the reveal again when the text changes.
  const [shownText, setShownText] = useState(text);
  if (shownText !== text) {
    setShownText(text);
    setFinalizedCount(0);
  }

  // Animate the reveal progress
  useEffect(() => {
    let iteration = 0;
    const textLength = text.length;

    const timer = setInterval(() => {
      iteration += 1;
      setFinalizedCount(iteration);
      if (iteration >= textLength) {
        clearInterval(timer);
      }
    }, revealDelayMs);

    return () => clearInterval(timer);
  }, [text, revealDelayMs]);

  // Scramble seed ticks for continuous scrambling effect
  useEffect(() => {
    if (finalizedCount >= text.length) return;
    const timer = setInterval(() => {
      setScrambleSeed((s) => s + 1);
    }, 40); // 25 fps scramble speed
    return () => clearInterval(timer);
  }, [finalizedCount, text.length]);

  const revealedPart = text.slice(0, finalizedCount);
  const remainingPart = text.slice(finalizedCount);
  const scrambledPart = remainingPart
    .split("")
    .map((char, i) => {
      if (char === " ") return " ";
      // Pick a pseudo-random character from the charset using the scramble seed
      const charIndex = Math.floor(noise(scrambleSeed, i + finalizedCount) * charset.length);
      return charset[charIndex];
    })
    .join("");

  return (
    <span>
      <span className={revealedClassName}>{revealedPart}</span>
      <span className={encryptedClassName}>{scrambledPart}</span>
    </span>
  );
}
