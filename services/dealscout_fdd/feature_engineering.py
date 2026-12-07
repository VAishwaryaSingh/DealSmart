import numpy as np
from sklearn.preprocessing import StandardScaler

from services.dealscout_fdd.embeddings import embed


def build_features(df):
    """df must have columns: description, amount, account_name.
    Returns an (n_rows, n_features) numpy array: description embeddings + numeric signals."""
    descriptions = df["description"].fillna("").tolist()
    desc_vecs = embed(descriptions)

    amounts = df["amount"].astype(float)
    by_account = df.groupby("account_name")["amount"]
    account_mean = by_account.transform("mean")
    account_std = by_account.transform("std").replace(0, np.nan).fillna(1.0).fillna(1.0)
    amount_z = ((amounts - account_mean) / account_std).fillna(0.0).to_numpy()

    account_counts = df.groupby("account_name")["account_name"].transform("count")
    account_rarity = (1.0 / account_counts.astype(float)).to_numpy()

    desc_len = df["description"].fillna("").str.len().to_numpy(dtype=float)

    numeric = np.column_stack([amount_z, account_rarity, desc_len])
    numeric = StandardScaler().fit_transform(numeric)

    return np.hstack([desc_vecs, numeric])
