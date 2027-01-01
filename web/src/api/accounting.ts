import { apiFetch } from "./client";

export type AccountType = "cash" | "card" | "savings" | "split" | "credit_card" | "credit";
/** Вид категории/отчёта — только доход или расход. */
export type Kind = "income" | "expense";
/** Вид операции: у перевода нет категории, есть счёт-получатель. */
export type TransactionKind = Kind | "transfer";
export type ConditionType = "daily_spend";
export type InterestPayout = "daily";
export type TransactionSource =
  | "manual"
  | "interest"
  | "import"
  | "split_purchase"
  | "split_payment"
  | "credit_disbursement"
  | "credit_payment"
  | "credit_interest"
  | "bonus_spend"
  | "bonus_redemption"
  | "auto_topup";
export type SplitFrequency = "monthly" | "biweekly";
export type SplitStrategy = "recalc" | "credit_next";
/** Тип платежей по кредиту: аннуитет (равные платежи) | дифференцированный. */
export type CreditPaymentType = "annuity" | "differentiated";
/** Стратегия досрочного погашения кредита: пересчёт платежа | сокращение срока. */
export type CreditPrepayStrategy = "payment" | "term";

// Денежные поля приходят с backend как Decimal (в JSON — строка "123.45"),
// поэтому в интерфейсах они типизированы как string и парсятся через Number().
// Ставки процентов — в процентах годовых ("13.000" = 13% годовых).

export interface Account {
  id: number;
  name: string;
  type: AccountType;
  currency: string;
  initialBalance: string;
  balance: string;
  /** Базовая ставка, % годовых (только для type="savings"). */
  interestRate: string | null;
  /** Промо-ставка, % годовых; действует по promoUntil включительно. */
  interestRatePromo: string | null;
  /** Дата окончания промо (YYYY-MM-DD). */
  promoUntil: string | null;
  /** Условная ставка, % годовых: если по conditionAccountId был расход за день. */
  interestRateConditional: string | null;
  conditionAccountId: number | null;
  interestPayout: InterestPayout;
  conditionType: ConditionType | null;
  /** Порог суммы расходов за день для условной ставки. */
  conditionAmount: string | null;
  /** Кредитный лимит (только для type="split"). */
  creditLimit: string | null;
  /** Счёт-источник платежей по умолчанию (только для type="split"). */
  paymentAccountId: number | null;
  // --- авто-пополнение карты (только type="card") ---
  /** Счёт-источник пополнения (накопительный счёт). */
  fundingAccountId: number | null;
  /** Авто-пополнение включено: нехватка средств переводится со счёта-источника. */
  fundingEnabled: boolean;
  /** Лимит авто-пополнений за календарный месяц, ₽ (null — без лимита). */
  fundingLimit: string | null;
  /** Долг = сумма неоплаченных платежей активных покупок (split) или трат (credit_card). */
  debt: string | null;
  /** Доступно = creditLimit - debt (split, credit_card). */
  available: string | null;
  /** Ближайший платёж: дата (YYYY-MM-DD) и сумма pending-платежей на неё. */
  nearestPaymentDate: string | null;
  nearestPaymentAmount: string | null;
  // --- кредитная карта (условия льготного периода) ---
  /** День выписки (8) — только type="credit_card". */
  statementDay: number | null;
  /** День платежа (1) — только type="credit_card". */
  paymentDay: number | null;
  /** Длина грейса, дней (55). */
  gracePeriodDays: number | null;
  /** Лимит переводов за расчётный месяц (8–7). */
  transferLimit: string | null;
  // --- кредитная карта (вычисляемые поля) ---
  /** Последняя выписка (8-е, YYYY-MM-DD). */
  statementDate: string | null;
  /** Дней до ближайшей даты платежа (1-е). */
  graceDaysLeft: number | null;
  /** Грейс сгорел: долг выписки не погашен к дате платежа. */
  graceBurned: boolean | null;
  /** Переводов С карты за расчётный месяц (8–7). */
  transferLimitSpent: string | null;
  /** Осталось от лимита переводов (>= 0). */
  transferLimitRemaining: string | null;
  /** Потрачено / лимит * 100. */
  transferLimitProgress: number | null;
  // --- бонусы / кэшбэк (Яндекс Пэй, Тинькофф) ---
  /** Привязанная бонусная программа (null — программа не подключена). */
  bonusProgram: BonusProgram | null;
  /** Баланс баллов бонусной программы. */
  bonusPoints: number | null;
  // --- кредит (условия, только type="credit") ---
  /** Срок кредита, месяцев. */
  termMonths: number | null;
  /** Тип платежей: аннуитет (равные) или дифференцированный. */
  paymentType: CreditPaymentType | null;
  /** Дата первого платежа (YYYY-MM-DD). */
  firstPaymentDate: string | null;
  // --- кредит (вычисляемые поля, только type="credit") ---
  /** Платёж (аннуитет) или первый платёж (дифференцированный). */
  monthlyPayment: string | null;
  /** Проценты за весь срок по графику. */
  totalInterest: string | null;
  /** Сумма всех платежей по графику. */
  totalPayment: string | null;
  /** Выплачено всего (основной долг + проценты). */
  paidAmount: string | null;
  /** Выплачено основного долга. */
  paidPrincipal: string | null;
  /** Выплачено процентов. */
  paidInterest: string | null;
  /** Оплачено платежей. */
  paymentsPaid: number | null;
  /** Всего платежей в графике. */
  paymentsTotal: number | null;
  /** Доля погашенного основного долга, % (0..100). */
  progress: number | null;
  isArchived: boolean;
  createdAt: string | null;
  updatedAt: string | null;
}

export interface AccountPayload {
  name?: string;
  type?: AccountType;
  currency?: string;
  initialBalance?: string;
  interestRate?: string | null;
  interestRatePromo?: string | null;
  promoUntil?: string | null;
  interestRateConditional?: string | null;
  conditionAccountId?: number | null;
  interestPayout?: InterestPayout;
  conditionType?: ConditionType | null;
  conditionAmount?: string | null;
  creditLimit?: string | null;
  paymentAccountId?: number | null;
  /** Авто-пополнение карты (только type="card"). */
  fundingAccountId?: number | null;
  fundingEnabled?: boolean;
  fundingLimit?: string | null;
  /** Условия кредитной карты (только type="credit_card"): выписка 8-е, платёж 1-е. */
  statementDay?: number | null;
  paymentDay?: number | null;
  gracePeriodDays?: number | null;
  transferLimit?: string | null;
  /** Условия кредита (только type="credit"): срок, тип платежей, дата первого платежа. */
  termMonths?: number | null;
  paymentType?: CreditPaymentType | null;
  firstPaymentDate?: string | null;
  isArchived?: boolean;
}

export interface Category {
  id: number;
  name: string;
  kind: Kind;
  parentId: number | null;
  icon: string | null;
  color: string | null;
  /** Системная категория («Проценты по вкладу») — нельзя архивировать/удалить. */
  isSystem: boolean;
  isArchived: boolean;
  createdAt: string | null;
  updatedAt: string | null;
}

export interface CategoryPayload {
  name?: string;
  kind?: Kind;
  parentId?: number | null;
  icon?: string | null;
  color?: string | null;
  isArchived?: boolean;
}

export interface Transaction {
  id: number;
  /** Для перевода — счёт-источник (списание). */
  accountId: number;
  /** null у перевода: у перевода нет категории. */
  categoryId: number | null;
  /** Счёт-получатель перевода (зачисление); null для дохода/расхода. */
  toAccountId: number | null;
  transferGroupId: string | null;
  kind: TransactionKind;
  amount: string;
  occurredAt: string;
  comment: string | null;
  /** Источник операции: manual — вручную, interest — проценты, split_* — сплит. */
  source: TransactionSource;
  /** Пометка «%» / «Сплит»; операции сплита нельзя править и удалять вручную. */
  isSystem: boolean;
  /** MCC-код операции (4 цифры) — основа выбора категории кэшбэка. */
  mcc: string | null;
  createdAt: string | null;
  updatedAt: string | null;
}

export interface TransactionPayload {
  accountId?: number;
  categoryId?: number;
  toAccountId?: number;
  amount?: string;
  occurredAt?: string;
  comment?: string | null;
  /** MCC-код (4 цифры); пустая строка очищает. */
  mcc?: string | null;
}

export interface TransferPayload {
  fromAccountId: number;
  toAccountId: number;
  amount: string;
  occurredAt: string;
  comment?: string | null;
}

export interface TransactionList {
  items: Transaction[];
  total: number;
  limit: number;
  offset: number;
  sumIncome: string;
  sumExpense: string;
  sumTransfer: string;
}

export interface TransactionFilters {
  dateFrom?: string;
  dateTo?: string;
  kind?: TransactionKind;
  categoryId?: number;
  accountId?: number;
  source?: TransactionSource;
  q?: string;
  limit?: number;
  offset?: number;
}

export interface ReportSummary {
  income: string;
  expense: string;
  balance: string;
  transactionsCount: number;
}

export interface CategoryReportItem {
  categoryId: number;
  name: string;
  amount: string;
  share: number;
}

export interface CategoryReport {
  kind: Kind;
  total: string;
  items: CategoryReportItem[];
}

/** Детализация отчёта: плоско по категориям или агрегат по поддереву в родителей. */
export type CategoryReportLevel = "all" | "parent";

export interface CategoryReportOptions {
  /** Детализация: `all` — плоско, `parent` — агрегат по поддереву (по умолчанию `all`). */
  level?: CategoryReportLevel;
  /** Корневая категория: отчёт только по её поддереву. */
  rootId?: number | null;
  /** Учитывать подкатегории (по умолчанию true). */
  includeChildren?: boolean;
}

export interface MonthlyPoint {
  month: number;
  label: string;
  income: string;
  expense: string;
  balance: string;
}

export interface MonthlyReport {
  year: number;
  months: MonthlyPoint[];
}

export interface DailyPoint {
  date: string; // YYYY-MM-DD (UTC)
  amount: string;
}

export interface DailyReport {
  kind: Kind;
  total: string;
  items: DailyPoint[];
}

// ---------- Сплит (кредитная карта с лимитом) ----------

export interface SplitPreviewInput {
  amount: string;
  termMonths: number;
  frequency?: SplitFrequency;
  purchaseDate?: string;
  firstPaymentDate?: string | null;
}

export interface SplitScheduleItem {
  dueDate: string;
  amount: string;
}

export interface SplitPreview {
  firstPaymentDate: string;
  paymentsCount: number;
  paymentAmount: string;
  lastPaymentAmount: string;
  total: string;
  overpay: string;
  schedule: SplitScheduleItem[];
}

export interface SplitPurchasePayload {
  accountId: number;
  categoryId: number;
  amount: string;
  purchaseDate: string;
  termMonths: number;
  frequency?: SplitFrequency;
  firstPaymentDate?: string | null;
  comment?: string | null;
}

/** Статус платежа: paid — оплачен, overdue — просрочен, pending — ждёт оплаты. */
export type SplitPaymentStatus = "pending" | "paid" | "overdue";
/** early — оплачен раньше даты графика, scheduled — в срок или с опозданием. */
export type SplitPaidKind = "early" | "scheduled";

export interface SplitPayment {
  id: number;
  purchaseId: number;
  accountId: number;
  dueDate: string;
  amount: string;
  paid: boolean;
  paidDate: string | null;
  status: SplitPaymentStatus;
  paidKind: SplitPaidKind | null;
  transactionId: number | null;
}

export interface SplitPurchase {
  id: number;
  accountId: number;
  amount: string;
  purchaseDate: string;
  termMonths: number;
  frequency: SplitFrequency;
  firstPaymentDate: string;
  paymentAmount: string;
  status: "active" | "closed";
  transactionId: number | null;
  paidAmount: string;
  remainingAmount: string;
  paymentsPaid: number;
  paymentsTotal: number;
  /** Доля оплаченного, % (0..100). */
  progress: number;
  payments: SplitPayment[];
}

export interface SplitPayPayload {
  paymentIds: number[];
  /** Фактическая сумма платежа; не задана — плановая сумма выбранных строк. */
  amount?: string | null;
  fromAccountId?: number | null;
  paidDate?: string | null;
  comment?: string | null;
}

export interface SplitPrepayPayload {
  amount: string;
  strategy?: SplitStrategy;
  fromAccountId?: number | null;
  date?: string | null;
  comment?: string | null;
}

export interface SplitPayResult {
  transactionId: number | null;
  amount: string;
  /** Отклонение фактического платежа от плана (ушло в хвост графика). */
  deviation: string;
  purchase: SplitPurchase;
}

export interface SplitUpcomingItem {
  date: string;
  amount: string;
  count: number;
  isOverdue: boolean;
}

export interface SplitUpcoming {
  items: SplitUpcomingItem[];
  total: string;
}

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      search.set(key, String(value));
    }
  });
  const query = search.toString();
  return query ? `?${query}` : "";
}

// ---------- Счета ----------

export function getAccounts(includeArchived = false): Promise<Account[]> {
  return apiFetch<Account[]>(`/accounting/accounts${buildQuery({ includeArchived: includeArchived || undefined })}`);
}

export function createAccount(payload: AccountPayload): Promise<Account> {
  return apiFetch<Account>("/accounting/accounts", { method: "POST", body: JSON.stringify(payload) });
}

export function updateAccount(id: number, payload: AccountPayload): Promise<Account> {
  return apiFetch<Account>(`/accounting/accounts/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteAccount(id: number): Promise<void> {
  return apiFetch<void>(`/accounting/accounts/${id}`, { method: "DELETE" });
}

// ---------- Категории ----------

export function getCategories(kind?: Kind, includeArchived = false): Promise<Category[]> {
  const query = buildQuery({ kind, includeArchived: includeArchived || undefined });
  return apiFetch<Category[]>(`/accounting/categories${query}`);
}

export function createCategory(payload: CategoryPayload): Promise<Category> {
  return apiFetch<Category>("/accounting/categories", { method: "POST", body: JSON.stringify(payload) });
}

export function updateCategory(id: number, payload: CategoryPayload): Promise<Category> {
  return apiFetch<Category>(`/accounting/categories/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteCategory(id: number): Promise<void> {
  return apiFetch<void>(`/accounting/categories/${id}`, { method: "DELETE" });
}

// ---------- Операции ----------

export function getTransactions(filters: TransactionFilters = {}): Promise<TransactionList> {
  const query = buildQuery({
    dateFrom: filters.dateFrom,
    dateTo: filters.dateTo,
    kind: filters.kind,
    categoryId: filters.categoryId,
    accountId: filters.accountId,
    source: filters.source,
    q: filters.q,
    limit: filters.limit,
    offset: filters.offset,
  });
  return apiFetch<TransactionList>(`/accounting/transactions${query}`);
}

export function createTransaction(payload: TransactionPayload): Promise<Transaction> {
  return apiFetch<Transaction>("/accounting/transactions", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateTransaction(id: number, payload: TransactionPayload): Promise<Transaction> {
  return apiFetch<Transaction>(`/accounting/transactions/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function deleteTransaction(id: number): Promise<void> {
  return apiFetch<void>(`/accounting/transactions/${id}`, { method: "DELETE" });
}

export function createTransfer(payload: TransferPayload): Promise<Transaction> {
  return apiFetch<Transaction>("/accounting/transfers", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// ---------- Отчёты ----------

export function getReportSummary(dateFrom?: string, dateTo?: string): Promise<ReportSummary> {
  return apiFetch<ReportSummary>(`/accounting/reports/summary${buildQuery({ dateFrom, dateTo })}`);
}

export function getReportByCategory(
  kind: Kind,
  dateFrom?: string,
  dateTo?: string,
  options: CategoryReportOptions = {},
): Promise<CategoryReport> {
  const { level, rootId, includeChildren } = options;
  return apiFetch<CategoryReport>(
    `/accounting/reports/by-category${buildQuery({
      kind,
      dateFrom,
      dateTo,
      level,
      rootId: rootId ?? undefined,
      includeChildren,
    })}`,
  );
}

export function getReportMonthly(year: number): Promise<MonthlyReport> {
  return apiFetch<MonthlyReport>(`/accounting/reports/monthly${buildQuery({ year })}`);
}

export function getReportDaily(
  kind: Kind,
  dateFrom?: string,
  dateTo?: string,
): Promise<DailyReport> {
  return apiFetch<DailyReport>(`/accounting/reports/daily${buildQuery({ kind, dateFrom, dateTo })}`);
}

// ---------- Сплит ----------

export function previewSplit(payload: SplitPreviewInput): Promise<SplitPreview> {
  return apiFetch<SplitPreview>("/accounting/split/preview", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getSplitPurchases(accountId?: number): Promise<SplitPurchase[]> {
  return apiFetch<SplitPurchase[]>(`/accounting/split/purchases${buildQuery({ accountId })}`);
}

export function createSplitPurchase(payload: SplitPurchasePayload): Promise<SplitPurchase> {
  return apiFetch<SplitPurchase>("/accounting/split/purchases", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteSplitPurchase(id: number): Promise<void> {
  return apiFetch<void>(`/accounting/split/purchases/${id}`, { method: "DELETE" });
}

export function prepaySplitPurchase(
  id: number,
  payload: SplitPrepayPayload,
): Promise<SplitPayResult> {
  return apiFetch<SplitPayResult>(`/accounting/split/purchases/${id}/prepay`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function paySplitPayments(payload: SplitPayPayload): Promise<SplitPayResult> {
  return apiFetch<SplitPayResult>("/accounting/split/payments/pay", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getSplitUpcoming(accountId?: number, limit = 10): Promise<SplitUpcoming> {
  return apiFetch<SplitUpcoming>(`/accounting/split/upcoming${buildQuery({ accountId, limit })}`);
}

// ---------- Кредитная карта (грейс, выписка 8-е, платёж 1-е) ----------

/** Статус выписки/траты: paid — погашена, pending — ждёт платежа, burned — грейс сгорел. */
export type CreditCardStatus = "paid" | "pending" | "burned";

export interface CreditCardCharge {
  id: number;
  /** expense — покупка, transfer — перевод С карты. */
  kind: "expense" | "transfer";
  amount: string;
  occurredAt: string;
  comment: string | null;
  categoryId: number | null;
  categoryName: string | null;
  /** Счёт-получатель перевода С карты. */
  toAccountId: number | null;
  toAccountName: string | null;
  /** Выписка (8-е), в которую попадает трата. */
  statementDate: string;
  /** Дата платежа (1-е) — конец грейса. */
  paymentDueDate: string;
  /** Дней грейса от даты траты до даты платежа. */
  graceDays: number;
  status: CreditCardStatus;
  /** Попадает в текущий расчётный месяц (8–7). */
  inCurrentPeriod: boolean;
}

export interface CreditCardStatement {
  statementDate: string;
  paymentDueDate: string;
  charged: string;
  repaid: string;
  repaidOnTime: string;
  outstanding: string;
  status: CreditCardStatus;
}

export interface CreditCardDetail {
  account: Account;
  /** Начало текущего расчётного месяца (8-е). */
  periodStart: string;
  /** Конец текущего расчётного месяца (7-е). */
  periodEnd: string;
  /** Ближайшая выписка (8-е). */
  nextStatementDate: string;
  statements: CreditCardStatement[];
  charges: CreditCardCharge[];
  upcomingPayments: CreditCardStatement[];
  operations: Transaction[];
}

export function getCreditCardDetail(accountId: number, today?: string): Promise<CreditCardDetail> {
  return apiFetch<CreditCardDetail>(
    `/accounting/credit-card/${accountId}${buildQuery({ today })}`,
  );
}

// ---------- Кредит (аннуитет / дифференцированные платежи, график, досрочка) ----------

/** Статус строки графика: paid — оплачен, overdue — просрочен, pending — ждёт оплаты. */
export type CreditPaymentStatus = "pending" | "paid" | "overdue";
/** early — оплачен раньше даты графика, scheduled — в срок или позже. */
export type CreditPaidKind = "early" | "scheduled";

export interface CreditPreviewInput {
  /** Сумма кредита, ₽. */
  amount: string;
  /** Ставка, % годовых. */
  interestRate: string;
  termMonths: number;
  paymentType?: CreditPaymentType;
  firstPaymentDate?: string | null;
}

export interface CreditScheduleItem {
  /** Номер платежа (1..n). */
  index: number;
  dueDate: string;
  /** Платёж = основной долг + проценты. */
  amount: string;
  principal: string;
  interest: string;
  /** Остаток основного долга после платежа. */
  balanceAfter: string;
}

export interface CreditPreview {
  amount: string;
  interestRate: string;
  termMonths: number;
  paymentType: CreditPaymentType;
  firstPaymentDate: string;
  /** Платёж (аннуитет) или первый платёж (дифференцированный). */
  monthlyPayment: string;
  totalInterest: string;
  totalPayment: string;
  schedule: CreditScheduleItem[];
}

export interface CreditPayment {
  id: number;
  accountId: number;
  dueDate: string;
  amount: string;
  principal: string;
  interest: string;
  /** Остаток основного долга после платежа. */
  balanceAfter: string;
  paid: boolean;
  paidDate: string | null;
  /** Фактически уплаченная сумма (null — строка ещё не оплачена). */
  paidAmount: string | null;
  status: CreditPaymentStatus;
  paidKind: CreditPaidKind | null;
  /** Перевод на основной долг (source="credit_payment"). */
  transactionId: number | null;
  /** Расход на проценты (source="credit_interest"). */
  interestTransactionId: number | null;
}

export interface CreditPayPayload {
  paymentIds: number[];
  /** Фактическая сумма платежа; не задана — плановая сумма выбранных строк. */
  amount?: string | null;
  fromAccountId?: number | null;
  paidDate?: string | null;
  comment?: string | null;
}

export interface CreditPrepayPayload {
  amount: string;
  strategy?: CreditPrepayStrategy;
  fromAccountId?: number | null;
  paidDate?: string | null;
  comment?: string | null;
}

export interface CreditPayResult {
  transactionId: number;
  interestTransactionId: number | null;
  amount: string;
  principal: string;
  interest: string;
  /** Отклонение факта от плана: > 0 — переплата, < 0 — недоплата (0 у досрочки). */
  deviation: string;
  schedule: CreditPayment[];
}

export interface CreditUpcomingItem {
  date: string;
  amount: string;
  principal: string;
  interest: string;
  count: number;
  isOverdue: boolean;
}

export interface CreditUpcoming {
  items: CreditUpcomingItem[];
  total: string;
  totalInterest: string;
}

export interface CreditDetail {
  account: Account;
  schedule: CreditPayment[];
  upcomingPayments: CreditUpcomingItem[];
  operations: Transaction[];
}

export function previewCredit(payload: CreditPreviewInput): Promise<CreditPreview> {
  return apiFetch<CreditPreview>("/accounting/credit/preview", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getCreditDetail(accountId: number, today?: string): Promise<CreditDetail> {
  return apiFetch<CreditDetail>(`/accounting/credit/${accountId}${buildQuery({ today })}`);
}

export function payCredit(accountId: number, payload: CreditPayPayload): Promise<CreditPayResult> {
  return apiFetch<CreditPayResult>(`/accounting/credit/${accountId}/pay`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function prepayCredit(
  accountId: number,
  payload: CreditPrepayPayload,
): Promise<CreditPayResult> {
  return apiFetch<CreditPayResult>(`/accounting/credit/${accountId}/prepay`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getCreditUpcoming(accountId?: number, limit = 10): Promise<CreditUpcoming> {
  return apiFetch<CreditUpcoming>(`/accounting/credit/upcoming${buildQuery({ accountId, limit })}`);
}

// ---------- Бонусы / кэшбэк (Яндекс Пэй, Тинькофф) ----------

/** Бонусная программа карты. */
export type BonusProgram = "yandex_pay" | "tinkoff";
/** Тип записи истории баллов: начисление, списание или корректировка баланса. */
export type BonusTransactionType = "accrual" | "redemption" | "adjustment";

/** Бонусный счёт: параметры программы и срез текущего месяца. */
export interface BonusAccount {
  id: number;
  accountId: number;
  program: BonusProgram;
  pointsBalance: number;
  /** Стоимость балла, ₽ ("1.000"). */
  pointValue: string;
  /** Лимит начисления баллов в месяц. */
  monthlyLimit: number;
  level: string | null;
  accruedThisMonth: number;
  limitLeft: number;
  /** Выведено реверсивного кэшбэка за месяц, ₽. */
  redeemedRubThisMonth: string;
  reverseLimitLeft: string;
}

export interface BonusAccountPayload {
  accountId: number;
  program?: BonusProgram;
  pointValue?: string;
  monthlyLimit?: number;
  level?: string | null;
}

export interface BonusAccountUpdatePayload {
  program?: BonusProgram;
  pointValue?: string;
  monthlyLimit?: number;
  level?: string | null;
}

/**
 * Категория кэшбэка месяца со ставкой, % от суммы покупки.
 * Ставка наследуется вниз по дереву категорий (родитель → потомки); «Все
 * покупки» приходят отдельным полем `BonusDetail.baseRate`.
 */
export interface BonusCategory {
  id: number;
  categoryId: number;
  categoryName: string | null;
  categoryIcon: string | null;
  categoryColor: string | null;
  rate: string;
  month: number;
  year: number;
}

export interface BonusCategoryInput {
  categoryId: number;
  rate: string;
}

export interface BonusCategoriesPayload {
  month: number;
  year: number;
  categories: BonusCategoryInput[];
  /**
   * Базовая ставка «Все покупки», % (fallback для категорий без своей ставки;
   * не суммируется со ставкой категории). `null` — снять базовую ставку.
   */
  baseRate?: string | null;
}

/** Связка «MCC → категория» (гибридное определение категории кэшбэка). */
export interface CategoryMcc {
  id: number;
  categoryId: number;
  mcc: string;
}

export interface CategoryMccPayload {
  categoryId: number;
  mcc: string;
}

/** MCC-код, исключённый из начисления кэшбэка. */
export interface BonusExcludedMcc {
  id: number;
  mcc: string;
}

/** Запись истории баллов: начисление, списание или корректировка баланса. */
export interface BonusTransaction {
  id: number;
  bonusAccountId: number;
  transactionId: number | null;
  type: BonusTransactionType;
  /**
   * Количество баллов: для accrual/redemption всегда положительное (знак
   * задаёт type), для adjustment — знаковое (+N пополнить, −N списать).
   */
  points: number;
  rate: string | null;
  /** manual | import | bank_api | discount | reverse_cashback. */
  source: string | null;
  /** Комментарий записи (у корректировки — например, «Начальный баланс»). */
  comment: string | null;
  date: string;
  createdAt: string | null;
}

/** Оплата покупки баллами: деньги + баллы (скидка). */
export interface BonusSpendPayload {
  accountId: number;
  categoryId: number;
  /** Сумма деньгами, ₽ (может быть 0 — вся покупка баллами). */
  money: string;
  /** Сколько баллов списать. */
  points: number;
  occurredAt?: string | null;
  comment?: string | null;
  mcc?: string | null;
}

export interface BonusSpendResult {
  transaction: Transaction;
  bonusTransaction: BonusTransaction;
  /** Скидка в рублях, которую дали баллы. */
  rub: string;
  pointsBalance: number;
}

/** Ручная корректировка баланса баллов (начальный баланс / правка). */
export interface BonusAdjustPayload {
  /** +N — добавить, −N — списать; 0 недопустим. Лимит месяца не применяется. */
  points: number;
  comment?: string | null;
  /** Дата записи (YYYY-MM-DD); по умолчанию — сегодня. */
  date?: string | null;
}

export interface BonusAdjustResult {
  bonusTransaction: BonusTransaction;
  pointsBalance: number;
}

/** Реверсивный кэшбэк: вывод начисленного за покупку кэшбэка деньгами. */
export interface ReverseCashbackPayload {
  /** Покупка (расход на счёте с бонусной программой, не старше 30 дней). */
  transactionId: number;
  occurredAt?: string | null;
  comment?: string | null;
}

export interface ReverseCashbackResult {
  /** Доход с source="bonus_redemption". */
  transaction: Transaction;
  bonusTransaction: BonusTransaction;
  points: number;
  rub: string;
  pointsBalance: number;
}

/** Детали бонусной программы счёта: баланс, лимиты месяца, категории, история. */
export interface BonusDetail {
  accountId: number;
  program: BonusProgram;
  pointsBalance: number;
  pointValue: string;
  monthlyLimit: number;
  level: string | null;
  month: number;
  year: number;
  accruedThisMonth: number;
  limitLeft: number;
  redeemedRubThisMonth: string;
  reverseLimitLeft: string;
  categories: BonusCategory[];
  /** Базовая ставка «Все покупки» месяца, % (null — не задана). */
  baseRate: string | null;
  history: BonusTransaction[];
}

/** Привязка бонусной программы к счёту-карте. */
export function createBonusAccount(payload: BonusAccountPayload): Promise<BonusAccount> {
  return apiFetch<BonusAccount>("/accounting/bonus/accounts", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** Изменение параметров бонусной программы счёта. */
export function updateBonusAccount(
  accountId: number,
  payload: BonusAccountUpdatePayload,
): Promise<BonusAccount> {
  return apiFetch<BonusAccount>(`/accounting/bonus/accounts/${accountId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

/** Отвязка бонусной программы (запрещена, если уже были списания/вывод кэшбэка). */
export function deleteBonusAccount(accountId: number): Promise<void> {
  return apiFetch<void>(`/accounting/bonus/accounts/${accountId}`, { method: "DELETE" });
}

/** Детали программы счёта: баланс, лимиты месяца, категории, история баллов. */
export function getBonusDetail(accountId: number): Promise<BonusDetail> {
  return apiFetch<BonusDetail>(`/accounting/bonus/accounts/${accountId}`);
}

/** Категории кэшбэка счёта на месяц (по умолчанию — текущий). */
export function getBonusCategories(
  accountId: number,
  month?: number,
  year?: number,
): Promise<BonusCategory[]> {
  return apiFetch<BonusCategory[]>(
    `/accounting/bonus/accounts/${accountId}/categories${buildQuery({ month, year })}`,
  );
}

/** Задаёт категории кэшбэка на месяц (полностью заменяет прежние). */
export function setBonusCategories(
  accountId: number,
  payload: BonusCategoriesPayload,
): Promise<BonusCategory[]> {
  return apiFetch<BonusCategory[]>(`/accounting/bonus/accounts/${accountId}/categories`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

/** Оплата покупки баллами: деньги + баллы (скидка). */
export function spendBonus(accountId: number, payload: BonusSpendPayload): Promise<BonusSpendResult> {
  return apiFetch<BonusSpendResult>(`/accounting/bonus/accounts/${accountId}/spend`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** Ручная корректировка баланса баллов (начальный баланс / правка). */
export function adjustBonusBalance(
  accountId: number,
  payload: BonusAdjustPayload,
): Promise<BonusAdjustResult> {
  return apiFetch<BonusAdjustResult>(`/accounting/bonus/accounts/${accountId}/adjust`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** Реверсивный кэшбэк: вывод начисленного за покупку кэшбэка деньгами. */
export function reverseCashback(payload: ReverseCashbackPayload): Promise<ReverseCashbackResult> {
  return apiFetch<ReverseCashbackResult>("/accounting/bonus/reverse-cashback", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** Связки «MCC → категория» пользователя. */
export function getCategoryMcc(): Promise<CategoryMcc[]> {
  return apiFetch<CategoryMcc[]>("/accounting/bonus/category-mcc");
}

/** Привязка MCC к категории (для MCC с маппингом — смена категории). */
export function setCategoryMcc(payload: CategoryMccPayload): Promise<CategoryMcc> {
  return apiFetch<CategoryMcc>("/accounting/bonus/category-mcc", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/** Удаление связки MCC → категория. */
export function deleteCategoryMcc(mcc: string): Promise<void> {
  return apiFetch<void>(`/accounting/bonus/category-mcc/${encodeURIComponent(mcc)}`, {
    method: "DELETE",
  });
}

/** MCC-коды, исключённые из начисления кэшбэка. */
export function getExcludedMcc(): Promise<BonusExcludedMcc[]> {
  return apiFetch<BonusExcludedMcc[]>("/accounting/bonus/excluded-mcc");
}

/** Добавление MCC в список исключений из кэшбэка. */
export function addExcludedMcc(mcc: string): Promise<BonusExcludedMcc> {
  return apiFetch<BonusExcludedMcc>("/accounting/bonus/excluded-mcc", {
    method: "POST",
    body: JSON.stringify({ mcc }),
  });
}

/** Удаление MCC из списка исключений. */
export function deleteExcludedMcc(mcc: string): Promise<void> {
  return apiFetch<void>(`/accounting/bonus/excluded-mcc/${encodeURIComponent(mcc)}`, {
    method: "DELETE",
  });
}
