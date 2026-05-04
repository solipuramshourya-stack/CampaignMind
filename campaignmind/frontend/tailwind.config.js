/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: {
          DEFAULT: "#2d9e5f",
          dark: "#1e7a46",
          muted: "#9a9a8a",
        },
      },
      fontFamily: {
        sans: ["ui-sans-serif", "system-ui", "Nunito", "sans-serif"],
      },
    },
  },
  plugins: [],
};
