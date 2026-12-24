/**
 * The navigation: the pages by the job they serve (ROUTE_GROUPS), 224 px with icon and name, or
 * 56 px with the icons alone; the frame remembers which. On a window narrower than 1024 px it
 * opens as a drawer from the top bar instead, so the page keeps the width. It stands on the
 * midnight frame; the open page's name lies on the page's own ground, so the page begins here.
 * Links keep ?exp=&round= and return to each page's last viewed client or job
 * (app/lastViewed.ts); a page's own keys (g c) show while its link is pointed at.
 */
import { PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { useId } from "react";
import { NavLink, useMatch } from "react-router";

import { useRouteAccess } from "../../app/access";
import { ROUTE_GROUPS, ROUTES, type RouteSpec } from "../../app/routes";
import { searchFor } from "../../app/lastViewed";
import { shortcutTable, singleKeyShortcutsEnabled } from "../../app/shortcuts";
import { useShellRun } from "../../app/useShellRun";
import { Drawer } from "../../design/primitives/Drawer";
import { Tooltip } from "../../design/primitives/Tooltip";
import { cn } from "../../lib/cn";
import { KeyCaps } from "../shared/KeyHints";

/** The keys that open a page from anywhere: "/clients" -> g c. */
const KEYS = new Map(
  shortcutTable(true).flatMap((s) => (s.action.type === "go" ? [[s.action.path, s.keys]] : [])),
);

function NavItem({
  route,
  collapsed,
  search,
  onChoose,
}: {
  route: RouteSpec;
  collapsed: boolean;
  search: string;
  onChoose?: () => void;
}) {
  const Icon = route.icon;
  // Not NavLink's own function: a tooltip joins class names as text and would lose it.
  const here = useMatch({ path: route.path, end: route.path === "/" }) !== null;
  const keys = singleKeyShortcutsEnabled() ? KEYS.get(route.path) : undefined;
  const link = (
    <NavLink
      to={{ pathname: route.path, search: searchFor(route.path, search) }}
      end={route.path === "/"}
      aria-label={collapsed ? route.title : undefined}
      onClick={onChoose}
      className={cn(
        "group flex h-8 items-center gap-2.5 rounded-sm text-base no-underline",
        collapsed ? "justify-center" : "px-2",
        here
          ? cn("nav-here font-semibold", !collapsed && "-mr-3 rounded-r-none")
          : "text-ink-muted hover:bg-surface-sunken hover:text-ink",
      )}
    >
      <Icon aria-hidden className="size-4 shrink-0" />
      {!collapsed && <span className="truncate">{route.title}</span>}
      {!collapsed && keys !== undefined && (
        <span aria-hidden className="ml-auto hidden group-hover:flex group-focus-visible:flex">
          <KeyCaps keys={keys} />
        </span>
      )}
    </NavLink>
  );
  return collapsed ? (
    <Tooltip content={route.title} side="right">
      {link}
    </Tooltip>
  ) : (
    link
  );
}

function NavGroups({
  collapsed = false,
  onChoose,
}: {
  collapsed?: boolean;
  onChoose?: () => void;
}) {
  const { search } = useShellRun();
  const allowed = useRouteAccess();
  // The ids count: a group's name holds a space, and a label's id must not.
  const id = useId();
  const groups = ROUTE_GROUPS.map((group) => ({
    group,
    routes: ROUTES.filter((r) => r.group === group && allowed(r)),
  })).filter((g) => g.routes.length > 0);
  return (
    <div className={cn("px-3 pt-4 pb-3", collapsed ? "space-y-3" : "space-y-5")}>
      {groups.map(({ group, routes }, i) => (
        <div key={group}>
          <p
            id={`${id}${String(i)}`}
            className={cn(collapsed ? "sr-only" : "px-2 pb-1 text-xs text-ink-subtle")}
          >
            {group}
          </p>
          <ul aria-labelledby={`${id}${String(i)}`} className="space-y-0.5">
            {routes.map((route) => (
              <li key={route.path}>
                <NavItem
                  route={route}
                  collapsed={collapsed}
                  search={search}
                  {...(onChoose !== undefined ? { onChoose } : {})}
                />
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

export function SideNav({ collapsed, onToggle }: { collapsed: boolean; onToggle: () => void }) {
  const ToggleIcon = collapsed ? PanelLeftOpen : PanelLeftClose;
  return (
    <nav
      aria-label="Main"
      className={cn(
        "frame sticky top-topbar flex h-[calc(100vh-var(--spacing-topbar))] shrink-0 flex-col max-lg:hidden",
        collapsed ? "w-nav-collapsed" : "w-nav",
      )}
    >
      <div className="flex-1 overflow-y-auto">
        <NavGroups collapsed={collapsed} />
      </div>
      <div className="px-3 py-2">
        <button
          type="button"
          onClick={onToggle}
          aria-expanded={!collapsed}
          aria-label={collapsed ? "Expand navigation" : "Collapse navigation"}
          className={cn(
            "flex h-8 w-full items-center gap-2.5 rounded-sm text-sm text-ink-muted hover:bg-surface-sunken hover:text-ink",
            collapsed ? "justify-center" : "px-2",
          )}
        >
          <ToggleIcon aria-hidden className="size-4" />
          {!collapsed && <span>Collapse</span>}
        </button>
      </div>
    </nav>
  );
}

/** The same navigation on a narrow window. */
export function NavDrawer({
  open,
  onOpenChange,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Drawer
      side="left"
      open={open}
      onOpenChange={onOpenChange}
      title="Navigation"
      description="Every page of the console"
    >
      <nav aria-label="Main" className="frame min-h-full">
        <NavGroups
          onChoose={() => {
            onOpenChange(false);
          }}
        />
      </nav>
    </Drawer>
  );
}
