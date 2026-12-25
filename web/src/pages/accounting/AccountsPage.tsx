import {
  Archive,
  ArchiveRestore,
  Banknote,
  CreditCard,
  Landmark,
  PiggyBank,
  Plus,
  Trash2,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { toast } from "sonner";
import * as api from "../../api/accounting";
import type { Account, AccountType } from "../../api/accounting";
import { ApiError } from "../../api/client";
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
import { formatMoney } from "../../utils/format";

interface AccountTypeMeta {
  value: AccountType;
  label: string;
  Icon: LucideIcon;
}

const ACCOUNT_TYPES: AccountTypeMeta[] = [
  { value: "cash", label: "Наличные", Icon: Banknote },
  { value: "card", label: "Карта", Icon: CreditCard },
  { value: "bank", label: "Банк", Icon: Landmark },
  { value: "savings", label: "Накопления", Icon: PiggyBank },
];

const TYPE_BY_VALUE: Record<string, AccountTypeMeta> = Object.fromEntries(
  ACCOUNT_TYPES.map((item) => [item.value, item]),
);

/** Иконка и человекочитаемое название типа счёта (фолбэк — как пришло из API). */
function accountTypeMeta(type: string): { Icon: LucideIcon; label: string } {
  const meta = TYPE_BY_VALUE[type];
  return meta ? { Icon: meta.Icon, label: meta.label } : { Icon: Landmark, label: type };
}

export default function AccountsPage() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [includeArchived, setIncludeArchived] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  const [name, setName] = useState("");
  const [type, setType] = useState<AccountType>("cash");
  const [initialBalance, setInitialBalance] = useState("0");
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setAccounts(await api.getAccounts(includeArchived));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось загрузить счета");
    } finally {
      setLoading(false);
    }
  }, [includeArchived]);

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
      await api.createAccount({
        name: trimmed,
        type,
        initialBalance: initialBalance || "0",
      });
      setName("");
      setType("cash");
      setInitialBalance("0");
      toast.success("Счёт добавлен");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось создать счёт");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleArchive = async (account: Account) => {
    setBusyId(account.id);
    setError(null);
    try {
      await api.updateAccount(account.id, { isArchived: !account.isArchived });
      toast.success(account.isArchived ? "Счёт возвращён" : "Счёт в архиве");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось обновить счёт");
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (account: Account) => {
    if (!window.confirm(`Удалить счёт «${account.name}»?`)) return;
    setBusyId(account.id);
    setError(null);
    try {
      await api.deleteAccount(account.id);
      toast.success("Счёт удалён");
      await load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось удалить счёт");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className="m-0 text-2xl font-semibold tracking-tight">Счета</h1>
          <p className="m-0 text-sm text-muted-foreground">
            Наличные, карты и накопления — баланс считается по операциям
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Switch
            id="accounts-archived"
            checked={includeArchived}
            onCheckedChange={setIncludeArchived}
          />
          <Label htmlFor="accounts-archived" className="font-normal text-muted-foreground">
            Показать архивные
          </Label>
        </div>
      </div>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Новый счёт</CardTitle>
          <CardDescription>Название, тип и начальный остаток на момент открытия</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreate} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-[1fr_200px_200px]">
              <div className="space-y-1.5">
                <Label htmlFor="acc-name">Название</Label>
                <Input
                  id="acc-name"
                  required
                  maxLength={120}
                  placeholder="Например, Наличные"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label>Тип</Label>
                <Select value={type} onValueChange={(value) => setType(value as AccountType)}>
                  <SelectTrigger aria-label="Тип счёта">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {ACCOUNT_TYPES.map((item) => (
                      <SelectItem key={item.value} value={item.value}>
                        <span className="flex items-center gap-2">
                          <item.Icon size={16} aria-hidden="true" />
                          {item.label}
                        </span>
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="acc-initial">Начальный остаток, ₽</Label>
                <Input
                  id="acc-initial"
                  type="number"
                  step="0.01"
                  value={initialBalance}
                  onChange={(e) => setInitialBalance(e.target.value)}
                />
              </div>
            </div>
            <Button type="submit" disabled={saving}>
              <Plus />
              {saving ? "Сохраняем…" : "Добавить счёт"}
            </Button>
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
              {Array.from({ length: 4 }, (_, index) => (
                <Skeleton key={index} className="h-10 w-full" />
              ))}
            </div>
          ) : accounts.length === 0 ? (
            <div className="m-5 flex h-[200px] items-center justify-center rounded-md border border-dashed text-sm text-muted-foreground">
              Счетов пока нет — добавьте первый счёт в форме выше.
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  <TableHead>Счёт</TableHead>
                  <TableHead>Тип</TableHead>
                  <TableHead className="text-right">Начальный остаток</TableHead>
                  <TableHead className="text-right">Текущий баланс</TableHead>
                  <TableHead>Статус</TableHead>
                  <TableHead className="w-24 text-right">Действия</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {accounts.map((account) => {
                  const { Icon, label } = accountTypeMeta(account.type);
                  return (
                    <TableRow key={account.id} className={cn(account.isArchived && "opacity-60")}>
                      <TableCell className="whitespace-nowrap">
                        <div className="flex items-center gap-3">
                          <span
                            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-muted text-muted-foreground"
                            aria-hidden="true"
                          >
                            <Icon size={16} />
                          </span>
                          <span className="font-medium">{account.name}</span>
                        </div>
                      </TableCell>
                      <TableCell className="text-muted-foreground">{label}</TableCell>
                      <TableCell className="text-right tabular-nums text-muted-foreground">
                        {formatMoney(account.initialBalance)} ₽
                      </TableCell>
                      <TableCell
                        className={cn(
                          "text-right font-medium tabular-nums",
                          Number(account.balance) < 0 && "text-expense",
                        )}
                      >
                        {formatMoney(account.balance)} ₽
                      </TableCell>
                      <TableCell className="text-muted-foreground">
                        {account.isArchived ? "В архиве" : "Активен"}
                      </TableCell>
                      <TableCell className="text-right">
                        <div className="flex items-center justify-end gap-1">
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon"
                            className="text-muted-foreground"
                            title={account.isArchived ? "Вернуть из архива" : "В архив"}
                            aria-label={account.isArchived ? "Вернуть из архива" : "В архив"}
                            disabled={busyId === account.id}
                            onClick={() => void handleToggleArchive(account)}
                          >
                            {account.isArchived ? <ArchiveRestore /> : <Archive />}
                          </Button>
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon"
                            className="text-muted-foreground hover:text-destructive"
                            title="Удалить счёт"
                            aria-label="Удалить счёт"
                            disabled={busyId === account.id}
                            onClick={() => void handleDelete(account)}
                          >
                            <Trash2 />
                          </Button>
                        </div>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
