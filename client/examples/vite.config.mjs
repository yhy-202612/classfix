import { fileURLToPath, URL } from 'node:url'
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'
import { defineConfig } from 'vite'
import { viteSingleFile } from 'vite-plugin-singlefile'

function licenseNotices() {
  return {
    name: 'example-license-notices',
    generateBundle(_options, bundle) {
      const packages = new Set()
      for (const output of Object.values(bundle)) {
        if (output.type !== 'chunk') continue
        for (const id of Object.keys(output.modules)) {
          const path = id.replaceAll('\\', '/')
          const folder = path.lastIndexOf('/node_modules/')
          if (folder < 0) continue
          const start = folder + '/node_modules/'.length
          const parts = path.slice(start).split('/')
          packages.add(path.slice(0, start) + parts.slice(0, parts[0].startsWith('@') ? 2 : 1).join('/'))
        }
      }
      const notices = [readFileSync('LICENSE', 'utf8')]
      for (const directory of [...packages].sort()) {
        const manifest = join(directory, 'package.json')
        if (!existsSync(manifest)) continue
        const { name, version, license } = JSON.parse(readFileSync(manifest, 'utf8'))
        const names = readdirSync(directory).filter((file) => /^(license|notice|copying)(\b|[._-])/i.test(file))
        notices.push([name + ' ' + version + ' (' + license + ')',
                      ...names.map((file) => readFileSync(join(directory, file), 'utf8'))].join('\n\n'))
      }
      this.emitFile({ type: 'asset', fileName: 'LICENSES.txt', source: notices.join('\n\n' + '-'.repeat(72) + '\n\n') })
    },
  }
}

export default defineConfig({
  plugins: [react(), tailwind(), licenseNotices(), viteSingleFile()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src/', import.meta.url)) } },
  build: { assetsInlineLimit: 10_000_000 },
})
