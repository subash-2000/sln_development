import { useEffect, useState } from 'react';

const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

export default function useDashboardEntrance() {
  const [progress, setProgress] = useState(() => reducedMotion() ? 1 : 0);

  useEffect(() => {
    const preference = window.matchMedia('(prefers-reduced-motion: reduce)');
    if (preference.matches) return;

    let frame;
    let start;
    const duration = 650;
    function tick(now) {
      start ??= now;
      const fraction = Math.min((now - start) / duration, 1);
      setProgress(1 - (1 - fraction) ** 3);
      if (fraction < 1) frame = requestAnimationFrame(tick);
    }
    function finish(event) {
      if (!event.matches) return;
      cancelAnimationFrame(frame);
      setProgress(1);
    }
    preference.addEventListener('change', finish);
    frame = requestAnimationFrame(tick);
    return () => {
      preference.removeEventListener('change', finish);
      cancelAnimationFrame(frame);
    };
  }, []);

  return progress;
}
