/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ['./src/**/*.{js,ts,jsx,tsx,mdx}'],
  theme: {
    extend: {
      colors: {
        jarvis: {
          cyan:    '#00D9FF',
          green:   '#00FF99',
          blue:    '#009DFF',
          gold:    '#FFC857',
          teal:    '#33F2FF',
          dark:    '#020812',
          panel:   '#051326',
        },
      },
      fontFamily: {
        orbitron: ['Orbitron', 'sans-serif'],
        rajdhani: ['Rajdhani', 'sans-serif'],
        mono:     ['IBM Plex Mono', 'monospace'],
        space:    ['Space Grotesk', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
