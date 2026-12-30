# Smart Bidding — Google Ads

## What Is Smart Bidding?

Smart Bidding uses machine learning to optimize bids in real-time for each auction. Google considers signals like device, location, time of day, remarketing list, browser, language, and OS to set the optimal bid.

## Strategies

### Maximize Clicks
- **Goal:** Get the most clicks within your budget
- **Requirements:** None (works immediately)
- **Best for:** New campaigns, traffic-focused campaigns, building keyword data
- **Learning period:** Minimal (1-3 days)
- **Limitation:** No conversion optimization — may attract low-quality clicks


### Maximize Conversions
- **Goal:** Get the most conversions within your budget
- **Requirements:** Conversion tracking set up (purchase from GA4 ✅)
- **Best for:** Campaigns with some conversion history, growth phase
- **Learning period:** 7-14 days
- **Limitation:** May increase CPA to maximize volume


### Maximize Conversion Value
- **Goal:** Get the most total conversion value within your budget
- **Requirements:** Conversion tracking with value data
- **Best for:** Ecommerce with varying order values
- **Learning period:** 7-14 days
- **Consideration:** Requires accurate purchase value reporting in GA4

### Target CPA (Cost Per Acquisition)
- **Goal:** Get conversions at or below a target cost
- **Requirements:** ≥30 conversions in the last 30 days
- **Best for:** Stable campaigns where you know your target CPA
- **Learning period:** 14-21 days
- **How to set target:** Start with historical average CPA, then reduce 10-15% gradually


### Target ROAS (Return On Ad Spend)
- **Goal:** Get conversions at or above a target ROAS
- **Requirements:** ≥50 conversions in the last 30 days with value tracking
- **Best for:** Mature ecommerce campaigns optimizing for revenue
- **Learning period:** 14-21 days
- **How to set target:** Use Google's reported ROAS average as starting point, adjust based on real ROAS from the sales system

## Learning Phase

When you change a bid strategy (or create a new campaign), Google enters a learning period:

### What Happens During Learning
- Performance fluctuates significantly (sometimes 2-3x normal CPA variation)
- Google is testing different bid levels to understand auction dynamics
- This is NORMAL — do not panic or make changes

### Duration
- Maximize Clicks: 1-3 days
- Maximize Conversions: 7-14 days
- Target CPA: 14-21 days
- Target ROAS: 14-21 days

### Rules During Learning
1. **DO NOT change bids, budgets, or targeting** — each change restarts learning
2. **DO NOT pause and unpause** — this also restarts learning
3. **DO NOT judge performance** during learning — data is unreliable
4. **DO monitor** for obviously broken behavior (zero impressions, budget not spending)

### What Resets Learning
- Budget change >20%
- Bid strategy change
- Significant keyword additions/removals (>30% of keywords)
- Conversion action changes
- Campaign setting changes (targeting, location, schedule)

## Migration Path

| Phase | Brand | Category | Navigation |
|---|---|---|---|
| Now (launch) | Maximize Conversions | Maximize Clicks | Maximize Clicks |
| Month 2 (if ≥15 conv) | Maximize Conversions | Maximize Conversions | Maximize Clicks |
| Month 3+ (if ≥30 conv) | Target CPA | Maximize Conversions | Maximize Clicks |
| Month 6+ (if ≥50 conv + value) | Target ROAS | Target CPA | Maximize Conversions |

**Key decision point:** When to switch depends on conversion volume from Google Ads specifically (not total site conversions). Monitor weekly.
