# dns-filtra-shkolla

DNS block lists in AdGuard Home syntax (`||domain^`), used by the school networks to block games during lessons.

Every UT1 category is available as `lists/ut1-<category>.txt`. The full table with sizes and AdGuard URLs is in [`lists/README.md`](lists/README.md). "adult" is left out: its 4.6M domains are too big for GitHub and for the routers.

The generated `lists/students/` subscriptions provide independently switchable game, social and AI controls for
the BGT1 student subnet. Always-on security, encrypted-DNS, VPN and proxy feeds remain separate from these modes.

The workflow `.github/workflows/perditeso.yml` refreshes all lists every night. If a download is empty or suddenly drops below half of yesterday's size, the previous list is kept.

- **BGT 1 (MikroTik + AdGuard Home):** AdGuard downloads the generated student subscriptions. The router switches
  each category independently according to lesson hours or the administrator's current override.
- **BGT 2 (UniFi):** UniFi cannot read a list URL. `scripts/unifi_sync.py` maintains the verified game, security,
  AI, VPN/DoH/proxy and small core-social Domain Lists. Social control combines UniFi App Blocking with the
  `BGT Sociale Domenet` fallback, using five Mon-Fri lesson policies. WhatsApp and Viber remain excluded. The sync
  needs the repository secrets `UNIFI_API_KEY` and `UNIFI_CONSOLE` and writes to UniFi only in the maintenance window.

## Source and license
The domains come from the UT1 blacklists of Université Toulouse Capitole (https://dsi.ut-capitole.fr/blacklists/), through the mirror https://github.com/olbat/ut1-blacklists. They are published under **CC BY-SA 4.0**, and this conversion is shared under the same license.
## Burimet Firewalla dhe F5 DevCentral

Procesi i natës lexon listën e chatbotëve të F5. Për katalogët e gjerë të mjeteve AI përdor domenet e klasifikuara si AI edhe nga Firewalla, edhe nga F5, krahas UT1, Nullgen dhe domeneve të dedikuara. Përjashtimet ruajnë platformat e përbashkëta të mësimit. Lista e veçantë `students/nsfw-ai.txt` zbatohet për nxënësit edhe kur lejohet kategoria e zakonshme AI.

Për VPN, proxy, DNS të koduar dhe pirateri, katalogu Firewalla të drejton te HaGeZi. Nënshkrimet shkarkohen një herë për secilën kategori. Nëse pasqyra nuk përgjigjet, procesi provon burimin origjinal. Për këto kategori përdoren vetëm adresat e verifikuara të burimit përkatës.
