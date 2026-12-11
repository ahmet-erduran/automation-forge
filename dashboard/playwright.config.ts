import { defineConfig } from "@playwright/test";

const baseURL = process.env.FORGE_TEST_URL ?? "http://127.0.0.1:18080";
const testCertificate = process.env.FORGE_TEST_TLS_SPKI;
if (testCertificate && !["127.0.0.1", "localhost"].includes(new URL(baseURL).hostname)) {
  throw new Error("The temporary browser TLS certificate is limited to a loopback test server.");
}

export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  timeout: 60_000,
  use: {
    baseURL,
    launchOptions: testCertificate ? { args: [`--ignore-certificate-errors-spki-list=${testCertificate}`] } : undefined,
    channel: process.env.FORGE_BROWSER_CHANNEL,
    trace: "retain-on-failure",
  },
});
