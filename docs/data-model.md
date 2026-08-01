# Data model

Every normalized measurement carries a value, unit, source path, source
timestamp when available, freshness, and confidence.

Power is stored in watts and energy in watt-hours. Directional grid flow is
represented with separate non-negative import and export values. Unknown values
are null, never zero-filled.

For a no-battery system, the balance check is:

```text
home load ≈ solar + grid import - grid export
```

This equation is a consistency check, not a license to manufacture a missing
meter reading. A derived value must be labeled `derived` and include its source
terms.

