import { Monitor, Moon, Sun } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import { useTheme, type Theme } from "@/store/theme";

const OPTIONS: { value: Theme; label: string; Icon: LucideIcon }[] = [
  { value: "light", label: "Светлая", Icon: Sun },
  { value: "system", label: "Как в системе", Icon: Monitor },
  { value: "dark", label: "Тёмная", Icon: Moon },
];

const ORDER: Theme[] = ["light", "dark", "system"];

export interface ThemeToggleProps {
  className?: string;
  /**
   * Компактный вид: одна кнопка, переключающая тему по кругу
   * light → dark → system. Нужен для узкой мобильной шапки.
   */
  compact?: boolean;
}

/**
 * Переключатель темы оформления.
 * Полный вид — сегмент-контрол из трёх иконок (сайдбар), компактный — одна
 * кнопка-цикл (мобильная шапка). Radix-dropdown не тянем: состояний всего три.
 */
export default function ThemeToggle({ className, compact = false }: ThemeToggleProps) {
  const { theme, setTheme } = useTheme();

  if (compact) {
    const current = OPTIONS.find((option) => option.value === theme) ?? OPTIONS[0];
    const next = ORDER[(ORDER.indexOf(theme) + 1) % ORDER.length];
    const nextLabel = OPTIONS.find((option) => option.value === next)?.label ?? "";
    const Icon = current.Icon;
    return (
      <button
        type="button"
        onClick={() => setTheme(next)}
        aria-label={`Тема: ${current.label}. Переключить на «${nextLabel}»`}
        title={`Тема: ${current.label}`}
        className={cn(
          "inline-flex h-9 w-9 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-accent hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background",
          className,
        )}
      >
        <Icon size={18} aria-hidden="true" />
      </button>
    );
  }

  return (
    <div
      role="group"
      aria-label="Тема оформления"
      className={cn(
        "inline-flex items-center gap-1 rounded-md border bg-background p-1",
        className,
      )}
    >
      {OPTIONS.map(({ value, label, Icon }) => {
        const active = theme === value;
        return (
          <button
            key={value}
            type="button"
            onClick={() => setTheme(value)}
            aria-pressed={active}
            aria-label={label}
            title={label}
            className={cn(
              "inline-flex h-8 flex-1 items-center justify-center rounded-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background",
              active
                ? "bg-primary text-primary-foreground shadow-sm"
                : "text-muted-foreground hover:bg-accent hover:text-foreground",
            )}
          >
            <Icon size={16} aria-hidden="true" />
          </button>
        );
      })}
    </div>
  );
}
