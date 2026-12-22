# Built-in Atlas collections

Zuanfilm Emulsion ships five curated Atlas collections containing **550 movie-look descriptors** inside the same ComfyUI custom-node installation. They appear under `Zuanfilm/Emulsion/Atlases` and emit plain JSON-compatible `LCS_DESC@1.1.0` mappings. Built-in collection nodes display a collection-specific header and label their output **Film Atlas**; the underlying socket type remains `LCS_DESC`. Connect **Film Atlas** to the optional **Films Atlas** socket on the main **Zuanfilm Emulsion** grading node, then choose Mode **Films Atlas**.

## Shared strength policy

Film Strength uses one global, continuous v6 mapping for **both Film Emulsions and Films Atlas** modes: UI `0 = 0×`, `25 = 0.5×`, `50 = 1×`, `75 = 1.5×`, and `100 = 2×`. No mode-specific plateau is applied. A descriptor-authored `metadata.max_strength` below `2.0` remains respected; a value above `2.0` or an omitted value cannot raise the shared global maximum. Portable `LCS_DESC` payloads are not rewritten. The shared effective ceiling is enforced during selection and again inside the latent transform, including compatible external Atlas outputs and direct Python calls.

The global maximum is therefore the same in **Films Atlas** and **Film Emulsions** modes. Ten deliberately radical photographic/process profiles retain lower authored ceilings of `1×` or `2×`; all other profiles can use the full continuous `0–2×` range.

## Collection-wide creative policy

Every Atlas look combines a distinct chromatic response with an authored, title-specific tonal response. Tonal variation is not reserved for horror: action may use martial-arts crispness, urban-noir low-key, tactical steel, synthetic chrome, hard wasteland contrast, open adventure daylight, epic brightness or kinetic neon. The Sci-Fi Movies Atlas retains a deliberately broad creative envelope, but its initial response set has been moderated: every tonal and chromatic deviation is blended 40% toward its neutral reference. It remains widest in tonal spread and several chromatic dimensions, while scalar chroma and hue chroma-gain spans are now below the previous maximum. Existing descriptors in the earlier collections are preserved. These are descriptor-level creative responses and do not change VAE calibration, cache identities, model adapters or sampler architecture.

## Current collections

The Atlas node presents a dedicated non-serialized cinematic identity header. All five headers omit the visible `@zuanfilm` maker line and use a 13.2 px Orbitron wordmark (40% smaller than the previous 22 px treatment), with the shared `CINEMA COLOR ARCHIVE` eyebrow. The `film` selector on every Atlas node and the Atlas Switch `Selected Atlas` row use an inverted white background with dark text. The visible output name is **Film Atlas** while its ComfyUI socket type remains `LCS_DESC`, preserving direct compatibility with the optional **Films Atlas** input on Zuanfilm Emulsion.

### Top Color Movie Films

- Node class: `ZuanfilmTopColorMovieFilms`
- Display name: **Top Color Movie Films**
- Catalog: 100 feature-film colour references, now alphabetically ordered by title
- Data: `atlases/top_color_movie_films/catalog.json` and `atlases/top_color_movie_films/presets/`
- Descriptor schema: `LCS_DESC@1.1.0`
- Change boundary: alphabetization updates selector labels and descriptor `identity.sort_order` only; existing descriptor identities and response payloads are preserved
- Evidence status: interpreted creative descriptors; visual acceptance in ComfyUI remains a separate validation gate

### 90s Movie Films

- Node class: `ZuanfilmNinetiesMovieFilms`
- Display name: **90s Movie Films**
- Catalog: 100 additional, non-overlapping feature-film colour/tone interpretations from 1990–1999, alphabetically ordered, with ten films per release year
- Data: `atlases/nineties_movie_films/catalog.json` and `atlases/nineties_movie_films/presets/`
- Descriptor schema: `LCS_DESC@1.1.0`; all entries are portable, VAE-fingerprint independent and model-agnostic
- Provenance: original Zuanfilm editorial interpretations; marked `interpreted` / `not_host_validated`. They are not measured grades, original studio LUTs or scene-exact reproductions
- Evaluation: compare with Neutral and Top Color Movie Films using the same source image, seed, sampler, VAE and Film Strength
- Catalog: [90s Movie Films index](90s-movie-films-atlas-index.csv) and [full palette catalog](90s-movie-films-atlas-catalog.md)

The owner-provided IMDb list URL (`ls000561198`) could not be retrieved during this build. The 100-entry set is an independent editorial selection for the 1990–1999 decade, not a verified mirror of that exact list.

### Top Horror Movies

- Node class: `ZuanfilmTopHorrorMovies`
- Display name: **Top Horror Movies**
- Catalog: 100 cross-era horror references, alphabetically ordered, in ten editorial themes
- Data: `atlases/top_horror_movies/catalog.json` and `atlases/top_horror_movies/presets/`
- Descriptor schema: `LCS_DESC@1.1.0`; portable, VAE-fingerprint independent and model-agnostic
- Curation: editorial selection cross-checked against Rotten Tomatoes' 200 Best Horror Movies of All Time, Time Out's 100 Best Horror Movies and the Criterion Collection's horror selection; it is not a ranked list or a copy of any single source
- Tonal scope: explicitly permits broader horror-specific overall tone mappings, including deep shadow compression, stronger midtone contrast, lifted fog shadows, bleached daylight and sterile high-key looks. This is an owner-approved descriptor-level creative variation, not a change to production calibration or runtime algorithms
- Provenance: original Zuanfilm interpretations, marked `interpreted` / `not_host_validated`; not measured scene grades, restoration matches or original studio LUTs
- Catalog: [Top Horror Movies index](top-horror-movies-atlas-index.csv) and [full palette catalog](top-horror-movies-atlas-catalog.md)

### Sci-Fi Movies

- Node class: `ZuanfilmSciFiMovies`
- Display name: **Sci-Fi Movies**
- Catalog: **150** cross-era science-fiction feature films and speculative-cinema references, alphabetically selectable and arranged in ten editorial groups of 15 titles each
- Data: `atlases/sci_fi_movies/catalog.json` and `atlases/sci_fi_movies/presets/`
- Descriptor schema: `LCS_DESC@1.1.0`; portable, VAE-fingerprint independent and model-agnostic
- Editorial groups: origins/silent visions; space opera; dystopia; cyberpunk; alien contact; time and memory; artificial minds; apocalypse/ecology; cosmic/psychedelic cinema; animation and global speculative cinema
- Creative scope: **a broad, moderated tonal and chromatic range**. Every one of the 150 monotonic PCHIP tone curves is unique, and all 150 complete color-response payloads are unique. All deviations from neutral are attenuated by 40% using a 0.60 blend factor: tone values toward identity `y=x`, scalar/hue chroma gains toward `1.0`, and hue/temperature/tint offsets toward `0.0`. This reduces overly extreme results while retaining distinct near-neutral, pastel, high-key, open-gamma, deep-print, metallic, neon and split-color directions. It remains widest in tone spread, hue-shift spread, global temperature and tint; scalar chroma and hue chroma-gain spans are no longer the widest among the five collections.
- Quantitative post-softening audit: tone-deviation span `0.420961` (previous widest Atlas `0.319000`); tone-deviation population SD `0.079673` (previous widest `0.064283`); scalar chroma-response span `1.184601` (previous widest `1.639370`); hue-shift span `0.078839` (previous widest `0.036419`); hue chroma-gain span `0.600000` (previous widest `0.758638`); global temperature span `0.247014` (previous widest `0.163310`); global tint span `0.206481` (previous widest `0.089840`). The exact machine-readable before/after audit is retained in the maintainer workspace. These descriptor spread measurements are not perceptual-quality scores.
- Provenance: original Zuanfilm editorial interpretations marked `interpreted` / `not_host_validated`. The curves are not measured from release frames, original studio LUTs or scene-exact reproductions. The reference sources support title discovery and genre breadth only, not the numeric color/tone values
- Catalog: [Sci-Fi Movies index](sci-fi-movies-atlas-index.csv) and [full 150-title editorial catalog](../atlases/sci_fi_movies/catalog.md)

### Top Action Movies

- Node class: `ZuanfilmTopActionMovies`
- Display name: **Top Action Movies**
- Catalog: 100 action-cinema references, alphabetically selectable, organized in ten editorial themes with ten titles each
- Data: `atlases/top_action_movies/catalog.json` and `atlases/top_action_movies/presets/`
- Descriptor schema: `LCS_DESC@1.1.0`; portable, VAE-fingerprint independent and model-agnostic
- Tonal scope: every entry has a distinct monotonic tone curve and a title-specific chroma/six-anchor hue response. Ten family directions include martial-arts crispness, open adventure, urban noir, tactical steel, synthetic chrome, wasteland hard-light, epic bright, kinetic neon, comic spectrum and modern punch
- Tonal balancing: the current Action Atlas candidate uses individually adaptive identity blending to reduce the former collection-wide high-tone lift and overly compressed toe while retaining each film's own curve. The 100 curves remain unique; chromatic responses are unchanged. This is a descriptor-level creative adjustment, not a shared replacement curve or runtime-engine change
- Provenance: original Zuanfilm interpretations, marked `interpreted` / `not_host_validated`; numeric response values are not measured from release frames or studio LUTs. The tonal adjustment still requires owner acceptance in ComfyUI
- Catalog: [Top Action Movies index](top-action-movies-atlas-index.csv) and [full palette catalog](top-action-movies-atlas-catalog.md)

## Zuanfilm Atlas Switch

The **Zuanfilm Atlas Switch** provides one selectable `LCS_DESC` source when a workflow has multiple connected Atlas collections. It can accept any built-in or external node that emits the `LCS_DESC` wire type.

- Node class: `ZuanfilmAtlasSwitch`
- Display name: **Zuanfilm Atlas Switch**
- Inputs: dynamically-added `input_1`, `input_2`, … sockets, each typed `LCS_DESC`
- Selection: **Selected Atlas** is populated from connected source-node titles; the stable `input_N` key is retained in the saved value
- Companion control: **Selected Look** mirrors the active source Atlas node's own `film`/entry combo. It writes the selected value back to that upstream node through its normal widget callback; it does not maintain or duplicate any Atlas catalog
- Output: the selected `LCS_DESC` mapping as **Film Atlas** only; there is no separate report socket
- Semantics: exact pass-through of the selected descriptor object. No descriptor parsing, copying, merging, normalization, grading, VAE calibration or sampler hooks are performed by the switch
- Provenance: source-node ID/type, stable Atlas ID, selected socket, descriptor identity, connected inputs and ordered UI events are emitted as one structured ComfyUI terminal log record (`[Zuanfilm.Emulsion][atlas_switch][report]`). This keeps validation observable without another graph connection
- Styling: the **Selected Atlas** row uses the same inverted white/silver selector treatment as the Atlas look selectors; its rendered width tracks the connected Emulsion node width
- Hover help: control and socket descriptions are shown through the shared contextual tooltip layer. Locale-keyed tooltip strings resolve against the active browser language when supplied, with English/default fallback
- Reporting: Emulsion provides an in-memory pre-sampler `report` STRING configuration snapshot. Local configuration/final-runtime JSON persistence is disabled by default and requires `ZUANFILM_EMULSION_WRITE_REPORTS=1` before ComfyUI starts.

Connect the built-in Atlas outputs (Top Color Movie Films, 90s Movie Films, Top Horror Movies, Top Action Movies and Sci-Fi Movies) to the switch's dynamic inputs, then connect the switch's single **Film Atlas** output to the main Emulsion node's **Films Atlas** input. No second reporting cable is required. Set the main node's Mode to **Films Atlas**. The switch itself does not silently change the grading mode or alter any Atlas source selection except when the user changes its Selected Look companion control.

The `selected_atlas` backend widget is intentionally a `STRING`, not a static Python combo: ComfyUI prompt validation cannot know the live graph's dynamic titles and socket count. The frontend replaces it with a native combo. If the frontend extension is unavailable, the backend still accepts a saved `input_N` value and reports invalid/disconnected selections explicitly. The companion Selected Look widget is DOM-only and non-serialized, so it does not introduce a saved widget-order migration.

## Adding a collection

1. Create a new data package directory under `atlases/<collection_id>/`. Include `catalog.json` and a `presets/` directory containing one JSON descriptor per catalog row.
2. Add an `__init__.py` and `node.py` that subclasses `AtlasCollectionNode` from `atlases/base.py`. Set `COLLECTION_DIR`, `DISPLAY_NAME`, `EXPECTED_COUNT`, and the `RETURN_TYPES`, `RETURN_NAMES`, `FUNCTION` and `CATEGORY` node attributes.
3. Add the collection's `NODE_CLASS_MAPPINGS` and `NODE_DISPLAY_NAME_MAPPINGS` to `atlases/__init__.py`. Registration keys must be globally unique.
4. Add its JSON data paths to `[tool.setuptools.package-data]` in `pyproject.toml`, add test coverage, and update this page and the README collection list.
5. Validate every descriptor with `emulsion.descriptors.parse_lcs_descriptor`, the `LCS_DESC@1.1.0` JSON Schema, and the shared Atlas loader. Test the built wheel and public ZIP to confirm all preset files are included.

Atlas nodes must stay data-only: they do not calibrate VAEs, patch models, attach sampler callbacks or implement grading. The Emulsion node owns calibration and execution. Keep the IDs stable, catalog labels unique within the collection, and descriptor provenance/evidence status explicit. Future collections may cover genres, eras, directors, cinematographers or other editorial groupings without changing the Emulsion engine.
