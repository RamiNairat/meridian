export default {
  build: {
    target: "es2022",
    rollupOptions: {
      output: {
        manualChunks: { charts: ["recharts"] },
      },
    },
  },
  server: { proxy: { "/api": "http://127.0.0.1:8741" } },
};
