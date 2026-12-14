/* The one switch between the preview data and the real backend.

   live     FastAPI through /api/* (next.config.ts proxies it to the backend, port 8100)
   preview  everything in the browser: sample repositories with random ranking, to show the UI without a backend

   The footer's "Data source" menu picks one at runtime (remembered per browser). Live is the default. */
import { createApiServices } from "@/data/api";
import { createAdminServices } from "@/data/api/admin";
import { createMockServices } from "@/data/mock";
import type { DataSource } from "@/domain/search";
import type { AdminServices, Services } from "./ports";

export * from "./ports";

const live = createApiServices();
const preview = createMockServices();

export const DEFAULT_SOURCE: DataSource = "live";

export const servicesFor = (source: DataSource): Services => (source === "live" ? live : preview);

/** The real backend, whatever the current source (health checks, the method list). */
export const liveServices = live;

/** The admin always talks to the real backend (it runs jobs; there is nothing to preview). */
export const adminServices: AdminServices = createAdminServices();
