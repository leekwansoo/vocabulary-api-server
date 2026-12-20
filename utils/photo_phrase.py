import base64

import requests


def generate_photo_phrase(title, meaning, image):
    if not image:
        raise ValueError("The photo is empty.")
    prompt = (
        "Write a warm photo caption in one paragraph of 45 to 55 words, "
        "aiming for 50 words. Use several sentences expressing feelings inspired "
        "by this image and the provided title. Use any supplied keywords or context "
        "naturally in the caption. Return only the caption. Do not infer identities "
        "or invent personal facts that were not provided.\n"
        f"Title: {title}\nKeywords or context: {meaning}"
    )
    with requests.Session() as session:
        session.trust_env = False
        response = session.post(
            "http://127.0.0.1:11434/api/generate",
            json={
                "model": "qwen2.5vl:7b",
                "prompt": prompt,
                "images": [base64.b64encode(image).decode("ascii")],
                "stream": False,
            },
            timeout=(3, 300),
        )
        if not response.ok:
            try:
                error_data = response.json()
            except requests.exceptions.JSONDecodeError:
                error_data = {}
            detail = error_data.get("error") if isinstance(error_data, dict) else None
            raise ValueError(f"Ollama returned HTTP {response.status_code}: {detail or response.reason}")
        result = response.json()
    generated = result.get("response") if isinstance(result, dict) else None
    if not isinstance(generated, str) or not generated.strip():
        raise ValueError("Ollama returned an empty or invalid phrase.")
    return generated.strip()
