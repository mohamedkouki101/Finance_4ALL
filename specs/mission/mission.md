# Mission — FINFORALL

> **Spec-Driven Development (SDD) constitution, file 1 of 3.**
> This file says **why** the product exists and **who** it serves. Every feature spec must trace back to it.
> Change this file only by team agreement (PR approved by the product owner).

---

## 1. One-line mission

FINFORALL helps people who are left out of formal finance (informal, seasonal or cash earners) **see, control and protect their money** through an enhanced e-wallet with inclusion services and a grounded AI layer.

## 2. Guiding principle

**Change the system, not the person.** Exclusion comes from how systems record and assess people's lives, not only from low income.

## 3. Barriers we attack

Every feature must name at least one:

| Barrier | What it means |
|---|---|
| **Trust** | People don't trust financial systems, fees or hidden rules |
| **Data visibility** | Informal, seasonal or cash income is invisible to classic systems |
| **Control and autonomy** | People can't see, plan or decide about their own money |

## 4. Inclusion dimensions (fixed — change only with product-owner approval)

| # | Dimension | Feature |
|---|---|---|
| 1 | Access | USSD simulator |
| 2 | Usage | Rewards · Escrow / protected transaction |
| 3 | Fit | Insurance discovery |
| 4 | Quality / safety | Notifications + spending thresholds |
| 5 | Education | Assistant (Copilot) + daily debrief |
| 6 | Autonomy | Spending tracker + savings goal |
| — | Community | **Circles** (decided 2026-12-05): rotating pot or shared savings goal, creator chooses |

## 5. Who we serve (personas = test scenarios, not stereotypes)

- **Baya** — seasonal farm worker, Kairouan. Irregular income, short formal history.
- **Small producer / farmer** — seasonal cash flow, merchant payments.
- **Circle members** — people saving together in a Circle.

## 6. What we will never do

- Shame users or push credit.
- Treat formal employment as the only valid income, or a short history as proof of unreliability.
- Infer sensitive traits or use gender in eligibility.
- Let AI move money, invent figures or change account state.
- Present a simulation as a real integration. **No real money, telecom or underwriting.**
- Use the name or branding of any commercial wallet provider.

## 7. Scope of this project

Hackathon prototype: runs locally, synthetic data only, privacy-first. Not a production or regulated financial system.

## 8. How we measure success (demo)

wallet → synthetic history → tracker summary → Copilot answer → threshold alert → USSD flow and receipt → (escrow or community feature if time allows), working end to end for at least two personas.
