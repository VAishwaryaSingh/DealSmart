"""Knowledge base of debt-like item definitions, used by the hidden-liabilities scan.

Each entry says what the item is, how buyers and sellers usually treat it, and the words
that tend to appear in the account name. The whole base is small enough to sit in the
model's system prompt, so no vector search is needed; the rule scan uses the keywords.

Wording follows UK transaction advisory practice and the ICAEW Corporate Finance Faculty
Best-Practice Guideline 64 (Completion Mechanisms) already cited in schedule.py. Treatment
is a starting position for negotiation, not an accounting standard.

base_risk is how likely the item is to be argued as debt-like and how much it is usually
worth: High = normally priced as debt, Medium = commonly argued, Low = usually working capital.
"""

# treatment: "debt_like" (increases net debt), "cash_adj" (reduces cash), "nwc" (leave in working capital)
KNOWLEDGE = [
    dict(id="funded_debt", label="Bonds, notes and other borrowings", treatment="debt_like", base_risk="High",
         keywords=("bond payable", "bonds payable", "corporate bond", "convertible", "notes payable", "promissory note",
                   "equipment loan"),
         definition="Borrowings other than bank loans, including bonds, convertible instruments and notes.",
         treatment_note="Debt in full, with accrued interest and any redemption cost. Check conversion terms on convertibles."),
    dict(id="legal_claims", label="Litigation, claims and settlements", treatment="debt_like", base_risk="High",
         keywords=("litigation", "legal claim", "claims provision", "provision for claim", "settlement", "dispute",
                   "lawsuit", "tribunal", "regulatory fine", "penalty", "contingent liabilit"),
         definition="Provision or accrual for a legal claim, regulatory matter or settlement that arose before the deal date.",
         treatment_note="A one-off cash outflow for a past event that does not recur in EBITDA. Priced as debt at the expected "
                        "payment, tax-effected only if deductible. Sellers argue it is covered by warranties or insurance."),
    dict(id="dispute_costs", label="Accrued professional fees on a dispute", treatment="debt_like", base_risk="High",
         keywords=("legal dispute", "dispute fees", "litigation fees", "counsel", "legal fees accrued", "accrued legal",
                   "professional fees - legal", "professional fees legal"),
         definition="Unpaid legal or expert fees incurred defending or pursuing a specific dispute.",
         treatment_note="Exceptional and non-trading, so it should not sit in working capital. Debt-like for the amount accrued, "
                        "and the buyer should also ask about future costs to conclude the matter."),
    dict(id="pension", label="Pension deficit or unpaid contributions", treatment="debt_like", base_risk="High",
         keywords=("pension", "retirement benefit", "defined benefit", "db scheme", "section 75", "deficit repair",
                   "post-employment", "post employment"),
         definition="Funding deficit on a defined benefit scheme, agreed deficit repair contributions, or contributions due but unpaid.",
         treatment_note="Almost always debt-like. Use the technical provisions or buy-out basis agreed with the trustees, "
                        "less deferred tax relief where the SPA allows it. Unpaid ordinary contributions are working capital."),
    dict(id="customer_deposits", label="Customer deposits and advance payments", treatment="debt_like", base_risk="Medium",
         keywords=("customer deposit", "deposits received", "advance payment", "payments on account", "prepayment received",
                   "client money", "retention held", "customer prepay", "unearned", "refund liabilit", "refund provision"),
         definition="Cash received before the service or goods are delivered, or held on behalf of customers.",
         treatment_note="One of the most contested items. Buyers argue the cash was received and spent by the seller while the "
                        "cost to deliver falls on the buyer, so the cost to fulfil (or the whole amount if refundable) is debt-like. "
                        "Sellers argue it is normal working capital in a growing business. Refundable deposits are stronger for the buyer."),
    dict(id="deferred_income", label="Deferred income", treatment="debt_like", base_risk="Medium",
         keywords=("deferred income", "deferred revenue", "contract liabilit", "income in advance", "revenue in advance"),
         definition="Invoiced revenue not yet earned, for example annual subscriptions billed up front.",
         treatment_note="Usually working capital for a recurring model, but argued as debt-like where it is lumpy, relates to "
                        "multi-year prepayments, or the cost to serve is high. Agree the policy in the SPA."),
    dict(id="deferred_capex", label="Deferred or overdue capital expenditure", treatment="debt_like", base_risk="Medium",
         keywords=("deferred capex", "capex creditor", "capital creditor", "deferred maintenance", "overhaul", "refurbishment",
                   "backlog", "capex accrual", "asset purchase", "fixed asset creditor"),
         definition="Capex committed or needed but not yet paid, including maintenance put off to lift cash and EBITDA before sale.",
         treatment_note="Unpaid capex creditors are commonly debt-like. Deferred maintenance is argued as the cost to catch up to a "
                        "normal level of spend. The evidence is capex falling below depreciation and the asset register."),
    dict(id="deferred_consideration", label="Deferred consideration and earn-outs", treatment="debt_like", base_risk="High",
         keywords=("deferred consideration", "earn-out", "earnout", "contingent consideration", "vendor loan", "loan note",
                   "acquisition payable", "purchase consideration", "deferred purchase price", "seller note"),
         definition="Amounts owed to sellers of businesses or assets the target previously acquired.",
         treatment_note="Debt-like at the expected payment amount. Check whether the earn-out is linked to continued employment, "
                        "which affects whether it is consideration or remuneration."),
    dict(id="transaction_costs", label="Unpaid transaction costs", treatment="debt_like", base_risk="High",
         keywords=("transaction cost", "deal fee", "adviser fee", "advisor fee", "sale process", "project fee",
                   "m&a fee", "success fee", "corporate finance fee"),
         definition="Fees owed to advisers on the sale, including success fees triggered by completion.",
         treatment_note="Seller costs should be paid or deducted at completion. Debt-like including irrecoverable VAT."),
    dict(id="management_incentives", label="Bonuses, retention and change-of-control payments", treatment="debt_like", base_risk="Medium",
         keywords=("retention", "change of control", "change in control", "deferred bonus", "stay bonus", "ltip", "long term incentive",
                   "bonus accrual", "management incentive", "phantom", "sale bonus", "employer ni on", "commission accrual", "accrued commission"),
         definition="Bonuses earned for a prior period but unpaid, and payments triggered by the sale, with employer taxes.",
         treatment_note="Sale-triggered and retention payments are debt-like. Ordinary annual bonuses already accrued for a "
                        "completed year are commonly debt-like if unpaid at completion, with a mid-year accrual argued as working capital."),
    dict(id="related_party", label="Director, shareholder and related-party balances", treatment="debt_like", base_risk="High",
         keywords=("director loan", "directors loan", "shareholder loan", "related party", "group balance", "intercompany",
                   "inter-company", "connected", "owner loan", "director current", "directors current", "shareholder current", "due to director", "due to shareholder", "parent company"),
         definition="Amounts owed to owners, directors, their families or group companies.",
         treatment_note="Debt-like and normally settled or waived at completion. Also check the opposite direction: amounts owed "
                        "by related parties are not cash-like unless repaid."),
    dict(id="tax_liabilities", label="Tax owed and tax arrangements", treatment="debt_like", base_risk="High",
         keywords=("corporation tax", "income tax payable", "tax provision", "uncertain tax", "vat deferral", "time to pay",
                   "hmrc arrangement", "paye arrear", "vat arrear", "sales tax arrear", "overdue tax", "tax creditor", "deferred vat", "ct payable"),
         definition="Corporate income tax due, tax in dispute, and overdue or deferred indirect or payroll taxes.",
         treatment_note="Income tax for pre-completion periods is almost always debt-like. Overdue VAT or PAYE and instalment "
                        "arrangements are debt-like because they are financing from HMRC. Normal current-month VAT and PAYE are working capital."),
    dict(id="dilapidations", label="Dilapidations and restoration", treatment="debt_like", base_risk="Medium",
         keywords=("dilapidation", "restoration", "decommission", "asset retirement", "site clearance", "reinstatement", "make good",
                   "environmental", "remediation"),
         definition="Obligation to restore leased premises or sites at the end of use.",
         treatment_note="Debt-like when a cash outflow is probable and the buyer will not be using the premises beyond the lease. "
                        "Often discounted and shared where the lease continues."),
    dict(id="restructuring", label="Restructuring and redundancy", treatment="debt_like", base_risk="Medium",
         keywords=("restructuring", "redundancy", "severance", "reorganisation", "reorganization", "exit cost", "closure cost",
                   "onerous", "termination"),
         definition="Costs committed for a restructuring or closure that started before the deal date.",
         treatment_note="Debt-like for committed, unpaid cash costs. Not for restructuring the buyer chooses to do after completion."),
    dict(id="financing_arrangements", label="Off-balance-sheet and quasi-debt financing", treatment="debt_like", base_risk="High",
         keywords=("factoring", "invoice discount", "invoice finance", "supplier finance", "reverse factoring", "supply chain finance",
                   "asset finance", "sale and leaseback", "hire purchase", "finance lease", "securitis", "trade finance",
                   "forfaiting", "bill discount", "merchant cash", "revenue-based financ", "revenue based financ",
                   "receivables financ"),
         definition="Funding that is not labelled as a loan: receivables sold or financed, supplier finance, hire purchase.",
         treatment_note="Debt-like for the amount advanced and not yet settled. Check that trade creditors that were moved onto a "
                        "supplier finance programme are not left in working capital."),
    dict(id="dividends", label="Dividends and distributions", treatment="debt_like", base_risk="Medium",
         keywords=("dividend", "distribution payable", "shareholder distribution", "declared dividend"),
         definition="Dividends declared and unpaid, or payments to shareholders recorded as other creditors.",
         treatment_note="Debt-like when declared and unpaid. In a locked box deal, payments after the box date are leakage."),
    dict(id="derivatives", label="Derivatives and hedges", treatment="debt_like", base_risk="Low",
         keywords=("derivative", "swap", "forward contract", "hedge", "fx contract", "interest rate cap", "collar"),
         definition="Fair value liability on interest rate, currency or commodity contracts.",
         treatment_note="Debt-like if the contract will be settled on completion (for example it hedges the debt being repaid). "
                        "Operating hedges are usually left with the business."),
    dict(id="trapped_cash", label="Restricted, trapped or third-party cash", treatment="cash_adj", base_risk="Medium",
         keywords=("restricted cash", "escrow", "cash held on behalf", "client account", "retention account", "cash collateral",
                   "bank guarantee deposit", "margin account", "blocked", "trapped", "rent deposit", "customer cash",
                   "exchange control", "repatriat", "ring-fenced", "ring fenced", "held by solicitors", "held on trust"),
         definition="Cash on the balance sheet that cannot freely be used, or that belongs to someone else.",
         treatment_note="Excluded from cash-like items, so net debt rises by the restricted amount. Overseas cash that costs tax "
                        "or time to repatriate is argued as a haircut."),
    dict(id="accrued_interest", label="Accrued interest and financing costs", treatment="debt_like", base_risk="High",
         keywords=("accrued interest", "interest accrual", "interest payable", "loan interest", "arrangement fee", "break cost",
                   "exit fee", "prepayment fee", "redemption premium", "commitment fee"),
         definition="Interest, fees and penalties owed on financing that will be repaid at completion.",
         treatment_note="Debt-like in full. Include break costs and any fees on repaying the facility."),
    dict(id="warranty", label="Warranty and guarantee provisions", treatment="debt_like", base_risk="Low",
         keywords=("warranty provision", "guarantee provision", "product liability", "defects provision", "rectification",
                   "returns provision", "service credit"),
         definition="Provision for the cost of fixing past sales.",
         treatment_note="Recurring warranty cost in line with history is working capital or already in EBITDA. Debt-like only for "
                        "specific, unusual or above-run-rate claims."),
    dict(id="unclear_balance", label="Unexplained other, sundry or suspense balance", treatment="debt_like", base_risk="Medium",
         keywords=("sundry", "suspense", "clearing", "miscellaneous", "misc creditor", "other creditor", "other payable",
                   "other liabilit", "unallocated", "general provision", "general accrual", "other provision", "provision for other",
                   "contingency", "reserve account", "other accrual"),
         definition="A balance whose name does not say what it is.",
         treatment_note="Cannot be left in working capital without support. Request the breakdown and settle each part. Treat as "
                        "debt-like until it is explained, then reclassify."),
    dict(id="normal_working_capital", label="Normal working capital (not debt-like)", treatment="nwc", base_risk="Low",
         keywords=("trade creditor", "trade payable", "accounts payable", "purchase ledger", "payroll", "holiday pay",
                   "utilities", "rent accrual", "audit fee", "social security", "paye payable", "vat payable", "goods received"),
         definition="Recurring trade and operating balances that turn over with normal activity.",
         treatment_note="Leave in net working capital. Flag only if the balance is far above normal terms, which is a "
                        "stretched-creditor point for the NWC peg and not net debt."),
]

BY_ID = {k["id"]: k for k in KNOWLEDGE}
RISK_ORDER = ("Low", "Medium", "High")


def prompt_text():
    """The knowledge base as text for the model's system prompt."""
    lines = []
    for k in KNOWLEDGE:
        lines.append(f"[{k['id']}] {k['label']} (default treatment: {k['treatment']}, usual risk: {k['base_risk']})\n"
                     f"  What it is: {k['definition']}\n  Position: {k['treatment_note']}")
    return "\n".join(lines)


def match(text):
    """Entries whose keywords appear in text, with the words that matched. Strongest first."""
    text = text.lower()
    hits = []
    for k in KNOWLEDGE:
        found = [w for w in k["keywords"] if w in text]
        if found:
            hits.append((k, found))
    hits.sort(key=lambda h: (-len(h[1]), -max(len(w) for w in h[1])))
    return hits
