import vue from '@vitejs/plugin-vue'
import type { Plugin } from 'vite'
import { defineConfig } from 'vitest/config'

const api = process.env.API_URL ?? 'http://127.0.0.1:8000'

// Adresse publique du site : fournie par Vercel, ou par SITE_URL ailleurs. Sans elle, rien n'est annoncé.
const host = process.env.VERCEL_PROJECT_PRODUCTION_URL
const site = (process.env.SITE_URL ?? (host ? `https://${host}` : '')).replace(/\/$/, '')
const PAGES = ['/', '/?page=a-propos', '/?page=confidentialite', '/?page=mentions-legales']

/** Adresses complètes exigées par les réseaux sociaux et les moteurs de recherche. */
const publicAddress: Plugin = {
  name: 'adresse-publique',
  apply: 'build',
  transformIndexHtml: (_, { path }) =>
    site && path === '/index.html'
      ? [
          { tag: 'meta', attrs: { property: 'og:url', content: `${site}/` }, injectTo: 'head' },
          { tag: 'meta', attrs: { property: 'og:image', content: `${site}/partage.png` }, injectTo: 'head' },
          { tag: 'meta', attrs: { property: 'og:image:alt', content: 'Music Finder : deux formes d’onde face à face' }, injectTo: 'head' },
        ]
      : [],
  generateBundle() {
    this.emitFile({
      type: 'asset',
      fileName: 'robots.txt',
      source: `User-agent: *\nDisallow: /api/\nDisallow: /lecteur-spotify.html\nDisallow: /lecteur-youtube.html\n${site ? `\nSitemap: ${site}/sitemap.xml\n` : ''}`,
    })
    if (!site) return
    const urls = PAGES.map((page) => `  <url><loc>${site}${page}</loc></url>`).join('\n')
    this.emitFile({
      type: 'asset',
      fileName: 'sitemap.xml',
      source: `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>\n`,
    })
  },
}

export default defineConfig({
  // Les tests n'ont pas besoin du fichier : sous Windows, son adresse sans disque les empêche de démarrer.
  plugins: [vue({ template: { transformAssetUrls: !process.env.VITEST } }), publicAddress],
  build: { rollupOptions: { input: ['index.html', 'lecteur-youtube.html'] } },
  test: { environment: 'happy-dom', setupFiles: './src/testing.ts' },
  server: { proxy: { '/api': api } },
})
