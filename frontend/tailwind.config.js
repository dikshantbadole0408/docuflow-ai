/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // Graphite workspace. Kept under the historical `ink` key so every
        // existing surface inherits the new palette without a class rename.
        ink: {
          950: '#08090b',
          900: '#0b0d10',
          850: '#101318',
          800: '#14171d',
          750: '#191d24',
          700: '#1f242c',
          600: '#2a303a',
          500: '#3a424e',
        },
        // One accent, used for primary actions, current state and focus only.
        gold: {
          300: '#f0c07a',
          400: '#e0a24a',
          500: '#c98a34',
        },
        mint: { 400: '#4fb286' },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
        display: ['"Playfair Display"', 'Georgia', 'serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'Menlo', 'monospace'],
      },
      borderRadius: {
        lg: '8px',
        xl: '10px',
        '2xl': '12px',
      },
      boxShadow: {
        panel: '0 1px 0 0 rgba(255,255,255,0.03) inset, 0 12px 32px -24px rgba(0,0,0,0.9)',
        overlay: '0 24px 64px -24px rgba(0,0,0,0.85)',
      },
      keyframes: {
        'fade-up': {
          '0%': { opacity: '0', transform: 'translateY(4px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
      },
      animation: { 'fade-up': 'fade-up .18s ease-out' },
    },
  },
  plugins: [],
}
