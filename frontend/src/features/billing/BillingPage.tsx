import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import { useAuth } from "../auth/AuthContext";
import { apiRequest } from "../../lib/api";
import { useBillingBenefits } from "./useBillingBenefits";
import type { BenefitQuote } from "../memberships/benefitTypes";
import { useFinancialCommand } from "./useFinancialCommand";
import { InvoiceCorrections, DailyClose, DepositRefund, type DepositReceipt } from "./FinancialControls";

type View = "POS" | "PAYMENT" | "RECEIPT" | "HISTORY" | "PAYMENTS";
type Branch = { id: string; name: string; currency_code: string; timezone?: string };
type Service = {
  id: string;
  service_id?: string;
  service_name: string;
  service_code: string;
  category_name: string;
  price: string;
  duration_minutes: number;
};
type Product = {
  id: string;
  product_code: string;
  name: string;
  unit_of_measure: string;
  price: string;
  quantity_on_hand: string;
};
type Staff = { id: string; name: string };
type Context = {
  policy?: {default_tax_rate_percent:string;allow_credit_sales:boolean};
  branches: Branch[];
  branch_id: string | null;
  currency_code: string;
  services: Service[];
  products: Product[];
  employees: Staff[];
};
type Customer = {
  id: string;
  first_name: string;
  last_name?: string | null;
  display_name?: string | null;
  phone?: string | null;
  status: string;
};
type CustomerAccountSummary = {
  customer_id: string;
  branch_id: string;
  customer_name: string;
  phone: string | null;
  deposit_receipts?: DepositReceipt[];
  outstanding_balance: string;
  deposit_balance: string;
  open_invoices: {
    id: string;
    invoice_number: string;
    balance_due: string;
    created_at: string | null;
  }[];
};
type Payment = {
  id: string;
  amount: string;
  method: string;
  reference: string | null;
  received_at: string | null;
};
type InvoiceLine = {
  id: string;
  service_name: string;
  quantity: number;
  unit_price: string;
  line_total: string;
  discount_amount?: string;
  notes?: string | null;
};
type Invoice = {
  id: string;
  invoice_number: string;
  branch_id: string;
  customer_name: string;
  currency_code: string;
  subtotal: string;
  prepaid_amount?: string;
  discount_amount?: string;
  tax_amount?: string;
  balance_carried_amount?: string;
  transferred_amount?: string;
  total_amount: string;
  credited_amount?: string;
  credited_tax_amount?: string;
  effective_total?: string;
  paid_amount: string;
  balance_due: string;
  status: string;
  created_at: string | null;
  lines: InvoiceLine[];
  payments: Payment[];
  benefit_purchase?: {account_id:string;kind:string;status:string;started_on?:string|null};
};
type AppointmentCheckout = {
  appointment_id: string;
  appointment_number: string;
  branch_id: string;
  customer_id: string;
  customer_name: string;
  already_invoiced: boolean;
  invoice_id: string | null;
  services: {
    appointment_service_id: string;
    branch_service_id: string;
    service_id?: string;
    service_name: string;
    quantity: number;
    unit_price: string;
  }[];
};
type CartSettings = {
  price: string;
  discountType: "NONE" | "FIXED" | "PERCENT";
  discountValue: string;
  employeeId: string;
  notes: string;
};
type BillLine = {
  id: string;
  branchServiceId?: string;
  service_id?: string;
  itemName: string;
  price: string;
  duration_minutes?: number;
  quantity_on_hand?: string;
  quantity: number;
  setting: CartSettings;
  gross: number;
  discount: number;
  total: number;
  product: boolean;
  fixed: boolean;
};
type Tender = { id: string; amount: string; method: string; reference: string };
const input =
  "mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-800 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100";
const button =
  "inline-flex items-center justify-center rounded-xl bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-800 disabled:cursor-not-allowed disabled:opacity-50";
const secondary =
  "inline-flex items-center justify-center rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50";
const methods = ["CASH", "CARD", "UPI", "BANK_TRANSFER", "OTHER"];
const money = (value: string | number, currency: string) =>
  new Intl.NumberFormat(undefined, { style: "currency", currency }).format(
    Number(value) || 0,
  );
const cents = (n: number) => Math.round((n + Number.EPSILON) * 100) / 100;

export default function BillingPage({
  initialView = "POS",
  initialAppointmentId, initialBranchId, initialInvoiceId, initialBenefitQuote, onClosePurchase,
  allows,
}: {
  initialView?: View;
  initialAppointmentId?: string | null;
  initialBranchId?: string; initialInvoiceId?: string;
  initialBenefitQuote?: BenefitQuote; onClosePurchase?: () => void;
  allows: (code: string, branchId: string) => boolean;
}) {
  const { session } = useAuth();
  const token = session?.access_token ?? "";
  const command = useFinancialCommand(token, session?.organization_id + "." + session?.user_id);
  const [financialRevision, setFinancialRevision] = useState(0);
  const [depositMode, setDepositMode] = useState<"RECEIPT" | "CORRECTION">("RECEIPT");
  const [depositMethod, setDepositMethod] = useState("CASH");
  const [depositReference, setDepositReference] = useState("");
  const [moneyReceipt, setMoneyReceipt] = useState<{amount:string;currency_code:string;method?:string;reference?:string;id:string} | null>(null);
  const [view, setView] = useState<View>(initialBenefitQuote ? "PAYMENT" : initialView);
  const [context, setContext] = useState<Context | null>(null);
  const [branchId, setBranchId] = useState(initialBenefitQuote?.branch_id || initialBranchId || "");
  const [customerId, setCustomerId] = useState(initialBenefitQuote?.customer_id || "");
  const [purchaseQuote,setPurchaseQuote]=useState(initialBenefitQuote);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [customerQuery, setCustomerQuery] = useState("");
  const [customerResults, setCustomerResults] = useState<Customer[]>([]);
  const [customerSearching, setCustomerSearching] = useState(false);
  const [customerSummary, setCustomerSummary] =
    useState<CustomerAccountSummary | null>(null);
  const [carryForwardBalance, setCarryForwardBalance] = useState(false);
  const [depositToApply, setDepositToApply] = useState("0");
  const [depositAdjustmentAmount, setDepositAdjustmentAmount] = useState("");
  const [depositAdjustmentReason, setDepositAdjustmentReason] = useState("");
  const [services, setServices] = useState<Record<string, number>>({});
  const [products, setProducts] = useState<Record<string, number>>({});
  const [settings, setSettings] = useState<Record<string, CartSettings>>({});
  const [discountType, setDiscountType] = useState<
    "NONE" | "FIXED" | "PERCENT"
  >("NONE");
  const [discountValue, setDiscountValue] = useState("0");
  const [taxRate, setTaxRate] = useState("0");
  const [search, setSearch] = useState("");
  const serviceSearchRef = useRef<HTMLInputElement>(null);
  const customerSearchRef = useRef<HTMLInputElement>(null);
  const [activeResultIndex, setActiveResultIndex] = useState(0);
  const [tenders, setTenders] = useState<Tender[]>([]);
  const [draftTender, setDraftTender] = useState({
    amount: "",
    method: "CASH",
    reference: "",
  });
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [selectedId, setSelectedId] = useState(initialInvoiceId || "");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [checkout, setCheckout] = useState<AppointmentCheckout | null>(null);
  const [receiptInvoice, setReceiptInvoice] = useState<Invoice | null>(null);
  const [collectAmount, setCollectAmount] = useState("");
  const [collectMethod, setCollectMethod] = useState("CASH");
  const [collectReference, setCollectReference] = useState("");

  const loadContext = useCallback(
    async (selectedBranch?: string) => {
      const query = selectedBranch
        ? `?branch_id=${encodeURIComponent(selectedBranch)}`
        : "";
      const result = await apiRequest<Context>(`/billing/context${query}`, {
        token,
      });
      setContext(result);
      setTaxRate(result.policy?.default_tax_rate_percent || "0");
      setBranchId(result.branch_id || "");
      return result;
    },
    [token],
  );
  const latestInvoiceLoad = useRef(0);
  const loadInvoices = useCallback(async () => {
    const request = ++latestInvoiceLoad.current;
    const q = branchId
      ? `?branch_id=${encodeURIComponent(branchId)}&limit=100`
      : "?limit=100";
    const rows = await apiRequest<Invoice[]>(`/billing/invoices${q}`, { token });
    if (initialInvoiceId && branchId === initialBranchId && !rows.some(item => item.id === initialInvoiceId)) {
      const target = await apiRequest<Invoice>(`/billing/invoices/${initialInvoiceId}`, { token });
      if (target.branch_id === branchId) rows.unshift(target);
    }
    if (request === latestInvoiceLoad.current) setInvoices(rows);
  }, [token, branchId, initialInvoiceId, initialBranchId]);

  useEffect(() => {
    let active = true;
    apiRequest<Context>(initialBranchId ? `/billing/context?branch_id=${encodeURIComponent(initialBranchId)}` : "/billing/context", { token })
      .then(async (ctx) => {
        if (!active) return;
        setContext(ctx);
        setTaxRate(ctx.policy?.default_tax_rate_percent || "0");
        setBranchId(ctx.branch_id || "");
        if (initialAppointmentId) {
          const visit = await apiRequest<AppointmentCheckout>(
            `/billing/appointments/${initialAppointmentId}/checkout-context`,
            { token },
          );
          if (!active) return;
          if (visit.already_invoiced) {
            setView("HISTORY");
            setSelectedId(visit.invoice_id || "");
          } else {
            const branchContext = await apiRequest<Context>(
              `/billing/context?branch_id=${encodeURIComponent(visit.branch_id)}`,
              { token },
            );
            if (!active) return;
            setContext(branchContext);
            setTaxRate(branchContext.policy?.default_tax_rate_percent || "0");
            setBranchId(visit.branch_id);
            setCustomerId(visit.customer_id);
            setCheckout(visit);
          }
        }
      })
      .catch((e: Error) => {
        if (active) setError(e.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [token, initialAppointmentId, initialBranchId]);
  useEffect(() => {
    let active = true;
    setInvoices([]);
    if (view === "HISTORY" || view === "PAYMENTS")
      void loadInvoices().catch((e: Error) => { if (active) setError(e.message); });
    return () => { active = false; latestInvoiceLoad.current++; };
  }, [view, loadInvoices]);
  useEffect(() => {
    if (customerId || customerQuery.trim().length < 2 || !token) {
      setCustomerResults([]);
      setCustomerSearching(false);
      return;
    }
    let active = true;
    const timer = window.setTimeout(() => {
      setCustomerSearching(true);
      apiRequest<Customer[]>(
        `/customers?q=${encodeURIComponent(customerQuery.trim())}&status=ACTIVE&limit=20`,
        { token },
      )
        .then((rows) => {
          if (active) {
            setCustomerResults(rows);
            setCustomerSearching(false);
          }
        })
        .catch((e: Error) => {
          if (active) {
            setCustomerSearching(false);
            setError(e.message);
          }
        });
    }, 250);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [customerId, customerQuery, token]);
  useEffect(() => {
    if (
      !customerId ||
      !branchId ||
      !token ||
      (view !== "POS" && view !== "PAYMENT" && view !== "PAYMENTS")
    ) {
      setCustomerSummary(null);
      return;
    }
    let active = true;
    apiRequest<CustomerAccountSummary>(
      `/billing/customers/${customerId}/account-summary?branch_id=${encodeURIComponent(branchId)}`,
      { token },
    )
      .then((summary) => {
        if (active) setCustomerSummary(summary);
      })
      .catch((e: Error) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [customerId, branchId, token, view, financialRevision]);

  const normalizedSearch = search.trim().toLocaleLowerCase();
  const availableServices = useMemo(
    () =>
      (context?.services ?? []).filter(
        (item) =>
          !normalizedSearch ||
          [item.service_name, item.service_code, item.category_name].some(
            (value) => value.toLocaleLowerCase().includes(normalizedSearch),
          ),
      ),
    [context, normalizedSearch],
  );
  const availableProducts = useMemo(
    () =>
      (context?.products ?? []).filter(
        (item) =>
          !normalizedSearch ||
          item.name.toLocaleLowerCase().includes(normalizedSearch) ||
          item.product_code.toLocaleLowerCase().includes(normalizedSearch),
      ),
    [context, normalizedSearch],
  );
  const catalogResults = useMemo(
    () =>
      [
        ...(checkout
          ? []
          : availableServices.map((item) => ({
              key: `service-${item.id}`,
              type: "SERVICE" as const,
              id: item.id,
              name: item.service_name,
              meta: `${item.service_code} · ${item.category_name} · ${item.duration_minutes} min`,
              price: item.price,
              disabled: false,
            }))),
        ...availableProducts.map((item) => ({
          key: `product-${item.id}`,
          type: "PRODUCT" as const,
          id: item.id,
          name: item.name,
          meta: `${item.product_code} · Retail · ${Math.floor(Number(item.quantity_on_hand))} available`,
          price: item.price,
          disabled: Number(item.quantity_on_hand) <= (products[item.id] || 0),
        })),
      ].slice(0, 10),
    [availableServices, availableProducts, products, checkout],
  );
  function setting(id: string, base: string): CartSettings {
    return (
      settings[id] ?? {
        price: base,
        discountType: "NONE",
        discountValue: "0",
        employeeId: "",
        notes: "",
      }
    );
  }
  function setSetting(id: string, base: string, patch: Partial<CartSettings>) {

    setSettings((current) => ({
      ...current,
      [id]: { ...setting(id, base), ...patch },
    }));
  }
  const serviceLines = checkout
    ? checkout.services.map((item) => {
        const row = {
          price: item.unit_price,
          discountType: "NONE" as const,
          discountValue: "0",
          employeeId: "",
          notes: "",
        };
        const gross = Number(item.unit_price) * item.quantity;
        return {
          id: item.appointment_service_id,
          branchServiceId: item.branch_service_id,
          service_id: item.service_id,
          itemName: item.service_name,
          price: item.unit_price,
          duration_minutes: 0,
          quantity: item.quantity,
          setting: row,
          gross,
          discount: 0,
          total: gross,
          product: false as const,
          fixed: true,
        };
      })
    : (context?.services ?? [])
        .filter((item) => services[item.id])
        .map((item) => {
          const row = setting(item.id, item.price);
          const gross = Number(row.price || 0) * services[item.id];
          const off =
            row.discountType === "PERCENT"
              ? (gross * Math.min(100, Number(row.discountValue) || 0)) / 100
              : row.discountType === "FIXED"
                ? Math.min(gross, Number(row.discountValue) || 0)
                : 0;
          return {
            ...item,
            branchServiceId: item.id,
            itemName: item.service_name,
            quantity: services[item.id],
            setting: row,
            gross,
            discount: cents(off),
            total: cents(gross - off),
            product: false as const,
            fixed: false,
          };
        });
  const productLines = (context?.products ?? [])
    .filter((item) => products[item.id])
    .map((item) => {
      const row = setting(item.id, item.price);
      const gross = Number(row.price || 0) * products[item.id];
      const off =
        row.discountType === "PERCENT"
          ? (gross * Math.min(100, Number(row.discountValue) || 0)) / 100
          : row.discountType === "FIXED"
            ? Math.min(gross, Number(row.discountValue) || 0)
            : 0;
      return {
        ...item,
        itemName: item.name,
        quantity: products[item.id],
        setting: row,
        gross,
        discount: cents(off),
        total: cents(gross - off),
        product: true as const,
        fixed: false,
      };
    });
  const draftItems = {
    branch_id:branchId, customer_id:customerId || null, appointment_id:checkout?.appointment_id || null,
    discount_type:discountType, discount_value:discountValue, tax_rate_percent:taxRate,
    lines:serviceLines.map(line=>({
      branch_service_id:line.branchServiceId, appointment_service_id:line.fixed?line.id:null,quantity:line.quantity,
      ...(line.fixed?{}:{unit_price:line.setting.price,discount_type:line.setting.discountType,
        discount_value:line.setting.discountValue,employee_id:line.setting.employeeId||null,notes:line.setting.notes||null})
    })),
    product_lines:productLines.map(line=>({product_id:line.id,quantity:line.quantity,unit_price:line.setting.price,
      discount_type:line.setting.discountType,discount_value:line.setting.discountValue,notes:line.setting.notes||null}))
  };
  const benefits=useBillingBenefits(token,branchId,customerId,!purchaseQuote && allows("MEMBERSHIP_REDEEM",branchId),draftItems);
  const prepaid=Number(benefits.preview?.prepaid_amount||0);
  const subtotal = purchaseQuote ? Number(purchaseQuote.subtotal) : cents(
    [...serviceLines, ...productLines].reduce((n, line) => n + line.gross, 0),
  );
  const itemDiscount = cents(
    [...serviceLines, ...productLines].reduce(
      (n, line) => n + line.discount,
      0,
    ),
  );
  const remaining = Math.max(0, subtotal - itemDiscount);
  const billDiscount = cents(
    discountType === "PERCENT"
      ? (remaining * Math.min(100, Number(discountValue) || 0)) / 100
      : discountType === "FIXED"
        ? Math.min(remaining, Number(discountValue) || 0)
        : 0,
  );
  const discountAmount = purchaseQuote ? 0 : benefits.preview ? Number(benefits.preview.discount_amount) : cents(itemDiscount + billDiscount);
  const taxAmount = purchaseQuote ? Number(purchaseQuote.tax_amount) : benefits.preview ? Number(benefits.preview.tax_amount) : cents(
    (Math.max(0, subtotal - discountAmount) *
      Math.min(100, Number(taxRate) || 0)) /
      100,
  );
  const total = purchaseQuote ? Number(purchaseQuote.total_amount) : benefits.preview ? Number(benefits.preview.total_amount) : cents(subtotal - prepaid - discountAmount + taxAmount);
  const balanceCarried = carryForwardBalance
    ? Number(customerSummary?.outstanding_balance || 0)
    : 0;
  const depositApplied = Math.max(0, Number(depositToApply) || 0);
  const grandTotal = cents(total + balanceCarried);
  const invalidItemDiscount = [...serviceLines, ...productLines].some((line) =>
    line.setting.discountType === "PERCENT"
      ? Number(line.setting.discountValue) > 100
      : line.setting.discountType === "FIXED" &&
        Number(line.setting.discountValue) > line.gross,
  );
  const invalidBillDiscount =
    discountType === "PERCENT"
      ? Number(discountValue) > 100
      : discountType === "FIXED" && Number(discountValue) > remaining;
  const invalidFinancialInput =
    invalidItemDiscount || invalidBillDiscount || Number(taxRate) > 100;
  const invalidAccountPayment =
    depositApplied > Number(customerSummary?.deposit_balance || 0) ||
    (carryForwardBalance && !customerSummary);
  const received = cents(
    tenders.reduce((n, item) => n + (Number(item.amount) || 0), 0) +
      depositApplied,
  );
  const currency = context?.currency_code ?? "INR";
  const selectedInvoice = invoices.find((invoice) => invoice.id === selectedId);

  function addService(item: Service) {

    setServices((current) => ({
      ...current,
      [item.id]: (current[item.id] || 0) + 1,
    }));
    if (!settings[item.id])
      setSettings((current) => ({
        ...current,
        [item.id]: {
          price: item.price,
          discountType: "NONE",
          discountValue: "0",
          employeeId: "",
          notes: "",
        },
      }));
  }
  function addProduct(item: Product) {

    setProducts((current) => ({
      ...current,
      [item.id]: Math.min(
        Math.floor(Number(item.quantity_on_hand)),
        (current[item.id] || 0) + 1,
      ),
    }));
    if (!settings[item.id])
      setSettings((current) => ({
        ...current,
        [item.id]: {
          price: item.price,
          discountType: "NONE",
          discountValue: "0",
          employeeId: "",
          notes: "",
        },
      }));
  }
  function addTender() {
    if (draftTender.method !== "CASH" && !draftTender.reference.trim()) return;
    const amount = Number(draftTender.amount);
    const available =
      grandTotal -
      depositApplied -
      tenders.reduce((sum, row) => sum + (Number(row.amount) || 0), 0);
    if (!Number.isFinite(amount) || amount <= 0 || amount > available) return;

    setTenders((rows) => [
      ...rows,
      { id: crypto.randomUUID(), ...draftTender, amount: amount.toFixed(2) },
    ]);
    setDraftTender({ amount: "", method: "CASH", reference: "" });
  }
  function pickCatalogResult(result: (typeof catalogResults)[number]) {
    if (result.disabled) return;
    const item =
      result.type === "SERVICE"
        ? context?.services.find((row) => row.id === result.id)
        : context?.products.find((row) => row.id === result.id);
    if (item)
      result.type === "SERVICE"
        ? addService(item as Service)
        : addProduct(item as Product);
    setSearch("");
    setActiveResultIndex(0);
    serviceSearchRef.current?.focus();
  }
  function handleCatalogKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown" && catalogResults.length) {
      event.preventDefault();
      setActiveResultIndex((index) => (index + 1) % catalogResults.length);
    } else if (event.key === "ArrowUp" && catalogResults.length) {
      event.preventDefault();
      setActiveResultIndex(
        (index) => (index - 1 + catalogResults.length) % catalogResults.length,
      );
    } else if (event.key === "Enter" && catalogResults.length) {
      event.preventDefault();
      pickCatalogResult(catalogResults[activeResultIndex] || catalogResults[0]);
    } else if (event.key === "Escape") {
      setSearch("");
      setActiveResultIndex(0);
    }
  }
  useEffect(() => {
    const onShortcut = (event: globalThis.KeyboardEvent) => {
      if (
        event.key === "F2" ||
        ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k")
      ) {
        event.preventDefault();
        serviceSearchRef.current?.focus();
      } else if (event.key === "F3") {
        event.preventDefault();
        customerSearchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onShortcut);
    return () => window.removeEventListener("keydown", onShortcut);
  }, []);
  async function changeBranch(id: string) {
    setError("");
    setServices({});
    setProducts({});
    setSettings({});
    setDiscountType("NONE");
    setDiscountValue("0");
    setTaxRate(context?.policy?.default_tax_rate_percent || "0");
    setCustomerId("");
    setCustomerQuery("");
    setCustomerSummary(null);
    setCarryForwardBalance(false);
    setDepositToApply("0");

    try {
      await loadContext(id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to change branch");
    }
  }

  async function submitBill(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const payload = {
        branch_id: branchId,
        customer_id: customerId || null,
        discount_type: discountType,
        discount_value: discountValue,
        tax_rate_percent: taxRate,
        carry_forward_balance: carryForwardBalance,
        balance_invoice_ids: carryForwardBalance ? customerSummary?.open_invoices.map(i=>i.id) : [],
        expected_carried_balance: carryForwardBalance ? customerSummary?.outstanding_balance : "0",
        deposit_amount: depositApplied,
        ...benefits.payload,
        ...(purchaseQuote ? {lines:[],product_lines:[],appointment_id:null,
          discount_type:"NONE",discount_value:"0",tax_rate_percent:purchaseQuote.billing_policy.default_tax_rate_percent,
          carry_forward_balance:false,balance_invoice_ids:[],expected_carried_balance:"0",
          benefit_purchase:{plan_id:purchaseQuote.plan_id,plan_version_id:purchaseQuote.plan_version_id,quote_hash:purchaseQuote.quote_hash}} : {}),
        payments: tenders
          .filter((row) => Number(row.amount) > 0)
          .map((row) => ({
            amount: row.amount,
            method: row.method,
            reference: row.reference || null,
          })),
      };
      const invoice = await command.execute<Invoice>("/billing/invoices", payload, "Create invoice");
      setMoneyReceipt(null);
      setReceiptInvoice(invoice);
      benefits.clear();
      setCheckout(null);
      setServices({});
      setProducts({});
      setSettings({});
      setDiscountType("NONE");
      setDiscountValue("0");
      setTaxRate(context?.policy?.default_tax_rate_percent || "0");
      setCarryForwardBalance(false);
      setDepositToApply("0");

      setTenders([]);
      setDraftTender({ amount: "", method: "CASH", reference: "" });
      setNotice(`Invoice ${invoice.invoice_number} created.`);
      setCustomerQuery(
        customerId
          ? customers.find((row) => row.id === customerId)?.display_name || ""
          : "",
      );
      if (customerId)
        setCustomerSummary((current) =>
          current
            ? {
                ...current,
                outstanding_balance: cents(
                  Math.max(
                    0,
                    Number(current.outstanding_balance) - balanceCarried,
                  ),
                ).toFixed(2),
                deposit_balance: cents(
                  Math.max(0, Number(current.deposit_balance) - depositApplied),
                ).toFixed(2),
                open_invoices: carryForwardBalance ? [] : current.open_invoices,
              }
            : current,
        );
      setView("RECEIPT");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to create bill");
    } finally {
      setBusy(false);
    }
  }

  async function adjustDeposit(event?: FormEvent) {
    event?.preventDefault();
    if (!customerId || !branchId) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const receipt = await command.execute<{amount:string;currency_code:string;method:string;reference:string;id:string}>(
        `/billing/customers/${customerId}/deposits/${depositMode === "RECEIPT" ? "receipts" : "adjustment"}?branch_id=${encodeURIComponent(branchId)}`,
        depositMode === "RECEIPT" ? {amount:depositAdjustmentAmount,method:depositMethod,reference:depositReference || null}
          : {amount:depositAdjustmentAmount,reason:depositAdjustmentReason},
        depositMode === "RECEIPT" ? "Receive deposit" : "Correct deposit",
      );
      setMoneyReceipt(receipt);
      const summary = await apiRequest<CustomerAccountSummary>(
        `/billing/customers/${customerId}/account-summary?branch_id=${encodeURIComponent(branchId)}`,
        { token },
      );
      setCustomerSummary(summary);
      setDepositAdjustmentAmount("");
      setDepositAdjustmentReason("");
      setNotice(depositMode === "RECEIPT" ? "Deposit received." : "Deposit corrected.");
    } catch (e) {
      setError(
        e instanceof Error
          ? e.message
          : "Unable to adjust the customer deposit",
      );
    } finally {
      setBusy(false);
    }
  }

  async function collectPayment(event: FormEvent) {
    event.preventDefault();
    if (!selectedInvoice) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const receipt = await command.execute<{amount:string;currency_code:string;method:string;reference:string;id:string}>(
        `/billing/invoices/${selectedInvoice.id}/payments`,
        {amount:collectAmount, method:collectMethod, reference:collectReference || null}, "Collect balance");
      setMoneyReceipt(receipt);
      setCollectAmount("");
      setCollectReference("");
      await loadInvoices();
      setNotice("Payment recorded.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to record payment");
    } finally {
      setBusy(false);
    }
  }

  function renderCartRow(line: BillLine) {
    return (
      <tr
        key={`${line.product ? "product" : "service"}-${line.id}`}
        className="border-t border-slate-100 align-top"
      >
        <td className="min-w-40 px-3 py-3">
          <strong className="block text-sm text-slate-900">
            {line.itemName}
          </strong>
          <span className="text-xs text-slate-500">
            {line.product
              ? "Retail"
              : line.fixed
                ? `Appointment ${checkout?.appointment_number ?? ""}`
                : `${line.duration_minutes ?? 0} min`}
          </span>
          {!line.product && allows("MEMBERSHIP_REDEEM",branchId) && customerId && <div className="mt-2">
            <select aria-label={line.itemName+" package"} className="max-w-64 rounded-lg border p-1.5 text-xs"
              value={benefits.packages[line.id]?.id||""}
              onChange={e=>{
                const selected=benefits.accounts.find(a=>a.id===e.target.value);
                const count=selected?.components.find(c=>c.service_id===line.service_id)?.remaining_quantity||line.quantity;
                benefits.choosePackage(line.id,e.target.value,Math.min(line.quantity,count));
              }}>
              <option value="">No package coverage</option>
              {benefits.accounts.filter(a=>a.kind==="PACKAGE"&&a.status==="ACTIVE"&&a.eligible_here&&a.components.some(c=>c.service_id===line.service_id&&c.remaining_quantity>0)).map(a=><option key={a.id} value={a.id}>{a.plan_name} · {a.components.find(c=>c.service_id===line.service_id)?.remaining_quantity} left</option>)}
            </select>
            {benefits.packages[line.id] && <label className="mt-1 flex items-center gap-1 text-xs">Covered qty
              <input aria-label={line.itemName+" covered quantity"} type="number" min="1" max={line.quantity} step="1"
                className="w-16 rounded border p-1" value={benefits.packages[line.id].quantity}
                onChange={e=>benefits.choosePackage(line.id,benefits.packages[line.id].id,Number(e.target.value))}/>
            </label>}
          </div>}
        </td>
        <td className="min-w-36 px-2 py-3">
          {line.product ? (
            <span className="text-xs text-slate-400">—</span>
          ) : (
            <select
              aria-label={`${line.itemName} staff`}
              className={input}
              disabled={line.fixed}
              value={line.setting.employeeId}
              onChange={(event) =>
                setSetting(line.id, line.price, {
                  employeeId: event.target.value,
                })
              }
            >
              <option value="">Unassigned</option>
              {(context?.employees || []).map((employee) => (
                <option key={employee.id} value={employee.id}>
                  {employee.name}
                </option>
              ))}
            </select>
          )}
        </td>
        <td className="w-20 px-2 py-3">
          <input
            aria-label={`${line.itemName} quantity`}
            className={`${input} min-w-16`}
            type="number"
            min="1"
            max={line.product ? Math.floor(Number(line.quantity_on_hand)) : 99}
            value={line.quantity}
            disabled={line.fixed}
            onChange={(event) => {
              const quantity = Math.max(1, Number(event.target.value) || 1);

              (line.product ? setProducts : setServices)((rows) => ({
                ...rows,
                [line.id]: quantity,
              }));
            }}
          />
        </td>
        <td className="w-32 px-2 py-3">
          <input
            aria-label={`${line.itemName} price`}
            className={input}
            type="number"
            min="0"
            step="0.01"
            value={line.setting.price}
            disabled={line.fixed || !allows("BILLING_PRICE_OVERRIDE", branchId)}
            onChange={(event) =>
              setSetting(line.id, line.price, { price: event.target.value })
            }
          />
        </td>
        <td className="min-w-52 px-2 py-3">
          <div className="grid grid-cols-[1fr_1fr] gap-1">
            <select
              aria-label={`${line.itemName} discount type`}
              className={input}
              disabled={line.fixed || !allows("BILLING_DISCOUNT", branchId)}
              value={line.setting.discountType}
              onChange={(event) =>
                setSetting(line.id, line.price, {
                  discountType: event.target
                    .value as CartSettings["discountType"],
                })
              }
            >
              <option value="NONE">None</option>
              <option value="FIXED">Amount</option>
              <option value="PERCENT">Percent</option>
            </select>
            <input
              aria-label={`${line.itemName} discount value`}
              className={input}
              type="number"
              min="0"
              max={line.setting.discountType === "PERCENT" ? 100 : undefined}
              step="0.01"
              value={line.setting.discountValue}
              disabled={line.fixed || !allows("BILLING_DISCOUNT", branchId) || line.setting.discountType === "NONE"}
              onChange={(event) =>
                setSetting(line.id, line.price, {
                  discountValue: event.target.value,
                })
              }
            />
          </div>
        </td>
        <td className="min-w-40 px-2 py-3">
          <input
            aria-label={`${line.itemName} notes`}
            className={input}
            maxLength={500}
            value={line.setting.notes}
            disabled={line.fixed}
            onChange={(event) =>
              setSetting(line.id, line.price, { notes: event.target.value })
            }
            placeholder="Notes"
          />
        </td>
        <td className="whitespace-nowrap px-3 py-3 text-right text-sm font-bold">
          {money(benefits.preview?.lines.find(x=>line.product?x.product_id===line.id:line.fixed?x.appointment_service_id===line.id:x.branch_service_id===line.branchServiceId)?.line_total ?? line.total, currency)}
        </td>
        <td className="px-2 py-3">
          {!line.fixed && (
            <button
              type="button"
              className={secondary}
              aria-label={`Remove ${line.itemName}`}
              onClick={() => {

                (line.product ? setProducts : setServices)((rows) => {
                  const next = { ...rows };
                  delete next[line.id];
                  return next;
                });
              }}
            >
              Remove
            </button>
          )}
        </td>
      </tr>
    );
  }

  const selectedCustomer = customers.find((row) => row.id === customerId);
  const customerName =
    selectedCustomer?.display_name ||
    [selectedCustomer?.first_name, selectedCustomer?.last_name]
      .filter(Boolean)
      .join(" ") ||
    customerSummary?.customer_name ||
    checkout?.customer_name ||
    "Walk-in customer";
  const customerPhone =
    selectedCustomer?.phone || customerSummary?.phone || "—";
  const canProceed = Boolean(
    branchId &&
    (purchaseQuote || serviceLines.length ||
      productLines.length ||
      (carryForwardBalance && balanceCarried > 0)) &&
    !invalidFinancialInput && !benefits.blocked,
  );
  const paymentBlocked =
    busy || !canProceed || invalidAccountPayment || received > grandTotal ||
    (context?.policy?.allow_credit_sales === false && received < grandTotal);

  function clearForNextBill() {
    setError("");
    setNotice("");
    setReceiptInvoice(null);
    setCheckout(null);
    setCustomerId("");
    setCustomerQuery("");
    setCustomerSummary(null);
    setCarryForwardBalance(false);
    setDepositToApply("0");
    setServices({});
    setProducts({});
    setSettings({});
    setDiscountType("NONE");
    setDiscountValue("0");
    setTaxRate(context?.policy?.default_tax_rate_percent || "0");
    setSearch("");

    setTenders([]);
    setDraftTender({ amount: "", method: "CASH", reference: "" });
    setPurchaseQuote(undefined);
    benefits.clear();
    setView("POS");
  }

  async function refreshFinancialViews() {
    setFinancialRevision(value=>value+1);setMoneyReceipt(null);
    if (view === "HISTORY" || view === "PAYMENTS") await loadInvoices();
  }

  async function retryFinancialRequest() {
    setBusy(true); setError("");
    try {
      const {command: recovered, result} = await command.retry<Invoice & {amount:string;currency_code:string;method:string;reference:string;id:string}>();
      if (recovered.path === "/billing/invoices") {
        setReceiptInvoice(result); setView("RECEIPT"); setCheckout(null);
        setServices({}); setProducts({}); setSettings({}); setTenders([]);
      } else {
        if (result.amount !== undefined) setMoneyReceipt(result);
        setFinancialRevision(value=>value+1); setNotice("Original transaction confirmed.");
        if (view === "HISTORY" || view === "PAYMENTS") await loadInvoices();
      }
    } catch (e) { setError(e instanceof Error ? e.message : "Unable to resolve transaction"); }
    finally { setBusy(false); }
  }

  return (
    <main className="space-y-5">
      {command.pending && <section role="alert" className="rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm">
        <p className="font-semibold">Confirm pending transaction: {command.pending.label}</p>
        <p className="mt-1">The result is not confirmed. Retry to retrieve or complete the same transaction before starting another.</p>
        <button type="button" className={secondary + " mt-2"} disabled={busy} onClick={()=>void retryFinancialRequest()}>Retry pending transaction</button>
      </section>}
      <fieldset disabled={busy || Boolean(command.pending)} className="min-w-0 space-y-5">
      <header className="flex flex-wrap items-center justify-between gap-x-5 gap-y-2">
        <div className="flex min-w-0 basis-full flex-wrap items-baseline gap-x-3 sm:basis-auto sm:flex-1">
          <h2 className="shrink-0 text-2xl font-bold text-slate-900">
            {view === "POS"
              ? "New bill / POS"
              : view === "PAYMENT"
                ? "Payment"
                : view === "RECEIPT"
                  ? "Receipt"
                  : view === "PAYMENTS"
                    ? "Payments & balances"
                    : "Invoices & sales history"}
          </h2>
          <p className="min-w-0 text-sm text-slate-500">
            {view === "POS"
              ? "Build the bill, then proceed to payment."
              : view === "PAYMENT"
                ? "Review the total and choose how the customer will pay."
                : view === "RECEIPT"
                  ? "Bill completed. Print or start the next bill."
                  : view === "PAYMENTS"
                    ? "Review open balances and collect payments."
                    : "Review invoices and itemized sales history."}
          </p>
        </div>
        {view !== "RECEIPT" && (
          <div className="flex w-full shrink-0 items-center gap-2 sm:w-auto">
            <label className="text-sm font-medium" htmlFor="billing-branch">
              Branch
            </label>
            <select
              id="billing-branch"
              className="min-w-0 flex-1 rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-800 sm:w-56 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
              value={branchId}
              disabled={Boolean(checkout) || Boolean(purchaseQuote) || view === "PAYMENT"}
              onChange={(event) => void changeBranch(event.target.value)}
            >
              {context?.branches.map((branch) => (
                <option key={branch.id} value={branch.id}>
                  {branch.name}
                </option>
              ))}
            </select>
          </div>
        )}
      </header>
      {error && (
        <p
          role="alert"
          className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800"
        >
          {error}
        </p>
      )}
      {view === "PAYMENT" && context?.policy?.allow_credit_sales === false && <p className="rounded-lg bg-indigo-50 p-3 text-sm">This branch requires full payment. Cover the total using tender and available deposits before completing the bill.</p>}
      {notice && view !== "RECEIPT" && (
        <p
          role="status"
          className="rounded-xl bg-emerald-50 p-3 text-sm text-emerald-800"
        >
          {notice}
        </p>
      )}
      {moneyReceipt && <section className="billing-receipt rounded-xl border bg-white p-4">
        <h3 className="font-semibold">Recorded transaction</h3>
        <p>{money(moneyReceipt.amount, moneyReceipt.currency_code)} · {moneyReceipt.method || "Balance correction"}</p>
        <p className="text-sm">{moneyReceipt.reference || ""}</p>
        <p className="text-xs text-slate-500">Receipt ID: {moneyReceipt.id}</p>
        <button type="button" className={secondary} onClick={()=>window.print()}>Print receipt</button>
        <button type="button" className={secondary} onClick={()=>setMoneyReceipt(null)}>Dismiss</button>
      </section>}
      {loading ? (
        <p className="rounded-xl bg-white p-8 text-slate-500">
          Loading billing workspace…
        </p>
      ) : view === "RECEIPT" && receiptInvoice ? (
        <section className="billing-receipt mx-auto w-full max-w-xl rounded-2xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
          <div className="text-center">
            <p className="text-xs font-bold uppercase tracking-widest text-indigo-700">
              Beauty+
            </p>
            <h3 className="mt-2 text-2xl font-bold">Invoice &amp; payment record</h3>
            <p className="mt-1 text-sm text-slate-500">
              {receiptInvoice.invoice_number}
            </p>
            <p className="text-sm text-slate-500">
              {receiptInvoice.created_at
                ? new Date(receiptInvoice.created_at).toLocaleString()
                : ""}
            </p>
          </div>
          <div className="my-5 flex justify-between border-y py-4 text-sm">
            <span>{receiptInvoice.customer_name}</span>
            <strong>{receiptInvoice.status.replace("_", " ")}</strong>
          </div>
          {receiptInvoice.benefit_purchase && <p className="mb-4 rounded-xl bg-indigo-50 p-3 text-sm">
            {receiptInvoice.benefit_purchase.started_on ? "Benefit activated from "+receiptInvoice.benefit_purchase.started_on : "Activation pending the purchased funding requirement. This receipt does not confirm active benefits."}
          </p>}
          <div className="space-y-3">
            {receiptInvoice.lines.map((line) => (
              <div key={line.id} className="flex justify-between gap-4 text-sm">
                <span>
                  {line.service_name} × {line.quantity}
                </span>
                <span>
                  {money(line.line_total, receiptInvoice.currency_code)}
                </span>
              </div>
            ))}
          </div>
          <div className="mt-5 space-y-2 border-t pt-4 text-sm">
            <div className="flex justify-between">
              <span>Subtotal</span>
              <span>
                {money(receiptInvoice.subtotal, receiptInvoice.currency_code)}
              </span>
            </div>
            {Number(receiptInvoice.prepaid_amount||0)>0 && <div className="flex justify-between"><span>Prepaid package coverage</span><span>{money(receiptInvoice.prepaid_amount||"0",receiptInvoice.currency_code)}</span></div>}
            <div className="flex justify-between"><span>Discounts</span><span>{money(receiptInvoice.discount_amount || "0", receiptInvoice.currency_code)}</span></div>
            <div className="flex justify-between"><span>Tax</span><span>{money(receiptInvoice.tax_amount || "0", receiptInvoice.currency_code)}</span></div>
            {receiptInvoice.payments.map(payment=><div key={payment.id} className="flex justify-between text-sm">
              <span>{payment.method} {payment.reference || ""}</span><span>{money(payment.amount,receiptInvoice.currency_code)}</span>
            </div>)}
            {Number(receiptInvoice.balance_carried_amount || 0) > 0 && (
              <div className="flex justify-between">
                <span>Previous balance</span>
                <span>
                  {money(
                    receiptInvoice.balance_carried_amount || "0",
                    receiptInvoice.currency_code,
                  )}
                </span>
              </div>
            )}
            <div className="flex justify-between text-lg font-bold">
              <span>Total</span>
              <span>
                {money(
                  receiptInvoice.total_amount,
                  receiptInvoice.currency_code,
                )}
              </span>
            </div>
            <div className="flex justify-between">
              <span>Paid</span>
              <span>
                {money(
                  receiptInvoice.paid_amount,
                  receiptInvoice.currency_code,
                )}
              </span>
            </div>
            <div className="flex justify-between font-semibold">
              <span>Balance due</span>
              <span>
                {money(
                  receiptInvoice.balance_due,
                  receiptInvoice.currency_code,
                )}
              </span>
            </div>
          </div>
          <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-between">
            <button
              type="button"
              className={secondary}
              onClick={clearForNextBill}
            >
              New bill
            </button>
            <button
              type="button"
              className={button}
              onClick={() => window.print()}
            >
              Print receipt
            </button>
          </div>
        </section>
      ) : view === "PAYMENT" ? (
        <form
          onSubmit={submitBill}
          className="mx-auto grid w-full max-w-6xl gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(340px,.75fr)]"
        >
          <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 sm:p-6">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-xs font-bold uppercase tracking-wide text-indigo-700">
                  Step 2 of 2
                </p>
                <h3 className="mt-1 text-lg font-bold">Payment methods</h3>
              </div>
              <button
                type="button"
                className={secondary}
                onClick={() => purchaseQuote && onClosePurchase ? onClosePurchase() : setView("POS")}
              >
                {purchaseQuote ? "← Back to benefits" : "← Back to bill"}
              </button>
            </div>
            {customerId && (
              <div className="rounded-xl bg-slate-50 p-4">
                <div className="flex justify-between text-sm">
                  <span>Available deposit</span>
                  <strong>
                    {money(customerSummary?.deposit_balance || "0", currency)}
                  </strong>
                </div>
                {Number(customerSummary?.deposit_balance || 0) > 0 && (
                  <label className="mt-3 block text-sm">
                    Apply deposit
                    <input
                      className={input}
                      type="number"
                      min="0"
                      max={customerSummary?.deposit_balance}
                      step="0.01"
                      value={depositToApply}
                      onChange={(event) => {

                        setDepositToApply(event.target.value);
                      }}
                    />
                  </label>
                )}
                <div className="mt-3 border-t pt-3">
                  <p className="text-sm font-semibold">Loyalty points</p>
                  <p className="mt-1 text-xs text-slate-500">
                    Redemption becomes available when loyalty is configured.
                  </p>
                </div>
                <details className="mt-3 border-t pt-3">
                  <summary className="cursor-pointer text-sm font-semibold text-indigo-700">Receive a deposit</summary>
                  <div className="mt-3 grid gap-2 sm:grid-cols-2">
                    {allows("BILLING_DEPOSIT_CORRECT", branchId) && <label className="text-xs">Operation
                      <select className={input} value={depositMode} onChange={e=>setDepositMode(e.target.value as typeof depositMode)}>
                        <option value="RECEIPT">Receive deposit</option><option value="CORRECTION">Correct balance</option>
                      </select></label>}
                    <label className="text-xs">{depositMode === "RECEIPT" ? "Amount received" : "Correction amount (+/−)"}
                      <input className={input} type="number" step="0.01" min={depositMode === "RECEIPT" ? "0.01" : undefined}
                        value={depositAdjustmentAmount} onChange={e=>setDepositAdjustmentAmount(e.target.value)}/></label>
                    {depositMode === "RECEIPT" ? <>
                      <label className="text-xs">Deposit method<select className={input} value={depositMethod} onChange={e=>setDepositMethod(e.target.value)}>
                        {methods.map(m=><option key={m}>{m}</option>)}</select></label>
                      <label className="text-xs">Deposit reference<input className={input} value={depositReference} maxLength={100}
                        onChange={e=>setDepositReference(e.target.value)}/></label>
                    </> : <label className="text-xs">Correction reason<input className={input} value={depositAdjustmentReason} maxLength={250}
                      onChange={e=>setDepositAdjustmentReason(e.target.value)}/></label>}
                    <button type="button" className={secondary} disabled={busy || !Number(depositAdjustmentAmount) ||
                      (depositMode === "RECEIPT" ? Number(depositAdjustmentAmount) <= 0 || (depositMethod !== "CASH" && !depositReference.trim())
                        : depositAdjustmentReason.trim().length < 3)}
                      onClick={()=>void adjustDeposit()}>{depositMode === "RECEIPT" ? "Record deposit receipt" : "Save correction"}</button>
                  </div>
                </details>
              </div>
            )}
            <div>
              <h4 className="mb-2 font-semibold">Add payment method</h4>
              <div className="grid items-end gap-2 rounded-xl bg-slate-50 p-3 sm:grid-cols-[minmax(0,.8fr)_minmax(0,1fr)_minmax(0,1.3fr)_auto]">
                <label className="text-xs font-medium">
                  Method
                  <select
                    className={input}
                    value={draftTender.method}
                    onChange={(event) =>
                      setDraftTender((row) => ({
                        ...row,
                        method: event.target.value,
                      }))
                    }
                  >
                    {methods.map((method) => (
                      <option key={method}>{method.replace("_", " ")}</option>
                    ))}
                  </select>
                </label>
                <label className="text-xs font-medium">
                  Amount
                  <input
                    className={input}
                    type="number"
                    min="0.01"
                    max={Math.max(
                      0,
                      grandTotal -
                        depositApplied -
                        tenders.reduce(
                          (sum, row) => sum + (Number(row.amount) || 0),
                          0,
                        ),
                    )}
                    step="0.01"
                    value={draftTender.amount}
                    onChange={(event) =>
                      setDraftTender((row) => ({
                        ...row,
                        amount: event.target.value,
                      }))
                    }
                  />
                </label>
                <label className="text-xs font-medium">
                  Reference
                  <input
                    className={input}
                    maxLength={100}
                    placeholder={draftTender.method === "CASH" ? "Optional" : "Transaction reference required"}
                    value={draftTender.reference}
                    onChange={(event) =>
                      setDraftTender((row) => ({
                        ...row,
                        reference: event.target.value,
                      }))
                    }
                  />
                </label>
                <button
                  type="button"
                  className={`${button} whitespace-nowrap`}
                  disabled={
                    tenders.length >= 10 || (draftTender.method !== "CASH" && !draftTender.reference.trim()) ||
                    Number(draftTender.amount) <= 0 ||
                    Number(draftTender.amount) >
                      grandTotal -
                        depositApplied -
                        tenders.reduce(
                          (sum, row) => sum + (Number(row.amount) || 0),
                          0,
                        )
                  }
                  onClick={addTender}
                >
                  ＋ Add
                </button>
              </div>
            </div>
            <div className="overflow-x-auto rounded-xl border border-slate-200">
              <table className="w-full min-w-[520px] text-left text-sm">
                <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-3 py-3">Method</th>
                    <th className="px-3 py-3 text-right">Amount</th>
                    <th className="px-3 py-3">Reference</th>
                    <th className="px-3 py-3"></th>
                  </tr>
                </thead>
                <tbody>
                  {tenders.map((row, index) => (
                    <tr key={row.id} className="border-t border-slate-100">
                      <td className="px-3 py-3">
                        {row.method.replace("_", " ")}
                      </td>
                      <td className="px-3 py-3 text-right font-semibold">
                        {money(row.amount, currency)}
                      </td>
                      <td className="px-3 py-3 text-slate-500">
                        {row.reference || "—"}
                      </td>
                      <td className="px-3 py-3 text-right">
                        <button
                          type="button"
                          className="text-sm font-semibold text-rose-700"
                          aria-label={`Remove payment ${index + 1}`}
                          onClick={() => {

                            setTenders((rows) =>
                              rows.filter((item) => item.id !== row.id),
                            );
                          }}
                        >
                          Remove
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {tenders.length === 0 && (
                <p className="p-4 text-center text-sm text-slate-500">
                  No payments added yet. You can complete the bill as unpaid.
                </p>
              )}
            </div>
            {received > grandTotal && (
              <p role="alert" className="text-sm text-rose-700">
                Payment cannot exceed the amount due.
              </p>
            )}
            {invalidAccountPayment && (
              <p role="alert" className="text-sm text-rose-700">
                Deposit exceeds the available balance or customer account is
                loading.
              </p>
            )}
          </section>
          <aside className="h-fit space-y-4 rounded-2xl border border-slate-200 bg-white p-5 sm:sticky sm:top-4">
            <div>
              <p className="text-xs font-bold uppercase tracking-wide text-indigo-700">
                Bill summary
              </p>
              <h3 className="mt-1 truncate text-lg font-bold">
                {customerName}
              </h3>
              <p className="text-sm text-slate-500">
                {purchaseQuote ? 1 : serviceLines.length + productLines.length} items ·{" "}
                {
                  context?.branches.find((branch) => branch.id === branchId)
                    ?.name
                }
              </p>
            </div>
            {purchaseQuote && <div className="rounded-xl bg-indigo-50 p-3 text-sm">
              <strong>{purchaseQuote.definition.name}</strong><p>{purchaseQuote.definition.validity_days} days · {purchaseQuote.definition.kind === "MEMBERSHIP" ? purchaseQuote.definition.discount_percent+"% on services" : "Prepaid service visits"}</p>
              <p className="mt-1 text-xs">Activation follows the reviewed purchase policy. An unpaid membership is not confirmed.</p>
            </div>}
            <div className="space-y-2 border-y py-4 text-sm">
              {prepaid > 0 && <div className="flex justify-between text-indigo-800"><span>Package coverage</span><strong>− {money(prepaid,currency)}</strong></div>}
              <div className="flex justify-between">
                <span>Subtotal</span>
                <strong>{money(subtotal, currency)}</strong>
              </div>
              <div className="flex justify-between">
                <span>Discount</span>
                <strong>− {money(discountAmount, currency)}</strong>
              </div>
              <div className="flex justify-between">
                <span>Tax</span>
                <strong>{money(taxAmount, currency)}</strong>
              </div>
              {balanceCarried > 0 && (
                <div className="flex justify-between">
                  <span>Previous balance</span>
                  <strong>{money(balanceCarried, currency)}</strong>
                </div>
              )}
              <div className="flex justify-between border-t pt-3 text-lg font-bold">
                <span>Total due</span>
                <span>{money(grandTotal, currency)}</span>
              </div>
              {depositApplied > 0 && (
                <div className="flex justify-between text-emerald-800">
                  <span>Deposit</span>
                  <strong>− {money(depositApplied, currency)}</strong>
                </div>
              )}
              <div className="flex justify-between font-semibold">
                <span>To collect</span>
                <span>{money(grandTotal - depositApplied, currency)}</span>
              </div>
              <div className="flex justify-between text-slate-500">
                <span>Cash/card tender</span>
                <span>
                  {money(
                    tenders.reduce(
                      (n, row) => n + (Number(row.amount) || 0),
                      0,
                    ),
                    currency,
                  )}
                </span>
              </div>
            </div>
            <button
              className={`${button} w-full py-3`}
              disabled={paymentBlocked}
            >
              {busy ? "Completing…" : "Complete bill"}
            </button>
            <p className="text-center text-xs text-slate-500">
              A receipt is ready to print after completion.
            </p>
          </aside>
        </form>
      ) : view === "POS" ? (
        <div className="space-y-4">
          <section className="overflow-visible rounded-2xl border border-slate-200 bg-white p-4 sm:p-5">
            <div className="relative">
              {!customerId && (
                <>
                  <label className="sr-only" htmlFor="billing-customer-search">
                    Find a customer
                  </label>
                  <input
                    ref={customerSearchRef}
                    id="billing-customer-search"
                    className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
                    autoComplete="off"
                    placeholder="Find customer by name or mobile · F3"
                    value={customerQuery}
                    disabled={Boolean(checkout)}
                    onChange={(event) => setCustomerQuery(event.target.value)}
                  />{" "}
                </>
              )}
              {!customerId && customerQuery.trim().length >= 2 && (
                <div className="absolute z-30 mt-1 max-h-64 w-full overflow-y-auto rounded-xl border border-slate-200 bg-white shadow-lg">
                  {customerSearching ? (
                    <p className="p-4 text-sm text-slate-500">
                      Searching customers…
                    </p>
                  ) : (
                    customerResults.map((customer) => (
                      <button
                        key={customer.id}
                        type="button"
                        className="block w-full border-b border-slate-100 px-4 py-3 text-left last:border-0 hover:bg-indigo-50"
                        onClick={() => {

                          setCustomers((rows) => [
                            customer,
                            ...rows.filter((row) => row.id !== customer.id),
                          ]);
                          setCustomerId(customer.id);
                          setCustomerQuery("");
                          setCustomerResults([]);
                        }}
                      >
                        <strong className="block text-sm">
                          {customer.display_name ||
                            `${customer.first_name} ${customer.last_name || ""}`.trim()}
                        </strong>
                        <span className="text-xs text-slate-500">
                          {customer.phone || "No mobile on file"}
                        </span>
                      </button>
                    ))
                  )}
                  {!customerSearching && customerResults.length === 0 && (
                    <p className="p-4 text-sm text-slate-500">
                      No matching active customers.
                    </p>
                  )}
                </div>
              )}
            </div>
            <div className="mt-3 overflow-x-auto">
              <div className="grid min-w-[900px] grid-cols-6 gap-2">
                <div className="rounded-lg bg-slate-50 px-3 py-2">
                  <p className="text-[11px] font-semibold uppercase text-slate-500">
                    Customer
                  </p>
                  <div className="mt-1 flex items-center gap-2">
                    {customerId && !checkout && (
                      <button
                        type="button"
                        className="shrink-0 rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px] font-semibold text-indigo-700 hover:bg-indigo-50"
                        onClick={() => {
                          setCustomerId("");
                          setCustomerSummary(null);
                          setCustomerQuery("");
                          setCarryForwardBalance(false);
                          setDepositToApply("0");
                          customerSearchRef.current?.focus();
                        }}
                      >
                        Change
                      </button>
                    )}
                    <p className="truncate text-sm font-semibold text-slate-900">
                      {customerName}
                    </p>
                  </div>
                </div>
                <div className="rounded-lg bg-slate-50 px-3 py-2">
                  <p className="text-[11px] font-semibold uppercase text-slate-500">
                    Mobile
                  </p>
                  <p className="mt-1 truncate text-sm font-semibold text-slate-900">
                    {customerPhone}
                  </p>
                </div>
                <div className="rounded-lg bg-slate-50 px-3 py-2">
                  <p className="text-[11px] font-semibold uppercase text-slate-500">
                    Membership
                  </p>
                  <p className="mt-1 truncate text-sm font-semibold text-slate-600">
                    {benefits.accounts.find(a=>a.id===benefits.member)?.plan_name || (benefits.accounts.some(a=>a.kind==="MEMBERSHIP"&&a.status==="ACTIVE")?"Available":"—")}
                  </p>
                </div>
                <div className="rounded-lg bg-amber-50 px-3 py-2">
                  <p className="text-[11px] font-semibold uppercase text-amber-800">
                    Outstanding
                  </p>
                  <p className="mt-1 truncate text-sm font-bold text-amber-950">
                    {customerId
                      ? money(
                          customerSummary?.outstanding_balance || "0",
                          currency,
                        )
                      : "—"}
                  </p>
                  {customerId &&
                    Number(customerSummary?.outstanding_balance || 0) > 0 && (
                      <label className="mt-1 flex items-center gap-1 text-[11px] font-medium text-amber-900">
                        <input
                          type="checkbox"
                          checked={carryForwardBalance}
                          onChange={(event) => {

                            setCarryForwardBalance(event.target.checked);
                          }}
                        />{" "}
                        Add to bill
                      </label>
                    )}
                </div>
                <div className="rounded-lg bg-emerald-50 px-3 py-2">
                  <p className="text-[11px] font-semibold uppercase text-emerald-800">
                    Deposit / wallet
                  </p>
                  <p className="mt-1 truncate text-sm font-bold text-emerald-950">
                    {customerId
                      ? money(customerSummary?.deposit_balance || "0", currency)
                      : "—"}
                  </p>
                </div>
                <div className="rounded-lg bg-slate-50 px-3 py-2">
                  <p className="text-[11px] font-semibold uppercase text-slate-500">
                    Loyalty points
                  </p>
                  <p className="mt-1 truncate text-sm font-semibold text-slate-600">
                    —
                  </p>
                </div>
              </div>
            </div>
            {customerId && customerSummary?.open_invoices.length ? (
              <details className="mt-3 text-xs text-slate-500">
                <summary className="cursor-pointer">
                  View {customerSummary.open_invoices.length} open invoice
                  {customerSummary.open_invoices.length === 1 ? "" : "s"}
                </summary>
                <p className="mt-2">
                  {customerSummary.open_invoices
                    .map(
                      (invoice) =>
                        `${invoice.invoice_number}: ${money(invoice.balance_due, currency)}`,
                    )
                    .join(" · ")}
                </p>
              </details>
            ) : null}
          </section>
          <section className="relative rounded-2xl border border-slate-200 bg-white p-3 sm:p-4">
            <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
              <label
                htmlFor="billing-service-search"
                className="shrink-0 text-sm font-semibold text-slate-800"
              >
                {checkout ? "Add retail product" : "Service selection"}
              </label>
              <div className="relative min-w-0 flex-1">
                <input
                  ref={serviceSearchRef}
                  id="billing-service-search"
                  className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-base outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
                  role="combobox"
                  aria-expanded={Boolean(search && catalogResults.length)}
                  aria-controls="billing-catalog-results"
                  aria-activedescendant={
                    catalogResults[activeResultIndex]
                      ? `catalog-${catalogResults[activeResultIndex].key}`
                      : undefined
                  }
                  aria-autocomplete="list"
                  placeholder="Search by name, code or category · F2"
                  value={search}
                  onChange={(event) => {
                    setSearch(event.target.value);
                    setActiveResultIndex(0);
                  }}
                  onKeyDown={handleCatalogKeyDown}
                />
                {search && (
                  <button
                    type="button"
                    className="absolute right-3 top-1/2 -translate-y-1/2 rounded-lg px-2 py-1 text-sm text-slate-500 hover:bg-slate-100"
                    onClick={() => {
                      setSearch("");
                      serviceSearchRef.current?.focus();
                    }}
                  >
                    Clear
                  </button>
                )}
                {search && (
                  <div
                    id="billing-catalog-results"
                    role="listbox"
                    className="absolute z-20 mt-1 max-h-80 w-full overflow-y-auto rounded-xl border border-slate-200 bg-white shadow-xl"
                  >
                    {catalogResults.map((result, index) => (
                      <button
                        id={`catalog-${result.key}`}
                        key={result.key}
                        type="button"
                        role="option"
                        aria-selected={index === activeResultIndex}
                        disabled={result.disabled}
                        className={`flex w-full items-center justify-between gap-3 border-b border-slate-100 px-4 py-3 text-left last:border-0 disabled:opacity-40 ${index === activeResultIndex ? "bg-indigo-50" : "hover:bg-slate-50"}`}
                        onMouseEnter={() => setActiveResultIndex(index)}
                        onClick={() => pickCatalogResult(result)}
                      >
                        <span className="min-w-0">
                          <strong className="block truncate text-sm">
                            {result.name}
                          </strong>
                          <span className="block truncate text-xs text-slate-500">
                            {result.meta}
                          </span>
                        </span>
                        <span className="shrink-0 text-sm font-bold text-indigo-800">
                          {money(result.price, currency)}{" "}
                          <span aria-hidden="true">＋</span>
                        </span>
                      </button>
                    ))}
                    {catalogResults.length === 0 && (
                      <p className="p-4 text-sm text-slate-500">
                        No matching services or products.
                      </p>
                    )}
                    <p className="border-t bg-slate-50 px-4 py-2 text-[11px] text-slate-500">
                      ↑ ↓ to move · Enter to add · Esc to clear
                    </p>
                  </div>
                )}
              </div>
            </div>
            {checkout && (
              <p className="mt-2 text-xs text-slate-500">
                Completed appointment services are already in the bill and
                cannot be changed here.
              </p>
            )}
          </section>
          {customerId && allows("MEMBERSHIP_REDEEM",branchId) && <section className="rounded-xl border bg-white p-3">
            <div className="flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-2 text-sm font-medium">Membership
                <select aria-label="Apply membership" className={input} value={benefits.member} onChange={e=>benefits.chooseMember(e.target.value)}>
                  <option value="">No membership discount</option>
                  {benefits.accounts.filter(a=>a.kind==="MEMBERSHIP"&&a.status==="ACTIVE"&&a.eligible_here).map(a=><option key={a.id} value={a.id}>{a.plan_name} · {a.discount_percent}% · Expires {a.expires_on}</option>)}
                </select>
              </label>
              <span className="text-xs text-slate-500">Choose prepaid visits within each service row.</span>
              <button type="button" className={secondary} onClick={benefits.refresh}>Refresh benefits</button>
              {benefits.total>benefits.accounts.length && <button type="button" className={secondary} onClick={benefits.more} disabled={benefits.loading}>Load more benefits</button>}
            </div>
            {benefits.loading && <p role="status" className="mt-2 text-sm">Loading customer benefits…</p>}
            {benefits.loadError && <p role="alert" className="mt-2 text-sm text-rose-700">{benefits.loadError}</p>}
            {benefits.blocked && <p role={benefits.error?"alert":"status"} className="mt-2 text-sm text-amber-800">{benefits.error||"Reviewing benefit totals…"}</p>}
            {prepaid>0 && <p className="mt-2 text-sm font-semibold text-indigo-800">Package coverage: {money(prepaid,currency)}</p>}
          </section>}
          <section className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 sm:p-5">
            <div>
              <h3 className="text-lg font-bold">Billing items</h3>
              <p className="text-sm text-slate-500">
                Edit quantities, prices, discounts, staff and notes in the grid.
              </p>
            </div>
            <div className="max-h-[min(48vh,520px)] min-h-[140px] overflow-auto rounded-xl border border-slate-200">
              <table className="w-full min-w-[1000px] text-left text-sm">
                <thead className="sticky top-0 z-10 bg-slate-50 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-3 py-3">Item</th>
                    <th className="px-2 py-3">Staff</th>
                    <th className="px-2 py-3">Qty</th>
                    <th className="px-2 py-3">Price</th>
                    <th className="px-2 py-3">Discount</th>
                    <th className="px-2 py-3">Notes</th>
                    <th className="px-3 py-3 text-right">Total</th>
                    <th className="px-2 py-3"></th>
                  </tr>
                </thead>
                <tbody>
                  {[...serviceLines, ...productLines].map((line) =>
                    renderCartRow(line),
                  )}
                </tbody>
              </table>
              {serviceLines.length + productLines.length === 0 && (
                <p className="p-8 text-center text-sm text-slate-500">
                  Search above and press Enter to add the first item.
                </p>
              )}
            </div>
          </section>
          <section className="rounded-2xl border border-slate-200 bg-white p-3 sm:p-4">
            <details className="mt-3">
              <summary className="cursor-pointer text-xs font-semibold text-indigo-700">
                Bill discount &amp; tax settings
              </summary>
              <div className="mt-3 grid gap-3 sm:grid-cols-3">
                <label className="text-xs font-semibold">
                  Discount
                  <select
                    className={input}
                    value={discountType}
                    disabled={!allows("BILLING_DISCOUNT", branchId)}
                    onChange={(event) => {

                      setDiscountType(
                        event.target.value as typeof discountType,
                      );
                    }}
                  >
                    <option value="NONE">None</option>
                    <option value="FIXED">Fixed amount</option>
                    <option value="PERCENT">Percentage</option>
                  </select>
                </label>
                <label className="text-xs font-semibold">
                  Value
                  <input
                    className={input}
                    type="number"
                    min="0"
                    max={discountType === "PERCENT" ? 100 : undefined}
                    step="0.01"
                    value={discountValue}
                    disabled={!allows("BILLING_DISCOUNT", branchId) || discountType === "NONE"}
                    onChange={(event) => {

                      setDiscountValue(event.target.value);
                    }}
                  />
                </label>
                <label className="text-xs font-semibold">
                  Tax rate (%)
                  <input
                    className={input}
                    type="number"
                    min="0"
                    max="100"
                    step="0.01"
                    value={taxRate}
                    disabled={!allows("BILLING_TAX_OVERRIDE", branchId)}
                    onChange={(event) => {

                      setTaxRate(event.target.value);
                    }}
                  />
                </label>
              </div>
            </details>
            {invalidFinancialInput && (
              <p role="alert" className="mt-2 text-sm text-rose-700">
                Discount and tax values are outside the allowed range.
              </p>
            )}
            <p className="mt-2 text-xs text-slate-500">
              F2 search items · F3 find customer · Ctrl/⌘+K search items
            </p>
          </section>
          <section className="sticky bottom-0 z-20 rounded-2xl border border-slate-200 bg-white/95 p-3 shadow-[0_-8px_24px_rgba(15,23,42,.1)] backdrop-blur sm:p-4">
            <div className="grid grid-cols-4 items-center gap-x-3 gap-y-2 sm:grid-cols-4 xl:grid-cols-[repeat(5,minmax(0,1fr))_auto]">
              <div className="text-xs text-slate-500">
                Subtotal
                <strong className="mt-1 block text-sm text-slate-900">
                  {money(subtotal, currency)}
                </strong>
              </div>
              <div className="text-xs text-slate-500">
                Discount
                <strong className="mt-1 block text-sm text-slate-900">
                  − {money(discountAmount, currency)}
                </strong>
              </div>
              <div className="text-xs text-slate-500">
                Tax
                <strong className="mt-1 block text-sm text-slate-900">
                  {money(taxAmount, currency)}
                </strong>
              </div>
              {balanceCarried > 0 && (
                <div className="text-xs text-slate-500">
                  Previous balance
                  <strong className="mt-1 block text-sm text-slate-900">
                    {money(balanceCarried, currency)}
                  </strong>
                </div>
              )}
              <div className="text-xs text-slate-500">
                Total
                <strong className="mt-1 block text-base font-bold text-slate-900">
                  {money(grandTotal, currency)}
                </strong>
              </div>
              <button
                type="button"
                className={`${button} col-span-4 py-3 sm:col-span-4 xl:col-span-1`}
                disabled={!canProceed}
                onClick={() => setView("PAYMENT")}
              >
                Proceed to Payment →
              </button>
            </div>
          </section>
        </div>
      ) : (
        <section className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(300px,.8fr)]">
          <div className="overflow-hidden rounded-2xl border bg-white">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[600px] text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                  <tr>
                    <th className="p-3">Invoice</th>
                    <th className="p-3">Customer</th>
                    <th className="p-3">Total</th>
                    <th className="p-3">Balance</th>
                    <th className="p-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {invoices.map((invoice) => (
                    <tr
                      key={invoice.id}
                      className="cursor-pointer hover:bg-slate-50"
                      onClick={() => setSelectedId(invoice.id)}
                    >
                      <td className="p-3 font-semibold">
                        <button type="button" className="text-left underline focus-visible:outline focus-visible:outline-2" onClick={() => setSelectedId(invoice.id)} aria-label={`Open invoice ${invoice.invoice_number}`}>{invoice.invoice_number}</button>
                      </td>
                      <td className="p-3">{invoice.customer_name}</td>
                      <td className="p-3">
                        {money(invoice.total_amount, invoice.currency_code)}
                      </td>
                      <td className="p-3">
                        {money(invoice.balance_due, invoice.currency_code)}
                      </td>
                      <td className="p-3">
                        {invoice.status.replace("_", " ")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!invoices.length && (
              <p className="p-8 text-center text-sm text-slate-500">
                No invoices available.
              </p>
            )}
          </div>
          <div className="space-y-3 rounded-2xl border bg-white p-5">
            {selectedInvoice ? (
              <>
                <div>
                  <p className="text-xs uppercase text-indigo-700">
                    Invoice details
                  </p>
                  <h3 className="text-lg font-bold">
                    {selectedInvoice.invoice_number}
                  </h3>
                  <p className="text-sm text-slate-500">
                    {selectedInvoice.customer_name}
                  </p>
                </div>
                {selectedInvoice.lines.map((line) => (
                  <div key={line.id} className="flex justify-between text-sm">
                    <span>
                      {line.service_name} × {line.quantity}
                    </span>
                    <strong>
                      {money(line.line_total, selectedInvoice.currency_code)}
                    </strong>
                  </div>
                ))}
                <hr />
                <div className="flex justify-between text-sm">
                  <span>Subtotal</span>
                  <span>
                    {money(
                      selectedInvoice.subtotal,
                      selectedInvoice.currency_code,
                    )}
                  </span>
                </div>
                {Number(selectedInvoice.balance_carried_amount || 0) > 0 && (
                  <div className="flex justify-between text-sm">
                    <span>Previous balance carried</span>
                    <span>
                      {money(
                        selectedInvoice.balance_carried_amount || "0",
                        selectedInvoice.currency_code,
                      )}
                    </span>
                  </div>
                )}
                <div className="flex justify-between text-sm">
                  <span>Discount</span>
                  <span>
                    −{" "}
                    {money(
                      selectedInvoice.discount_amount || "0",
                      selectedInvoice.currency_code,
                    )}
                  </span>
                </div>
                <div className="flex justify-between text-sm">
                  <span>Tax</span>
                  <span>
                    {money(
                      selectedInvoice.tax_amount || "0",
                      selectedInvoice.currency_code,
                    )}
                  </span>
                </div>
                <div className="flex justify-between font-bold">
                  <span>Total</span>
                  <span>
                    {money(
                      selectedInvoice.total_amount,
                      selectedInvoice.currency_code,
                    )}
                  </span>
                </div>
                {Number(selectedInvoice.credited_amount||0)>0 && <div className="flex justify-between text-sm"><span>Credits</span><span>−{money(selectedInvoice.credited_amount||"0",selectedInvoice.currency_code)}</span></div>}
                <div className="flex justify-between text-sm">
                  <span>Net paid</span>
                  <span>
                    {money(
                      selectedInvoice.paid_amount,
                      selectedInvoice.currency_code,
                    )}
                  </span>
                </div>
                <div className="flex justify-between font-bold">
                  <span>Balance due</span>
                  <span>
                    {money(
                      selectedInvoice.balance_due,
                      selectedInvoice.currency_code,
                    )}
                  </span>
                </div>
                {allows("BILLING_CREATE", selectedInvoice.branch_id) && selectedInvoice.balance_due !== "0.00" &&
                  Number(selectedInvoice.balance_due) > 0 && (
                    <form
                      onSubmit={collectPayment}
                      className="space-y-2 border-t pt-3"
                    >
                      <h4 className="font-semibold">Record payment</h4>
                      <input
                        className={input}
                        aria-label="Payment amount"
                        type="number"
                        min="0.01"
                        max={selectedInvoice.balance_due}
                        step="0.01"
                        required
                        value={collectAmount}
                        onChange={(event) =>
                          setCollectAmount(event.target.value)
                        }
                      />
                      <select
                        className={input}
                        aria-label="Payment method"
                        value={collectMethod}
                        onChange={(event) =>
                          setCollectMethod(event.target.value)
                        }
                      >
                        {methods.map((method) => (
                          <option key={method}>
                            {method.replace("_", " ")}
                          </option>
                        ))}
                      </select>
                      <input
                        className={input}
                        aria-label="Payment reference"
                        value={collectReference}
                        maxLength={100}
                        required={collectMethod !== "CASH"}
                        placeholder={collectMethod === "CASH" ? "Reference (optional)" : "Transaction reference required"}
                        onChange={(event) =>
                          setCollectReference(event.target.value)
                        }
                      />
                      <button className={`${button} w-full`} disabled={busy}>
                        {busy ? "Saving…" : "Save payment"}
                      </button>
                    </form>
                  )}
                <InvoiceCorrections canRestoreBenefits={allows("MEMBERSHIP_CANCEL",selectedInvoice.branch_id)} token={token} command={command} invoiceId={selectedInvoice.id}
                  revision={financialRevision} onChanged={refreshFinancialViews}
                  canCorrect={allows("BILLING_REFUND",selectedInvoice.branch_id)} canReturnStock={allows("INVENTORY_ADJUST",selectedInvoice.branch_id)}/>
              </>
            ) : (
              <p className="text-sm text-slate-500">
                Select an invoice to inspect its totals.
              </p>
            )}
          </div>
        </section>
      )}
      {view === "PAYMENTS" && branchId && allows("BILLING_CREATE",branchId) && <section className="space-y-3 rounded-xl border bg-white p-4">
        <h3 className="font-bold">Customer deposits</h3>
        {customerId ? <div className="flex flex-wrap items-center gap-3 text-sm"><strong>{customerSummary?.customer_name||"Selected customer"}</strong><span>Available deposit: {money(customerSummary?.deposit_balance||"0",currency)}</span><button type="button" className={secondary} onClick={()=>{setCustomerId("");setCustomerQuery("")}}>Change customer</button></div> : <div>
          <label className="text-sm">Find customer by name or phone<input className={input} value={customerQuery} onChange={e=>setCustomerQuery(e.target.value)} /></label>
          <div className="mt-2 flex flex-wrap gap-2">{customerResults.map(c=><button type="button" key={c.id} className={secondary} onClick={()=>{setCustomerId(c.id);setCustomerResults([])}}>{c.display_name||[c.first_name,c.last_name].filter(Boolean).join(" ")} · {c.phone}</button>)}</div>
        </div>}
        {customerId && <div className="grid items-end gap-3 sm:grid-cols-3">
          <label className="text-sm">Operation<select className={input} value={depositMode} onChange={e=>setDepositMode(e.target.value as typeof depositMode)}><option value="RECEIPT">Receive deposit</option>{allows("BILLING_DEPOSIT_CORRECT",branchId)&&<option value="CORRECTION">Correct balance</option>}</select></label>
          <label className="text-sm">Amount<input className={input} type="number" step="0.01" min={depositMode==="RECEIPT"?"0.01":undefined} value={depositAdjustmentAmount} onChange={e=>setDepositAdjustmentAmount(e.target.value)}/></label>
          {depositMode==="RECEIPT"?<><label className="text-sm">Tender<select className={input} value={depositMethod} onChange={e=>setDepositMethod(e.target.value)}>{methods.map(m=><option key={m}>{m}</option>)}</select></label>
            <label className="text-sm">Transaction reference<input className={input} maxLength={100} value={depositReference} onChange={e=>setDepositReference(e.target.value)}/></label></>:
            <label className="text-sm">Correction reason<input className={input} maxLength={250} value={depositAdjustmentReason} onChange={e=>setDepositAdjustmentReason(e.target.value)}/></label>}
          <button type="button" className={button} disabled={busy||!Number(depositAdjustmentAmount)||(depositMode==="RECEIPT"?(Number(depositAdjustmentAmount)<=0||(depositMethod!=="CASH"&&!depositReference.trim())):depositAdjustmentReason.trim().length<3)} onClick={()=>void adjustDeposit()}>Record deposit {depositMode==="RECEIPT"?"receipt":"correction"}</button>
        </div>}
      </section>}
      {(view==="PAYMENTS"||view==="PAYMENT")&&customerSummary&&allows("BILLING_REFUND",branchId)&&<DepositRefund key={customerId+branchId} receipts={customerSummary.deposit_receipts||[]} currency={currency} command={command} onChanged={refreshFinancialViews}/>}
      {view==="PAYMENTS"&&branchId&&allows("BILLING_VIEW",branchId)&&<DailyClose key={branchId} token={token} command={command} onChanged={refreshFinancialViews} revision={financialRevision}
        branchId={branchId} timezone={context?.branches.find(b=>b.id===branchId)?.timezone||"Asia/Kolkata"} canClose={allows("BILLING_CLOSE",branchId)}/>}
      </fieldset>
      <style>{`@media print { body * { visibility: hidden !important; } .billing-receipt, .billing-receipt * { visibility: visible !important; } .billing-receipt { position: absolute; inset: 0 auto auto 0; width: 80mm; max-width: 100%; border: 0; box-shadow: none; max-height: none; overflow: visible; } .billing-receipt button { display: none; } }`}</style>
    </main>
  );
}
