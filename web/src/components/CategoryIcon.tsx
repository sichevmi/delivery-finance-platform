import {
  ArrowDownRight,
  ArrowLeftRight,
  ArrowUpRight,
  BookOpen,
  Briefcase,
  Bus,
  Car,
  CircleMinus,
  CirclePlus,
  Coffee,
  Dumbbell,
  Film,
  Fuel,
  Gamepad2,
  Gift,
  HeartPulse,
  House,
  Laptop,
  type LucideIcon,
  Music,
  Package,
  PawPrint,
  Percent,
  PiggyBank,
  Pill,
  Plane,
  Receipt,
  Shirt,
  ShoppingBasket,
  ShoppingCart,
  Smartphone,
  Tv,
  Utensils,
  Wallet,
  Wifi,
  Zap,
} from "lucide-react";
import type { Kind } from "../api/accounting";
import { cn } from "@/lib/utils";

/**
 * Ключ иконки категории (kebab-case — как в миграции b2c3d4e5f6a7) → иконка lucide.
 * Карта статичная, чтобы в бандл попадали только используемые иконки
 * (в lucide ~1500 иконок, dynamicIconImports тянет их все).
 * ВАЖНО: при добавлении ключей сюда же расширять миграцию/дефолтные категории
 * в backend/app/modules/accounting/services.py.
 */
export const CATEGORY_ICONS: Record<string, LucideIcon> = {
  "shopping-cart": ShoppingCart,
  bus: Bus,
  house: House,
  pill: Pill,
  "gamepad-2": Gamepad2,
  "circle-minus": CircleMinus,
  briefcase: Briefcase,
  laptop: Laptop,
  gift: Gift,
  "circle-plus": CirclePlus,
  car: Car,
  utensils: Utensils,
  coffee: Coffee,
  "heart-pulse": HeartPulse,
  film: Film,
  smartphone: Smartphone,
  shirt: Shirt,
  "paw-print": PawPrint,
  plane: Plane,
  "book-open": BookOpen,
  // Расширенный набор (только фронт: backend хранит icon как строку до 32 символов).
  wallet: Wallet,
  percent: Percent,
  fuel: Fuel,
  wifi: Wifi,
  zap: Zap,
  dumbbell: Dumbbell,
  tv: Tv,
  "piggy-bank": PiggyBank,
  "shopping-basket": ShoppingBasket,
  receipt: Receipt,
  package: Package,
  music: Music,
  "arrow-left-right": ArrowLeftRight,
};

/** Все допустимые ключи иконок (для пикеров в формах категорий). */
export const CATEGORY_ICON_KEYS = Object.keys(CATEGORY_ICONS);

/**
 * Палитра категорий (hex). Тот же набор, что в backend
 * (accounting/services.py: CATEGORY_COLORS) — цвета из API всегда hex.
 */
export const CATEGORY_COLORS = [
  "#f97316",
  "#3b82f6",
  "#eab308",
  "#ef4444",
  "#a855f7",
  "#6366f1",
  "#22c55e",
  "#ec4899",
  "#14b8a6",
];

/** Вид строки операции для иконки: у перевода нет категории и нейтральный цвет. */
export type IconKind = Kind | "transfer";

/** Цвет по умолчанию по типу операции (когда у категории цвет не задан). */
export const KIND_COLORS: Record<IconKind, string> = {
  income: "#22c55e",
  expense: "#ef4444",
  transfer: "#64748b",
};

/** Иконка-заглушка по виду операции. */
const FALLBACK_ICONS: Record<IconKind, LucideIcon> = {
  income: ArrowUpRight,
  expense: ArrowDownRight,
  transfer: ArrowLeftRight,
};

const HEX_COLOR = /^#[0-9a-f]{6}$/i;
// Легаси-эмодзи (до применения миграции) — не kebab-ключ и не ASCII-слово.
const LUCIDE_KEY = /^[a-z0-9-]+$/;

const SIZES = {
  sm: { box: "h-8 w-8", icon: 16 },
  md: { box: "h-10 w-10", icon: 20 },
  lg: { box: "h-12 w-12", icon: 24 },
} as const;

export interface CategoryIconProps {
  /** Ключ lucide ("shopping-cart") или легаси-эмодзи ("🛒"). */
  icon?: string | null;
  /** Hex-цвет категории. Если не задан/невалиден — цвет по типу операции. */
  color?: string | null;
  kind?: IconKind;
  size?: keyof typeof SIZES;
  className?: string;
}

/**
 * Круглый бейдж с иконкой категории: тонированный фон (цвет 12%) + иконка цветом категории.
 * Устойчив к промежуточному состоянию: если в БД ещё эмодзи (миграция не применена),
 * рендерит их как текст; неизвестный ключ → стрелка по типу операции.
 */
export function CategoryIcon({
  icon,
  color,
  kind = "expense",
  size = "md",
  className,
}: CategoryIconProps) {
  const key = (icon ?? "").trim().toLowerCase();
  const Lucide = CATEGORY_ICONS[key];
  const resolved =
    color && HEX_COLOR.test(color) ? color : KIND_COLORS[kind];
  const box = cn(
    "inline-flex shrink-0 items-center justify-center rounded-full leading-none",
    SIZES[size].box,
    className,
  );

  if (Lucide) {
    return (
      <span
        className={box}
        style={{ backgroundColor: `${resolved}1f`, color: resolved }}
        aria-hidden="true"
      >
        <Lucide size={SIZES[size].icon} strokeWidth={2} />
      </span>
    );
  }

  // Легаси-эмодзи из БД до применения миграции — показываем как есть.
  if (key && !LUCIDE_KEY.test(key)) {
    return (
      <span className={cn(box, "bg-muted text-base")} aria-hidden="true">
        {key}
      </span>
    );
  }

  // Ключа нет или он неизвестен — нейтральная стрелка по типу операции.
  const Fallback = FALLBACK_ICONS[kind];
  return (
    <span
      className={box}
      style={{ backgroundColor: `${resolved}1f`, color: resolved }}
      aria-hidden="true"
    >
      <Fallback size={SIZES[size].icon} strokeWidth={2} />
    </span>
  );
}

export default CategoryIcon;
