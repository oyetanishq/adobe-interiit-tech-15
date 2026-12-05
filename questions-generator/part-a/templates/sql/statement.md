# Revenue by City

A shop keeps two tables.

**customers**

| column | type | meaning |
| --- | --- | --- |
| customer_id | integer | unique id |
| name | text | customer name |
| city | text | where the customer lives |

**orders**

| column | type | meaning |
| --- | --- | --- |
| order_id | integer | unique id |
| customer_id | integer | who placed the order (→ customers.customer_id) |
| order_date | date | when it was placed |
| amount | decimal | order value in ₹ |
| status | text | `delivered`, `cancelled` or `pending` |

Write **one SQL query** that reports, for each city, how many **delivered** orders its customers placed and the total revenue of those orders.

- Only count orders whose `status` is `delivered`.
- Only include cities with **at least 3** delivered orders.
- Columns, in this order: `city`, `orders` (the count), `revenue` (the sum of `amount`, rounded to 2 decimals).
- Sort by `revenue`, highest first.

## Example

On the sample data, the first rows of the result are:

```text
city       orders  revenue
Bengaluru  5       29656.04
Delhi      5       27075.24
```

Your query is also run on a larger hidden dataset with the same tables. It runs in DuckDB, so standard SQL works: `JOIN`, `GROUP BY`, `HAVING`, `ORDER BY`, window functions and `WITH`.
