/** @type {import('tailwindcss').Config} */
const v = (name) => `rgb(var(--${name}) / <alpha-value>)`;
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: { sans: ['"Public Sans"', "system-ui", "Segoe UI", "Roboto", "sans-serif"] },
      colors: {
        bg: v("bg"), panel: v("panel"), raised: v("raised"), line: v("line"), ink: v("ink"), muted: v("muted"),
        brand: v("brand"), "brand-ink": v("brand-ink"),
        minor: v("minor"), moderate: v("moderate"), severe: v("severe"), ok: v("ok"),
      },
      borderRadius: { panel: "6px" },
    },
  },
  plugins: [],
};
