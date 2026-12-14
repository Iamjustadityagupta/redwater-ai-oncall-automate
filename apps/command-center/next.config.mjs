const port = Number(process.env.AEGIS_LOCAL_PORT || 8000);
if (!Number.isInteger(port) || port < 8000 || port > 8019) throw Error("Invalid local API port");
export default {
  experimental: { proxyTimeout: 240000 },
  async rewrites() {
    return [{source: "/control/:path*", destination: `http://127.0.0.1:${port}/v1/:path*`}];
  },
};
