import type { AccountType } from "../api/accounting";

/**
 * Цветовая тема карточки счёта: полоса-акцент, мягкий градиент фона, плитка
 * иконки, бейджи и индикатор прогресса. Палитра подобрана под светлую тему:
 * насыщенные оттенки только в тонких акцентах, фон карточки остаётся светлым.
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
    wash: "bg-gradient-to-r from-indigo-50/80 via-card to-card",
    iconTile: "bg-indigo-500/10 text-indigo-600",
    badge: "border-transparent bg-indigo-500/10 text-indigo-700",
    chip: "border-transparent bg-indigo-500/5 text-indigo-700",
    progress: "bg-gradient-to-r from-indigo-400 to-blue-600",
    hoverBorder: "hover:border-indigo-300",
  },
  // Кредитная карта — красно-оранжевый.
  credit_card: {
    accent: "bg-gradient-to-b from-orange-400 to-red-600",
    wash: "bg-gradient-to-r from-orange-50/80 via-card to-card",
    iconTile: "bg-orange-500/10 text-orange-600",
    badge: "border-transparent bg-orange-500/10 text-orange-700",
    chip: "border-transparent bg-orange-500/5 text-orange-700",
    progress: "bg-gradient-to-r from-orange-400 to-red-500",
    hoverBorder: "hover:border-orange-300",
  },
  // Кредит — фиолетовый.
  credit: {
    accent: "bg-gradient-to-b from-violet-400 to-purple-600",
    wash: "bg-gradient-to-r from-violet-50/80 via-card to-card",
    iconTile: "bg-violet-500/10 text-violet-600",
    badge: "border-transparent bg-violet-500/10 text-violet-700",
    chip: "border-transparent bg-violet-500/5 text-violet-700",
    progress: "bg-gradient-to-r from-violet-400 to-purple-600",
    hoverBorder: "hover:border-violet-300",
  },
  // Сплит — зелёный.
  split: {
    accent: "bg-gradient-to-b from-emerald-400 to-green-600",
    wash: "bg-gradient-to-r from-emerald-50/80 via-card to-card",
    iconTile: "bg-emerald-500/10 text-emerald-600",
    badge: "border-transparent bg-emerald-500/10 text-emerald-700",
    chip: "border-transparent bg-emerald-500/5 text-emerald-700",
    progress: "bg-gradient-to-r from-emerald-400 to-green-600",
    hoverBorder: "hover:border-emerald-300",
  },
  // Накопительный — бирюзовый.
  savings: {
    accent: "bg-gradient-to-b from-teal-400 to-cyan-600",
    wash: "bg-gradient-to-r from-teal-50/80 via-card to-card",
    iconTile: "bg-teal-500/10 text-teal-600",
    badge: "border-transparent bg-teal-500/10 text-teal-700",
    chip: "border-transparent bg-teal-500/5 text-teal-700",
    progress: "bg-gradient-to-r from-teal-400 to-cyan-600",
    hoverBorder: "hover:border-teal-300",
  },
  // Наличные — серый/золотой.
  cash: {
    accent: "bg-gradient-to-b from-slate-300 to-amber-400",
    wash: "bg-gradient-to-r from-amber-50/70 via-card to-card",
    iconTile: "bg-amber-100 text-amber-700",
    badge: "border-transparent bg-slate-100 text-slate-700",
    chip: "border-transparent bg-amber-500/5 text-amber-700",
    progress: "bg-gradient-to-r from-slate-400 to-amber-400",
    hoverBorder: "hover:border-amber-300",
  },
};

/** Тема карточки счёта; для неизвестного типа — нейтральная «наличные». */
export function accountTheme(type: string): AccountTheme {
  return THEMES[type as AccountType] ?? THEMES.cash;
}
