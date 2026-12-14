const port = Number(process.env.AEGIS_LOCAL_PORT || 8000);
if (!Number.isInteger(port) || port < 8000 || port > 8019) throw Error("Invalid local API port");
const host = process.env.AEGIS_API_ORIGIN?.trim();
if (host && !/^https:\/\/[a-z0-9.-]+(?::[0-9]+)?\/?$/i.test(host)) {
  throw Error("AEGIS_API_ORIGIN must be an HTTPS origin without a path or credentials");
}
const origin = host ? new URL(host).origin : process.env.VERCEL ? null : "http://127.0.0.1:" + port;
export default {
  experimental: { proxyTimeout: 240000 },
  env: { NEXT_PUBLIC_AEGIS_MODE: host ? "hosted" : origin ? "local" : "demo" },
  async rewrites() {
    if (!origin) return [];
    return [{source: "/control/:path*", destination: origin + "/v1/:path*"}];
  },
};
