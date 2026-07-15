# Business Case and Working Assumptions

## Market context

StreamFlow operates in a mature subscription category where price increases can improve near-term revenue but weaken retention. A Premium tier is therefore framed as an optional value exchange—better features for a higher price—rather than a broad forced increase.

## Working assumptions

- Experiment window: 2025-09-01 through 2025-11-29 (90 days).
- Monthly prices: Free $0.00, Basic $8.99, Standard $12.99, Premium $17.99.
- Eligible population: active users who signed up before experiment assignment.
- Treatment: Premium offer and positioning; control: existing plans without the offer.
- Synthetic target signal: approximately 8–12% treatment ARPU lift with sampling noise.
- Expected tradeoff: a small increase in churn and complaints among price-sensitive treatment users.
- Initial synthetic scale: 25,000 users; configurable by command line.

## Hypotheses

1. The Premium offer increases 90-day ARPU relative to control.
2. Highly engaged Standard users have the highest Premium adoption.
3. Treatment churn increases slightly, concentrated among price-sensitive and low-engagement users.
4. Premium users show higher feature engagement, but part of the difference reflects selection rather than causality.

## Illustrative ROI framework

Annualized incremental contribution will be estimated as:

`eligible users × incremental monthly ARPU × 12 − incremental content, support, and platform costs`

The final decision will use the experiment confidence interval—not only the point estimate—to present a downside, base, and upside range.

## Decision rule

Recommend a phased launch only if the ARPU confidence interval is commercially meaningful and churn/complaint guardrails remain within explicit tolerances. Otherwise iterate on pricing, packaging, or targeting and retest.

## So what?

The Premium case is not “revenue lift at any cost.” The launch threshold combines causal revenue evidence, customer guardrails, segment fit, and contribution economics.

