# Paper Mario: Sticker Star українською 🇺🇦

**Український переклад Paper Mario: Sticker Star для Nintendo 3DS.** Перекладено всю гру: сюжет і діалоги
шести світів, містечко Декальбург, меню, бій і бойове колесо, альбом, довідку й музей наліпок (з усіма жартами
в описах), вікторину Сніфіта, газети, пісні й посади в титрах. Кирилиці в грі немає, тож усю абетку зі
справжніми **і ї є ґ ʼ** домальовано в її рукописний шрифт в обох розмірах, а 50 текстур із написами
(«БИТВА!», «КЛАС!», «СВЯТО НАЛІПОК», підказки дій, бульбашки, меню файлів) перемальовано в стилі оригіналу.

**Ставиться як патч Luma.** Файли перекладу кладуться на SD-карту, а гра й консоль лишаються як були. Видалили
теку — гра знову така, як була. Збереження не зачіпаються.

**Незалежний від [3DS UA](https://github.com/BolgarMaxym97/3ds-ua).** Українізатор гри ставиться і з
українізатором системи, і без нього, у будь-якому порядку — вони не заважають один одному.

[Українською](#що-потрібно) · [In English](#in-english)

---

<table>
<tr>
<td><img src="assets/pictures/intro-sticker-fest.png" width="250" alt="Вступ: «Кхм! Наша історія починається одного вечора під час свята…»"></td>
<td><img src="assets/pictures/intro-comet.png" width="250" alt="Вступ: «Цієї особливої ночі з-за небокраю падає Наліпкова комета.»"></td>
<td><img src="assets/pictures/kersti-call.png" width="250" alt="Керсті: «Гей, ти! Ходи-но сюди на хвилинку.»"></td>
</tr>
</table>

<img src="assets/pictures/texture-lg_eff_btl_fight.png" width="520" alt="Текстура FIGHT! і перемальована БИТВА!">
<img src="assets/pictures/texture-lg_map_festa.png" width="520" alt="Текстура STICKER FEST і перемальоване СВЯТО НАЛІПОК">

## Що потрібно

- Nintendo 3DS / 3DS XL / 2DS / New 3DS / New 3DS XL / New 2DS XL з **Luma3DS** — перевірено на 13.4, краще
  найновіша. Немає Luma3DS? Спершу пройдіть [3ds.hacks.guide](https://3ds.hacks.guide/).
- **Paper Mario: Sticker Star європейського (EUR) регіону**, Title ID `00040000000A5F00` — картридж чи цифрова
  версія. Інші регіони не підтримуються.
- У налаштуваннях Luma увімкнено **«Enable game patching»**: тримайте `SELECT` під час увімкнення консолі,
  позначте пункт і збережіть кнопкою `START`.

## Встановлення

1. Візьміть архів `3ds-ua-paper-mario-sticker-star-eur-<версія>.zip` з [Releases](../../releases).
2. Вставте SD-карту консолі в комп'ютер. На ній уже є тека `luma` з налаштуваннями Luma, а часто й з іншими
   модами та українізатором системи. **Не замінюйте її теку `luma` текою з архіву** — інакше все це зітреться.

   Копіюйте лише теку гри `00040000000A5F00` з `luma/titles/` архіву в `luma/titles/` на SD-карті. Немає на
   карті теки `titles` — створіть її в `luma`.

   ```
   SD-карта/
   └── luma/                  ← уже є, не чіпайте
       ├── config.ini         ← налаштування Luma
       └── titles/            ← створіть, якщо немає
           ├── …              ← інші моди лишаються
           └── 00040000000A5F00/   ← скопіюйте лише цю теку з архіву
   ```

   Якщо тека `00040000000A5F00` на карті вже є — там інший мод для цієї гри або попередня версія
   українізатора. Попередню версію видаліть, інший мод перенесіть в інше місце, перш ніж копіювати.
   **Оновлюєтеся з 1.0.0 вручну — спершу видаліть стару теку:** її `romfs` разом із новим `code.ips`
   не дасть грі запуститися.
3. Поверніть карту в консоль і запустіть гру.

Мову консолі міняти не треба: гра сама вмикається українською (замість англійської).

## Видалення

Видаліть теку `luma/titles/00040000000A5F00` на SD-карті.

## Важливо знати

- **Електронний довідник гри не перекладено.** Його показує окремий системний переглядач, до якого патч гри не
  дістає.
- **Логотип «PAPER MARIO Sticker Star», копірайт на титулі, стрічки «BOWSER», цифри й значки та імена в титрах**
  лишаються англійською; посади в титрах перекладено. Титри видно лише після проходження гри.
- До Маріо всі звертаються на «ти». Kersti — **Керсті**, Decalburg — **Декальбург**, HP — **ОЗ**,
  Things — **Штуки**, Battle Spinner — **бойове колесо**, Shiny / Flashy — **Блискучий / Сяйний**;
  решта термінів — у [`src/glossary.json`](src/glossary.json).
- Каламбури й загадки перекладено не дослівно, а так, щоб жарт працював українською, а загадку можна було
  розгадати.

## Як це працює

Рушій Intelligent Systems тримає текст у звичайних MSBT, а шрифти й текстури — у файлах, стиснутих BLZ. Патч
замінює (файли лежать у теці `ua/`):

- `messages/EU_English/*.msbt` — увесь текст гри, українською на місці англійської;
- `Font/pop_120px.bcfnz`, `pop_240px.bcfnz` — шрифти BCFNT з кирилицею. У меншому шрифті місця на листі
  гліфів немає, тож кілька літер займають клітинки символів, яких в англійському тексті немає (`¤ ¦ ¯ ¸ Þ þ`),
  а літери, однакові з латиницею (А, В, Е, К, М, Н, О, Р, С, Т, Х, І…), беруть латинські гліфи;
- `Lang/EUR_en.bin` + `EUR_en_info.bin` — пакет текстур із написами (CGFX), перемальованих під кирилицю;
- `Effect/main/EUR_en.bctez` — текстури підказок дій і бульбашок;
- `locale.txt` змушує гру завжди вибирати англійську мову, на місці якої тепер українська.

**Чому `ua/` і `code.ips`, а не тека `romfs` для LayeredFS Luma.** З текою `romfs` Luma перед **кожним** файлом,
який відкриває гра, спершу шукає його на SD-карті, і на Old 3DS кожне завантаження стає довшим — навіть коли в
`romfs` лежить один незмінений файл (так було в українізаторах Kirby: Planet Robobot і Zelda: A Link Between
Worlds). `code.ips` (`src/codepatch/redirect.s`) ставить у гру власну підміну: на SD-карті шукаються лише ті
файли, які замінює патч (перелік хешів їхніх шляхів вшито в `code.ips`), а решту гра відкриває напряму, як без
патча. Luma застосовує `code.ips` за тим самим перемикачем «Enable game patching». `code.ips` прив'язаний до
коду гри EUR без оновлень; `tools/codepatch.py` перевіряє адреси.

## Збірка з джерел

Потрібні Python 3.11+ і **власний** розшифрований дамп гри EUR (наприклад, через GodMode9) у
`work/00040000000A5F00/`: `romfs/`, `exheader.bin` і `code.bin`. Оригінальних текстів і файлів гри в
репозиторії немає: їх беруть лише з вашого дампу, а в патч потрапляють тільки змінені файли.

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/python tools/extract.py          # оригінали EN/FR/DE/ES/IT для перекладу → work/strings/
.venv/bin/python tools/check_formats.py    # round-trip усіх форматів на вашому дампі
.venv/bin/python tools/validate.py         # теги, гліфи, ширина рядків у пікселях, переноси, русизми
.venv/bin/python tools/build.py            # → dist/eur/luma/titles/00040000000A5F00/
.venv/bin/python tools/package.py          # validate + build + zip релізу → dist/
```

| Файл | Що робить |
|---|---|
| `src/strings/*.json` | переклад тексту гри `{мітка: текст}`, по файлу на кожен MSBT |
| `src/glossary.json` | узгоджені терміни й правила |
| `src/glyphs/` | домальована кирилиця для двох шрифтів гри |
| `src/textures/` | перемальовані текстури з написами; `fonts/` — шрифти OFL для деяких написів |
| `src/limits.json` | межі ширини, перевірені на екрані |
| `tools/extract.py` | додає нові мітки в `src/strings/`, оригінали кладе в `work/strings/` |
| `tools/glyphs.py` | малює кирилицю штрихами з параметрів шрифту гри |
| `tools/textures.py`, `stickerfont.py` | перемальовують написи на текстурах у стилі гри |
| `tools/validate.py` | перевіряє теги, гліфи, ширину рядків у пікселях, кількість рядків і переноси |
| `src/codepatch/redirect.s` | підміна файлів у коді гри: SD-карта лише для файлів патча (таблиця хешів шляхів) |
| `tools/codepatch.py` | збирає `redirect.s` у `code.ips` (потрібен clang з Xcode) |
| `tools/build.py` | збирає патч у `dist/eur/` |
| `tools/package.py` | перевіряє, збирає й пакує архів релізу (`src/release/README.txt` усередині) та zip для 3DS UA Hub |
| `tools/msbt.py`, `bcfnt.py`, `blz.py`, `cgfx.py`, `langpack.py` | формати гри (читання й запис) |
| `tools/emu/` | перевірка на екрані в емуляторі Azahar (TAS-рух + скріншоти) |
| `tools/dev/` | допоміжні скрипти для перекладу |

Помітили помилку чи невдалий переклад? [Створіть issue](../../issues).

---

## In English

**Ukrainian translation of Paper Mario: Sticker Star for the Nintendo 3DS**, shipped as a Luma3DS game patch
(`code.ips` plus the replaced files in `ua/`): the whole game — the story and dialogue of all six worlds, Decalburg, menus, battles and the Battle
Spinner, the album, the sticker help and museum (jokes included), the Snifit quiz show, newspapers, songs and
the job titles in the credits. The game has no Cyrillic, so the whole Ukrainian alphabet, with real
`і ї є ґ ʼ`, is drawn into both sizes of its handwritten font, and 50 textures with lettering are redrawn in
the original style. Puns and riddles are adapted so that they work (and can be solved) in Ukrainian. Nothing
on the console is modified; deleting the folder restores the original game, and saves are untouched. It is
independent from [3DS UA](https://github.com/BolgarMaxym97/3ds-ua), the system translation: install either,
both, in any order.

**Requirements:** any 3DS/2DS model with Luma3DS (tested on 13.4) and *Enable game patching* turned on; the
**EUR** version of the game (`00040000000A5F00`), cartridge or digital. The patch takes the English language
slot.

**Install:** download the archive from [Releases](../../releases) and copy **only the `00040000000A5F00`
folder** from the archive's `luma/titles/` into `luma/titles/` on the SD card (create `titles` if it is
missing). Do not replace the SD card's `luma` folder with the archive's one — that wipes the Luma settings and
any other mods. **Updating from 1.0.0 by hand:** delete the old folder first — its `romfs` next to the new
`code.ips` keeps the game from starting. **Uninstall:** delete `luma/titles/00040000000A5F00`.

Why `code.ips` and not a LayeredFS `romfs` folder: with one, Luma looks for every file the game opens on the SD
card first, which slows every load on Old 3DS. The patch's own hook (`src/codepatch/redirect.s`) checks the SD
card only for the files it replaces (a table of their path hashes).

The electronic manual is not translated; the logo, the title-screen copyright, the BOWSER tapes, digits,
icons and the names in the credits stay in English. Building from source needs your own decrypted EUR dump in
`work/00040000000A5F00/` (`romfs/`, `exheader.bin`, `code.bin`) — see the commands above. No game files are
included in this repository.

## Ліцензія

Код — [MIT](LICENSE). Шрифти в `src/textures/fonts/` — SIL Open Font License (файли `OFL-*.txt` поруч).
Paper Mario, Nintendo 3DS та пов'язані назви належать Nintendo. Це неофіційний фанатський проєкт, не
пов'язаний з Nintendo.
