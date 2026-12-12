export type Debounced<Args extends unknown[]> = {
  (...args: Args): void;
  cancel: () => void;
};

/** Delays `callback` until `delayMs` passed without another call. */
export function debounce<Args extends unknown[]>(
  callback: (...args: Args) => void,
  delayMs: number,
): Debounced<Args> {
  let timer: ReturnType<typeof setTimeout> | undefined;

  const debounced = (...args: Args) => {
    clearTimeout(timer);
    timer = setTimeout(() => callback(...args), delayMs);
  };

  debounced.cancel = () => {
    clearTimeout(timer);
  };

  return debounced;
}
