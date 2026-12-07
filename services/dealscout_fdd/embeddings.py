"""Description vectors for anomaly scoring. Uses a local language model when installed;
the small hosted version falls back to hashed word counts."""
import os

_model = None


def get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer("all-MiniLM-L6-v2")
    return _model


def embed(texts, batch_size=64):
    texts = list(texts)
    if os.environ.get("TRY_MODE") != "1":
        try:
            return get_model().encode(texts, batch_size=batch_size, show_progress_bar=False)
        except ImportError:
            pass
    from sklearn.feature_extraction.text import HashingVectorizer
    return HashingVectorizer(n_features=128, alternate_sign=False).transform(texts).toarray()
