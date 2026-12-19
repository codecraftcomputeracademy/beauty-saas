export type NavigationItem = {
  label: string;
  description?: string;
  icon?: string;
  implemented?: boolean;
  permission?: string | string[];
  permissionScope?: "organization" | "shared_customer";
  organizationOnlyPermissions?: string[];
  children?: NavigationItem[];
};

export type NavigationGroup = {
  label: string;
  icon: string;
  items: NavigationItem[];
};

// This is the agreed product navigation baseline. Items not implemented in Phase 1
// remain visible as roadmap entries but cannot be opened as if they were working pages.
export const navigationGroups: NavigationGroup[] = [
  {
    label: "Workspace",
    icon: "⌂",
    items: [
      {
        label: "Dashboard",
        icon: "▦",
        implemented: true,
        description: "Role-based overview and quick actions.",
      },
    ],
  },
  {
    label: "Appointments & Operations",
    icon: "◷",
    items: [
      {
        label: "Appointments Calendar",
        icon: "▦",
        implemented: true,
        permission: "APPOINTMENT_VIEW",
        description: "Book appointments and manage their status.",
      },
      {
        label: "Appointment List",
        icon: "☷",
        implemented: true,
        permission: "APPOINTMENT_VIEW",
        description: "Search and manage appointment records.",
      },
      {
        label: "Walk-ins & Waiting List",
        icon: "◷",
        implemented: true,
        permission: "APPOINTMENT_VIEW",
        description: "Manage branch walk-in queues and waiting order.",
      },
      {
        label: "Check-in / Check-out",
        icon: "↔",
        implemented: true,
        permission: "APPOINTMENT_UPDATE",
        description: "Check customers in and close completed visits.",
      },
      {
        label: "Service Delivery",
        icon: "✂",
        implemented: true,
        permission: "APPOINTMENT_UPDATE",
        description:
          "Assign staff and track each service from start to completion.",
      },
      {
        label: "Rooms & Resources",
        icon: "▤",
        implemented: true,
        permission: ["RESOURCE_VIEW", "RESOURCE_MANAGE"],
        description:
          "Manage branch rooms, equipment and bookable availability.",
      },
    ],
  },
  {
    label: "Customers & CRM",
    icon: "♙",
    items: [
      {
        label: "Customers",
        icon: "♙",
        implemented: true,
        permission: "CUSTOMER_VIEW",
        permissionScope: "shared_customer",
        description: "Manage customer profiles and contact information.",
      },
      {
        label: "Customer Groups & Relationships",
        icon: "♧",
        implemented: true,
        permission: "CUSTOMER_RELATIONSHIP_VIEW",
        permissionScope: "shared_customer",
        description:
          "Manage relationship types and links between customer records.",
      },
      {
        label: "Leads & Enquiries",
        icon: "✉",
        implemented: true,
        permission: "LEAD_VIEW",
        permissionScope: "organization",
        description: "Capture, track and convert prospective customers.",
      },
      { label: "Follow-ups & Reminders", icon: "◷", implemented: false },
      {
        label: "Customer Notes & Service History",
        icon: "☷",
        implemented: false,
      },
      { label: "Feedback & Reviews", icon: "☆", implemented: false },
    ],
  },
  {
    label: "Services & Products",
    icon: "✂",
    items: [
      {
        label: "Service Categories",
        icon: "▦",
        implemented: true,
        permission: "SERVICE_VIEW",
        permissionScope: "organization",
        description: "Manage categories and services.",
      },
      {
        label: "Services",
        icon: "✂",
        implemented: true,
        permission: "SERVICE_VIEW",
        permissionScope: "organization",
        description: "Manage organisation-wide services.",
      },
      { label: "Product Categories", icon: "▦", implemented: false },
      {
        label: "Products",
        icon: "□",
        implemented: true,
        permission: "PRODUCT_VIEW",
        permissionScope: "organization",
        description: "Manage retail and backbar product records.",
      },
      { label: "Brands & Units of Measurement", icon: "◇", implemented: false },
      { label: "Service–Product Consumption", icon: "↗", implemented: false },
    ],
  },
  {
    label: "Sales & Billing",
    icon: "₹",
    items: [
      {
        label: "New Bill / POS",
        icon: "＋",
        implemented: true,
        permission: "BILLING_CREATE",
        description: "Create service invoices and record customer payments.",
      },
      {
        label: "Invoices & Sales History",
        icon: "☷",
        implemented: true,
        permission: "BILLING_VIEW",
        description:
          "Review invoice lines, payment history and outstanding balances.",
      },
      {
        label: "Payments & Balances",
        icon: "⇄",
        implemented: true,
        permission: ["BILLING_VIEW", "BILLING_CREATE"],
        description:
          "Review invoice payments and collect outstanding balances.",
      },
      { label: "Discounts & Offers", icon: "%", implemented: false },
      { label: "Customer Outstanding Balances", icon: "₹", implemented: false },
    ],
  },
  {
    label: "Memberships & Loyalty",
    icon: "☆",
    items: [
      { label: "Membership Plans", icon: "▤", implemented: true, permission: ["MEMBERSHIP_VIEW", "MEMBERSHIP_PLAN_MANAGE"], organizationOnlyPermissions: ["MEMBERSHIP_PLAN_MANAGE"] },
      { label: "Customer Memberships", icon: "♙", implemented: false },
      { label: "Service Packages", icon: "▣", implemented: true, permission: ["MEMBERSHIP_VIEW", "MEMBERSHIP_PLAN_MANAGE"], organizationOnlyPermissions: ["MEMBERSHIP_PLAN_MANAGE"] },
      { label: "Gift Cards", icon: "▧", implemented: false },
      { label: "Loyalty Points & Rewards", icon: "☆", implemented: false },
      { label: "Redemptions & Expiry", icon: "◷", implemented: false },
    ],
  },
  {
    label: "Inventory & Purchasing",
    icon: "▣",
    items: [
      {
        label: "Inventory Overview",
        icon: "▦",
        implemented: true,
        permission: "INVENTORY_VIEW",
        description: "Review branch on-hand quantities and reorder levels.",
      },
      {
        label: "Stock by Branch",
        icon: "⌂",
        implemented: true,
        permission: "INVENTORY_VIEW",
        description: "Review current stock for an authorized branch.",
      },
      {
        label: "Stock Adjustments",
        icon: "⇄",
        implemented: true,
        permission: "INVENTORY_ADJUST",
        description: "Record auditable stock count corrections.",
      },
      {
        label: "Stock Counts",
        icon: "☑",
        implemented: true,
        permission: "INVENTORY_ADJUST",
        description: "Record physical counts and reconcile stock variances.",
      },
      {
        label: "Branch Transfers",
        icon: "⇆",
        implemented: true,
        permission: "INVENTORY_TRANSFER",
        description: "Move stock between authorized branches.",
      },
      {
        label: "Branch Product Pricing",
        icon: "₹",
        implemented: true,
        permission: "PRODUCT_PRICE_MANAGE",
        description: "Set retail selling prices by branch.",
      },
      {
        label: "Suppliers",
        icon: "♙",
        implemented: true,
        permission: ["SUPPLIER_VIEW", "SUPPLIER_CREATE", "SUPPLIER_UPDATE"],
        description: "Maintain suppliers and contact details.",
      },
      {
        label: "Purchase Orders",
        icon: "☷",
        implemented: true,
        permission: [
          "PURCHASE_ORDER_VIEW",
          "PURCHASE_ORDER_CREATE",
          "PURCHASE_ORDER_UPDATE",
          "PURCHASE_ORDER_RECEIVE",
          "PURCHASE_ORDER_CANCEL",
        ],
        description: "Create, amend, receive or cancel supplier orders.",
      },
      { label: "Goods Receipts", icon: "↓", implemented: false },
      {
        label: "Supplier Returns",
        icon: "↑",
        implemented: true,
        permission: ["SUPPLIER_RETURN_VIEW", "SUPPLIER_RETURN_CREATE"],
        description:
          "Return received items to a supplier and review return history.",
      },
      {
        label: "Low Stock Alerts",
        icon: "⚑",
        implemented: true,
        permission: "INVENTORY_VIEW",
        description: "Review branch products that need replenishment.",
      },
    ],
  },
  {
    label: "Staff & HR",
    icon: "♧",
    items: [
      {
        label: "Employees",
        icon: "♙",
        implemented: true,
        permission: "EMPLOYEE_VIEW",
        permissionScope: "organization",
        description: "Manage employee records and assignments.",
      },
      {
        label: "Branch Assignments",
        icon: "⌂",
        implemented: true,
        permission: "EMPLOYEE_VIEW",
        permissionScope: "organization",
        description: "Assign employees to the branches where they work.",
      },
      {
        label: "Work Schedules & Weekly Offs",
        icon: "◷",
        implemented: true,
        permission: "EMPLOYEE_VIEW",
        permissionScope: "organization",
        description: "Maintain employee availability and weekly schedules.",
      },
      { label: "Attendance & Leave", icon: "✓", implemented: false },
      { label: "Compensation & Incentives", icon: "₹", implemented: false },
      { label: "Employee Documents", icon: "▤", implemented: false },
    ],
  },
  {
    label: "Finance",
    icon: "₹",
    items: [
      { label: "Financial Overview", icon: "▦", implemented: false },
      { label: "Income & Expenses", icon: "⇄", implemented: false },
      { label: "Expense Categories", icon: "▤", implemented: false },
      { label: "Cash & Bank Summary", icon: "▣", implemented: false },
      { label: "Accounts Receivable Summary", icon: "↓", implemented: false },
      { label: "Accounts Payable Summary", icon: "↑", implemented: false },
      { label: "Tax Summary", icon: "%", implemented: false },
    ],
  },
  {
    label: "Reports & Analytics",
    icon: "▤",
    items: [
      {
        label: "Sales & Revenue",
        icon: "↗",
        implemented: true,
        permission: "BILLING_VIEW",
        description:
          "Review branch-scoped invoiced sales and recorded payments.",
      },
      {
        label: "Appointments & Cancellations",
        icon: "◷",
        implemented: true,
        permission: "APPOINTMENT_VIEW",
        description:
          "Review appointment volume and status by branch and scheduled date.",
      },
      { label: "Service Performance", icon: "✂", implemented: false },
      { label: "Products & Inventory", icon: "▣", implemented: false },
      { label: "Customer Retention & CRM", icon: "♙", implemented: false },
      {
        label: "Employee Performance & Incentives",
        icon: "♧",
        implemented: false,
      },
      { label: "Branch Comparison", icon: "⌂", implemented: false },
      { label: "Profitability Summary", icon: "₹", implemented: false },
      { label: "Payments & Tax Reports", icon: "☷", implemented: false },
    ],
  },
  {
    label: "Organization Settings",
    icon: "⌂",
    items: [
      { label: "Membership & Package Policies", icon: "☆", implemented: true,
        permission: ["MEMBERSHIP_POLICY_VIEW", "MEMBERSHIP_POLICY_MANAGE"], permissionScope: "organization",
        description: "Set categorized membership/package defaults and permitted branch overrides." },
      {
        label: "Organisation Profile",
        icon: "▣",
        implemented: true,
        permission: "ORGANIZATION_MANAGE",
        permissionScope: "organization",
        description: "Manage organisation profile and core settings.",
      },
      {
        label: "Organisation Registrations & Licences",
        icon: "▤",
        implemented: false,
      },
      {
        label: "Designations",
        icon: "◇",
        implemented: true,
        permission: "EMPLOYEE_VIEW",
        permissionScope: "organization",
        description: "Maintain organization-wide employee designations.",
      },
      {
        label: "Skills & Qualifications",
        icon: "✧",
        implemented: true,
        permission: "EMPLOYEE_VIEW",
        permissionScope: "organization",
        description:
          "Maintain organization-wide employee skills and qualifications.",
      },
    ],
  },
  {
    label: "Branch Settings",
    icon: "⌂",
    items: [
      { label: "Appointment Settings", icon: "◷", implemented: true,
        permission: "APPOINTMENT_VIEW",
        description: "Review booking policies and manage authorized customer self-service settings." },
      { label: "Branch Membership Policies", icon: "☆", implemented: true,
        permission: ["MEMBERSHIP_POLICY_VIEW", "MEMBERSHIP_POLICY_MANAGE"],
        description: "Review inherited policies and override only organization-permitted settings." },
      {
        label: "Branches",
        icon: "⌂",
        implemented: true,
        permission: "EMPLOYEE_VIEW",
        permissionScope: "organization",
        description: "Manage organisation branches.",
      },
      {
        label: "Branch Registrations & Licences",
        icon: "▤",
        implemented: false,
      },
      {
        label: "Operating Hours & Weekly Offs",
        icon: "◷",
        implemented: true,
        permission: "BRANCH_SCHEDULE_VIEW",
        description: "Configure branch opening times and weekly closing days.",
      },
      {
        label: "Branch Billing Policies",
        icon: "₹",
        implemented: true,
        permission: "BILLING_POLICY_MANAGE",
        description: "Set branch tax defaults and credit-sale policy.",
      },
      {
        label: "Branch Holidays & Closures",
        icon: "▣",
        implemented: true,
        permission: "BRANCH_SCHEDULE_VIEW",
        description: "Configure branch-specific holidays and closures.",
      },
      {
        label: "Branch Services & Pricing",
        icon: "₹",
        implemented: true,
        permission: "SERVICE_VIEW",
        permissionScope: "organization",
        description: "Manage branch service availability and pricing.",
      },
    ],
  },
  {
    label: "User Management & Security",
    icon: "⚿",
    items: [
      {
        label: "Users",
        icon: "♙",
        implemented: true,
        permission: "USER_VIEW",
        permissionScope: "organization",
        description: "Manage organisation user accounts and role assignments.",
      },
      {
        label: "Roles & Permissions",
        icon: "⚿",
        implemented: true,
        permission: "ROLE_VIEW",
        permissionScope: "organization",
        description: "Create roles and manage module permissions.",
      },
      { label: "Branch Access Assignments", icon: "⌂", implemented: false },
      { label: "Login & Security Activity", icon: "◷", implemented: false },
    ],
  },
  {
    label: "Settings",
    icon: "⚙",
    items: [
      { label: "Business Preferences", icon: "⚙", implemented: false },
      { label: "Booking Rules", icon: "◷", implemented: false },
      { label: "Invoice & Receipt Templates", icon: "▤", implemented: false },
      { label: "Tax & Numbering Configuration", icon: "%", implemented: false },
      { label: "Notification Preferences", icon: "✉", implemented: false },
      { label: "Integrations", icon: "⇄", implemented: false },
    ],
  },
];

export const implementedPages = navigationGroups
  .flatMap((group) => group.items)
  .filter((item) => item.implemented)
  .map((item) => item.label);
