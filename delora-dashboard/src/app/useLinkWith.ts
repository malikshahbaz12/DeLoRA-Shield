/** A link to the page on screen with some of its address changed; null takes a key out. */
import { useLocation } from "react-router";

export function useLinkWith() {
  const { pathname, search } = useLocation();
  return (changes: Record<string, string | number | null>) => {
    const next = new URLSearchParams(search);
    for (const [key, value] of Object.entries(changes)) {
      if (value === null) next.delete(key);
      else next.set(key, String(value));
    }
    return { pathname, search: `?${next.toString()}` };
  };
}
