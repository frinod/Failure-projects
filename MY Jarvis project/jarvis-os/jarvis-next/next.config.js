/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Allow importing from frontend/src/lib — reuse existing voice primitives
  transpilePackages: [],
}

module.exports = nextConfig
