from sklearn.ensemble import IsolationForest

DEFAULT_CONTAMINATION = 0.05

KEYWORD_HITS = [
    "restructuring", "settlement", "impairment", "insurance payout", "insurance proceeds",
    "one-time", "one-off", "non-recurring", "write-off", "severance", "litigation",
    "donation", "gain on sale", "loss on sale", "relocation", "related party", "related-party",
    "owner", "covid", "ppp loan", "grant income", "fx gain", "fx loss", "foreign exchange",
    "prior year", "true-up", "true up", "backdated", "reclass",
]


def score_transactions(df, features):
    """df must have a 'description' column aligned with features' row order.
    Adds is_anomaly / anomaly_score / keyword_hit columns and returns the df."""
    df = df.copy()
    clf = IsolationForest(n_estimators=200, contamination=DEFAULT_CONTAMINATION, random_state=42)
    clf.fit(features)
    df["anomaly_score"] = clf.decision_function(features)
    df["is_anomaly"] = clf.predict(features) == -1

    lower_desc = df["description"].fillna("").str.lower()

    def find_hit(text):
        for kw in KEYWORD_HITS:
            if kw in text:
                return kw
        return None

    df["keyword_hit"] = lower_desc.apply(find_hit)
    df.loc[df["keyword_hit"].notna(), "is_anomaly"] = True
    return df
