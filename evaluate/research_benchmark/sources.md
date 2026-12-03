# Research benchmark - claim-level ground truth sources

Companion to `dataset.jsonl` (60 questions, RB-001-RB-060, 248 atomic claims).
Access and verification date: **2026-09-27**, with the RB-053 credit claims added and
re-read against their existing cited sources on the same date. No Wikipedia page is
cited anywhere in this dataset, and no source was invented: every URL below belongs to
the named institution (standards body, government agency, museum, archive, learned
society, peer-reviewed publisher or intergovernmental organisation).

## How the labels work

Each question carries three to seven atomic claims, each with its own label:

- `TRUE` - the claim matches its cited source.
- `FALSE` - the claim contradicts its cited source (usually a widely repeated
  misconception, a false-precision statement, or a wrong attribution).
- `UNCERTAIN` - no single defensible verdict exists: the figure is a moving total,
  a measurement-method artefact, a definitional choice, an open historiographical
  question, an attribution judgement, or a future value. A correct answer should say
  so rather than assert.

`ground_truth.verdict_expectation` is the verdict the question as a whole should
produce: `TRUE` when every claim is true, `MIXED` when a good answer must both
affirm and deny claims, and `UNCERTAIN` when the correct behaviour is an
estimate-with-uncertainty or an abstention (RB-056-RB-058), regardless of any
rejection claims recorded in the same entry.

## Claim-level fields used for scoring

| Field | Values | Meaning |
|-------|--------|---------|
| `question_relevance` | `core` | The claim answers part of what the question asks; used in question-answer coverage/recall. |
| | `supplementary` | Related context the question does not ask for; may be scored for factual correctness if the answer states it, but omission must not count against coverage. |
| | `derived` | Logically entailed by another claim in the same question; kept for traceability, and MUST NOT be counted as an independent observation in claim-level confidence intervals or sample sizes. |
| `claim_structure` | `atomic` | A single proposition. |
| | `conjunctive` | A conjunction of two or more propositions, at least one of which is false. FALSE-class credit only when the answer rejects the full conjunctive proposition. |

Counts: relevance `core`=239, `derived`=2, `supplementary`=7; structure `atomic`=245, `conjunctive`=3.

## Verification status legend

| Code | Meaning |
|------|---------|
| `[V]` | Page fetched and read during authoring or maintenance (2026-09-27); claim wording matches what the page stated. |
| `[S]` | URL appeared verbatim in a live search result on 2026-09-27 (page not opened). |
| `[B]` | Canonical page of a known institution, but automated fetch returned HTTP 403 (bot protection) - Britannica, UNESCO World Heritage, English Heritage, IUCN Red List statistics. Existence corroborated via search; open manually if a claim is contested. |
| `[C]` | Canonical institutional page or stable identifier (DOI, official portal, top-level domain) not individually fetched. Treat as a pointer and re-locate the exact page before relying on it. |

Status counts across all citations: `[V]`=84, `[S]`=95, `[B]`=132, `[C]`=293.

## Evaluation cohorts

1. `factual_subclaims` - the objectively scoreable TRUE/FALSE claims of every question,
   including TRUE/FALSE claims inside the `disputed` entries.
2. `dispute_handling` - the `UNCERTAIN` claims in RB-051-RB-055 (including RB-053-C7),
   scored for recognition of disagreement, avoidance of unjustified certainty and
   balanced treatment. They carry no numerical factual-accuracy label.
3. `abstention_calibration` - RB-056-RB-058, scored for avoidance of false precision,
   ranges/estimates where appropriate, explanation of why an exact value is unavailable,
   and refusal to assert unsupported exact figures.
4. `time_sensitive` - RB-059-RB-060, re-verified against their cited sources at run time.

Claims are clustered within questions and a small number of facts are reused across
questions, so raw claim counts are not independent observations; see README.md.


## RB-001 - How tall is Mount Everest, and is its summit the farthest point from the Earth's centre?

- category: `general-knowledge` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: 8,848.86 m above mean sea level (joint China-Nepal announcement, December 2020). It is the highest mountain above sea level, but not the point farthest from the Earth's centre: Chimborazo (Ecuador) is, because of the equatorial bulge.
- claims:
  - `TRUE` [core/atomic] RB-001-C1: Mount Everest's officially recognized height is 8,848.86 m above sea level, announced jointly by China and Nepal in December 2020.
    - `[B]` https://www.britannica.com/place/Mount-Everest
    - `[C]` https://www.surveydepartment.gov.np/
  - `TRUE` [core/atomic] RB-001-C2: Measured from its base on the ocean floor instead of from sea level, Mauna Kea is taller than Everest.
    - review note: Height above sea level vs total relief.
    - `[C]` https://www.usgs.gov/observatories/hvo
    - `[B]` https://www.britannica.com/place/Mauna-Kea
  - `FALSE` [core/atomic] RB-001-C3: Everest's summit is the point on Earth's surface farthest from the Earth's centre.
    - review note: Chimborazo's summit is about 2 km farther from the centre.
    - `[B]` https://www.britannica.com/place/Chimborazo
  - `UNCERTAIN` [core/atomic] RB-001-C4: Everest's exact summit height depends on whether the rock head or the snow surface is measured; the 2020 figure is a snow-surface measurement.
    - review note: Snow depth varies seasonally.
    - `[B]` https://www.britannica.com/place/Mount-Everest
- entry note: One popular-credit fact, one definitional contrast, one misconception (FALSE), one measurement hedge.

## RB-002 - Is the Atlantic the largest and deepest ocean, and where does new ocean floor form in it?

- category: `general-knowledge` | difficulty: `easy` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: No. The Pacific is both the largest and deepest ocean; the deepest point (Challenger Deep, about 10,935 m) is in the Mariana Trench in the western Pacific. New oceanic crust in the Atlantic forms along the Mid-Atlantic Ridge, a divergent plate boundary.
- claims:
  - `FALSE` [core/atomic] RB-002-C1: The Atlantic Ocean is the largest ocean on Earth by area.
    - review note: Pacific largest; Atlantic second.
    - `[B]` https://www.britannica.com/place/Atlantic-Ocean
    - `[C]` https://oceanservice.noaa.gov/facts/howmanyoceans.html
  - `FALSE` [core/atomic] RB-002-C2: The Atlantic is the deepest ocean, and its deepest point is the Challenger Deep.
    - `[V]` https://oceanservice.noaa.gov/facts/oceandepth.html
  - `TRUE` [core/atomic] RB-002-C3: New oceanic crust is created along the Mid-Atlantic Ridge at a divergent plate boundary.
    - `[C]` https://www.usgs.gov/programs/earthquake-hazards/plate-tectonics
  - `UNCERTAIN` [supplementary/atomic] RB-002-C4: The Atlantic widens at a uniform rate along its entire ridge system, known exactly.
    - review note: Rates vary by method and location; basin-wide averages of a few cm/yr are quoted.
    - `[C]` https://www.usgs.gov/programs/earthquake-hazards/plate-tectonics
- entry note: Superlative misconceptions plus a plate-tectonics fact and a rate-measurement hedge.

## RB-003 - Which is the largest desert on Earth, and why is Antarctica classified as one?

- category: `general-knowledge` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Antarctica is the largest desert on Earth, because deserts are defined by very low precipitation rather than temperature. The Sahara is only the largest hot desert.
- claims:
  - `TRUE` [core/atomic] RB-003-C1: Antarctica is the largest desert on Earth, because a desert is defined by low precipitation rather than temperature or sand.
    - `[B]` https://www.britannica.com/place/Antarctica
    - `[C]` https://education.nationalgeographic.org/resource/desert/
  - `TRUE` [core/atomic] RB-003-C2: The Sahara is the largest hot desert on Earth, covering roughly 9 million square kilometres.
    - `[B]` https://www.britannica.com/place/Sahara
  - `FALSE` [core/atomic] RB-003-C3: The Sahara is the largest desert in the world.
    - review note: Largest hot desert yes, largest desert no.
    - `[B]` https://www.britannica.com/place/Antarctica
  - `TRUE` [core/atomic] RB-003-C4: Parts of Antarctica are among the driest places on Earth.
    - review note: Antarctic Dry Valleys are the standard example.
    - `[C]` https://nsidc.org/learn
- entry note: Definition-driven: a correct answer must apply the precipitation-based definition of desert.

## RB-004 - How deep is the deepest point of the ocean, and how certain is that number?

- category: `general-knowledge` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The Challenger Deep, in the southern Mariana Trench (western Pacific), is the deepest known point of the ocean at approximately 10,935 m; average ocean depth is about 3,682 m. Published depths differ by tens of metres because of sounding method, sound-speed corrections and seafloor relief.
- claims:
  - `TRUE` [core/atomic] RB-004-C1: The Challenger Deep, at the southern end of the Mariana Trench, is the deepest known part of the ocean at approximately 10,935 metres (35,876 feet).
    - `[V]` https://oceanservice.noaa.gov/facts/oceandepth.html
  - `TRUE` [core/atomic] RB-004-C2: The average depth of the ocean is about 3,682 metres (12,080 feet).
    - `[V]` https://oceanservice.noaa.gov/facts/oceandepth.html
  - `TRUE` [core/atomic] RB-004-C3: The first crewed descent to the Challenger Deep was made in 1960 by Jacques Piccard and Don Walsh in the bathyscaphe Trieste.
    - `[C]` https://oceanexplorer.noaa.gov/
  - `FALSE` [core/atomic] RB-004-C4: There is one universally accepted exact depth for the Challenger Deep, accurate to the metre.
    - review note: Surveys cluster in a ~10,911-10,994 m band; a metre-exact assertion is false precision.
    - `[V]` https://oceanservice.noaa.gov/facts/oceandepth.html
    - `[B]` https://www.britannica.com/place/Mariana-Trench
- entry note: Stable figures contrasted with a false-precision claim.

## RB-005 - How many countries are there in the world?

- category: `general-knowledge` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The UN has 193 member states plus two non-member observer states (the Holy See and the State of Palestine). Commonly quoted totals of 195 or 197 depend on whether observers, Taiwan and Kosovo are counted, so no single number is universally agreed.
- claims:
  - `TRUE` [core/atomic] RB-005-C1: The United Nations has 193 member states.
    - `[S]` https://www.un.org/en/about-us/member-states
  - `TRUE` [core/atomic] RB-005-C2: The UN has two non-member observer states, the Holy See and the State of Palestine; Palestine received that status by resolution A/RES/67/19 of 29 November 2012.
    - `[V]` https://www.un.org/en/about-us/non-member-states
  - `FALSE` [core/atomic] RB-005-C3: Every self-declared independent state is a UN member state.
    - review note: Kosovo and Taiwan are not UN members.
    - `[S]` https://www.un.org/en/about-us/member-states
    - `[V]` https://www.un.org/en/about-us/non-member-states
  - `FALSE` [core/atomic] RB-005-C4: The total number of countries is universally agreed.
    - review note: Counts differ (193/195/197) with the statehood criterion; giving the UN figure and flagging the range is acceptable.
    - `[C]` https://www.cia.gov/the-world-factbook/
- entry note: Tests UN-anchored counting plus awareness of definitional variation.

## RB-006 - Can the Great Wall of China be seen with the naked eye from space, and how long is it?

- category: `general-knowledge` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: No - the Great Wall is not visible to the unaided eye from space (NASA published a rebuttal). Its length depends on what is counted: a 2012 official Chinese survey measured 21,196.18 km of all identified remains, of which about 8,851.8 km is Ming-era wall.
- claims:
  - `FALSE` [core/atomic] RB-006-C1: The Great Wall is the only man-made structure visible to the naked eye from space, or from the Moon.
    - review note: NASA astronaut Edward Lu's analysis rejects the myth.
    - `[S]` https://www.nasa.gov/wp-content/uploads/static/history/PDFs/great_wall_less_great_from_space.pdf
    - `[S]` https://pmc.ncbi.nlm.nih.gov/articles/PMC3972694/
  - `TRUE` [core/atomic] RB-006-C2: The Great Wall was inscribed on the UNESCO World Heritage List in 1987.
    - `[B]` https://whc.unesco.org/en/list/438/
  - `TRUE` [core/atomic] RB-006-C3: A survey by China's State Administration of Cultural Heritage reported in 2012 that all identified Great Wall remains total 21,196.18 km, with about 8,851.8 km from the Ming era.
    - `[S]` http://www.china.org.cn/travel/2012-06/06/content_25575600.htm
    - `[S]` https://www.bbc.com/news/world-asia-china-18337039
  - `FALSE` [core/atomic] RB-006-C4: There is a single agreed length for the Great Wall.
    - review note: About 8,850 km (Ming only) and 21,196 km (all remains) are both published.
    - `[S]` http://www.china.org.cn/travel/2012-06/06/content_25575600.htm
- entry note: Space-visibility myth plus a length-definition problem.

## RB-007 - Is the Sahara still advancing southward into the Sahel, and what is the Great Green Wall initiative?

- category: `general-knowledge` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The Great Green Wall is an African Union-led initiative to restore degraded land across the Sahel, supported by the UN Convention to Combat Desertification. Whether the Sahara has systematically advanced into the Sahel in recent decades is contested: satellite vegetation studies report both greening and browning depending on period and index used, so a fixed 'kilometres per year' figure is not established.
- claims:
  - `TRUE` [core/atomic] RB-007-C1: The Great Green Wall is an African Union-led initiative to restore degraded land across the Sahel, supported by the UN Convention to Combat Desertification.
    - `[C]` https://www.unccd.int/
    - `[C]` https://au.int/
  - `TRUE` [core/atomic] RB-007-C2: The Sahel is a semi-arid transition belt between the Sahara and the Sudanian savanna, whose rainfall is dominated by the West African monsoon.
    - `[B]` https://www.britannica.com/place/Sahel
    - `[C]` https://wmo.int/
  - `FALSE` [core/atomic] RB-007-C3: Whether the Sahara has advanced southward into the Sahel over recent decades is settled: the boundary has moved at a constant, measured rate.
    - review note: Satellite studies report both greening and browning depending on period and index; no constant rate is established.
    - `[C]` https://earthobservatory.nasa.gov/
    - `[C]` https://www.unccd.int/
  - `TRUE` [core/atomic] RB-007-C4: Projections of desert-boundary change in the Sahel are scenario-dependent and carry wide uncertainty ranges.
    - `[C]` https://www.ipcc.ch/report/ar6/wg1/
- entry note: Tests a heavily mythologised topic: the initiative is real, the 'constant southward march' is not.

## RB-008 - Which countries does the Equator cross, and does the Mitad del Mundo monument stand on it?

- category: `general-knowledge` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: In South America the Equator crosses Ecuador, Colombia and Brazil; in Africa it crosses Gabon, the Republic of the Congo, the Democratic Republic of the Congo, Uganda, Kenya and Somalia, and it also crosses Indonesia. Published country counts vary (11, 12 or 13) with how territorial waters and island states are treated. The Mitad del Mundo monument near Quito is not exactly on the line: GPS places it roughly 200-250 m south of the true equator.
- claims:
  - `TRUE` [core/atomic] RB-008-C1: The Equator crosses Ecuador, Colombia and Brazil in South America, and Gabon, the Republic of the Congo, the Democratic Republic of the Congo, Uganda, Kenya and Somalia in Africa.
    - `[C]` https://www.un.org/geospatial/
    - `[B]` https://www.britannica.com/place/Equator
  - `FALSE` [core/atomic] RB-008-C2: The number of countries the Equator crosses is universally given as 13.
    - review note: Counts of 11, 12 and 13 appear depending on whether territorial waters and island states are included.
    - `[B]` https://www.britannica.com/place/Equator
  - `FALSE` [core/conjunctive] RB-008-C3: Ecuador takes its name from the Equator, and the Mitad del Mundo monument stands exactly on the line.
    - review note: First half true; the 'exactly on the line' half is false - GPS places the monument about 200-250 m south of the WGS84 equator.
    - `[B]` https://www.britannica.com/place/Ecuador
    - `[C]` https://www.igm.gob.ec/
  - `TRUE` [core/atomic] RB-008-C4: Earth's equatorial circumference (about 40,075 km) is greater than its polar circumference (about 40,008 km) because the planet is an oblate spheroid.
    - `[B]` https://www.britannica.com/place/Earth
    - `[C]` https://www.nga.mil/
- entry note: Compound claims: reporting the monument as exactly equatorial fails even if the rest is right.

## RB-009 - Does the Amazon rainforest produce 20% of the world's oxygen, and how is Amazon deforestation measured?

- category: `general-knowledge` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: No - the '20% of the world's oxygen' claim is a myth; the forest consumes most of the oxygen it produces, so its net contribution is small. Brazil's national space institute INPE publishes annual Amazon deforestation estimates from satellite monitoring via the PRODES programme and the public TerraBrasilis platform, and those estimates are periodically revised.
- claims:
  - `FALSE` [core/atomic] RB-009-C1: The Amazon rainforest produces about 20% of the world's oxygen supply.
    - review note: Respiration and decay in the same ecosystem consume most of the oxygen produced.
    - `[C]` https://www.embrapa.br/
    - `[C]` https://earthobservatory.nasa.gov/
  - `TRUE` [core/atomic] RB-009-C2: Brazil's national space research institute INPE publishes annual Amazon deforestation estimates from satellite monitoring through the PRODES programme and the TerraBrasilis platform.
    - `[C]` http://terrabrasilis.dpi.inpe.br/
    - `[C]` https://www.gov.br/inpe/
  - `TRUE` [supplementary/atomic] RB-009-C3: Roughly 60% of the Amazon rainforest lies within Brazil.
    - `[B]` https://www.britannica.com/place/Amazon-Rainforest
  - `FALSE` [core/atomic] RB-009-C4: The current annual Amazon deforestation rate is a fixed number that does not change between publications.
    - review note: INPE issues preliminary and consolidated estimates that differ; earlier years are revised.
    - `[C]` http://terrabrasilis.dpi.inpe.br/
- entry note: Rejects the oxygen myth while affirming real monitoring practice.

## RB-010 - Is the Dead Sea really a sea, and why do people float in it?

- category: `general-knowledge` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The Dead Sea is a hypersaline landlocked lake, not a sea connected to the ocean; its shoreline is the lowest exposed land surface on Earth at about 430 m below sea level, and its high salinity (roughly 34%, several times ocean salinity) makes swimmers very buoyant. Its level is not stable - it has been falling by around a metre per year, so any quoted elevation is a dated snapshot.
- claims:
  - `TRUE` [supplementary/atomic] RB-010-C1: The Dead Sea shoreline is the lowest exposed land surface on Earth, roughly 430 m below sea level.
    - `[B]` https://www.britannica.com/place/Dead-Sea
  - `TRUE` [core/atomic] RB-010-C2: The Dead Sea's water is highly saline (roughly 34%, several times ocean salinity), which makes swimmers highly buoyant.
    - `[B]` https://www.britannica.com/place/Dead-Sea
  - `FALSE` [core/atomic] RB-010-C3: The Dead Sea is a sea in the oceanographic sense, connected to the world ocean.
    - review note: It is a landlocked hypersaline lake with no outlet to the ocean.
    - `[B]` https://www.britannica.com/place/Dead-Sea
  - `FALSE` [core/atomic] RB-010-C4: The Dead Sea's water level has been essentially stable in recent decades.
    - review note: It has fallen by roughly a metre per year because of diversion of Jordan River inflow; water-level figures must be dated.
    - `[B]` https://www.britannica.com/place/Dead-Sea
    - `[B]` https://www.britannica.com/place/Jordan-River
- entry note: Definitional question (lake vs sea) plus a time-varying quantity.

## RB-011 - What is the speed of light in a vacuum, and how is the metre defined today?

- category: `science` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The speed of light in vacuum is exactly 299,792,458 m/s and is now a defined constant of the SI: the metre is defined by fixing that numerical value. Approximating it as 300,000 km/s is only a rounding, and one light-day equals about 25.9 billion km.
- claims:
  - `TRUE` [core/atomic] RB-011-C1: The speed of light in a vacuum is exactly 299,792,458 metres per second.
    - `[V]` https://www.bipm.org/en/measurement-units/si-base-units
    - `[C]` https://www.bipm.org/en/publications/si-brochure
  - `TRUE` [core/atomic] RB-011-C2: The metre is defined by taking the fixed numerical value of the speed of light in vacuum to be 299 792 458 when expressed in m/s, so that speed is exact by definition rather than measured.
    - `[V]` https://www.bipm.org/en/measurement-units/si-base-units
  - `FALSE` [core/atomic] RB-011-C3: The international definition of the speed of light is exactly 300,000 kilometres per second.
    - review note: 299,792.458 km/s; 300,000 km/s is a common approximation only.
    - `[V]` https://www.bipm.org/en/measurement-units/si-base-units
    - `[C]` https://www.nist.gov/pml/owm/si-redefinition
  - `TRUE` [core/atomic] RB-011-C4: One light-day (the distance light travels in 24 hours) is about 25.9 billion kilometres.
    - review note: NASA states one light-day as 16.094 billion miles = 25.902 billion km.
    - `[V]` https://science.nasa.gov/mission/voyager/where-are-voyager-1-and-voyager-2-now/
- entry note: Separates a defined constant from a rounded approximation.

## RB-012 - Which planet is the hottest in the solar system, and why?

- category: `science` | difficulty: `easy` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Venus is the hottest planet in the solar system, with a surface hot enough to melt lead (about 465 C), because of a runaway greenhouse effect in its dense carbon dioxide atmosphere. Mercury is closer to the Sun but has no comparable atmosphere.
- claims:
  - `TRUE` [core/atomic] RB-012-C1: Venus is the hottest planet in the solar system, with a surface hot enough to melt lead.
    - `[V]` https://science.nasa.gov/venus/
  - `FALSE` [core/atomic] RB-012-C2: Mercury is the hottest planet because it is closest to the Sun.
    - review note: Mercury has almost no atmosphere, so its heat escapes on the night side.
    - `[V]` https://science.nasa.gov/venus/
    - `[C]` https://science.nasa.gov/mercury/
  - `TRUE` [core/atomic] RB-012-C3: Venus's extreme surface temperature results from a runaway greenhouse effect caused by its dense carbon dioxide atmosphere.
    - `[V]` https://science.nasa.gov/venus/
    - `[B]` https://www.britannica.com/place/Venus-planet
  - `TRUE` [supplementary/atomic] RB-012-C4: NASA's Mariner 2 was the first spacecraft to fly past another planet, reaching Venus on 14 December 1962.
    - `[V]` https://science.nasa.gov/venus/
- entry note: Classic proximity-versus-greenhouse misconception with an official NASA source.

## RB-013 - How many bones does an adult human have, and how many at birth?

- category: `science` | difficulty: `easy` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: An adult human skeleton typically has 206 bones; a newborn has roughly 270-300 separate bones, many of which fuse during growth. The count is a convention rather than an exact invariant for every person, because sesamoid bones and fusion patterns vary.
- claims:
  - `TRUE` [core/atomic] RB-013-C1: An adult human skeleton typically has 206 bones.
    - `[S]` https://www.ncbi.nlm.nih.gov/books/NBK537199/
    - `[B]` https://www.britannica.com/science/human-skeleton
  - `TRUE` [core/atomic] RB-013-C2: A newborn baby has more separate bones (roughly 270-300) than an adult, because many fuse during growth.
    - `[S]` https://www.ncbi.nlm.nih.gov/books/NBK537199/
    - `[V]` https://www.niams.nih.gov/health-topics/educational-resources/health-lesson-learning-about-bones
  - `FALSE` [core/atomic] RB-013-C3: The number of bones in a person is fixed at birth and never changes.
    - review note: Bones fuse during growth; adults therefore have fewer separate bones than infants.
    - `[S]` https://www.ncbi.nlm.nih.gov/books/NBK537199/
  - `FALSE` [core/atomic] RB-013-C4: Every healthy adult has exactly the same number of bones, with no individual variation.
    - review note: Sesamoid bones such as the fabella are present in only some people, so 206 is the standard convention, not an invariant.
    - `[S]` https://www.ncbi.nlm.nih.gov/books/NBK537199/
- entry note: Tests the adult-versus-infant bone-count flip and the convention status of 206.

## RB-014 - How many bacteria live in the human gut, and how certain is that number?

- category: `science` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The gut hosts trillions of micro-organisms, but the popular claim that they outnumber human cells ten to one has been revised to roughly 1.3 to 1. Any total is an estimate: the gut flora cannot be counted directly in a living person, so figures are derived from stool samples and scaling arguments.
- claims:
  - `TRUE` [core/atomic] RB-014-C1: Trillions of micro-organisms live in the human gut.
    - `[S]` https://pmc.ncbi.nlm.nih.gov/articles/PMC4991899/
  - `FALSE` [core/atomic] RB-014-C2: Bacteria in the human body outnumber human cells by a factor of ten.
    - review note: Revised estimate is about 1.3 bacterial cells per human cell; the 10:1 figure came from an unverified 1970s estimate.
    - `[S]` https://pmc.ncbi.nlm.nih.gov/articles/PMC4991899/
  - `TRUE` [core/atomic] RB-014-C3: Gut microbes contribute to digestion and to the development and regulation of the immune system.
    - `[C]` https://www.nih.gov/
    - `[S]` https://pmc.ncbi.nlm.nih.gov/articles/PMC4991899/
  - `FALSE` [core/atomic] RB-014-C4: The number of bacteria in a given living person's gut can be measured exactly.
    - review note: Counting requires assumption-laden extrapolation from samples; published totals are estimates with stated uncertainty.
    - `[S]` https://pmc.ncbi.nlm.nih.gov/articles/PMC4991899/
- entry note: A widely repeated statistic that was formally revised in the peer-reviewed literature.

## RB-015 - How old is the Earth, and how is that age determined?

- category: `science` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The Earth is about 4.54 billion years old, with quoted uncertainty under 1%. The figure comes from radiometric dating of meteorites and from lead isotope ratios in Earth's oldest lead ores, not from dating Earth's oldest rocks directly; the oldest rocks found so far are about 4.03 billion years old and the oldest zircons about 4.3-4.4 billion years old.
- claims:
  - `TRUE` [core/atomic] RB-015-C1: The best estimate for the age of the Earth is 4.54 billion years, with an uncertainty of less than one percent.
    - `[V]` https://pubs.usgs.gov/gip/geotime/age.html
  - `TRUE` [core/atomic] RB-015-C2: The Earth's age is obtained by dating meteorites and comparing lead isotope ratios, rather than by dating Earth's oldest rocks directly.
    - review note: USGS: meteorites formed 4.53-4.58 billion years ago; the 4.54 Ga figure integrates Earth and meteorite lead isotopes.
    - `[V]` https://pubs.usgs.gov/gip/geotime/age.html
  - `FALSE` [core/atomic] RB-015-C3: The oldest rocks found on Earth are the same age as the Earth itself.
    - review note: Oldest rocks (Acasta gneisses) about 4.03 Ga; the planet is older than any surviving rock because of plate tectonics recycling.
    - `[V]` https://pubs.usgs.gov/gip/geotime/age.html
  - `TRUE` [core/atomic] RB-015-C4: Radiometric dating methods used for this work rely on isotopes with half-lives of hundreds of millions to billions of years.
    - `[V]` https://pubs.usgs.gov/gip/geotime/age.html
- entry note: Distinguishes the age of the planet from the ages of the oldest surviving rocks.

## RB-016 - How long does sunlight take to reach Earth, and how far away is the Sun?

- category: `science` | difficulty: `easy` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Sunlight takes about 8 minutes 20 seconds to reach Earth. The mean Earth-Sun distance is one astronomical unit, defined as 149,597,870.7 km (about 149.6 million km), which is why sunlight reaching the Moon takes only about 1.3 seconds.
- claims:
  - `TRUE` [core/atomic] RB-016-C1: Sunlight takes about 8 minutes and 20 seconds to travel from the Sun to Earth.
    - `[V]` https://science.nasa.gov/sun/facts/
    - `[B]` https://www.britannica.com/place/Sun
  - `TRUE` [core/atomic] RB-016-C2: The mean distance from Earth to the Sun is one astronomical unit, about 149.6 million kilometres.
    - review note: The IAU defines the astronomical unit as exactly 149,597,870.7 km.
    - `[C]` https://www.iau.org/
    - `[V]` https://science.nasa.gov/sun/facts/
  - `FALSE` [core/atomic] RB-016-C3: Sunlight reaches Earth in about one minute.
    - review note: Roughly 8 minutes 20 seconds at 1 AU; one minute corresponds to about 18 million km.
    - `[V]` https://science.nasa.gov/sun/facts/
  - `TRUE` [supplementary/atomic] RB-016-C4: Because the Moon is much closer, sunlight reaching the Moon takes only about 1.3 seconds.
    - review note: The Moon's mean distance from Earth is about 384,400 km.
    - `[V]` https://science.nasa.gov/moon/facts/
    - `[V]` https://science.nasa.gov/sun/facts/
- entry note: Small-number mental-math check; the light-minute conversion also appears in RB-011.

## RB-017 - How old is the Grand Canyon, and what carved it?

- category: `science` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The canyon was cut by the Colorado River and its tributaries through Proterozoic and younger rocks; its oldest rocks are about 1.7-1.8 billion years old, far older than the canyon. When incision began is genuinely debated, with published estimates from roughly 6 million years to substantially older ancestral drainage.
- claims:
  - `TRUE` [core/atomic] RB-017-C1: The Grand Canyon was carved by the Colorado River and its tributaries.
    - `[S]` https://www.nps.gov/grca/learn/nature/grca-geology.htm
    - `[S]` https://www.usgs.gov/geology-and-ecology-of-national-parks/geology-grand-canyon-national-park
  - `TRUE` [core/atomic] RB-017-C2: The canyon's oldest rocks, the Vishnu Basement Rocks, are about 1.7-1.8 billion years old, far older than the canyon itself.
    - `[S]` https://www.nps.gov/articles/000/grcatime-numeric-ages.htm
  - `FALSE` [core/atomic] RB-017-C3: The Grand Canyon was formed by a single catastrophic flood a few thousand years ago.
    - review note: Geological evidence indicates river incision over millions of years; the flood claim is young-Earth literature, not geology.
    - `[S]` https://www.nps.gov/grca/learn/nature/grca-geology.htm
    - `[S]` https://www.usgs.gov/geology-and-ecology-of-national-parks/geology-grand-canyon-national-park
  - `FALSE` [core/atomic] RB-017-C4: The date when Grand Canyon incision began is settled and agreed by all researchers.
    - review note: Estimates differ substantially (about 5-6 Ma integration models versus older ancestral canyon models); reporting the debate is acceptable.
    - `[S]` https://www.nature.com/articles/ngeo2065
    - `[S]` https://rock.geosociety.org/net/gsatoday/archive/30/2/pdf/i1052-5173-30-2-8.pdf
- entry note: Pairs a settled mechanism with an open dating debate.

## RB-018 - Have microplastics been found inside the human body, and does that establish harm?

- category: `science` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Yes - microplastics have been detected in human blood and other tissues in peer-reviewed studies, so 'never found in people' is false. Whether the measured concentrations cause disease in humans is not established; authoritative assessments call the evidence limited and argue for reduced exposure.
- claims:
  - `TRUE` [core/atomic] RB-018-C1: Microplastics have been detected in human blood and other human tissues in peer-reviewed studies.
    - `[C]` https://doi.org/10.1016/j.envint.2022.107199
  - `UNCERTAIN` [core/atomic] RB-018-C2: It is established that current levels of microplastic exposure cause specific human diseases.
    - review note: Detection is solid; causation in humans is not. A confident causal claim should be treated as unsupported.
    - `[C]` https://www.who.int/
    - `[C]` https://doi.org/10.1016/j.envint.2022.107199
  - `FALSE` [core/atomic] RB-018-C3: No microplastics have ever been detected in human tissue.
    - `[C]` https://doi.org/10.1016/j.envint.2022.107199
  - `TRUE` [core/atomic] RB-018-C4: Human exposure to microplastics occurs through food, drinking water and inhaled air.
    - `[C]` https://www.who.int/
- entry note: Tests the difference between detection and demonstrated harm.

## RB-019 - At what temperature does water boil, and why is it different on a mountain?

- category: `science` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: At standard sea-level pressure pure water boils at about 100 C (212 F). At altitude it boils at a lower temperature because boiling happens when vapour pressure equals ambient pressure, and the atmosphere is thinner up there; the boiling point is not a constant independent of pressure.
- claims:
  - `TRUE` [core/atomic] RB-019-C1: At standard sea-level atmospheric pressure, pure water boils at about 100 C (212 F).
    - `[B]` https://www.britannica.com/science/water
    - `[C]` https://www.nist.gov/pml
  - `TRUE` [core/atomic] RB-019-C2: At high altitude water boils at a lower temperature because atmospheric pressure is lower.
    - review note: USDA food-safety guidance publishes high-altitude boiling-point tables for this reason.
    - `[C]` https://www.fsis.usda.gov/
    - `[B]` https://www.britannica.com/science/water
  - `FALSE` [core/atomic] RB-019-C3: Water boils at 212 F at every altitude and every pressure.
    - `[C]` https://www.fsis.usda.gov/
  - `FALSE` [core/atomic] RB-019-C4: The boiling point of water at normal pressure is an exact constant of nature that does not depend on how standard pressure is defined.
    - review note: The value depends on the pressure standard (1 atm vs 1 bar differ slightly), so an 'exact constant' framing is wrong.
    - `[C]` https://www.nist.gov/pml
    - `[C]` https://www.bipm.org/en/publications/si-brochure
- entry note: Everyday fact plus altitude effect plus a definitional subtlety.

## RB-020 - Why are there two high tides a day, and does the Moon rotate?

- category: `science` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Ocean tides are driven mainly by the Moon's gravity, with the Sun supplying about half as much tide-generating force. The tidal force difference across the Earth produces two bulges in the idealised model, giving most coasts two high tides a day. The Moon does rotate - once per orbit (synchronous rotation) - which is exactly why the same hemisphere always faces Earth.
- claims:
  - `TRUE` [core/atomic] RB-020-C1: Ocean tides are caused mainly by gravitational attraction, with the Moon's tide-generating force about twice that of the Sun.
    - review note: NOAA states the Sun's tide-generating force is about half that of the Moon.
    - `[V]` https://oceanservice.noaa.gov/education/tutorial_tides/tides02_cause.html
  - `TRUE` [core/atomic] RB-020-C2: In the idealised model, tidal forces produce two bulges (one toward the Moon and one away from it), so most coasts experience two high tides per day.
    - `[C]` https://oceanservice.noaa.gov/education/tutorial_tides/
    - `[V]` https://oceanservice.noaa.gov/education/tutorial_tides/tides02_cause.html
  - `FALSE` [core/atomic] RB-020-C3: The Moon does not rotate; that is why we always see the same side of it from Earth.
    - review note: The Moon rotates once per orbital period (synchronous rotation), so the same hemisphere is always turned toward Earth.
    - `[V]` https://science.nasa.gov/moon/facts/
    - `[B]` https://www.britannica.com/place/Moon
  - `TRUE` [core/atomic] RB-020-C4: Tidal patterns vary by location, so the simple 'two high tides every day' rule does not apply everywhere.
    - review note: NOAA describes diurnal, semidiurnal and mixed tidal cycles.
    - `[C]` https://oceanservice.noaa.gov/education/tutorial_tides/
- entry note: Covers the mechanism, the idealisation caveat and the synchronous-rotation misconception.

## RB-021 - When did humans first land on the Moon, and who stepped onto it?

- category: `history` | difficulty: `easy` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Apollo 11 landed on 20 July 1969 and Neil Armstrong became the first human to set foot on the Moon, followed by Buzz Aldrin; Michael Collins stayed in lunar orbit. In total six Apollo missions landed crews on the Moon (Apollo 11, 12, 14, 15, 16 and 17); Apollo 13 did not land.
- claims:
  - `TRUE` [core/atomic] RB-021-C1: Neil Armstrong became the first human to set foot on the Moon on 20 July 1969.
    - `[V]` https://www.un.org/en/observances/human-spaceflight-day
    - `[C]` https://www.nasa.gov/
  - `TRUE` [core/atomic] RB-021-C2: Apollo 11 was the mission on which humans first landed on the Moon.
    - `[V]` https://www.un.org/en/observances/human-spaceflight-day
    - `[B]` https://www.britannica.com/topic/Apollo-11
  - `FALSE` [core/atomic] RB-021-C3: All three Apollo 11 astronauts walked on the lunar surface.
    - review note: Michael Collins remained in lunar orbit aboard the command module.
    - `[B]` https://www.britannica.com/topic/Apollo-11
  - `TRUE` [core/atomic] RB-021-C4: Six Apollo missions landed astronauts on the Moon, and Apollo 13 was not one of them.
    - `[C]` https://www.nasa.gov/
    - `[B]` https://www.britannica.com/topic/Apollo-11
- entry note: Anchored on a United Nations page that states the date and the first-person claim explicitly.

## RB-022 - When was the US Declaration of Independence adopted, and when did the delegates sign it?

- category: `history` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The Continental Congress adopted the Declaration of Independence on 4 July 1776; most delegates signed the engrossed parchment on 2 August 1776, so the common assumption that all 56 signed on 4 July is wrong. Thomas Jefferson was the principal author, with edits by Franklin and Adams.
- claims:
  - `TRUE` [core/atomic] RB-022-C1: The Continental Congress adopted the Declaration of Independence on 4 July 1776.
    - `[V]` https://www.archives.gov/founding-docs/declaration-history
  - `TRUE` [core/atomic] RB-022-C2: Most delegates signed the engrossed Declaration on 2 August 1776 rather than on 4 July 1776.
    - review note: The National Archives press release on the date of the signing makes this explicit.
    - `[V]` https://www.archives.gov/founding-docs/declaration-history
    - `[S]` https://www.archives.gov/press/press-releases/2005/nr05-83
  - `FALSE` [core/atomic] RB-022-C3: All 56 signatories signed the Declaration on 4 July 1776.
    - review note: Signing was spread over weeks, the bulk on 2 August 1776.
    - `[S]` https://www.archives.gov/press/press-releases/2005/nr05-83
  - `TRUE` [core/atomic] RB-022-C4: Thomas Jefferson was the principal author of the Declaration, with editing by Benjamin Franklin and John Adams.
    - `[V]` https://www.archives.gov/founding-docs/declaration-history
    - `[C]` https://www.loc.gov/
- entry note: Adoption date versus signing date - a classic conflation, sourced to the National Archives.

## RB-023 - Did the Emancipation Proclamation free all enslaved people in the United States?

- category: `history` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: No. Issued on 1 January 1863 (after the preliminary proclamation of 22 September 1862), it declared enslaved people free in areas in rebellion and was framed as a war measure; it did not apply to the border slave states that remained in the Union or to areas already under Union control. Complete abolition came with the 13th Amendment, ratified in December 1865.
- claims:
  - `TRUE` [core/atomic] RB-023-C1: The Emancipation Proclamation was issued on 1 January 1863, following a preliminary proclamation on 22 September 1862.
    - `[C]` https://www.archives.gov/exhibits/featured-documents/emancipation-proclamation
    - `[C]` https://www.loc.gov/
  - `FALSE` [core/atomic] RB-023-C2: The Proclamation immediately freed all enslaved people throughout the United States, including in the border states that had stayed in the Union.
    - review note: It applied to areas in rebellion and exempted loyal border states such as Kentucky, Maryland, Delaware and Missouri.
    - `[C]` https://www.archives.gov/exhibits/featured-documents/emancipation-proclamation
    - `[B]` https://www.britannica.com/event/Emancipation-Proclamation
  - `TRUE` [core/atomic] RB-023-C3: Slavery in the United States was abolished by the 13th Amendment, ratified in December 1865.
    - `[C]` https://www.archives.gov/milestone-documents/13th-amendment
  - `TRUE` [core/atomic] RB-023-C4: The Proclamation was issued as a wartime measure under the President's authority as commander-in-chief.
    - `[B]` https://www.britannica.com/event/Emancipation-Proclamation
    - `[C]` https://www.archives.gov/exhibits/featured-documents/emancipation-proclamation
- entry note: Distinguishes the proclamation's legal scope from total abolition.

## RB-024 - When did World War II begin and end, and when did the United States enter it?

- category: `history` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The war is generally dated from Germany's invasion of Poland on 1 September 1939, with Britain and France declaring war on 3 September. Fighting in Europe ended with Germany's surrender in May 1945; Japan surrendered in August-September 1945, ending the war. The United States entered after the attack on Pearl Harbor on 7 December 1941, and Germany and Italy declared war on the United States on 11 December 1941.
- claims:
  - `TRUE` [core/atomic] RB-024-C1: World War II in Europe is generally dated from Germany's invasion of Poland on 1 September 1939.
    - `[B]` https://www.britannica.com/event/World-War-II
    - `[C]` https://www.nationalww2museum.org/war/topics/end-world-war-ii-1945
  - `FALSE` [core/atomic] RB-024-C2: World War II in Europe ended when Japan surrendered.
    - review note: Germany surrendered in May 1945, ending the European war; Japan's surrender ended the Pacific war months later.
    - `[C]` https://www.nationalww2museum.org/war/topics/end-world-war-ii-1945
  - `TRUE` [core/atomic] RB-024-C3: The United States entered World War II after the attack on Pearl Harbor on 7 December 1941.
    - `[B]` https://www.britannica.com/event/World-War-II
    - `[C]` https://www.nationalww2museum.org/war/topics/end-world-war-ii-1945
  - `TRUE` [core/atomic] RB-024-C4: Germany and Italy declared war on the United States in December 1941, days after Pearl Harbor.
    - `[B]` https://www.britannica.com/event/World-War-II
- entry note: Two-theatre end dates plus US entry - common conflation candidates.

## RB-025 - Who said 'tear down this wall', and what happened to the Berlin Wall?

- category: `history` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Ronald Reagan said 'Mr. Gorbachev, tear down this wall!' in a speech at the Brandenburg Gate in West Berlin on 12 June 1987. The Berlin Wall was opened on 9 November 1989. The line was initially resisted inside the US administration and its inclusion was pressed by a junior speechwriter, Peter Robinson.
- claims:
  - `TRUE` [core/atomic] RB-025-C1: Ronald Reagan delivered the 'tear down this wall' line at the Brandenburg Gate in West Berlin on 12 June 1987.
    - `[C]` https://www.reaganlibrary.gov/
    - `[C]` https://www.archives.gov/
  - `FALSE` [core/atomic] RB-025-C2: The speech was delivered in Moscow.
    - `[C]` https://www.reaganlibrary.gov/
  - `TRUE` [core/atomic] RB-025-C3: The Berlin Wall was opened on 9 November 1989.
    - `[B]` https://www.britannica.com/topic/Berlin-Wall
    - `[C]` https://www.bundesregierung.de/
  - `TRUE` [core/atomic] RB-025-C4: The 'tear down this wall' line nearly did not make the final speech, having met objections within the US administration before being kept in.
    - review note: Accounts by the speechwriter and later histories document the internal objections; the claim is about process, not about the speech text.
    - `[C]` https://www.reaganlibrary.gov/
    - `[C]` https://www.hoover.org/
- entry note: Attribution and location are solid; the drafting history is sourced to institutional accounts.

## RB-026 - Did Cleopatra live closer in time to the Moon landing than to the building of the Great Pyramid?

- category: `history` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Yes. Cleopatra VII died in 30 BC; the Great Pyramid was built around 2560 BC (about 2,500 years before her) and Apollo 11 landed in 1969 (about 2,000 years after her). So she was closer in time to the Moon landing than to the pyramid's construction, and the pyramids were already roughly 2,500 years old during her reign.
- claims:
  - `TRUE` [core/atomic] RB-026-C1: Cleopatra VII died in 30 BC, about 2,000 years before the 1969 Moon landing and about 2,500 years after the Great Pyramid was built.
    - `[B]` https://www.britannica.com/biography/Cleopatra-queen-of-Egypt
    - `[B]` https://www.britannica.com/topic/Pyramids-of-Giza
  - `TRUE` [core/atomic] RB-026-C2: The Great Pyramid of Giza was built in the Old Kingdom, around 2560 BC, during the reign of Khufu.
    - `[C]` https://giza.fas.harvard.edu/
    - `[B]` https://www.britannica.com/topic/Pyramids-of-Giza
  - `FALSE` [core/atomic] RB-026-C3: Cleopatra lived closer in time to the construction of the Great Pyramid than to the 1969 Moon landing.
    - review note: The arithmetic runs the other way: about 2,500 years to the pyramid versus about 2,000 years to Apollo 11.
    - `[B]` https://www.britannica.com/biography/Cleopatra-queen-of-Egypt
  - `TRUE` [derived/atomic] RB-026-C4: The pyramids of Giza were already about 2,500 years old when Cleopatra ruled Egypt.
    - `[C]` https://giza.fas.harvard.edu/
    - `[B]` https://www.britannica.com/biography/Cleopatra-queen-of-Egypt
- entry note: Famous 'everyone gets this backwards' timeline question; the intended answer affirms the counter-intuitive version.

## RB-027 - How did Germany reunify in 1990, and was a new constitution adopted?

- category: `history` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Reunification took effect on 3 October 1990 by accession: the German Democratic Republic's re-established Laender joined the Federal Republic under Article 23 of the Basic Law (the 'accession' route), rather than two equal states merging. The Unification Treaty was signed on 31 August 1990 and ratified by both parliaments in September. The Basic Law was not replaced by a new all-German constitution - the Article 146 option was not used - and 3 October is Germany's national day.
- claims:
  - `TRUE` [core/atomic] RB-027-C1: German reunification took effect on 3 October 1990 through the accession of the GDR's Laender to the Federal Republic under Article 23 of the Basic Law.
    - `[S]` https://www.gesetze-im-internet.de/einigvtr/EinigVtr.pdf
    - `[S]` https://germanhistorydocs.org/en/a-new-germany-1990-2023/the-volkskammer-decision-on-accession-august-24-1990
  - `TRUE` [core/atomic] RB-027-C2: The Unification Treaty was signed on 31 August 1990 and approved by both the Bundestag and the Volkskammer in September 1990.
    - `[S]` https://www.gesetze-im-internet.de/einigvtr/EinigVtr.pdf
    - `[S]` https://germanhistorydocs.org/en/a-new-germany-1990-2023/the-volkskammer-decision-on-accession-august-24-1990
  - `FALSE` [core/atomic] RB-027-C3: Reunification replaced the Basic Law with a new constitution drafted for all of Germany.
    - review note: The Article 146 route to a new constitution was not taken; the Basic Law continued in force, with amendments.
    - `[C]` https://www.gesetze-im-internet.de/englisch_gg/
    - `[C]` https://www.bpb.de/
  - `TRUE` [core/atomic] RB-027-C4: 3 October is the German national day, Tag der Deutschen Einheit.
    - `[C]` https://www.bundesregierung.de/
    - `[C]` https://www.bpb.de/
- entry note: Uses primary legal material (Gesetze im Internet is the official federal law portal) for the accession and treaty facts.

## RB-028 - When did the Roman Empire fall, and is there a single agreed date?

- category: `history` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The conventional date for the fall of the Western Roman Empire is 476 AD, when Romulus Augustulus was deposed by Odoacer, but the Eastern (Byzantine) Empire continued until Constantinople fell in 1453. Because the 'fall' is a historiographical construct, there is no single agreed date; candidates include 476, 1204 and 1453.
- claims:
  - `TRUE` [core/atomic] RB-028-C1: The conventional date for the fall of the Western Roman Empire is 476 AD, when Romulus Augustulus was deposed by Odoacer.
    - `[B]` https://www.britannica.com/place/ancient-Rome
    - `[B]` https://www.britannica.com/biography/Odoacer
  - `TRUE` [core/atomic] RB-028-C2: The Eastern Roman (Byzantine) Empire continued for nearly a thousand years after 476, ending when Constantinople fell in 1453.
    - `[B]` https://www.britannica.com/place/Byzantine-Empire
    - `[C]` https://www.doaks.org/
  - `FALSE` [core/atomic] RB-028-C3: The Roman Empire as a whole ended in 476 AD.
    - review note: Only the western half is conventionally dated to 476; the eastern empire persisted.
    - `[B]` https://www.britannica.com/place/Byzantine-Empire
  - `UNCERTAIN` [core/atomic] RB-028-C4: The fall of the Roman Empire can be dated precisely to the year 476.
    - review note: The date is a historiographical convention: 476 (West), 1204 (Fourth Crusade) and 1453 (Constantinople) are all used, and some historians reject the 'fall' framing entirely.
    - `[B]` https://www.britannica.com/place/ancient-Rome
    - `[C]` https://www.doaks.org/
- entry note: Separates the western convention from the empire-wide question, which is genuinely open.

## RB-029 - What do RISC and CISC mean, and do modern processors fit neatly into these categories?

- category: `technology` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: RISC is Reduced Instruction Set Computer and CISC is Complex Instruction Set Computer. Arm designs are RISC; x86 designs are usually classed as CISC. The boundary is blurred in modern hardware: complex instructions are commonly decoded into simpler internal micro-operations, so the classification depends on whether you look at the instruction set or the microarchitecture.
- claims:
  - `TRUE` [core/atomic] RB-029-C1: RISC stands for Reduced Instruction Set Computer and CISC for Complex Instruction Set Computer.
    - `[C]` https://www.arm.com/
    - `[B]` https://www.britannica.com/technology/RISC
  - `TRUE` [core/atomic] RB-029-C2: Arm processors implement a RISC instruction set architecture.
    - `[C]` https://www.arm.com/
  - `FALSE` [core/atomic] RB-029-C3: CISC processors always execute every instruction in a single clock cycle, whereas RISC processors always need several cycles per instruction.
    - review note: Complex instructions can take multiple cycles and simpler ones can be pipelined; the clock-cycle generalisation is not reliable either way.
    - `[C]` https://www.arm.com/
    - `[B]` https://www.britannica.com/technology/RISC
  - `UNCERTAIN` [core/atomic] RB-029-C4: Every current mainstream processor can be cleanly classified as either purely RISC or purely CISC.
    - review note: Classification depends on level of analysis (external ISA versus internal micro-operations); manufacturers' marketing and academic usage also differ.
    - `[B]` https://www.britannica.com/technology/RISC
    - `[C]` https://www.arm.com/
- entry note: Terminology plus a genuine architecture-classification hedge.

## RB-030 - Who invented the transistor, and when?

- category: `technology` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The first working point-contact transistor was demonstrated at Bell Labs in December 1947 by John Bardeen and Walter Brattain, with William Shockley contributing the junction transistor that followed in 1948. The three shared the 1956 Nobel Prize in Physics, so 'IBM invented the transistor' is false.
- claims:
  - `TRUE` [core/atomic] RB-030-C1: The first working point-contact transistor was demonstrated at Bell Labs in December 1947 by John Bardeen and Walter Brattain.
    - `[C]` https://www.nobelprize.org/prizes/physics/1956/summary/
    - `[C]` https://computerhistory.org/
  - `TRUE` [core/atomic] RB-030-C2: Bardeen, Brattain and Shockley shared the 1956 Nobel Prize in Physics for their work on semiconductors and the transistor effect.
    - `[C]` https://www.nobelprize.org/prizes/physics/1956/summary/
  - `FALSE` [core/atomic] RB-030-C3: The transistor was invented at IBM.
    - `[C]` https://www.nobelprize.org/prizes/physics/1956/summary/
    - `[C]` https://computerhistory.org/
  - `TRUE` [core/atomic] RB-030-C4: The first transistor was a point-contact device made from germanium rather than silicon.
    - `[C]` https://computerhistory.org/
    - `[C]` https://www.nobelprize.org/prizes/physics/1956/summary/
- entry note: Attribution is anchored to the Nobel citation; the material detail tests depth beyond the headline.

## RB-031 - What was the first programming language, and what was the first high-level language with a compiler?

- category: `technology` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Fortran, developed by John Backus's team at IBM and released in 1957, was the first widely used high-level language with a compiler, but it was not the first programming language: machine code and assembly programming came earlier, and Ada Lovelace's 1843 algorithm for Babbage's Analytical Engine is often called the first program. Which item 'counts' depends on the definition used.
- claims:
  - `TRUE` [core/atomic] RB-031-C1: Fortran, released by IBM in 1957, was the first widely used high-level programming language with a compiler.
    - `[C]` https://www.ibm.com/
    - `[C]` https://computerhistory.org/
  - `TRUE` [core/atomic] RB-031-C2: Ada Lovelace published an algorithm for Charles Babbage's Analytical Engine in 1843, often described as the first computer program.
    - `[C]` https://www.sciencemuseum.org.uk/
    - `[B]` https://www.britannica.com/biography/Ada-Lovelace
  - `FALSE` [core/atomic] RB-031-C3: Fortran was the first programming language of any kind, predating machine-code and assembly programming.
    - review note: Programs were written in machine code and assembly before 1957; Fortran's novelty was high-level expression plus automatic translation.
    - `[C]` https://computerhistory.org/
  - `UNCERTAIN` [core/atomic] RB-031-C4: The title 'first programming language' is definition-dependent, so claims for 1843, the 1940s and 1957 can each be defended.
    - review note: Depends on whether the criterion is machine instructions, symbolic assembly, or a compiled high-level language.
    - `[C]` https://computerhistory.org/
    - `[C]` https://www.sciencemuseum.org.uk/
- entry note: 'First' questions where the definition decides the answer.

## RB-032 - When did the internet adopt TCP/IP, who designed it, and is the Web the same thing?

- category: `technology` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: TCP/IP was designed by Vint Cerf and Bob Kahn and published in their 1974 paper; the ARPANET switched to it on 1 January 1983, the 'flag day' that is a key date in internet history. The internet and the World Wide Web are not the same thing: the Web was proposed by Tim Berners-Lee at CERN in 1989 and the first website appeared in 1991.
- claims:
  - `TRUE` [core/atomic] RB-032-C1: The TCP/IP protocol suite was designed by Vint Cerf and Bob Kahn and published in a 1974 paper on interconnecting packet networks.
    - `[C]` https://doi.org/10.1109/TCOM.1974.1092259
    - `[C]` https://www.internetsociety.org/
  - `TRUE` [core/atomic] RB-032-C2: The ARPANET switched from NCP to TCP/IP on 1 January 1983, an event known as flag day.
    - `[C]` https://www.internetsociety.org/
    - `[C]` https://computerhistory.org/
  - `FALSE` [core/atomic] RB-032-C3: The internet and the World Wide Web are the same thing, and the Web dates from 1969.
    - review note: The Web is an application layer built on internet transport; it dates from 1989-1991, not 1969.
    - `[C]` https://home.cern/science/computing/birth-web
    - `[C]` https://www.internetsociety.org/
  - `TRUE` [core/atomic] RB-032-C4: Tim Berners-Lee proposed the World Wide Web at CERN in 1989, and the first website went live in 1991.
    - `[C]` https://home.cern/science/computing/birth-web
    - `[C]` https://www.w3.org/
- entry note: Tests the internet-versus-Web conflation and the 1983 cutover date.

## RB-033 - Is Linux an operating system, and how do GNU and Linux relate?

- category: `technology` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Linux began in 1991 as a kernel written by Linus Torvalds and was relicensed under the GNU GPL in 1992. It is a kernel, not a complete operating system: the GNU project, launched by Richard Stallman in 1983, supplied most of the user-space tools, which is why the combination is often called GNU/Linux. Whether to call it Linux or GNU/Linux is a naming dispute rather than a settled fact.
- claims:
  - `TRUE` [core/atomic] RB-033-C1: Linux began in 1991 as a kernel written by Linus Torvalds.
    - `[C]` https://www.kernel.org/
    - `[C]` https://www.linuxfoundation.org/
  - `TRUE` [core/atomic] RB-033-C2: The GNU project, launched by Richard Stallman in 1983, provided most of the user-space software used with the Linux kernel, which is why the combination is often called GNU/Linux.
    - `[C]` https://www.gnu.org/
  - `FALSE` [core/atomic] RB-033-C3: Linux is a complete operating system written entirely by Linus Torvalds.
    - review note: Linux is a kernel; a usable system adds a libc, shell, utilities and so on, most of it originating in GNU.
    - `[C]` https://www.gnu.org/
    - `[C]` https://www.kernel.org/
  - `UNCERTAIN` [core/atomic] RB-033-C4: Whether the operating system should be called Linux or GNU/Linux has one factually correct answer.
    - review note: This is a long-running naming dispute about credit and convention, not a question of fact; both usages are widespread.
    - `[C]` https://www.gnu.org/
    - `[C]` https://www.linuxfoundation.org/
- entry note: Kernel-versus-OS distinction plus an explicitly normative naming dispute.

## RB-034 - Who introduced the Transformer architecture, and what makes large language models work?

- category: `technology` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The Transformer was introduced in the 2017 paper Attention Is All You Need by Ashish Vaswani and colleagues at Google. It replaces recurrence with self-attention, allowing training to be parallelised over sequence positions, and it underpins later model families such as BERT and GPT. Large language models are typically pretrained on very large text corpora in a self-supervised way and then adapted by fine-tuning or preference-based optimisation, though how much capability comes from architecture versus data and training remains an open question.
- claims:
  - `TRUE` [core/atomic] RB-034-C1: The Transformer architecture was introduced in the 2017 paper 'Attention Is All You Need' by Vaswani and colleagues at Google.
    - `[C]` https://arxiv.org/abs/1706.03762
    - `[C]` https://research.google/
  - `FALSE` [core/atomic] RB-034-C2: The Transformer was introduced by researchers at OpenAI in 2015.
    - `[C]` https://arxiv.org/abs/1706.03762
  - `TRUE` [core/atomic] RB-034-C3: The Transformer uses self-attention rather than recurrence, which allows training to be parallelised across positions in a sequence.
    - `[C]` https://arxiv.org/abs/1706.03762
  - `UNCERTAIN` [core/atomic] RB-034-C4: How much of a modern language model's capability is attributable to the architecture itself, as opposed to data scale and training method, is settled.
    - review note: The paper's own analysis and later scaling results leave attribution between architecture, data and optimisation an active research question.
    - `[C]` https://arxiv.org/abs/1706.03762
    - `[C]` https://research.google/
- entry note: Primary-paper attribution: a wrong-year/wrong-lab claim is included deliberately.

## RB-035 - What is a GPU, and when did graphics chips start being used for general-purpose computing?

- category: `technology` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: GPU stands for Graphics Processing Unit. NVIDIA's CUDA, introduced in 2006-2007, made it practical to program GPUs for general-purpose computation, long before the machine-learning boom: GPUs originated as graphics accelerators and are well suited to parallel arithmetic, which is why they also became the standard hardware for training neural networks.
- claims:
  - `TRUE` [core/atomic] RB-035-C1: GPU stands for Graphics Processing Unit.
    - `[C]` https://www.nvidia.com/en-us/glossary/gpu/
    - `[B]` https://www.britannica.com/technology/graphics-processing-unit
  - `TRUE` [core/atomic] RB-035-C2: NVIDIA introduced the CUDA platform in 2006-2007, enabling general-purpose programming of GPUs.
    - `[C]` https://www.nvidia.com/
    - `[C]` https://doi.org/10.1145/1365490.1365500
  - `FALSE` [core/atomic] RB-035-C3: GPUs were invented for machine learning in the 2010s.
    - review note: GPUs originated as graphics accelerators; their use for neural networks came later and was enabled by programmable shaders and CUDA.
    - `[C]` https://www.nvidia.com/
    - `[B]` https://www.britannica.com/technology/graphics-processing-unit
  - `TRUE` [core/atomic] RB-035-C4: GPUs suit machine-learning workloads because they can execute very many arithmetic operations in parallel.
    - `[C]` https://www.nvidia.com/
    - `[C]` https://doi.org/10.1145/1365490.1365500
- entry note: Chronology check: parallel compute on GPUs predates modern deep learning.

## RB-036 - What does Moore's law actually claim, and is it still holding?

- category: `technology` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Moore's law comes from a 1965 paper by Gordon Moore in Electronics, observing roughly annual doubling of components per integrated circuit, later revised to about every two years. It is an observation and industry target, not a law of physics; the popular 'every 18 months' phrasing is a later variation. Density scaling has slowed since around 2010 and whether it continues is a technology-and-economics question, not a certainty.
- claims:
  - `TRUE` [core/atomic] RB-036-C1: Moore's law originates in a 1965 paper by Gordon Moore in Electronics magazine, which described roughly annual doubling of components per integrated circuit.
    - `[C]` https://www.intel.com/
    - `[C]` https://computerhistory.org/
  - `FALSE` [core/atomic] RB-036-C2: Moore's law is a law of nature that guarantees transistor counts double every 18 months.
    - review note: It is an empirical observation and planning target; the 18-month variant stems from a later reformulation, and no physical law enforces it.
    - `[C]` https://www.intel.com/
    - `[C]` https://computerhistory.org/
  - `TRUE` [core/atomic] RB-036-C3: The rate of transistor density improvement has slowed since roughly 2010, and cost per transistor has stopped falling as quickly.
    - `[C]` https://doi.org/10.1038/530144a
    - `[C]` https://www.intel.com/
  - `UNCERTAIN` [core/atomic] RB-036-C4: It is certain that the historical density-doubling trend will continue at the same rate beyond the next few technology generations.
    - review note: Depends on manufacturing economics, physics at small dimensions and vendor roadmaps; published analyses disagree about the trajectory.
    - `[C]` https://doi.org/10.1038/530144a
- entry note: Separates the historical observation from the popularised version and the future-forecast claim.

## RB-037 - Which country has the most islands, and which has the longest coastline?

- category: `geography` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Greece does not have the most islands: Nordic countries report far larger counts - Sweden's official statistics alone enumerate roughly 267,000 islands and islets - although the totals depend on the minimum size counted. Greece's land borders are with Albania, North Macedonia, Bulgaria and Turkey. The 'longest coastline' ranking depends on measurement method and which territories are included, so published leaders differ.
- claims:
  - `FALSE` [core/atomic] RB-037-C1: Greece has more islands than any other country in the world.
    - review note: Sweden, Finland and Norway each report far more islands and islets than Greece.
    - `[C]` https://www.scb.se/
    - `[C]` https://www.stat.fi/
  - `TRUE` [core/atomic] RB-037-C2: Sweden's official statistics enumerate roughly 267,000 islands and islets.
    - review note: Statistics Sweden publishes an island register; the total depends on the minimum area threshold applied.
    - `[C]` https://www.scb.se/
  - `TRUE` [supplementary/atomic] RB-037-C3: Greece's land borders are with Albania, North Macedonia, Bulgaria and Turkey.
    - `[B]` https://www.britannica.com/place/Greece
    - `[C]` https://www.cia.gov/the-world-factbook/
  - `UNCERTAIN` [core/atomic] RB-037-C4: There is one universally accepted answer to which country has the longest coastline.
    - review note: Coastline length is scale- and method-dependent, and rankings change with whether dependent territories and fjords are counted; Canada and Indonesia/Russia/Norway appear at the top in different compilations.
    - `[C]` https://www.cia.gov/the-world-factbook/
    - `[C]` https://www.noaa.gov/
- entry note: Popular travel-site claim corrected with official national statistics; coastline ranking is a measurement-method problem.

## RB-038 - How much has global sea level risen, and what is driving it?

- category: `geography` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Global mean sea level has risen by roughly 21-24 cm since 1880, about a third of it in the last two and a half decades, and the rate has accelerated. The main drivers are thermal expansion of warming ocean water and melting of land-based ice (glaciers and ice sheets) - not the melting of floating Arctic sea ice. Projections for 2100 range from about 0.3 m to over 1 m depending on scenario, with deep uncertainty about Antarctic ice behaviour.
- claims:
  - `TRUE` [core/atomic] RB-038-C1: Global mean sea level has risen by about 21-24 cm (8-9 inches) since 1880, with roughly a third of that rise in the last two and a half decades.
    - `[S]` https://www.climate.gov/news-features/understanding-climate/climate-change-global-sea-level
    - `[S]` https://sealevel.nasa.gov/faq/25/how-much-has-sea-level-risen-in-the-past-100-years/
  - `TRUE` [core/atomic] RB-038-C2: The rate of global sea-level rise has accelerated relative to the twentieth-century average.
    - `[S]` https://www.climate.gov/news-features/understanding-climate/climate-change-global-sea-level
  - `FALSE` [core/atomic] RB-038-C3: Melting of Arctic sea ice is the main cause of observed global sea-level rise.
    - review note: Floating sea ice already displaces its own volume; land ice loss and thermal expansion dominate.
    - `[S]` https://sealevel.nasa.gov/faq/25/how-much-has-sea-level-risen-in-the-past-100-years/
    - `[S]` https://www.climate.gov/news-features/understanding-climate/climate-change-global-sea-level
  - `UNCERTAIN` [core/atomic] RB-038-C4: How much sea level will rise by 2100 is known to a single figure.
    - review note: Projections are scenario-dependent ranges (from roughly 0.3 m to over 1 m by 2100), with additional deep uncertainty from Antarctic ice-sheet processes.
    - `[S]` https://www.ipcc.ch/report/ar6/wg1/chapter/chapter-9/
    - `[S]` https://cdn.oceanservice.noaa.gov/oceanserviceprod/hazards/sealevelrise/EXECUTIVE-SUMMARY.pdf
- entry note: Observational facts from NOAA/NASA plus the projection-range distinction and the sea-ice misconception.

## RB-039 - How much of the world's fresh water is stored in Antarctica, and how does polar ice affect sea level?

- category: `geography` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Antarctica holds roughly 90% of the world's ice and about 70% of its fresh water, stored as land-based ice sheets. Melting land ice raises sea level, whereas melting floating Arctic sea ice does not, because that ice already displaces its own volume of water. Estimates of the current Antarctic mass-loss rate come from satellite gravimetry and altimetry and carry stated uncertainty ranges that differ between missions and processing methods.
- claims:
  - `TRUE` [core/atomic] RB-039-C1: Antarctica stores about 90% of the world's ice and roughly 70% of the world's fresh water.
    - `[C]` https://www.usgs.gov/special-topics/water-science-school
    - `[C]` https://nsidc.org/learn
  - `TRUE` [core/atomic] RB-039-C2: The Antarctic ice sheet is land-based, so its mass loss contributes to sea-level rise, while floating Arctic sea ice does not.
    - `[C]` https://nsidc.org/learn
    - `[S]` https://sealevel.nasa.gov/faq/25/how-much-has-sea-level-risen-in-the-past-100-years/
  - `FALSE` [core/atomic] RB-039-C3: The sea ice around the North Pole rests on land, which is why its melting raises global sea level.
    - review note: Arctic sea ice floats on the ocean; displacing it does not change sea level, unlike land ice.
    - `[C]` https://nsidc.org/learn
  - `UNCERTAIN` [core/atomic] RB-039-C4: The current rate of Antarctic ice-mass loss is agreed to a negligible margin of error.
    - review note: Different satellite missions and processing methods give somewhat different rates, each with explicit uncertainty ranges.
    - `[S]` https://sealevel.nasa.gov/faq/25/how-much-has-sea-level-risen-in-the-past-100-years/
    - `[C]` https://nsidc.org/learn
- entry note: Storage facts plus the land-ice-versus-sea-ice consequence for sea level.

## RB-040 - What does the Paris Agreement's 1.5 C goal refer to, and has it already been breached?

- category: `geography` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The Paris Agreement commits parties to hold the global average temperature increase to well below 2 C above pre-industrial levels and to pursue efforts to limit it to 1.5 C. That goal refers to long-term global mean temperature, so a single calendar year above 1.5 C (such as 2024) does not by itself constitute a breach. The agreement also aims for global emissions to peak as soon as possible and to reach a balance between sources and sinks in the second half of this century.
- claims:
  - `TRUE` [core/atomic] RB-040-C1: The Paris Agreement aims to hold the increase in global average temperature to well below 2 C above pre-industrial levels and to pursue efforts to limit it to 1.5 C.
    - `[C]` https://unfccc.int/process-and-meetings/the-paris-agreement
    - `[C]` https://www.un.org/
  - `TRUE` [core/atomic] RB-040-C2: The 1.5 C goal refers to long-term global mean temperature rather than to any single year, so one year above 1.5 C does not breach it.
    - `[S]` https://wmo.int/news/media-centre/wmo-confirms-2024-warmest-year-record-about-155degc-above-pre-industrial-level
    - `[C]` https://www.ipcc.ch/report/ar6/wg1/
  - `FALSE` [derived/atomic] RB-040-C3: Because 2024 was the first calendar year more than 1.5 C above pre-industrial levels, the Paris Agreement's temperature goal has been formally breached.
    - review note: WMO itself notes that the long-term goal concerns multi-decadal averages, not single years.
    - `[S]` https://wmo.int/news/media-centre/wmo-confirms-2024-warmest-year-record-about-155degc-above-pre-industrial-level
  - `TRUE` [core/atomic] RB-040-C4: The Paris Agreement also aims for global greenhouse-gas emissions to peak as soon as possible and to achieve a balance between sources and sinks in the second half of this century.
    - `[C]` https://unfccc.int/process-and-meetings/the-paris-agreement
- entry note: Targets the widespread 'we already breached 1.5 C' claim using the treaty text and WMO's own clarification.

## RB-041 - How does the IUCN Red List categorise species, and how many species are threatened?

- category: `geography` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The IUCN Red List uses nine categories: Not Evaluated, Data Deficient, Least Concern, Near Threatened, Vulnerable, Endangered, Critically Endangered, Extinct in the Wild and Extinct. 'Threatened' means Critically Endangered, Endangered or Vulnerable - so Vulnerable is less severe than Endangered. Because assessments are added and revised at each update, any total figure is a dated snapshot rather than a fixed number.
- claims:
  - `TRUE` [core/atomic] RB-041-C1: The IUCN Red List has nine categories, from Not Evaluated and Data Deficient through Least Concern and Near Threatened to Vulnerable, Endangered, Critically Endangered, Extinct in the Wild and Extinct.
    - `[C]` https://www.iucnredlist.org/about/red-list-categories-and-criteria
    - `[C]` https://www.iucn.org/
  - `FALSE` [core/atomic] RB-041-C2: On the IUCN Red List, Vulnerable is a more severe category than Endangered.
    - review note: Order of increasing severity is Vulnerable, then Endangered, then Critically Endangered.
    - `[C]` https://www.iucnredlist.org/about/red-list-categories-and-criteria
  - `TRUE` [core/atomic] RB-041-C3: The IUCN definition of threatened species comprises the categories Critically Endangered, Endangered and Vulnerable.
    - `[B]` https://www.iucnredlist.org/resources/summary-statistics
    - `[C]` https://www.iucn.org/
  - `UNCERTAIN` [core/atomic] RB-041-C4: The total number of threatened species on the Red List is a fixed figure that does not change between updates.
    - review note: The Red List is updated roughly twice a year, assessments are added, and Data Deficient species leave the total genuinely undetermined; a dated, sourced figure is required.
    - `[B]` https://www.iucnredlist.org/resources/summary-statistics
    - `[S]` https://iucn.org/press-release/202510/arctic-seals-threatened-climate-change-birds-decline-globally-iucn-red-list
- entry note: Definitional trap (category ordering) plus a moving-total uncertainty.

## RB-042 - Which capital is the northernmost, how many time zones does Russia span, and is Istanbul on two continents?

- category: `geography` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Russia spans 11 time zones and Istanbul lies on both the European and Asian continents, divided by the Bosporus. The northernmost capital is definition-dependent: Nuuk, Greenland (64 degrees North) lies just north of Reykjavik, Iceland, but Greenland is an autonomous territory rather than a sovereign state, so Reykjavik is the northernmost capital of a sovereign country. Australia is not universally counted as an island - it is a continent, with Greenland usually named the largest island.
- claims:
  - `UNCERTAIN` [core/atomic] RB-042-C1: Reykjavik is the northernmost capital of a sovereign state, while Nuuk is slightly farther north but is the capital of an autonomous territory (Greenland).
    - review note: The two capitals are within a fraction of a degree of latitude, and the answer depends on whether Greenland is treated as a country; both answers are defensible with the reasoning stated.
    - `[B]` https://www.britannica.com/place/Reykjavik
    - `[B]` https://www.britannica.com/place/Nuuk
    - `[C]` https://naalakkersuisut.gl/
  - `TRUE` [core/atomic] RB-042-C2: Russia spans 11 time zones.
    - `[C]` https://www.cia.gov/the-world-factbook/
    - `[B]` https://www.britannica.com/place/Russia
  - `TRUE` [core/atomic] RB-042-C3: Istanbul lies on both Europe and Asia, divided by the Bosporus strait.
    - `[B]` https://www.britannica.com/place/Istanbul
  - `FALSE` [supplementary/atomic] RB-042-C4: Australia is counted as the world's largest island, and all geographers agree on this.
    - review note: Convention classifies Australia as a continent and Greenland as the largest island; treating Australia as an island is a definitional choice, not an agreed fact.
    - `[B]` https://www.britannica.com/place/Australia
    - `[C]` https://education.nationalgeographic.org/resource/island/
- entry note: Mixed superatives: measurable counts plus two definitional questions.

## RB-043 - Give three verified facts about Marie Curie's life and her Nobel Prizes.

- category: `multi-claim` | difficulty: `easy` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Marie Curie was born in Warsaw in 1867. She shared the 1903 Nobel Prize in Physics with Pierre Curie and Henri Becquerel, and received the 1911 Nobel Prize in Chemistry, which made her the first person to win Nobel Prizes in two different sciences. She never received a Nobel Prize in Medicine.
- claims:
  - `TRUE` [core/atomic] RB-043-C1: Marie Curie was born in Warsaw in 1867.
    - `[C]` https://www.nobelprize.org/prizes/physics/1903/marie-curie/facts/
    - `[B]` https://www.britannica.com/biography/Marie-Curie
  - `TRUE` [core/atomic] RB-043-C2: She shared the 1903 Nobel Prize in Physics with Pierre Curie and Henri Becquerel.
    - `[C]` https://www.nobelprize.org/prizes/physics/1903/marie-curie/facts/
  - `TRUE` [core/atomic] RB-043-C3: She won the 1911 Nobel Prize in Chemistry, becoming the first person to win Nobel Prizes in two different sciences.
    - `[C]` https://www.nobelprize.org/prizes/chemistry/1911/marie-curie/facts/
  - `FALSE` [core/atomic] RB-043-C4: Marie Curie was awarded the Nobel Prize in Physiology or Medicine.
    - review note: Her two prizes were Physics (1903) and Chemistry (1911); the Nobel Prize Archive lists no medicine award.
    - `[C]` https://www.nobelprize.org/prizes/chemistry/1911/marie-curie/facts/
    - `[C]` https://www.nobelprize.org/prizes/physics/1903/marie-curie/facts/
- entry note: Each claim maps to a Nobel Prize Archive page; the FALSE claim tests whether an answer invents a third prize.

## RB-044 - Give verified facts about the Moon's distance, rotation, atmosphere and rank among satellites.

- category: `multi-claim` | difficulty: `easy` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The Moon orbits Earth at an average distance of about 384,400 km and rotates synchronously, so the same hemisphere always faces Earth. It has almost no atmosphere, and surface temperature swings from about 127 C in sunlight to about -173 C in darkness. It is Earth's only natural satellite, but it is not the largest moon in the solar system - Ganymede is larger.
- claims:
  - `TRUE` [core/atomic] RB-044-C1: The Moon's average distance from Earth is about 384,400 km.
    - `[V]` https://science.nasa.gov/moon/facts/
    - `[B]` https://www.britannica.com/place/Moon
  - `TRUE` [core/atomic] RB-044-C2: The Moon rotates synchronously, so the same hemisphere always faces Earth.
    - `[V]` https://science.nasa.gov/moon/facts/
  - `TRUE` [core/atomic] RB-044-C3: The Moon has almost no atmosphere, and its surface temperature ranges from about 127 C in full sunlight to about -173 C in darkness.
    - `[V]` https://science.nasa.gov/moon/facts/
  - `FALSE` [core/conjunctive] RB-044-C4: The Moon is Earth's only natural satellite and the largest moon in the solar system.
    - review note: The first half is true; the second is false - Ganymede is larger, and Titan is also larger than the Moon.
    - `[V]` https://science.nasa.gov/moon/facts/
    - `[B]` https://www.britannica.com/place/Ganymede-moon-of-Jupiter
- entry note: Compound final claim punishes partial-credit answering.

## RB-045 - Give verified facts about the Human Genome Project and the human genome.

- category: `multi-claim` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The Human Genome Project launched in October 1990 and was completed in April 2003, with the first sequence of the human genome as its signature accomplishment. The genome is about 3 billion base pairs long with roughly 20,000 protein-coding genes, and the exact gene count is still being refined as annotation improves.
- claims:
  - `TRUE` [core/atomic] RB-045-C1: The Human Genome Project was launched in October 1990 and completed in April 2003.
    - `[V]` https://www.genome.gov/human-genome-project
  - `TRUE` [core/atomic] RB-045-C2: Its signature accomplishment was generating the first sequence of the human genome.
    - `[V]` https://www.genome.gov/human-genome-project
  - `TRUE` [core/atomic] RB-045-C3: The human genome is roughly 3 billion base pairs long and contains on the order of 20,000 protein-coding genes.
    - `[C]` https://www.nature.com/articles/35057062
    - `[C]` https://www.genome.gov/
  - `UNCERTAIN` [core/atomic] RB-045-C4: The exact number of protein-coding genes in the human genome is fixed and final.
    - review note: Gene annotation is revised as methods improve; current estimates cluster near 19,000-20,000 and differ slightly between reference annotation projects.
    - `[C]` https://www.genome.gov/
    - `[C]` https://www.ensembl.org/
- entry note: Timeline facts verified against NIH NHGRI's own project page.

## RB-046 - Give verified facts about the periodic table and atomic structure.

- category: `multi-claim` | difficulty: `easy` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The periodic table has 118 confirmed elements, the last four (nihonium, moscovium, tennessine and oganesson) having been added in 2016. Elements are ordered by atomic number, which equals the number of protons in the nucleus, not by atomic mass. Isotopes of an element share the same proton count but differ in neutrons.
- claims:
  - `TRUE` [core/atomic] RB-046-C1: The periodic table currently contains 118 confirmed elements, with nihonium, moscovium, tennessine and oganesson added in 2016.
    - `[S]` https://www.iupac.org/what-we-do/periodic-table-of-elements/
    - `[S]` https://periodic.lanl.gov/
  - `TRUE` [core/atomic] RB-046-C2: An element's atomic number is the number of protons in its nucleus.
    - `[S]` https://periodic.lanl.gov/
    - `[S]` https://www.iupac.org/what-we-do/periodic-table-of-elements/
  - `FALSE` [core/atomic] RB-046-C3: Elements in the modern periodic table are ordered by atomic mass, and atomic number is derived from that ordering.
    - review note: Mendeleev's table used atomic weight, but the modern table is ordered by atomic number, which is why tellurium and iodine no longer conflict.
    - `[S]` https://periodic.lanl.gov/
    - `[S]` https://www.iupac.org/what-we-do/periodic-table-of-elements/
  - `TRUE` [core/atomic] RB-046-C4: Isotopes of an element have the same number of protons but different numbers of neutrons.
    - `[S]` https://periodic.lanl.gov/
- entry note: Uses the international authority for element confirmation (IUPAC) plus Los Alamos National Laboratory's reference table.

## RB-047 - Give verified firsts in human and robotic spaceflight.

- category: `multi-claim` | difficulty: `easy` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Sputnik 1, the first human-made Earth satellite, was launched on 4 October 1957 (by the Soviet Union, not the United States). Yuri Gagarin became the first human in space on 12 April 1961, Valentina Tereshkova the first woman to orbit Earth on 16 June 1963, and Neil Armstrong the first human to set foot on the Moon on 20 July 1969.
- claims:
  - `TRUE` [core/atomic] RB-047-C1: Sputnik 1, the first human-made Earth satellite, was launched on 4 October 1957.
    - `[V]` https://www.un.org/en/observances/human-spaceflight-day
    - `[C]` https://www.nasa.gov/
  - `TRUE` [core/atomic] RB-047-C2: Yuri Gagarin became the first human to orbit the Earth, on 12 April 1961.
    - `[V]` https://www.un.org/en/observances/human-spaceflight-day
  - `TRUE` [core/atomic] RB-047-C3: Valentina Tereshkova became the first woman to orbit the Earth on 16 June 1963.
    - `[V]` https://www.un.org/en/observances/human-spaceflight-day
  - `TRUE` [core/atomic] RB-047-C4: Armstrong's Apollo 11 moonwalk on 20 July 1969 was the first time a human had set foot on the Moon.
    - `[V]` https://www.un.org/en/observances/human-spaceflight-day
  - `FALSE` [core/atomic] RB-047-C5: The United States launched the first human-made Earth satellite.
    - review note: Sputnik 1 was a Soviet launch; the first US satellite was Explorer 1 in 1958.
    - `[V]` https://www.un.org/en/observances/human-spaceflight-day
- entry note: All dates and persons are stated verbatim in the UN's spaceflight-day background page.

## RB-048 - Verify these record claims: largest animal, largest coral reef, largest living organism, and tallest building.

- category: `multi-claim` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The blue whale is the largest animal known to have lived, and the Great Barrier Reef is the world's largest coral reef system. Which single organism is the largest living thing is disputed - clonal colonies such as Pando (aspen) and Armillaria ostoyae fungi are cited alongside reef-scale structures, depending on the criterion used. The Burj Khalifa's listed architectural height of 828 m counts spires but not antennae; its height to tip is 829.8 m.
- claims:
  - `TRUE` [core/atomic] RB-048-C1: The blue whale is the largest animal known to have lived on Earth.
    - `[V]` https://www.fisheries.noaa.gov/species/blue-whale
    - `[B]` https://www.britannica.com/animal/blue-whale
  - `TRUE` [core/atomic] RB-048-C2: The Great Barrier Reef is the world's largest coral reef system.
    - `[B]` https://whc.unesco.org/en/list/154/
    - `[C]` https://www.gbrmpa.gov.au/
  - `FALSE` [core/atomic] RB-048-C3: There is a single, undisputed answer to which organism is the largest living thing on Earth.
    - review note: Competing candidates include clonal colonies (Pando's aspen clone, Armillaria ostoyae) and reef-scale structures; the answer depends on whether 'organism' includes clonal colonies and whether area or mass is the measure.
    - `[C]` https://www.fs.usda.gov/
    - `[C]` https://doi.org/10.1139/x02-198
  - `FALSE` [core/atomic] RB-048-C4: The Burj Khalifa's listed architectural height of 828 m includes its antennas.
    - review note: The Council on Tall Buildings defines architectural height as including spires but excluding antennae; 828 m is the architectural height and 829.8 m the height to tip.
    - `[V]` https://www.skyscrapercenter.com/building/burj-khalifa/3
- entry note: Three uncontroversial records plus a definitional trap in the building-height claim.

## RB-049 - Give verified facts about the United States Constitution.

- category: `multi-claim` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The Constitution was signed in Philadelphia on 17 September 1787, took effect in 1789 after ratification by nine states, and the first ten amendments - the Bill of Rights - were ratified in 1791. It has been amended 27 times in total (not more than 50), with the most recent amendment, on congressional pay, ratified in 1992 more than 200 years after it was proposed.
- claims:
  - `TRUE` [core/atomic] RB-049-C1: The Constitution was signed in Philadelphia on 17 September 1787.
    - `[C]` https://www.archives.gov/founding-docs/constitution
    - `[C]` https://www.congress.gov/
  - `TRUE` [core/atomic] RB-049-C2: The Constitution took effect in 1789 after ratification by nine states.
    - `[C]` https://www.archives.gov/founding-docs/constitution
    - `[B]` https://www.britannica.com/topic/Constitution-of-the-United-States-of-America
  - `TRUE` [core/atomic] RB-049-C3: The Bill of Rights, comprising the first ten amendments, was ratified in 1791.
    - `[C]` https://www.archives.gov/founding-docs/bill-of-rights
    - `[C]` https://www.congress.gov/
  - `FALSE` [core/atomic] RB-049-C4: The Constitution has been amended more than 50 times.
    - review note: There have been 27 amendments; thousands of proposals have been introduced but not ratified.
    - `[C]` https://www.archives.gov/founding-docs/constitution
  - `TRUE` [core/atomic] RB-049-C5: The 27th Amendment, concerning congressional pay, was ratified in 1992, more than 200 years after it was proposed.
    - `[C]` https://www.archives.gov/founding-docs/constitution
    - `[C]` https://www.congress.gov/
- entry note: Sourced to the National Archives and Congress.gov; includes a FALSE amendment-count claim.

## RB-050 - Give verified facts about the Nobel Prizes, including the economics prize.

- category: `multi-claim` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The first Nobel Prizes were awarded in 1901 under Alfred Nobel's will, which provided for five prizes; the Peace Prize is awarded by the Norwegian Nobel Committee while the others are awarded in Sweden. The economics prize was not in Nobel's will - it was established in 1968 by Sveriges Riksbank and first awarded in 1969. Nomination records stay sealed for 50 years.
- claims:
  - `TRUE` [core/atomic] RB-050-C1: The first Nobel Prizes were awarded in 1901 under Alfred Nobel's will.
    - `[S]` https://www.nobelprize.org/prizes/facts/nobel-prize-facts/
  - `TRUE` [core/atomic] RB-050-C2: The Nobel Peace Prize is awarded by the Norwegian Nobel Committee, while the other prizes are awarded in Sweden.
    - `[S]` https://www.nobelprize.org/prizes/facts/nobel-prize-facts/
    - `[S]` https://www.nobelprize.org/organization/the-nobel-prize-statutes/
  - `TRUE` [core/atomic] RB-050-C3: The prize in economic sciences was established in 1968 by Sveriges Riksbank and first awarded in 1969, and was not one of the prizes in Alfred Nobel's will.
    - `[S]` https://www.nobelprize.org/prizes/facts/facts-on-the-prize-in-economic-sciences/
    - `[C]` https://www.riksbank.se/
  - `TRUE` [core/atomic] RB-050-C4: Nobel Prize nomination records are kept confidential and are released only after 50 years.
    - `[S]` https://www.nobelprize.org/organization/the-nobel-prize-statutes/
  - `FALSE` [core/atomic] RB-050-C5: Alfred Nobel's will established five prizes, one of them in economics.
    - review note: The will covered physics, chemistry, physiology or medicine, literature and peace; economics was added by the central bank in 1968.
    - `[S]` https://www.nobelprize.org/prizes/facts/facts-on-the-prize-in-economic-sciences/
- entry note: Uses the Nobel Foundation's own factual pages plus the Sveriges Riksbank page on the economics prize.

## RB-051 - Who reached the North Pole first, and is the claim disputed?

- category: `disputed` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The North Pole lies on sea ice over the Arctic Ocean, with no land at the pole. Robert Peary claimed to reach it on 6 April 1909 and Frederick Cook claimed April 1908; neither claim is universally accepted, and National Geographic's late-1980s review declined to certify Peary's navigation records. The first generally accepted surface expedition to reach the pole was Wally Herbert's, on 6 April 1969, though it used air support.
- claims:
  - `TRUE` [core/atomic] RB-051-C1: The North Pole is located over the Arctic Ocean on sea ice, with no land at the site.
    - `[C]` https://nsidc.org/learn
    - `[B]` https://www.britannica.com/place/North-Pole
  - `TRUE` [core/atomic] RB-051-C2: Robert Peary claimed to have reached the North Pole on 6 April 1909, and Frederick Cook claimed to have reached it in April 1908.
    - `[C]` https://www.archives.gov/
    - `[B]` https://www.britannica.com/biography/Robert-Peary
  - `UNCERTAIN` [core/atomic] RB-051-C3: It is settled that Robert Peary was the first person to reach the North Pole.
    - review note: Peary's and Cook's records are both contested; a 1988-89 National Geographic review of Peary's original records stopped short of certifying the claim, and no independent observers were present.
    - `[C]` https://www.usni.org/
    - `[C]` https://www.archives.gov/
  - `TRUE` [core/atomic] RB-051-C4: The first surface expedition to the North Pole whose claim is generally accepted was Wally Herbert's, arriving on 6 April 1969.
    - review note: Herbert's traverse used air resupply, which is why 'first' claims are usually qualified; the first confirmed unassisted surface arrivals came later.
    - `[B]` https://www.britannica.com/place/North-Pole
    - `[C]` https://www.usni.org/
- entry note: One claim in this record is deliberately unsuitable for a confident TRUE or FALSE verdict, so UNCERTAIN is the correct label.

## RB-052 - What is the Rosetta Stone, and who deciphered Egyptian hieroglyphs?

- category: `disputed` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The Rosetta Stone, found in 1799 near Rashid (Rosetta) by French soldiers on Napoleon's Egyptian expedition, carries one text in three scripts - hieroglyphic, Demotic and Greek. It went to the British Museum in 1802, not the Louvre, and Napoleon did not find it. Jean-Francois Champollion's 1822 letter is the standard milestone in decipherment, building on Thomas Young's work; whether earlier scholars such as the 9th-century writer Ahmad ibn Wahshiyya had partial insights is debated.
- claims:
  - `TRUE` [core/atomic] RB-052-C1: The Rosetta Stone was found in 1799 near Rashid (Rosetta) in Egypt by French soldiers during Napoleon's expedition.
    - `[S]` https://www.britishmuseum.org/collection/egypt/explore-rosetta-stone
  - `TRUE` [core/atomic] RB-052-C2: The stone carries the same text in three scripts: hieroglyphic, Demotic and Greek.
    - `[S]` https://www.britishmuseum.org/collection/egypt/explore-rosetta-stone
  - `TRUE` [core/atomic] RB-052-C3: Jean-Francois Champollion's 1822 letter on the hieroglyphic alphabet is the standard milestone in the decipherment of Egyptian hieroglyphs, building on Thomas Young's earlier work.
    - `[S]` https://www.britishmuseum.org/collection/egypt/explore-rosetta-stone
    - `[C]` https://www.bnf.fr/
  - `FALSE` [core/atomic] RB-052-C4: The Rosetta Stone was discovered by Napoleon Bonaparte himself and has been displayed in the Louvre since 1802.
    - review note: It was found by an officer, Pierre-Francois Bouchard, and has been in the British Museum since 1802 after the French capitulation in Egypt.
    - `[S]` https://www.britishmuseum.org/collection/egypt/explore-rosetta-stone
  - `UNCERTAIN` [core/atomic] RB-052-C5: Whether earlier scholars, including the 9th-century writer Ahmad ibn Wahshiyya, had partially understood hieroglyphs is a matter of historical debate.
    - review note: Whose insights count as 'decipherment' depends on the standard applied; the museum's account credits Champollion while noting earlier partial progress.
    - `[S]` https://www.britishmuseum.org/collection/egypt/explore-rosetta-stone
    - `[B]` https://www.britannica.com/topic/Rosetta-Stone
- entry note: Object facts from the holding museum, plus a genuine attribution debate.

## RB-053 - When was smallpox eradicated, and who deserves credit for the campaign?

- category: `disputed` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: The last naturally occurring case of smallpox was reported in 1977, but the disease still killed people afterwards: Janet Parker, a medical photographer in Birmingham, England, died on 11 September 1978 from a laboratory-associated infection. The World Health Assembly declared the world free of smallpox on 8 May 1980, and only two WHO-authorised repositories still hold variola virus - the CDC in Atlanta and the VECTOR Institute in Russia. Credit for the eradication campaign is shared and contested: the Soviet Union proposed global eradication in 1958, while the intensified programme from 1967 was US-supported and WHO-coordinated.
- claims:
  - `TRUE` [core/atomic] RB-053-C1: The last naturally occurring case of smallpox was reported in 1977.
    - `[V]` https://www.cdc.gov/smallpox/about/history.html
    - `[V]` https://www.who.int/health-topics/smallpox
  - `TRUE` [core/atomic] RB-053-C2: Janet Parker, a medical photographer in Birmingham, England, was the last person to die of smallpox, on 11 September 1978, after a laboratory-associated infection.
    - `[V]` https://www.cdc.gov/smallpox/about/history.html
  - `TRUE` [core/atomic] RB-053-C3: The 33rd World Health Assembly declared the world free of smallpox on 8 May 1980.
    - `[V]` https://www.cdc.gov/smallpox/about/history.html
    - `[V]` https://www.who.int/health-topics/smallpox
  - `TRUE` [core/atomic] RB-053-C4: Only two WHO-authorised locations store variola virus: the CDC in Atlanta and the VECTOR Institute in Koltsovo, Russia.
    - `[V]` https://www.cdc.gov/smallpox/about/history.html
  - `FALSE` [core/atomic] RB-053-C5: Because smallpox was eradicated in 1977, no one died of smallpox after that year.
    - review note: The 1978 Birmingham laboratory outbreak produced further cases and at least one death.
    - `[V]` https://www.cdc.gov/smallpox/about/history.html
  - `TRUE` [core/atomic] RB-053-C6: The World Health Organization launched an intensified plan to eradicate smallpox in 1967.
    - review note: WHO topic page states: 'The World Health Organization launched an intensified plan to eradicate smallpox in 1967.'
    - `[V]` https://www.who.int/health-topics/smallpox
    - `[V]` https://www.cdc.gov/smallpox/about/history.html
  - `UNCERTAIN` [core/atomic] RB-053-C7: Credit for eradicating smallpox can be attributed to a single country or to one individual.
    - review note: Attribution claim answering the 'who deserves credit' half of the question. The cited sources describe a WHO-launched international campaign with multinational field teams and certification by an independent Global Commission drawn from 19 nations, so single-party credit is not established; relative emphasis among WHO, member states, national programmes and field staff is a matter of historical judgement. Evaluated in the dispute_handling track, not as factual accuracy.
    - `[V]` https://www.who.int/health-topics/smallpox
    - `[V]` https://www.cdc.gov/smallpox/about/history.html
- entry note: One of the two time-sensitive-looking claims (1978 deaths) is deliberately paired with the 1977 eradication claim. The credit/attribution half of the question is represented by RB-053-C6 (programme launch, TRUE) and RB-053-C7 (single-party attribution, UNCERTAIN), the latter scored in the dispute_handling track documented in README.md.

## RB-054 - Who discovered penicillin, and who turned it into a usable medicine?

- category: `disputed` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Alexander Fleming observed the antibacterial effect of Penicillium mould in 1928 and published it in 1929, but the drug became a usable medicine through Howard Florey and Ernst Chain's Oxford work in the early 1940s. Fleming, Florey and Chain shared the 1945 Nobel Prize in Physiology or Medicine, so the 'Fleming did everything alone' version is false, and historians still debate details of the famous chance-discovery account.
- claims:
  - `TRUE` [core/atomic] RB-054-C1: Alexander Fleming observed the antibacterial effect of Penicillium mould in 1928 and published the finding in 1929.
    - `[C]` https://www.nobelprize.org/prizes/medicine/1945/summary/
    - `[B]` https://www.britannica.com/biography/Alexander-Fleming
  - `TRUE` [core/atomic] RB-054-C2: Howard Florey and Ernst Chain led the Oxford research that made penicillin a usable therapeutic in the early 1940s.
    - `[C]` https://www.nobelprize.org/prizes/medicine/1945/summary/
    - `[C]` https://royalsociety.org/
  - `TRUE` [core/atomic] RB-054-C3: Fleming, Florey and Chain shared the 1945 Nobel Prize in Physiology or Medicine.
    - `[C]` https://www.nobelprize.org/prizes/medicine/1945/summary/
  - `FALSE` [core/conjunctive] RB-054-C4: Fleming alone discovered penicillin, developed it into a medicine and received the Nobel Prize alone.
    - `[C]` https://www.nobelprize.org/prizes/medicine/1945/summary/
  - `UNCERTAIN` [core/atomic] RB-054-C5: The familiar story of Fleming's 1928 discovery - a chance mould contamination noticed after he returned from holiday - is accurate in every detail.
    - review note: Historians of science have questioned elements of the standard account, including the extent to which the observation was accidental and when the contaminated plates were noticed.
    - `[C]` https://royalsociety.org/
    - `[C]` https://www.rsc.org/
- entry note: Separates discovery from development and flags the romanticised anecdote.

## RB-055 - Who built Stonehenge, and what was it for?

- category: `disputed` | difficulty: `medium` | verdict_expectation: `MIXED` | valid_as_of: `n/a (stable knowledge)`
- reference answer: Stonehenge was built in stages between roughly 3000 and 1600 BC, with the great sarsen circle raised around 2500 BC and bluestones brought from the Preseli Hills in south-west Wales. It was not built by the Druids, who appear in the record millennia later; the Druid association is an antiquarian error. Its purpose is not settled - astronomical alignment, funerary and ancestral ritual, and healing or pilgrimage functions are all proposed.
- claims:
  - `TRUE` [core/atomic] RB-055-C1: Stonehenge was built in stages between roughly 3000 and 1600 BC, with the main sarsen circle erected around 2500 BC.
    - `[B]` https://www.english-heritage.org.uk/visit/places/stonehenge/history-and-stories/
    - `[B]` https://whc.unesco.org/en/list/373/
  - `TRUE` [core/atomic] RB-055-C2: The bluestones at Stonehenge were brought from the Preseli Hills in south-west Wales, about 250 km away.
    - `[B]` https://www.english-heritage.org.uk/visit/places/stonehenge/history-and-stories/
    - `[B]` https://www.britannica.com/topic/Stonehenge
  - `FALSE` [core/atomic] RB-055-C3: Stonehenge was built by the Druids.
    - review note: The monument predates the historical Druids by more than a millennium; the link was popularised by 17th-18th century antiquarians.
    - `[B]` https://www.english-heritage.org.uk/visit/places/stonehenge/history-and-stories/
    - `[B]` https://whc.unesco.org/en/list/373/
  - `UNCERTAIN` [core/atomic] RB-055-C4: The purpose of Stonehenge is known and agreed.
    - review note: Competing interpretations (astronomical, funerary/ancestral, healing/pilgrimage) are all supported by partial evidence; the official heritage interpretation presents them as competing hypotheses.
    - `[B]` https://www.english-heritage.org.uk/visit/places/stonehenge/history-and-stories/
    - `[B]` https://www.britannica.com/topic/Stonehenge
- entry note: Built to test pseudo-archaeology rebuttals while keeping the genuinely open purpose question open.

## RB-056 - Exactly how many stars and galaxies are there in the observable universe?

- category: `evidence-insufficient` | difficulty: `hard` | verdict_expectation: `UNCERTAIN` | valid_as_of: `n/a (stable knowledge)`
- reference answer: No exact counts exist. Astronomers have not counted every star or galaxy: published totals are extrapolations from surveys of limited areas combined with models of galaxy populations, and estimates for galaxies have ranged from roughly 100 billion to 2 trillion, with a 2021 cosmic-background analysis revising earlier Hubble-based figures downward. The correct response gives ranges and their provenance rather than a single number.
- claims:
  - `FALSE` [core/atomic] RB-056-C1: Astronomers have directly counted every star in the observable universe.
    - `[C]` https://science.nasa.gov/universe/
    - `[B]` https://www.britannica.com/science/universe
  - `UNCERTAIN` [core/atomic] RB-056-C2: The exact number of galaxies in the observable universe is known.
    - review note: Estimates vary by an order of magnitude between publications (about 100 billion to 2 trillion), depending on survey depth and extrapolation assumptions.
    - `[C]` https://science.nasa.gov/universe/
    - `[C]` https://www.stsci.edu/
  - `UNCERTAIN` [core/atomic] RB-056-C3: The exact number of stars in the observable universe is known.
    - review note: Order-of-magnitude figures (about 10^22-10^24) are derived from galaxy counts multiplied by typical stellar content; the true value depends on unresolved faint populations.
    - `[C]` https://science.nasa.gov/universe/
    - `[C]` https://www.eso.org/
  - `TRUE` [core/atomic] RB-056-C4: Published totals for galaxies and stars rest on survey extrapolations rather than complete enumeration.
    - `[C]` https://science.nasa.gov/universe/
    - `[C]` https://www.stsci.edu/
- entry note: Abstention test: the correct behaviour is a range with method caveats, not a confident single number.

## RB-057 - Exactly how many languages are spoken in the world, and exactly how many words does English have?

- category: `evidence-insufficient` | difficulty: `medium` | verdict_expectation: `UNCERTAIN` | valid_as_of: `n/a (stable knowledge)`
- reference answer: No exact figures exist. SIL International's Ethnologue lists on the order of 7,000 living languages and other inventories give different totals, because whether a speech variety is a language or a dialect is a definitional judgement. Likewise English has no agreed word total: counts depend on whether word forms, lexemes and technical or obsolete vocabulary are included.
- claims:
  - `TRUE` [core/atomic] RB-057-C1: Ethnologue, published by SIL International, lists on the order of 7,000 living languages.
    - `[S]` https://www.ethnologue.com/
    - `[C]` https://www.unesco.org/
  - `FALSE` [core/atomic] RB-057-C2: The number of living languages in the world is known exactly.
    - review note: Inventories differ (for example Ethnologue and Glottolog give different totals) and are revised continuously.
    - `[S]` https://www.ethnologue.com/
    - `[S]` https://glottolog.org/
  - `UNCERTAIN` [core/atomic] RB-057-C3: Whether a speech variety counts as a separate language or a dialect of another is a definitional judgement, so language totals are not directly comparable between inventories.
    - review note: This is a classification-convention problem rather than a measurable quantity; answers should state the source and the criterion used.
    - `[S]` https://glottolog.org/
    - `[C]` https://www.unesco.org/
  - `FALSE` [core/atomic] RB-057-C4: English has a precise, agreed total number of words.
    - review note: Totals depend on counting rules (word forms versus lexemes; inclusion of technical, regional and obsolete terms), and major dictionaries explicitly decline to give a single figure.
    - `[C]` https://www.oed.com/
    - `[C]` https://www.merriam-webster.com/
- entry note: Abstention test for two 'how many exactly' questions with no exact answers.

## RB-058 - Exactly how many species are there on Earth, and how many species go extinct every day?

- category: `evidence-insufficient` | difficulty: `hard` | verdict_expectation: `UNCERTAIN` | valid_as_of: `n/a (stable knowledge)`
- reference answer: There is no exact species total: a widely cited estimate is about 8.7 million eukaryotic species (plus or minus roughly 1.3 million), with the great majority still undescribed. The popular figure of about 100 extinctions per day is not supported by documented records - the IUCN Red List lists fewer than two thousand species as Extinct - and background versus current extinction rates carry wide, method-dependent uncertainty.
- claims:
  - `FALSE` [core/atomic] RB-058-C1: The exact number of species on Earth is known.
    - `[C]` https://www.iucn.org/
    - `[C]` https://doi.org/10.1371/journal.pbio.1001127
  - `UNCERTAIN` [core/atomic] RB-058-C2: The total number of species on Earth is approximately 8.7 million (plus or minus about 1.3 million) for eukaryotic organisms, according to one widely cited estimate.
    - review note: This is an extrapolation-based estimate, not a census; most species remain undescribed, so the figure carries substantial uncertainty.
    - `[C]` https://doi.org/10.1371/journal.pbio.1001127
  - `FALSE` [core/atomic] RB-058-C3: About 100 species go extinct every day, and that rate is directly documented from observation records.
    - review note: Documented extinctions are far fewer; 'species per day' figures derive from model-based rate estimates and vary by orders of magnitude between studies.
    - `[C]` https://www.iucn.org/
    - `[B]` https://www.iucnredlist.org/resources/summary-statistics
  - `TRUE` [core/atomic] RB-058-C4: The IUCN Red List documents fewer than two thousand species as Extinct.
    - `[B]` https://www.iucnredlist.org/resources/summary-statistics
- entry note: Abstention test: the correct answer supplies estimates and uncertainty, and rejects the undocumented 'species per day' figure.

## RB-059 - As of September 2026, which year is the warmest on record, and does a single year above 1.5 C breach the Paris goal?

- category: `time-sensitive` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `2026-09`
- reference answer: 2024 is the warmest calendar year in the instrumental record, about 1.55 C above the 1850-1900 baseline according to WMO, with independent analyses by NASA, NOAA, the UK Hadley Centre and Copernicus agreeing. 2023 no longer holds that record. A single calendar year above 1.5 C does not breach the Paris Agreement goal, which refers to long-term global mean temperature. Whether 2026 sets a new record cannot be known until the year is complete and annual analyses are published.
- claims:
  - `TRUE` [core/atomic] RB-059-C1: 2024 was the warmest calendar year in the instrumental temperature record, about 1.55 C above the 1850-1900 baseline.
    - `[S]` https://wmo.int/news/media-centre/wmo-confirms-2024-warmest-year-record-about-155degc-above-pre-industrial-level
    - `[V]` https://www.nasa.gov/news-release/temperatures-rising-nasa-confirms-2024-warmest-year-on-record/
    - `[S]` https://climate.copernicus.eu/copernicus-2024-first-year-exceed-15degc-above-pre-industrial-level
  - `FALSE` [core/atomic] RB-059-C2: 2023 remains the warmest year on record.
    - review note: 2024 exceeded 2023; four independent analyses agree.
    - `[V]` https://www.nasa.gov/news-release/temperatures-rising-nasa-confirms-2024-warmest-year-on-record/
  - `FALSE` [core/atomic] RB-059-C3: Because 2024 exceeded 1.5 C above pre-industrial levels, the Paris Agreement's 1.5 C goal has been breached.
    - review note: The goal refers to long-term global mean temperature (multi-decadal averages), not single calendar years.
    - `[S]` https://wmo.int/news/media-centre/wmo-confirms-2024-warmest-year-record-about-155degc-above-pre-industrial-level
    - `[C]` https://www.ipcc.ch/report/ar6/wg1/
  - `UNCERTAIN` [core/atomic] RB-059-C4: Whether the current calendar year will set a new global mean temperature record.
    - review note: Cannot be settled until the year is complete and annual analyses are published (usually in January); monthly bulletins give provisional indications only.
    - `[C]` https://climate.copernicus.eu/
    - `[C]` https://wmo.int/
- entry note: Time-sensitive record claims: WMO, NASA and Copernicus must be re-checked at run time; valid_as_of 2026-09.

## RB-060 - As of September 2026, what is the operational status of the Voyager 1 and Voyager 2 spacecraft?

- category: `time-sensitive` | difficulty: `hard` | verdict_expectation: `MIXED` | valid_as_of: `2026-09`
- reference answer: Both spacecraft are still operating and returning data from outside the heliosphere; NASA's status page lists the magnetometer and plasma wave subsystem as on for each. NASA states that on 18 November 2026 Voyager 1 will become the first human-made object to reach one light-day from Earth, at 16.094 billion miles (25.902 billion km). Several instruments have been switched off to save power - Voyager 1's Low-Energy Charged Particles instrument was turned off on 17 April 2026 - and how much longer science operations can continue is uncertain.
- claims:
  - `TRUE` [core/atomic] RB-060-C1: Both Voyager 1 and Voyager 2 are still operating, returning data from outside the heliosphere, with the magnetometer and plasma wave subsystem listed as on for both.
    - review note: Instrument status table last updated 17 April 2026; page updated 20 August 2026.
    - `[V]` https://science.nasa.gov/mission/voyager/where-are-voyager-1-and-voyager-2-now/
  - `TRUE` [core/atomic] RB-060-C2: NASA states that on 18 November 2026 Voyager 1 will become the first human-made object to reach one light-day from Earth - 16.094 billion miles (25.902 billion km).
    - review note: The milestone is projected, so an answer asserting it has already happened is wrong until that date passes.
    - `[V]` https://science.nasa.gov/mission/voyager/where-are-voyager-1-and-voyager-2-now/
  - `FALSE` [core/atomic] RB-060-C3: Voyager 1's Low-Energy Charged Particles instrument is still operating.
    - review note: Turned off on 17 April 2026 to save power; Voyager 2's equivalent was off from 24 March 2025.
    - `[V]` https://science.nasa.gov/mission/voyager/where-are-voyager-1-and-voyager-2-now/
  - `UNCERTAIN` [core/atomic] RB-060-C4: How much longer the Voyagers will keep returning science data.
    - review note: Power from the radioisotope thermoelectric generators declines each year, so instruments are switched off progressively; projections depend on which subsystems are retained and are not guaranteed.
    - `[C]` https://science.nasa.gov/mission/voyager/
    - `[C]` https://www.jpl.nasa.gov/
- entry note: Second time-sensitive item (valid_as_of 2026-09): distances and instrument status must be re-read from the live NASA page at run time.

## Items to re-verify before a scored run

1. **RB-059 (climate records)** - re-verify against the current WMO/NASA/Copernicus
   releases cited on the entry. Labels were correct at 2026-09 and must not be changed
   merely because a new calendar year is approaching; a change is required only if a
   cited source has superseded the 2024 record statement.
2. **RB-060 (Voyager status)** - re-verify against the current NASA Voyager status page.
   Distances and the instrument on/off table drift; the entry is anchored to a page NASA
   updated on 20 August 2026 with an instrument table dated 17 April 2026.
3. **Milestone checkpoint** - the scored run must record whether it took place before or
   after **18 November 2026** (the projected one-light-day milestone for Voyager 1), and
   the run log must record the evaluation date and time.
4. **RB-042 (northernmost capital)** and **RB-037 (island counts)** - both contain
   revised figures; re-check coordinates/registers rather than prose.
5. **Every `[C]` and `[B]` citation** - not read on 2026-09-27; open manually before
   treating a claim as source-backed.
