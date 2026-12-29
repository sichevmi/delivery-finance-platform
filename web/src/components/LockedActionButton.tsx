import { toast } from "sonner";
import { Button, type ButtonProps } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export interface LockedActionButtonProps extends Omit<ButtonProps, "onClick" | "title"> {
  /** Причина блокировки: показывается в title и тостом по клику. null — кнопка активна. */
  lockedHint: string | null;
  /** Подсказка (title) активной кнопки. */
  actionTitle: string;
  /** Действие, выполняемое на активной кнопке. */
  onAction: () => void;
}

/**
 * Кнопка действия с объяснимой блокировкой.
 *
 * В отличие от `disabled` (на нём нативный title не показывается, и клик «проглатывается»),
 * заблокированная кнопка остаётся кликабельной: по клику всплывает тост с причиной,
 * а `title` работает как обычный тултип. Само действие при этом не выполняется.
 */
export function LockedActionButton({
  lockedHint,
  actionTitle,
  onAction,
  className,
  ...props
}: LockedActionButtonProps) {
  const locked = lockedHint !== null;

  return (
    <Button
      {...props}
      type="button"
      className={cn(
        className,
        locked && "cursor-not-allowed opacity-50 hover:bg-transparent hover:text-muted-foreground",
      )}
      title={lockedHint ?? actionTitle}
      aria-disabled={locked || undefined}
      onClick={(event) => {
        if (lockedHint !== null) {
          event.preventDefault();
          event.stopPropagation();
          toast.info(lockedHint);
          return;
        }
        onAction();
      }}
    />
  );
}
