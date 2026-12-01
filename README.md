# Azure FinOps & FX Cost Guardrail

[![Azure FinOps & FX Guardrail](https://github.com/kugbere/azure-finops-fx-guardrail/actions/workflows/finops.yml/badge.svg)](https://github.com/kugbere/azure-finops-fx-guardrail/actions/workflows/finops.yml)

An automated, zero-cost DevOps FinOps pipeline that calculates monthly Microsoft Azure Virtual Machine costs using live pricing and real-time **USD/NGN** exchange rates—blocking Pull Requests automatically if proposed cloud changes breach USD or Naira budget limits.

**Live Dashboard:** [https://kugbere.github.io/azure-finops-fx-guardrail/](https://kugbere.github.io/azure-finops-fx-guardrail/)

---

## Why This Project Exists

Teams earning in Naira while paying cloud providers in US Dollars face two simultaneous risks: over-provisioned cloud resources and exchange-rate volatility. This pipeline shifts FinOps left by enforcing dual-currency budget guardrails directly inside CI/CD before infrastructure changes ever reach production.

## How It Works

1. **Infrastructure-as-Config:** Cloud workloads and monthly budget caps (`USD` and `NGN`) are declared in `infrastructure.json`.
2. **Automated Testing (CI):** Every push and Pull Request runs unit tests in `test_cost_guard.py` to validate cost math, budget-breach rules, and configuration integrity.
3. **Live Pricing & FX Audit:** `cost_guard.py` queries Microsoft's public **Azure Retail Prices API** (730 hrs/month pay-as-you-go rates) and the live **USD/NGN** rate from **ExchangeRate-API**.
4. **Budget Gatekeeper & Dashboard (CD):** If projected spend exceeds either budget cap, the GitHub Actions workflow fails to block the change. Passing runs on `main` (and daily scheduled runs at 08:00 UTC) automatically publish an updated FinOps dashboard to **GitHub Pages**.

## Project Structure

| File | Purpose |
| :--- | :--- |
| `infrastructure.json` | Defines target Azure VM SKUs, regions, OS types, quantities, and USD/NGN budget limits. |
| `cost_guard.py` | Fetches live Azure retail prices and FX rates, evaluates budget caps, writes the Actions summary, and builds `site/index.html`. |
| `test_cost_guard.py` | Automated `unittest` suite verifying pricing selection, cost calculations, FX breach detection, and JSON schema. |
| `.github/workflows/finops.yml` | GitHub Actions CI/CD workflow for testing, PR budget gating, daily FX checks, and GitHub Pages deployment. |

## Tech Stack (100% Free)

- **Python 3.12** (standard library only — zero third-party packages or API keys)
- **Microsoft Azure Retail Prices API** (`prices.azure.com`)
- **ExchangeRate-API** (`open.er-api.com`)
- **GitHub Actions** & **GitHub Pages**

## Run Locally

```bash
# Run automated unit tests
python -m unittest -v test_cost_guard.py

# Run live FinOps & FX audit and generate site/index.html
python cost_guard.py
