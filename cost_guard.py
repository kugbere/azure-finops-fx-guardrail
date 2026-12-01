import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

HOURS_PER_MONTH = 730
AZURE_PRICES_URL = "https://prices.azure.com/api/retail/prices"
FX_API_URL = "https://open.er-api.com/v6/latest/USD"
USER_AGENT = "azure-finops-fx-guardrail/1.0"


def fetch_json(url: str, timeout: int = 20) -> dict:
    """Fetch JSON from a public HTTPS endpoint using Python's standard library."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def select_vm_hourly_price(items: list, os_type: str) -> float:
    """Select the standard pay-as-you-go hourly VM price matching the requested OS."""
    is_windows = os_type.strip().lower() == "windows"
    matches = []

    for item in items:
        sku_name = item.get("skuName", "")
        meter_name = item.get("meterName", "")
        product_name = item.get("productName", "")
        unit = item.get("unitOfMeasure", "")
        price = item.get("retailPrice", 0)

        if "Spot" in sku_name or "Low Priority" in sku_name:
            continue
        if "Spot" in meter_name or "Low Priority" in meter_name:
            continue
        if unit != "1 Hour" or price <= 0:
            continue

        product_is_windows = "Windows" in product_name
        if product_is_windows == is_windows:
            matches.append(float(price))

    if not matches:
        raise ValueError(f"No matching pay-as-you-go hourly price found for OS '{os_type}'.")

    return min(matches)


def fetch_azure_vm_price(region: str, sku: str, os_type: str) -> float:
    """Query Microsoft's free public Azure Retail Prices API for a VM's hourly rate."""
    odata_filter = (
        f"serviceName eq 'Virtual Machines' "
        f"and armRegionName eq '{region}' "
        f"and armSkuName eq '{sku}' "
        f"and priceType eq 'Consumption'"
    )
    query = urllib.parse.urlencode({"$filter": odata_filter}, quote_via=urllib.parse.quote)
    url = f"{AZURE_PRICES_URL}?{query}"

    collected_items = []
    pages_checked = 0
    while url and pages_checked < 5:
        data = fetch_json(url)
        collected_items.extend(data.get("Items", []))
        url = data.get("NextPageLink")
        pages_checked += 1

    return select_vm_hourly_price(collected_items, os_type)


def fetch_usd_to_ngn_rate() -> tuple:
    """Fetch the live USD to NGN exchange rate from the free ExchangeRate-API."""
    data = fetch_json(FX_API_URL)
    rates = data.get("rates", {})
    if "NGN" not in rates:
        raise ValueError("NGN exchange rate not found in FX API response.")
    rate = float(rates["NGN"])
    updated_utc = data.get("time_last_update_utc", "Unknown")
    return rate, updated_utc


def calculate_monthly_cost(hourly_rate_usd: float, quantity: int, hours: int = HOURS_PER_MONTH) -> float:
    """Calculate monthly USD cost for a given hourly rate and resource quantity."""
    if hourly_rate_usd < 0 or quantity < 0:
        raise ValueError("Hourly rate and quantity must be non-negative.")
    return round(hourly_rate_usd * hours * quantity, 2)


def evaluate_budget(total_usd: float, total_ngn: float, budget_usd: float, budget_ngn: float) -> dict:
    """Compare total projected spend against USD and NGN monthly budget caps."""
    usd_breached = total_usd > budget_usd
    ngn_breached = total_ngn > budget_ngn
    usd_pct = round((total_usd / budget_usd) * 100, 1) if budget_usd > 0 else 0.0
    ngn_pct = round((total_ngn / budget_ngn) * 100, 1) if budget_ngn > 0 else 0.0

    return {
        "passed": not (usd_breached or ngn_breached),
        "usd_breached": usd_breached,
        "ngn_breached": ngn_breached,
        "usd_utilization_pct": usd_pct,
        "ngn_utilization_pct": ngn_pct,
    }


def generate_html_report(report: dict, output_path: str = "site/index.html") -> None:
    """Generate a clean static HTML FinOps dashboard for GitHub Pages."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    status_ok = report["evaluation"]["passed"]
    badge_color = "#16a34a" if status_ok else "#dc2626"
    badge_text = "WITHIN BUDGET (PASSED)" if status_ok else "BUDGET BREACHED (BLOCKED)"

    rows_html = ""
    for item in report["items"]:
        rows_html += f"""
        <tr>
          <td><strong>{item['name']}</strong></td>
          <td>{item['sku']}</td>
          <td>{item['region']}</td>
          <td>{item['os']}</td>
          <td>{item['quantity']}</td>
          <td>${item['hourly_usd']:.4f}</td>
          <td>${item['monthly_usd']:,.2f}</td>
          <td>&#8358;{item['monthly_ngn']:,.2f}</td>
        </tr>"""

    usd_bar = min(report["evaluation"]["usd_utilization_pct"], 100)
    ngn_bar = min(report["evaluation"]["ngn_utilization_pct"], 100)
    usd_bar_color = "#dc2626" if report["evaluation"]["usd_breached"] else "#2563eb"
    ngn_bar_color = "#dc2626" if report["evaluation"]["ngn_breached"] else "#0d9488"

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Azure FinOps &amp; FX Cost Guardrail</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 32px 16px; }}
    .container {{ max-width: 960px; margin: 0 auto; }}
    .header {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 24px; }}
    .badge {{ background: {badge_color}; color: #fff; padding: 8px 16px; border-radius: 999px; font-weight: 700; font-size: 0.9rem; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 16px; margin-bottom: 24px; }}
    .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 18px; }}
    .label {{ color: #94a3b8; font-size: 0.85rem; margin-bottom: 6px; }}
    .value {{ font-size: 1.5rem; font-weight: 700; }}
    .sub {{ color: #94a3b8; font-size: 0.82rem; margin-top: 6px; }}
    .bar-bg {{ background: #334155; height: 8px; border-radius: 999px; overflow: hidden; margin-top: 10px; }}
    .bar-fill {{ height: 100%; border-radius: 999px; }}
    table {{ width: 100%; border-collapse: collapse; background: #1e293b; border-radius: 12px; overflow: hidden; border: 1px solid #334155; }}
    th, td {{ padding: 12px 14px; text-align: left; border-bottom: 1px solid #334155; font-size: 0.9rem; }}
    th {{ background: #0b1220; color: #94a3b8; text-transform: uppercase; font-size: 0.75rem; letter-spacing: 0.05em; }}
    .footer {{ margin-top: 20px; color: #64748b; font-size: 0.8rem; text-align: center; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <div>
        <h1 style="margin:0;">Azure FinOps &amp; FX Cost Guardrail</h1>
        <p style="margin:6px 0 0; color:#94a3b8;">Workload: {report['project_name']}</p>
      </div>
      <div class="badge">{badge_text}</div>
    </div>

    <div class="grid">
      <div class="card">
        <div class="label">Projected Monthly Spend (USD)</div>
        <div class="value">${report['total_usd']:,.2f}</div>
        <div class="sub">Cap: ${report['budget_usd']:,.2f} ({report['evaluation']['usd_utilization_pct']}%)</div>
        <div class="bar-bg"><div class="bar-fill" style="width:{usd_bar}%; background:{usd_bar_color};"></div></div>
      </div>
      <div class="card">
        <div class="label">Projected Monthly Spend (NGN)</div>
        <div class="value">&#8358;{report['total_ngn']:,.2f}</div>
        <div class="sub">Cap: &#8358;{report['budget_ngn']:,.2f} ({report['evaluation']['ngn_utilization_pct']}%)</div>
        <div class="bar-bg"><div class="bar-fill" style="width:{ngn_bar}%; background:{ngn_bar_color};"></div></div>
      </div>
      <div class="card">
        <div class="label">Live FX Rate (USD / NGN)</div>
        <div class="value">&#8358;{report['fx_rate']:,.2f}</div>
        <div class="sub">FX Updated: {report['fx_updated_utc']}</div>
      </div>
    </div>

    <table>
      <thead>
        <tr>
          <th>Resource</th>
          <th>SKU</th>
          <th>Region</th>
          <th>OS</th>
          <th>Qty</th>
          <th>Hourly (USD)</th>
          <th>Monthly (USD)</th>
          <th>Monthly (NGN)</th>
        </tr>
      </thead>
      <tbody>{rows_html}
      </tbody>
    </table>

    <div class="footer">
      Generated automatically via GitHub Actions on {report['generated_at_utc']} &bull; Pricing Source: Azure Retail Prices API &bull; 730 hrs/month
    </div>
  </div>
</body>
</html>
"""
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html)


def write_github_summary(report: dict) -> None:
    """Append a Markdown summary to the GitHub Actions job summary page if available."""
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_path:
        return

    status = "PASSED" if report["evaluation"]["passed"] else "FAILED (BUDGET BREACHED)"
    lines = [
        f"## Azure FinOps & FX Guardrail: {status}",
        "",
        f"- **Workload:** {report['project_name']}",
        f"- **Live FX Rate:** 1 USD = {report['fx_rate']:,.2f} NGN",
        f"- **Monthly USD Spend:** ${report['total_usd']:,.2f} / ${report['budget_usd']:,.2f} ({report['evaluation']['usd_utilization_pct']}%)",
        f"- **Monthly NGN Spend:** NGN {report['total_ngn']:,.2f} / NGN {report['budget_ngn']:,.2f} ({report['evaluation']['ngn_utilization_pct']}%)",
        "",
        "| Resource | SKU | Region | OS | Qty | Monthly USD | Monthly NGN |",
        "| :--- | :--- | :--- | :--- | :---: | ---: | ---: |",
    ]
    for item in report["items"]:
        lines.append(
            f"| {item['name']} | {item['sku']} | {item['region']} | {item['os']} "
            f"| {item['quantity']} | ${item['monthly_usd']:,.2f} | NGN {item['monthly_ngn']:,.2f} |"
        )

    with open(summary_path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def run_audit(config_path: str = "infrastructure.json", output_html: str = "site/index.html") -> dict:
    """Run the full FinOps cost and FX audit."""
    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    fx_rate, fx_updated = fetch_usd_to_ngn_rate()
    items = []
    total_usd = 0.0

    for res in config["resources"]:
        hourly_usd = fetch_azure_vm_price(res["region"], res["sku"], res["os"])
        monthly_usd = calculate_monthly_cost(hourly_usd, res["quantity"])
        monthly_ngn = round(monthly_usd * fx_rate, 2)
        total_usd = round(total_usd + monthly_usd, 2)

        items.append({
            "name": res["name"],
            "sku": res["sku"],
            "region": res["region"],
            "os": res["os"],
            "quantity": res["quantity"],
            "hourly_usd": hourly_usd,
            "monthly_usd": monthly_usd,
            "monthly_ngn": monthly_ngn,
        })

    total_ngn = round(total_usd * fx_rate, 2)
    evaluation = evaluate_budget(
        total_usd,
        total_ngn,
        float(config["monthly_budget_usd"]),
        float(config["monthly_budget_ngn"]),
    )

    report = {
        "project_name": config["project_name"],
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "fx_rate": fx_rate,
        "fx_updated_utc": fx_updated,
        "budget_usd": float(config["monthly_budget_usd"]),
        "budget_ngn": float(config["monthly_budget_ngn"]),
        "total_usd": total_usd,
        "total_ngn": total_ngn,
        "evaluation": evaluation,
        "items": items,
    }

    generate_html_report(report, output_html)
    write_github_summary(report)
    return report


def main() -> None:
    report_only = "--report-only" in sys.argv
    report = run_audit()

    print(f"Workload: {report['project_name']}")
    print(f"Live FX Rate: 1 USD = {report['fx_rate']:,.2f} NGN")
    print(f"Total Monthly USD: ${report['total_usd']:,.2f} (Budget: ${report['budget_usd']:,.2f})")
    print(f"Total Monthly NGN: NGN {report['total_ngn']:,.2f} (Budget: NGN {report['budget_ngn']:,.2f})")

    if not report["evaluation"]["passed"]:
        print("FAIL: Projected cloud spend exceeds the configured budget guardrail!")
        if not report_only:
            sys.exit(1)
    else:
        print("PASS: Projected cloud spend is within USD and NGN budget limits.")


if __name__ == "__main__":
    main()
