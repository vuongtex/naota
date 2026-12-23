"""Put values into a sentence from the word files."""
import re


def fill(sentence, **values):
    """"... {name} ..." with the values in place. A value may hold braces of its own: it is never read again."""
    return re.sub(r"\{(\w+)\}", lambda m: str(values.get(m.group(1), m.group())), sentence)
