// The hosted review paints immediately. The workstation can spend several
// seconds building its first plan before it needs a font.
const preload = `    <link
      rel="preload"
      href="/node_modules/@fontsource-variable/inter/files/inter-latin-wght-normal.woff2"
      as="font"
      type="font/woff2"
      crossorigin
    />`;

export default ({ mode }) => ({
  plugins: [
    {
      name: "meridian-hosted-font",
      transformIndexHtml: {
        order: "pre",
        handler(html) {
          return html.replace(
            "    <!-- hosted-font -->",
            mode === "hosted" ? preload : "",
          );
        },
      },
    },
  ],
  build: {
    target: "es2022",
    rollupOptions: {
      output: {
        manualChunks: { charts: ["recharts"] },
      },
    },
  },
  server: { proxy: { "/api": "http://127.0.0.1:8741" } },
});
