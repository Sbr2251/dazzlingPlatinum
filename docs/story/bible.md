# Dazzling Platinum story bible

Source of truth for story facts. Built from the "Dazzling Platinum PRD" Google Doc plus the owner's answers.
Every decision here is approved by the owner. **NEEDS DESIGN** marks places that need map and art design.

Companion doc: `secrets.md` (who knows what, and when).

## Premise

A parallel Sinnoh. It looks like the Sinnoh the player knows from Platinum, but its history went differently.
Team Eclipse, a new organization, promises to bring back the dead. To do it, it wants Dialga (time) and Palkia
(space): with both, a death can be undone. Giratina (the world of the dead) is the one thing that can stand
against them, and in Arc 3 the player goes after it to stop Eclipse (owner decision, 2026-10-10).

At the start, Giratina throws the Cyrus from mainline Platinum out of the Distortion World and into this
world. He's the only person here who remembers the other Sinnoh, apart from the player.

## World rules

- **Team Galactic never existed here.** Nobody in this world knows Cyrus's face or what he did. Only the
  player does.
- **Map:** about 40% of the map changes (see `map_changes.md`).
- **Totems, rifts and field powers. There are no HMs.** Nothing is ever taught to your Pokemon. Each totem
  site has a portal into the Distortion World: step through, solve a puzzle (Cyrus guides), defeat the totem to
  calm it, and the rift closes. With that region's Gym badge **and** its totem calmed, the player can channel
  the totem's energy to clear one kind of field obstacle.

  | Gym | Totem | Site | Field power |
  |---|---|---|---|
  | 1 Canalave (Cheren) | Hitmonlee | Spiral Tower Summit, North Canalave | Smash rocks (Rock Smash) |
  | 2 Eterna (Gardenia) | Vespiquen | Eterna Forest | Cut trees (Cut) |
  | 3 Veilstone (Maylene) | Skarmory | Route 214 | Fly |
  | 4 Pastoria (Crasher Wake) | Lapras | Route 213, beside the dry Valor Basin | Surf |
  | 5 Hearthome (Fantina) | Spiritomb | Lost Tower, Route 209 | Clear fog (Defog) |
  | 6 Oreburgh (Roark) | Aggron | Oreburgh Mine / Iron Island | Push boulders (Strength) |
  | 7 Snowpoint (Candice) | Mamoswine | Acuity Lakefront | Climb cliffs (Rock Climb) |
  | 8 Sunyshore (Volkner) | Kingdra | Route 223 | Climb waterfalls (Waterfall) |

  Calmed totems go home. They can be caught in the postgame.

  **Story reason (approved):**
  - Calming a totem cleanses its shard: the pain drains out, it turns clear, and only the strength is left,
    given freely. A **Calm Shard**.
  - **Alice builds the Resonator** after the first totem (early Arc 2) to hold Calm Shards. Using it on an
    obstacle: "Hitmonlee's energy surges through the Resonator!", and a ghostly Hitmonlee clears it.
  - The badge is the region vouching for the player: a calmed totem only answers a trainer its Gym Leader has
    vouched for. Gym Leaders are the wardens who notice the rifts and send the player (Cheren sets this up at
    the end of Act 1 in Canalave).
  - Theme: Eclipse rips shard power out through pain; Darren is lent it freely. A Calm Shard is what turns
    Rowan. Cyrus, seeing one: "I took. You were given."
  - Every calmed totem closes a torture site and costs Eclipse shards, which is why the first Distortion World
    shard deposit matters so much to them.

  **To build:** eight Distortion World puzzle maps (the Act 1 wall-walk is the template). Replace
  the HM items and field-move menu with the Resonator, gated on the badge plus `FLAG_TOTEM_*_DEFEATED`. Surf now
  comes before Defog (reverse of stock), so map gating needs a check.
- **Two lakes have ancient palaces.** The Lake Verity castle was built long ago and dedicated to Palkia. Act 1
  happens there, and later Palkia is captured there. Lake Valor moves to southwest of Hearthome City
  (entrance in the top-left corner of Route 212) and has a clockwork palace (brass, gears, a giant clock)
  built in ancient times for Dialga.
- **Naming (2026-10-11 ruling):** the lake that was swallowed is the OLD Lake Valor (Arc 2 shows it hanging in the
  Distortion World over the Lapras totem: "LAKE VALOR - ROWBOATS FOR HIRE"). The Arc 3 palace lake southwest of Hearthome
  took the name; NPCs can call it "the new lake" or simply Lake Valor.
- **The old Lake Valor site is the Valor Basin:** a dry lakebed beside Valor Lakefront. Locals say
  it drained years ago in a research accident. It was really Eclipse's first torture experiment: the portal
  it tore open swallowed the lake into the Distortion World and killed Garius's father, who had come to stop it. He fought Eclipse and was against all of their work. Valor Lakefront has a memorial plaque; one of the names is "Elias, of Twinleaf
  Town."
- **Solaceon Town is the heart of Team Eclipse's public support** (not its headquarters; owner decision,
  2026-11-24). Eclipse runs the **Sanctuary** there: a grief hall open to anyone, the memorial wall, a registry
  tent where every death is written down (name, date, place), and a kennel "for the Pokemon of the departed".
  Believers live there because they lost someone. Indra keeps the records. Under the Sanctuary's "excavation" of
  the Solaceon Ruins, Eclipse keeps a **shard vault** in the last Ruins room, sealed by a barrier fed by three
  generators. The vein's shards are trucked there from the Lost Tower up Route 209. The International Police seize
  the Sanctuary after the raid (scene 3.4a); the wall stays and becomes a memorial garden in the postgame.
  Scenes and every NPC line: `docs/solaceon_redesign/screenplay.md`.
  - NEW (approved 2026-11-24): the registry's ledger has a fourth column, the Pokemon each dead person left behind and
    where it went ("Kennel, then truck"). The kennel ships them to the frames, like the Eclipse Haven.
- **Umbral Palace (NEEDS DESIGN):** Giratina's home deep under Mt. Coronet, past the molten depths, where the
  Distortion World portal is. The third ancient palace: Verity (Palkia), Valor (Dialga), Umbral (Giratina).
- **Shards** (also called crystals; same thing). Eclipse tortures Pokemon at hidden sites all over Sinnoh.
  Holding a Pokemon near the brink of death for a long time tears a portal into the Distortion World, and
  shards form on the other side. Shards let Eclipse control Dialga and Palkia. Late in Arc 3, Indra uses them to force a path to Giratina's
  palace while racing to stop the player.
- **The first Distortion World shard deposit:** late in Arc 2, Darren finds one while searching for Cyrus. It
  reaches Eclipse through Garius, and Eclipse starts harvesting the Distortion World, which powers the Arc 3
  captures. The player's own discovery fuels the villains' endgame.
- **The totem Pokemon are the tortured Pokemon themselves.** When a portal tears open, the
  Pokemon is pulled through, and shard energy swells it into a huge, enraged totem guarding the shards. Beating a totem in the Distortion World drains the shard energy and frees it. Arc 1 ends with
  Rowan studying the Violet Shard Cyrus gave the player and explaining that totems exist and must be beaten
  in the Distortion World; nobody knows yet where shards come from. At first totems look like native
  guardians. The
  Act 1 Mawile is the first one: it's agitated because a shard is stuck in it.
- The Distortion World has gravity-seam puzzles: walking on walls along seams (see `docs/arc1/revision/`).

## Cast

### Darren (protagonist)
A new character, not Lucas. The player can pick a girl or a boy and names them; "Darren" is the
screenplay name. No in-game line should assume the player's gender.

### Garius (rival)
- His **father, Elias, is dead**. It's never said outright at first. The hints escalate (see `secrets.md`, track G).
- **His father fought Team Eclipse** and was against all of their work. He died at the Valor Basin trying to
  stop their first experiment. Darren and Cyrus learn this from Indra after Gym 8. Garius has spent the game
  helping the people his father died fighting.
- Admires Team Eclipse from his very first line ("Man, that Team Eclipse really is something").
- Brushes off the warning from Cynthia's grandma in Celestic Town.
- **Drifts in the open, spies in secret.** On the surface, Darren and the player watch him slip (arguments,
  clashing goals). In secret, he feeds Team Eclipse the group's plans. When Cyrus confesses in Jubilife, his
  anger is genuine and he demands Cyrus leave. Soon after, Eclipse recruits him by promising to bring his father
  back, and he realizes everyone will blame Cyrus for the leaks. Because his anger at the confession was real,
  that scene stays fair in hindsight.
- **Reveals himself** at the start of Arc 3, once a leak happens while Cyrus is provably away and Cyrus is cleared:
  "Darren, let's not play any more games. It was me all along." He then helps Eclipse capture Dialga and
  Palkia.
- **Inherits Dialga and Palkia.** Saros and Kahn capture them. Right after the player catches Giratina, the
  shards burn the two of them out, and Garius takes both, sure he's strong enough to avoid the same fate. The
  player stops him on Route 223 after Gym 8, before Victory Road, as the last remaining member of Team
  Eclipse.
- **Final battle:** the player, with Giratina, against Garius, with Dialga and Palkia.
- **Why the player faces him:** after Gym 8, Indra finds Darren and Cyrus. She warns them Garius is about to
  use Dialga and Palkia to bring his father back, and tells them the truth about his father. She's the leader
  who let go of her brother, warning about the one who won't let go of his father.
- **Redeemed.** On Route 223, Cyrus tells Garius the truth. Garius doesn't believe it for a second and battles
  anyway. Only after he's defeated does he realize that what he's doing is everything his father stood
  against.

### Cyrus (from mainline Platinum)
- **A good guy in this story.**
- **Arc 2, Canalave City: confesses.** Right after Gym 1 (Cheren), outside Canalave Library before heading north,
  he gathers Darren, Rowan and Garius, has everyone sit down, and tells them he led an evil organization in his
  world. Rowan defends him; Garius demands he leave.
- **A second rival.** After the confession, Rowan gives him the third starter: "This can be a new start for
  you." (he came through the rift with no Pokemon.) His starter beats Garius's and loses to yours.
- **Battles throughout :** (1) Canalave / Verity Bluffs, right after he gets his starter; (2) Celestic,
  after grandma's legend; (3) late Arc 2, the confrontation at the peak of suspicion ("Words prove nothing.
  Judge me the way trainers do."); (4) Arc 3 after he's cleared, before Gym 7; (5) before the Umbral Palace.
- **The search:** after battle 3 he goes into the Distortion World alone. Darren searches for him and finds the
  first shard deposit instead, reports it to Rowan and Garius while Cyrus is still missing, and Eclipse learns
  about it anyway. That's the leak that clears him.
- **Red herring for the leak.** From Arc 2 on, Team Eclipse keeps learning the group's plans before they act.
  Everyone suspects Cyrus, and so does the player; even Rowan's trust wears thin, until the battle and the leak
  that clears him at the end of Arc 2.
- Thrown out of the Distortion World by Giratina. Lands on the castle at Lake Verity.
- Guides the kids through the Distortion World puzzles and helps them fight the totems.
- Sees Lucas in Darren and Garius ("You remind me of somebody I knew before").
- In Platinum he tortured the lake trio with the Red Chain. Eclipse's shard method mirrors exactly what he did.
- He is living proof that someone can come back out of Giratina's world. Eclipse doesn't know this at first.
- Recognizes himself in Garius: someone so sure a loss can be fixed by force that he'll do anything. **He's the
  one who reaches Garius at the end.**
- **Faces Giratina** when the player catches it (scene 3.12) and understands it sent him: "You threw me out... No. You sent me. Here. To them."

### Why Giratina sent Cyrus here

Cyrus asks in Act 1: "Did the shadow cast me out?" The late answer: no, **it sent him.**

- **Why this world:** it's a world where Dialga and Palkia are about to be bent to one group's will, the same
  thing Cyrus once did. In Platinum, Giratina is what stopped him.
- **Why Cyrus:** he can read the Distortion World's seams after years inside it, and he knows from experience
  that Giratina is the counterweight to Dialga and Palkia.
- **What for:** once Eclipse holds Dialga and Palkia and it looks too late, Cyrus is the one person who knows
  there's still an answer: "There is one thing that can stand against them. I know, because it stood against
  me. Giratina." Giratina sent the man who would point a trainer to it, so it could be the counterweight again,
  this time on the trainer's side.
- **How it finds Giratina:** Cyrus's sense for the seams is the compass. Indra hears of the plan and races the
  player through the Coronet depths to stop them, forcing her way with shards (torture); the player is guided
  by the man Giratina sent (consent). That's why the player wins.
- **Plants:** Cyrus guiding the Distortion World puzzles from Act 1; a shadow watching at the edge of totem
  fights and in the Act 1 Distortion World (only the player notices); Cyrus's "I know this hum" (Act 1);
  Cynthia's grandma's warning that controlling the legendaries for personal goals has never ended well.
- **Payoff:** at the capture, Cyrus faces the creature that threw him out and understands why. The villain
  Giratina stopped from remaking the world with Dialga and Palkia becomes the man it trusted to help stop
  someone else from doing it.

### Professor Rowan
- Publicly calls Eclipse con artists: bringing back the dead is too good to be true.
- **Turning point:** learns that Cyrus came out of the Distortion World alive, and starts to believe it's
  possible.
- Then learns the way there is torturing Pokemon (the totems / shard victims) and rejects it. Looker's evidence
  in Pastoria is what shows him: "I was starting to believe it could be done. Not like this."

### Looker (International Police)
- Investigating Team Eclipse. He's the one who proves to the characters that Eclipse tortures Pokemon, and that
  the torture is why rifts open and totems appear.
- **Arc 1 cameo:** a man in a trench coat at the Jubilife rally, scribbling notes.
- **Arc 2, the Eclipse Haven (Eterna, after Gym 2):** the old Galactic building is a shelter where Eclipse takes
  in Pokemon whose trainers have died. Gardenia brought Pokemon there, but none were ever adopted. Looker is
  undercover as the janitor. Shipping manifests send crates to the rift sites: "Pokemon go in. Crates go out.
  And wherever the crates go, a rift tears open." Double battle: Darren and Gardenia against the Haven's staff.
- **Arc 2, Veilstone:** no record of Cyrus anywhere. "This man does not exist." The player knows why.
- **Arc 2, Pastoria (the proof):** a live Eclipse site on Route 213; they save the Pokemon in the frame, but the
  Lapras already pulled through is a totem. His evidence is Rowan's rejection beat.
- **Arc 3, Solaceon (the raid, scene 3.4a; owner decision, 2026-11-24):** he traces the vein's shards to the
  vault under the Solaceon Ruins and leads the raid. He takes the Sanctuary's records office while Darren and
  Cyrus go through the Ruins. He recovers the registry ledger (every card on the wall was copied into it), and his
  office seizes the Sanctuary. "We came to buy time. We bought a little. Not enough."

### Rowan's assistant
The protagonist the player leaves unchosen runs the portal readings at the castle in Act 1.
When the player chooses Darren, Alice assists Rowan. When the player chooses Alice, Darren assists Rowan.
The story notes use Alice for this role by default. In field events use `OBJ_EVENT_GFX_COUNTERPART`
and insert `BufferCounterpartName 7` before a line with `{STRVAR_1 3, 7, 0}` to show the correct name.

### Garius's mom
Gives optional dialogue hinting at the father's death (Act 1 onward).

### Cynthia's grandma (Celestic Town)
After Gym 2, in Arc 2: the player crosses Mt. Coronet from Eterna to reach Celestic. The stock relic scene
is replaced: she warns that controlling the legendaries for personal goals has never ended well, and tells the
old stories of those who tried. Garius, still hiding that he's
the informant, brushes it off a little too hard, alongside an Eclipse leader. After the reveal, the two of them
agreeing reads as a clue.

### Mega Evolution (side plot)

**Why Megas exist in this Sinnoh: the Fallen Star of Veilstone.** Veilstone was built around meteorites (in the
player's Platinum, just landmarks). Here, that fallen star carried the energy behind Mega Evolution. Key Stones
are cut from the meteorites; Mega Stones formed wherever the star's dust settled. Not tied to Team Eclipse.
Maylene: "It can't be forced. Ever. It only answers a bond."

- **Maylene's family keeps the meteorites** (Sinnoh's version of Kalos's Korrina: Fighting type, Lucario).
  Veilstone's meteorite garden becomes the **Meteor Shrine** (NEEDS DESIGN).
- **Key Stone:** Maylene's trial after Gym 3 (Arc 2, scene 2.17b), against her Mega Lucario. Cyrus: "In my
  world, these were only rocks."
- **Starter stones:** dark in Maylene's family box for a hundred years, lit up the day the starters came out of
  the Distortion World. Darren gets theirs; Alice delivers the other two to Garius and Cyrus.

| Mega Stone | Where | When |
|---|---|---|
| Key Stone | Maylene's trial, Meteor Shrine | Arc 2, after Gym 3 |
| Torterrite, Infernapite, Empoleonite | Maylene's box (each of the three starter owners gets theirs) | Arc 2, after Gym 3 |
| Staraptite | Meteor Shrine garden | Arc 2 |
| Gengarite | Hidden in the Old Chateau, Eterna Forest | Arc 2 (needs the tree-cutting power) |
| Gyaradosite | Crasher Wake, after Gym 4 | Arc 2 |
| Gardevoirite | Hearthome Contest Hall prize | Arc 2 |
| Scizorite | Fuego Ironworks foundry (optional) | Arc 2 or 3 |
| Alakazite | Canalave Library, with the ancient Mega texts | Arc 3 |
| Lucarionite | Riley, on Iron Island | Arc 3 |
| Garchompite | Cynthia, after the Champion battle | Postgame |

- **Who Mega Evolves in battle (from Gym 4 on):** Crasher Wake (Gyarados), Fantina (Gengar), Cyrus (starter,
  battles 4 and 5), Garius (starter, Arc 3 and the final battle), Lucian (Alakazam), Flint (Infernape),
  Champion Cynthia (Garchomp).
- **To build:** move the Key Stone and Mega Stones off their Route 206 test spots; add stones to those
  trainers' data.

### Team Eclipse leaders

**The three are equals:**
an uneasy alliance with no single boss.

| Name | Loss | Legendary | Logic |
|---|---|---|---|
| **Saros** (an eclipse cycle; history repeating) | his daughter, Mira (she'd have turned nine) | Dialga | Rewind time to before she died. |
| **Kahn** | his partner, a Lucario raised from a Riolu; it fell from a sea cliff in a storm, protecting him | Palkia | Reach a parallel world where it still lives. |
| **Indra** (woman) | her brother, Teo | None of her own | Saros's rewind or Kahn's parallel world: either gets Teo back, so she guards the plan. When she hears the player is going after Giratina, she races to stop them. |

- Each leader gets one scene the player sees and Darren doesn't, showing their loss, so the player understands
  them before Darren does.
- Saros and Kahn are burned out by the shards after capturing their legendaries.
- **Indra's ending:** after the player beats her at the Umbral Palace, Giratina, the creature she came to keep
  from the player, shows her brother for a few seconds in a cutscene. He tells her to move on. She cries, accepts
  it, and lets the player catch Giratina.
- Saros is the leader at Cynthia's grandma's warning in Celestic (scene 2.15).
- **Indra's battles:** (1) the Veilstone depot (2.17a), covering the trucks; (2) the Solaceon vault (3.4a), guarding
  what's left of the stockpile after Kahn took his share. She loses, asks Cyrus what stopped him in his world (he
  doesn't answer), and escapes down a fresh tunnel toward the Maniac Tunnel. She is not caught (owner decision,
  2026-11-24); (3) the Umbral Palace (3.11).
  - NEW (approved 2026-11-24): she filed Elias's card on the Solaceon wall herself (the ledger page has "I." in the
    margin; plants "I knew his father", 3.14), and her own card for Teo leaves the place blank.

## Story spine (3 arcs, then the League)

Gym order (changed from stock): **1 Canalave (Cheren)**, **2 Eterna (Gardenia)**, 3 Veilstone (Maylene), 4 Pastoria (Crasher Wake), 5 Hearthome (Fantina), **6 Oreburgh (Roark)**, 7 Snowpoint (Candice), 8 Sunyshore (Volkner).

1. **Arc 1, Public Release Spine (Twinleaf through Eterna City — 2 Gyms, 2 Totems).**
   - **Prologue & Early Road:** Lake Verity drop-in & Distortion World prologue (Cyrus stays stubborn, clinical, and
     reluctant: *"I still believe spirit is a flaw"*) → Sandgem → Route 202 (Alice gives Town Map) → **Jubilife
     City** (Alice greets at southern entrance & auto-opens Town Map Side Quests; Team Eclipse rally with Saros;
     Looker Pokétch crate heist) → **Route 218 (Everspring Sanctuary)**.
   - **Canalave City (Gym 1):** Team Eclipse coastal-chart heist aboard Cynthia's yacht *The Mistral* → **Cyrus at
     Canalave Harbor Pier** staring across at Spiral Tower (*"Same disease. Different lie. This world is not mine to
     fix."*) → Bridge Rival → **Gym 1 Cheren** → **Canalave Library 3F** (Rowan analyzes Violet Shard; his skepticism
     first cracks seeing Cyrus walked out of the Distortion World alive; **Cyrus's unapologetic confession**; Garius
     genuinely storms out; Rowan gives Cyrus the third starter) → **1st Cyrus Battle** outside Library → **Spiral
     Tower Summit Hitmonlee Totem** & Alice inventing the **Resonator**.
   - **North to Eterna City (Gym 2 & Demo Finale):** **Verity Bluffs** (1st leak + Cyrus recognizing Eclipse's
     machine) → **Floaroma Town** (Garius casually chatting with an elderly local by the flowers—zero guilt or
     defensiveness, just his normal impatient rival tone—planting his quiet curiosity for Playthrough 2; optional
     Veteran Alden battle by the flowers once Garius leaves; **Floaroma Meadow** keepers' paired-signal Double Battle
     calibrating Alice's reader before the evening Windworks briefing where both Garius and Cyrus hear the plan) →
     **Valley Windworks** (Eclipse Kahn boss battle) & Route 205 → **Eterna Forest (Vespiquen Totem)** → **Eterna City
     (Gym 2 Gardenia)**.
   - **Public Release Climax — *The Eclipse Haven* (replaces vanilla Team Galactic in Eterna):**
     - Gardenia asks for help checking the "shelter" where grieving trainers' Pokémon never get adopted; undercover
       janitor **Looker** unlocks the service door.
     - **Cyrus refuses to go inside** (*"I built rooms with white floors and locked doors once. Go see what is on the
       fourth floor yourself."*)—keeping him suspicious.
     - **4F Shipping Floor:** **Indra** oversees the crates calmly (*"When we bring them back, every trainer gets
       their partner back too"*). Double battle (**Player + Gardenia vs. Haven Wardens**) while Indra slips away with
       the ledger, leaving Pip the Budew behind; Looker connects crates → rifts.
     - **Outside Haven — Cynthia Meets Cyrus:** Cynthia thanks you for *The Mistral*'s charts & helping Gardenia,
       points toward Mt. Coronet / Celestic Town, and pauses on Cyrus (*"...Have we met? For a second, I thought I
       recognized your eyes"*). Cyrus freezes, deflects coldly, and turns away.
     - **Looker's Hook:** *"The man who travels with you. In the unusual suit. What is his name?"* → *"Cyrus. Hm."*
     - **Post-Scene Cutaway Stinger (Solaceon / Eclipse room, no player present):** Saros, Kahn, and Indra review the
       Eterna raid. Indra notes flatly: *"No warning on this one. Our source wasn't in the room."* **No silhouette,
       voice, or clue pointing to Garius**—keeping Playthrough 1 suspicion on Cyrus while paying off Garius's early
       departure on Playthrough 2. Saros looks at a glowing Violet Shard: *"Soon, Mira."* → **End of Arc 1 Demo
       (save carries into Arc 2).**
2. **Arc 2 (Mt. Coronet → Celestic Town → Gyms 3 to 5).** From Eterna, the player crosses Mt. Coronet (first look
   at the sealed-off heat below, which Cyrus can feel) to **Celestic Town** for Cynthia's grandmother's warning;
   Gym 3 Veilstone (Maylene & Mega Evolution trial); Gym 4 Pastoria (passing the Valor Basin, Looker's Route 213
   proof & Rowan's rejection beat); Gym 5 Hearthome. Leaks escalate, and suspicion falls on Cyrus. Late in the arc
   the player confronts and battles Cyrus; he leaves for the Distortion World alone. Searching for him, Darren
   finds the first shard deposit; Eclipse learns of it while Cyrus is still missing, which clears him.
3. **Arc 3 (Gym 6 to the League).**
   - Opens with the reveal: "Darren, let's not play any more games. It was me all along."
   - **Dialga falls** at the Lake Valor clockwork palace: right after Gym 5, the chase runs from Hearthome onto
     Route 212 and through the entrance in its top-left corner.
   - **The Solaceon raid (scene 3.4a).** Looker traces the vein's shards to the vault under the Solaceon Ruins.
     Darren switches off the three generators that feed its barrier; Indra guards the vault, loses and escapes.
     The stockpile is destroyed, but Kahn already left with enough for Palkia. Looker recovers the registry
     ledger, and the International Police seize the Sanctuary.
   - **Gym 6 (Oreburgh / Roark)**, then the return chase west through Jubilife and Route 218 to Lake Verity:
     **Palkia falls** at the castle.
   - **It looks too late:** Eclipse holds Dialga and Palkia and has everything it needs. Cyrus tells the player
     there's one option left, from his own experience: Giratina, the one thing that ever stopped him. Instead
     of Eclipse hunting Giratina, the player goes after it to stop them.
   - **Gym 7,** while Cyrus reads the seams for the way to Giratina's home. Indra hears of the plan (Looker,
     Snowpoint: "Not up the mountain. Down.").
   - **The race for Giratina** through the molten depths of Mt. Coronet to the **Umbral Palace**, guided by
     Cyrus, while Indra races there to stop the player. Indra's closure. The player **catches Giratina**. The shards burn out
     Saros and Kahn; Garius takes Dialga and Palkia.
   - **Gym 8.**
   - **Indra finds Darren and Cyrus:** Garius is about to use Dialga and Palkia to bring his father back, and
     his father fought Team Eclipse and was against all of this work.
   - **Stop Garius on a redesigned Route 223 (after Gym 8, before Victory Road):** he's the last remaining
     member of Team Eclipse. calming the Kingdra totem on Route 223 gives the power to climb the
     waterfall at the end of the route, and Garius waits at the top, at the entrance to Victory Road,
     mid-ritual. Cyrus tells him the truth about his father; he doesn't believe it and battles anyway.
     Giratina vs. Dialga and Palkia. After losing, he realizes he's betrayed everything his father stood for.
   - **The Elite Four and the Champion.** The main game ends.

## Trainer Auras (signature battle mechanic)

Trainer Auras complete Dazzling Platinum's four-pillar power framework and turn Cyrus's thesis (*"spirit is a flaw"*) into a playable strategy system:

| System | Source | Expression |
|---|---|---|
| **Totem Aura** | Forced violet shard energy | Power *taken*—one Pokémon becomes unnaturally strong |
| **Resonator** | Calmed Pokémon lending strength | Power *given*—overworld field abilities |
| **Trainer Aura** | Shared rhythm between a trainer and their whole team | Team-wide passive perk active for the full battle (no PP, no item slot, immune to Haze/Mold Breaker) |
| **Mega Evolution** | Fallen Star bond (debuts Gym 3 Veilstone) | One Pokémon transcends its form |

### Story Buildup Across Arc 1
1. **Canalave Gym (Cheren — tease):** After earning the Basic Badge, Cheren notes that your team never breaks rhythm when switching—naming the phenomenon a *Trainer Aura*.
2. **Spiral Tower Summit (Alice & Cyrus — contrast):** After calming Hitmonlee, Alice's reader detects a calm waveform coming from your whole party even after the shard goes quiet; Cyrus dismisses it as *"conditioned reflex."*
3. **Floaroma Meadow (Awakening — Player Aura #1):** Right after Bram & Fern's paired-call battle (*"The first one's a call. The second one's an answer."*), your lead cries and your entire belt pulses in sync—awakening **Follow Through** (*+10% direct damage vs. foes below full HP*) and unlocking free outside-battle Aura switching (`X → AURAS`).
4. **Valley Windworks (Kahn — emotional bridge, no opposing Aura yet):** You test **Follow Through** against Kahn; afterward he quietly says *"You switched partners mid-fight and they never missed a beat... I used to know what that felt like."*
5. **Unlock Loop — Route Alpha Mastery + Totem Aura Tiers (HM + Bigger Aura Section!):**
   - **Starter Aura (`Follow Through`):** Awakened in Floaroma Meadow, unlocking `X → AURAS`.
   - **Clearing ALL Alpha Pokémon species on a route** unlocks that route's **Trainer Aura** (tracked per species in `VAR_ALPHA_DEFEATED_MASK_A/B`, with `X → AURAS` showing live `x/3` route Alpha progress!).
   - **Beating a Totem Pokémon** unlocks BOTH its **Resonator field move (HM replacement)** AND the **next Tier/Section of Trainer Auras**:
     - **Tier I (Hitmonlee Totem → unlocks Rock Smash + Aura Section I):**
       - Route 202 Alphas (`Herdier / Fletchinder / Luxio`) → **`Empathy`** (*−10% special dmg taken*)
       - Route 218 Alphas (`Mawile / Clefable / Kirlia`) → **`Breakthrough`** (*+15% dmg vs full-HP foes, ignores Canopy*)
       - Route 205 South Alphas (`Floatzel / Luxio / Skiddo`) → **`First Strike`** (*+15% priority move dmg*)
     - **Tier II (Vespiquen Totem → unlocks Cut + Aura Section II):**
       - Eterna Forest Alphas (`Leavanny / Pinsir / Pancham`) → **`Hive Guard`** (*−10% physical dmg taken*)
       - Floaroma Meadow Alphas (`Roselia / Vespiquen / Swadloon`) → **`Last Bloom`** (*+20% dmg at ≤33% HP or last mon*)
     - **Tier III+ (Arc 2–3 Totems → Skarmory / Lapras / Spiritomb / Aggron / Mamoswine / Kingdra):** Unlocks later HM moves + expanding Aura Sections!
   - **Gardenia (Gym 2)** reveals the first boss Aura—**Canopy** (*−20% direct damage taken while at full HP; returns if healed*)—directly pairing against **Follow Through** and **Breakthrough**, then fights beside you in **Eclipse Haven 3F** with **Canopy** active on her own partner Pokémon!
   - **Garius** debuts **Double Time** (*+10% priority damage*) in Eterna before evolving in Arc 3 into **Twin Ascension** (**2 Mega Evolutions per battle**).

### Signature Boss Trainer Auras (Gym 2 Onward)
- **Gardenia (Gym 2):** **Canopy** — −20% direct damage taken at full HP (returns when healed).
- **Maylene (Gym 3):** **Fighting Spirit** — +20% damage on moves with base power ≤ 60.
- **Crasher Wake (Gym 4):** **Riptide** — +15% damage on non-Water moves in rain.
- **Fantina (Gym 5):** **Final Curtain** — +20% direct damage vs. statused foes.
- **Roark (Gym 6):** **Bedrock** — −20% physical damage taken in sandstorm.
- **Candice (Gym 7):** **Cold Snap** — +20% damage vs. full-HP foes in hail.
- **Volkner (Gym 8):** **Overdrive** — +20% damage while user is ≤50% HP.
- **Kahn (later Arc 2):** **Safe Harbor** — −20% damage taken from non-contact attacks.
- **Indra (Veilstone):** **No Loose Ends** — +20% damage vs. foes at ≤50% HP.
- **Saros:** **Reprise** — Every 3rd turn, team deals +25% damage.
- **Cyrus (Arc 2 → Arc 3):** **Perfect Order** (+10% when status-free) → **Unbroken Spirit** (+20% when ≤50% HP or statused: *"I never ordered it to stand again... It knew I still needed it."*).
- **Garius (Arc 1 → Arc 3):** **Double Time** (+10% priority damage) → **Twin Ascension** (**2 Mega Evolutions per battle**).
- **Champion Cynthia:** **Sovereign Veil** — **All of her Pokémon are immune to Fairy-type moves** (attacks, targeted status like Charm/Sweet Kiss, and Pixilate), telegraphed clearly in the HUD (`IMMUNE · Sovereign Veil`) and scouted beforehand so players can swap Auras to counter it.

## Other design docs

- `trainers.md`: Gym Leader, Elite Four and Champion teams, strategies and Megas.
- `route_pokemon.md`: wild Pokemon changes (more Gen 3, and Gen 5 in two phases).
- `build_backlog.md`: every code task from the story docs.
- `artwork.md`: cutscenes, sprites, maps and other art.

## Open questions (top priority first)

1. None big. The full story is drafted. Next: the owner's edits, then implementation.
