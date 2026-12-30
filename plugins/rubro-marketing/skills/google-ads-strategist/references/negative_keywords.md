# Negative Keywords — Google Ads

## What Are Negative Keywords?

Negative keywords prevent your ads from showing for irrelevant searches. They reduce wasted spend and improve campaign efficiency.

## Levels of Application

| Level | Scope | When to Use |
|---|---|---|
| Account | Applies to ALL campaigns | Universal exclusions (brand-name confusion, gratis, etc.) |
| Campaign | Applies to one campaign | Campaign-specific exclusions |
| Ad Group | Applies to one ad group | Prevent cross-group cannibalization |

## Match Types for Negatives

Negative match types work DIFFERENTLY from regular match types:

### Negative Broad (default): gratis
Blocks queries containing ALL words in the negative, in any order.
- "ropa gratis" → blocked ✅
- "envio gratis acme" → blocked ✅
- "gratis" → blocked ✅
- "ropa gratuita" → NOT blocked ❌ (no close variants for negatives)

### Negative Phrase: "ropa usada"
Blocks queries containing the exact phrase in order.
- "comprar ropa usada" → blocked ✅
- "ropa usada argentina" → blocked ✅
- "ropa de segunda usada" → NOT blocked ❌ (words between break phrase)

### Negative Exact: [ropa usada]
Blocks ONLY this exact query.
- "ropa usada" → blocked ✅
- "ropa usada argentina" → NOT blocked ❌

**Important difference from regular keywords:** Negative keywords do NOT match close variants, misspellings, or synonyms. "gratis" won't block "gratuito". You need to add both.

## Listas por nivel

- **Cuenta:** confusión de nombre de marca, intención equivocada, categorías que no se venden, eventos vencidos, búsquedas de empleo.
- **Campaña:** en las campañas de categoría y navegación, poné la marca como negativa para que no le compitan a la campaña de marca.

Los términos concretos salen del proyecto.

## Maintenance Workflow

### Weekly (first month)
1. Open Search Terms report for each campaign
2. Look for irrelevant queries with impressions >10
3. Add as negative keywords at appropriate level
4. Check for new patterns (e.g., a new trending irrelevant term)

### Monthly (ongoing)
1. Review negative keyword list for over-blocking
2. Check if any negatives are blocking legitimate traffic
3. Add seasonal negatives (expired sales, old events)
4. Remove temporary negatives when no longer needed

## Negative Keyword Lists (Shared)

Google Ads allows creating shared negative keyword lists that apply across campaigns. Recommended lists:

1. **Brand confusion** — other meanings of the brand name
2. **Wrong Intent** — gratis, usado, al por mayor, etc.
3. **Wrong Category** — calzado, joyas, cosméticos, etc.
4. **Expired Events** — old promotions and events

Shared lists save time and ensure consistency across campaigns.
