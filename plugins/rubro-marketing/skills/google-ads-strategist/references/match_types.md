# Match Types — Google Ads Keywords

## Overview

Match types control which search queries trigger your ads. From most restrictive to most broad:

## Exact Match: [keyword]

**Behavior:** Shows ads for searches that have the same meaning as the keyword. Includes close variants (misspellings, singular/plural, abbreviations, reorderings).

**Example:** `[acme deportes]` matches:
- "acme deportes" ✅
- "acme deportes." ✅ (punctuation)
- "acmedeportes" ✅ (close variant)
- "deportes acme" ✅ (reordering)
- "ropa acme deportes" ❌ (additional words change intent)

**When to use:**
- Brand terms — highest intent, protect brand searches
- High-value product queries with clear purchase intent
- Keywords where you want maximum control over spend

**Brand keywords:** always use Exact for core brand terms (name, domain, abbreviation).

## Phrase Match: "keyword"

**Behavior:** Shows ads for searches that include the meaning of the keyword. Can have additional words before or after, but the core meaning must be preserved.

**Example:** `"acme remeras"` matches:
- "acme remeras" ✅
- "comprar acme remeras" ✅ (additional word, same intent)
- "acme remeras hombre" ✅ (qualifier added)
- "remeras baratas online" ❌ (different meaning, no brand)

**When to use:**
- Brand + product combinations
- Category terms with geographic qualifiers
- When you want controlled expansion beyond exact

## Broad Match: keyword

**Behavior:** Shows ads for searches that Google considers related to the keyword. Can include synonyms, related searches, and queries with different wording but similar intent.

**Example:** `ropa action sport` could match:
- "ropa action sport" ✅
- "ropa deportiva argentina" ⚠️ (related but different)
- "indumentaria para hacer deporte" ⚠️ (Google's interpretation)
- "zapatillas running" ❌ (too broad, but Google might match it)

**When to use:**
- ONLY with Smart Bidding (Target CPA or Target ROAS)
- ONLY with comprehensive negative keyword lists
- ONLY when you have sufficient conversion data (50+ conversions/month)
- ONLY in SKAG structure (one keyword per ad group)

**Default:** no Broad Match without enough conversion history.

## Decision Matrix

| Scenario | Match Type | Reason |
|---|---|---|
| Brand name searches | Exact | Maximum control, highest intent |
| Brand + specific product | Phrase | Capture variations like "comprar acme remeras" |
| Category without brand | Phrase | Controlled expansion with geographic qualifiers |
| Competitor alternatives | Phrase | Capture "alternativa a [competitor]" variations |
| Discovery / scale (future) | Broad + Smart Bidding | Only when conversion data is sufficient |

## Close Variants (Apply to Exact and Phrase)

Google automatically matches close variants:
- Misspellings: "acme" → "acmee"
- Singular/plural: "remera" → "remeras"
- Abbreviations: brand name → its initials (sometimes)
- Accents: "remera" → "reméra"
- Function words: "ropa de action sport" → "ropa action sport"

**Important:** Close variants can sometimes match unintended queries. Monitor Search Terms report weekly for the first month.

## Negative Keywords

Negative keywords prevent ads from showing for irrelevant searches. They also use match types:

- **Negative Exact [gratis]:** Blocks only "gratis"
- **Negative Phrase "ropa usada":** Blocks any query containing "ropa usada"
- **Negative Broad gratis:** Blocks any query containing the word "gratis" in any position

**Recommendation for negatives:** Use Phrase and Broad negatives (they're more restrictive in negative context, which is what you want).
