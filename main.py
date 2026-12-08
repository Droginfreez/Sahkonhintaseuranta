from collections import defaultdict
import csv
from datetime import datetime, timedelta
import logging
import os
from pathlib import Path
from zoneinfo import ZoneInfo
import requests

# Lataa .env-tiedoston paikallista testausta varten (GitHubissa käytetään Secrets-asetuksia)
try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)

API_URL = "https://api.porssisahko.net/v2/latest-prices.json"
TIMEZONE = ZoneInfo("Europe/Helsinki")
HISTORIA_TIEDOSTO = Path(__file__).parent / "historia.csv"
CSV_SARAKKEET = ["pvm", "keskihinta", "halvin_hinta", "kallein_hinta"]


def muotoile_hinta(arvo: float) -> str:
    """Muotoilee hinnan kahden desimaalin tarkkuudella pilkkua käyttäen."""
    return f"{arvo:.2f}".replace(".", ",")


def hae_paivan_tuntihinnat() -> list[tuple[int, float]]:
    """Hakee hinnat rajapinnasta ja laskee tämän päivän tuntikeskiarvot."""
    vastaus = requests.get(API_URL, timeout=15)
    vastaus.raise_for_status()
    hinnat_raw = vastaus.json().get("prices", [])

    tanaan = datetime.now(TIMEZONE).date()
    tuntiryhmat = defaultdict(list)

    for rivi in hinnat_raw:
        alku_utc = datetime.fromisoformat(rivi["startDate"].replace("Z", "+00:00"))
        alku_fi = alku_utc.astimezone(TIMEZONE)

        if alku_fi.date() == tanaan:
            tuntiryhmat[alku_fi.hour].append(float(rivi["price"]))

    tuntihinnat = [
        (tunti, sum(arvot) / len(arvot))
        for tunti, arvot in sorted(tuntiryhmat.items())
    ]

    if not tuntihinnat:
        raise ValueError("Tämän päivän hintatietoja ei löytynyt rajapinnasta.")

    return tuntihinnat


def laske_tilastot(tuntihinnat: list[tuple[int, float]]) -> dict:
    """Laskee keskihinnan, ääripäät sekä halvimman ja kalleimman 3 tunnin jakson."""
    keskihinta = sum(hinta for _, hinta in tuntihinnat) / len(tuntihinnat)
    halvin_tunti, halvin_hinta = min(tuntihinnat, key=lambda x: x[1])
    kallein_tunti, kallein_hinta = max(tuntihinnat, key=lambda x: x[1])

    paras_jakso_alku = None
    paras_jakso_ka = float("inf")

    kallein_jakso_alku = None
    kallein_jakso_ka = float("-inf")

    if len(tuntihinnat) >= 3:
        for i in range(len(tuntihinnat) - 2):
            t1, h1 = tuntihinnat[i]
            t2, h2 = tuntihinnat[i + 1]
            t3, h3 = tuntihinnat[i + 2]

            if t2 == t1 + 1 and t3 == t1 + 2:
                jakson_ka = (h1 + h2 + h3) / 3
                if jakson_ka < paras_jakso_ka:
                    paras_jakso_ka = jakson_ka
                    paras_jakso_alku = t1
                if jakson_ka > kallein_jakso_ka:
                    kallein_jakso_ka = jakson_ka
                    kallein_jakso_alku = t1

    return {
        "keskihinta": keskihinta,
        "halvin": (halvin_tunti, halvin_hinta),
        "kallein": (kallein_tunti, kallein_hinta),
        "paras_jakso": (
            (paras_jakso_alku, paras_jakso_ka)
            if paras_jakso_alku is not None
            else None
        ),
        "kallein_jakso": (
            (kallein_jakso_alku, kallein_jakso_ka)
            if kallein_jakso_alku is not None
            else None
        ),
    }


def lue_historia(tanaan_iso: str) -> list[dict]:
    """Lukee aiempien päivien keskihinnat CSV-tiedostosta aikajärjestyksessä."""
    if not HISTORIA_TIEDOSTO.exists():
        return []

    historia = []
    with HISTORIA_TIEDOSTO.open("r", encoding="utf-8", newline="") as tiedosto:
        lukija = csv.DictReader(tiedosto)
        for rivi in lukija:
            if rivi.get("pvm") and rivi["pvm"] != tanaan_iso:
                historia.append({
                    "pvm": rivi["pvm"],
                    "keskihinta": float(rivi["keskihinta"]),
                })

    historia.sort(key=lambda x: x["pvm"])
    return historia


def laske_viikkovertailu(tanaan_ka: float, historia: list[dict]) -> str:
    """Vertaa tämän päivän keskihintaa enintään 7 edellisen päivän keskiarvoon."""

    viimeiset = historia[-7:]
    paivia = len(viimeiset)
    viikon_ka = sum(r["keskihinta"] for r in viimeiset) / paivia
    jakso = "viimeisen 7 päivän" if paivia == 7 else f"viimeisen {paivia} päivän"

    if abs(viikon_ka) > 0.05:
        ero_pros = ((tanaan_ka - viikon_ka) / abs(viikon_ka)) * 100
        if abs(ero_pros) < 1.0:
            suunta = "samalla tasolla kuin"
        elif ero_pros < 0:
            suunta = f"**{abs(ero_pros):.0f} % halvempaa** kuin"
        else:
            suunta = f"**{ero_pros:.0f} % kalliimpaa** kuin"
        return (
            f"Tänään sähkö on {suunta} {jakso} keskiarvo"
            f" ({muotoile_hinta(viikon_ka)} snt/kWh)."
        )

    ero_snt = tanaan_ka - viikon_ka
    ero_str = f"{ero_snt:+.2f}".replace(".", ",")
    return (
        f"{jakso.capitalize()} keskiarvo on {muotoile_hinta(viikon_ka)} snt/kWh"
        f" (ero {ero_str} snt/kWh)."
    )


def laske_vuosivertailu(tanaan_iso: str, historia: list[dict]) -> str:
    """Vertaa edellisen 7 päivän keskihintaa vuoden takaiseen vastaavaan jaksoon."""
    if not historia:
        return "Ei vielä riittävästi historiatietoa vuosivertailuun."

    viimeiset = historia[-7:]
    paivia = len(viimeiset)
    viikon_ka = sum(r["keskihinta"] for r in viimeiset) / paivia
    jakso = "Edellisen 7 päivän" if paivia == 7 else f"Edellisen {paivia} päivän"

    tanaan_date = datetime.fromisoformat(tanaan_iso).date()
    vuosi_alku = tanaan_date - timedelta(days=372)
    vuosi_loppu = tanaan_date - timedelta(days=365)

    vuosi_sitten = [
        r for r in historia
        if vuosi_alku <= datetime.fromisoformat(r["pvm"]).date() <= vuosi_loppu
    ]

    if not vuosi_sitten:
        return (
            f"{jakso} keskihinta on {muotoile_hinta(viikon_ka)} snt/kWh"
            " (vuoden takaista vertailudataa ei ole vielä kertynyt)."
        )

    vuosi_ka = sum(r["keskihinta"] for r in vuosi_sitten) / len(vuosi_sitten)

    if abs(vuosi_ka) > 0.05:
        ero_pros = ((viikon_ka - vuosi_ka) / abs(vuosi_ka)) * 100
        if abs(ero_pros) < 1.0:
            suunta = "samalla tasolla kuin"
        elif ero_pros < 0:
            suunta = f"**{abs(ero_pros):.0f} % halvempi** kuin"
        else:
            suunta = f"**{ero_pros:.0f} % kalliimpi** kuin"
        return (
            f"{jakso} keskihinta ({muotoile_hinta(viikon_ka)} snt/kWh) on"
            f" {suunta} vuotta aiemmin ({muotoile_hinta(vuosi_ka)} snt/kWh)."
        )

    ero_snt = viikon_ka - vuosi_ka
    ero_str = f"{ero_snt:+.2f}".replace(".", ",")
    return (
        f"{jakso} keskihinta on {muotoile_hinta(viikon_ka)} snt/kWh"
        f" (vuosi sitten {muotoile_hinta(vuosi_ka)} snt/kWh, ero {ero_str} snt/kWh)."
    )


def tallenna_historia(tanaan_iso: str, tilastot: dict) -> None:
    """Tallentaa tai päivittää kuluvan päivän tilastot CSV-tiedostoon."""
    rivit = {}
    if HISTORIA_TIEDOSTO.exists():
        with HISTORIA_TIEDOSTO.open("r", encoding="utf-8", newline="") as tiedosto:
            lukija = csv.DictReader(tiedosto)
            for rivi in lukija:
                if rivi.get("pvm"):
                    rivit[rivi["pvm"]] = rivi

    rivit[tanaan_iso] = {
        "pvm": tanaan_iso,
        "keskihinta": f"{tilastot['keskihinta']:.2f}",
        "halvin_hinta": f"{tilastot['halvin'][1]:.2f}",
        "kallein_hinta": f"{tilastot['kallein'][1]:.2f}",
    }

    with HISTORIA_TIEDOSTO.open("w", encoding="utf-8", newline="") as tiedosto:
        kirjoittaja = csv.DictWriter(tiedosto, fieldnames=CSV_SARAKKEET)
        kirjoittaja.writeheader()
        for pvm in sorted(rivit.keys()):
            kirjoittaja.writerow(rivit[pvm])


def laheta_discordiin(
    webhook_url: str,
    tilastot: dict,
    viikko_vertailu: str,
    vuosi_vertailu: str,
) -> None:
    """Muotoilee ja lähettää raportin Discord-webhookiin."""
    ka = tilastot["keskihinta"]
    halvin_t, halvin_hinta = tilastot["halvin"]
    kallein_t, kallein_hinta = tilastot["kallein"]

    # Sivupalkin väri keskihinnan mukaan (vihreä, keltainen tai punainen)
    if ka < 5.0:
        vari = 5763719
    elif ka < 15.0:
        vari = 16776960
    else:
        vari = 15548997

    pvm_str = datetime.now(TIMEZONE).strftime("%d.%m.%Y")

    kentat = [
        {
            "name": "Päivän keskihinta",
            "value": f"**{muotoile_hinta(ka)} snt/kWh**",
            "inline": False,
        },
        {
            "name": "Viikkovertailu",
            "value": viikko_vertailu,
            "inline": False,
        },
        {
            "name": "Vuosivertailu (7 pv keskiarvo)",
            "value": vuosi_vertailu,
            "inline": False,
        },
        {
            "name": "Halvin tunti",
            "value": (
                f"klo {halvin_t:02d}–{(halvin_t + 1) % 24:02d}"
                f" ({muotoile_hinta(halvin_hinta)} snt/kWh)"
            ),
            "inline": True,
        },
        {
            "name": "Kallein tunti",
            "value": (
                f"klo {kallein_t:02d}–{(kallein_t + 1) % 24:02d}"
                f" ({muotoile_hinta(kallein_hinta)} snt/kWh)"
            ),
            "inline": True,
        },
    ]

    if tilastot["paras_jakso"]:
        jakso_alku, jakso_ka = tilastot["paras_jakso"]
        kentat.append({
            "name": "Halvin 3 tunnin jakso",
            "value": (
                f"klo {jakso_alku:02d}–{(jakso_alku + 3) % 24:02d}"
                f" (keskihinta {muotoile_hinta(jakso_ka)} snt/kWh)"
            ),
            "inline": False,
        })

    if tilastot["kallein_jakso"]:
        k_jakso_alku, k_jakso_ka = tilastot["kallein_jakso"]
        kentat.append({
            "name": "Kallein 3 tunnin jakso",
            "value": (
                f"klo {k_jakso_alku:02d}–{(k_jakso_alku + 3) % 24:02d}"
                f" (keskihinta {muotoile_hinta(k_jakso_ka)} snt/kWh)"
            ),
            "inline": False,
        })

    viesti = {
        "username": "Pörssisähkövahti",
        "embeds": [{
            "title": f"Pörssisähkön hintakatsaus – {pvm_str}",
            "description": "Hinnat sisältävät arvonlisäveron (alv 25,5 %).",
            "color": vari,
            "fields": kentat,
            "footer": {"text": "Lähde: porssisahko.net | Ajastettu GitHub Actionsilla"},
        }],
    }

    vastaus = requests.post(webhook_url, json=viesti, timeout=15)
    if vastaus.status_code not in (200, 204):
        raise RuntimeError(
            f"Discord-lähetys epäonnistui ({vastaus.status_code}): {vastaus.text}"
        )


def main():
    try:
        webhook_url = os.getenv("DISCORD_WEBHOOK_URL")
        if not webhook_url:
            raise ValueError("DISCORD_WEBHOOK_URL-ympäristömuuttuja puuttuu!")

        tanaan_iso = datetime.now(TIMEZONE).date().isoformat()

        logging.info("Haetaan sähkön hintatietoja...")
        tuntihinnat = hae_paivan_tuntihinnat()

        logging.info("Lasketaan päivän tilastot ja vertailut...")
        tilastot = laske_tilastot(tuntihinnat)
        historia = lue_historia(tanaan_iso)
        viikko_vertailu = laske_viikkovertailu(tilastot["keskihinta"], historia)
        vuosi_vertailu = laske_vuosivertailu(tanaan_iso, historia)

        logging.info("Lähetetään viesti Discordiin...")
        laheta_discordiin(webhook_url, tilastot, viikko_vertailu, vuosi_vertailu)

        logging.info("Tallennetaan päivän tiedot historiaan...")
        tallenna_historia(tanaan_iso, tilastot)
        logging.info("Valmis! Viesti lähetetty ja historia päivitetty.")

    except requests.HTTPError as e:
        tilakoodi = e.response.status_code if e.response is not None else "tuntematon"
        logging.error(f"HTTP-virhe rajapintakutsussa (status {tilakoodi}): {e}")
        raise
    except requests.RequestException as e:
        logging.error(f"Verkkovirhe tai aikakatkaisu HTTP-pyynnössä: {e}")
        raise
    except Exception as e:
        logging.error(f"Odottamaton virhe suorituksen aikana: {e}")
        raise


if __name__ == "__main__":
    main()