import {
  Blocks,
  FlaskConical,
  Gauge,
  GitMerge,
  History,
  LayoutDashboard,
  MonitorUp,
  Orbit,
  ScrollText,
  Server,
  Settings,
  ShieldAlert,
  SlidersHorizontal,
  UserCog,
  Users,
  type LucideIcon,
} from "lucide-react";
import type { ComponentType } from "react";

/**
 * What a page is for, and the order of the navigation: the round on screen, the runs it belongs
 * to, the evidence kept of it, and the console itself.
 */
export const ROUTE_GROUPS = ["Round", "Experiment", "Evidence", "Console"] as const;
export type RouteGroup = (typeof ROUTE_GROUPS)[number];

/**
 * The dashboard's routes, in navigation order (INTERFACE MASTER). Each page is its own lazy chunk;
 * the router (router.tsx) gives each one its own error boundary.
 */
export interface RouteSpec {
  path: string;
  title: string;
  group: RouteGroup;
  description: string;
  icon: LucideIcon;
  load: () => Promise<{ default: ComponentType }>;
  /**
   * The API operation the page needs (I-33). Without that permission the page is left out of
   * the navigation and shows "Not available to your role" when opened directly.
   */
  need?: string;
  /** Only with accounts (server mode): local mode has no users to manage. */
  serverOnly?: boolean;
}

/** A route that is not in the navigation (a detail page or a redirect). */
export interface HiddenRouteSpec {
  path: string;
  load: () => Promise<{ default: ComponentType }>;
}

export const ROUTES: readonly RouteSpec[] = [
  {
    path: "/",
    title: "Overview",
    group: "Round",
    icon: LayoutDashboard,
    description: "What happened in the selected round.",
    load: () => import("../pages/OverviewPage"),
  },
  {
    path: "/spectral",
    title: "Spectral",
    group: "Round",
    icon: Orbit,
    description: "The eigenvalue spectrum and where each client sits.",
    load: () => import("../pages/SpectralPage"),
  },
  {
    path: "/clients",
    title: "Clients",
    group: "Round",
    icon: Users,
    description: "Every client in the round, with its verdict and scores.",
    load: () => import("../pages/ClientsPage"),
  },
  {
    path: "/attacks",
    title: "Attack monitor",
    group: "Round",
    icon: ShieldAlert,
    description: "What was attempted in the run, and what the firewall saw.",
    load: () => import("../pages/AttacksPage"),
    need: "getRunAttacks",
  },
  {
    path: "/model",
    title: "Model",
    group: "Round",
    icon: GitMerge,
    description: "How this round's model was made: open-source model, nodes, new version.",
    load: () => import("../pages/ModelPage"),
  },
  {
    path: "/studio",
    title: "Studio",
    group: "Experiment",
    icon: FlaskConical,
    description: "Build a network node by node and run it round by round; quick runs.",
    load: () => import("../pages/StudioPage"),
  },
  {
    path: "/live",
    title: "Live nodes",
    group: "Experiment",
    icon: MonitorUp,
    description: "Nodes on other computers: add them, watch their updates arrive, judge the round.",
    load: () => import("../pages/LiveNodesPage"),
  },
  {
    path: "/benchmarks",
    title: "Benchmarks",
    group: "Experiment",
    icon: Gauge,
    description: "Measured results beside their targets.",
    load: () => import("../pages/BenchmarksPage"),
  },
  {
    path: "/audit",
    title: "Audit log",
    group: "Evidence",
    icon: ScrollText,
    description: "Every verdict with its reasons, scores and evidence hash.",
    load: () => import("../pages/AuditPage"),
  },
  {
    path: "/policy",
    title: "Policy",
    group: "Evidence",
    icon: SlidersHorizontal,
    description: "The firewall policy files and their thresholds.",
    load: () => import("../pages/PolicyPage"),
    need: "listPolicies",
  },
  {
    path: "/chain",
    title: "Chain and ledger",
    group: "Evidence",
    icon: Blocks,
    description: "Contract status, stakes and settlements.",
    load: () => import("../pages/ChainPage"),
  },
  {
    path: "/settings",
    title: "Settings",
    group: "Console",
    icon: Settings,
    description: "API connection, keyboard shortcuts and the design reference.",
    load: () => import("../pages/SettingsPage"),
  },
  {
    path: "/admin/users",
    title: "Users",
    group: "Console",
    icon: UserCog,
    description: "Accounts and their roles (server mode, Admin).",
    load: () => import("../pages/UsersPage"),
    need: "listUsers",
    serverOnly: true,
  },
  {
    path: "/admin/activity",
    title: "User activity",
    group: "Console",
    icon: History,
    description: "Who signed in and what they did in the console (Admin).",
    load: () => import("../pages/UserActivityPage"),
    need: "listUserActions",
  },
  {
    path: "/admin/system",
    title: "System",
    group: "Console",
    icon: Server,
    description:
      "Versions, uptime, readiness, job queue, workers, disk use and recent errors (Admin).",
    load: () => import("../pages/SystemPage"),
    need: "getSystemStatus",
  },
];

/**
 * Pages reached from another page, not from the navigation. The Detection Lab became the Studio's
 * Quick run tab (I-30): /lab redirects to /studio?mode=quick, keeping its query.
 */
export const HIDDEN_ROUTES: readonly HiddenRouteSpec[] = [
  { path: "/studio/scenarios/:scenarioId", load: () => import("../pages/ScenarioBuilderPage") },
  { path: "/studio/sessions/:sessionId", load: () => import("../pages/StudioSessionPage") },
  { path: "/studio/comparisons/:comparisonId", load: () => import("../pages/ComparisonPage") },
  { path: "/lab", load: () => import("../pages/LabRedirect") },
  { path: "/login", load: () => import("../pages/LoginRedirect") },
];
