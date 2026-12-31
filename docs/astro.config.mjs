import { defineConfig } from 'astro/config'
import starlight from '@astrojs/starlight'
import shiki from './src/grammar.mjs'

export default defineConfig({
  site: 'https://ks250206.github.io',
  base: process.env.SHIKI_BASE || '/',
  trailingSlash: 'always',
  integrations: [
    starlight({
      title: 'Michi',
      description: 'Shiki の HTTP ルーティング・WebSocket・テスト用ライブラリ Michi（道）の公式ガイド',
      locales: { root: { label: '日本語', lang: 'ja' } },
      favicon: '/mark.svg',
      logo: { src: './public/mark.svg', alt: '' },
      social: [{ icon: 'github', label: 'GitHub', href: 'https://github.com/ks250206/michi' }],
      customCss: ['./src/styles/theme.css'],
      expressiveCode: { shiki: { langs: [shiki] } },
      sidebar: [
        {
          label: 'はじめに',
          items: ['guide/start'],
        },
        {
          label: '機能ガイド',
          items: [
            'guide/routing',
            'guide/middleware',
            'guide/runtime',
            'guide/typed',
          ],
        },
        {
          label: 'リファレンス',
          items: ['reference/api'],
        },
      ],
    }),
  ],
})
