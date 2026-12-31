import { Check, ChevronDown, ChevronRight } from "lucide-react";
import * as React from "react";
import type { Category, Kind } from "../api/accounting";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";
import { buildCategoryTree, type CategoryTree } from "../utils/categoryTree";
import { CategoryIcon } from "./CategoryIcon";

export interface CategoryTreeSelectProps {
  /** Плоский список категорий (дерево строится по parentId). */
  categories: Category[];
  /** Выбранная категория; null — ничего не выбрано. */
  value: number | null;
  onChange: (categoryId: number | null) => void;
  /** Показывать только категории этого вида; если не задан — оба вида с заголовками. */
  kind?: Kind;
  /** Показывать архивные категории (по умолчанию скрыты). */
  includeArchived?: boolean;
  placeholder?: string;
  id?: string;
  disabled?: boolean;
  className?: string;
  /** Добавить пункт сброса выбора («Все категории»). */
  allowClear?: boolean;
  clearLabel?: string;
  ariaLabel?: string;
}

const KIND_TITLE: Record<Kind, string> = { expense: "Расходы", income: "Доходы" };

interface TreeViewProps {
  nodes: Category[];
  depth: number;
  tree: CategoryTree;
  selectedId: number | null;
  collapsed: Set<number>;
  onToggle: (categoryId: number) => void;
  onSelect: (category: Category) => void;
}

/** Рекурсивный список дерева: шеврон сворачивает ветку, клик по строке — выбор. */
function TreeView({
  nodes,
  depth,
  tree,
  selectedId,
  collapsed,
  onToggle,
  onSelect,
}: TreeViewProps) {
  return (
    <>
      {nodes.map((category) => {
        const children = tree.children.get(category.id) ?? [];
        const hasChildren = children.length > 0;
        const isCollapsed = collapsed.has(category.id);
        const isSelected = selectedId === category.id;
        return (
          <React.Fragment key={category.id}>
            <div
              className={cn(
                "flex w-full items-center gap-0.5 rounded-sm pr-1 text-sm",
                isSelected ? "bg-accent text-accent-foreground" : "hover:bg-accent/60",
              )}
              style={{ paddingLeft: `${depth * 14 + 2}px` }}
            >
              {hasChildren ? (
                <button
                  type="button"
                  onClick={() => onToggle(category.id)}
                  aria-label={isCollapsed ? "Развернуть" : "Свернуть"}
                  aria-expanded={!isCollapsed}
                  className="flex h-6 w-6 shrink-0 items-center justify-center rounded-sm text-muted-foreground hover:bg-muted"
                >
                  <ChevronRight
                    size={14}
                    className={cn("transition-transform", !isCollapsed && "rotate-90")}
                  />
                </button>
              ) : (
                <span className="h-6 w-6 shrink-0" aria-hidden="true" />
              )}
              <button
                type="button"
                role="option"
                aria-selected={isSelected}
                onClick={() => onSelect(category)}
                className="flex min-w-0 flex-1 items-center gap-2 py-1.5 text-left"
              >
                <CategoryIcon
                  icon={category.icon}
                  color={category.color}
                  kind={category.kind}
                  size="sm"
                  className="h-6 w-6"
                />
                <span className="truncate">{category.name}</span>
                {isSelected && <Check size={14} className="ml-auto shrink-0" />}
              </button>
            </div>
            {hasChildren && !isCollapsed && (
              <TreeView
                nodes={children}
                depth={depth + 1}
                tree={tree}
                selectedId={selectedId}
                collapsed={collapsed}
                onToggle={onToggle}
                onSelect={onSelect}
              />
            )}
          </React.Fragment>
        );
      })}
    </>
  );
}

/**
 * Выбор категории деревом (родитель → дети) в Popover.
 * Radix Select не умеет вложенные пункты, поэтому список рекурсивный на кнопках.
 */
export function CategoryTreeSelect({
  categories,
  value,
  onChange,
  kind,
  includeArchived = false,
  placeholder = "Выберите категорию",
  id,
  disabled = false,
  className,
  allowClear = false,
  clearLabel = "Все категории",
  ariaLabel,
}: CategoryTreeSelectProps) {
  const [open, setOpen] = React.useState(false);
  const [collapsed, setCollapsed] = React.useState<Set<number>>((): Set<number> => new Set());

  const visible = React.useMemo(
    () =>
      categories.filter(
        (category) =>
          (kind == null || category.kind === kind) && (includeArchived || !category.isArchived),
      ),
    [categories, kind, includeArchived],
  );
  const tree = React.useMemo(() => buildCategoryTree(visible), [visible]);
  const selected = value != null ? tree.byId.get(value) : undefined;

  const handleToggle = React.useCallback((categoryId: number) => {
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(categoryId)) next.delete(categoryId);
      else next.add(categoryId);
      return next;
    });
  }, []);

  const handleSelect = React.useCallback(
    (category: Category) => {
      onChange(category.id);
      setOpen(false);
    },
    [onChange],
  );

  const kinds: Kind[] = kind != null ? [kind] : ["expense", "income"];
  const isEmpty = kinds.every((item) => tree.roots[item].length === 0);

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button
          type="button"
          id={id}
          disabled={disabled}
          aria-label={ariaLabel}
          aria-haspopup="listbox"
          aria-expanded={open}
          className={cn(
            "flex h-9 w-full items-center justify-between gap-2 whitespace-nowrap rounded-md border border-input bg-card px-3 py-2 text-sm shadow-sm ring-offset-background focus:outline-none focus:ring-2 focus:ring-ring disabled:cursor-not-allowed disabled:opacity-50",
            className,
          )}
        >
          {selected ? (
            <span className="flex min-w-0 items-center gap-2">
              <CategoryIcon
                icon={selected.icon}
                color={selected.color}
                kind={selected.kind}
                size="sm"
                className="h-6 w-6"
              />
              <span className="truncate">{selected.name}</span>
            </span>
          ) : (
            <span className="truncate text-muted-foreground">{placeholder}</span>
          )}
          <ChevronDown className="h-4 w-4 shrink-0 opacity-50" />
        </button>
      </PopoverTrigger>
      <PopoverContent
        align="start"
        sideOffset={4}
        role="listbox"
        aria-label={ariaLabel}
        className="max-h-80 w-[var(--radix-popover-trigger-width)] min-w-[12rem] overflow-y-auto p-1"
      >
        {allowClear && (
          <>
            <button
              type="button"
              role="option"
              aria-selected={value == null}
              onClick={() => {
                onChange(null);
                setOpen(false);
              }}
              className="flex w-full items-center gap-2 rounded-sm px-2 py-1.5 text-left text-sm hover:bg-accent/60"
            >
              <span className="truncate">{clearLabel}</span>
              {value == null && <Check size={14} className="ml-auto shrink-0" />}
            </button>
            <div className="my-1 h-px bg-muted" aria-hidden="true" />
          </>
        )}
        {isEmpty && <div className="px-2 py-1.5 text-sm text-muted-foreground">Нет категорий</div>}
        {kinds.map((item) => {
          const nodes = tree.roots[item];
          if (nodes.length === 0) return null;
          return (
            <div key={item} role="group" aria-label={KIND_TITLE[item]}>
              {kind == null && (
                <div className="px-2 py-1 text-xs font-medium text-muted-foreground">
                  {KIND_TITLE[item]}
                </div>
              )}
              <TreeView
                nodes={nodes}
                depth={0}
                tree={tree}
                selectedId={value}
                collapsed={collapsed}
                onToggle={handleToggle}
                onSelect={handleSelect}
              />
            </div>
          );
        })}
      </PopoverContent>
    </Popover>
  );
}

export default CategoryTreeSelect;
