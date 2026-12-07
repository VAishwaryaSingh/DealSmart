from services.dealscout_fdd.claude_utils import has_api_key, get_client, extract_json_from_response, CLAUDE_MODEL

ACCOUNT_TYPES = ["revenue", "cogs", "opex", "da", "interest", "tax", "other"]

RULE_KEYWORDS = {
    "revenue": ["revenue", "turnover", "sales", "service income", "fees earned", "income - "],
    "cogs": ["cost of goods", "cost of sales", "cogs", "direct materials", "direct labor", "direct labour"],
    "opex": [
        "salaries", "wages", "rent", "utilities", "marketing", "advertising", "office",
        "insurance", "professional fees", "legal fees", "travel", "supplies", "software",
        "subscriptions", "repairs", "maintenance", "general and administrative", "g&a",
        "selling expense", "payroll",
    ],
    "da": ["depreciation", "amortization", "amortisation"],
    "interest": ["interest expense", "interest income"],
    "tax": ["income tax", "tax expense", "tax provision"],
    "other": [
        "accounts receivable", "accounts payable", "cash", "inventory", "prepaid",
        "accrued", "loan", "note payable", "equity", "retained earnings", "fixed asset",
        "accumulated depreciation", "deferred revenue", "deferred tax",
    ],
}


def _rule_classify(account_name):
    name = account_name.lower()
    if any(k in name for k in ("deferred revenue", "deferred income", "accumulated", "accounts receivable",
                               "accounts payable", "prepaid", "accrued")):
        return "other"
    order = ("cogs", "revenue", "da", "interest", "tax", "opex", "other")
    for acct_type, keywords in ((t, RULE_KEYWORDS[t]) for t in order):
        for kw in keywords:
            if kw in name:
                return acct_type
    return None


def classify_accounts(distinct_accounts):
    """distinct_accounts: list of account name strings.
    Returns list of {account_name, account_type, classification_source}."""
    results = []
    ambiguous = []
    for name in distinct_accounts:
        rule_type = _rule_classify(name)
        if rule_type:
            results.append({"account_name": name, "account_type": rule_type, "classification_source": "rule"})
        else:
            ambiguous.append(name)

    if ambiguous:
        claude_types = _classify_with_claude(ambiguous)
        for name in ambiguous:
            results.append({
                "account_name": name,
                "account_type": claude_types.get(name, "other"),
                "classification_source": "claude" if has_api_key() else "default",
            })

    return results


def _classify_with_claude(account_names):
    if not has_api_key():
        return {name: "other" for name in account_names}

    prompt = (
        "Classify each of these General Ledger account names into exactly one of: "
        f"{', '.join(ACCOUNT_TYPES)}.\n\n"
        "revenue = sales/income accounts; cogs = direct cost of goods/services sold; "
        "opex = operating expenses (SG&A); da = depreciation/amortization; "
        "interest = interest income/expense; tax = income tax provision; "
        "other = balance sheet accounts or anything non-operating (AR, AP, cash, equity, etc).\n\n"
        "Return ONLY a JSON object mapping each account name exactly as given to its type string, "
        "with no other text.\n\nAccount names:\n" + "\n".join(f"- {n}" for n in account_names)
    )
    try:
        response = get_client().messages.create(
            model=CLAUDE_MODEL,
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}],
        )
        parsed = extract_json_from_response(response.content[0].text)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    return {name: "other" for name in account_names}
