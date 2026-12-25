// app.json plus build-time settings. EXPO_PUBLIC_BASE_PATH: the website lives under a sub-path
// (GitHub Pages: https://<user>.github.io/<repo>/), so links and files must start with it.
module.exports = ({ config }) => {
  const base = (process.env.EXPO_PUBLIC_BASE_PATH || "/").replace(/\/+$/, "");
  if (base) config.experiments = { ...config.experiments, baseUrl: base };
  return config;
};
