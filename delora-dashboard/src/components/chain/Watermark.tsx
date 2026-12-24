/** Over everything that a simulated chain says (DELORA_CHAIN_SIMULATED=1). */
export function Watermark() {
  return (
    <div
      aria-hidden
      className="pointer-events-none absolute inset-0 flex items-center justify-center overflow-hidden"
    >
      <span className="-rotate-12 text-xl font-semibold text-ink opacity-10 select-none">
        SIMULATED CHAIN
      </span>
    </div>
  );
}
