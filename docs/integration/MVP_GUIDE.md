# RetroBites class-project startup, frontend API and end-to-end demo

This is the consolidated guide for the complete MVP. Use the existing Neon class
development/test database, with existing schema files 001 through 005 applied by
the database owner and the menu seeded. The app checks required columns at startup
but never applies migrations. Previous menu-only and cart-only entry points still
work; use **demo_app** for the complete application.

## Start the application — PowerShell window 1

```powershell
Set-Location 'C:\Users\mjstr\OneDrive\Desktop\Group-8-Project'
py -3.12 -m venv .venv\neon-manual
$python = Join-Path $PWD '.venv\neon-manual\Scripts\python.exe'
& $python -m pip install -r backend/requirements-postgres.txt -r tools/integration/requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }

$env:DATABASE_URL = Read-Host 'Full Neon class TEST database URL including SSL parameters'
$env:RETROBITES_DEMO_GUEST_TOKEN = 'retrobites-class-demo-guest-token-2026'
$env:RETROBITES_FRONTEND_ORIGIN = 'http://localhost:5173'

# Essential offline checks; none connects to Neon:
& $python -m unittest discover -s tests/backend -v
if ($LASTEXITCODE -ne 0) { throw 'Backend tests failed' }
& $python -m unittest discover -s tests/integration_agent -v
if ($LASTEXITCODE -ne 0) { throw 'Integration tests failed' }
& $python -m openapi_spec_validator contracts/openapi.json
if ($LASTEXITCODE -ne 0) { throw 'OpenAPI validation failed' }
& $python tools/integration/check.py
if ($LASTEXITCODE -ne 0) { throw 'Integration checker failed' }

# Creates/reuses only a synthetic demo guest session, then serves the full MVP.
& $python -m backend.retrobites.demo_app
```

The server listens on **http://127.0.0.1:8000**; Ctrl+C stops it. Keep the same
demo token across restarts so existing carts and order credentials keep working.
Only DATABASE_URL is required; the shown demo token/origin are also the defaults.
RETROBITES_DATABASE_URL is accepted as an alternative to DATABASE_URL. No .env file
is loaded. No OpenAI key, card information, separate DB fields or external payment
account is needed. Change FRONTEND_ORIGIN to the exact URL used by the frontend
(for example http://localhost:5500 or http://127.0.0.1:5173); browser origins differ
by host and port. The demo uses a shared guest session rather than a login system.
It is intentionally a class demo, and it uses Neon for all application storage.

## One manual end-to-end verification — PowerShell window 2

Leave window 1 running, then execute:

```powershell
Set-Location 'C:\Users\mjstr\OneDrive\Desktop\Group-8-Project'
$python = Join-Path $PWD '.venv\neon-manual\Scripts\python.exe'
$env:DATABASE_URL = Read-Host 'Same Neon class TEST database URL including SSL parameters'
$env:RETROBITES_DEMO_GUEST_TOKEN = 'retrobites-class-demo-guest-token-2026'
$env:RETROBITES_API_URL = 'http://127.0.0.1:8000'
$env:RETROBITES_DEMO_E2E = '1'
& $python tools/demo/verify.py
$demoExitCode = $LASTEXITCODE
Remove-Item Env:\RETROBITES_DEMO_E2E -ErrorAction SilentlyContinue
if ($demoExitCode -ne 0) { throw 'MVP verification failed; share output with connection details removed' }
```

This is a live HTTP/database procedure, run manually outside Codex. It verifies
menu/availability, add/update/remove/re-add, customizations/instructions, ownership
credential checks, totals, order submission, duplicate prevention, confirmation,
simulated payment, consumed cart and actual order/item/option/payment rows in
Neon. It leaves **one synthetic confirmed order per run** for demonstration.
The output includes its public order ID; no real payment is made. A pass should
end with `PASS: menu, cart CRUD, totals, checkout replay, confirmation, simulated
payment and Neon rows`.

## Frontend endpoints

Base URL: `http://127.0.0.1:8000`. All bodies/responses are JSON. Send
`X-Guest-Session: retrobites-class-demo-guest-token-2026` on cart/quote/checkout
requests. Keep the returned cart token and send it as `X-Cart-Token` after cart
creation. Save cart ID/token across page reloads (for example in localStorage).

| Method | Endpoint | Body / result |
|---|---|---|
| GET | /api/menu | Live menu items, integer-cent prices, options and availability |
| GET | /api/menu/items/{itemId}/availability | `{itemId, available}` |
| POST | /api/carts | No body; returns `{cart, accessToken}` (201) |
| GET | /api/carts/{cartId} | Current cart and revision |
| POST | /api/carts/{cartId}/items | `{menuItemId, quantity, optionIds, specialInstructions}`; returns cart |
| PATCH | /api/carts/{cartId}/items/{itemId} | `{quantity: 3}`; returns cart |
| DELETE | /api/carts/{cartId}/items/{itemId} | Removes line; returns cart |
| POST | /api/pricing/quote | `{cartId, cartRevision, fulfillment: {type: 'pickup'}}`; returns totals |
| POST | /api/orders/validate | Same body as quote; returns validation results |
| POST | /api/checkout | See example; returns `{orderId, payment, accessToken}` (201) |
| GET | /api/orders/{orderId}/confirmation | Full persisted order, item snapshots, totals, confirmed/paid status |
| GET | /api/orders/{orderId}/payment | `{orderId, status: 'paid'}` for simulated payment |

Order reads accept the guest session, or the returned **order** accessToken as
`X-Order-Token`. Never substitute a cart token for an order token. No tracking,
staff, cancellation, real payment or login endpoints are enabled in this demo.

### JavaScript example requests

```javascript
const base = 'http://127.0.0.1:8000';
const headers = {
  'Content-Type': 'application/json',
  'X-Guest-Session': 'retrobites-class-demo-guest-token-2026',
};
async function api(path, method = 'GET', body, extraHeaders = {}) {
  const response = await fetch(base + path, {
    method,
    headers: { ...headers, ...extraHeaders },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.message || `HTTP ${response.status}`);
  return data;
}

const menu = await api('/api/menu');
const item = menu.items.find(item => item.available);
const created = await api('/api/carts', 'POST');
const cartId = created.cart.id;
headers['X-Cart-Token'] = created.accessToken;
let cart = await api(`/api/carts/${cartId}/items`, 'POST', {
  menuItemId: item.id,
  quantity: 2,
  optionIds: [], // Use available customization IDs from this menu item.
  specialInstructions: 'No salt',
});
const order = {
  cartId,
  cartRevision: cart.revision,
  fulfillment: { type: 'pickup' },
};
const quote = await api('/api/pricing/quote', 'POST', order);
console.log('Total: $' + (quote.totals.total.amount / 100).toFixed(2));

const checkoutBody = {
  order,
  customer: { name: 'Demo Student', email: 'demo@example.invalid', phone: '555-0100' },
};
// Create once per submission. Keep this SAME key/body if retrying after a timeout.
const checkoutKey = crypto.randomUUID();
const submitted = await api('/api/checkout', 'POST', checkoutBody, {
  'Idempotency-Key': checkoutKey,
});
const confirmation = await api(`/api/orders/${submitted.orderId}/confirmation`, 'GET',
  undefined, { 'X-Order-Token': submitted.accessToken });
console.log('Order confirmed:', confirmation.id, confirmation.totals);
// Show confirmation, clear the old cart locally, and create a NEW cart next order.
```

Prices are authoritative on the backend. Monetary values are USD integer cents;
the demo keeps the existing zero tax/delivery-fee/discount defaults. Options add
to each unit price. A cart line's `id` is different from `menuItemId`. PATCH changes
quantity only; remove/re-add to change options or instructions. Always use the
latest cart revision. Checkout revalidates/reprices and consumes the cart.
Use a new idempotency key for a new order, reuse the same key/body for retries.
Changed requests with a reused key return 409. Payments always simulate success;
the UI should label them **simulated**, and never collect card data.

Errors return `{code, message, requestId}`. Handle 400 invalid fields, 401 missing
session/token, 403 wrong owner/token, 404 missing resource, 409 stale/consumed cart
or duplicate-key conflict, 422 invalid/unavailable selections, and 500 storage
failure. No database failure falls back to mock data. If startup reports missing
tables/columns, have the database owner check existing migrations 004/005; do not
run the fresh-schema SQL over an existing database.
