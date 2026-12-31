#!/usr/bin/env python3
"""Keep the UniFi (BGT 2) blocking in sync with the lists of this repository.

- Games, only during lessons: Domain List "BGT Lojera UT1 #1" = the main browser-game sites only (UNIFI_GAMES)
  and one BLOCK policy per lesson block, "BGT Lojera UT1 #1 - Ora n". The big UT1 list is NOT sent to UniFi any
  more. The reported delay was not established as a list-size effect: the 14 Nov audit found differing
  event/reporting timestamps, and an isolated live policy test applied within a few seconds.
- Security, always: Domain List "BGT Siguria UT1" (UT1 ddos, dangerous_material, warez, tricheur) and
  the BLOCK policy "BGT Siguria UT1 - gjithmone". The other security categories come from the UniFi Content Filter.
- AI chatbots: Domain List "BGT AI UT1" and one BLOCK policy per lesson block, "BGT AI UT1 - Ora n",
  created switched off. The script never changes whether an existing policy is on or off, nor its schedule
  (the admin's modes blloko / lejo / orar are set by bgt-modi on the BGT 1 server).
- Social networks: the small, student-scoped core list is mirrored to "BGT Sociale Domenet" and follows
  the same five lesson windows as UniFi App Blocking. This provides a DNS-name fallback when DPI misses an app.

Creates what is missing and updates list members; objects with other names are never touched.
Needs UNIFI_API_KEY and UNIFI_CONSOLE (the console id used in the api.ui.com connector URL).
"""
from ai_hosts import AI_SERVICE_HOSTS
from pathlib import Path
from school_exchange import read_exchange

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo


def maintenance_window(now=None, allow_evening=False):
    """Automatic sync runs before 07:00. An approved manual run can also use the evening."""
    local = (now or datetime.now(ZoneInfo("Europe/Belgrade"))).astimezone(ZoneInfo("Europe/Belgrade"))
    return local.hour < 7 or (allow_evening and local.hour >= 17)


if __name__ == "__main__" and not maintenance_window(allow_evening="--allow-daytime" in sys.argv):
    print("SKIP UniFi: jashte orarit 00:00-07:00 te shkolles; listat e publikuara ruhen. "
          "Nje nderhyrje manuale e miratuar mund te kryhet pas ores 17:00.")
    sys.exit(2)

KEY = os.environ["UNIFI_API_KEY"].strip()
CONSOLE = os.environ["UNIFI_CONSOLE"].strip()
BASE = f"https://api.ui.com/v1/connector/consoles/{CONSOLE}/proxy/network"
LISTS = os.path.join(os.path.dirname(__file__), "..", "lists")

NETWORK_DEFAULT = "6a9eb8681371273baf74e21f"
ZONE_INTERNAL = "6a9f756351a32245e36b216b"
ZONE_EXTERNAL = "6a9f756351a32245e36b216c"
MAX_PER_LIST = 9000          # a single list of 10,000 was accepted, 33,652 was refused
MAX_GAME_LISTS = 5
MIN_GAME_DOMAINS = 1000      # a smaller games list means the download failed: change nothing
DAYS = ["mon", "tue", "wed", "thu", "fri"]
BLOCKS = [("Ora 1", "08:10", "09:20"), ("Ora 2", "09:29", "10:39"), ("Ora 3", "11:07", "12:17"),
          ("Ora 4", "12:26", "13:36"), ("Ora 5", "13:45", "14:55")]
ALWAYS = {"mode": "ALWAYS"}
# educational sites that stay reachable (the same exceptions as the AdGuard of BGT 1)
ALLOW = ["kahoot.com", "kahoot.it", "wordwall.net", "quizizz.com", "blooket.com", "scratch.mit.edu", "code.org",
         "chess.com", "lichess.org", "khanacademy.org", "typing.com", "geogebra.org", "duolingo.com",
         "learningapps.org", "liveworksheets.com", "play.google.com", "apps.apple.com"]
# shared hosting / big platforms: their IPs also serve Google, Microsoft 365, GitHub, AWS... (see shared())
SHARED_PLATFORMS = [
    "google.com", "google.co.uk", "googleusercontent.com", "googleapis.com", "gstatic.com", "blogspot.com",
    "blogger.com", "appspot.com", "withgoogle.com", "firebaseapp.com", "web.app", "youtube.com",
    "microsoft.com", "msn.com", "bing.com", "live.com", "office.com", "windows.com", "windows.net", "xbox.com",
    "azurewebsites.net", "azureedge.net", "skype.com", "apple.com", "icloud.com",
    "apple-dns.net", "icloud-content.com",   # iCloud itself; Private Relay is blocked by name in the Content Filter
    "amazonaws.com",
    "cloudfront.net", "akamaized.net", "akamaihd.net", "fastly.net", "github.io", "githubusercontent.com",
    "gitlab.io", "netlify.app", "vercel.app", "herokuapp.com", "pages.dev", "workers.dev", "wordpress.com",
    "weebly.com", "wixsite.com", "tumblr.com", "yahoo.com", "yahoo.co.jp", "aol.com", "facebook.com"]
# browser-game sites blocked in BGT 1 that are missing from UT1
EXTRA_GAMES = ["poki-gdn.com"]
# the main browser-game sites (the same fixed list as the BGT 1 router script) + Roblox
UNIFI_GAMES = ["poki.com", "poki-gdn.com", "crazygames.com", "y8.com", "friv.com", "miniclip.com", "kizi.com",
               "coolmathgames.com", "1v1.lol", "krunker.io", "agar.io", "slither.io", "armorgames.com",
               "kongregate.com", "silvergames.com", "lagged.com", "gamedistribution.com", "gamemonetize.com",
               "gamepix.com", "famobi.com", "itch.io", "addictinggames.com", "miniplay.com", "1001games.com",
               "roblox.com"]
EMPTY_LIST = "bosh.bgt-lojera.example"   # reserved name that never resolves
SECURITY_CATS = ["ddos", "dangerous_material", "warez", "tricheur"]


def api(method, path, body=None):
    if method.upper() not in {"GET", "HEAD"} and not maintenance_window(allow_evening="--allow-daytime" in sys.argv):
        sys.exit("Shkrimi ne UniFi u shty deri ne dritaren e lejuar.")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method,
                                 headers={"X-API-Key": KEY, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        sys.exit(f"{method} {path}: HTTP {e.code} {e.read()[:300]!r}")


def shared(d):
    """True for a site hosted on a big shared platform. UniFi blocks a domain list by the IPs the names
    resolve to, so blocking 1001juegos.blogspot.com blocks every Google IP behind it (Search, Docs...),
    and a *.live.com game page blocks Outlook/Office. Such names are left to AdGuard in BGT 1 (it blocks by
    name, without collateral) and are not sent to UniFi."""
    return any(d == p or d.endswith("." + p) for p in SHARED_PLATFORMS)


def read_list(category):
    path = os.path.join(LISTS, f"ut1-{category}.txt")
    doms = set()
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line.startswith("||") and line.endswith("^"):
            d = line[2:-1]
            if not any(d == a or d.endswith("." + a) for a in ALLOW) and not shared(d):
                doms.add(d)
    return doms


def policy_body(name, group_id, schedule, enabled):
    return {
        "name": name, "enabled": enabled, "action": "BLOCK", "protocol": "all", "ip_version": "BOTH",
        "connection_state_type": "ALL", "connection_states": [], "create_allow_respond": False, "logging": False,
        "match_ip_sec": False, "match_opposite_protocol": False, "icmp_typename": "ANY", "icmp_v6_typename": "ANY",
        "source": {"matching_target": "NETWORK", "network_ids": [NETWORK_DEFAULT], "zone_id": ZONE_INTERNAL,
                   "port_matching_type": "ANY", "match_opposite_networks": False, "match_opposite_ports": False,
                   "match_mac": False},
        "destination": {"matching_target": "WEB", "matching_target_type": "OBJECT", "web_group_id": group_id,
                        "zone_id": ZONE_EXTERNAL, "port_matching_type": "ANY", "match_opposite_ports": False},
        "schedule": schedule,
    }


def lesson(start, end):
    return {"mode": "EVERY_WEEK", "repeat_on_days": DAYS, "time_all_day": False,
            "time_range_start": start, "time_range_end": end}


class Sync:
    def __init__(self):
        self.groups = {g["name"]: g for g in api("GET", "/api/s/default/rest/firewallgroup")["data"]}
        self.policies = {p["name"]: p for p in api("GET", "/v2/api/site/default/firewall-policies")}
        self.created = 0
        self.expected_groups = {}
        self.expected_policies = {}

    def group(self, name, members):
        self.expected_groups[name] = set(members)
        body = {"name": name, "group_type": "domain-group", "group_members": members}
        g = self.groups.get(name)
        if g is None:
            gid = api("POST", "/api/s/default/rest/firewallgroup", body)["data"][0]["_id"]
            print(f"{name}: krijuar me {len(members)} domene")
            return gid
        if sorted(g.get("group_members", [])) != members:
            api("PUT", f"/api/s/default/rest/firewallgroup/{g['_id']}", body)
            print(f"{name}: perditesuar, {len(members)} domene")
        else:
            print(f"{name}: pa ndryshim ({len(members)} domene)")
        return g["_id"]

    def verify(self):
        groups = {g["name"]: set(g["group_members"]) for g in api("GET", "/api/s/default/rest/firewallgroup")["data"]}
        policies = {p["name"]: p for p in api("GET", "/v2/api/site/default/firewall-policies")}
        for name, expected in self.expected_groups.items():
            if groups.get(name) != expected:
                raise RuntimeError(f"Membership mismatch: {name}")
        for name, (gid, enabled, timing) in self.expected_policies.items():
            p = policies.get(name, {})
            if (p.get("action") != "BLOCK" or p.get("destination", {}).get("web_group_id") != gid
                    or p.get("enabled") != enabled or any((p.get("schedule") or {}).get(k) != v for k, v in (timing or {}).items())
                    or p.get("source", {}).get("network_ids") != [NETWORK_DEFAULT]):
                raise RuntimeError(f"Policy mismatch: {name}")

    def policy(self, name, gid, schedule, enabled_when_new=True):
        p = self.policies.get(name)
        enabled = p.get("enabled", enabled_when_new) if p else enabled_when_new
        timing = p.get("schedule") if p else schedule
        self.expected_policies[name] = (gid, enabled, timing)
        if p is None:
            api("POST", "/v2/api/site/default/firewall-policies", policy_body(name, gid, schedule, enabled_when_new))
            self.created += 1
        elif p.get("destination", {}).get("web_group_id") != gid:
            # keep the current on/off state and schedule: the admin's modes (blloko = ALWAYS) must survive the sync
            body = dict(policy_body(name, gid, p.get("schedule") or schedule, p.get("enabled", enabled_when_new)),
                        _id=p["_id"])
            api("PUT", f"/v2/api/site/default/firewall-policies/{p['_id']}", body)
            print(f"{name}: lista u lidh perseri")


def ai_members():
    # The campus feed includes UT1. Missing/empty source files must never replace
    # the live group with only the supplemental service hosts.
    domains = read_merged("bgt-ai")
    if not domains:
        raise ValueError("Missing or empty bgt-ai feed")
    return sorted(domains | AI_SERVICE_HOSTS)


def read_merged(name):
    """A merged list built by build_lists.py (UT1 + other collections), minus the educational exceptions."""
    path = os.path.join(LISTS, f"{name}.txt")
    if not os.path.exists(path):
        return None
    doms = set()
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line.startswith("||") and line.endswith("^"):
            d = line[2:-1]
            if not any(d == a or d.endswith("." + a) for a in ALLOW) and not shared(d):
                doms.add(d)
    return doms


def read_student(category):
    """Read the small generated Students list without its AdGuard client modifier.

    UniFi cannot consume AdGuard syntax. Keep this fallback deliberately small: the full social list has
    tens of thousands of domains and is not suitable for five scheduled UDM policies.
    """
    path = os.path.join(LISTS, "students", f"{category}.txt")
    if not os.path.exists(path):
        raise ValueError(f"Missing Students list: {category}")
    domains = set()
    for raw in open(path, encoding="utf-8"):
        line = raw.strip()
        if not line.startswith("||") or "^" not in line:
            continue
        domain = line[2:].split("^", 1)[0].lower()
        if domain:
            domains.add(domain)
    if not 20 <= len(domains) <= 500:
        raise ValueError(f"Unsafe Students {category} list size: {len(domains)}")
    return domains


def current_social_mode(policies):
    """Infer the admin's current social mode from the existing Snapchat fallback family."""
    rows = [p for p in policies.values() if p.get("name", "").startswith("BGT Sociale Snapchat Web - Ora ")]
    if len(rows) != len(BLOCKS):
        raise ValueError("Incomplete social reference policy family")
    if all(not p.get("enabled") for p in rows):
        return "lejo"
    if any(p.get("enabled") and (p.get("schedule") or {}).get("mode") == "ALWAYS" for p in rows):
        return "blloko"
    if all(p.get("enabled") and (p.get("schedule") or {}).get("mode") == "EVERY_WEEK" for p in rows):
        return "orar"
    raise ValueError("Contradictory social reference policy state")


def resolve_ids():
    """UniFi Network 11 changed every id to a UUID: look the student network and the zones up by name
    instead of trusting the constants (which stay only as a fallback)."""
    global NETWORK_DEFAULT, ZONE_INTERNAL, ZONE_EXTERNAL
    nets = {n.get("name"): n["_id"] for n in api("GET", "/api/s/default/rest/networkconf")["data"]}
    NETWORK_DEFAULT = nets.get("VLAN-Students", NETWORK_DEFAULT)
    for p in api("GET", "/v2/api/site/default/firewall-policies"):
        if p.get("name", "").startswith("BGT Lojera UT1 #1 - "):
            ZONE_INTERNAL = p.get("source", {}).get("zone_id", ZONE_INTERNAL)
            ZONE_EXTERNAL = p.get("destination", {}).get("zone_id", ZONE_EXTERNAL)
            break
    print(f"id: rrjeti {NETWORK_DEFAULT}, zonat {ZONE_INTERNAL} -> {ZONE_EXTERNAL}")


VPN_GROUP = "BGT VPN domene"
VPN_SHARED_HOSTING = (
    "azure.com", "cloudflare.com", "github.com", "amazon.com", "cdn77.org",
    "digitaloceanspaces.com", "onrender.com", "railway.app", "duckdns.org",
    "no-ip.org", "ddns.net", "dynu.net", "ovh.net", "linode.com",
)


def vpn_sources():
    vpn = read_list("vpn")
    doh = read_list("doh")
    hagezi = read_merged("bgt-hagezi-vpn-proxy") or set()
    residential = read_list("residential-proxies")
    confirmed = read_merged("bgt-proxy-confirmed") or set()
    if len(confirmed) < 40:
        raise ValueError("Missing confirmed proxy feed")
    if len(vpn) < 3000 or len(doh) < 1000 or len(hagezi) < 8000:
        raise ValueError("Incomplete VPN feeds; preserve live UniFi groups")

    def safe(domain):
        return not shared(domain) and not any(
            domain == base or domain.endswith("." + base)
            for base in (*ALLOW, *VPN_SHARED_HOSTING)
        )

    return {name: {d for d in domains if safe(d)}
            for name, domains in (("UT1 VPN", vpn), ("UT1 DoH", doh), ("UT1 residential proxies", residential), ("HaGeZi", hagezi), ("UT1 + ShadowWhisperer", confirmed))}


def sync_vpn(sync, sources):
    members = sorted(set().union(*sources.values()))
    for i in range(0, len(members), MAX_PER_LIST):
        name = f"{VPN_GROUP} {i // MAX_PER_LIST + 1:02d}"
        gid = sync.group(name, members[i:i + MAX_PER_LIST])
        sync.policy(name + " - gjithmone", gid, ALWAYS)
    for name in sync.groups:
        if name.startswith(VPN_GROUP + " ") and name.rsplit(" ", 1)[-1].isdigit():
            if int(name.rsplit(" ", 1)[-1]) > (len(members) + MAX_PER_LIST - 1) // MAX_PER_LIST:
                sync.group(name, [EMPTY_LIST])
    print(f"VPN + DNS i enkriptuar: {len(members)} domene unike ({ {k: len(v) for k, v in sources.items()} })")


def main():
    resolve_ids()
    # Keep UniFi's game list small. Large lists were previously suspected of delayed enforcement,
    # but that cause is unproven; the 14 Nov audit distinguished delayed event reporting from enforcement.
    # App Blocking and game-port rules complement these domains. The complete DNS list stays in AdGuard;
    # it still consumes resources and its performance must be measured under school load.
    learned_games = read_merged("bgt-mesuar-lojera") or set()
    games = sorted(set(UNIFI_GAMES) | set(sorted(learned_games)[:200]))
    s = Sync()
    gid = s.group("BGT Lojera UT1 #1", games)
    for ora, start, end in BLOCKS:
        s.policy(f"BGT Lojera UT1 #1 - {ora}", gid, lesson(start, end))
    for k in range(2, MAX_GAME_LISTS + 1):          # old big lists: emptied (UniFi refuses an empty group)
        if f"BGT Lojera UT1 #{k}" in s.groups:
            s.group(f"BGT Lojera UT1 #{k}", [EMPTY_LIST])
    chunks = [games]

    # DPI/App Blocking remains the primary social control. These curated core domains are the fallback for
    # applications that UniFi does not classify. WhatsApp and Viber are excluded when the list is generated.
    social = sorted(read_student("sociale"))
    social_mode = current_social_mode(s.policies)
    social_gid = s.group("BGT Sociale Domenet", social)
    for index, (ora, start, end) in enumerate(BLOCKS, 1):
        timing = ALWAYS if social_mode == "blloko" and index == 1 else lesson(start, end)
        s.policy(f"BGT Sociale Domenet - {ora}", social_gid, timing,
                 enabled_when_new=social_mode != "lejo")

    exchange = read_exchange(Path(LISTS))
    security = sorted(set().union(*(read_list(c) for c in SECURITY_CATS), exchange["siguria"]))
    if security:
        s.policy("BGT Siguria UT1 - gjithmone", s.group("BGT Siguria UT1", security), ALWAYS)

    adult_ai = read_merged("bgt-nsfw-ai")
    if not adult_ai or len(adult_ai) < 40:
        raise ValueError("Missing adult AI source")
    s.policy("BGT Students NSFW AI - gjithmone",
             s.group("BGT NSFW AI Firewalla", sorted(adult_ai)), ALWAYS)

    sources = vpn_sources()
    sources["Mesuar"] = {d for d in exchange["vpn"] if not shared(d) and not any(
        d == suffix or d.endswith("." + suffix) for suffix in (*ALLOW, *VPN_SHARED_HOSTING))}
    # AI: one policy per lesson block like the games, created switched off; the admin's modes
    # (bgt-modi on the BGT 1 server) decide whether they are on, off or "all day".
    ai = sorted(set(ai_members()) | exchange["ai"])
    if ai:
        gid = s.group("BGT AI UT1", ai)
        for ora, start, end in BLOCKS:
            s.policy(f"BGT AI UT1 - {ora}", gid, lesson(start, end), enabled_when_new=False)

    sync_vpn(s, sources)
    # Verify the destination groups before removing any duplicate legacy membership.
    s.verify()
    # Only retire a live legacy entry after verifying an always-on VPN replacement.
    # A disabled or scheduled destination policy can be valid for the admin's
    # mode, but does not provide equivalent coverage for this migration.
    covered = set()
    for name, members in s.expected_groups.items():
        if name.startswith(VPN_GROUP + " "):
            policy = s.expected_policies.get(name + " - gjithmone")
            if policy and policy[1] is True and (policy[2] or {}).get("mode") == "ALWAYS":
                covered.update(members)
    current = set(s.groups.get("BGT Mesuar nga BGT1", {}).get("group_members", []))
    current.discard(EMPTY_LIST)
    retained = current - (exchange["vpn"] & covered)
    learned = sorted(retained | ((read_merged("bgt-mesuar-gjithmone") or set()) & exchange["legacy"]))
    if len(learned) > MAX_PER_LIST:
        raise ValueError("Legacy group exceeds UniFi capacity")
    if learned or "BGT Mesuar nga BGT1" in s.groups:
        s.policy("BGT Mesuar nga BGT1 - gjithmone",
                 s.group("BGT Mesuar nga BGT1", learned or [EMPTY_LIST]), ALWAYS)
    s.verify()

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as report:
            report.write("### ShkÃ«mbimi mes shkollave\n\n")
            report.write(f"BGT Mesuar nga BGT1: {len(current)} domene para migrimit, "
                         f"{len(learned)} pas rileximit nga UniFi, "
                         f"{len(current - set(learned))} hyrje te hequra. "
                         f"Politika te reja ne kete sinkronizim: {s.created}.\n\n")
            for category in ("vpn", "ai", "siguria", "legacy"):
                report.write(f"- {category}: {len(exchange[category])} domene.\n")
            report.write("\n| Zbuluar në | Kategoria | Domeni | Grupi i verifikuar në BGT2 |\n")
            report.write("|---|---|---|---|\n")
            observations = Path(LISTS) / "bgt-shkembim.json"
            rows = json.loads(observations.read_text()) if observations.exists() else []
            historic = json.loads((Path(LISTS) / "bgt-mesuar.json").read_text())
            rows.extend({"origin": "BGT1", "category": cat, "domain": item["domain"]}
                        for item in historic.values() if item["kind"] == "gjithmone"
                        for cat in exchange if item["domain"] in exchange[cat])
            seen = set()
            for row in rows:
                identity = (row["origin"], row["category"], row["domain"])
                if identity in seen or row["domain"] not in exchange.get(row["category"], set()):
                    continue
                seen.add(identity)
                groups = [n for n, members in s.expected_groups.items() if row["domain"] in members]
                location = ", ".join(sorted(groups)) or "Pa grup të konfirmuar"
                report.write("| " + " | ".join((*identity, location)) + " |\n")
            report.write("\nGrupet dhe politikat u rilexuan nga UniFi. Prova nga pajisja e nxÃ«nÃ«sit raportohet veÃ§mas.\n")
    print(f"lojera: {len(games)} domene ne {len(chunks)} lista; sociale: {len(social)}; "
          f"siguria: {len(security)}; AI: {len(ai)}; "
          f"rregulla te reja: {s.created}")


if __name__ == "__main__":
    main()
