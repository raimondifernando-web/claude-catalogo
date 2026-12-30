# Account Structure — Google Ads

## Hierarchy

```
Account (customer ID)
└── Campaign (budget, bidding, targeting)
    └── Ad Group (theme, keywords, ads)
        ├── Keywords (what triggers ads)
        └── Ads / RSAs (what users see)
```

## Campaign Level

Each campaign has its own:
- **Budget** (daily spend limit)
- **Bid strategy** (how to optimize bids)
- **Targeting** (location, language, schedule)
- **Campaign type** (Search, Display, Shopping, PMax, Video)

### Naming Convention
```
[TYPE] [MARKET] [PURPOSE] [DETAIL]
```
Examples:
- `SEARCH <PAÍS> RETAIL PERMANENTE`
- `SEARCH <PAÍS> TRÁFICO GENERAL`
- `PMAX <PAÍS> CONVERSIONES`

### Campaign Organization Principles

1. **One objective per campaign** — don't mix brand protection with category prospecting
2. **Separate by bid strategy** — campaigns using different strategies need different campaigns
3. **Separate by budget need** — brand (small, efficient) vs category (larger, exploratory)

## Ad Group Level

Each ad group contains:
- Keywords sharing ONE theme/intent
- RSA ads matching that theme
- Landing page URL matching the intent

### Ad Group Naming Convention
```
[INTENT TYPE] — [MATCH TYPE or THEME]
```
Examples:
- `Marca — Exacta` (brand, exact match)
- `Marca + Producto` (brand + product combos)
- `Action Sport — Categoría` (category terms)
- `Sostenibilidad — Certificación` (sustainability angle)

### Ad Group Organization Principles (SKAG-inspired)

1. **One intent per ad group** — all keywords should trigger the same type of ad
2. **Tight keyword themes** — 5-15 keywords per group, all related
3. **Match ad copy to keywords** — RSA titles should include keyword themes
4. **Match landing page to intent** — brand → `/shop`, product → `/shop/category/...`

## Anti-Patterns to Avoid

1. **Keyword dumping** — throwing 1000+ keywords in one ad group
2. **Cross-campaign cannibalization** — same keywords in multiple campaigns competing against each other
3. **Mismatched intent** — category keywords in brand ad groups (or vice versa)
4. **Broad match without control** — broad keywords without negatives = budget waste
5. **One RSA for everything** — each ad group should have RSAs matching its specific theme
6. **Stale campaigns** — event/seasonal campaigns left active after the event ends

## Budget Allocation Framework

| Campaign Type | % of Total Budget | Rationale |
|---|---|---|
| Brand | 40-50% | Highest intent, best ROAS, protect brand |
| Category | 30-35% | Growth, new customer acquisition |
| Navigation | 10-15% | Return traffic, retargeting |
| PMax | 15-20% | Full-funnel discovery |

