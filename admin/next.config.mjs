/** Static export: the dashboard is plain files that any web server (or the Caddy in front of the API) can host. */
const config = { output: "export", trailingSlash: true, images: { unoptimized: true } };
export default config;
