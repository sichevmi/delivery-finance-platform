/** @type {import('tailwindcss').Config} */
module.exports = {
  // Тёмная тема переключается классом .dark на <html> (localStorage + prefers-color-scheme,
  // см. src/store/theme.tsx), поэтому нужен class-режим, а не media.
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "Segoe UI", "system-ui", "-apple-system", "sans-serif"],
      },
      colors: {
        // <alpha-value> обязателен: без него Tailwind не умеет модификаторы
        // прозрачности (bg-destructive/10, text-muted-foreground/70 и т.п.).
        border: "hsl(var(--sh-border) / <alpha-value>)",
        input: "hsl(var(--sh-input) / <alpha-value>)",
        ring: "hsl(var(--sh-ring) / <alpha-value>)",
        background: "hsl(var(--sh-background) / <alpha-value>)",
        foreground: "hsl(var(--sh-foreground) / <alpha-value>)",
        primary: {
          DEFAULT: "hsl(var(--sh-primary) / <alpha-value>)",
          foreground: "hsl(var(--sh-primary-foreground) / <alpha-value>)",
        },
        secondary: {
          DEFAULT: "hsl(var(--sh-secondary) / <alpha-value>)",
          foreground: "hsl(var(--sh-secondary-foreground) / <alpha-value>)",
        },
        destructive: {
          DEFAULT: "hsl(var(--sh-destructive) / <alpha-value>)",
          foreground: "hsl(var(--sh-destructive-foreground) / <alpha-value>)",
        },
        muted: {
          DEFAULT: "hsl(var(--sh-muted) / <alpha-value>)",
          foreground: "hsl(var(--sh-muted-foreground) / <alpha-value>)",
        },
        accent: {
          DEFAULT: "hsl(var(--sh-accent) / <alpha-value>)",
          foreground: "hsl(var(--sh-accent-foreground) / <alpha-value>)",
        },
        popover: {
          DEFAULT: "hsl(var(--sh-popover) / <alpha-value>)",
          foreground: "hsl(var(--sh-popover-foreground) / <alpha-value>)",
        },
        card: {
          DEFAULT: "hsl(var(--sh-card) / <alpha-value>)",
          foreground: "hsl(var(--sh-card-foreground) / <alpha-value>)",
        },
        income: "hsl(var(--sh-income) / <alpha-value>)",
        expense: "hsl(var(--sh-expense) / <alpha-value>)",
      },
      borderRadius: {
        lg: "var(--sh-radius)",
        md: "calc(var(--sh-radius) - 4px)",
        sm: "calc(var(--sh-radius) - 8px)",
      },
      keyframes: {
        "accordion-down": {
          from: { height: "0" },
          to: { height: "var(--radix-accordion-content-height)" },
        },
        "accordion-up": {
          from: { height: "var(--radix-accordion-content-height)" },
          to: { height: "0" },
        },
      },
      animation: {
        "accordion-down": "accordion-down 0.2s ease-out",
        "accordion-up": "accordion-up 0.2s ease-out",
      },
    },
  },
  plugins: [require("tailwindcss-animate")],
};
