import { Coins, Pencil, RefreshCcw, Trash2 } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import * as api from "../api/accounting";
import type {
  Account,
  BonusAccountUpdatePayload,
  BonusDetail,
  BonusProgram,
  BonusTransaction,
  Category,
  Transaction,
} from "../api/accounting";
import { ApiError } from "../api/client";
import { CategoryTreeSelect } from "./CategoryTreeSelect";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { formatDayMonth, formatMoney, nowLocalInput } from "../utils/format";
import { buildCategoryTree, collectCategoryDescendants } from "../utils/categoryTree";

/** Подписи бонусных программ. */
const PROGRAM_LABEL: Record<BonusProgram, string> = {
  yandex_pay: "Яндекс Пэй",
  tinkoff: "Тинькофф",
};

/** Подписи источников записей истории баллов. */
const BONUS_SOURCE_LABEL: Record<string, string> = {
  manual: "Покупка",
  import: "Импорт",
  bank_api: "Банк",
  discount: "Оплата баллами",
  reverse_cashback: "Вывод кэшбэка",
};

/** Заголовок записи истории: тип + ставка кэшбэка (если есть). */
function historyTitle(item: BonusTransaction): string {
  const label =
    item.type === "accrual"
      ? "Начисление"
      : item.type === "adjustment"
        ? "Корректировка"
        : "Списание";
  return item.rate ? `${label} · ${Number(item.rate)}%` : label;
}

/** Знак записи истории: accrual «+», redemption «−», adjustment — по знаку points. */
function historySign(item: BonusTransaction): "+" | "−" {
  if (item.type === "accrual") return "+";
  if (item.type === "redemption") return "−";
  return item.points >= 0 ? "+" : "−";
}

/** Реверсивный кэшбэк доступен только для покупок не старше 30 дней. */
const REVERSE_MAX_AGE_DAYS = 30;

/** Сколько дней прошло с даты операции (UTC-день). */
function daysSince(iso: string): number {
  const date = new Date(`${iso.slice(0, 10)}T00:00:00Z`);
  const now = new Date();
  const todayUtc = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
  return Math.floor((todayUtc - date.getTime()) / 86_400_000);
}

export interface BonusPanelProps {
  account: Account;
  /** Расходные активные категории — для категорий кэшбэка и оплаты баллами. */
  categories: Category[];
  /** Операции счёта — для выбора покупки под реверсивный кэшбэк. */
  transactions: Transaction[];
  /** Колбэк после изменений — перезагрузить счёт и операции на странице. */
  onChanged: () => void | Promise<void>;
}

/**
 * Блок «Кэшбэк»: программа счёта (Яндекс Пэй / Тинькофф), баланс баллов,
 * лимиты месяца, корректировка баланса (начальный баланс/правка),
 * категории со ставками, оплата баллами (скидка), реверсивный кэшбэк
 * (вывод кэшбэка деньгами) и история баллов.
 * Отдельной карточкой — пользовательские MCC-правила.
 */
export function BonusPanel({ account, categories, transactions, onChanged }: BonusPanelProps) {
  const connected = account.bonusProgram !== null;
  const [detail, setDetail] = useState<BonusDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Подключение программы
  const [newProgram, setNewProgram] = useState<BonusProgram>("yandex_pay");
  const [newPointValue, setNewPointValue] = useState("1");
  const [newLimit, setNewLimit] = useState("10000");

  // Правка параметров программы
  const [editing, setEditing] = useState(false);
  const [editProgram, setEditProgram] = useState<BonusProgram>("yandex_pay");
  const [editPointValue, setEditPointValue] = useState("1");
  const [editLimit, setEditLimit] = useState("10000");
  const [editLevel, setEditLevel] = useState("");

  // Категории кэшбэка месяца
  const [catDraft, setCatDraft] = useState<{ categoryId: number; rate: string }[]>([]);
  const [newCatId, setNewCatId] = useState("");
  const [newCatRate, setNewCatRate] = useState("");
  /** Базовая ставка «Все покупки» месяца, % (пустая строка — не задана). */
  const [baseRate, setBaseRate] = useState("");

  // Оплата баллами
  const [spendCategoryId, setSpendCategoryId] = useState("");
  const [spendMoney, setSpendMoney] = useState("0");
  const [spendPoints, setSpendPoints] = useState("");

  // Корректировка баланса (начальный баланс / ручная правка)
  const [adjustPoints, setAdjustPoints] = useState("");
  const [adjustComment, setAdjustComment] = useState("");

  // MCC-правила (пользовательские)
  const [mccMap, setMccMap] = useState<api.CategoryMcc[]>([]);
  const [excluded, setExcluded] = useState<api.BonusExcludedMcc[]>([]);
  const [newMcc, setNewMcc] = useState("");
  const [newMccCategory, setNewMccCategory] = useState("");
  const [newExcludedMcc, setNewExcludedMcc] = useState("");

  const loadDetail = useCallback(async () => {
    if (!connected) {
      setDetail(null);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const data = await api.getBonusDetail(account.id);
      setDetail(data);
      setCatDraft(
        data.categories.map((item) => ({
          categoryId: item.categoryId,
          rate: String(Number(item.rate)),
        })),
      );
      setBaseRate(data.baseRate != null ? String(Number(data.baseRate)) : "");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось загрузить данные кэшбэка");
    } finally {
      setLoading(false);
    }
  }, [account.id, connected]);

  const loadMcc = useCallback(async () => {
    try {
      const [map, ex] = await Promise.all([api.getCategoryMcc(), api.getExcludedMcc()]);
      setMccMap(map);
      setExcluded(ex);
    } catch {
      // Блок MCC-правил не критичен для страницы счёта — молча пропускаем.
    }
  }, []);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  useEffect(() => {
    void loadMcc();
  }, [loadMcc]);

  /** Выполняет действие, затем перезагружает детали и страницу счёта. */
  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    try {
      await action();
      await loadDetail();
      await onChanged();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Не удалось выполнить действие");
    } finally {
      setBusy(false);
    }
  };

  const categoryName = (id: number): string =>
    categories.find((item) => item.id === id)?.name ?? `#${id}`;

  /** Дерево категорий — для индикатора «наследуется» у ставок родителей. */
  const categoryTree = useMemo(() => buildCategoryTree(categories), [categories]);

  /**
   * Потомки без своей ставки для каждой категории из черновика: они получат
   * ставку этого родителя (наследование вниз по дереву категорий).
   */
  const inheritedByCategory = useMemo(() => {
    const own = new Set(catDraft.map((item) => item.categoryId));
    const result = new Map<number, string[]>();
    catDraft.forEach((item) => {
      const descendants = [...collectCategoryDescendants(categoryTree, item.categoryId)]
        .filter((id) => id !== item.categoryId && !own.has(id))
        .map((id) => categoryTree.byId.get(id)?.name)
        .filter((name): name is string => Boolean(name))
        .sort((a, b) => a.localeCompare(b, "ru"));
      if (descendants.length > 0) result.set(item.categoryId, descendants);
    });
    return result;
  }, [catDraft, categoryTree]);

  const connect = async () => {
    setBusy(true);
    try {
      await api.createBonusAccount({
        accountId: account.id,
        program: newProgram,
        pointValue: newPointValue.trim().replace(",", ".") || "1",
        monthlyLimit: Number(newLimit) || 0,
      });
      toast.success(`Программа «${PROGRAM_LABEL[newProgram]}» подключена`);
      await onChanged();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Не удалось подключить программу");
    } finally {
      setBusy(false);
    }
  };

  const startEdit = () => {
    if (!detail) return;
    setEditProgram(detail.program);
    setEditPointValue(String(Number(detail.pointValue)));
    setEditLimit(String(detail.monthlyLimit));
    setEditLevel(detail.level ?? "");
    setEditing(true);
  };

  const saveParams = async () => {
    const payload: BonusAccountUpdatePayload = {
      program: editProgram,
      pointValue: editPointValue.trim().replace(",", ".") || "1",
      monthlyLimit: Number(editLimit) || 0,
      level: editLevel.trim() === "" ? null : editLevel.trim(),
    };
    await run(async () => {
      await api.updateBonusAccount(account.id, payload);
      toast.success("Параметры программы обновлены");
      setEditing(false);
    });
  };

  const disconnect = async () => {
    setBusy(true);
    try {
      await api.deleteBonusAccount(account.id);
      toast.success("Программа кэшбэка отключена");
      setDetail(null);
      await onChanged();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.message : "Не удалось отключить программу кэшбэка",
      );
    } finally {
      setBusy(false);
    }
  };

  // --- категории кэшбэка месяца ---
  const addCategory = () => {
    const id = Number(newCatId);
    if (!id) {
      toast.info("Выберите категорию");
      return;
    }
    const rate = newCatRate.trim().replace(",", ".");
    if (!rate || Number(rate) <= 0) {
      toast.info("Укажите ставку в % (больше 0)");
      return;
    }
    if (catDraft.some((item) => item.categoryId === id)) {
      toast.info("Категория уже в списке");
      return;
    }
    setCatDraft((prev) => [...prev, { categoryId: id, rate }]);
    setNewCatId("");
    setNewCatRate("");
  };

  const removeCategory = (categoryId: number) => {
    setCatDraft((prev) => prev.filter((item) => item.categoryId !== categoryId));
  };

  const saveCategories = async () => {
    if (!detail) return;
    const base = baseRate.trim().replace(",", ".");
    const baseInvalid =
      base !== "" &&
      (!Number.isFinite(Number(base)) || Number(base) <= 0 || Number(base) > 100);
    if (baseInvalid) {
      toast.info("Ставка «Все покупки» — число больше 0 и не больше 100");
      return;
    }
    await run(async () => {
      await api.setBonusCategories(account.id, {
        month: detail.month,
        year: detail.year,
        categories: catDraft,
        baseRate: base === "" ? null : base,
      });
      toast.success("Категории кэшбэка сохранены");
    });
  };

  // --- оплата баллами (скидка) ---
  const submitSpend = async () => {
    const points = Number(spendPoints);
    if (!spendCategoryId) {
      toast.info("Выберите категорию покупки");
      return;
    }
    if (!Number.isFinite(points) || points <= 0) {
      toast.info("Укажите количество баллов");
      return;
    }
    await run(async () => {
      const result = await api.spendBonus(account.id, {
        accountId: account.id,
        categoryId: Number(spendCategoryId),
        money: spendMoney.trim().replace(",", ".") || "0",
        points,
        occurredAt: nowLocalInput(),
      });
      toast.success(`Списано ${points} баллов — скидка ${formatMoney(result.rub)} ₽`);
      setSpendPoints("");
      setSpendMoney("0");
    });
  };

  // --- корректировка баланса ---
  const submitAdjust = async () => {
    const points = Number(adjustPoints);
    if (!Number.isInteger(points) || points === 0) {
      toast.info("Укажите целое число баллов, отличное от нуля (+ добавить, − списать)");
      return;
    }
    await run(async () => {
      const result = await api.adjustBonusBalance(account.id, {
        points,
        comment: adjustComment.trim() || null,
      });
      const sign = points > 0 ? "+" : "−";
      toast.success(
        `Баланс скорректирован: ${sign}${Math.abs(points)} баллов, итого ${result.pointsBalance}`,
      );
      setAdjustPoints("");
      setAdjustComment("");
    });
  };

  // --- реверсивный кэшбэк ---
  const reverseCandidates = useMemo(() => {
    if (!detail) return [];
    const reversed = new Set(
      detail.history
        .filter(
          (item) =>
            item.type === "redemption" &&
            item.source === "reverse_cashback" &&
            item.transactionId !== null,
        )
        .map((item) => item.transactionId as number),
    );
    const byId = new Map(transactions.map((item) => [item.id, item]));
    return detail.history
      .filter(
        (item) => item.type === "accrual" && item.points > 0 && item.transactionId !== null,
      )
      .filter((item) => !reversed.has(item.transactionId as number))
      .flatMap((item) => {
        const tx = byId.get(item.transactionId as number);
        if (!tx || tx.kind !== "expense" || tx.source === "bonus_spend") return [];
        if (daysSince(tx.occurredAt) > REVERSE_MAX_AGE_DAYS) return [];
        return [{ record: item, tx }];
      });
  }, [detail, transactions]);

  const doReverse = async (transactionId: number) => {
    await run(async () => {
      const result = await api.reverseCashback({ transactionId });
      toast.success(
        `Кэшбэк выведен: ${result.points} баллов → ${formatMoney(result.rub)} ₽ на счёт`,
      );
    });
  };

  // --- MCC-правила ---
  const addMcc = async () => {
    if (!newMccCategory) {
      toast.info("Выберите категорию");
      return;
    }
    try {
      await api.setCategoryMcc({ categoryId: Number(newMccCategory), mcc: newMcc.trim() });
      toast.success("MCC-правило сохранено");
      setNewMcc("");
      await loadMcc();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Не удалось сохранить MCC-правило");
    }
  };

  const removeMcc = async (mcc: string) => {
    try {
      await api.deleteCategoryMcc(mcc);
      await loadMcc();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Не удалось удалить MCC-правило");
    }
  };

  const addExcluded = async () => {
    try {
      await api.addExcludedMcc(newExcludedMcc.trim());
      toast.success("MCC исключён из кэшбэка");
      setNewExcludedMcc("");
      await loadMcc();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Не удалось добавить MCC в исключения");
    }
  };

  const removeExcluded = async (mcc: string) => {
    try {
      await api.deleteExcludedMcc(mcc);
      await loadMcc();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Не удалось вернуть MCC в кэшбэк");
    }
  };

  const rubPerPoint = detail ? Number(detail.pointValue) : 1;

  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="space-y-5 p-4">
          <div className="flex items-center gap-2">
            <span
              className="flex h-8 w-8 items-center justify-center rounded-md bg-primary/10 text-primary"
              aria-hidden="true"
            >
              <Coins size={16} />
            </span>
            <div className="min-w-0 flex-1">
              <div className="font-medium">Кэшбэк</div>
              <div className="text-xs text-muted-foreground">
                {connected
                  ? `${PROGRAM_LABEL[(detail?.program ?? account.bonusProgram) as BonusProgram]} · 1 балл = ${formatMoney(detail?.pointValue ?? "1")} ₽`
                  : "Подключите программу лояльности карты — баллы начисляются по категориям и MCC-коду покупки"}
              </div>
            </div>
            {connected && detail && (
              <Badge variant="secondary" className="bg-income/10 text-income">
                {detail.pointsBalance} баллов
              </Badge>
            )}
          </div>

          {error && (
            <div
              role="alert"
              className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive"
            >
              {error}
            </div>
          )}

          {!connected ? (
            <div className="flex flex-wrap items-end gap-2 rounded-lg border bg-muted/30 p-3">
              <div className="space-y-1.5">
                <Label htmlFor="bonus-program">Программа</Label>
                <Select
                  value={newProgram}
                  onValueChange={(value) => setNewProgram(value as BonusProgram)}
                >
                  <SelectTrigger id="bonus-program" aria-label="Бонусная программа" className="w-40">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="yandex_pay">Яндекс Пэй</SelectItem>
                    <SelectItem value="tinkoff">Тинькофф</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="bonus-point-value">1 балл, ₽</Label>
                <Input
                  id="bonus-point-value"
                  type="number"
                  step="0.01"
                  min="0.01"
                  className="w-28"
                  value={newPointValue}
                  onChange={(event) => setNewPointValue(event.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="bonus-limit">Лимит баллов в месяц</Label>
                <Input
                  id="bonus-limit"
                  type="number"
                  step="100"
                  min="0"
                  className="w-36"
                  value={newLimit}
                  onChange={(event) => setNewLimit(event.target.value)}
                />
              </div>
              <Button type="button" size="sm" disabled={busy} onClick={() => void connect()}>
                {busy ? "Подключаем…" : "Подключить программу"}
              </Button>
            </div>
          ) : loading && !detail ? (
            <div className="rounded-md border border-dashed px-3 py-6 text-center text-xs text-muted-foreground">
              Загружаем данные кэшбэка…
            </div>
          ) : detail ? (
            <>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div className="space-y-0.5">
                  <div className="text-xs text-muted-foreground">Баланс баллов</div>
                  <div className="font-medium tabular-nums">
                    {detail.pointsBalance} баллов
                    <span className="ml-1 text-xs font-normal text-muted-foreground">
                      ≈ {formatMoney(detail.pointsBalance * rubPerPoint)} ₽
                    </span>
                  </div>
                </div>
                <div className="space-y-0.5">
                  <div className="text-xs text-muted-foreground">Начислено за месяц</div>
                  <div className="font-medium tabular-nums">
                    {detail.accruedThisMonth} из {detail.monthlyLimit} баллов
                  </div>
                </div>
                <div className="space-y-0.5">
                  <div className="text-xs text-muted-foreground">Остаток лимита начисления</div>
                  <div className="font-medium tabular-nums">{detail.limitLeft} баллов</div>
                </div>
                <div className="space-y-0.5">
                  <div className="text-xs text-muted-foreground">Вывод кэшбэка за месяц</div>
                  <div className="font-medium tabular-nums">
                    {formatMoney(detail.redeemedRubThisMonth)} ₽
                    <span className="ml-1 text-xs font-normal text-muted-foreground">
                      осталось {formatMoney(detail.reverseLimitLeft)} ₽
                    </span>
                  </div>
                </div>
              </div>

              {/* Параметры программы: просмотр / правка */}
              {editing ? (
                <div className="flex flex-wrap items-end gap-2 rounded-lg border bg-muted/30 p-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="bonus-edit-program">Программа</Label>
                    <Select
                      value={editProgram}
                      onValueChange={(value) => setEditProgram(value as BonusProgram)}
                    >
                      <SelectTrigger
                        id="bonus-edit-program"
                        aria-label="Бонусная программа"
                        className="w-40"
                      >
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="yandex_pay">Яндекс Пэй</SelectItem>
                        <SelectItem value="tinkoff">Тинькофф</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="bonus-edit-point-value">1 балл, ₽</Label>
                    <Input
                      id="bonus-edit-point-value"
                      type="number"
                      step="0.01"
                      min="0.01"
                      className="w-28"
                      value={editPointValue}
                      onChange={(event) => setEditPointValue(event.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="bonus-edit-limit">Лимит баллов в месяц</Label>
                    <Input
                      id="bonus-edit-limit"
                      type="number"
                      step="100"
                      min="0"
                      className="w-36"
                      value={editLimit}
                      onChange={(event) => setEditLimit(event.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="bonus-edit-level">Уровень</Label>
                    <Input
                      id="bonus-edit-level"
                      placeholder="например, gold"
                      className="w-36"
                      value={editLevel}
                      onChange={(event) => setEditLevel(event.target.value)}
                    />
                  </div>
                  <Button type="button" size="sm" disabled={busy} onClick={() => void saveParams()}>
                    {busy ? "Сохраняем…" : "Сохранить"}
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={busy}
                    onClick={() => setEditing(false)}
                  >
                    Отмена
                  </Button>
                </div>
              ) : (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border bg-muted/30 p-3">
                  <div className="text-xs text-muted-foreground">
                    {PROGRAM_LABEL[detail.program]} · 1 балл = {formatMoney(detail.pointValue)} ₽ ·
                    лимит {detail.monthlyLimit} баллов/мес
                    {detail.level ? ` · уровень ${detail.level}` : ""}
                  </div>
                  <div className="flex items-center gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={startEdit}
                    >
                      <Pencil size={14} />
                      Изменить параметры
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      className="text-destructive hover:text-destructive"
                      disabled={busy}
                      onClick={() => void disconnect()}
                    >
                      <Trash2 size={14} />
                      Отключить
                    </Button>
                  </div>
                </div>
              )}

              {/* Корректировка баланса баллов (начальный баланс / ручная правка) */}
              <div className="space-y-2 border-t pt-3">
                <div className="text-sm font-medium">Корректировка баланса</div>
                <div className="text-xs text-muted-foreground">
                  Начальный баланс (баллы уже есть в банке, но не в системе) или ручная правка.
                  Лимит {detail.monthlyLimit} баллов/мес не применяется — это не начисление
                  кэшбэка.
                </div>
                <div className="flex flex-wrap items-end gap-2 rounded-lg border bg-muted/30 p-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="bonus-adjust-points">Баллов (+/−)</Label>
                    <Input
                      id="bonus-adjust-points"
                      type="number"
                      step="1"
                      placeholder="5000"
                      className="w-32"
                      value={adjustPoints}
                      onChange={(event) => setAdjustPoints(event.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="bonus-adjust-comment">Комментарий</Label>
                    <Input
                      id="bonus-adjust-comment"
                      maxLength={500}
                      placeholder="Начальный баланс"
                      className="w-56"
                      value={adjustComment}
                      onChange={(event) => setAdjustComment(event.target.value)}
                    />
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={busy}
                    onClick={() => void submitAdjust()}
                  >
                    Применить
                  </Button>
                </div>
              </div>

              {/* Категории кэшбэка месяца */}
              <div className="space-y-2 border-t pt-3">
                <div className="flex items-center justify-between gap-2">
                  <div className="text-sm font-medium">
                    Категории кэшбэка · {detail.month}.{detail.year}
                  </div>
                  <div className="text-xs text-muted-foreground">
                    Ставка — % от суммы покупки в категории
                  </div>
                </div>
                {/* Базовая ставка «Все покупки»: fallback для категорий без своей ставки */}
                <div className="flex flex-wrap items-end gap-2 rounded-lg border bg-muted/30 p-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="bonus-base-rate">Все покупки, %</Label>
                    <Input
                      id="bonus-base-rate"
                      type="number"
                      step="0.5"
                      min="0.5"
                      max="100"
                      className="w-28"
                      value={baseRate}
                      onChange={(event) => setBaseRate(event.target.value)}
                    />
                  </div>
                  <div className="flex-1 text-xs text-muted-foreground">
                    Все покупки — базовая ставка (fallback), не суммируется: своя ставка
                    категории и ставка родителя приоритетнее; исключения MCC — 0%. Пустое
                    поле — без базовой ставки. Ставка наследуется вниз по дереву категорий.
                  </div>
                </div>
                {catDraft.length === 0 ? (
                  <div className="rounded-md border border-dashed px-3 py-4 text-center text-xs text-muted-foreground">
                    {baseRate.trim() === ""
                      ? "Категории на месяц не выбраны — кэшбэк начисляться не будет."
                      : "Категорий нет — кэшбэк по всем покупкам пойдёт по ставке «Все покупки»."}
                  </div>
                ) : (
                  <div className="space-y-1">
                    {catDraft.map((item) => (
                      <div
                        key={item.categoryId}
                        className="flex items-center justify-between gap-2 rounded-md px-2 py-1 text-sm hover:bg-muted/40"
                      >
                        <div className="min-w-0">
                          <div className="truncate font-medium">
                            {categoryName(item.categoryId)}
                          </div>
                          {inheritedByCategory.has(item.categoryId) && (
                            <Badge
                              variant="secondary"
                              className="mt-0.5 max-w-full truncate font-normal"
                            >
                              наследуется: {inheritedByCategory.get(item.categoryId)?.join(", ")}
                            </Badge>
                          )}
                        </div>
                        <div className="flex shrink-0 items-center gap-2">
                          <span className="font-medium tabular-nums">{item.rate}%</span>
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon"
                            className="h-7 w-7 text-muted-foreground hover:text-destructive"
                            aria-label={`Убрать категорию ${categoryName(item.categoryId)}`}
                            onClick={() => removeCategory(item.categoryId)}
                          >
                            <Trash2 size={14} />
                          </Button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
                <div className="flex flex-wrap items-end gap-2 rounded-lg border bg-muted/30 p-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="bonus-new-category">Категория</Label>
                    <CategoryTreeSelect
                      id="bonus-new-category"
                      categories={categories.filter(
                        (item) => !catDraft.some((draft) => draft.categoryId === item.id),
                      )}
                      kind="expense"
                      value={newCatId ? Number(newCatId) : null}
                      onChange={(categoryId) =>
                        setNewCatId(categoryId != null ? String(categoryId) : "")
                      }
                      placeholder="Выберите категорию"
                      ariaLabel="Категория кэшбэка"
                      className="w-56"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="bonus-new-rate">Ставка, %</Label>
                    <Input
                      id="bonus-new-rate"
                      type="number"
                      step="0.5"
                      min="0.5"
                      max="100"
                      className="w-24"
                      value={newCatRate}
                      onChange={(event) => setNewCatRate(event.target.value)}
                    />
                  </div>
                  <Button type="button" size="sm" variant="outline" onClick={addCategory}>
                    Добавить
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    disabled={busy}
                    onClick={() => void saveCategories()}
                  >
                    {busy ? "Сохраняем…" : "Сохранить категории"}
                  </Button>
                </div>
              </div>

              {/* Оплата баллами: деньги + баллы (скидка) */}
              <div className="space-y-2 border-t pt-3">
                <div className="flex items-center justify-between gap-2">
                  <div className="text-sm font-medium">Оплата баллами · скидка</div>
                  <div className="text-xs text-muted-foreground">
                    Списывает баллы с баланса; кэшбэк на такую покупку не начисляется
                  </div>
                </div>
                <div className="flex flex-wrap items-end gap-2 rounded-lg border bg-muted/30 p-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="bonus-spend-category">Категория покупки</Label>
                    <CategoryTreeSelect
                      id="bonus-spend-category"
                      categories={categories}
                      kind="expense"
                      value={spendCategoryId ? Number(spendCategoryId) : null}
                      onChange={(categoryId) =>
                        setSpendCategoryId(categoryId != null ? String(categoryId) : "")
                      }
                      placeholder="Выберите категорию"
                      ariaLabel="Категория покупки за баллы"
                      className="w-56"
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="bonus-spend-money">Деньгами, ₽</Label>
                    <Input
                      id="bonus-spend-money"
                      type="number"
                      step="0.01"
                      min="0"
                      className="w-32"
                      value={spendMoney}
                      onChange={(event) => setSpendMoney(event.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="bonus-spend-points">Баллов</Label>
                    <Input
                      id="bonus-spend-points"
                      type="number"
                      step="1"
                      min="1"
                      className="w-28"
                      value={spendPoints}
                      onChange={(event) => setSpendPoints(event.target.value)}
                    />
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    disabled={busy || detail.pointsBalance <= 0}
                    onClick={() => void submitSpend()}
                  >
                    {busy ? "Списываем…" : "Оплатить баллами"}
                  </Button>
                  <span className="text-xs text-muted-foreground">
                    Доступно {detail.pointsBalance} баллов
                    {Number(spendPoints) > 0
                      ? ` · скидка ${formatMoney(Number(spendPoints) * rubPerPoint)} ₽`
                      : ""}
                  </span>
                </div>
              </div>

              {/* Реверсивный кэшбэк: вывод начисленного кэшбэка деньгами */}
              <div className="space-y-2 border-t pt-3">
                <div className="flex items-center justify-between gap-2">
                  <div className="text-sm font-medium">Реверсивный кэшбэк · вывод деньгами</div>
                  <div className="text-xs text-muted-foreground">
                    Покупки не старше {REVERSE_MAX_AGE_DAYS} дней · до конца месяца можно
                    вывести {formatMoney(detail.reverseLimitLeft)} ₽
                  </div>
                </div>
                {reverseCandidates.length === 0 ? (
                  <div className="rounded-md border border-dashed px-3 py-4 text-center text-xs text-muted-foreground">
                    Нет покупок с начисленным кэшбэком, доступных для вывода.
                  </div>
                ) : (
                  <div className="space-y-1">
                    {reverseCandidates.map(({ record, tx }) => (
                      <div
                        key={record.id}
                        className="flex items-center justify-between gap-2 rounded-md px-2 py-1 text-sm hover:bg-muted/40"
                      >
                        <div className="min-w-0">
                          <div className="truncate font-medium">
                            {tx.categoryId !== null ? categoryName(tx.categoryId) : "Покупка"}
                          </div>
                          <div className="truncate text-xs text-muted-foreground">
                            {formatDayMonth(tx.occurredAt)} · покупка {formatMoney(tx.amount)} ₽ ·
                            начислено {record.points} баллов
                          </div>
                        </div>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={busy}
                          onClick={() => void doReverse(tx.id)}
                        >
                          <RefreshCcw size={14} />
                          Вывести {formatMoney(record.points * rubPerPoint)} ₽
                        </Button>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* История баллов */}
              <div className="space-y-2 border-t pt-3">
                <div className="text-sm font-medium">История баллов</div>
                {detail.history.length === 0 ? (
                  <div className="rounded-md border border-dashed px-3 py-4 text-center text-xs text-muted-foreground">
                    Пока нет начислений — баллы появятся после покупок в категориях кэшбэка.
                  </div>
                ) : (
                  <div className="space-y-1">
                    {detail.history.map((item) => (
                      <div
                        key={item.id}
                        className="flex items-center justify-between gap-2 rounded-md px-2 py-1 text-sm hover:bg-muted/40"
                      >
                        <div className="min-w-0">
                          <div className="truncate font-medium">{historyTitle(item)}</div>
                          <div className="truncate text-xs text-muted-foreground">
                            {formatDayMonth(item.date)}
                            {item.type === "adjustment"
                              ? ` · ${item.comment ?? "Ручная корректировка"}`
                              : item.source
                                ? ` · ${BONUS_SOURCE_LABEL[item.source] ?? item.source}`
                                : ""}
                          </div>
                        </div>
                        <span
                          className={
                            historySign(item) === "+"
                              ? "shrink-0 font-medium tabular-nums text-income"
                              : "shrink-0 font-medium tabular-nums text-expense"
                          }
                        >
                          {historySign(item)}
                          {Math.abs(item.points)} баллов
                        </span>
                      </div>
                    ))}
                  </div>
                )}
                <div className="text-xs text-muted-foreground">
                  Показаны последние записи истории (не больше 100).
                </div>
              </div>
            </>
          ) : null}
        </CardContent>
      </Card>

      {/* Пользовательские MCC-правила: определение категории и исключения */}
      <Card>
        <CardContent className="space-y-4 p-4">
          <div>
            <div className="font-medium">MCC-правила кэшбэка</div>
            <div className="text-xs text-muted-foreground">
              Категория кэшбэка берётся по MCC-коду покупки; исключённые MCC не участвуют в
              начислении. MCC — 4 цифры, как в выписке банка.
            </div>
          </div>

          <div className="space-y-2">
            <div className="text-sm font-medium">MCC → категория</div>
            {mccMap.length === 0 ? (
              <div className="rounded-md border border-dashed px-3 py-3 text-center text-xs text-muted-foreground">
                Правил пока нет — категория определяется по категории операции.
              </div>
            ) : (
              <div className="space-y-1">
                {mccMap.map((row) => (
                  <div
                    key={row.id}
                    className="flex items-center justify-between gap-2 rounded-md px-2 py-1 text-sm hover:bg-muted/40"
                  >
                    <div className="min-w-0 truncate">
                      <span className="font-medium tabular-nums">{row.mcc}</span>
                      <span className="text-muted-foreground">
                        {" → "}
                        {categoryName(row.categoryId)}
                      </span>
                    </div>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      className="h-7 w-7 text-muted-foreground hover:text-destructive"
                      aria-label={`Удалить правило для MCC ${row.mcc}`}
                      onClick={() => void removeMcc(row.mcc)}
                    >
                      <Trash2 size={14} />
                    </Button>
                  </div>
                ))}
              </div>
            )}
            <div className="flex flex-wrap items-end gap-2 rounded-lg border bg-muted/30 p-3">
              <div className="space-y-1.5">
                <Label htmlFor="bonus-mcc-code">MCC</Label>
                <Input
                  id="bonus-mcc-code"
                  inputMode="numeric"
                  maxLength={4}
                  placeholder="5812"
                  className="w-24"
                  value={newMcc}
                  onChange={(event) => setNewMcc(event.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="bonus-mcc-category">Категория</Label>
                <CategoryTreeSelect
                  id="bonus-mcc-category"
                  categories={categories}
                  kind="expense"
                  value={newMccCategory ? Number(newMccCategory) : null}
                  onChange={(categoryId) =>
                    setNewMccCategory(categoryId != null ? String(categoryId) : "")
                  }
                  placeholder="Выберите категорию"
                  ariaLabel="Категория для MCC"
                  className="w-56"
                />
              </div>
              <Button type="button" size="sm" variant="outline" onClick={() => void addMcc()}>
                Сохранить правило
              </Button>
            </div>
          </div>

          <div className="space-y-2 border-t pt-3">
            <div className="text-sm font-medium">Исключённые MCC</div>
            {excluded.length === 0 ? (
              <div className="text-xs text-muted-foreground">Список пуст</div>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {excluded.map((row) => (
                  <Badge key={row.id} variant="secondary" className="gap-1 tabular-nums">
                    {row.mcc}
                    <button
                      type="button"
                      className="ml-0.5 text-muted-foreground hover:text-destructive"
                      aria-label={`Вернуть MCC ${row.mcc} в кэшбэк`}
                      onClick={() => void removeExcluded(row.mcc)}
                    >
                      ×
                    </button>
                  </Badge>
                ))}
              </div>
            )}
            <div className="flex flex-wrap items-end gap-2 rounded-lg border bg-muted/30 p-3">
              <div className="space-y-1.5">
                <Label htmlFor="bonus-excluded-mcc">MCC</Label>
                <Input
                  id="bonus-excluded-mcc"
                  inputMode="numeric"
                  maxLength={4}
                  placeholder="6011"
                  className="w-24"
                  value={newExcludedMcc}
                  onChange={(event) => setNewExcludedMcc(event.target.value)}
                />
              </div>
              <Button type="button" size="sm" variant="outline" onClick={() => void addExcluded()}>
                Исключить из кэшбэка
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

export default BonusPanel;
