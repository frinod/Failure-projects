/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Proxy API calls to the FastAPI backend during dev so the UI is same-origin.
  async rewrites() {
    const backend = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8010";
    return [
      { source: "/api/:path*", destination: `${backend}/:path*` },
    ];
  },
};
module.exports = nextConfig;
