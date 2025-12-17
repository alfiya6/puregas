## Puregas / Macedon Portal – Working Requirements & Build Plan

This file is the **single source of truth** for our project scope and step‑by‑step implementation plan.  
You can share this file each day; we will keep it updated as we build.

---

## 1. High-Level Overview

- **One portal** for two customer types:
  - **Macedon Gas (D2C)** – home LPG (Zoho CRM + Zoho Books).
  - **Puregas (Industrial)** – rental/industrial gas (SAP B1 + TrackAbout).
- **Two UIs**:
  - **Admin Portal** – Django templates (internal staff).
  - **Customer Portal** – Angular SPA (customers; will be built after Admin).
- **Shared backend**:
  - Django + DRF + PostgreSQL.
  - Integrations: Zoho CRM/Books, SAP B1 Service Layer, TrackAbout, Payment Gateway, SMS/Email.

---

## 2. Core Modules

### 2.1 Identity & Access

- `PortalUser` – admin + customer users (one table).
- `PortalAccount` – customer accounts (D2C/Industrial, brand theme, external IDs).
- `PortalUserAccountLink` – user ↔ account ↔ role (Industrial: Admin/Orderer/Accounts).
- JWT auth for APIs + session auth for Admin Portal.

### 2.2 Customer Masters

- Customer master data (name, company, contact, annual charges, status, hold).
- Sites & addresses (billing/shipping/both, GPS/int notes, dog premises).
- Customer assets (cylinders/tanks, quantities, external IDs).

### 2.3 Products & Pricing

- Product catalogue (LPG, cylinders, services).
- Global price lists + price list items.
- Account‑specific price overrides.

### 2.4 Orders & Deliveries

- Orders (headers + line items + attachments).
- Delivery schedules & POD.
- D2C LPG flows (Zoho CRM Sales Orders).
- Industrial flows (SAP Sales Orders, pickup requests).

### 2.5 Billing & Payments

- Invoices (Zoho Books + SAP) with local metadata.
- Payments (gateway + Zoho Books + SAP posting).
- Rental statements (SAP/TrackAbout).

### 2.6 Integrations & Settings

- Integration configs (Zoho, SAP, TrackAbout, payment gateway).
- Global portal settings (branding, timezone, email/SMS).

### 2.7 Audit & Reporting

- Audit logs (login, security changes, order changes, config changes).
- Operational and financial reports.

---

## 3. Admin Portal – Functional Checklist

We will build Admin Portal **first**, then Customer Portal will reuse the APIs.

### 3.1 Auth & Shell

- [x] Admin login page (email + password, only `is_admin` users).
- [x] Basic branded layout (sidebar + top bar + dashboard placeholder).
- [x] JWT API auth for future Angular use (`/api/auth/login`, `/api/auth/me`).

### 3.2 Orders (D2C LPG – Admin)

- [x] Orders List
  - [x] Table with: Order ID, Customer, Address, Order Date, Status, Payment Status, Total Value.
  - [x] Search: order ID, customer, address.
  - [x] Filters: status, payment status, order date range.
  - [x] Pagination.
- [x] Order Detail
  - [x] Header: customer, account, dates, status, payment.
  - [x] Delivery info.
  - [x] Line items table.
  - [x] Notes: special, internal, dispatch.
- [x] Order Edit (header‑level)
  - [x] Editable only when status is **not** DELIVERED/CANCELLED.
  - [x] Fields: required delivery date, delivery site/address, status, payment status, notes.
  - [x] Writes `AuditLog` entry on update.
- [x] Cancel Order
  - [x] Only when status is not DELIVERED/CANCELLED.
  - [x] Sets status to CANCELLED.
  - [x] Writes `AuditLog` entry (`action=CANCEL`).
  - [ ] Trigger customer notification (email/SMS) – **pending notification service**.
- [x] Create Order (Admin, D2C LPG – basic)
  - [x] Form with: account, delivery address/site, required delivery date.
  - [x] Product, quantity, unit price (single line item for now).
  - [x] Uses shared `create_order()` service (no duplicated logic).
  - [x] Blocks creation for inactive/on‑hold accounts.
  - [x] Creates `AuditLog` entry (`action=CREATE`).
  - [ ] Auto pricing from customer/global price lists – **TBD**.
  - [ ] Zoho CRM Sales Order sync – **TBD integration service**.

### 3.3 Customers (Admin)

**TO BUILD NEXT**

- [ ] Customer List
  - [ ] Columns: Type (D2C/Industrial), ID, Name, Address, Phone, Annual charges flag, Status (Active/Inactive/Hold).
  - [ ] Filters: type, status, search by name/email/mobile.
- [ ] Customer Detail
  - [ ] Contact + addresses (billing/delivery).
  - [ ] Annual charges: yes/no + amount.
  - [ ] Status and history (orders, invoices summary).
- [ ] Actions
  - [ ] Activate / Deactivate / Put on Hold (update `is_active`, `is_on_hold`, `on_hold_reason`).
  - [ ] Log all changes to `AuditLog`.

### 3.4 Customer Product & Pricing (Admin)

- [ ] Product List
  - [ ] CRUD on `products` (synced from Zoho; integration separate).
- [ ] Pricing
  - [ ] Global price list management.
  - [ ] Customer product mapping + account price overrides.
- [ ] Order Integration
  - [ ] Admin “Create Order” auto‑fills unit price from mapping (override → global).
  - [ ] Shared pricing helper used by all order flows.

### 3.5 Delivery Schedules (Admin)

- [ ] Delivery Schedule List
  - [ ] Show orders needing scheduling (based on status + required date).
- [ ] Delivery Detail
  - [ ] View/update scheduled dates and driver notes.
  - [ ] Link to POD uploads (order attachments).

### 3.6 Invoices & Payments (Admin)

- [ ] Invoice Listing
  - [ ] Uses `invoices` table; columns: number, amount, status, due date, customer.
  - [ ] Filters: date range, status, customer.
- [ ] Invoice Detail
  - [ ] Download/view PDF.
  - [ ] Show payment history.
- [ ] Payments
  - [ ] Capture payment mode (Cash/EFT/Other).
  - [ ] Update statuses in `payments` and `invoices`.
  - [ ] Summary reports (total received, outstanding, overdue).
  - [ ] Log to `AuditLog`.

### 3.7 Approvals (Addresses/Sites)

- [ ] Pending approvals list (addresses/sites with `status=PENDING_APPROVAL`).
- [ ] Approval actions: Approve/Reject + remarks.
- [ ] On approve:
  - [ ] Set status ACTIVE.
  - [ ] Push to Zoho CRM (via integration service).
- [ ] On reject:
  - [ ] Set status REJECTED.
  - [ ] Notify customer.

### 3.8 Users & Roles (Internal Admin)

- [ ] Users list / detail (PortalUser with admin flags).
- [ ] CRUD for admin users, brand scope, roles.
- [ ] Roles & permissions (module/action level).
- [ ] Notifications on key user/role changes.

### 3.9 Integrations, Reports, Audit, Settings

- [ ] Integration configs CRUD (`integration_configs`).
- [ ] Reports (orders, sales, customers, revenue, outstanding, aging).
- [ ] Audit log viewer (filters, pagination).
- [ ] Settings (branding, timezone, language, email/SMS settings).

---

## 4. Customer Portal – To Be Implemented After Admin

We will build the Customer Portal (Angular) after Admin is stable, using **same APIs/services**:

- D2C:
  - Login, account selection.
  - My Addresses (with approval workflow).
  - Place Order (LPG), Order History, Order Details.
  - My Invoices & Payments, account settings, support.
- Industrial:
  - Sites, Cylinders on site, Orders, Pickup Requests.
  - Rental Statements, Deliveries & POD.
  - Users & Permissions per industrial account.

---

## 5. Daily Workflow Using This File

1. **You send this `.md` file** (or copy/paste it) at the start of the day.  
2. I:
   - Mark items as `[x]` when implemented.
   - Add/adjust sub‑tasks as we refine requirements.  
3. We implement features **exactly according to this checklist**, step by step.  
4. At the end of the day, you can share the updated `.md` back to PM/BA as a progress report.


