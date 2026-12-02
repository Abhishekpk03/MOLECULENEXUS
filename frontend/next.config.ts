import type { NextConfig } from "next";
import path from "node:path";

const fullStack = process.env.MOLECULENS_FULL_STACK === "1";
const config: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  typescript: { tsconfigPath: fullStack ? "tsconfig.connected.json" : "tsconfig.json" },
  webpack(config) {
    config.resolve.alias["@platform"] = path.resolve(process.cwd(), fullStack ? "src/platform/connected/index.tsx" : "src/platform/offline.tsx");
    return config;
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${process.env.API_INTERNAL_URL || "http://127.0.0.1:8000"}/api/:path*` }];
  },
  async headers() {
    return [{
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Permissions-Policy", value: "camera=(), geolocation=(), microphone=(self)" },
        { key: "Content-Security-Policy", value: "default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; worker-src 'self' blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'" }
      ]
    }];
  }
};
export default config;
