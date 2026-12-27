/** The browser talks to the backend through this app, so no CORS setup is needed. */
export default {
  async rewrites() {
    return [{ source: "/backend/:path*", destination: `${process.env.BACKEND_URL}/:path*` }];
  },
};
