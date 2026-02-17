# Tests

Run all tests:
```bash
pytest tests/ -v
```

## What's tested

**test_watermark.py** - Watermark logic for incremental loading
- New city/endpoint returns None
- Can store and retrieve watermarks
- Re-runs don't duplicate (upsert behavior)
- Each city/endpoint tracked separately

**test_transform.py** - Data transformation
- Place ID generation (e.g., "New York" → "new_york")
- Converting API response to database format
- Weather and air quality DataFrame creation
- Handles missing/empty data
- Keeps rows with partial nulls

The watermark tests use temporary databases so they don't affect your actual data.
