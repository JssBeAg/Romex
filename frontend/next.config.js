/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  skipTrailingSlashRedirect: true,

  async rewrites() {
    const backend = process.env.BACKEND_URL;

    if (!backend) {
      return [];
    }

    const target = backend.replace(/\/$/, "");

    return [
      {
        source: "/api/:path*/",
        destination: `${target}/api/:path*/`,
      },
      {
        source: "/api/:path*",
        destination: `${target}/api/:path*`,
      },
    ];
  },
};

module.exports = nextConfig;
