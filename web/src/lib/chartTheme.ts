import type { CSSProperties } from "react";

/**
 * Цвета recharts под текущую тему оформления.
 * В SVG-атрибутах (fill/stroke) var() поддерживается не всеми браузерами,
 * поэтому здесь hex-зеркала CSS-токенов из index.css:
 *   gridStroke/axisTick  → --sh-chart-grid / --sh-chart-axis
 *   income/expense       → --sh-income / --sh-expense
 *   tooltip              → --sh-popover / --sh-border / --sh-foreground
 * Меняются вместе с токенами — при правке палитры синхронизируйте оба файла.
 */
export interface ChartTheme {
  /** Цвет линии/столбцов доходов. */
  incomeColor: string;
  /** Цвет линии/столбцов расходов. */
  expenseColor: string;
  /** Цвет сегмента «Прочее» в круговой диаграмме. */
  restColor: string;
  /** Штрих сетки (CartesianGrid). */
  gridStroke: string;
  /** Подписи осей (XAxis/YAxis tick). */
  axisTick: { fontSize: number; fill: string };
  /** Стиль всплывающей подсказки (recharts Tooltip contentStyle). */
  tooltipStyle: CSSProperties;
  /** Подсветка столбца под курсором. */
  cursorFill: string;
}

const LIGHT: ChartTheme = {
  incomeColor: "#22c55e",
  expenseColor: "#ef4444",
  restColor: "#94a3b8",
  gridStroke: "#e4e4e7",
  axisTick: { fontSize: 11, fill: "#71717a" },
  tooltipStyle: {
    borderRadius: 12,
    border: "1px solid hsl(240 6% 90%)",
    backgroundColor: "#ffffff",
    color: "#18181b",
    fontSize: 12,
    boxShadow: "0 4px 12px rgb(0 0 0 / 0.06)",
  },
  cursorFill: "rgb(0 0 0 / 0.04)",
};

const DARK: ChartTheme = {
  incomeColor: "#4ade80",
  expenseColor: "#f87171",
  restColor: "#64748b",
  gridStroke: "#2b2b2f",
  axisTick: { fontSize: 11, fill: "#a1a1aa" },
  tooltipStyle: {
    borderRadius: 12,
    border: "1px solid hsl(240 6% 18%)",
    backgroundColor: "#131316",
    color: "#fafafa",
    fontSize: 12,
    boxShadow: "0 8px 24px rgb(0 0 0 / 0.45)",
  },
  cursorFill: "rgb(255 255 255 / 0.06)",
};

/** Набор цветов графиков для светлой/тёмной темы. */
export function chartTheme(dark: boolean): ChartTheme {
  return dark ? DARK : LIGHT;
}
