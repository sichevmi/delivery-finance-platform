import { Archive, ArchiveRestore, Check, Minus, Plus, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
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
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";

/** Первый цвет палитры — значение по умолчанию для новой категории. */
const DEFAULT_COLOR = CATEGORY_COLORS[0] ?? "#f97316";

interface IconPickerProps {
  value: string; // "" — без иконки, иначе lucide-ключ
  onChange: (icon: string) => void;
}

function IconPicker({ value, onChange }: IconPickerProps) {
  const base =
    "flex h-9 w-9 items-center justify-center rounded-md border transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";
  const idle = "border-transparent bg-muted text-muted-foreground hover:bg-accent hover:text-accent-foreground";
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

function KindBadge({ kind }: { kind: Kind }) {
  const isIncome = kind === "income";
  return (
    <Badge variant="outline" className="gap-1.5 border-transparent bg-muted font-normal">
      <span
        className={cn("h-1.5 w-1.5 rounded-full", isIncome ? "bg-income" : "bg-expense")}
        aria-hidden="true"
      />
      {isIncome ? "Доход" : "Расход"}
    </Badge>
  );
}

export default function CategoriesPage() {
  const [categories, setCategories] = useState<Category[]>([]);
  const [kindFilter, setKindFilter] = useState<Kind | "all">("all");
  const [includeArchived, setIncludeArchived] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  const [name, setName] = useState("");
  const [kind, setKind] = useState<Kind>("expense");
  const [icon, setIcon] = useState("");
  const [color, setColor] = useState<string>(DEFAULT_COLOR);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getCategories(
        kindFilter === "all" ? undefined : kindFilter,
        includeArchived,
      );
      setCategories(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось загрузить категории");
    } finally {
      setLoading(false);
    }
  }, [kindFilter, includeArchived]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) return;
    setSaving(true);
    setError(null);
    try {
      await api.createCategory({
        name: trimmed,
        kind,
        icon: icon || null,
        color,
      });
      setName("");
      setIcon("");
      toast.success("Категория добавлена");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось создать категорию");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleArchive = async (category: Category) => {
    setBusyId(category.id);
    setError(null);
    try {
      await api.updateCategory(category.id, { isArchived: !category.isArchived });
      toast.success(category.isArchived ? "Категория возвращена" : "Категория в архиве");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось обновить категорию");
    } finally {
      setBusyId(null);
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

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className="m-0 text-2xl font-semibold tracking-tight">Категории</h1>
          <p className="m-0 text-sm text-muted-foreground">
            Справочник категорий доходов и расходов
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <Select
            value={kindFilter}
            onValueChange={(value) => setKindFilter(value as Kind | "all")}
          >
            <SelectTrigger className="w-[170px]" aria-label="Фильтр по типу">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">Все типы</SelectItem>
              <SelectItem value="income">Доходы</SelectItem>
              <SelectItem value="expense">Расходы</SelectItem>
            </SelectContent>
          </Select>
          <div className="flex items-center gap-2">
            <Switch
              id="show-archived"
              checked={includeArchived}
              onCheckedChange={setIncludeArchived}
            />
            <Label htmlFor="show-archived" className="font-normal text-muted-foreground">
              Показать архивные
            </Label>
          </div>
        </div>
      </div>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Новая категория</CardTitle>
          <CardDescription>
            Название, тип, иконка и цвет — категория сразу видна в списке операций
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreate} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-[1fr_200px]">
              <div className="space-y-1.5">
                <Label htmlFor="cat-name">Название</Label>
                <Input
                  id="cat-name"
                  required
                  maxLength={120}
                  placeholder="Например, Кафе"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label>Тип</Label>
                <Select value={kind} onValueChange={(value) => setKind(value as Kind)}>
                  <SelectTrigger aria-label="Тип категории">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="expense">Расход</SelectItem>
                    <SelectItem value="income">Доход</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>

            <div className="space-y-1.5">
              <Label>Иконка</Label>
              <IconPicker value={icon} onChange={setIcon} />
            </div>

            <div className="space-y-1.5">
              <Label>Цвет</Label>
              <ColorPicker value={color} onChange={setColor} />
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <Button type="submit" disabled={saving}>
                <Plus />
                {saving ? "Сохраняем…" : "Добавить категорию"}
              </Button>
              <span className="flex items-center gap-2 text-sm text-muted-foreground">
                <CategoryIcon icon={icon} color={color} kind={kind} size="sm" />
                {name.trim() || "Предпросмотр"}
              </span>
            </div>
          </form>
        </CardContent>
      </Card>

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm text-destructive"
        >
          {error}
        </div>
      )}

      <Card>
        <CardContent className="p-0">
          {loading ? (
            <div className="space-y-2 p-5">
              {Array.from({ length: 5 }, (_, index) => (
                <Skeleton key={index} className="h-10 w-full" />
              ))}
            </div>
          ) : categories.length === 0 ? (
            <div className="m-5 flex h-[200px] items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground">
              Категорий нет.
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>Категория</TableHead>
                  <TableHead>Тип</TableHead>
                  <TableHead>Статус</TableHead>
                  <TableHead className="w-24 text-right">Действия</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {categories.map((category) => (
                  <TableRow
                    key={category.id}
                    className={cn(category.isArchived && "opacity-60")}
                  >
                    <TableCell className="whitespace-nowrap">
                      <div className="flex items-center gap-3">
                        <CategoryIcon
                          icon={category.icon}
                          color={category.color}
                          kind={category.kind}
                          size="sm"
                        />
                        <span className="font-medium">{category.name}</span>
                      </div>
                    </TableCell>
                    <TableCell>
                      <KindBadge kind={category.kind} />
                    </TableCell>
                    <TableCell className="text-muted-foreground">
                      {category.isArchived ? "В архиве" : "Активна"}
                    </TableCell>
                    <TableCell className="text-right">
                      <div className="flex items-center justify-end gap-1">
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="text-muted-foreground"
                          title={category.isArchived ? "Вернуть из архива" : "В архив"}
                          aria-label={category.isArchived ? "Вернуть из архива" : "В архив"}
                          disabled={busyId === category.id}
                          onClick={() => void handleToggleArchive(category)}
                        >
                          {category.isArchived ? <ArchiveRestore /> : <Archive />}
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="text-muted-foreground hover:text-destructive"
                          title="Удалить категорию"
                          aria-label="Удалить категорию"
                          disabled={busyId === category.id}
                          onClick={() => void handleDelete(category)}
                        >
                          <Trash2 />
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
