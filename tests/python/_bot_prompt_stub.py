"""Stands in for bot_prompt.PromptBuilder, which another writer delivers: same face, bare words."""


class PromptBuilder:
    def __init__(self, **parts):
        self.parts = parts

    def compose(self, bot, place, *, called, hard_ok, split, docs, profile, ad, address, labels, plugin, group, order, staff_answer, asked):
        raised = bot.get("_raised") or {}
        return "\n".join(str(x) for x in (
            self.parts["read_agent"](bot["agent"])["body"], "" if called else "Nobody called you", (docs or {}).get("khoi", ""), profile, ad,
            address, labels, plugin, group, order, staff_answer, asked, raised.get("name", ""), f"hard_ok={hard_ok} split={split}"))

    def rule_on(self, bot, code):
        return self.parts["rule_on"](bot, code)

    def can(self, channel, what):
        return self.parts["channel_can"](channel, what)

    def clean(self, text):
        return text

    def private_facts(self, place, meta):
        return (self.parts["profile"](*place.key), meta.get("ad") or {}) if place.private else ("", {})

    async def address_hint(self, bot, place, meta):
        return ""

    def customer_label(self):
        return "<<label>>"

    def need_human_words(self):
        return "<<need human>>"

    def attached(self, flat_text):
        return f"<<attached>>{flat_text}<<end>>" if flat_text else ""

    def next_message(self):
        return "<<no new message>>"

    def order_reminder(self, order):
        return f"<<order>>{order}"
