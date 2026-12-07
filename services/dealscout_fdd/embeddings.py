_model = None


def get_model():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer("all-MiniLM-L6-v2")
    return _model


def embed(texts, batch_size=64):
    model = get_model()
    return model.encode(list(texts), batch_size=batch_size, show_progress_bar=False)
