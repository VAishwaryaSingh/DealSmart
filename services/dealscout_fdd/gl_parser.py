import io
import pandas as pd

# Sign convention for a direct "Amount" column: natural-language sign, i.e. revenue
# lines positive (money earned), expense lines also positive (representing the cost).
# This matches how most flat GL/transaction-list exports (QuickBooks, Xero, etc.) read.
# Debit/Credit-split ledgers instead follow standard accounting normal-balance signs;
# revenue's sign is corrected once account types are known (see pipeline.py).

GL_COLUMN_ALIASES = {
    "date": ["date", "transaction date", "posting date", "txn date", "gl date", "entry date"],
    "account": ["account", "account name", "gl account", "account description", "acct name"],
    "description": ["description", "memo", "narration", "line description", "details", "particulars"],
    "amount": ["amount", "net amount", "value", "amount usd"],
    "debit": ["debit", "dr", "debit amount"],
    "credit": ["credit", "cr", "credit amount"],
    "customer": ["customer", "client", "customer name", "bill to", "account name (customer)"],
}

REQUIRED_TARGETS = ["date", "account", "description"]


def _clean_currency(series):
    cleaned = (
        series.astype(str)
        .str.replace(r"[\$£€,\s]", "", regex=True)
        .str.replace(r"^\((.+)\)$", r"-\1", regex=True)
    )
    return pd.to_numeric(cleaned, errors="coerce")


def resolve_columns(df):
    """Returns (mapping dict of original_col -> target, resolved target set)."""
    mapping = {}
    cols_lower = {str(c).strip().lower(): c for c in df.columns}
    for target, aliases in GL_COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in cols_lower:
                mapping[cols_lower[alias]] = target
                break
    return mapping


def parse_ledger(file_bytes, ext):
    """Parses a GL export into a structured DataFrame with columns:
    txn_date, account_name, description, amount, customer.
    Returns (df, column_mapping) where column_mapping is {original_header: resolved_field}.
    Raises ValueError with a descriptive message if required columns can't be resolved.
    """
    buf = io.BytesIO(file_bytes)
    try:
        if ext in ("xlsx", "xls"):
            df = pd.read_excel(buf, engine="openpyxl")
        else:
            try:
                df = pd.read_csv(buf, thousands=",")
            except UnicodeDecodeError:
                buf.seek(0)
                df = pd.read_csv(buf, thousands=",", encoding="latin-1")
    except Exception as exc:
        kind = "an .xlsx workbook" if ext in ("xlsx", "xls") else "a CSV file"
        raise ValueError(f"Could not read the file as {kind}. Check it is not empty or damaged, "
                         "and save old .xls files as .xlsx.") from exc

    df = df.dropna(how="all")
    mapping = resolve_columns(df)
    resolved_targets = set(mapping.values())

    missing = [t for t in REQUIRED_TARGETS if t not in resolved_targets]
    if missing:
        raise ValueError(
            f"Could not find required columns {missing} in this file. "
            f"Found columns: {list(df.columns)}. "
            f"Expected something like Date, Account, and Description."
        )
    if "amount" not in resolved_targets and not ({"debit", "credit"} <= resolved_targets):
        raise ValueError(
            "Could not find an Amount column, or a Debit/Credit pair, in this file. "
            f"Found columns: {list(df.columns)}."
        )

    renamed = df.rename(columns=mapping)

    out = pd.DataFrame()
    out["txn_date"] = pd.to_datetime(renamed["date"], errors="coerce")
    out["account_name"] = renamed["account"].astype(str).str.strip()
    out["description"] = renamed["description"].astype(str).str.strip()

    if "amount" in resolved_targets:
        out["amount"] = _clean_currency(renamed["amount"])
        sign_convention = "direct"
    else:
        # Standard debit-normal/credit-normal accounting convention: a credit-normal
        # account (e.g. revenue) increasing shows as debit(0) - credit(+) = negative here.
        # Revenue sign is corrected downstream once accounts are classified (see pipeline.py).
        debit = _clean_currency(renamed["debit"]).fillna(0)
        credit = _clean_currency(renamed["credit"]).fillna(0)
        out["amount"] = debit - credit
        sign_convention = "debit_credit"

    out["customer"] = renamed["customer"].astype(str).str.strip() if "customer" in resolved_targets else None
    out.loc[out["customer"] == "nan", "customer"] = None

    out = out.dropna(subset=["txn_date", "amount"])
    out = out.reset_index(drop=True)
    if out.empty:
        raise ValueError("No usable rows: each row needs a readable date and amount.")

    display_mapping = {orig: target for orig, target in mapping.items()}
    return out, display_mapping, sign_convention
