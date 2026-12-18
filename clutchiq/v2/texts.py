"""Answer templates of the offline assistant, in English and Romanian.

Every sentence the offline engine writes lives here, so a language is one dict. The analysis content
quoted inside answers (round facts, scouting notes) comes from the engine and is in English.
"""
from __future__ import annotations

T = {
    "en": {
        "hello": ["Hey! Ready to find some free rounds? 🔍", "Hi! What are we fixing today?", "Hi! Give me a match, a player or an opponent."],
        "thanks": ["Anytime. Now go win those 50/50s. 💪", "Glad to help!"],
        "joke": ["Why did the Sentinel bring a ladder? To hold a higher angle. 🪜", "My favourite agent? The one who trades their entry. 😉"],
        "help": "I can help with:\n• **Your mistakes**: open a player and ask “Where did I make mistakes?”\n• **A round**: “Explain round 16”\n"
                "• **A plan**: “How do we beat NRG on Lotus?” or “What should we do on pistol vs LOUD?”\n• **Picks & bans**: “Which map should we pick against G2?”\n"
                "• **A player**: “How does Xeppaa usually die?”\n• **Your habits**: “What works for us on Haven?”",
        "llm_hint": "\n\n_(Tip: for free-form questions in any language, run a local model with Ollama — see README.)_",
        "nomatch": "Open a match first, then ask me about its rounds.",
        "no_round": "Round {n} is not in this map (it has {total} rounds).",
        "round": "**Round {n}** ({s}, {r}). Win chance started at {a} and peaked at {b}.",
        "thrown": " This round was **thrown**: you were clearly winning and lost it.",
        "won": "won", "lost": "lost",
        "round_word": "Round",
        "mistakes_head": "**{n}** — rating {r} (impact {i:+.1f}).",
        "player_head": "**{n}** ({t}): last {g} maps, average impact {i:+.1f} per round.",
        "dies": "Usually dies by: {x}.", "where": "Most deaths in: {x}.", "best_maps": "Best maps: {x}.",
        "top_head": "**{t}** — most impactful players",
        "top_line": "• **{n}** ({a}): impact {i:+.1f}/round, first duels {w}W-{l}L, {o} Operator kills",
        "maps_head": "**{t}'s map pool**",
        "ban": "Ban **{b}** (their best: {bw}/{bn} won). Pick **{p}** (their worst: {pw}/{pn}).",
        "beat_head": "**How to beat {t}**{m}",
        "record": "{g} maps · {w}-{l}",
        "weakest": "Weakest map: {m} ({w}/{n}).",
        "which_team": "Which team are you? Pick it in Matches or Strategy Lab, or write it: “We are Cloud9, how do we beat {t}?”",
        "which_map": "Which map? For example: “How do we beat {t} on Lotus?”",
        "which_map_works": "Which map? For example: “What works for us on Lotus?”",
        "which_team_works": "Which team? Open your team in the Strategy Lab, or write it: “What works for Cloud9 on Lotus?”",
        "no_games": "I have no games for {t}{m} yet.",
        "on_map": " on {m}",
        "plan_head": "**{a} vs {b} on {m}**",
        "auto_map": "\n_(No map given, so I used their most played map that both teams have data on: {m}. Name a map for another plan.)_",
        "plan_nodata": "No data for {a} or {b} on {m}. Maps where both have data: {c}.",
        "phase": "\n**{name}** ({side})\n{call}\nwhy: {why}",
        "side_both": "general", "side_attack": "you attack", "side_defense": "you defend",
        "works": "**What works**", "fails": "**What doesn't**", "none": "Not enough data yet.",
        "summary_won": "**{t} won {a}–{b} on {m}.** Here is what decided it:",
        "summary_lost": "**{t} lost {a}–{b} on {m}.** Here is where it was lost:",
        "thrown_rounds": "• Thrown rounds: {x}.",
        "phases": {},
        "sides": {},
    },
    "ro": {
        "hello": ["Salut! Hai să găsim runde câștigate gratis. 🔍", "Salut! Ce reparăm azi?", "Bună! Dă-mi un meci, un jucător sau un adversar."],
        "thanks": ["Oricând. Acum du-te și câștigă duelurile alea 50/50. 💪", "Cu plăcere!"],
        "joke": ["De ce a adus Sentinel-ul o scară? Ca să țină un unghi mai înalt. 🪜", "Agentul meu preferat? Cel care își tradează entry-ul. 😉"],
        "help": "Te pot ajuta cu:\n• **Greșelile tale**: deschide un jucător și întreabă „Unde am greșit?”\n• **O rundă**: „Explică runda 16”\n"
                "• **Un plan**: „Cum îi batem pe NRG pe Lotus?” sau „Ce facem pe pistol cu LOUD?”\n• **Pick & ban**: „Ce hartă alegem contra G2?”\n"
                "• **Un jucător**: „Cum moare de obicei Xeppaa?”\n• **Ce merge**: „Ce ne merge pe Haven?”",
        "llm_hint": "\n\n_(Pentru întrebări libere în orice limbă, pornește un model local cu Ollama — vezi README.)_",
        "nomatch": "Deschide întâi un meci, apoi întreabă-mă despre runde.",
        "no_round": "Runda {n} nu există pe harta asta (are {total} runde).",
        "round": "**Runda {n}** ({s}, {r}). Șansa de câștig a pornit de la {a} și a ajuns la maximum {b}.",
        "thrown": " Runda a fost **aruncată**: erați clar în avantaj și ați pierdut-o.",
        "won": "câștigată", "lost": "pierdută",
        "round_word": "Runda",
        "mistakes_head": "**{n}** — notă {r} (impact {i:+.1f}).",
        "player_head": "**{n}** ({t}): ultimele {g} hărți, impact mediu {i:+.1f} pe rundă.",
        "dies": "Moare de obicei: {x}.", "where": "Cele mai multe morți în: {x}.", "best_maps": "Cele mai bune hărți: {x}.",
        "top_head": "**{t}** — cei mai importanți jucători",
        "top_line": "• **{n}** ({a}): impact {i:+.1f}/rundă, primele dueluri {w}V-{l}Î, {o} kill-uri cu Operator",
        "maps_head": "**Hărțile lui {t}**",
        "ban": "Banează **{b}** (cea mai bună a lor: {bw}/{bn} câștigate). Alege **{p}** (cea mai slabă: {pw}/{pn}).",
        "beat_head": "**Cum îi bați pe {t}**{m}",
        "record": "{g} hărți · {w}-{l}",
        "weakest": "Harta lor cea mai slabă: {m} ({w}/{n}).",
        "which_team": "Ce echipă sunteți voi? Alege-o în Matches sau Strategy Lab, sau scrie: „Suntem Cloud9, cum îi batem pe {t}?”",
        "which_map": "Pe ce hartă? De exemplu: „Cum îi batem pe {t} pe Lotus?”",
        "which_map_works": "Pe ce hartă? De exemplu: „Ce ne merge pe Lotus?”",
        "which_team_works": "Ce echipă? Deschide echipa în Strategy Lab sau scrie: „Ce îi merge lui Cloud9 pe Lotus?”",
        "no_games": "Încă nu am meciuri pentru {t}{m}.",
        "on_map": " pe {m}",
        "plan_head": "**{a} vs {b} pe {m}**",
        "auto_map": "\n_(Nu ai zis harta, așa că am ales harta pe care o joacă cel mai des și pe care avem date pentru ambele echipe: {m}.)_",
        "plan_nodata": "Nu am date pentru {a} sau {b} pe {m}. Hărți unde au date amândouă: {c}.",
        "phase": "\n**{name}** ({side})\n{call}\nde ce: {why}",
        "side_both": "general", "side_attack": "voi în atac", "side_defense": "voi în apărare",
        "works": "**Ce merge**", "fails": "**Ce nu merge**", "none": "Încă nu sunt destule date.",
        "summary_won": "**{t} a câștigat {a}–{b} pe {m}.** Iată ce a decis harta:",
        "summary_lost": "**{t} a pierdut {a}–{b} pe {m}.** Iată unde s-a pierdut:",
        "thrown_rounds": "• Runde aruncate: {x}.",
        "phases": {"Pistol round": "Runda de pistol", "Round 2 (you won pistol)": "Runda 2 (ați câștigat pistolul)",
                   "Round 2 (you lost pistol)": "Runda 2 (ați pierdut pistolul)", "Gun rounds": "Runde cu arme",
                   "Key players": "Jucători-cheie", "Your team": "Echipa voastră"},
        "sides": {"attacker": "atac", "defender": "apărare"},
    },
}


def L(lang: str) -> dict:
    return T.get(lang, T["en"])
