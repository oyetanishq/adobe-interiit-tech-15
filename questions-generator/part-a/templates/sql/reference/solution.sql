-- Revenue per city from delivered orders, cities with at least 3 delivered orders, highest first.
SELECT c.city,
       COUNT(*)                 AS orders,
       ROUND(SUM(o.amount), 2)  AS revenue
FROM orders o
JOIN customers c ON c.customer_id = o.customer_id
WHERE o.status = 'delivered'
GROUP BY c.city
HAVING COUNT(*) >= 3
ORDER BY revenue DESC
