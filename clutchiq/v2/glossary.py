"""Short explanations of common VALORANT concepts, in English and Romanian, answered offline.

These are general game knowledge, not ClutchIQ match data, so every answer starts with the
"General VALORANT knowledge" label (texts.py) and has no numbers. The chat uses them before asking a
language model: a general question (no team, player, map, round or "we/their") about one of these
concepts is answered here; other general questions go to the model (chat.py).

The texts are listed for review in docs/ai/glossary-review.md, generated from this file:
    python -m clutchiq.v2.glossary
"""
from __future__ import annotations

import re
from pathlib import Path

from . import roles
from .texts import L

# a general question: a question word first, a VALORANT concept, and nothing about a team, a player or us
GENERAL_ASK = (r"^(?:and |also |ok,? |so |but |și |si |iar |dar |bine,? )?"
               r"(?:how|what|what's|whats|why|when|which|explain|tell me|describe|define|is it|should|cum|ce|de ce|c[âa]nd|care|"
               r"explic[ăa]|descrie|spune-mi)\b")
GENERAL_TOPIC = (r"\b(?:trades?|trading|traded|refrags?|duelists?|initiators?|controllers?|sentinel|roles?|rol|rolul|roluri(?:le)?|"
                 r"eco|economy|economi[ae]|force[- ]?buys?|half[- ]?buys?|full[- ]?buys?|bonus|save rounds?|pistol rounds?|"
                 r"ult(?:imate)?s?|orbs?|spike|plant(?:ing)?|defus\w*|retakes?|post[- ]?plant|lurk\w*|igl|in-?game leader|entry|"
                 r"crosshair|peek\w*|util\w*|smokes?|flash\w*|operator|vandal|phantom|sheriff|crossfire|rotat\w*|execute|"
                 r"anchor|agents?|agen[țt]i|agentul|map control|default)\b")
PERSONAL = (r"\b(?:we|us|our|ours|my|me|i|i'm|their|they|them|his|her|noi|nostru|noastr[ăa]|no[șs]tri|lor|meu|mea|mei|eu|ei|ele|"
            r"echipa)\b")

_ROLE_WORDS = "|".join(roles.WORDS.values())

# key -> titles (en, ro), the pattern of the question, the text in each language; the first matching pattern wins,
# so the specific concepts come before the broad ones (economy, utility, roles)
ENTRIES = {
    "pistol": {
        "title": ("Pistol rounds", "Runda de pistol"),
        "match": r"pistol",
        "en": "The pistol round is the first round of each half. Everyone starts with few credits, so it's pistols, light "
              "shields and a bit of utility. Winning it gives a big economic edge for the next rounds, because the losing team "
              "usually has to save or force-buy. Tip: buy light shields and some utility, play close together and trade fast; "
              "at close range pistols kill quickly.",
        "ro": "Runda de pistol este prima rundă din fiecare repriză. Toată lumea începe cu puține credite, deci se joacă cu "
              "pistoale, scuturi ușoare și puțină utilitate. Dacă o câștigi, ai un avantaj economic mare în rundele următoare, "
              "pentru că echipa care pierde de obicei trebuie să facă save sau force-buy. Sfat: cumpărați scuturi ușoare și puțină "
              "utilitate, jucați aproape unul de altul și tradați repede; de aproape, pistoalele omoară rapid.",
    },
    "operator": {
        "title": ("Operator", "Operator"),
        "match": r"\boperator\w*|\bop\b",
        "en": "The Operator (or Op) is the most expensive sniper rifle: one hit to the body or the head kills, so it wins "
              "long-range angles. It is slow to move and aim with, and losing it costs a lot of credits. Teams play around it "
              "by holding long sightlines on defense or taking picks from a distance on attack. Tip: against an Operator, smoke "
              "or flash its angle before crossing and never peek it dry.",
        "ro": "Operatorul (sau Op) este cea mai scumpă pușcă cu lunetă: un singur glonț în corp sau în cap omoară, așa că domină "
              "unghiurile lungi. Te miști și țintești greu cu el, iar dacă îl pierzi costă multe credite. Echipele joacă în jurul "
              "lui: țin linii lungi de vedere în apărare sau iau kill-uri de la distanță în atac. Sfat: împotriva unui Operator, "
              "dați smoke sau flash pe unghiul lui înainte să traversați și nu-i dați niciodată peek fără utilitate.",
    },
    "post_plant": {
        "title": ("Post-plant", "Post-plant"),
        "match": r"post[- ]?plant",
        "en": "Post-plant is how the attackers play after the spike is down. They take positions that watch the spike from safe "
              "angles, often from outside the site, and keep utility (mollies, walls, turrets) to stop or delay the defuse. Now "
              "the defenders have to come to them, so the attackers can play for time. Tip: spread out so one flash or grenade "
              "can't catch two of you, and watch the spike, not only the entrances.",
        "ro": "Post-plant înseamnă felul în care joacă atacatorii după ce au plantat spike-ul. Iau poziții din care văd spike-ul "
              "din unghiuri sigure, des din afara site-ului, și păstrează utilitate (molly-uri, ziduri, turete) ca să oprească sau "
              "să întârzie defuse-ul. Acum apărătorii trebuie să vină la ei, așa că atacatorii pot juca pe timp. Sfat: împrăștiați-vă, "
              "ca un flash sau o grenadă să nu prindă doi dintre voi, și urmăriți spike-ul, nu doar intrările.",
    },
    "retakes": {
        "title": ("Retakes", "Retake"),
        "match": r"retake",
        "en": "A retake is when the defenders win the site back after the attackers have planted the spike. The defenders "
              "regroup, use their utility together to clear the spots where attackers hide after the plant, then defuse. Retakes "
              "work best when several players enter at the same time and when the utility comes first, not after the duels. "
              "Tip: wait for your teammates and go in together instead of trickling in one by one.",
        "ro": "Un retake înseamnă că apărătorii recuperează site-ul după ce atacatorii au plantat spike-ul. Apărătorii se "
              "regrupează, folosesc utilitatea împreună ca să curețe pozițiile în care se ascund atacatorii după plantare, apoi "
              "fac defuse. Retake-urile merg cel mai bine când intră mai mulți jucători în același timp și când utilitatea vine "
              "prima, nu după dueluri. Sfat: așteptați-vă coechipierii și intrați împreună, nu unul câte unul.",
    },
    "lurking": {
        "title": ("Lurking", "Lurk"),
        "match": r"lurk",
        "en": "A lurker plays away from the rest of the team, usually on the other side of the map, to catch defenders when they "
              "rotate, gather information, or hit the retake from behind. A lurk works when the timing is right (moving after "
              "the team has drawn attention) and when the lurker stays quiet. Tip: agree on your timing with the team; a lurk "
              "that is too early just dies alone, and one that is too late does nothing.",
        "ro": "Un lurker joacă departe de restul echipei, de obicei pe cealaltă parte a hărții, ca să prindă apărătorii când "
              "rotesc, să adune informații sau să lovească retake-ul din spate. Lurk-ul merge când timing-ul e bun (se mișcă după "
              "ce echipa a atras atenția) și când lurker-ul rămâne silențios. Sfat: stabiliți timing-ul cu echipa; un lurk prea "
              "devreme doar moare singur, iar unul prea târziu nu ajută cu nimic.",
    },
    "entry": {
        "title": ("Entry", "Entry"),
        "match": r"\bentry|\bentries",
        "en": "The entry (or entry fragger) is the first player into a site on attack, usually a duelist. Their job is to take "
              "the first fights and create space so the rest of the team can follow; even dying is fine if a teammate trades "
              "them right away. Tip: enter right behind your team's utility (a flash or recon just before), and always have a "
              "teammate ready to trade you.",
        "ro": "Entry-ul (sau entry fragger-ul) este primul jucător care intră pe site în atac, de obicei un duelist. Rolul lui "
              "este să ia primele lupte și să facă loc, ca restul echipei să poată intra după el; chiar dacă moare, e în regulă "
              "dacă un coechipier îl tradează imediat. Sfat: intră imediat după utilitatea echipei (un flash sau un recon chiar "
              "înainte) și ai mereu un coechipier gata să te tradeze.",
    },
    "trades": {
        "title": ("Trades", "Trade-uri"),
        "match": r"\btrad|refrag",
        "en": "A trade is when a teammate kills the enemy who just killed you, right away, so the fight ends even instead of "
              "giving them a free kill. It only works if a teammate is close enough to see your killer and can swing or re-peek "
              "right after you. If you die alone, far from everyone, nobody can trade you. Tip: play in pairs, peek together or "
              "one right after the other, and call where you died so your teammate knows where to aim.",
        "ro": "Un trade înseamnă că un coechipier îl omoară imediat pe inamicul care tocmai te-a omorât, așa că lupta se termină "
              "la egalitate, nu cu un kill gratis pentru ei. Merge doar dacă un coechipier e destul de aproape ca să-l vadă pe cel "
              "care te-a omorât și poate da peek imediat după tine. Dacă mori singur, departe de toți, nimeni nu te poate trada. "
              "Sfat: jucați în perechi, dați peek împreună sau unul imediat după altul și anunțați unde ați murit, ca "
              "coechipierul să știe unde să țintească.",
    },
    "economy": {
        "title": ("Economy and buy types", "Economie și tipuri de buy"),
        "match": r"\beco\b|econom|force[- ]?buy|half[- ]?buy|full[- ]?buy|\bbonus\b|\bsave\b|\bbuys?\b|credit",
        "en": "Every round you earn credits: more for a win, less for a loss (the loss bonus grows while you keep losing), plus "
              "credits for kills and for planting the spike. Buy types: **full buy** (rifles or an Operator, full shields and "
              "utility); **half buy** or **force buy** (cheaper guns like the Spectre, Marshal or Sheriff when you can't afford "
              "a full buy but need the round); **eco** or **save** (buy little or nothing so you can full-buy next round); "
              "**bonus** (after a won round, keeping the cheap guns that survived instead of rebuying). Tip: buy as a team; "
              "five players on the same plan beat a mix of rifles and pistols.",
        "ro": "În fiecare rundă primiți credite: mai multe pentru o victorie, mai puține pentru o înfrângere (bonusul de "
              "înfrângere crește cât timp pierdeți la rând), plus credite pentru kill-uri și pentru plantarea spike-ului. Tipuri "
              "de buy: **full buy** (puști sau Operator, scuturi complete și utilitate); **half buy** sau **force buy** (arme mai "
              "ieftine, ca Spectre, Marshal sau Sheriff, când nu vă permiteți full buy, dar aveți nevoie de rundă); **eco** sau "
              "**save** (cumpărați puțin sau nimic, ca să puteți face full buy runda următoare); **bonus** (după o rundă "
              "câștigată, păstrați armele ieftine care au supraviețuit în loc să cumpărați din nou). Sfat: cumpărați ca echipă; "
              "cinci jucători cu același plan bat un amestec de puști și pistoale.",
    },
    "utility": {
        "title": ("Utility", "Utilitate"),
        "match": r"\butil|abilit|smoke|flash|moll",
        "en": "Utility means the agents' abilities: smokes, flashes, stuns, recon, mollies (areas that deal damage), walls, traps "
              "and heals. Good utility is used with a plan: smokes to cut sightlines before you cross, flashes right before a "
              "peek, recon to find enemies, mollies to clear corners or stop a defuse. Tip: don't spend all your utility early in "
              "the round when you will need it for the execute or the retake.",
        "ro": "Utilitatea înseamnă abilitățile agenților: smoke-uri, flash-uri, stun-uri, recon, molly-uri (zone care fac damage), "
              "ziduri, capcane și heal-uri. Utilitatea bună se folosește cu un plan: smoke-uri ca să tai liniile de vedere înainte "
              "să traversezi, flash-uri chiar înainte de un peek, recon ca să găsești inamicii, molly-uri ca să cureți colțuri sau "
              "să oprești un defuse. Sfat: nu cheltui toată utilitatea la începutul rundei, când vei avea nevoie de ea pentru "
              "execute sau retake.",
    },
    "roles": {
        "title": ("Agent roles", "Rolurile agenților"),
        "match": r"\broles?\b|\brol(?:ul|uri|urile)?\b|" + _ROLE_WORDS,
        "en": "Every agent has one of four roles. **Duelists** ({duelist}) take the first fights and make space for the team. "
              "**Initiators** ({initiator}) find enemies and help teammates win fights with recon, flashes and stuns. "
              "**Controllers** ({controller}) block vision with smokes and walls so the team can cross or hold safely. "
              "**Sentinels** ({sentinel}) lock down a site and watch flanks with traps, turrets and slows. Tip: most pro comps "
              "play at least one controller and one initiator.",
        "ro": "Fiecare agent are unul din patru roluri. **Dueliștii** ({duelist}) iau primele lupte și fac loc echipei. "
              "**Inițiatorii** ({initiator}) găsesc inamicii și îi ajută pe coechipieri să câștige dueluri cu recon, flash-uri "
              "și stun-uri. **Controllerii** ({controller}) blochează vederea cu smoke-uri și ziduri, ca echipa să poată trece "
              "sau ține o zonă în siguranță. **Santinelele** ({sentinel}) închid un site și păzesc flancurile cu capcane, turete "
              "și slow-uri. Sfat: cele mai multe compoziții pro au cel puțin un controller și un inițiator.",
    },
}


def is_general(q) -> bool:
    """A general VALORANT question with no team, player, map, round or 'we/their' in it."""
    if q.teams or q.player or q.map_named or q.round_n is not None or re.search(PERSONAL, q.low):
        return False
    if not re.search(GENERAL_ASK, q.low):
        return False
    return bool(re.search(GENERAL_TOPIC, q.low) or any(re.search(e["match"], q.low) for e in ENTRIES.values()))


def lookup(q) -> str | None:
    """The glossary entry a general question asks about, or None."""
    if not is_general(q):
        return None
    return next((key for key, e in ENTRIES.items() if re.search(e["match"], q.low)), None)


def text(key: str, lang: str) -> str:
    """The explanation of `key` in `lang` (without the general-knowledge label)."""
    e = ENTRIES[key]
    body = e["ro"] if lang == "ro" else e["en"]
    return body.format(**{r: ", ".join(roles.agent_name(a) for a in roles.agents_of(r)) for r in roles.ROLES})


def answer(key: str, lang: str) -> str:
    return L(lang)["general_prefix"] + " " + text(key, lang)


REVIEW_DOC = Path(__file__).resolve().parents[2] / "docs" / "ai" / "glossary-review.md"


def review_markdown() -> str:
    """docs/ai/glossary-review.md: every entry as the chat shows it, in both languages, with a review checkbox."""
    out = ["# Glossary review", "",
           "The offline assistant answers these general VALORANT questions itself, before asking a language model",
           "(`clutchiq/v2/glossary.py`). They are general game knowledge, not ClutchIQ match data, so each answer starts",
           "with the label below and contains no numbers. This file is generated from the code; after editing a text, run",
           "`python -m clutchiq.v2.glossary` (a test checks that this file is up to date).", "",
           "| # | Concept | Asked for example as |", "|---|---|---|"]
    examples = {"pistol": "how do pistol rounds work? / ce e o rundă de pistol?", "operator": "what is the Operator?",
                "post_plant": "what is post-plant?", "retakes": "how do retakes work?",
                "lurking": "what does lurking mean? / ce înseamnă lurk?", "entry": "what does an entry do?",
                "trades": "how do trades work? / cum funcționează trade-urile?", "economy": "what is an eco round? / what's a force buy?",
                "utility": "what is utility?", "roles": "what does a controller do? / ce face un inițiator?"}
    for i, (key, e) in enumerate(ENTRIES.items(), 1):
        out.append(f"| {i} | {e['title'][0]} | {examples.get(key, '')} |")
    for i, (key, e) in enumerate(ENTRIES.items(), 1):
        out += ["", f"## {i}. {e['title'][0]} / {e['title'][1]}", "", f"Question pattern: `{e['match']}`", "",
                "**English**", "", "> " + answer(key, "en"), "", "**Romanian**", "", "> " + answer(key, "ro"), "",
                "- [ ] reviewed"]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    REVIEW_DOC.parent.mkdir(parents=True, exist_ok=True)
    REVIEW_DOC.write_text(review_markdown(), encoding="utf-8")
    print(f"wrote {REVIEW_DOC}")
