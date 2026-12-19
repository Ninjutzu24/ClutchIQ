# Glossary review

The offline assistant answers these general VALORANT questions itself, before asking a language model
(`clutchiq/v2/glossary.py`). They are general game knowledge, not ClutchIQ match data, so each answer starts
with the label below and contains no numbers. This file is generated from the code; after editing a text, run
`python -m clutchiq.v2.glossary` (a test checks that this file is up to date).

| # | Concept | Asked for example as |
|---|---|---|
| 1 | Pistol rounds | how do pistol rounds work? / ce e o rundă de pistol? |
| 2 | Operator | what is the Operator? |
| 3 | Post-plant | what is post-plant? |
| 4 | Retakes | how do retakes work? |
| 5 | Lurking | what does lurking mean? / ce înseamnă lurk? |
| 6 | Entry | what does an entry do? |
| 7 | Trades | how do trades work? / cum funcționează trade-urile? |
| 8 | Economy and buy types | what is an eco round? / what's a force buy? |
| 9 | Utility | what is utility? |
| 10 | Agent roles | what does a controller do? / ce face un inițiator? |

## 1. Pistol rounds / Runda de pistol

Question pattern: `pistol`

**English**

> General VALORANT knowledge, not from the match data: The pistol round is the first round of each half. Everyone starts with few credits, so it's pistols, light shields and a bit of utility. Winning it gives a big economic edge for the next rounds, because the losing team usually has to save or force-buy. Tip: buy light shields and some utility, play close together and trade fast; at close range pistols kill quickly.

**Romanian**

> Cunoștințe generale despre VALORANT, nu din datele meciurilor: Runda de pistol este prima rundă din fiecare repriză. Toată lumea începe cu puține credite, deci se joacă cu pistoale, scuturi ușoare și puțină utilitate. Dacă o câștigi, ai un avantaj economic mare în rundele următoare, pentru că echipa care pierde de obicei trebuie să facă save sau force-buy. Sfat: cumpărați scuturi ușoare și puțină utilitate, jucați aproape unul de altul și tradați repede; de aproape, pistoalele omoară rapid.

- [ ] reviewed

## 2. Operator / Operator

Question pattern: `\boperator\w*|\bop\b`

**English**

> General VALORANT knowledge, not from the match data: The Operator (or Op) is the most expensive sniper rifle: one hit to the body or the head kills, so it wins long-range angles. It is slow to move and aim with, and losing it costs a lot of credits. Teams play around it by holding long sightlines on defense or taking picks from a distance on attack. Tip: against an Operator, smoke or flash its angle before crossing and never peek it dry.

**Romanian**

> Cunoștințe generale despre VALORANT, nu din datele meciurilor: Operatorul (sau Op) este cea mai scumpă pușcă cu lunetă: un singur glonț în corp sau în cap omoară, așa că domină unghiurile lungi. Te miști și țintești greu cu el, iar dacă îl pierzi costă multe credite. Echipele joacă în jurul lui: țin linii lungi de vedere în apărare sau iau kill-uri de la distanță în atac. Sfat: împotriva unui Operator, dați smoke sau flash pe unghiul lui înainte să traversați și nu-i dați niciodată peek fără utilitate.

- [ ] reviewed

## 3. Post-plant / Post-plant

Question pattern: `post[- ]?plant`

**English**

> General VALORANT knowledge, not from the match data: Post-plant is how the attackers play after the spike is down. They take positions that watch the spike from safe angles, often from outside the site, and keep utility (mollies, walls, turrets) to stop or delay the defuse. Now the defenders have to come to them, so the attackers can play for time. Tip: spread out so one flash or grenade can't catch two of you, and watch the spike, not only the entrances.

**Romanian**

> Cunoștințe generale despre VALORANT, nu din datele meciurilor: Post-plant înseamnă felul în care joacă atacatorii după ce au plantat spike-ul. Iau poziții din care văd spike-ul din unghiuri sigure, des din afara site-ului, și păstrează utilitate (molly-uri, ziduri, turete) ca să oprească sau să întârzie defuse-ul. Acum apărătorii trebuie să vină la ei, așa că atacatorii pot juca pe timp. Sfat: împrăștiați-vă, ca un flash sau o grenadă să nu prindă doi dintre voi, și urmăriți spike-ul, nu doar intrările.

- [ ] reviewed

## 4. Retakes / Retake

Question pattern: `retake`

**English**

> General VALORANT knowledge, not from the match data: A retake is when the defenders win the site back after the attackers have planted the spike. The defenders regroup, use their utility together to clear the spots where attackers hide after the plant, then defuse. Retakes work best when several players enter at the same time and when the utility comes first, not after the duels. Tip: wait for your teammates and go in together instead of trickling in one by one.

**Romanian**

> Cunoștințe generale despre VALORANT, nu din datele meciurilor: Un retake înseamnă că apărătorii recuperează site-ul după ce atacatorii au plantat spike-ul. Apărătorii se regrupează, folosesc utilitatea împreună ca să curețe pozițiile în care se ascund atacatorii după plantare, apoi fac defuse. Retake-urile merg cel mai bine când intră mai mulți jucători în același timp și când utilitatea vine prima, nu după dueluri. Sfat: așteptați-vă coechipierii și intrați împreună, nu unul câte unul.

- [ ] reviewed

## 5. Lurking / Lurk

Question pattern: `lurk`

**English**

> General VALORANT knowledge, not from the match data: A lurker plays away from the rest of the team, usually on the other side of the map, to catch defenders when they rotate, gather information, or hit the retake from behind. A lurk works when the timing is right (moving after the team has drawn attention) and when the lurker stays quiet. Tip: agree on your timing with the team; a lurk that is too early just dies alone, and one that is too late does nothing.

**Romanian**

> Cunoștințe generale despre VALORANT, nu din datele meciurilor: Un lurker joacă departe de restul echipei, de obicei pe cealaltă parte a hărții, ca să prindă apărătorii când rotesc, să adune informații sau să lovească retake-ul din spate. Lurk-ul merge când timing-ul e bun (se mișcă după ce echipa a atras atenția) și când lurker-ul rămâne silențios. Sfat: stabiliți timing-ul cu echipa; un lurk prea devreme doar moare singur, iar unul prea târziu nu ajută cu nimic.

- [ ] reviewed

## 6. Entry / Entry

Question pattern: `\bentry|\bentries`

**English**

> General VALORANT knowledge, not from the match data: The entry (or entry fragger) is the first player into a site on attack, usually a duelist. Their job is to take the first fights and create space so the rest of the team can follow; even dying is fine if a teammate trades them right away. Tip: enter right behind your team's utility (a flash or recon just before), and always have a teammate ready to trade you.

**Romanian**

> Cunoștințe generale despre VALORANT, nu din datele meciurilor: Entry-ul (sau entry fragger-ul) este primul jucător care intră pe site în atac, de obicei un duelist. Rolul lui este să ia primele lupte și să facă loc, ca restul echipei să poată intra după el; chiar dacă moare, e în regulă dacă un coechipier îl tradează imediat. Sfat: intră imediat după utilitatea echipei (un flash sau un recon chiar înainte) și ai mereu un coechipier gata să te tradeze.

- [ ] reviewed

## 7. Trades / Trade-uri

Question pattern: `\btrad|refrag`

**English**

> General VALORANT knowledge, not from the match data: A trade is when a teammate kills the enemy who just killed you, right away, so the fight ends even instead of giving them a free kill. It only works if a teammate is close enough to see your killer and can swing or re-peek right after you. If you die alone, far from everyone, nobody can trade you. Tip: play in pairs, peek together or one right after the other, and call where you died so your teammate knows where to aim.

**Romanian**

> Cunoștințe generale despre VALORANT, nu din datele meciurilor: Un trade înseamnă că un coechipier îl omoară imediat pe inamicul care tocmai te-a omorât, așa că lupta se termină la egalitate, nu cu un kill gratis pentru ei. Merge doar dacă un coechipier e destul de aproape ca să-l vadă pe cel care te-a omorât și poate da peek imediat după tine. Dacă mori singur, departe de toți, nimeni nu te poate trada. Sfat: jucați în perechi, dați peek împreună sau unul imediat după altul și anunțați unde ați murit, ca coechipierul să știe unde să țintească.

- [ ] reviewed

## 8. Economy and buy types / Economie și tipuri de buy

Question pattern: `\beco\b|econom|force[- ]?buy|half[- ]?buy|full[- ]?buy|\bbonus\b|\bsave\b|\bbuys?\b|credit`

**English**

> General VALORANT knowledge, not from the match data: Every round you earn credits: more for a win, less for a loss (the loss bonus grows while you keep losing), plus credits for kills and for planting the spike. Buy types: **full buy** (rifles or an Operator, full shields and utility); **half buy** or **force buy** (cheaper guns like the Spectre, Marshal or Sheriff when you can't afford a full buy but need the round); **eco** or **save** (buy little or nothing so you can full-buy next round); **bonus** (after a won round, keeping the cheap guns that survived instead of rebuying). Tip: buy as a team; five players on the same plan beat a mix of rifles and pistols.

**Romanian**

> Cunoștințe generale despre VALORANT, nu din datele meciurilor: În fiecare rundă primiți credite: mai multe pentru o victorie, mai puține pentru o înfrângere (bonusul de înfrângere crește cât timp pierdeți la rând), plus credite pentru kill-uri și pentru plantarea spike-ului. Tipuri de buy: **full buy** (puști sau Operator, scuturi complete și utilitate); **half buy** sau **force buy** (arme mai ieftine, ca Spectre, Marshal sau Sheriff, când nu vă permiteți full buy, dar aveți nevoie de rundă); **eco** sau **save** (cumpărați puțin sau nimic, ca să puteți face full buy runda următoare); **bonus** (după o rundă câștigată, păstrați armele ieftine care au supraviețuit în loc să cumpărați din nou). Sfat: cumpărați ca echipă; cinci jucători cu același plan bat un amestec de puști și pistoale.

- [ ] reviewed

## 9. Utility / Utilitate

Question pattern: `\butil|abilit|smoke|flash|moll`

**English**

> General VALORANT knowledge, not from the match data: Utility means the agents' abilities: smokes, flashes, stuns, recon, mollies (areas that deal damage), walls, traps and heals. Good utility is used with a plan: smokes to cut sightlines before you cross, flashes right before a peek, recon to find enemies, mollies to clear corners or stop a defuse. Tip: don't spend all your utility early in the round when you will need it for the execute or the retake.

**Romanian**

> Cunoștințe generale despre VALORANT, nu din datele meciurilor: Utilitatea înseamnă abilitățile agenților: smoke-uri, flash-uri, stun-uri, recon, molly-uri (zone care fac damage), ziduri, capcane și heal-uri. Utilitatea bună se folosește cu un plan: smoke-uri ca să tai liniile de vedere înainte să traversezi, flash-uri chiar înainte de un peek, recon ca să găsești inamicii, molly-uri ca să cureți colțuri sau să oprești un defuse. Sfat: nu cheltui toată utilitatea la începutul rundei, când vei avea nevoie de ea pentru execute sau retake.

- [ ] reviewed

## 10. Agent roles / Rolurile agenților

Question pattern: `\broles?\b|\brol(?:ul|uri|urile)?\b|duel[iș]st\w*|ini[țţt]iator\w*|controller\w*|smoker\w*|sentinel(?!s\b)\w*|santinel\w*`

**English**

> General VALORANT knowledge, not from the match data: Every agent has one of four roles. **Duelists** (Jett, Raze, Reyna, Phoenix, Neon, Yoru, Iso, Waylay) take the first fights and make space for the team. **Initiators** (Sova, Breach, Skye, KAY/O, Fade, Gekko, Tejo) find enemies and help teammates win fights with recon, flashes and stuns. **Controllers** (Omen, Brimstone, Viper, Astra, Harbor, Clove) block vision with smokes and walls so the team can cross or hold safely. **Sentinels** (Sage, Cypher, Killjoy, Chamber, Deadlock, Vyse, Veto) lock down a site and watch flanks with traps, turrets and slows. Tip: most pro comps play at least one controller and one initiator.

**Romanian**

> Cunoștințe generale despre VALORANT, nu din datele meciurilor: Fiecare agent are unul din patru roluri. **Dueliștii** (Jett, Raze, Reyna, Phoenix, Neon, Yoru, Iso, Waylay) iau primele lupte și fac loc echipei. **Inițiatorii** (Sova, Breach, Skye, KAY/O, Fade, Gekko, Tejo) găsesc inamicii și îi ajută pe coechipieri să câștige dueluri cu recon, flash-uri și stun-uri. **Controllerii** (Omen, Brimstone, Viper, Astra, Harbor, Clove) blochează vederea cu smoke-uri și ziduri, ca echipa să poată trece sau ține o zonă în siguranță. **Santinelele** (Sage, Cypher, Killjoy, Chamber, Deadlock, Vyse, Veto) închid un site și păzesc flancurile cu capcane, turete și slow-uri. Sfat: cele mai multe compoziții pro au cel puțin un controller și un inițiator.

- [ ] reviewed
