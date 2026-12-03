# Phase 2 manual Neon verification

Run from PowerShell with Python 3.12 installed. No dotenv loader is used.
Use a dedicated Neon development/test branch containing the existing schema
through migration 004 and the menu catalog. These commands do not apply migrations.
Live cart tests write synthetic users, guest sessions, carts, items, options and
credential digests, then delete only their own fixtures. They do not use customer
data or invoke checkout/payments. No live tests were executed by Codex.

## Setup and live tests

```powershell
Set-Location 'C:\Users\mjstr\OneDrive\Desktop\Group-8-Project'
py -3.12 -m venv .venv\neon-manual
$python = Join-Path $PWD '.venv\neon-manual\Scripts\python.exe'
& $python -m pip install -r backend/requirements-postgres.txt -r tools/integration/requirements.txt
$env:DATABASE_URL = Read-Host 'Full Neon TEST branch PostgreSQL URL including SSL parameters'

# Explicit opt-in to synthetic database writes. A running HTTP server is not needed.
$env:RETROBITES_LIVE_CART_TEST = '1'
& $python -m unittest discover -s tests/postgresql -p test_live_cart.py -v
$cartExitCode = $LASTEXITCODE
Remove-Item Env:\RETROBITES_LIVE_CART_TEST -ErrorAction SilentlyContinue
Write-Host "Live cart test exit code: $cartExitCode"

# Optional Phase 1 read-only recheck, separately enabled.
$env:RETROBITES_LIVE_MENU_TEST = '1'
& $python -m unittest discover -s tests/postgresql -p test_live_menu.py -v
Remove-Item Env:\RETROBITES_LIVE_MENU_TEST -ErrorAction SilentlyContinue
```

The four cart tests cover both owners, CRUD, options/instructions, live-price
quotes, a fresh Python process reading persisted carts, fresh app composition,
ownership/token rejection, invalid mutations, actual database rollback after a
partial aggregate replacement, parallel optimistic concurrency, revoked
credentials, expired guests, and disabled checkout. On failure, share unittest
output with connection details redacted. Interrupted tests may leave synthetic
`cart-test-*` fixtures; their IDs are unique per run. Do not delete other data.

## Start the cart API

In the same PowerShell window with `$python` and `DATABASE_URL` still set:

```powershell
& $python -m backend.retrobites.cart_app
```

The foreground WSGI development server binds to `127.0.0.1:8000`. Stop with Ctrl+C.
Menu and cart endpoints, pricing quote, and existing order validation are enabled.
Checkout, payments, order processing and fulfillment endpoints are disabled.
Without injected customer authentication, the server accepts existing, unexpired
guest credentials through `X-Guest-Session`; it does not create guest sessions.

For local registered-customer verification only, stop the server, select an
existing **synthetic** active app_users.public_id on the test branch, then run:

```powershell
$env:RETROBITES_LOCAL_CUSTOMER_AUTH = '1'
$env:RETROBITES_LOCAL_CUSTOMER_PUBLIC_ID = Read-Host 'Existing synthetic active customer public_id'
$env:RETROBITES_LOCAL_CUSTOMER_TOKEN = Read-Host 'Local test bearer secret of at least 32 characters'
& $python -m backend.retrobites.cart_app
```

This explicit local mapping is not production authentication. Deployment must
inject a trusted Authenticator into `create_cart_app(authenticator=...)`.
Registered login/session issuance has no existing schema/API implementation and
is not introduced here. No special fields from backend/.env.example are needed.
`RETROBITES_DATABASE_URL` is an alternative; `DATABASE_URL` takes precedence.

## HTTP and actual server-restart check

In a second PowerShell window, use either the configured local customer credential
or a pre-issued guest token whose digest is in an unexpired guest_sessions row:

```powershell
$base = 'http://127.0.0.1:8000'
# Choose ONE credential form:
$headers = @{ Authorization = 'Bearer ' + (Read-Host 'Same local customer test bearer secret') }
# Guest alternative: replace $headers with the following:
# $headers = @{ 'X-Guest-Session' = (Read-Host 'Existing synthetic guest session token') }

$created = Invoke-RestMethod -Method Post -Uri "$base/api/carts" -Headers $headers
$cartId = $created.cart.id
$headers['X-Cart-Token'] = $created.accessToken
$menu = Invoke-RestMethod -Method Get -Uri "$base/api/menu"
$item = $menu.items | Where-Object { $_.available } | Select-Object -First 1
$optionIds = @($item.customizations | Where-Object { $_.available } | ForEach-Object { $_.id })
$payload = @{ menuItemId = $item.id; quantity = 2; optionIds = $optionIds; specialInstructions = 'No salt' } | ConvertTo-Json -Depth 10
$cart = Invoke-RestMethod -Method Post -Uri "$base/api/carts/$cartId/items" -Headers $headers -ContentType 'application/json' -Body $payload
$cart | ConvertTo-Json -Depth 20
```

Stop and restart the server in the first window with the same environment and
startup command. Keep the second window open, then continue there:

```powershell
$cart = Invoke-RestMethod -Method Get -Uri "$base/api/carts/$cartId" -Headers $headers
$cart | ConvertTo-Json -Depth 20
$quoteBody = @{ cartId = $cartId; cartRevision = $cart.revision; fulfillment = @{ type = 'pickup' } } | ConvertTo-Json -Depth 10
Invoke-RestMethod -Method Post -Uri "$base/api/pricing/quote" -Headers $headers -ContentType 'application/json' -Body $quoteBody | ConvertTo-Json -Depth 20
$lineId = $cart.items[0].id
Invoke-RestMethod -Method Patch -Uri "$base/api/carts/$cartId/items/$lineId" -Headers $headers -ContentType 'application/json' -Body '{"quantity":3}' | ConvertTo-Json -Depth 20
Invoke-RestMethod -Method Delete -Uri "$base/api/carts/$cartId/items/$lineId" -Headers $headers | ConvertTo-Json -Depth 20
```

Options and special instructions are selected on add. The existing PATCH body
accepts quantity only; changing other selections requires removing/re-adding the
line. Quotes use current PostgreSQL prices plus option adjustments, never client
totals. Existing default tax, fee and discount policy remains zero pending owner
approval; inject approved PricingConfig values for deployment. The quote is
provisional and does not initiate checkout. The manual HTTP example leaves its
empty cart and credential in the test database to demonstrate persistence.
