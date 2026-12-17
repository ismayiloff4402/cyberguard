import { bindings, defineConfig, defineWorker } from "cf/config";

export default defineConfig({
  accountId: "5d43d4e037c542da3b97ccc8b3ac46f7",
  worker: defineWorker({
    name: "cyberguard",
    entrypoint: "vinext/server/fetch-handler",
    compatibilityDate: "2026-12-17",
    assets: {
      htmlHandling: "none",
      notFoundHandling: "none",
      runWorkerFirst: ["/*", "!/_next/static/*", "!/*/_next/static/*"],
    },
    env: {
      ASSETS: bindings.assets(),
    },
  }),
});
