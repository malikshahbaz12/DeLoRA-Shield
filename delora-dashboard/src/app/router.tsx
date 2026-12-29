import { createBrowserRouter, type RouteObject } from "react-router";

import { Layout } from "./Layout";
import { RouteError } from "./RouteError";
import { StartScreen } from "./StartScreen";
import { HIDDEN_ROUTES, ROUTES } from "./routes";

/** Route objects: one lazy chunk and one error boundary per page. Exported for tests. */
export const routeObjects: RouteObject[] = [
  {
    element: <Layout />,
    HydrateFallback: StartScreen, // while the first page's code is on its way
    errorElement: <RouteError bare />,
    children: [
      ...[...ROUTES, ...HIDDEN_ROUTES].map((route): RouteObject => ({
        path: route.path,
        errorElement: <RouteError />,
        lazy: async () => ({ Component: (await route.load()).default }),
      })),
      {
        path: "*",
        errorElement: <RouteError />,
        lazy: async () => ({ Component: (await import("../pages/NotFoundPage")).default }),
      },
    ],
  },
];

export const createRouter = () => createBrowserRouter(routeObjects);
