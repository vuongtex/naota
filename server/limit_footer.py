"""The closing remark a coding tool prints under "you've hit your limit".

limit_reader.py knows the common remarks word for word. Tools reword them often, so this file judges the
others by vocabulary: every word must belong to talk about a plan, and one word must be about nothing else.
A customer's answer that merely mentions a limit always brings a word of its own and is kept.
"""
import re

LONGEST = 200  # characters; the longest remark seen from a tool has 80

# Words that tie a sentence to the plan of an AI tool.
_ANCHORS = frozenset("""usage quota quotas reset resets relaunch cli billing pay-as-you-go auto-reload reauthenticate
anthropic_api_key openai_api_key gemini_api_key""".split())
_PAIRS = re.compile(
    r"\b(?:(?:higher|raise|plan|usage|request|your) limits?|(?:the|raise the) limit\b|(?:pro|max|team|plus|ai) plans?\b"
    r"|refresh your plan\b|another plan|upgrade to (?:pro|max|plus|team)|next window|window (?:to )?(?:opens|reset)"
    r"|(?:for|more) credits|your credits|sending (?:another|more) requests?"
    r"|send your message again|(?:gemini|claude|gpt) (?:flash|pro|opus|sonnet|haiku|mini) instead|with an api key)")
_FILLER = frozenset("""a an and or the this that your you to of for on in at by from with is be been has have was will it its if
when until before after again more another next higher current available please need try use see read learn check show set
up enable type enter run rerun request wait hold off give few hours minutes hour tomorrow later early get getting
continue pick where left send sending message purchase add buy raise discuss contact ask consider moving move upgrade log
sign out back refresh reauthenticate stopped closed cancelled canceled aborted exited ended opens open past
limit limits plan plans credits credit account settings dashboard page details about information documentation docs
history status commands command window session run agent tool task request requests api key bill
organization's organization owner admin sales support retry pro max team plus flash opus sonnet haiku gemini claude code
codex chatgpt gpt google ai anthropic openai instead remaining""".split())
_COMMAND = re.compile(r"(?:^|(?<=\s))/(?:usage|usage-credits|extra-usage|stats|status|help|login|logout|upgrade|model|cost)(?=[\s.:,]|$)")
# Only a help page or a page about usage counts; a home page or a shared chat may be the answer itself.
_LINK = re.compile(r"https://(?:(?:help|support)\.(?:claude|anthropic|openai|chatgpt)\.com(?:/(?:en/)?(?:articles/)?(?:\d+|[\w-]*(?:usage|limits)[\w-]*)?/?)?"
                   r"|(?:claude\.ai|chatgpt\.com)/(?:codex/)?settings/(?:usage|billing)"
                   r"|developers\.openai\.com/codex/(?:pricing|limits))(?=[\s.,;)]|$)", re.IGNORECASE)
_BREAK = re.compile(r"(?<=[.!?])\s+|\n+")


def _about_the_plan(sentence: str) -> bool:
    text = _LINK.sub(" \x01 ", sentence.lower())
    text = _COMMAND.sub(" \x02 ", text)
    if "/" in text:
        return False  # an address or a command of something else
    words = [word for word in (raw.strip(".,:;!?()'\"*") for raw in text.split()) if word]
    if not all(word in _FILLER or word in _ANCHORS or word in "\x01\x02" for word in words):
        return False
    return any(word in _ANCHORS or word in "\x01\x02" for word in words) or bool(_PAIRS.search(" ".join(words)))


def is_footer(rest: str) -> bool:
    """Is what follows the notice nothing but the tool's own remarks about the plan?"""
    rest = rest.strip(" \t\r\n.\u00b7")
    if not rest or len(rest) > LONGEST or not rest.isascii():
        return False
    return all(_about_the_plan(part) for part in _BREAK.split(rest) if part.strip())
