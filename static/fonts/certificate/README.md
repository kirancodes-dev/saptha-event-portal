# Certificate fonts

Noto Sans, Noto Sans Kannada and Noto Sans Devanagari (regular and bold, static
TrueType), from https://github.com/notofonts/notofonts.github.io (`fonts/*/hinted/ttf`),
fetched 2026-10-19. SIL Open Font License 1.1 (`OFL.txt`).

`certificate_pdf.py` draws certificates with them: Latin text in Noto Sans,
Kannada and Devanagari runs in their own font, shaped with HarfBuzz
(`uharfbuzz`) so conjuncts and vowel signs join correctly (UPG-123).

## Fonts a box of the organiser's own design can use (UPG-330)

From Google Fonts (https://github.com/google/fonts, `ofl/*`), fetched 2026-11-20,
each under the SIL Open Font License 1.1 (its own copy in `licenses/`):

| Key | Files | Note |
|---|---|---|
| poppins | Poppins-Regular/Bold.ttf | static files as published |
| montserrat | Montserrat-Regular/Bold.ttf | static instances (wght 400/700) of the variable font |
| playfair | PlayfairDisplay-Regular/Bold.ttf | static instances of the variable font |
| cinzel | Cinzel-Regular/Bold.ttf | static instances of the variable font |
| tinos | Tinos-Regular/Bold.ttf | metric-compatible with Times New Roman |
| greatvibes | GreatVibes-Regular.ttf | script; no bold |
| dancing | DancingScript-Regular/Bold.ttf | static instances of the variable font |

Added 2026-12-24 for the certificate studio (UPG-800), copied from tools already on
the developer's computer (JetBrains Runtime 17.0.14, Flutter's `material_fonts` and
`txt/third_party/fonts`), each with its licence in `licenses/`:

| Key | Files | Licence |
|---|---|---|
| condensed | RobotoCondensed-Regular/Bold.ttf | Apache License 2.0 |
| jetbrains | JetBrainsMono-Regular/Bold.ttf | SIL Open Font License 1.1 |
| homemade | HomemadeApple.ttf; no bold | Apache License 2.0 |

## A hundred more (UPG-817)

From the official Google Fonts repository (https://github.com/google/fonts, commit
`ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9`), fetched 2026-12-25. Each is free to use,
to embed and to share, also in paid work; its licence is in `licenses/`. Their keys,
groups and search words are in `certificate_fonts.py`.

- "Fewer letters": letters of other scripts and Latin ligatures, which the studio
  doesn't use, were left out with `fonttools subset`, so a phone loads less. Only
  done to fonts whose licence reserves no name.
- Fonts with a reserved name are unchanged: as published, or the static file that
  Google Fonts serves (fonts.gstatic.com).

| Name | Key | Files | Licence | Note |
|---|---|---|---|---|
| Cormorant Garamond | cormorant | CormorantGaramond-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| EB Garamond | garamond | EBGaramond-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Lora | lora | Lora-Regular/Bold.ttf | OFL 1.1 | static files as Google Fonts serves them |
| Merriweather | merriweather | Merriweather-Regular/Bold.ttf | OFL 1.1 | static files as Google Fonts serves them |
| Libre Baskerville | baskerville | LibreBaskerville-Regular/Bold.ttf | OFL 1.1 | static files as Google Fonts serves them |
| Bodoni Moda | bodoni | BodoniModa-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Cinzel Decorative | cinzeldeco | CinzelDecorative-Regular/Bold.ttf | OFL 1.1 | as published |
| Marcellus | marcellus | Marcellus-Regular.ttf | OFL 1.1 | as published |
| Forum | forum | Forum-Regular.ttf | OFL 1.1 | static files as Google Fonts serves them |
| Abril Fatface | abril | AbrilFatface-Regular.ttf | OFL 1.1 | as published |
| DM Serif Display | dmserif | DMSerifDisplay-Regular.ttf | OFL 1.1 | as published |
| Yeseva One | yeseva | YesevaOne-Regular.ttf | OFL 1.1 | as published |
| Prata | prata | Prata-Regular.ttf | OFL 1.1 | fewer letters |
| Philosopher | philosopher | Philosopher-Regular/Bold.ttf | OFL 1.1 | fewer letters |
| Old Standard TT | oldstandard | OldStandardTT-Regular/Bold.ttf | OFL 1.1 | fewer letters |
| Italiana | italiana | Italiana-Regular.ttf | OFL 1.1 | as published |
| Cormorant SC | cormorantsc | CormorantSC-Regular/Bold.ttf | OFL 1.1 | fewer letters |
| Tenor Sans | tenor | TenorSans-Regular.ttf | OFL 1.1 | as published |
| Poiret One | poiret | PoiretOne-Regular.ttf | OFL 1.1 | fewer letters |
| Rozha One | rozha | RozhaOne-Regular.ttf | OFL 1.1 | fewer letters |
| Arimo | arimo | Arimo-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Lato | lato | Lato-Regular/Bold.ttf | OFL 1.1 | static files as Google Fonts serves them |
| Open Sans | opensans | OpenSans-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Roboto | roboto | Roboto-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Raleway | raleway | Raleway-Regular/Bold.ttf | OFL 1.1 | static files as Google Fonts serves them |
| Nunito | nunito | Nunito-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Work Sans | worksans | WorkSans-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Jost | jost | Jost-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Josefin Sans | josefin | JosefinSans-Regular/Bold.ttf | OFL 1.1 | static files as Google Fonts serves them |
| Quicksand | quicksand | Quicksand-Regular/Bold.ttf | OFL 1.1 | static files as Google Fonts serves them |
| Outfit | outfit | Outfit-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| DM Sans | dmsans | DMSans-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Comfortaa | comfortaa | Comfortaa-Regular/Bold.ttf | OFL 1.1 | static files as Google Fonts serves them |
| Oswald | oswald | Oswald-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Bebas Neue | bebas | BebasNeue-Regular.ttf | OFL 1.1 | fewer letters |
| Anton | anton | Anton-Regular.ttf | OFL 1.1 | fewer letters |
| Archivo Black | archivoblack | ArchivoBlack-Regular.ttf | OFL 1.1 | fewer letters |
| Teko | teko | Teko-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Righteous | righteous | Righteous-Regular.ttf | OFL 1.1 | as published |
| Bungee | bungee | Bungee-Regular.ttf | OFL 1.1 | fewer letters |
| Alfa Slab One | alfaslab | AlfaSlabOne-Regular.ttf | OFL 1.1 | as published |
| Black Ops One | blackops | BlackOpsOne-Regular.ttf | OFL 1.1 | fewer letters |
| Russo One | russo | RussoOne-Regular.ttf | OFL 1.1 | as published |
| Staatliches | staatliches | Staatliches-Regular.ttf | OFL 1.1 | fewer letters |
| Limelight | limelight | Limelight-Regular.ttf | OFL 1.1 | as published |
| Monoton | monoton | Monoton-Regular.ttf | OFL 1.1 | as published |
| Rye | rye | Rye-Regular.ttf | OFL 1.1 | as published |
| Barlow Condensed | barlow | BarlowCondensed-Regular/Bold.ttf | OFL 1.1 | fewer letters |
| Pinyon Script | pinyon | PinyonScript-Regular.ttf | OFL 1.1 | fewer letters |
| Alex Brush | alexbrush | AlexBrush-Regular.ttf | OFL 1.1 | fewer letters |
| Allura | allura | Allura-Regular.ttf | OFL 1.1 | fewer letters |
| Parisienne | parisienne | Parisienne-Regular.ttf | OFL 1.1 | as published |
| Tangerine | tangerine | Tangerine-Regular/Bold.ttf | OFL 1.1 | fewer letters |
| Italianno | italianno | Italianno-Regular.ttf | OFL 1.1 | fewer letters |
| Sacramento | sacramento | Sacramento-Regular.ttf | OFL 1.1 | as published |
| Pacifico | pacifico | Pacifico-Regular.ttf | OFL 1.1 | fewer letters |
| Satisfy | satisfy | Satisfy-Regular.ttf | Apache 2.0 | as published |
| Kaushan Script | kaushan | KaushanScript-Regular.ttf | OFL 1.1 | as published |
| Lobster | lobster | Lobster-Regular.ttf | OFL 1.1 | static files as Google Fonts serves them |
| Caveat | caveat | Caveat-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Monsieur La Doulaise | monsieur | MonsieurLaDoulaise-Regular.ttf | OFL 1.1 | as published |
| Herr Von Muellerhoff | muellerhoff | HerrVonMuellerhoff-Regular.ttf | OFL 1.1 | as published |
| Mr Dafoe | mrdafoe | MrDafoe-Regular.ttf | OFL 1.1 | as published |
| Courgette | courgette | Courgette-Regular.ttf | OFL 1.1 | as published |
| Kalam | kalam | Kalam-Regular/Bold.ttf | OFL 1.1 | fewer letters |
| Permanent Marker | marker | PermanentMarker-Regular.ttf | Apache 2.0 | as published |
| Imperial Script | imperial | ImperialScript-Regular.ttf | OFL 1.1 | fewer letters |
| WindSong | windsong | WindSong-Regular.ttf | OFL 1.1 | fewer letters |
| Reenie Beanie | reenie | ReenieBeanie-Regular.ttf | OFL 1.1 | fewer letters |
| UnifrakturMaguntia | unifraktur | UnifrakturMaguntia-Regular.ttf | OFL 1.1 | as published |
| UnifrakturCook | unifrakturcook | UnifrakturCook-Regular.ttf | OFL 1.1 | as published |
| Pirata One | pirata | PirataOne-Regular.ttf | OFL 1.1 | as published |
| MedievalSharp | medieval | MedievalSharp-Regular.ttf | OFL 1.1 | as published |
| Uncial Antiqua | uncial | UncialAntiqua-Regular.ttf | OFL 1.1 | as published |
| Almendra | almendra | Almendra-Regular.ttf | OFL 1.1 | as published; its bold has no accents, so it is left out |
| IM Fell English | imfell | IMFellEnglish-Regular.ttf | OFL 1.1 | fewer letters |
| Orbitron | orbitron | Orbitron-Regular/Bold.ttf | OFL 1.1 | static files as Google Fonts serves them |
| Space Grotesk | spacegrotesk | SpaceGrotesk-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Space Mono | spacemono | SpaceMono-Regular/Bold.ttf | OFL 1.1 | fewer letters |
| Audiowide | audiowide | Audiowide-Regular.ttf | OFL 1.1 | as published |
| VT323 | vt323 | VT323-Regular.ttf | OFL 1.1 | fewer letters |
| Press Start 2P | pressstart | PressStart2P-Regular.ttf | OFL 1.1 | as published |
| Exo 2 | exo2 | Exo2-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Rajdhani | rajdhani | Rajdhani-Regular/Bold.ttf | OFL 1.1 | fewer letters |
| Chakra Petch | chakra | ChakraPetch-Regular/Bold.ttf | OFL 1.1 | fewer letters |
| Oxanium | oxanium | Oxanium-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Baloo Tamma 2 | balootamma | BalooTamma2-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Tiro Kannada | tirokannada | TiroKannada-Regular.ttf | OFL 1.1 | fewer letters |
| Noto Serif Kannada | serifkannada | NotoSerifKannada-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Anek Kannada | anekkannada | AnekKannada-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Akaya Kanadaka | akaya | AkayaKanadaka-Regular.ttf | OFL 1.1 | fewer letters |
| Hubballi | hubballi | Hubballi-Regular.ttf | OFL 1.1 | fewer letters |
| Benne | benne | Benne-Regular.ttf | OFL 1.1 | fewer letters |
| Baloo 2 | baloo | Baloo2-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Tiro Devanagari Hindi | tirohindi | TiroDevanagariHindi-Regular.ttf | OFL 1.1 | fewer letters |
| Yatra One | yatra | YatraOne-Regular.ttf | OFL 1.1 | fewer letters |
| Amita | amita | Amita-Regular/Bold.ttf | OFL 1.1 | fewer letters |
| Eczar | eczar | Eczar-Regular/Bold.ttf | OFL 1.1 | static instance; fewer letters |
| Modak | modak | Modak-Regular.ttf | OFL 1.1 | fewer letters |
| Mukta | mukta | Mukta-Regular/Bold.ttf | OFL 1.1 | fewer letters |

## How the static files were made

The variable fonts were made static with
`fonttools varLib.instancer <font> wght=400 --static --update-name-table`
(and `wght=700`); `--update-name-table` gives each file its own PostScript
name, which ReportLab needs to tell regular from bold. `FACES` in
`certificate_pdf.py` lists them all. An organiser can also upload their own
TrueType font for their event; that file is stored privately, not here.
