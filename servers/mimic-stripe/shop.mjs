// Use the published ESM entry points. The standalone bin looks for adapter.json in dist/ instead.
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const [, , port, directory] = process.argv;
const require = createRequire(resolve(directory, "package.json"));
const moduleUrl = name => pathToFileURL(resolve(directory, "node_modules/@mimicai", name, "dist/index.js"));
const { StripeAdapter, startStripeMcpServer } = await import(moduleUrl("adapter-stripe"));

if (port === "mcp") {
  await startStripeMcpServer();
} else {
  const { StateStore } = await import(moduleUrl("core"));
  const app = require("fastify")();
  const store = new StateStore();

  for (const number of ["1001", "1002"]) {
    const id = "ch_shop" + number;
    store.set("stripe:charges", id, {
      id, object: "charge", description: "Order O-" + number, amount: 2500,
      currency: "usd", paid: true, captured: true, status: "succeeded",
      refunded: false, amount_refunded: 0, livemode: false, created: Math.floor(Date.now() / 1000),
    });
  }
  await new StripeAdapter().registerRoutes(app, new Map(), store);
  await app.listen({ host: "127.0.0.1", port: Number(port) });
}
