/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "monospace"],
      },
      colors: {
        brand: {
          purple: "#3B1F5E",
          purpleLight: "#533180",
          orange: "#E85D2A",
          warmWhite: "#FAF8F5",
        },
      },
    },
  },
  plugins: [],
};
