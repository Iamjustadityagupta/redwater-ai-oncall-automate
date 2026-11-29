const config = { async rewrites() { return [{source: '/control/:path*',destination: 'http://127.0.0.1:8000/v1/:path*'}] } };
export default config;
