import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vite';

import { viteStaticCopy } from 'vite-plugin-static-copy';

export default defineConfig({
	plugins: [
		sveltekit(),
		viteStaticCopy({
			targets: [
				{
					src: 'node_modules/onnxruntime-web/dist/*.jsep.*',
					dest: 'wasm'
				}
			]
		})
	],
	resolve: {
		alias: {
			'mermaid': 'mermaid/dist/mermaid.esm.mjs'
		}
	},
	optimizeDeps: {
		exclude: ['pdfjs-dist', 'y-prosemirror', 'y-protocols'],
		esbuildOptions: {
			target: 'esnext'
		}
	},
	ssr: {
		noExternal: ['mermaid']
	},
	define: {
		APP_VERSION: JSON.stringify(process.env.npm_package_version),
		APP_BUILD_HASH: JSON.stringify(process.env.APP_BUILD_HASH || 'dev-build')
	},
	build: {
		sourcemap: true,
		commonjsOptions: {
			include: [/node_modules/]
		}
	},
	server: {
		fs: {
			strict: false
		}
	},
	worker: {
		format: 'es'
	},
	esbuild: {
		pure: process.env.ENV === 'dev' ? [] : ['console.log', 'console.debug', 'console.error']
	}
});
