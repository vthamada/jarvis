"""Explicit read-only LM Studio discovery for the local operator, never the browser."""
import http.client
import json
import sys
from collections import Counter


def _unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError
    return result


def _ids(body):
    from apps.jarvis_api.local_conversation_profile import studio_label

    payload = json.loads(body.decode("utf-8"), object_pairs_hook=_unique)
    models = payload.get("models") if type(payload) is dict else None
    if type(models) is not list or len(models) > 256:
        raise ValueError
    found, keys, instances = [], set(), Counter()
    for model in models:
        if type(model) is not dict:
            raise ValueError
        key, loaded = model.get("key"), model.get("loaded_instances")
        if type(key) is not str or key in keys or type(loaded) is not list:
            raise ValueError
        keys.add(key)
        for instance in loaded:
            if type(instance) is not dict or type(instance.get("id")) is not str:
                raise ValueError
            instances[instance["id"]] += 1
        if model.get("type") != "llm" or len(loaded) != 1 or loaded[0]["id"] != key:
            continue
        try:
            studio_label(key)
        except ValueError:
            continue
        found.append(key)
    return tuple(sorted(key for key in found if instances[key] == 1))


def loaded_models():
    """No proxy, redirects, credentials, prompt, or load request."""
    client = http.client.HTTPConnection("127.0.0.1", 1234, timeout=3)
    try:
        client.request("GET", "/api/v1/models")
        response = client.getresponse()
        if response.status in (401, 403):
            print("O servidor exige autenticação. Este seletor não recebe chaves.",
                  file=sys.stderr)
            raise ValueError
        media = response.getheader("Content-Type") or ""
        if response.status != 200 or media.partition(";")[0].strip().lower() != "application/json":
            raise ValueError
        data = response.read(256001)
        if len(data) > 256000:
            raise ValueError
        return _ids(data)
    except (OSError, http.client.HTTPException, ValueError, RecursionError):
        raise ValueError("studio_catalog_unavailable") from None
    finally:
        client.close()


def select_model():
    print("LM Studio em 127.0.0.1:1234. Use apenas um servidor confiável.")
    print("O terminal mostrará IDs públicos já carregados e os conferirá após INICIAR.")
    answer = input("Consultar esse catálogo sem enviar chaves ou perguntas? [s/N] ")
    if answer.strip().lower() != "s":
        raise ValueError
    choices = loaded_models()
    if not choices:
        print("Nenhuma instância de conversa compatível já carregada.", file=sys.stderr)
        raise ValueError
    for index, key in enumerate(choices, 1):
        print(f"{index}. {key}")
    choice = input("Número do modelo local (vazio cancela): ").strip()
    if not choice.isascii() or not choice.isdecimal() or choice.startswith("0"):
        raise ValueError
    if len(choice) > 3 or int(choice) > len(choices):
        raise ValueError
    return choices[int(choice) - 1]
