"""slugid — merkbare Objekt-IDs: adjektiv-ort-tier statt hex (1.67.0/1.68.0).

Öffentliche Objekt-IDs (Files, Bundles, unbenannte Dirs, Pics-Galleries,
Pics) können als Slug erzeugt werden: drei Wörter aus drei geschlossen
kuratierten Listen — "swift-river-otter", "quiet-harbor-owl" — nach dem
Vorbild Docker (adjective_scientist), Ubuntu/petname (adverb-adjektiv-
tier) und Glitch friendly-words (predicate-object):

- **Kuratiert statt Wörterbuch.** Jede Liste ist von Hand gewählt
  (1.68.0; 1.67.0 nahm noch ein Frequenz-Wörterbuch — raus kam
  "stock-uni-cuts" und "levitra"). Kopf ist immer ein Tier, die Mitte
  immer Natur (Ort, Gewächs, Tageszeit), das Adjektiv positiv/neutral.
  Pairings sind damit kindersicher von Konstruktion her; die Denylist
  unten ist nur der Regressions-Wächter.
- **Drei Wörter, kein Suffix.** Alle Vorbilder fügen bei Skalierung einen
  Hash/eine Zahl an (Netlify luminous-tiramisu-0f8d4f). throway ist
  kurzlebig mit wenigen Live-Objekten: eine Kollision wird erkannt
  (`exists=`) und neu gewürfelt — nie ein Suffix.
- **Lesbar = wenig Entropie (~26 bit statt 64).** Bewusst gewählt und
  abgefedert: Rate-Limit an allen Methoden (Wächter gegen Raten), und für
  Agents ist der Slug Opt-in (`?slug=1`) — Browser-Uploads bekommen ihn
  per Default, skriptierte Massen-Objekte bleiben hex-16.

Geheimnisse (write-/gallery-admin-/retain-/session-token, ETag,
comment-cids) bleiben secrets.token_hex — Slugs sind *lesbar*, nicht
geheim. Erkennung: `is_slug` nimmt jedes wort-wort-wort (3–11 Buchstaben)
— auch die 1.67.0-Wörterbuch-Slugs, die bis zu 14 d nach dem Release
live bleiben durften; `is_opaque_id` = hex-16 ODER slug.

Reine Mechanik: importiert nichts aus dem Paket (keine Zyklen). Routing
und Storage gehören store.py / dirs.py / pics.py.
"""
import re
import secrets

# --- die drei Listen (Hand-Kuration, 1.68.0) ---------------------------------
# Pflegen: Wort rein → `python scripts/check-slugwords.py` (Format,
# Disjunktheit, Denylist, optionales Wörterbuch) grün → mitreleasen.
# Die Reihenfolge ist thematisch, für die Auswahl irrelevant.

ADJECTIVES = (
    # Farbe & Licht (keine Schwarz/Weiß/Gelb/Braun: keine Paarungs-Risiken)
    "amber", "azure", "brilliant", "bronze", "clear", "coral", "crimson",
    "crystal", "dusky", "faded", "golden", "gray", "jade", "lilac",
    "luminous", "milky", "opal", "pale", "pearly", "pink", "rosy", "ruby",
    "scarlet", "shiny", "silver", "teal", "topaz", "turquoise", "violet",
    "red", "glowing", "radiant", "gleaming", "sparkling", "shimmering",
    "glistening", "lustrous", "burnished", "iridescent", "opalescent",
    "moonlit", "starlit", "starry", "sunlit", "warm",
    # Wetter, Jahreszeit, Luft
    "airy", "balmy", "breezy", "calm", "chilly", "cool", "crisp", "frosty",
    "icy", "misty", "rainy", "snowy", "windy", "wintry", "sunny", "cloudy",
    "foggy", "hazy", "drizzly", "temperate", "tropical", "polar", "alpine",
    "arctic", "coastal", "inland", "northern", "southern", "eastern",
    "western", "lunar", "solar", "cosmic", "stellar", "frozen",
    # Oberfläche & Material
    "soft", "silky", "smooth", "velvety", "fuzzy", "fluffy", "downy",
    "feathery", "plush", "sleek", "glossy", "polished", "matte", "glassy",
    "sandy", "stony", "wooden", "woolly", "satiny", "powdery", "creamy",
    "furry", "prickly", "spiky", "papery",
    # Größe & Raum
    "big", "broad", "compact", "deep", "giant", "grand", "great", "high",
    "huge", "large", "little", "long", "low", "mini", "miniature", "mighty",
    "narrow", "short", "small", "tall", "thick", "thin", "slim", "tiny",
    "vast", "wide", "petite", "dainty", "jumbo", "pocket", "wee",
    # Bewegung & Tempo
    "brisk", "fast", "quick", "rapid", "speedy", "swift", "steady", "still",
    "slow", "leisurely", "gliding", "drifting", "floating", "soaring",
    "wandering", "roaming", "flying", "leaping", "hopping", "skipping",
    "dancing", "prancing", "trotting", "waddling", "scampering", "swooping",
    "strolling", "meandering", "swirling", "twirling", "spinning", "dashing",
    "racing", "sailing", "paddling", "diving", "creeping", "crawling",
    "climbing", "jumping", "bouncing", "bounding",
    # Wesen (nur positiv/neutral)
    "affable", "brave", "bold", "cheerful", "clever", "content",
    "cozy", "curious", "daring", "eager", "easy", "friendly", "gentle",
    "glad", "good", "grateful", "happy", "honest", "humble", "jolly",
    "joyful", "keen", "kind", "lively", "loyal", "lucky", "merry", "mild",
    "nice", "noble", "patient", "peaceful", "playful", "pleasant", "polite",
    "proud", "quiet", "serene", "simple", "sincere", "snug", "sweet",
    "tender", "thankful", "tidy", "tranquil", "wise", "witty", "mellow",
    "plucky", "perky", "chirpy", "bouncy", "upbeat", "easygoing", "kindly",
    "gracious", "generous", "careful", "caring", "devoted", "earnest",
    "fearless", "gallant", "placid", "relaxed", "restful", "sleepy",
    "drowsy", "dreamy", "comfy", "adorable", "charming", "elegant",
    "cuddly", "snuggly", "huggable", "dapper", "handsome", "pretty",
    "beautiful", "gorgeous", "cute", "lovely", "graceful", "agreeable",
    "amiable", "benevolent", "benign", "cordial", "courteous", "faithful",
    "forgiving", "frank", "humorous", "jovial", "bighearted", "likable",
    "modest", "obliging", "optimistic", "peaceable", "reliable",
    "respectful", "sensible", "sociable", "sympathetic", "thoughtful",
    "tolerant", "trusting", "truthful", "welcoming",
    "zealous",
    # Zustand & Qualität
    "able", "active", "alive", "awake", "fresh", "new", "young", "early",
    "pure", "rare", "real", "safe", "secure", "sound", "solid", "stable",
    "strong", "sturdy", "useful", "whole", "free", "open", "light",
    "clean", "neat", "trim", "fit", "fine", "fair", "sharp", "smart",
    "vivid", "hardy", "agile", "nimble", "deft", "adept", "apt", "robust",
    "firm", "true", "balanced", "focused", "grounded", "healthy", "hearty",
    "peppy", "rested", "spry", "vital", "zestful", "zesty", "zippy",
    "capable", "competent", "diligent", "energetic", "flexible",
    "tireless", "dependable", "honorable", "hopeful", "intelligent", "logical",
    "methodical", "motivated", "observant", "organized", "persistent",
    "practical", "precise", "productive", "punctual", "reasonable",
    "resourceful", "skillful", "steadfast", "talented", "thorough",
    "versatile", "vigorous", "willing",
    # Form & Muster
    "curly", "dotted", "mottled", "round", "speckled", "spotted",
    "striped", "wavy", "swirly", "lacy", "ruffled", "fringed", "ringed",
    "banded", "marbled", "coiled", "braided", "woven", "knitted",
    "quilted", "ribbed", "pleated", "checkered", "geometric", "spiral",
    "looped", "scalloped", "frilly", "zigzag", "tangled",
    # Besonderheit
    "dandy", "fancy", "quaint", "regal", "splendid", "stately", "whimsical",
    "wonderful", "zany", "magical", "mystical", "fanciful", "storybook",
    "odd",
)

SCENES = (
    # Wasser
    "river", "stream", "creek", "brook", "rivulet", "lake", "pond", "pool",
    "lagoon", "bay", "cove", "gulf", "fjord", "estuary", "delta",
    "confluence", "tributary", "marsh", "fen", "bog", "swamp", "wetland",
    "mangrove", "spring", "oasis", "waterfall", "cataract", "cascade",
    "geyser", "reef", "atoll", "shoal", "sandbar", "harbor", "haven",
    "sea", "ocean", "coast", "shore", "beach", "seaside", "seashore",
    "strand", "surf", "strait", "channel", "inlet", "isle", "island",
    "islet", "peninsula", "cape", "headland", "archipelago", "bayou",
    "billabong", "oxbow", "waterside", "lakeside", "riverside",
    "waterway", "watershed", "whirlpool", "eddy", "tide", "tidepool",
    "puddle", "ford", "riverbank", "riverbed", "seabed", "shoreline",
    "tidewater", "coastline",
    # Land
    "mountain", "mount", "peak", "summit", "crest", "ridge", "hill",
    "hillside", "hilltop", "knoll", "mound", "cairn", "scree", "dune",
    "valley", "vale", "canyon", "gorge", "glen", "dell", "hollow",
    "basin", "plateau", "mesa", "cliff", "bluff", "crag", "rock",
    "boulder", "outcrop", "cave", "cavern", "grotto", "arch", "ledge",
    "terrace", "pillar", "spire", "pinnacle", "ravine", "gully", "saddle",
    "butte", "wadi", "plain", "prairie", "steppe", "savanna", "taiga",
    "tundra", "moor", "moorland", "heath", "meadow", "field", "pasture",
    "grassland", "scrub", "desert", "forest", "woodland", "grove", "copse",
    "thicket", "glade", "clearing", "jungle", "rainforest", "highland",
    "lowland", "upland", "hinterland", "outback", "backwoods",
    "countryside", "midland", "foothill", "mountaintop", "clifftop",
    "overlook", "volcano", "crater", "glacier", "iceberg", "icefield",
    "snowfield", "snowbank", "drift", "floe", "snow", "ice", "pass",
    "trail", "path", "lane", "track", "crossing", "crossroads",
    # Gewächse
    "oak", "pine", "birch", "cedar", "willow", "maple", "beech", "elm",
    "fir", "spruce", "cypress", "redwood", "juniper", "alder", "aspen",
    "poplar", "linden", "chestnut", "hazel", "rowan", "holly", "ivy",
    "moss", "fern", "clover", "daisy", "bluebell", "lily", "lotus",
    "orchid", "rose", "tulip", "poppy", "iris", "jasmine", "magnolia",
    "bramble", "brier", "gorse", "heather", "reed", "sedge", "bamboo",
    "palm", "pinewood", "canopy", "hedge", "hedgerow", "treeline",
    "blossom", "sapling", "treetop", "bower", "wildflower", "orchard",
    "garden",
    # Tierwohnungen
    "nest", "den", "burrow", "lodge", "hive", "rookery", "warren",
    "eyrie", "lair",
    # Himmel, Wetter, Tageszeit
    "dawn", "dusk", "gloaming", "sunrise", "sunset", "twilight",
    "afternoon", "morning", "evening", "night", "noon", "midnight",
    "daybreak", "nightfall", "sunshine", "sunlight", "moonlight",
    "daylight", "moonrise", "moonset", "starlight", "winter", "summer",
    "autumn", "rain", "mist", "fog", "frost", "breeze", "wind",
    "cloud", "thunder", "lightning", "rainbow", "sun", "moon", "star",
    "sky", "horizon", "aurora", "comet", "meteor", "eclipse",
)

ANIMALS = (
    # Säugetiere
    "aardvark", "alpaca", "antelope", "ape", "armadillo", "badger",
    "bandicoot", "bat", "bear", "bison", "boar", "buffalo", "bull",
    "bunny", "camel", "capybara", "caribou", "cat", "cheetah",
    "chimpanzee", "chipmunk", "cougar", "cow", "coyote", "deer", "dingo",
    "dog", "donkey", "dormouse", "elephant", "elk", "ermine", "ferret",
    "fox", "gazelle", "gerbil", "giraffe", "gnu", "goat", "gopher",
    "gorilla", "hamster", "hare", "hedgehog", "hippo", "hog", "horse",
    "hyena", "ibex", "impala", "jackal", "jaguar", "kangaroo", "koala",
    "lamb", "leopard", "lion", "llama", "lynx", "marmot", "meerkat",
    "mink", "mole", "mongoose", "monkey", "moose", "mouse", "mule",
    "ocelot", "opossum", "otter", "panda", "panther", "pig",
    "platypus", "porcupine", "possum", "puma", "quokka", "rabbit",
    "raccoon", "ram", "rat", "reindeer", "rhino", "rhinoceros",
    "squirrel", "seal", "serval", "shrew", "skunk", "sloth", "tapir",
    "tiger", "vicuna", "wallaby", "walrus", "weasel", "whale", "wolf",
    "wolverine", "wombat", "woodchuck", "yak", "zebra", "cub", "doe",
    "ewe", "stag", "pika", "stoat", "polecat", "marten", "lemur",
    "loris", "tarsier", "baboon", "mandrill", "orangutan", "gibbon",
    "marmoset", "tamarin", "capuchin", "manatee", "dugong", "narwhal",
    "porpoise", "orca", "dolphin", "beluga", "kudu", "oryx", "eland",
    "wildebeest", "pronghorn", "groundhog", "jerboa", "lemming", "vole",
    "muskrat", "chinchilla", "quoll", "numbat", "bilby",
    # Hunde & Katzen (Rassen nur, wo das Wort niemanden meint)
    "husky", "puppy", "hound", "beagle", "terrier", "poodle", "corgi",
    "collie", "pug", "chihuahua", "dachshund", "greyhound", "whippet",
    "mastiff", "bulldog", "akita", "malamute", "spaniel", "retriever",
    "basset", "tabby", "calico", "kitten", "bobcat", "wildcat",
    "caracal",
    # Vögel
    "albatross", "blackbird", "canary", "cardinal", "cassowary",
    "chicken", "condor", "crane", "crow", "dove", "duck",
    "eagle", "egret", "emu", "falcon", "finch", "flamingo", "goose",
    "gull", "hawk", "heron", "hoopoe", "hummingbird", "ibis", "jackdaw",
    "kestrel", "kingfisher", "kiwi", "lark", "lorikeet", "macaw",
    "magpie", "mallard", "nightingale", "nutcracker", "osprey",
    "ostrich", "owl", "parakeet", "parrot", "partridge", "pelican",
    "penguin", "pheasant", "pigeon", "puffin", "quail", "raven",
    "robin", "sandpiper", "seagull", "sparrow", "starling", "stork",
    "swan", "toucan", "turkey", "vulture", "wagtail", "wren", "rook",
    "dodo", "tern", "gannet", "cormorant", "bittern", "spoonbill",
    "avocet", "lapwing", "plover", "curlew", "snipe", "coot",
    "moorhen", "grebe", "loon", "merganser", "eider", "lovebird",
    "kea", "kakapo", "owlet", "kite", "harrier", "buzzard", "merlin",
    "myna", "jay", "chaffinch", "goldfinch", "bullfinch", "siskin",
    "redpoll", "crossbill", "hawfinch", "linnet", "bunting", "skylark",
    "woodlark", "nightjar", "hornbill", "roadrunner", "budgie",
    "galah", "auk", "razorbill", "guillemot", "turnstone",
    "sanderling", "dunlin", "pintail", "cygnet", "gander", "duckling",
    "hen", "rooster", "grouse", "ptarmigan", "guineafowl", "rhea",
    "moa",
    # Lurche & Kriechtiere
    "alligator", "boa", "chameleon", "cobra", "crocodile", "gecko",
    "iguana", "lizard", "newt", "python", "rattlesnake", "salamander",
    "snake", "terrapin", "toad", "tortoise", "turtle", "viper", "frog",
    "bullfrog", "axolotl", "tadpole", "skink",
    # Fische & Meer
    "anchovy", "angelfish", "barracuda", "bass", "carp", "catfish",
    "cod", "crab", "crayfish", "cuttlefish", "dogfish", "eel",
    "flounder", "goldfish", "haddock", "halibut", "herring",
    "jellyfish", "krill", "lobster", "mackerel", "marlin", "minnow",
    "mussel", "octopus", "oyster", "perch", "pike", "piranha",
    "pufferfish", "salmon", "sardine", "scallop", "seahorse", "shark",
    "shrimp", "snail", "sole", "squid", "starfish", "stingray",
    "swordfish", "tilapia", "trout", "tuna", "abalone", "clownfish",
    "lionfish", "moray", "gar", "guppy", "tetra", "ray", "manta",
    "sturgeon", "lamprey", "blobfish", "anglerfish", "stonefish",
    "parrotfish", "wrasse", "goby", "blenny", "sailfish", "grayling",
    "bream", "tench", "koi", "loach", "pipefish", "stickleback",
    "rockfish", "monkfish", "flatfish", "turbot", "plaice", "limpet",
    "periwinkle", "cowrie", "nautilus", "prawn", "barnacle",
    "anemone", "sponge", "conch",
    # Insekten, Spinnen & Co
    "ant", "bee", "beetle", "butterfly", "cicada", "cricket",
    "dragonfly", "firefly", "flea", "fly", "gnat", "grasshopper",
    "hornet", "ladybug", "ladybird", "locust", "mantis", "millipede",
    "mosquito", "moth", "scorpion", "spider", "tarantula", "termite",
    "tick", "wasp", "weevil", "worm", "centipede", "caterpillar",
    "larva", "aphid", "damselfly", "mayfly", "stonefly", "caddisfly",
    "lacewing", "antlion", "glowworm", "scarab", "earwig",
    "silverfish", "springtail", "pillbug", "woodlouse", "earthworm",
    "flatworm", "lugworm", "mite", "midge", "horsefly", "hoverfly",
    "housefly", "bumblebee", "honeybee",
    # Fabeltiere (kindersicher, keine Humanoiden)
    "dragon", "griffin", "phoenix", "unicorn", "pegasus", "kraken",
    "yeti", "hydra", "chimera", "kelpie",
)

# --- Wächter-Listen (Regressions-Schutz, nicht die Kuratierung) ---------------
# Substrings: nur unmissverständliche Stämme (Wort-Level fängt den Rest).
DENY_SUBSTRINGS = (
    "fuck", "shit", "cunt", "pussy", "penis", "vagina", "nigg", "fag",
    "rape", "incest", "slut", "whore", "porn", "nazi", "hitler", "pedo",
    "kkk", "cuck", "dick", "cock", "pecker", "twat", "wank", "cum",
    "phall", "clit", "anus", "anal", "scrot", "testicl", "orgasm",
    "erot", "hentai", "libido", "genit", "pubic", "feces", "urin",
    "fecal", "spunk", "smeg",
)
DENY_WORDS = frozenset("""
sex sexy sexual gay lesbian queer homo tranny shemale bisexual transgender
ass arse asshole bitch bastard bastards bollock prick knob bellend muff
poon punani cooch beaver clam swallow tit tits boob boobs nut nuts negro
coo coon darkie darky redskin redskins savage primitive tribal racist
fascist slut whore prostitute hooker hookers pimp killer murder murderer
murdered suicide suicidal terrorist jihad crusade infidel kafir zionist
jew jews jewish christian christians muslim muslims islam islamic
catholic catholicism protestant hindu hinduism buddhist buddhism satan
satanic satanist devil demonic demon demons hell damned damn god gods
jesus allah yahweh mohammed muhammad buddha priest priests nun nuns monk
monks rabbi imam church churches mosque mosques temple temples synagogue
altar shrine crucifix bible quran koran torah scripture prayer pray
worship sacrament communion baptism funeral funerals coffin casket corpse
cadaver grave graves graveyard cemetery tombs tomb morgue autopsy death
dead died dying deceased homicide manslaughter genocide holocaust
massacre slaughter war warfare battlefield trench combat soldier soldiers
army navies navy military weapon weapons gun guns rifle pistol revolver
shotgun cannon missile rocket bomb bomber bombs grenade grenades mines
mine explosive tnt dynamite napalm nuke nuclear atomic chemical
biological poison poisoned toxic venom cyanide arsenic drug drugs cocaine
heroin morphine opium meth crack lsd ecstasy viagra levitra cialis
steroid steroids overdose addict addiction alcohol vodka whiskey whisky
rum gin tequila beer wine booze cigarette cigarettes tobacco nicotine
cigar cigars drunk drunken stoned horny naked nude topless bottomless
erection erect lust lustful kinky fetish bdsm bondage dildo vibrator
semen sperm breast breasts nipple bra panties lingerie condom
contraceptive abortion miscarriage fetus embryo pregnant pregnancy
period menstrual rapist molest molester pedophile paedophile
bestiality zoophilia necrophilia prostitution brothel stripper strip
porno pornography nigger nigga spic spics chink chinks gook gooks wetback
wetbacks dyke dykes poofter poof retard retarded crippled cripple spastic
spaz midget dwarfs dwarf slave slaves slavery plantation plantations
ghetto ghettos slum slums prison prisons jail jails asylum asylums
hospital hospitals brothels whorehouse
""".split())

WORD_RE = re.compile(r"[a-z]{3,11}")
SLUG_RE = re.compile(r"[a-z]{3,11}(?:-[a-z]{3,11}){2}")

# 1.75.2: Slugs aus den Listen werden bis zu 35 Zeichen lang — pic-Galerien
# (pics._GID) und Dir-Namen erlauben aber hoechstens 32. Eine Galerie mit
# einer 33-Zeichen-Id existierte auf Platte und war unerreichbar (CI-Flake
# 16.12.: "gallery not found"). new_id verwirft laengere Kandidaten; das
# sind 0,0064 % aller Triples — kein messbarer Entropie-Verlust.
MAX_LEN = 32
LEGACY_HEX_RE = re.compile(r"[0-9a-f]{16}")
MAX_TRIES = 64
LISTS = (("adjectives", ADJECTIVES), ("scenes", SCENES), ("animals", ANIMALS))


def _self_check():
    """Wirft bei verletzter Invariante — der Server startet dann nicht
    (bewusst: eine kaputte Liste darf keine kaputten URLs erzeugen)."""
    seen = {}
    for lname, words in LISTS:
        for w in words:
            if not WORD_RE.fullmatch(w):
                raise RuntimeError(f"slugid.{lname}: {w!r} nicht ^[a-z]{{3,11}}$")
            if w in seen:
                raise RuntimeError(f"slugid: {w!r} doppelt ({seen[w]} + {lname})")
            seen[w] = lname
            if w in DENY_WORDS or any(d in w for d in DENY_SUBSTRINGS):
                raise RuntimeError(f"slugid: {w!r} steht auf der Denylist")
        if len(words) < 128:
            raise RuntimeError(f"slugid.{lname}: nur {len(words)} Wörter (min 128)")


_self_check()


def bits():
    """Entropie einer Slug-ID in bit (log2(|adj|·|scene|·|animal|))."""
    a, s, n = (len(w) for _, w in LISTS)
    import math
    return math.log2(a * s * n)


def new_id(exists=None, slug=True):
    """Neue Objekt-ID. slug=True: adjektiv-ort-tier (Default); slug=False:
    hex-16 (Agents ohne Opt-in). exists(sid) -> True heißt belegt, dann
    wird neu gewürfelt; nach MAX_TRIES Fallback hex — scheitert nie hart.
    1.75.2: ein Slug länger als MAX_LEN (32) wird nie zurückgegeben — jedes
    Verbraucher-Regex (pics-Galerie-Id, Dir-Name) hält das aus."""
    rng = secrets.SystemRandom()
    for _ in range(MAX_TRIES):
        if slug:
            sid = "-".join((rng.choice(ADJECTIVES), rng.choice(SCENES),
                            rng.choice(ANIMALS)))
            if len(sid) > MAX_LEN:
                continue            # zu lang für Galerie-Ids/Dir-Namen: neu würfeln
        else:
            sid = secrets.token_hex(8)
        if exists is None or not exists(sid):
            return sid
    return secrets.token_hex(8)


def is_slug(s):
    """True wenn s wie eine generierte Slug-ID aussieht (wort-wort-wort,
    3–11 a-z je Wort — deckt 1.67.0-Wörterbuch-Slugs mit ab)."""
    return bool(s) and bool(SLUG_RE.fullmatch(s))


def is_opaque_id(s):
    """True für generierte Objekt-IDs: hex-16 (vor 1.67.0 erzeugt) oder
    slug (1.67.0+). Objekte laufen bis zu 14 d nach einem Release weiter."""
    if not s:
        return False
    return bool(LEGACY_HEX_RE.fullmatch(s)) or is_slug(s)
