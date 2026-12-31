import type { AccountType } from "../api/accounting";

/**
 * Цветовая тема карточки счёта: полоса-акцент, мягкий градиент фона, плитка
 * иконки, бейджи и индикатор прогресса. Палитра подобрана под светлую тему:
 * насыщенные оттенки только в тонких акцентах, фон карточки остаётся светлым.
 *
 * Тёмная тема (darkMode: "class") — спокойная и нейтральная: все подложки
 * серые (bg-muted / bg-border), цвет остаётся только в смысловых деталях.
 *  - фон карточки ровный bg-card: градиент wash выключается целиком через
 *    dark:bg-none (background-image: none). Переопределять только from-стоп
 *    недостаточно: `dark:from-*` затирает ещё и `--tw-gradient-to` (делая его
 *    прозрачным) и сбрасывает средний стоп от via-card, из-за чего на тёмной
 *    карточке оставалась цветная/серая «дымка»;
 *  - вместе с dark:bg-none обязателен dark:bg-card: twMerge (cn) считает
 *    bg-gradient-to-r и bg-card конфликтующими и выкидывает базовый bg-card,
 *    так что без явного dark:bg-card фон карточки в тёмной теме прозрачный;
 *  - полоса слева тоже нейтрализуется парой dark:bg-none + dark:bg-border:
 *    без bg-none градиент (background-image) перекрыл бы цвет фона;
 *  - бейдж типа, чипы-детали и плитка иконки — серые подложки
 *    (dark:bg-muted + dark:text-muted-foreground); цвет типа счёта остаётся
 *    только у глифа иконки (dark:text-*-400) и у брендовых логотипов;
 *  - смысл в тёмной теме кодируют числа, а не подложки: долг/остаток —
 *    text-expense, доступно — text-income, грейс — amber, отрицательный
 *    баланс — text-expense (цвета значений задаются в AccountChips);
 *  - цветной остаётся и полоса прогресса (theme.progress), а рамка карточки
 *    при наведении — нейтральная (dark:hover:border-ring/40).
 */
export interface AccountTheme {
  /** Полоса-акцент слева: градиент в light, нейтральная линия border в dark. */
  accent: string;
  /** Мягкий градиент фона карточки (карточка остаётся светлой). */
  wash: string;
  /** Плитка иконки типа счёта (в dark — bg-muted, цвет остаётся у глифа). */
  iconTile: string;
  /** Бейдж типа счёта (в dark — нейтральный bg-muted). */
  badge: string;
  /** Бейджи-детали: долг, лимит, грейс, платёж. */
  chip: string;
  /** Индикатор прогресса. */
  progress: string;
  /** Рамка карточки при наведении (в dark — нейтральная ring). */
  hoverBorder: string;
}

const THEMES: Record<AccountType, AccountTheme> = {
  // Карта — индиго/синий.
  card: {
    accent: "bg-gradient-to-b from-indigo-400 to-blue-600 dark:bg-none dark:bg-border",
    wash: "bg-gradient-to-r from-indigo-50/80 via-card to-card dark:bg-none dark:bg-card",
    iconTile: "bg-indigo-500/10 text-indigo-600 dark:bg-muted dark:text-indigo-400",
    badge:
      "border-transparent bg-indigo-500/10 text-indigo-700 dark:bg-muted dark:text-muted-foreground",
    chip:
      "border-transparent bg-indigo-500/5 text-indigo-700 dark:bg-muted dark:text-muted-foreground",
    progress: "bg-gradient-to-r from-indigo-400 to-blue-600",
    hoverBorder: "hover:border-indigo-300 dark:hover:border-ring/40",
  },
  // Кредитная карта — красно-оранжевый.
  credit_card: {
    accent: "bg-gradient-to-b from-orange-400 to-red-600 dark:bg-none dark:bg-border",
    wash: "bg-gradient-to-r from-orange-50/80 via-card to-card dark:bg-none dark:bg-card",
    iconTile: "bg-orange-500/10 text-orange-600 dark:bg-muted dark:text-orange-400",
    badge:
      "border-transparent bg-orange-500/10 text-orange-700 dark:bg-muted dark:text-muted-foreground",
    chip:
      "border-transparent bg-orange-500/5 text-orange-700 dark:bg-muted dark:text-muted-foreground",
    progress: "bg-gradient-to-r from-orange-400 to-red-500",
    hoverBorder: "hover:border-orange-300 dark:hover:border-ring/40",
  },
  // Кредит — фиолетовый.
  credit: {
    accent: "bg-gradient-to-b from-violet-400 to-purple-600 dark:bg-none dark:bg-border",
    wash: "bg-gradient-to-r from-violet-50/80 via-card to-card dark:bg-none dark:bg-card",
    iconTile: "bg-violet-500/10 text-violet-600 dark:bg-muted dark:text-violet-400",
    badge:
      "border-transparent bg-violet-500/10 text-violet-700 dark:bg-muted dark:text-muted-foreground",
    chip:
      "border-transparent bg-violet-500/5 text-violet-700 dark:bg-muted dark:text-muted-foreground",
    progress: "bg-gradient-to-r from-violet-400 to-purple-600",
    hoverBorder: "hover:border-violet-300 dark:hover:border-ring/40",
  },
  // Сплит — зелёный.
  split: {
    accent: "bg-gradient-to-b from-emerald-400 to-green-600 dark:bg-none dark:bg-border",
    wash: "bg-gradient-to-r from-emerald-50/80 via-card to-card dark:bg-none dark:bg-card",
    iconTile: "bg-emerald-500/10 text-emerald-600 dark:bg-muted dark:text-emerald-400",
    badge:
      "border-transparent bg-emerald-500/10 text-emerald-700 dark:bg-muted dark:text-muted-foreground",
    chip:
      "border-transparent bg-emerald-500/5 text-emerald-700 dark:bg-muted dark:text-muted-foreground",
    progress: "bg-gradient-to-r from-emerald-400 to-green-600",
    hoverBorder: "hover:border-emerald-300 dark:hover:border-ring/40",
  },
  // Накопительный — бирюзовый.
  savings: {
    accent: "bg-gradient-to-b from-teal-400 to-cyan-600 dark:bg-none dark:bg-border",
    wash: "bg-gradient-to-r from-teal-50/80 via-card to-card dark:bg-none dark:bg-card",
    iconTile: "bg-teal-500/10 text-teal-600 dark:bg-muted dark:text-teal-400",
    badge:
      "border-transparent bg-teal-500/10 text-teal-700 dark:bg-muted dark:text-muted-foreground",
    chip:
      "border-transparent bg-teal-500/5 text-teal-700 dark:bg-muted dark:text-muted-foreground",
    progress: "bg-gradient-to-r from-teal-400 to-cyan-600",
    hoverBorder: "hover:border-teal-300 dark:hover:border-ring/40",
  },
  // Наличные — серый/золотой.
  cash: {
    accent: "bg-gradient-to-b from-slate-300 to-amber-400 dark:bg-none dark:bg-border",
    wash: "bg-gradient-to-r from-amber-50/70 via-card to-card dark:bg-none dark:bg-card",
    iconTile: "bg-amber-100 text-amber-700 dark:bg-muted dark:text-amber-300",
    badge:
      "border-transparent bg-slate-100 text-slate-700 dark:bg-muted dark:text-muted-foreground",
    chip:
      "border-transparent bg-amber-500/5 text-amber-700 dark:bg-muted dark:text-muted-foreground",
    progress: "bg-gradient-to-r from-slate-400 to-amber-400",
    hoverBorder: "hover:border-amber-300 dark:hover:border-ring/40",
  },
};

/** Тема карточки счёта; для неизвестного типа — нейтральная «наличные». */
export function accountTheme(type: string): AccountTheme {
  return THEMES[type as AccountType] ?? THEMES.cash;
}
