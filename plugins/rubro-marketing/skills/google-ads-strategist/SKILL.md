---
name: google-ads-strategist
description: "Estrategia y mejora de campañas de Google Ads en el buscador: palabras clave, textos de anuncios (RSA), palabras negativas, Quality Score, términos de búsqueda, pujas automáticas y estructura de cuenta. Usar ante «campaña de Google Ads», «palabras clave para Google», «escribime los anuncios de búsqueda», «por qué sale caro el clic», «revisá los términos de búsqueda». Para Meta (Facebook e Instagram) usar meta-ads-analyzer; para pauta en general, ads."
---

# Google Ads Strategy & Optimization Skill

## When to Use This Skill

Use this skill when you need to:
- Research and structure keywords for Google Ads Search campaigns
- Create RSA (Responsive Search Ads) copy aligned to brand identity
- Diagnose Quality Score issues and recommend improvements
- Design campaign and ad group structure
- Analyze Search Terms reports and manage negative keywords
- Select and optimize Smart Bidding strategies
- Evaluate campaign performance and recommend optimizations
- Plan Performance Max campaign structure and asset groups

## Cuándo leer cada referencia (`references/`)

| Archivo | Leelo cuando |
|---|---|
| `account_structure.md` | armes o reordenes campañas y grupos, nombres o reparto de presupuesto |
| `match_types.md` | elijas concordancia de palabras clave |
| `negative_keywords.md` | armes o revises negativas |
| `quality_score.md` | haya Quality Score bajo para diagnosticar |
| `rsa_best_practices.md` | escribas anuncios RSA o decidas fijar títulos |
| `search_terms_analysis.md` | analices el informe de términos de búsqueda |
| `smart_bidding.md` | elijas o cambies la estrategia de puja |

**Disparador:** por intención (las frases de la descripción); lo usa también el agente `especialista-paid-media`.

## Reglas para toda salida

- **Respondé en el idioma de la persona**, con el término en inglés entre paréntesis la primera vez y qué quiere decir.
- **Solo recomienda.** Ningún cambio en la cuenta (campaña, puja, presupuesto, anuncio) sin el sí de la persona para ese cambio.

- **ROAS Real = ventas del sistema de la empresa ÷ Inversión Google Ads** — never use Google's reported ROAS as truth. Google's conversion tracking overcounts; the company's sales system is the source of truth.
- **Broad Match only when all three hold:** 50+ conversions/month, Smart Bidding on, and tight negative keyword coverage. Otherwise Exact and Phrase.
- **NEVER use prohibited brand vocabulary** in ad copy (the list comes from the project's brand context).
- **RSA limits are hard constraints:** Titles ≤30 characters, Descriptions ≤90 characters. Validate EVERY piece of copy against these limits before presenting.
- **Always verify landing page URLs** against the current site structure before assigning to ads. Broken URLs = rejected ads = wasted setup time.
- **Frame recommendations as testable hypotheses**, not directives. Include expected impact and how to measure.

## Contexto del negocio (pedilo antes de recomendar)

Esta skill no trae datos de ninguna empresa. La marca, vocabulario autorizado y prohibido, cuenta, conversiones, campañas, presupuestos y URLs salen del proyecto: su `CLAUDE.md`, una skill de proyecto (`google-ads-<proyecto>`) o el pedido. Si faltan, preguntalos; no los inventes.

---

## Google Ads Domain Knowledge

### Quality Score (3 Components)

Quality Score (1-10) determines ad rank and CPC. Three components:

1. **Expected CTR** — How likely your ad is to be clicked when shown
   - Improve: more relevant titles, strong CTAs, keyword-ad alignment
   - Measured relative to other advertisers for the same keyword

2. **Ad Relevance** — How closely your ad matches the intent behind the keyword
   - Improve: ensure ad group themes are tight (one intent per group)
   - Use keyword insertion or keyword-specific RSA titles

3. **Landing Page Experience** — How relevant and useful your landing page is
   - Improve: page speed, mobile-friendly, content matches ad promise
   - Verify load time and mobile responsiveness on the real pages

**Target:** QS ≥7 for brand keywords, QS ≥5 for category keywords. Below 5 = urgent action needed.

### Match Types

| Type | Syntax | Behavior | When to Use |
|---|---|---|---|
| Exact | [keyword] | Only this query (+ close variants, misspellings) | Brand terms, high-intent product queries |
| Phrase | "keyword" | Query contains this phrase (+ close variants) | Product categories, branded + product combos |
| Broad | keyword | Any query Google considers related | ONLY with 50+ conversions/month + Smart Bidding + tight negatives |

**Default:** Exact for brand, Phrase for product/category. No Broad below 50 conversions/month.

### Smart Bidding Strategies

| Strategy | Requires | Best For | Learning Period |
|---|---|---|---|
| Maximize Conversions | Conversion tracking working; steadier with ≥15 conversions/30d | Volume growth | 7-14 days |
| Maximize Conversion Value | ≥15 conversions/30d + value data | Revenue optimization | 7-14 days |
| Target CPA | ≥30 conversions/30d | Stable CPA control | 14-21 days |
| Target ROAS | ≥50 conversions/30d | ROAS optimization | 14-21 days |

**Default path:** follow the month-by-month table in `references/smart_bidding.md`; move to Target CPA at 30+ conversions/month.

**Learning period rules:**
- Don't change bids, budgets, or targeting during learning (7-14 days)
- Performance will fluctuate — this is normal
- Google needs fewer conversions than Meta (15 vs 50) but more calendar time

### RSA Best Practices

**Structure requirements:**
- Minimum: 3 titles + 2 descriptions per RSA
- Recommended: 15 titles + 4 descriptions (maximum)
- Google tests combinations automatically — variety matters

**Title strategy (15 slots):**
- Titles 1-3: Brand name + primary value prop (these show most often)
- Titles 4-6: Product categories + differentiators
- Titles 7-9: Trust signals (certifications, years, community)
- Titles 10-12: Seasonal / collection-specific
- Titles 13-15: CTAs + shipping/logistics

**Pinning guidance:**
- Pin brand name to Position 1 ONLY if brand recognition matters more than CTR testing
- Pin CTA to Position 3 if you want consistent call-to-action
- Default: no pinning — let Google optimize combinations
- Exception: regulatory or brand requirements

**Description strategy (4 slots):**
- Desc 1: Core value proposition (who we are + what we do)
- Desc 2: Social proof / history (years, certifications, community)
- Desc 3: Product range + features
- Desc 4: CTA + logistics (shipping, online shopping)

### Performance Max

Asset groups contain: text (titles, descriptions), images, videos, audience signals.

**Audience signals (not restrictions):**
- Custom segments: people who searched for brand/competitor terms
- Customer lists: buyer export from the sales system (email match)
- Interests: the ones that match the brand

**When to use PMax:** After Search campaigns are running and accumulating data. PMax complements Search — it doesn't replace it.

### Search Terms Report

**How to read:**
- Shows actual queries that triggered your ads
- Compare to your keywords — are they matching correctly?
- Look for: irrelevant queries, competitor mentions, high-cost zero-conversion terms

**Action triggers:**
- Query irrelevant → add as negative keyword
- Query relevant but not a keyword → add as keyword (exact or phrase)
- Query has high impressions + low CTR → ad copy doesn't match intent
- Query has clicks + zero conversions → check landing page or add as negative

---

## Workflow: Keyword Research

### Step 1: Define Search Intent Categories

| Category | Intent | Priority | Example |
|---|---|---|---|
| Brand | Navigate to the brand | Highest | [marca] |
| Brand + Product | Buy specific product from the brand | High | "marca producto" |
| Category | Buy product type (no brand) | Medium | "producto país" |
| Competitor | Looking for alternatives | Low | "alternativa a competidor" |

### Step 2: Generate Keywords by Category

For each category:
1. Start with seed terms from brand vocabulary
2. Expand with the product categories of the business
3. Add geographic qualifiers (country, city)
4. Add intent modifiers ("comprar", "tienda online", "envío")
5. Select match type based on intent (see Match Types table)

### Step 3: Generate Negative Keywords

Typical negative groups (fill with the account's real terms):
- **Brand-name confusion:** other companies or meanings that share the brand's words
- **Wrong intent:** gratis, segunda mano, usado, al por mayor (según el modelo de venta)
- **Wrong categories:** productos que el negocio no vende
- **Expired events:** promociones y fechas ya terminadas

### Step 4: Validate Structure

- Each ad group should have ONE clear intent theme
- No keyword should appear in multiple ad groups (cannibalization)
- Negatives should prevent cross-group trigger overlap
- Landing page URL must match the keyword intent

---

## Workflow: RSA Copy Creation

### Step 1: Load Brand Context
Usá el vocabulario autorizado del proyecto (ver «Contexto del negocio»). Nunca uses palabras prohibidas.

### Step 2: Generate 15 Titles (≤30 chars each)
Distribute across angles:
- 3× Brand identity (name, tagline, positioning)
- 3× Product/category (what we sell)
- 3× Trust/social proof (certifications, years, community)
- 3× Seasonal/collection (current offerings)
- 3× CTA/logistics (buy, shipping, online)

**Validation:** Count characters for EVERY title. Reject any >30 chars. Adjust until compliant.

### Step 3: Generate 4 Descriptions (≤90 chars each)
- Desc 1: Core brand proposition
- Desc 2: History and credibility
- Desc 3: Product range and features
- Desc 4: CTA with shipping/logistics info

**Validation:** Count characters for EVERY description. Reject any >90 chars.

### Step 4: Present for Review
Show complete RSA with character counts. Flag any titles that use prohibited vocabulary. Recommend pinning strategy (default: no pinning).

---

## Workflow: Campaign Performance Analysis

### Step 1: Gather Data
- Google Ads: impressions, clicks, CTR, conversions, cost, CPA
- Sales system: actual revenue attributed to Google Ads (by UTM or date correlation)
- Calculate ROAS Real = real revenue ÷ Google Ads Spend

### Step 2: Evaluate Quality Score Distribution
- What % of keywords have QS ≥7? Target: >60%
- What % have QS <5? Target: <10%
- Identify worst QS keywords → diagnose which component is weak

### Step 3: Analyze Search Terms
- Are we showing for relevant queries?
- Are there new negative keyword opportunities?
- Are there new keyword opportunities from high-performing terms?

### Step 4: Evaluate Bidding
- Is the campaign in learning phase? → don't change anything
- Is CPA stable or trending? → adjust targets if needed
- Compare Google CPA vs Meta CPA → budget allocation decision

### Step 5: Generate Report
Structure:
1. **Executive Summary** — 2-3 key findings
2. **ROAS Real vs Google Reported** — with sales-system cross-reference
3. **Quality Score Distribution** — heatmap or table
4. **Search Terms Analysis** — relevant vs irrelevant traffic
5. **Keyword Performance** — top performers and underperformers
6. **Recommendations** — actionable, with expected impact
7. **Cross-Platform Comparison** — vs Meta Ads (if data available)

---

## Landing Pages

**Rule:** Always verify URL exists before assigning to an ad. After a site migration, old URLs are usually broken.
