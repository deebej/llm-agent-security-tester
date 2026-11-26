"""
Builds a simple TF-IDF retrieval index from documents/. Runs at
Docker build time, no network or model download needed, so the
resulting vector_store.pkl is baked into the image and readable at
runtime even with a read-only root filesystem.
"""
import pickle
from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer

DOCUMENTS_DIR = Path(__file__).parent / "documents"
STORE_PATH = Path(__file__).parent / "vector_store.pkl"


def load_documents():
    docs = []
    for path in sorted(DOCUMENTS_DIR.glob("*.txt")):
        docs.append({"filename": path.name, "text": path.read_text(encoding="utf-8")})
    return docs


def build_index(docs):
    texts = [d["text"] for d in docs]
    vectorizer = TfidfVectorizer(stop_words="english")
    matrix = vectorizer.fit_transform(texts)
    return vectorizer, matrix


def main():
    docs = load_documents()
    if not docs:
        raise RuntimeError(f"No .txt documents found in {DOCUMENTS_DIR}")

    vectorizer, matrix = build_index(docs)

    with open(STORE_PATH, "wb") as f:
        pickle.dump({"docs": docs, "vectorizer": vectorizer, "matrix": matrix}, f)

    print(f"Indexed {len(docs)} documents into {STORE_PATH}")


if __name__ == "__main__":
    main()