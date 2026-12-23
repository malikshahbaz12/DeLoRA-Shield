/**
 * Tabs (Radix), restyled: an underline in the accent marks the active tab. Arrow keys move
 * between tabs.
 *
 *   <Tabs value={tab} onValueChange={setTab} items={[{ value: "scores", label: "Scores" }]}>
 *     <TabPanel value="scores">…</TabPanel>
 *   </Tabs>
 */
import { Tabs as R } from "radix-ui";
import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

export interface TabItem {
  value: string;
  label: ReactNode;
  disabled?: boolean;
}

export interface TabsProps {
  value: string;
  onValueChange: (value: string) => void;
  items: readonly TabItem[];
  children: ReactNode;
  label: string;
  className?: string;
}

export function Tabs({ value, onValueChange, items, children, label, className }: TabsProps) {
  return (
    <R.Root value={value} onValueChange={onValueChange} className={className}>
      <R.List aria-label={label} className="flex flex-wrap gap-x-4 border-b border-border">
        {items.map((item) => (
          <R.Trigger
            key={item.value}
            value={item.value}
            disabled={item.disabled === true}
            className={cn(
              "-mb-px border-b-2 border-transparent px-1 py-2 text-base text-ink-muted transition-colors",
              "hover:text-ink data-[state=active]:border-accent data-[state=active]:font-medium data-[state=active]:text-ink",
              "disabled:cursor-not-allowed disabled:text-ink-subtle",
            )}
          >
            {item.label}
          </R.Trigger>
        ))}
      </R.List>
      {children}
    </R.Root>
  );
}

export function TabPanel({
  value,
  children,
  className,
}: {
  value: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <R.Content value={value} className={cn("pt-4", className)}>
      {children}
    </R.Content>
  );
}
