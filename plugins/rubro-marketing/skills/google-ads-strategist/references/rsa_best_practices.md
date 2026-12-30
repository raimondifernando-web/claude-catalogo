# RSA Best Practices — Responsive Search Ads

## Format Constraints

| Element | Limit | Count |
|---|---|---|
| Headlines (Títulos) | 30 characters max | Up to 15 |
| Descriptions (Descripciones) | 90 characters max | Up to 4 |
| Final URL | Valid landing page | 1 |
| Display path | 15 chars per segment | 2 segments |

**Minimum required:** 3 headlines + 2 descriptions
**Recommended:** 15 headlines + 4 descriptions (Google tests more combinations)

## How RSAs Work

Google combines your headlines and descriptions into different ad variations. With 15 headlines and 4 descriptions, Google can create thousands of unique combinations. The system learns which combinations perform best for different:
- Search queries
- Devices (mobile vs desktop)
- Locations
- Times of day
- Audiences

## Headline Strategy (15 Slots)

### Distribution by Angle

| Slot Range | Angle | Purpose | Example |
|---|---|---|---|
| 1-3 | Brand identity | Name recognition, positioning | "Acme — Tienda Oficial" |
| 4-6 | Product/category | What you sell | "Remeras, Camperas y Mas" |
| 7-9 | Trust/proof | Credibility signals | "Garantia Oficial" |
| 10-12 | Seasonal/collection | Timely relevance | "Coleccion Winter 26 Disponible" |
| 13-15 | CTA/logistics | Drive action | "Compra Online — Envio Rapido" |

### Writing Rules

1. **Include keyword in at least 2-3 headlines** — improves Ad Relevance component of Quality Score
2. **Vary phrasing** — don't repeat the same idea in different words
3. **Mix lengths** — some short (15-20 chars), some long (25-30 chars)
4. **Include numbers** — "20 Anios", "50 Categorias" catch attention
5. **Use title case** in Spanish — capitalize first letter of each word
6. **Avoid redundancy** — each headline should add new information

### Common Mistakes

- ❌ Using all 15 headlines to say the same thing differently
- ❌ Headlines that only make sense in sequence (Google shuffles them)
- ❌ Headlines that contradict each other when combined
- ❌ Exceeding 30 characters (ad gets rejected)
- ❌ Using prohibited brand vocabulary

## Description Strategy (4 Slots)

Each description should work independently — Google may show 1 or 2 descriptions, in any order.

| Slot | Content Focus | Example Approach |
|---|---|---|
| 1 | Core value proposition | Who we are + what we offer |
| 2 | Social proof / history | Years, certifications, community |
| 3 | Product range | Categories available |
| 4 | CTA + logistics | Shipping, online store, action |

### Writing Rules

1. **Each description must stand alone** — it may appear without the others
2. **Include a CTA in at least one description** — "Explora", "Compra", "Descubri"
3. **Mention shipping/logistics in one** — reduces friction
4. **Include differentiators** — certifications, years, origin

## Pinning

Pinning forces a headline or description to always appear in a specific position.

### Position Mechanics
- **Position 1:** First headline shown (most visible)
- **Position 2:** Second headline shown
- **Position 3:** Third headline (only shows in expanded format)

### When to Pin
- **Pin brand name to Position 1** if brand recognition is priority
- **Pin CTA to Position 3** for consistent call-to-action
- **Pin compliance text** when legally required

### When NOT to Pin
- Default recommendation: **don't pin anything**
- Pinning reduces Google's ability to optimize combinations
- More pinning = fewer tested combinations = potentially lower CTR
- Exception: brand or regulatory requirements

### Typical choice
- **Position 1:** Pin the brand headline (brand recognition)
- **Position 2-3:** No pinning — let Google optimize
- **Descriptions:** No pinning

## Ad Strength Indicator

Google rates your RSA's "Ad Strength" from Poor to Excellent. This is a GUIDE, not a ranking factor.

| Rating | Meaning | Action |
|---|---|---|
| Excellent | Many unique, relevant headlines/descriptions | Maintain |
| Good | Decent variety | Consider adding 1-2 more unique headlines |
| Average | Some variety but room to improve | Add more diverse headlines |
| Poor | Too few headlines or too similar | Add unique headlines with different angles |

**Important:** Ad Strength does NOT directly affect ad rank. A "Poor" ad with high QS keywords can outperform an "Excellent" ad with low QS. Focus on Quality Score first.

## Display Path

The display URL shows: `dominio.com/path1/path2`

Recommendations:
- Path 1: Category or brand term ("tienda" or "action-sport")
- Path 2: Specific product or collection ("winter-26" or "remeras")
- These are DISPLAY only — they don't affect the actual landing page URL
