import path from "node:path";

const backendUrl = process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:9876";

const nextConfig = {
  allowedDevOrigins: ["127.0.0.1"],
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backendUrl}/:path*` }];
  },
  experimental: { useTypeScriptCli: true, proxyTimeout: 330_000 },
  turbopack: {
    resolveAlias: {
      "@": path.resolve(process.cwd()),
    },
  },
};

export default nextConfig;
