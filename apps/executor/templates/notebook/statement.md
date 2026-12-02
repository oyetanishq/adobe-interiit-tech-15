# Clean a Sales File

`sales.csv` is in the notebook's working folder. It has the columns `sale_id`, `date`, `region`, `product` and `amount`, but the data is messy:

- some rows have no `amount`;
- `region` is written inconsistently (`north`, ` North`, `SOUTH `, …).

Write a notebook that defines these three variables:

1. **`clean`**: a pandas DataFrame with the columns `sale_id`, `region`, `product` and `amount`:
   - rows without an `amount` removed;
   - `region` trimmed of spaces and in title case (`North`, `South`, `East`, `West`).
2. **`total_revenue`**: the sum of `amount` over `clean`, as a number rounded to 2 decimals.
3. **`top_region`**: the name of the region with the highest total `amount`, for example `"North"`.

Start with:

```python
import pandas as pd
sales = pd.read_csv("sales.csv")
```

pandas, numpy and matplotlib are available. Charts you draw are shown with your results but are not marked. Your cells run in order from the top, like *Run all* in Jupyter; IPython magics such as `%pip` and `!ls` are not available.
