// NOTE: static output only; the Python engine (`./jh serve`) is the server
import { defineConfig } from "astro/config";
import svelte from "@astrojs/svelte";

export default defineConfig({
  output: "static",
  integrations: [svelte()],
  // NOTE: for GitHub Pages (lme20.github.io/jobhunt-app/), publish_site.sh builds with JH_BASE=/jobhunt-app/
  base: process.env.JH_BASE ?? "/",
  // NOTE: the dev engine allows http://localhost:4321 only; fail rather than move to 4322
  vite: { server: { strictPort: true } },
});
