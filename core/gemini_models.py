# core/gemini_models.py
"""List the Gemini models this API key can use for text generation.

We do NOT send a test request to every model: the free tier counts requests per
day. We only keep text models. If a model has no quota, core/extract.py moves on
to the next model (or to Groq).
"""

from typing import List, Tuple

from core.gemini_client import check_key, make_client, short_name

NON_TEXT_KEYWORDS = ("embedding", "imagen", "veo", "tts", "aqa", "image",
                     "live", "audio", "native", "robotics", "computer-use")


def list_gemini_models(api_key: str) -> List[str]:
    """Return usable model names, flash models first. Empty list if listing is not allowed."""
    client = make_client(api_key, 20000)
    names = []
    try:
        for m in client.models.list():
            name = short_name(m.name)
            actions = getattr(m, "supported_actions", None)
            if actions and "generateContent" not in actions:
                continue
            if "gemini" not in name.lower():
                continue
            if any(k in name.lower() for k in NON_TEXT_KEYWORDS):
                continue
            names.append(name)
    except Exception as e:
        print(f"Could not list Gemini models: {e}")
        return []
    return sorted(set(names), key=lambda n: ("flash" not in n, "lite" in n, n))


def check_gemini_key(api_key: str) -> Tuple[bool, str]:
    return check_key(api_key)


if __name__ == "__main__":
    import os
    from dotenv import load_dotenv

    load_dotenv()
    key = os.environ["GEMINI_API_KEY"]
    print("Key check:", check_key(key))
    for n in list_gemini_models(key):
        print("-", n)