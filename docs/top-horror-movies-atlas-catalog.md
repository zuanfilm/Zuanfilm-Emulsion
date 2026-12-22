# Top Horror Movies Atlas

**100 curated horror-cinema color and tonal references for Zuanfilm Emulsion.**

Top Horror Movies is a built-in, data-only ComfyUI Atlas node. It presents 100 alphabetically ordered feature-film references and emits one portable `LCS_DESC@1.1.0` mapping through the unchanged **Film Atlas** output. Connect that output to the **Films Atlas** input on Zuanfilm Emulsion and select Mode **Films Atlas**.

## Curation and interpretation

The selection spans silent-era expressionism, Universal-era monsters, psychological and supernatural cinema, European occult and giallo, folk horror, modern slashers and practical effects, international/Asian horror, found footage, survival horror and contemporary auteur horror. It is an editorial collection, **not a ranked top-100 list** and not a verbatim copy of any single publisher or database ranking.

The film selection was cross-checked against broad horror-cinema editorial and collection references including Rotten Tomatoes’ 200 Best Horror Movies of All Time (updated October 15, 2026), Time Out’s 100 Best Horror Movies (updated September 30, 2026), and the Criterion Collection’s curated horror selection. These references inform genre coverage and historical breadth; they are not sources for the numeric descriptor values or claims of original grading.

## Horror-specific tonal design

Unlike the existing general-purpose Movie Atlas and decade Atlas, this collection intentionally allows a much wider range of **overall normalized tone response**. The project owner explicitly approved that choice because horror cinema uses tonal composition as a genre-defining device. Individual looks may therefore use deeper shadow compression, a steeper toe, stronger midtone separation, tighter highlight shoulders, lifted fog shadows, bleached daylight, sterile high-key brightness or extreme low-key contrast. The choices are film-specific interpretations, not a global “make everything darker” filter.

Tonal remapping remains a monotonic, endpoint-preserving LCS lightness mapping. The descriptor does not alter the production calibration basis, VAE bridge, cache identity, model adapter, sampler hook, runtime control mapping, Anti-AI, Soft Focus or Texture algorithms. The collection only supplies portable color-and-tone intent through the existing descriptor contract.

Each entry also has its own six-anchor hue/chroma response, lightness-dependent chroma curve, global temperature/tint and neutral/skin protections. Responses are artist-authored approximations rather than measured scene grades, restoration matches, original studio LUTs or claims of affiliation. Every entry is marked `evidence.class = interpreted` and `validation.status = not_host_validated` until evaluated in ComfyUI.

## Collection details

- **Node:** `ZuanfilmTopHorrorMovies`
- **Display name:** Top Horror Movies
- **Catalog:** 100 unique film entries, alphabetically ordered
- **Organization:** ten editorial themes, ten titles per theme
- **Descriptor contract:** `LCS_DESC@1.1.0`
- **Data:** `atlases/top_horror_movies/catalog.json` and `atlases/top_horror_movies/presets/`
- **Compatibility:** portable, VAE-fingerprint-independent and model-agnostic
- **Validation:** automated parser/schema and loader tests; visual acceptance requires the owner’s local ComfyUI evaluation

## Evaluation guidance

Compare horror descriptors with Neutral and with the existing movie Atlases using a matched source image, seed, sampler, VAE, sampling window and Film Strength. For tonal evaluation, inspect shadow detail, midtone separation, highlight retention, skin/flesh behavior, neutral contamination and color separation—not just global brightness or saturation. Because the horror looks intentionally span high-key and low-key strategies, no single tonal direction should be expected across all 100 entries.

## External curation references

- Rotten Tomatoes, [200 Best Horror Movies of All Time](https://editorial.rottentomatoes.com/guide/best-horror-movies-of-all-time/) (updated October 15, 2026).
- Time Out, [The 100 Best Horror Movies](https://www.timeout.com/film/best-horror-films) (updated September 30, 2026).
- The Criterion Collection, [Horror selections](https://www.criterion.com/shop/collection/119-oh-the-horror/list).

## Alphabetical catalog

001. **28 Days Later (2002)** — Bleach-bypassed city grey and muted green, with harsh pale sky, dirty reds and unusually forceful tonal separation. *(08 Global horror reinvention, 2000–2006; tonal profile: `bleach_high_key`)*
002. **[REC] (2007)** — Sickly yellow-green and sodium amber, with digital blue, crushed apartment interiors and abrupt practical highlights. *(09 Found footage, survival and new-wave horror, 2007–2015; tonal profile: `found_footage`)*
003. **A Nightmare on Elm Street (1984)** — Dream red, midnight blue and toxic green, moving between warm suburban amber and deep, unstable night shadows. *(06 Slashers, practical effects and body transformation; tonal profile: `dream_hard`)*
004. **A Tale of Two Sisters (2003)** — Antique red, mustard and dusty green, with faded cream and a dreamlike alternation of lifted and dense shadows. *(08 Global horror reinvention, 2000–2006; tonal profile: `dream_fade`)*
005. **Alien (1979)** — Industrial green-grey, cold steel and amber warning lights, falling into deep black space while retaining delicate metallic highlights. *(05 Modern dread and impossible spaces; tonal profile: `space_lowkey`)*
006. **An American Werewolf in London (1981)** — Grey London fog, sodium amber and cold blue, with muted earth and abrupt, violent red accents. *(05 Modern dread and impossible spaces; tonal profile: `night_lowkey`)*
007. **Barbarian (2022)** — Concrete grey and sodium yellow, descending into subterranean green and very deep, spatially separated shadow. *(10 Contemporary nightmares, 2015–2025; tonal profile: `subterranean_scurve`)*
008. **Bram Stoker's Dracula (1992)** — Decadent crimson, emerald and gold, with blue-black shadows and theatrical, sharply divided color fields. *(07 Nineties psychological, occult and technological nightmares; tonal profile: `saturated_occult`)*
009. **Bride of Frankenstein (1935)** — Silver-gothic whites, storm blue and emerald-black, shaped by theatrical contrast and luminous laboratory highlights. *(01 Silent and expressionist nightmares; tonal profile: `silver_gothic`)*
010. **Candyman (1992)** — Honey amber, brick red and concrete grey, with deep urban blacks and pale ghostly highlights. *(07 Nineties psychological, occult and technological nightmares; tonal profile: `urban_amber_noir`)*
011. **Carnival of Souls (1962)** — Desaturated silver, pale cyan and dusty beige, with lifted fog shadows and a faintly bleached, deathly daylight response. *(03 Psychological and supernatural sixties; tonal profile: `fog_lift`)*
012. **Carrie (1976)** — Dusty pastel, prom pink and blood crimson, with candle gold and dense brown-red shadows that turn the ordinary into menace. *(04 Occult, giallo and folk horror; tonal profile: `prom_horror`)*
013. **Cat People (1942)** — Inky black, silver fog and isolated warm practical light, using shadow as negative space rather than flattening the frame. *(02 Classic monsters and midcentury dread; tonal profile: `noir_chiaroscuro`)*
014. **Child's Play (1988)** — Toy-store primaries—scarlet, plastic yellow and cool blue—against threatening black and sharp, glossy highlights. *(06 Slashers, practical effects and body transformation; tonal profile: `hard_stage`)*
015. **Cronos (1993)** — Antique gold, oxidized green and copper, with parchment highlights and subterranean shadow. *(07 Nineties psychological, occult and technological nightmares; tonal profile: `antique_soft`)*
016. **Cube (1997)** — Primary-color chambers, sterile grey and fluorescent green, with red accents and uncompromising geometric contrast. *(07 Nineties psychological, occult and technological nightmares; tonal profile: `clinical_noir`)*
017. **Dawn of the Dead (1978)** — Shopping-mall fluorescent cyan, dusty flesh, arterial red and sickly green, with hard overhead light and heavy shadow density. *(05 Modern dread and impossible spaces; tonal profile: `fluorescent_noir`)*
018. **Day of the Dead (1985)** — Military olive, concrete grey and blood red, with smoky amber, dense underground shadows and coarse midtone contrast. *(06 Slashers, practical effects and body transformation; tonal profile: `industrial_crush`)*
019. **Dead of Night (1945)** — Parlour amber, bottle green and smoke brown, with warm practical pools surrounded by quietly oppressive shadow. *(02 Classic monsters and midcentury dread; tonal profile: `parlour_noir`)*
020. **Deep Red (1975)** — Scarlet, black, neon amber and cyan, with saturated theatrical highlights and hard, graphic tonal separation. *(04 Occult, giallo and folk horror; tonal profile: `giallo_scurve`)*
021. **Diabolique (1955)** — Drained slate, cold green-grey and chalk white, with oppressive black levels and a tense, restrained tonal scale. *(02 Classic monsters and midcentury dread; tonal profile: `psychological_flat`)*
022. **Don't Look Now (1973)** — Venetian rust, wet brick red and smoky green, with cold blue reflections and a soft, mist-lifted highlight shoulder. *(04 Occult, giallo and folk horror; tonal profile: `fog_lift`)*
023. **Dracula (1931)** — Blue-black interiors, restrained crimson and warm candle highlights, with a deep velvet toe and carefully held pale faces. *(01 Silent and expressionist nightmares; tonal profile: `velvet_gothic`)*
024. **Drag Me to Hell (2009)** — Saturated green, brass yellow and warm red, with black theatrical shadows and deliberately heightened color separation. *(09 Found footage, survival and new-wave horror, 2007–2015; tonal profile: `saturated_occult`)*
025. **Eraserhead (1977)** — Silver-black industrial smoke and bone whites, with low chroma, compressed midtones and a cold, oppressive shadow floor. *(05 Modern dread and impossible spaces; tonal profile: `industrial_crush`)*
026. **Event Horizon (1997)** — Blood red, industrial grey and surgical green, with void-black interiors and hard, cold instrument highlights. *(07 Nineties psychological, occult and technological nightmares; tonal profile: `space_lowkey`)*
027. **Evil Dead II (1987)** — Sickly green, rust red and dirty amber, with extreme shadow and aggressive, almost comic color punctuation. *(06 Slashers, practical effects and body transformation; tonal profile: `saturated_occult`)*
028. **Frankenstein (1931)** — Laboratory green, cold steel and chalk highlights, balanced against heavy gothic blacks and a narrow, luminous highlight range. *(01 Silent and expressionist nightmares; tonal profile: `studio_chiaroscuro`)*
029. **Freaks (1932)** — Faded sepia, muted flesh, dusty circus-red accents and unsettling grey, with softened blacks and brittle midtone contrast. *(01 Silent and expressionist nightmares; tonal profile: `spectral_lift`)*
030. **From Dusk Till Dawn (1996)** — Desert amber, neon red and tropical cyan, with aggressive nightclub blacks and hard colored highlights. *(07 Nineties psychological, occult and technological nightmares; tonal profile: `neon_noir`)*
031. **Get Out (2017)** — Warm suburban daylight and clean neutrals, opposed by deep night greens and restrained red signals. *(10 Contemporary nightmares, 2015–2025; tonal profile: `suburban_dread`)*
032. **Ginger Snaps (2000)** — Adolescent crimson, cold blue and winter grey, with bruised plum and a controlled, oppressive shadow toe. *(08 Global horror reinvention, 2000–2006; tonal profile: `winter_teen_noir`)*
033. **Godzilla (1954)** — Smoky ash-grey, oxidized green and ember orange, with documentary-like monochrome weight and isolated heat in the highlights. *(02 Classic monsters and midcentury dread; tonal profile: `ash_monochrome`)*
034. **Halloween (1978)** — Sodium amber, autumn rust and moonlit blue-grey, with deep neutral blacks and small islands of domestic light. *(05 Modern dread and impossible spaces; tonal profile: `night_lowkey`)*
035. **Hellraiser (1987)** — Obsidian black, candle amber and leather brown, with crimson and steel highlights emerging from a deep, velvety toe. *(06 Slashers, practical effects and body transformation; tonal profile: `velvet_gothic`)*
036. **Hereditary (2018)** — Wood brown, dusty amber and desaturated olive, with occult red and dense, carefully differentiated blacks. *(10 Contemporary nightmares, 2015–2025; tonal profile: `occult_scurve`)*
037. **High Tension (2003)** — Cool steel and blood crimson, with desaturated earth, clipped-feeling daylight and hard high-contrast lighting. *(08 Global horror reinvention, 2000–2006; tonal profile: `hard_scurve`)*
038. **His House (2020)** — Damp blue-grey, dead olive and soot black, with pale skin and muted earth held in a restrained spectral range. *(10 Contemporary nightmares, 2015–2025; tonal profile: `spectral_lowkey`)*
039. **House on Haunted Hill (1959)** — Haunted lavender-grey, black velvet and acid-green accents, with sharp silver highlights and a dark theatrical floor. *(02 Classic monsters and midcentury dread; tonal profile: `haunted_gothic`)*
040. **I Walked with a Zombie (1943)** — Moonlit Caribbean blue-green, mist silver and muted earth, with spectral lifted haze over a dark, restrained base. *(02 Classic monsters and midcentury dread; tonal profile: `spectral_lowkey`)*
041. **In the Mouth of Madness (1994)** — Storm green, ink blue and bruised magenta, with sulfur yellow and warped, unsettled contrast. *(07 Nineties psychological, occult and technological nightmares; tonal profile: `paranoia_scurve`)*
042. **Insidious (2010)** — Blue-grey and spectral white, with subdued red, deep black and a cold low-key highlight island. *(09 Found footage, survival and new-wave horror, 2007–2015; tonal profile: `space_lowkey`)*
043. **Invasion of the Body Snatchers (1956)** — Urban desaturation, sickly olive and grey-cyan, with hard daylight, controlled midtones and an encroaching shadow toe. *(02 Classic monsters and midcentury dread; tonal profile: `paranoia_scurve`)*
044. **It Follows (2014)** — Pastel Detroit, muted cyan and red accents, with fog-lifted shadows and soft daylight that never feels safe. *(09 Found footage, survival and new-wave horror, 2007–2015; tonal profile: `pastel_dread`)*
045. **Jacob's Ladder (1990)** — Smoke brown, sickly olive and spectral blue, with red flashes and an unstable low-key tonal structure. *(07 Nineties psychological, occult and technological nightmares; tonal profile: `paranoia_scurve`)*
046. **Jaws (1975)** — Oceanic blue, shark-grey and sun-bleached warmth, with deep marine blacks and preserved high-glare daylight. *(04 Occult, giallo and folk horror; tonal profile: `marine_scurve`)*
047. **Kwaidan (1964)** — Painted crimson, cobalt and parchment gold, arranged in stylized color fields against emphatic black negative space. *(03 Psychological and supernatural sixties; tonal profile: `painted_high_contrast`)*
048. **Let the Right One In (2008)** — Winter blue and snow white, with muted crimson and low-chroma shadow that keeps the cold night spacious. *(09 Found footage, survival and new-wave horror, 2007–2015; tonal profile: `winter_teen_noir`)*
049. **Mandy (2018)** — Deep magenta, blood red and violet with electric cyan, creating a saturated dream-night against black. *(10 Contemporary nightmares, 2015–2025; tonal profile: `neon_noir`)*
050. **Martyrs (2008)** — Drained cold grey, pale skin and concrete blue, with sharp blood-red punctuation and severe tonal exposure. *(09 Found footage, survival and new-wave horror, 2007–2015; tonal profile: `bleached_psychological`)*
051. **Midsommar (2019)** — High-key floral whites, acid yellow and sunlit green, with crimson details and unnerving, almost clinical clarity. *(10 Contemporary nightmares, 2015–2025; tonal profile: `highkey_dread`)*
052. **Night of the Living Dead (1968)** — Stark graphite black and dirty white, with documentary daylight, severe monochrome separation and little ornamental color. *(03 Psychological and supernatural sixties; tonal profile: `mono_hard`)*
053. **Nosferatu (1922)** — Sickly sepia, bone-white highlights and blue-green night, with silhouette-heavy shadows and a dry, corpse-pale atmosphere. *(01 Silent and expressionist nightmares; tonal profile: `gothic_veil`)*
054. **Nosferatu the Vampyre (1979)** — Chalky pallor, desaturated green and mist grey, with bruised blue and crimson details emerging from low-key fog. *(05 Modern dread and impossible spaces; tonal profile: `spectral_lowkey`)*
055. **Peeping Tom (1960)** — Icy cyan, arterial red and steel grey, with clinical midtones and a precise, inky black surround. *(03 Psychological and supernatural sixties; tonal profile: `clinical_noir`)*
056. **Poltergeist (1982)** — Domestic warm beige, electric blue and ghostly white, punctuated by supernatural green and lifted haze around practical light. *(06 Slashers, practical effects and body transformation; tonal profile: `spectral_lift`)*
057. **Possession (1981)** — Desaturated slate, sickly green and bruised magenta, with raw red accents and unstable, high-tension contrast. *(05 Modern dread and impossible spaces; tonal profile: `psychological_scurve`)*
058. **Psycho (1960)** — Silver monochrome, bathroom white and ink black, with a crisp hard curve and carefully separated neutral midtones. *(03 Psychological and supernatural sixties; tonal profile: `mono_hard`)*
059. **Pulse (2001)** — Computer-room cyan, dead grey and desaturated green, leaving wide fields of empty black and a cold, muted midrange. *(08 Global horror reinvention, 2000–2006; tonal profile: `digital_spectral`)*
060. **Re-Animator (1985)** — Surgical cyan, acid green and cadaver pallor, with vivid arterial red and hard clinical highlights. *(06 Slashers, practical effects and body transformation; tonal profile: `body_bleach`)*
061. **Repulsion (1965)** — Chalk white, sickly beige and silver-grey, with a brittle pale upper range and shadows that gradually thicken into the frame. *(03 Psychological and supernatural sixties; tonal profile: `bleached_psychological`)*
062. **Ringu (1998)** — Desaturated cyan, wet grey and muted olive, with pale highlights and long, quiet passages of deep shadow. *(07 Nineties psychological, occult and technological nightmares; tonal profile: `spectral_lowkey`)*
063. **Rosemary's Baby (1968)** — Warm Manhattan brown, muted olive and pale gold, with apparently ordinary interior values slowly darkening toward the toe. *(03 Psychological and supernatural sixties; tonal profile: `domestic_dread`)*
064. **Saw (2004)** — Dirty fluorescent green, rust and steel grey, with deep industrial black and narrow pools of harsh light. *(08 Global horror reinvention, 2000–2006; tonal profile: `industrial_crush`)*
065. **Sinister (2012)** — Decayed amber, desaturated green and projector black, with rusty red and flickering, tightly held highlights. *(09 Found footage, survival and new-wave horror, 2007–2015; tonal profile: `projector_noir`)*
066. **Sinners (2025)** — Nocturnal blue and warm amber, deep red and saturated southern-gothic colors, with strong day-night tonal separation. *(10 Contemporary nightmares, 2015–2025; tonal profile: `southern_gothic_scurve`)*
067. **Society (1989)** — Sterile pastels, pink flesh and clinical cyan, with viscous red-brown accents and a disturbing high-key surface. *(06 Slashers, practical effects and body transformation; tonal profile: `body_bleach`)*
068. **Suspiria (1977)** — Electric primary red, cyan, magenta and acid green, saturated against dense black in an intentionally unreal color environment. *(04 Occult, giallo and folk horror; tonal profile: `saturated_occult`)*
069. **The Babadook (2014)** — Monochrome charcoal and chalk white, with cool grey midtones and selective, muted red tension. *(09 Found footage, survival and new-wave horror, 2007–2015; tonal profile: `mono_hard`)*
070. **The Bird with the Crystal Plumage (1970)** — Giallo red, amber-lit interiors and cool blue shadows, with glossy black levels and sharply separated practical highlights. *(04 Occult, giallo and folk horror; tonal profile: `giallo_scurve`)*
071. **The Blair Witch Project (1999)** — Woodland green, damp brown and underexposed charcoal, with dirty daylight and compressed, unstable video-like contrast. *(07 Nineties psychological, occult and technological nightmares; tonal profile: `found_footage`)*
072. **The Cabin in the Woods (2011)** — Forest green and neutral cabin amber, turning toward clinical white and vivid red accents through controlled contrast. *(09 Found footage, survival and new-wave horror, 2007–2015; tonal profile: `forest_contrast`)*
073. **The Cabinet of Dr. Caligari (1920)** — Painted charcoal, jaundiced amber and hard ivory whites, with expressionist angles translated into severe light-dark separation. *(01 Silent and expressionist nightmares; tonal profile: `expressionist_crush`)*
074. **The Changeling (1980)** — Cold mansion blue, muted wood and grey-white highlights, with patient shadow gradients and a quiet, unsettling tonal envelope. *(05 Modern dread and impossible spaces; tonal profile: `haunted_gothic`)*
075. **The Curse of Frankenstein (1957)** — Emerald laboratory glow, dried-blood red, soot brown and candle yellow, with studio chiaroscuro and concentrated color accents. *(02 Classic monsters and midcentury dread; tonal profile: `studio_chiaroscuro`)*
076. **The Descent (2005)** — Cave umber, mineral blue and muddy green, with emergency-red accents and an extreme low-key cave response. *(08 Global horror reinvention, 2000–2006; tonal profile: `cave_black`)*
077. **The Devils (1971)** — Bleached stone, violent crimson and sulfur yellow, with hard white illumination and an aggressively compressed shadow floor. *(04 Occult, giallo and folk horror; tonal profile: `bleach_high_key`)*
078. **The Exorcist (1973)** — Restrained earth, olive and tobacco brown, with pale blue-grey highlights and deep but readable religious-night shadows. *(04 Occult, giallo and folk horror; tonal profile: `religious_noir`)*
079. **The Fly (1986)** — Laboratory cyan and sickly yellow-green, offset by flesh pink and oxidized brown, with an increasingly harsh highlight response. *(06 Slashers, practical effects and body transformation; tonal profile: `body_bleach`)*
080. **The Haunting (1963)** — Cold stone, pewter and muted lavender, with deep corridor shadows and a soft spectral lift in the middle values. *(03 Psychological and supernatural sixties; tonal profile: `spectral_lowkey`)*
081. **The Host (2006)** — River green, concrete grey and muddy brown, with overcast white and sudden crimson accents. *(08 Global horror reinvention, 2000–2006; tonal profile: `overcast_folk`)*
082. **The House of the Devil (2009)** — Aged seventies amber, tobacco brown and olive-black, with soft practical highlights and a slow, ominous tonal roll-off. *(09 Found footage, survival and new-wave horror, 2007–2015; tonal profile: `antique_soft`)*
083. **The Innocents (1961)** — Ghostly pearl, faded ivory and garden green, held in a soft candlelit atmosphere with a shadowed, delicate lower range. *(03 Psychological and supernatural sixties; tonal profile: `pale_gothic`)*
084. **The Mummy (1932)** — Desert ochre, antique gold and deep umber, with cool tomb shadows and a warm, gently compressed highlight shoulder. *(01 Silent and expressionist nightmares; tonal profile: `desert_lowkey`)*
085. **The Others (2001)** — Candlelit sepia and storm grey, with blue shadow, pale cream and enveloping blacks. *(08 Global horror reinvention, 2000–2006; tonal profile: `candle_noir`)*
086. **The Phantom of the Opera (1925)** — Velvet black, theatrical crimson and candle gold against spectral monochrome passages and a restrained stage-light shoulder. *(01 Silent and expressionist nightmares; tonal profile: `velvet_gothic`)*
087. **The Ring (2002)** — Wet slate, well-water green and blue-black, with restrained amber and eerie, pale highlight surfaces. *(08 Global horror reinvention, 2000–2006; tonal profile: `wet_spectral`)*
088. **The Seventh Victim (1943)** — Institutional charcoal, icy grey and muted green, with quiet midtone compression and a pallid, low-chroma highlight range. *(02 Classic monsters and midcentury dread; tonal profile: `psychological_flat`)*
089. **The Shining (1980)** — Deep carpet red, clinical cream and icy cyan, balanced with controlled amber and a sculpted, ominous low-key curve. *(05 Modern dread and impossible spaces; tonal profile: `hotel_chiaroscuro`)*
090. **The Substance (2024)** — Clinical white, saturated red and surgical cyan, with fluorescent magenta and a deliberately bright, abrasive tonal structure. *(10 Contemporary nightmares, 2015–2025; tonal profile: `sterile_highkey`)*
091. **The Texas Chain Saw Massacre (1974)** — Sun-bleached beige, oxidized rust and dry yellow-green, with harsh daylight, reduced chroma and abrupt tonal falloff. *(04 Occult, giallo and folk horror; tonal profile: `sun_bleached_hard`)*
092. **The Thing (1982)** — Glacial cyan, steel blue and ember orange, with near-black interiors and hard white highlights against the frozen night. *(05 Modern dread and impossible spaces; tonal profile: `arctic_hard`)*
093. **The Thing from Another World (1951)** — Arctic ice-cyan, steel blue and stark whites, punctuated by dense black and hard, cold highlight separation. *(02 Classic monsters and midcentury dread; tonal profile: `arctic_hard`)*
094. **The Unknown (1927)** — Stark circus amber, dusty reds and smoky grey, using hard stage pools and ominous falloff into dark backgrounds. *(01 Silent and expressionist nightmares; tonal profile: `hard_stage`)*
095. **The Wicker Man (1973)** — Sunlit greens, honey gold and floral yellow, with pagan red accents and a bright pastoral surface concealing darker undertones. *(04 Occult, giallo and folk horror; tonal profile: `folk_lift`)*
096. **The Witch (2015)** — Earth brown, candle amber and moss green, with desaturated winter grey and a compressed, oppressive low end. *(10 Contemporary nightmares, 2015–2025; tonal profile: `candle_noir`)*
097. **The Wolf Man (1941)** — Moonlit blue-grey, forest olive and pale highlights, with dense night blacks that retain a narrow band of atmospheric detail. *(01 Silent and expressionist nightmares; tonal profile: `night_lowkey`)*
098. **Train to Busan (2016)** — Cold blue steel and fluorescent green, with dirty white interiors and blood-red impact accents. *(10 Contemporary nightmares, 2015–2025; tonal profile: `action_horror_scurve`)*
099. **Videodrome (1983)** — CRT red, phosphor green and dirty amber, with video cyan and oily black shadows around the electronic glow. *(06 Slashers, practical effects and body transformation; tonal profile: `neon_noir`)*
100. **Witchfinder General (1968)** — Muddy earth, smoke grey and bruised brown-red, using overcast pale skies and damp, compressed midtones. *(03 Psychological and supernatural sixties; tonal profile: `overcast_folk`)*
