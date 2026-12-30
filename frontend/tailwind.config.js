/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        surface: {
          950: "#090b10",
          900: "#0f131b",
          800: "#171c28",
          700: "#222938",
        },
      },
    },
  },
  plugins: [],
};
