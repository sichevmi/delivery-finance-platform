import { Check, ChevronRight, Minus, Pencil, Plus, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { toast } from "sonner";
import * as api from "../../api/accounting";
import type { Category, Kind } from "../../api/accounting";
import { ApiError } from "../../api/client";
import {
  CATEGORY_COLORS,
  CATEGORY_ICONS,
  CATEGORY_ICON_KEYS,
  CategoryIcon,
} from "../../components/CategoryIcon";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { cn } from "@/lib/utils";
import { formatMoney, monthEndIso, monthStartIso } from "../../utils/format";

/** Первый цвет палитры — значение по умолчанию для новой категории. */
const DEFAULT_COLOR = CATEGORY_COLORS[0] ?? "#f97316";
/** Значение Select «без родителя» (пустая строка зарезервирована Radix под placeholder). */
const NO_PARENT = "none";
/** Порядок секций дерева: сначала расходы, потом доходы. */
const KINDS: Kind[] = ["expense", "income"];
const KIND_TITLES: Record<Kind, string> = { expense: "Расходы", income: "Доходы" };
const KIND_NAMES: Record<Kind, string> = { expense: "Расход", income: "Доход" };

interface IconPickerProps {
  value: string; // "" — без иконки, иначе lucide-ключ
  onChange: (icon: string) => void;
}

function IconPicker({ value, onChange }: IconPickerProps) {
  const base =
    "flex h-9 w-9 items-center justify-center rounded-md border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
  const idle =
    "border-transparent bg-muted text-muted-foreground hover:bg-accent hover:text-accent-foreground";
  const active = "border-primary bg-primary text-primary-foreground";

  return (
    <div className="grid grid-cols-7 gap-1.5 rounded-md border p-2 sm:grid-cols-10">
      <button
        type="button"
        onClick={() => onChange("")}
        aria-label="Без иконки"
        aria-pressed={value === ""}
        title="Без иконки"
        className={cn(base, value === "" ? active : idle)}
      >
        <Minus size={18} />
      </button>
      {CATEGORY_ICON_KEYS.map((key) => {
        const Icon = CATEGORY_ICONS[key];
        const isActive = value === key;
        return (
          <button
            key={key}
            type="button"
            onClick={() => onChange(key)}
            aria-label={`Иконка ${key}`}
            aria-pressed={isActive}
            title={key}
            className={cn(base, isActive ? active : idle)}
          >
            <Icon size={18} />
          </button>
        );
      })}
    </div>
  );
}

interface ColorPickerProps {
  value: string;
  onChange: (color: string) => void;
}

function ColorPicker({ value, onChange }: ColorPickerProps) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      {CATEGORY_COLORS.map((hex) => {
        const isActive = value === hex;
        return (
          <button
            key={hex}
            type="button"
            onClick={() => onChange(hex)}
            aria-label={`Цвет ${hex}`}
            aria-pressed={isActive}
            title={hex}
            className={cn(
              "flex h-8 w-8 items-center justify-center rounded-full transition",
              isActive
                ? "ring-2 ring-foreground ring-offset-2 ring-offset-card"
                : "opacity-80 hover:opacity-100",
            )}
            style={{ backgroundColor: hex }}
          >
            {isActive && <Check size={16} className="text-white" />}
          </button>
        );
      })}
    </div>
  );
}

interface TreeData {
  roots: Record<Kind, Category[]>;
  children: Map<number, Category[]>;
  byId: Map<number, Category>;
}

/** Строит дерево из плоского списка (сироты без видимого родителя попадают в корень). */
function buildTree(categories: Category[]): TreeData {
  const byId = new Map<number, Category>();
  const children = new Map<number, Category[]>();
  const roots: Record<Kind, Category[]> = { expense: [], income: [] };
  const sorted = [...categories].sort((a, b) => a.name.localeCompare(b.name, "ru"));
  sorted.forEach((category) => byId.set(category.id, category));
  sorted.forEach((category) => {
    const parent = category.parentId != null ? byId.get(category.parentId) : undefined;
    if (parent && parent.id !== category.id) {
      const list = children.get(parent.id);
      if (list) list.push(category);
      else children.set(parent.id, [category]);
    } else {
      roots[category.kind].push(category);
    }
  });
  return { roots, children, byId };
}

interface ParentOption {
  id: number;
  label: string;
}

/** Категория и все её потомки (для запрета циклов при выборе родителя). */
function collectDescendants(tree: TreeData, id: number): Set<number> {
  const result = new Set<number>();
  const stack: number[] = [id];
  while (stack.length > 0) {
    const current = stack.pop() as number;
    if (result.has(current)) continue;
    result.add(current);
    (tree.children.get(current) ?? []).forEach((child) => stack.push(child.id));
  }
  return result;
}

/**
 * Варианты для Select «Родительская категория»: тот же тип, не архивные,
 * не глубже 2-го уровня (новая категория будет не глубже 3-го) и без себя/потомков.
 */
function buildParentOptions(
  tree: TreeData,
  kind: Kind,
  excludeId: number | null,
): ParentOption[] {
  const excluded = excludeId != null ? collectDescendants(tree, excludeId) : new Set<number>();
  const options: ParentOption[] = [];
  const walk = (list: Category[], depth: number) => {
    list.forEach((category) => {
      if (excluded.has(category.id) || category.isArchived || depth > 2) return;
      options.push({ id: category.id, label: `${"— ".repeat(depth - 1)}${category.name}` });
      walk(tree.children.get(category.id) ?? [], depth + 1);
    });
  };
  walk(tree.roots[kind], 1);
  return options;
}

/** «1 категория», «2 категории», «5 категорий». */
function pluralCategories(count: number): string {
  const mod10 = count % 10;
  const mod100 = count % 100;
  if (mod10 === 1 && mod100 !== 11) return `${count} категория`;
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return `${count} категории`;
  return `${count} категорий`;
}

export default function CategoriesPage() {
  const [categories, setCategories] = useState<Category[]>([]);
  /** Потрачено/получено по категории за текущий месяц (categoryId → сумма). */
  const [spending, setSpending] = useState<Map<number, number>>(new Map());
  const [includeArchived, setIncludeArchived] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  /** Свёрнутые узлы: "expense"/"income" — секции-корни, "cat-<id>" — категории. */
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editing, setEditing] = useState<Category | null>(null);
  const [formName, setFormName] = useState("");
  const [formKind, setFormKind] = useState<Kind>("expense");
  const [formParent, setFormParent] = useState<string>(NO_PARENT);
  const [formIcon, setFormIcon] = useState("");
  const [formColor, setFormColor] = useState<string>(DEFAULT_COLOR);
  const [formArchived, setFormArchived] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const from = monthStartIso();
      const to = monthEndIso();
      const [data, expenseReport, incomeReport] = await Promise.all([
        api.getCategories(undefined, includeArchived),
        api.getReportByCategory("expense", from, to),
        api.getReportByCategory("income", from, to),
      ]);
      const totals = new Map<number, number>();
      [...expenseReport.items, ...incomeReport.items].forEach((item) => {
        totals.set(item.categoryId, (totals.get(item.categoryId) ?? 0) + Number(item.amount));
      });
      setCategories(data);
      setSpending(totals);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось загрузить категории");
    } finally {
      setLoading(false);
    }
  }, [includeArchived]);

  useEffect(() => {
    void load();
  }, [load]);

  const tree = useMemo(() => buildTree(categories), [categories]);

  /** Сумма по поддереву (свои операции + все потомки) — считается один раз на рендер. */
  const subtreeSums = useMemo(() => {
    const sums = new Map<number, number>();
    const compute = (id: number, seen: Set<number>): number => {
      const cached = sums.get(id);
      if (cached !== undefined) return cached;
      if (seen.has(id)) return 0;
      seen.add(id);
      let total = spending.get(id) ?? 0;
      (tree.children.get(id) ?? []).forEach((child) => {
        total += compute(child.id, seen);
      });
      sums.set(id, total);
      return total;
    };
    categories.forEach((category) => {
      compute(category.id, new Set<number>());
    });
    return sums;
  }, [categories, spending, tree]);

  /** Варианты родителя для текущей формы (с учётом типа, архива и циклов). */
  const parentOptions = useMemo(() => {
    const options = buildParentOptions(tree, formKind, editing ? editing.id : null);
    if (
      editing &&
      editing.parentId != null &&
      !options.some((option) => option.id === editing.parentId)
    ) {
      const parent = tree.byId.get(editing.parentId);
      options.unshift({
        id: editing.parentId,
        label: parent
          ? `${parent.name}${parent.isArchived ? " (в архиве)" : ""}`
          : `#${editing.parentId}`,
      });
    }
    return options;
  }, [tree, formKind, editing]);

  const toggleCollapse = (key: string) => {
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const openCreate = () => {
    setEditing(null);
    setFormName("");
    setFormKind("expense");
    setFormParent(NO_PARENT);
    setFormIcon("");
    setFormColor(DEFAULT_COLOR);
    setFormArchived(false);
    setFormError(null);
    setDialogOpen(true);
  };

  const openEdit = (category: Category) => {
    setEditing(category);
    setFormName(category.name);
    setFormKind(category.kind);
    setFormParent(category.parentId != null ? String(category.parentId) : NO_PARENT);
    setFormIcon(category.icon ?? "");
    setFormColor(category.color ?? DEFAULT_COLOR);
    setFormArchived(category.isArchived);
    setFormError(null);
    setDialogOpen(true);
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const trimmed = formName.trim();
    if (!trimmed) return;
    setSaving(true);
    setFormError(null);
    try {
      const parentId = formParent === NO_PARENT ? null : Number(formParent);
      if (editing) {
        await api.updateCategory(editing.id, {
          name: trimmed,
          parentId,
          // "" (а не null) — чтобы можно было снять ранее выбранную иконку:
          // backend при PATCH игнорирует null-поля.
          icon: formIcon,
          color: formColor,
          isArchived: formArchived,
        });
        toast.success("Категория обновлена");
      } else {
        await api.createCategory({
          name: trimmed,
          kind: formKind,
          parentId,
          icon: formIcon || null,
          color: formColor,
        });
        toast.success("Категория добавлена");
      }
      setDialogOpen(false);
      await load();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Не удалось сохранить категорию");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (category: Category) => {
    if (!window.confirm(`Удалить категорию «${category.name}»?`)) return;
    setBusyId(category.id);
    setError(null);
    try {
      await api.deleteCategory(category.id);
      toast.success("Категория удалена");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось удалить категорию");
    } finally {
      setBusyId(null);
    }
  };

  /** Рекурсивный рендер узлов дерева (дети — с отступом и вертикальной «рельсой»). */
  const renderNodes = (list: Category[]): ReactNode =>
    list.map((category) => {
      const kids = tree.children.get(category.id) ?? [];
      const key = `cat-${category.id}`;
      const isCollapsed = collapsed.has(key);
      const amount = subtreeSums.get(category.id) ?? 0;
      const amountLabel =
        category.kind === "expense"
          ? `Потрачено ${formatMoney(amount)} ₽`
          : `Получено ${formatMoney(amount)} ₽`;

      return (
        <div key={category.id}>
          <div
            className={cn(
              "flex items-center gap-2 rounded-lg px-2 py-2 transition-colors hover:bg-muted/60",
              category.isArchived && "opacity-60",
            )}
          >
            {kids.length > 0 ? (
              <button
                type="button"
                onClick={() => toggleCollapse(key)}
                aria-expanded={!isCollapsed}
                aria-label={
                  isCollapsed ? `Развернуть «${category.name}»` : `Свернуть «${category.name}»`
                }
                className="flex h-6 w-6 shrink-0 items-center justify-center rounded text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
              >
                <ChevronRight
                  size={16}
                  className={cn("transition-transform", !isCollapsed && "rotate-90")}
                />
              </button>
            ) : (
              <span className="h-6 w-6 shrink-0" aria-hidden="true" />
            )}

            <CategoryIcon
              icon={category.icon}
              color={category.color}
              kind={category.kind}
              size="sm"
            />

            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <span className="truncate font-medium">{category.name}</span>
                {category.isArchived && (
                  <Badge
                    variant="outline"
                    className="border-transparent bg-muted font-normal text-muted-foreground"
                  >
                    В архиве
                  </Badge>
                )}
              </div>
              <div className="text-xs text-muted-foreground">
                {KIND_NAMES[category.kind]}
                {amount > 0 && ` · ${amountLabel}`}
              </div>
            </div>

            <div className="flex shrink-0 items-center gap-1">
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="text-muted-foreground"
                title="Редактировать категорию"
                aria-label={`Редактировать «${category.name}»`}
                disabled={busyId === category.id}
                onClick={() => openEdit(category)}
              >
                <Pencil />
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="text-muted-foreground hover:text-destructive"
                title="Удалить категорию"
                aria-label={`Удалить «${category.name}»`}
                disabled={busyId === category.id}
                onClick={() => void handleDelete(category)}
              >
                <Trash2 />
              </Button>
            </div>
          </div>

          {kids.length > 0 && !isCollapsed && (
            <div className="ml-5 border-l pl-3">{renderNodes(kids)}</div>
          )}
        </div>
      );
    });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className="m-0 text-2xl font-semibold tracking-tight">Категории</h1>
          <p className="m-0 text-sm text-muted-foreground">
            Дерево категорий доходов и расходов · суммы за текущий месяц
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2">
            <Switch
              id="cats-archived"
              checked={includeArchived}
              onCheckedChange={setIncludeArchived}
            />
            <Label htmlFor="cats-archived" className="font-normal text-muted-foreground">
              Показать архивные
            </Label>
          </div>
          <Button type="button" onClick={openCreate}>
            <Plus />
            Новая категория
          </Button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        >
          {error}
        </div>
      )}

      {loading ? (
        <Card>
          <CardContent className="space-y-2 p-5">
            {Array.from({ length: 6 }, (_, index) => (
              <Skeleton key={index} className="h-10 w-full" />
            ))}
          </CardContent>
        </Card>
      ) : categories.length === 0 ? (
        <Card>
          <CardContent className="p-5">
            <div className="flex h-[200px] items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground">
              Категорий нет — добавьте первую кнопкой «Новая категория».
            </div>
          </CardContent>
        </Card>
      ) : (
        KINDS.map((kind) => {
          const roots = tree.roots[kind];
          const isCollapsed = collapsed.has(kind);
          const sectionAmount = roots.reduce(
            (sum, category) => sum + (subtreeSums.get(category.id) ?? 0),
            0,
          );
          const sectionCount = categories.filter((category) => category.kind === kind).length;
          return (
            <Card key={kind}>
              <CardContent className="p-2">
                <button
                  type="button"
                  onClick={() => toggleCollapse(kind)}
                  aria-expanded={!isCollapsed}
                  aria-label={isCollapsed ? `Развернуть «${KIND_TITLES[kind]}»` : `Свернуть «${KIND_TITLES[kind]}»`}
                  className="flex w-full items-center gap-2 rounded-lg px-2 py-2 text-left transition-colors hover:bg-muted/60"
                >
                  <ChevronRight
                    size={18}
                    className={cn(
                      "shrink-0 text-muted-foreground transition-transform",
                      !isCollapsed && "rotate-90",
                    )}
                  />
                  <CategoryIcon
                    icon={kind === "expense" ? "circle-minus" : "circle-plus"}
                    kind={kind}
                    size="md"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="font-semibold">{KIND_TITLES[kind]}</div>
                    <div className="text-xs text-muted-foreground">
                      {pluralCategories(sectionCount)}
                      {sectionAmount > 0 &&
                        ` · ${kind === "expense" ? "Потрачено" : "Получено"} ${formatMoney(sectionAmount)} ₽`}
                    </div>
                  </div>
                </button>

                {!isCollapsed &&
                  (roots.length === 0 ? (
                    <div className="mx-2 mb-2 mt-1 flex h-[72px] items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground">
                      {kind === "expense"
                        ? "Категорий расходов нет"
                        : "Категорий доходов нет"}
                    </div>
                  ) : (
                    <div className="mt-1">{renderNodes(roots)}</div>
                  ))}
              </CardContent>
            </Card>
          );
        })
      )}

      <Dialog
        open={dialogOpen}
        onOpenChange={(open) => {
          setDialogOpen(open);
          if (!open) setFormError(null);
        }}
      >
        <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>
              {editing ? "Редактировать категорию" : "Новая категория"}
            </DialogTitle>
            <DialogDescription>
              {editing
                ? "Название, родитель, иконка, цвет и архив"
                : "Название, тип, родитель, иконка и цвет"}
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="cat-name">Название</Label>
              <Input
                id="cat-name"
                required
                maxLength={120}
                placeholder="Например, Кафе"
                value={formName}
                onChange={(e) => setFormName(e.target.value)}
              />
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label>Тип</Label>
                <div className="grid grid-cols-2 gap-2">
                  {KINDS.map((option) => (
                    <button
                      key={option}
                      type="button"
                      disabled={editing != null}
                      aria-pressed={formKind === option}
                      onClick={() => {
                        setFormKind(option);
                        setFormParent(NO_PARENT);
                      }}
                      className={cn(
                        "h-9 rounded-md border text-sm font-medium transition-colors",
                        formKind === option
                          ? "border-primary bg-primary text-primary-foreground"
                          : "border-input bg-background text-muted-foreground hover:bg-accent hover:text-accent-foreground",
                        editing != null && "cursor-not-allowed opacity-60",
                      )}
                    >
                      {KIND_NAMES[option]}
                    </button>
                  ))}
                </div>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="cat-parent">Родительская категория</Label>
                <Select value={formParent} onValueChange={setFormParent}>
                  <SelectTrigger id="cat-parent" aria-label="Родительская категория">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value={NO_PARENT}>Без родителя</SelectItem>
                    {parentOptions.map((option) => (
                      <SelectItem key={option.id} value={String(option.id)}>
                        {option.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            </div>

            <div className="space-y-1.5">
              <Label>Иконка</Label>
              <IconPicker value={formIcon} onChange={setFormIcon} />
            </div>

            <div className="space-y-1.5">
              <Label>Цвет</Label>
              <ColorPicker value={formColor} onChange={setFormColor} />
            </div>

            {editing && (
              <div className="flex items-center gap-2">
                <Switch
                  id="cat-archived"
                  checked={formArchived}
                  onCheckedChange={setFormArchived}
                />
                <Label htmlFor="cat-archived" className="font-normal text-muted-foreground">
                  В архиве
                </Label>
              </div>
            )}

            {formError && (
              <div
                role="alert"
                className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
              >
                {formError}
              </div>
            )}

            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <CategoryIcon icon={formIcon} color={formColor} kind={formKind} size="sm" />
              {formName.trim() || "Предпросмотр"}
            </div>

            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setDialogOpen(false)}>
                Отмена
              </Button>
              <Button type="submit" disabled={saving}>
                {saving ? "Сохраняем…" : editing ? "Сохранить" : "Добавить"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
