// src/lib/selected.ts
// A tiny shared "selected symbol + go to trade" store so clicking a stock in
// the Universe or Scanner tab loads it into the Trading order ticket and
// switches tabs. No external state lib -- a module-level value + subscribers.

type Listener = (symbol: string) => void;

let _symbol = "RELIANCE";
let _navTo: ((view: string) => void) | null = null;
const _subs = new Set<Listener>();

export function getSelectedSymbol(): string {
  return _symbol;
}

export function setSelectedSymbol(symbol: string): void {
  _symbol = (symbol || "").toUpperCase();
  _subs.forEach((fn) => fn(_symbol));
}

export function subscribeSymbol(fn: Listener): () => void {
  _subs.add(fn);
  return () => _subs.delete(fn);
}

/** Registered by the top-level page so other tabs can request a view switch. */
export function registerNavigator(fn: (view: string) => void): void {
  _navTo = fn;
}

/** Select a symbol AND jump to the Trading tab (click-to-trade). */
export function tradeSymbol(symbol: string): void {
  setSelectedSymbol(symbol);
  if (_navTo) _navTo("trading");
}
