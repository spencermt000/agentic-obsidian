/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        base: '#0a0a0a',
        surface: '#141414',
        overlay: '#1e1e1e',
        text: '#f0f0f0',
        muted: '#666666',
        accent: '#0066ff',
        border: '#222222',
      },
      fontFamily: {
        editor: ['JetBrains Mono', 'monospace'],
        ui: ['Inter', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
