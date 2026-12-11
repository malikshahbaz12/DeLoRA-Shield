import {
  Blocks,
  FlaskConical,
  Gauge,
  LayoutDashboard,
  Orbit,
  ScrollText,
  Settings,
  SlidersHorizontal,
  Users,
  type LucideIcon,
} from "lucide-react";
import type { ComponentType } from "react";

/**
 * The dashboard's routes, in navigation order (INTERFACE MASTER). Each page is its own lazy chunk;
 * the router (router.tsx) gives each one its own error boundary.
 */
export interface RouteSpec {
  path: string;
  title: string;
  description: string;
  icon: LucideIcon;
  load: () => Promise<{ default: ComponentType }>;
}

export const ROUTES: readonly RouteSpec[] = [
  {
    path: "/",
    title: "Overview",
    icon: LayoutDashboard,
    description: "What happened in the selected round.",
    load: () => import("../pages/OverviewPage"),
  },
  {
    path: "/spectral",
    title: "Spectral",
    icon: Orbit,
    description: "The eigenvalue spectrum and where each client sits.",
    load: () => import("../pages/SpectralPage"),
  },
  {
    path: "/clients",
    title: "Clients",
    icon: Users,
    description: "Every client in the round, with its verdict and scores.",
    load: () => import("../pages/ClientsPage"),
  },
  {
    path: "/lab",
    title: "Detection Lab",
    icon: FlaskConical,
    description: "Run a scenario through the firewall.",
    load: () => import("../pages/LabPage"),
  },
  {
    path: "/benchmarks",
    title: "Benchmarks",
    icon: Gauge,
    description: "Measured results beside their targets.",
    load: () => import("../pages/BenchmarksPage"),
  },
  {
    path: "/audit",
    title: "Audit log",
    icon: ScrollText,
    description: "The hash-chained record of every verdict.",
    load: () => import("../pages/AuditPage"),
  },
  {
    path: "/policy",
    title: "Policy",
    icon: SlidersHorizontal,
    description: "The firewall policy files and their thresholds.",
    load: () => import("../pages/PolicyPage"),
  },
  {
    path: "/chain",
    title: "Chain and ledger",
    icon: Blocks,
    description: "Contract status, stakes and settlements.",
    load: () => import("../pages/ChainPage"),
  },
  {
    path: "/settings",
    title: "Settings",
    icon: Settings,
    description: "Theme, API connection and the design reference.",
    load: () => import("../pages/SettingsPage"),
  },
];
