/** The keyboard shortcuts help dialog (I-26), opened with "?". Generated from the shortcut table. */
import type { ShortcutSpec } from "../../app/shortcuts";
import { Dialog } from "../../design/primitives/Dialog";

const isMac = () => typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.userAgent);

export function ShortcutsHelp({
  open,
  onOpenChange,
  shortcuts,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  shortcuts: readonly ShortcutSpec[];
}) {
  const mac = isMac();
  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Keyboard shortcuts"
      description="Shortcuts do not fire while you type in a text field."
    >
      <table className="w-full text-base">
        <caption className="sr-only">Keyboard shortcuts</caption>
        <thead>
          <tr className="border-b border-border text-left text-xs text-ink-muted">
            <th scope="col" className="py-2 pr-4 font-medium">
              Keys
            </th>
            <th scope="col" className="py-2 font-medium">
              Action
            </th>
          </tr>
        </thead>
        <tbody>
          {shortcuts.map((s) => (
            <tr key={s.label} className="border-b border-border last:border-b-0">
              <td className="py-1.5 pr-4 whitespace-nowrap">
                {s.keys.map((k, i) => (
                  <span key={k}>
                    {i > 0 && (
                      <span className="px-1 text-xs text-ink-muted">
                        {s.keys[0] === "Ctrl" ? "+" : "then"}
                      </span>
                    )}
                    <kbd className="inline-flex h-6 min-w-6 items-center justify-center rounded-sm border border-border-strong bg-surface-sunken px-1.5 font-mono text-xs text-ink">
                      {k === "Ctrl" && mac ? "⌘" : k}
                    </kbd>
                  </span>
                ))}
              </td>
              <td className="py-1.5 text-ink">{s.label}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Dialog>
  );
}
