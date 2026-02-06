import os
import openai

from openai import AzureOpenAI
from django.conf import settings

client = AzureOpenAI(
    api_key=os.environ.get("AZURE_API_KEY"),
    api_version="2024-08-01-preview",
    azure_endpoint=os.environ.get("AZURE_ENDPOINT"),
    deployment_name="text-embedding-3-small"
)


def get_and_print_embeddings(texts, deployment_name="text-embedding-3-small"):  # 🔑 Use your AZURE deployment name here!
    try:
        resp = client.embed_query(input=texts)
        embeddings = [item.embedding for item in resp.data]
        for text, vec in zip(texts, embeddings):
            print(f"Text: {text!r}")
            print(f"Embedding (len={len(vec)}): {vec[:5]}…\n")
        return embeddings
    except Exception as e:
        print(f"Error: {e}")
        raise


if __name__ == "__main__":
    docs = ["The quick brown fox jumps over the lazy dog", "To be or not to be, that is the question."]
    get_and_print_embeddings(docs)
