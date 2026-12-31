import type { AccountType } from "../api/accounting";

/**
 * Цветовая тема карточки счёта: полоса-акцент, мягкий градиент фона, плитка
 * иконки, бейджи и индикатор прогресса. Палитра подобрана под светлую тему:
 * насыщенные оттенки только в тонких акцентах, фон карточки остаётся светлым.
 * Для тёмной темы у каждой темы есть dark:-варианты (Tailwind, darkMode: "class"):
 * светлые подложки заменяются полупрозрачными цветными, текст — более светлым
 * оттенком, иначе text-*-700 не читается на тёмном фоне.
 */
export interface AccountTheme {
  /** Вертикальный градиент полосы-акцента слева. */
  accent: string;
  /** Мягкий градиент фона карточки (карточка остаётся светлой). */
  wash: string;
  /** Плитка иконки типа счёта. */
  iconTile: string;
  /** Бейдж типа счёта. */
  badge: string;
  /** Бейджи-детали: долг, лимит, грейс, платёж. */
  chip: string;
  /** Индикатор прогресса. */
  progress: string;
  /** Рамка карточки при наведении. */
  hoverBorder: string;
}

const THEMES: Record<AccountType, AccountTheme> = {
  // Карта — индиго/синий.
  card: {
    accent: "bg-gradient-to-b from-indigo-400 to-blue-600",
    wash: "bg-gradient-to-r from-indigo-50/80 via-card to-card dark:from-indigo-500/20",
    iconTile: "bg-indigo-500/10 text-indigo-600 dark:bg-indigo-500/15 dark:text-indigo-400",
    badge:
      "border-transparent bg-indigo-500/10 text-indigo-700 dark:bg-indigo-500/15 dark:text-indigo-300",
    chip:
      "border-transparent bg-indigo-500/5 text-indigo-700 dark:bg-indigo-500/10 dark:text-indigo-300",
    progress: "bg-gradient-to-r from-indigo-400 to-blue-600",
    hoverBorder: "hover:border-indigo-300 dark:hover:border-indigo-400/50",
  },
  // Кредитная карта — красно-оранжевый.
  credit_card: {
    accent: "bg-gradient-to-b from-orange-400 to-red-600",
    wash: "bg-gradient-to-r from-orange-50/80 via-card to-card dark:from-orange-500/20",
    iconTile: "bg-orange-500/10 text-orange-600 dark:bg-orange-500/15 dark:text-orange-400",
    badge:
      "border-transparent bg-orange-500/10 text-orange-700 dark:bg-orange-500/15 dark:text-orange-300",
    chip:
      "border-transparent bg-orange-500/5 text-orange-700 dark:bg-orange-500/10 dark:text-orange-300",
    progress: "bg-gradient-to-r from-orange-400 to-red-500",
    hoverBorder: "hover:border-orange-300 dark:hover:border-orange-400/50",
  },
  // Кредит — фиолетовый.
  credit: {
    accent: "bg-gradient-to-b from-violet-400 to-purple-600",
    wash: "bg-gradient-to-r from-violet-50/80 via-card to-card dark:from-violet-500/20",
    iconTile: "bg-violet-500/10 text-violet-600 dark:bg-violet-500/15 dark:text-violet-400",
    badge:
      "border-transparent bg-violet-500/10 text-violet-700 dark:bg-violet-500/15 dark:text-violet-300",
    chip:
      "border-transparent bg-violet-500/5 text-violet-700 dark:bg-violet-500/10 dark:text-violet-300",
    progress: "bg-gradient-to-r from-violet-400 to-purple-600",
    hoverBorder: "hover:border-violet-300 dark:hover:border-violet-400/50",
  },
  // Сплит — зелёный.
  split: {
    accent: "bg-gradient-to-b from-emerald-400 to-green-600",
    wash: "bg-gradient-to-r from-emerald-50/80 via-card to-card dark:from-emerald-500/20",
    iconTile: "bg-emerald-500/10 text-emerald-600 dark:bg-emerald-500/15 dark:text-emerald-400",
    badge:
      "border-transparent bg-emerald-500/10 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300",
    chip:
      "border-transparent bg-emerald-500/5 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300",
    progress: "bg-gradient-to-r from-emerald-400 to-green-600",
    hoverBorder: "hover:border-emerald-300 dark:hover:border-emerald-400/50",
  },
  // Накопительный — бирюзовый.
  savings: {
    accent: "bg-gradient-to-b from-teal-400 to-cyan-600",
    wash: "bg-gradient-to-r from-teal-50/80 via-card to-card dark:from-teal-500/20",
    iconTile: "bg-teal-500/10 text-teal-600 dark:bg-teal-500/15 dark:text-teal-400",
    badge:
      "border-transparent bg-teal-500/10 text-teal-700 dark:bg-teal-500/15 dark:text-teal-300",
    chip: "border-transparent bg-teal-500/5 text-teal-700 dark:bg-teal-500/10 dark:text-teal-300",
    progress: "bg-gradient-to-r from-teal-400 to-cyan-600",
    hoverBorder: "hover:border-teal-300 dark:hover:border-teal-400/50",
  },
  // Наличные — серый/золотой.
  cash: {
    accent: "bg-gradient-to-b from-slate-300 to-amber-400",
    wash: "bg-gradient-to-r from-amber-50/70 via-card to-card dark:from-amber-500/15",
    iconTile: "bg-amber-100 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300",
    badge: "border-transparent bg-slate-100 text-slate-700 dark:bg-slate-500/15 dark:text-slate-300",
    chip: "border-transparent bg-amber-500/5 text-amber-700 dark:bg-amber-500/10 dark:text-amber-300",
    progress: "bg-gradient-to-r from-slate-400 to-amber-400",
    hoverBorder: "hover:border-amber-300 dark:hover:border-amber-400/50",
  },
};

/** Тема карточки счёта; для неизвестного типа — нейтральная «наличные». */
export function accountTheme(type: string): AccountTheme {
  return THEMES[type as AccountType] ?? THEMES.cash;
}
