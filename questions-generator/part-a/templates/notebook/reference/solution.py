import pandas as pd

sales = pd.read_csv("sales.csv")
sales.head()
# ── cell ──
clean = sales.dropna(subset=["amount"]).copy()
clean["region"] = clean["region"].str.strip().str.title()
clean = clean[["sale_id", "region", "product", "amount"]]
clean.head()
# ── cell ──
total_revenue = round(float(clean["amount"].sum()), 2)
by_region = clean.groupby("region")["amount"].sum().sort_values(ascending=False)
top_region = by_region.index[0]
by_region.plot.bar(title="Revenue by region")
print(total_revenue, top_region)
