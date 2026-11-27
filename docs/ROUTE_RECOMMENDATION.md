# Route Recommendation Algorithm

> Status: **Approved**: ranking order (A-4), metrics (A-5, A-6), missing weather (A-11, D-014 with modification). Completeness never changes the ranking criteria.
> Implementation target: `backend/trips/domain/recommendation.py` (pure Python)

---

## 1. The Rule

The assessment lists four priorities. Per decision **A-4**, a safety criterion is placed in front of them. The final ordering is:

| # | Criterion | Origin |
|---|---|---|
| 1 | Fewest **No-Travel** miles | A-4 (safety first) |
| 2 | Fewest **Severe** miles | Assessment #1 |
| 3 | Fewest **High** miles | Assessment #2 |
| 4 | Lowest **average risk** | Assessment #3 |
| 5 | Shortest **travel time** | Assessment #4 |

This is a **lexicographic** ordering, not a weighted score. A later criterion is consulted **only** when all earlier criteria tie.

> **Analogy:** sorting a spreadsheet by column A, then B, then C… Or in JS:
> `routes.sort((a, b) => a.noTravel - b.noTravel || a.severe - b.severe || a.high - b.high || a.avg - b.avg || a.time - b.time)`

**When every route has 0 No-Travel miles** (the normal case), criterion 1 is a tie and the ranking is *exactly* the assessment's original four-step ranking.

**Why not a weighted score?** A score like `3×severe + 2×high + time/60` lets a big time saving "buy" Severe miles. Lexicographic ordering guarantees a faster route can never outrank a safer one on criteria 1–4.

**Why No-Travel first?** The original list never mentions No Travel, the worst level. Taken literally, a route with 30 No-Travel miles and 0 Severe miles would beat a route with 1 Severe mile.

## 2. Sort Key

```python
def ranking_key(route) -> tuple:
    s = route.risk_summary
    return (
        round(s.no_travel_miles, 1),                     # 1. safety (A-4)
        round(s.severe_miles, 1),                        # 2.
        round(s.high_miles, 1),                          # 3.
        round(s.average_risk, 2) if s.average_risk is not None else float("inf"),  # 4.
        route.duration_s,                                # 5. integer seconds
        route.provider_index,                            # deterministic final tie-break
    )

ranked = sorted(routes, key=ranking_key)
```

Python compares tuples element by element, so tuple sorting *is* lexicographic ordering, built into the language.

### Why rounding?
Miles come from geometric calculations, so two "equal" routes might show 12.500000001 vs 12.499999998 Severe miles. Without rounding, criterion 2 would always "decide" on float noise and later criteria would never be reached. Rounding to 0.1 mi (≈160 m) and average risk to 0.01 makes ties real ties.

### Why `provider_index` last?
It guarantees a deterministic result (NFR-02) when everything else ties, independent of input order.

### Metric definitions (approved)
- Level miles use **midpoint allocation** (A-5): every route mile is attributed to exactly one checkpoint.
- No-Travel, Severe and High miles are **separate** metrics (criteria 1–3).
- Average risk is **distance-weighted** with scores Low 0 … No Travel 4 (A-6).

### Weather Unavailable (A-11)
- Unavailable miles never count as No-Travel/Severe/High and are excluded from the average. Missing data is never read as Low or as No Travel.
- *Incomplete* checkpoints (some parameters missing) contribute their **known risk** to the **preliminary** level miles and average (D-014). Their miles are also reported as `incomplete_miles`. No extra ranking criterion is added for completeness.
- A route with no levels at all → `average_risk = None` → sorts last on criterion 4.
- Each route reports `coverage_pct`; the ranking itself is not altered by coverage, but the recommendation **status** is (§4).

## 3. Number of routes (D-005)

The ranker works on **1–3 routes**. Fewer than 3 routes is a normal, supported situation: we never manufacture synthetic alternatives. With one route the ranking is trivial, and the reason text says "Only one route is available between these locations."

## 4. Output

```text
recommendation:
  status: "recommended" | "provisional" | "no_safe_route"
  route_id: "r2"
  ranking: ["r2", "r1", "r3"]
  deciding_criterion: "no_travel_miles" | "severe_miles" | "high_miles"
                      | "average_risk" | "duration" | "tie" | "single_route"
  reason: "Route B has 0 Severe miles vs. 25 on Route A, and is 10 min faster than Route C."
```

- `deciding_criterion`: compare the winner with the runner-up and take the first criterion that differs.
- **Status precedence** (highest first):
  1. `no_safe_route`: the winner still has known No-Travel miles > 0 (so every route does). UI: "No route is safe at this departure time — consider a different departure."
  2. `provisional`: weather is incomplete, i.e. **any compared route has coverage < 100%** (any incomplete or unavailable miles on any candidate route, D-014). UI: "Provisional recommendation — weather data is incomplete for X% of Route B; risk metrics are preliminary." The badge reads "Lowest known risk", never "Safe".
  3. `recommended`: complete weather on all routes and no No-Travel miles on the winner.
- **Wording rule (A-11):** the UI never describes a route as "safe" or "clear" when its weather is incomplete.
- Each route in the response also carries `coverage_pct`, `unavailable_miles` and `incomplete_miles`.

## 5. Worked Examples

**Example 1 — normal case (no No-Travel anywhere)**

| Route | No Travel | Severe | High | Avg risk | Duration |
|---|---|---|---|---|---|
| A | 0 | 25.0 | 0 | 1.10 | 9h 40m |
| B | 0 | 0 | 12.5 | 0.80 | 10h 15m |
| C | 0 | 0 | 12.5 | 0.80 | 10h 05m |

Criterion 1 tie → criterion 2: A last → criterion 3 tie (B, C) → criterion 4 tie → criterion 5: C faster.
**Ranking C, B, A**; `deciding_criterion = "duration"`. A is the fastest route overall yet ranks last, which is the intended safety-first behaviour.

**Example 2 — No-Travel gate**

| Route | No Travel | Severe | Duration |
|---|---|---|---|
| A | 12.5 | 0 | 8h |
| B | 0 | 37.5 | 11h |

B wins on criterion 1 despite more Severe miles and 3 extra hours. Status `recommended` (B has 0 No-Travel miles).

**Example 3 — no safe route**: both routes have No-Travel miles → ranked by criteria 1–5, `status = "no_safe_route"`.

**Example 4 — provisional**

| Route | No Travel | Severe | High | Coverage |
|---|---|---|---|---|
| A | 0 | 0 | 0 | 88% (60 mi unavailable) |
| B | 0 | 10 | 0 | 100% |

A ranks first on known data, but its 60 unavailable miles could hide Severe weather, so `status = "provisional"`. The UI shows A as "Lowest known risk (provisional)" with a coverage warning, never as "safe".

## 6. Tests (preview)

- One test per criterion where only that criterion differs (5 tests).
- Earlier criterion dominates later (1 fewer No-Travel mile beats 0 vs 100 Severe miles; 1 fewer Severe mile beats 5 h faster).
- With all No-Travel = 0, result equals a reference implementation of the assessment's original 4-step order.
- Float-noise tie treated as tie.
- `no_safe_route` when all routes have No-Travel miles, and it takes precedence over `provisional`.
- `provisional` when any route has coverage < 100%; `recommended` only at 100% everywhere.
- Unavailable-only route sorts last on criterion 4.
- Midpoint allocation: level miles + unavailable miles = route length.
- 1-route and 2-route inputs.
- Shuffled input order → identical ranking.
