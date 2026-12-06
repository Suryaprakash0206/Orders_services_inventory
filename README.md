# Orders_services_inventory

A backend built with Python, FastAPI, SQLAlchemy, and PostgreSQL for managing products, carts, stock reservations, orders, and simulated payments.

**Verified result:** When 20 customers tried to buy 5 available keyboards, exactly 5 checkouts succeeded, 15 returned HTTP 409, and stock reached 0. The five order IDs returned by the API matched the five orders saved in PostgreSQL.

## Features

- Atomic stock reservation prevents overselling during concurrent checkout.
- Checkout saves the order, snapshots item prices, reserves stock, and records an email event in one transaction.
- Payment idempotency keys let customers retry a timed-out payment safely. A confirmed decline restores reserved stock exactly once.
- Order state checks reject invalid actions, such as shipping an unpaid order.
- A transactional outbox feeds background jobs for confirmation emails and invoices.
- Invoice jobs use retry backoff and enter a dead-letter queue after three failures.
- Product version checks prevent one editor from overwriting another editor’s changes.

## Setup on Windows

### 1. Clone and install

For a fresh checkout, run:

```powershell
git clone https://github.com/Suryaprakash0206/Orders_services_inventory.git
cd Orders_services_inventory
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If you already have the project and its `.venv`, start at the next step.

### 2. Connect PostgreSQL

The project uses database `order_inventory` on `localhost`, port `5433`, with the PostgreSQL user `postgres`. If your installation uses another port or username, update `app/database.py`.

For a fresh installation, open the pgAdmin Query Tool on the `postgres` database and run once:

```sql
CREATE DATABASE order_inventory;
```

In PowerShell, enter your PostgreSQL password and initialize the tables:

```powershell
$env:DB_PASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host "PostgreSQL password" -AsSecureString)).Password
.\.venv\Scripts\python.exe -m app.database
```

### 3. Start the API

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Open [Swagger UI](http://127.0.0.1:8000/docs) to try the endpoints. Use [the health endpoint](http://127.0.0.1:8000/health) to check that the server is running.

## Try one purchase

Use the IDs returned by each request. Prices are stored in integer paise.

| Action | Endpoint | Input or result |
|---|---|---|
| Create a product | `POST /products` | `{"name":"Keyboard","stock":5,"price_paise":49950}` |
| Create a cart | `POST /carts` | Returns a cart ID |
| Add two keyboards | `PUT /carts/{cart_id}/items/{product_id}` | `{"quantity":2}` |
| Check out | `POST /carts/{cart_id}/checkout` | Reserves stock and returns a pending order ID |
| Read the total | `GET /orders/{order_id}/total` | Two keyboards cost 99900 paise |
| Prepare payment | `POST /orders/{order_id}/payment-attempts` | Supply a fresh `idempotency-key` header |
| Pay | `POST /orders/{order_id}/pay` | Reuse the same key; the order becomes paid |
| Ship | `POST /orders/{order_id}/ship` | The paid order becomes shipped |

## Run background workers

Open a second PowerShell terminal in the project folder and set `DB_PASSWORD` there too. Each command processes one eligible item.

```powershell
# Publish one outbox event as a background job
.\.venv\Scripts\python.exe -m app.workers.outbox

# Deliver one order confirmation to the simulated mailbox
.\.venv\Scripts\python.exe -m app.workers.jobs

# Generate one invoice
.\.venv\Scripts\python.exe -c "from app.workers.jobs import process_one_invoice; print(process_one_invoice())"
```

Checkout and payment create separate events. Run the outbox command once per pending event before processing its job.

## Run the tests

Use a local development database with `DB_PASSWORD` set. The checkout test creates new records for inspection in pgAdmin.

```powershell
.\.venv\Scripts\python.exe -m pip install pytest httpx
.\.venv\Scripts\python.exe -m pytest tests/test_inventory.py -q
.\.venv\Scripts\python.exe -m pytest tests/test_checkout_concurrency.py -q
```

## Concurrency demonstrations

Run these from the project root to compare the failure with its fix:

```powershell
# Reproduce overselling, then prevent it with an atomic update
.\.venv\Scripts\python.exe -m demos.naive_reservation
.\.venv\Scripts\python.exe -m demos.atomic_reservation

# Compare pessimistic and optimistic locking
.\.venv\Scripts\python.exe -m demos.locked_reservation
.\.venv\Scripts\python.exe -m demos.optimistic_reservation

# Reproduce a deadlock, then acquire locks in a consistent order
.\.venv\Scripts\python.exe -m demos.deadlock_transfer
.\.venv\Scripts\python.exe -m demos.ordered_transfer

# Reproduce write skew, then protect the rule with Serializable isolation
.\.venv\Scripts\python.exe -m demos.write_skew
.\.venv\Scripts\python.exe -m demos.serializable_reservation
```

## Project scope

The payment provider and email mailbox are local simulations. Signed payment webhooks, duplicate webhook handling, and cancellation after shipment remain open items.
'@ | Set-Content -Path .\README.md -Encoding utf8
